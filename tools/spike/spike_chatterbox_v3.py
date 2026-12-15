#!/usr/bin/env python3
"""Window 2 spike: Chatterbox Multilingual V3, in process (SPEC 17.5, step ``spike_chatterbox_v3``).

It runs in the ``chatterbox-v3`` environment, started by ``tools/gpu_window.py`` through the
server shim, behind the guard and under the real lease:

    <app home>/envs/chatterbox-v3/bin/python -s tools/spike/spike_chatterbox_v3.py \\
        --job <job.json> --result <result.json>

What it does, from the pinned package's own README and ``mtl_tts.py`` (resemble-ai/chatterbox
at ab55923c27757c90cfcc407baa57dc25a7d25217):

1. Loads ``ChatterboxMultilingualTTS.from_local(<snapshot>, "cuda", t3_model="v3")`` offline from
   the job's snapshot directory. ab55923's ``from_local`` takes ``t3_model`` and reads
   ``t3_mtl23ls_v3.safetensors``, ``ve.pt``, ``s3gen.pt``, the tokenizer file and ``conds.pt``,
   so ``from_pretrained`` (which would ask the Hub) is never needed.
2. Clones from the job's reference (r01) with ``prepare_conditionals``, once.
3. Renders the job's lines in order: g01 (the warm-up), then p01. A line with ``pieces`` is
   rendered piece by piece (sentence ends, at most 350 characters each, cut by gpu_window), each
   piece seeded with its line's seed just before ``generate``; the pieces are joined in order
   into the line's ``out_wav``.
4. Uses the job's ``params`` (parity's settings) and ``language`` (``en``). A parameter or
   override it doesn't know fails the attempt: nothing is silently dropped.
5. Rests ``rest_s`` seconds loaded and idle, reads ``VmRSS``, and writes the result.

Overrides (SPEC 17.5: none, then TF32 and the watermarker on CUDA as parity has them):
``tf32=on`` sets ``torch.backends.cuda.matmul.allow_tf32`` and ``torch.backends.cudnn.allow_tf32``
before the load; ``watermarker_device=cuda`` moves the Perth network to CUDA after it.

The result (schema 1, read by ``gpu_window.read_result``): ``ok``, ``error`` (``{kind, message}``;
``cuda_fatal`` for a fatal CUDA error, else ``load``, ``generate`` or ``other``), ``cuda``,
``sample_rate``, ``times``, ``lines``, ``vram``, ``ram``, ``source``, ``model_rev``,
``settings``, ``versions`` and ``notes``. It is written after a failure too, when possible.
SIGTERM keeps its default action: the process ends at once.

``--help`` imports nothing beyond the standard library and touches no GPU.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

T0 = time.monotonic()
SCHEMA = 1
ENGINE = "chatterbox-v3"
T3_MODEL = "v3"
LOAD_DEVICE = "cuda"
MIB = 1024 * 1024
# The files ab55923's from_local reads for t3_model="v3" (conds.pt is optional there).
SNAPSHOT_FILES = ("ve.pt", "t3_mtl23ls_v3.safetensors", "s3gen.pt", "grapheme_mtl_merged_expanded_v1.json")
GENERATE_PARAMS = ("exaggeration", "cfg_weight", "temperature", "repetition_penalty", "min_p", "top_p")
SETTINGS = {"tf32": ("on", "off"), "watermarker_device": ("cuda", "cpu")}
CUDA_FATAL_MARKS = ("CUDA error", "cudaError", "CUBLAS_STATUS_EXECUTION_FAILED", "CUBLAS_STATUS_INTERNAL_ERROR",
                    "CUDNN_STATUS_EXECUTION_FAILED", "CUDNN_STATUS_INTERNAL_ERROR", "illegal memory access",
                    "unspecified launch failure", "device-side assert", "misaligned address",
                    "an illegal instruction", "CUDA driver error")
REPO = Path(__file__).resolve().parents[2]
ENV_LOCK = REPO / "setup" / "envs" / ENGINE / "env.lock.json"


class SpikeError(Exception):
    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="spike_chatterbox_v3.py",
        description="Window 2 spike (SPEC 17.5): Chatterbox Multilingual V3 (t3_model='v3') in process, "
                    "from the job's snapshot, offline. Writes its result as JSON to --result.",
        epilog="Run by tools/gpu_window.py in the chatterbox-v3 environment, behind the guard and "
               "under the lease. --help touches no GPU.")
    p.add_argument("--job", required=True, help="the job (schema 1) that gpu_window.spike_job wrote")
    p.add_argument("--result", required=True, help="where to write the result JSON (schema 1)")
    return p.parse_args(argv)


def log(msg: str) -> None:
    print(f"spike_chatterbox_v3: {msg}", file=sys.stderr, flush=True)


def proc_status_mb(field: str) -> float | None:
    """``VmHWM`` or ``VmRSS`` of this process, in MiB."""
    try:
        with open("/proc/self/status", encoding="utf-8") as f:
            for line in f:
                if line.startswith(field + ":"):
                    return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        pass
    return None


def device_used_mb() -> float | None:
    """The card's used memory, device-wide, from nvidia-smi (NVML; no CUDA context). Best effort."""
    exe = shutil.which("nvidia-smi") or "/usr/lib/wsl/lib/nvidia-smi"
    try:
        out = subprocess.run([exe, "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=15, check=True).stdout
        return float(out.strip().splitlines()[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def write_result(path: str, doc: dict) -> None:
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"schema": SCHEMA, **doc}, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def is_cuda_fatal(exc: BaseException) -> bool:
    """A fatal CUDA error (the context is lost), as opposed to running out of memory."""
    if type(exc).__name__ in ("OutOfMemoryError",):
        return False
    if type(exc).__name__ == "AcceleratorError":
        return True
    text = f"{type(exc).__name__}: {exc}"
    return any(mark in text for mark in CUDA_FATAL_MARKS)


def set_cache_env(job: dict) -> None:
    """Every cache under ``<app home>/cache/chatterbox-v3/`` (the job's ``cache_dir``) and the Hub
    offline, unless the host environment already set them (SPEC 14.8, 17.5)."""
    cache = job.get("cache_dir")
    if cache:
        for var, sub in (("TORCHINDUCTOR_CACHE_DIR", "inductor"), ("TRITON_CACHE_DIR", "triton"),
                         ("CUDA_CACHE_PATH", "nv"), ("TORCH_HOME", "torch"), ("NUMBA_CACHE_DIR", "numba"),
                         ("XDG_CACHE_HOME", "xdg")):
            os.environ.setdefault(var, os.path.join(cache, sub))
        if sys.pycache_prefix is None:
            sys.pycache_prefix = os.path.join(cache, "pycache")
    for var, value in (("HF_HUB_OFFLINE", "1"), ("TRANSFORMERS_OFFLINE", "1"),
                       ("HF_HUB_DISABLE_TELEMETRY", "1"), ("TOKENIZERS_PARALLELISM", "false")):
        os.environ.setdefault(var, value)


def read_settings(job: dict) -> tuple[dict, list[str]]:
    """The attempt's overrides: ``setting`` ones applied here; ``env`` ones are already in the
    environment (the runner's lock check put them there); anything else fails the attempt."""
    settings = {"tf32": "off", "watermarker_device": "cpu"}
    notes = []
    for o in job.get("overrides") or []:
        name, value, kind = o.get("name"), str(o.get("value")), o.get("kind", "setting")
        if kind == "env":
            notes.append(f"override {name}={value} (env): {'set' if os.environ.get(name) == value else 'NOT set'} "
                         "in this process")
        elif kind == "setting" and name in SETTINGS and value in SETTINGS[name]:
            settings[name] = value
        else:
            raise SpikeError("other", f"unknown override {name}={value} ({kind}) for {ENGINE}")
    return settings, notes


def generate_kwargs(job: dict) -> tuple[str, dict]:
    params = dict(job.get("params") or {})
    language = str(params.pop("language_id", None) or job.get("language") or "en")
    unknown = sorted(k for k in params if k not in GENERATE_PARAMS)
    if unknown:
        raise SpikeError("other", f"parameters generate() doesn't take: {unknown}")
    return language, params


def check_snapshot(job: dict) -> Path:
    snap = job.get("snapshot")
    if not snap:
        raise SpikeError("load", "the job has no snapshot directory (setup/models.lock.json 'chatterbox')")
    folder = Path(snap)
    missing = [f for f in SNAPSHOT_FILES if not (folder / f).is_file()]
    if missing:
        raise SpikeError("load", f"the snapshot {folder} lacks {missing}")
    rev = job.get("model_rev")
    if rev and folder.name != rev:
        raise SpikeError("load", f"the snapshot {folder} is not the pinned revision {rev}")
    return folder


def source_info() -> tuple[dict | None, list[str]]:
    """The pinned source as the lock records it, and the commit the installed checkout is at."""
    notes: list[str] = []
    try:
        lock = json.loads(ENV_LOCK.read_text(encoding="utf-8"))
        src = (lock.get("sources") or [None])[0] or {}
    except (OSError, ValueError):
        return None, ["cannot read " + str(ENV_LOCK)]
    head = None
    try:
        head = (Path(sys.prefix) / "src" / src.get("name", "") / ".git" / "HEAD").read_text().strip()
    except OSError:
        notes.append("the source checkout's HEAD is unreadable")
    if head and head != src.get("commit"):
        notes.append(f"the checkout is at {head}, but the lock pins {src.get('commit')}")
    return {"repo": src.get("repo"), "commit": head or src.get("commit")}, notes


def render_line(model, torch, line: dict, language: str, gen: dict, out: dict) -> None:
    import numpy as np
    import soundfile as sf
    pieces = line.get("pieces") or [line["text"]]
    waves, gen_s = [], 0.0
    for piece in pieces:
        started = time.monotonic()
        with torch.no_grad():
            torch.manual_seed(int(line["seed"]))
            wav = model.generate(piece, language_id=language, **gen)
        torch.cuda.synchronize()
        gen_s += time.monotonic() - started
        waves.append(wav.squeeze(0).detach().to("cpu").float().numpy())
    audio = np.concatenate(waves) if len(waves) > 1 else waves[0]
    sf.write(line["out_wav"], audio, int(model.sr), format="WAV", subtype="FLOAT")
    out[line["key"]] = {"gen_s": round(gen_s, 4), "audio_s": round(len(audio) / float(model.sr), 3),
                        "pieces": len(pieces)}


def run(job: dict, result: dict) -> None:
    if job.get("engine") != ENGINE or job.get("path") != "in_process":
        raise SpikeError("other", f"this script runs {ENGINE} in process, not {job.get('engine')} {job.get('path')}")
    set_cache_env(job)
    settings, notes = read_settings(job)
    language, gen = generate_kwargs(job)
    folder = check_snapshot(job)
    ref = job.get("reference") or {}
    if not ref.get("audio") or not os.path.isfile(ref["audio"]):
        raise SpikeError("other", "the job has no reference audio to clone from")
    result["notes"] += notes
    result["settings"] = {"loader": "from_local", "t3_model": T3_MODEL, "device": LOAD_DEVICE,
                          "tf32": settings["tf32"] == "on", "watermark_device": settings["watermarker_device"],
                          "language_id": language, "params": gen, "reference": ref.get("key")}
    result["source"], src_notes = source_info()
    result["notes"] += src_notes

    before_mb = device_used_mb()
    phase = "load"
    try:
        import torch
        if settings["tf32"] == "on":
            torch.backends.cuda.matmul.allow_tf32 = True
            torch.backends.cudnn.allow_tf32 = True
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        import chatterbox
        import transformers
        result["versions"] = {"torch": torch.__version__, "chatterbox": chatterbox.__version__,
                              "transformers": transformers.__version__, "python": sys.version.split()[0]}
        started = time.monotonic()
        model = ChatterboxMultilingualTTS.from_local(str(folder), LOAD_DEVICE, t3_model=T3_MODEL)
        if settings["watermarker_device"] == "cuda":
            model.watermarker.perth_net = model.watermarker.perth_net.to(LOAD_DEVICE)
        torch.cuda.synchronize()
        result["times"]["load_s"] = round(time.monotonic() - started, 3)
        result["cuda"] = {"initialized": bool(torch.cuda.is_initialized()),
                          "params_on_cuda": all(p.is_cuda for m in (model.t3, model.s3gen, model.ve)
                                                for p in m.parameters())}
        result["sample_rate"] = int(model.sr)
        result["ram"]["load_peak_mb"] = proc_status_mb("VmHWM")
        after_mb = device_used_mb()
        reserved_mb = torch.cuda.memory_reserved() / MIB
        if before_mb is not None and after_mb is not None:
            result["vram"]["context_mb"] = round(max(0.0, after_mb - before_mb - reserved_mb), 1)
        result["vram"]["device_before_mb"], result["vram"]["device_after_load_mb"] = before_mb, after_mb
        started = time.monotonic()
        model.prepare_conditionals(ref["audio"], exaggeration=float(gen.get("exaggeration", 0.5)))
        torch.cuda.synchronize()
        result["times"]["conditionals_s"] = round(time.monotonic() - started, 3)
        result["times"]["first_start_s"] = round(time.monotonic() - T0, 3)
        log(f"loaded in {result['times']['load_s']} s; tf32 {settings['tf32']}, "
            f"watermarker on {settings['watermarker_device']}")
        phase = "generate"
        for line in job["lines"]:
            render_line(model, torch, line, language, gen, result["lines"])
            log(f"{line['key']}: {result['lines'][line['key']]}")
        result["times"]["warmup_s"] = (result["lines"].get("g01") or {}).get("gen_s")
        result["vram"]["max_memory_reserved_mb"] = round(torch.cuda.max_memory_reserved() / MIB, 1)
        if result["vram"].get("context_mb") is not None:
            result["vram"]["peak_mb"] = round(result["vram"]["max_memory_reserved_mb"] + result["vram"]["context_mb"], 1)
        phase = "other"
        time.sleep(float(job.get("rest_s") or 0))
        result["ram"]["steady_mb"] = proc_status_mb("VmRSS")
    except SpikeError:
        raise
    except BaseException as exc:  # noqa: BLE001 - classified and reported, then re-raised as SpikeError
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        kind = "cuda_fatal" if is_cuda_fatal(exc) else phase
        traceback.print_exc()
        raise SpikeError(kind, f"{type(exc).__name__}: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    a = parse_args(argv)
    result: dict = {"ok": False, "error": None, "cuda": None, "sample_rate": None,
                    "times": {"first_start_s": None, "jit_s": None, "load_s": None, "warmup_s": None},
                    "lines": {}, "vram": {"preallocated": False}, "ram": {}, "source": None,
                    "model_rev": None, "notes": ["from_local(<snapshot>, 'cuda', t3_model='v3'): ab55923's "
                                                 "loader takes t3_model (SPEC 17.5 prep 2)",
                                                 "each piece of a line is seeded with the line's seed"]}
    try:
        with open(a.job, encoding="utf-8") as f:
            job = json.load(f)
        result["model_rev"] = job.get("model_rev")
        run(job, result)
        result["ok"] = True
        code = 0
    except SpikeError as exc:
        result["error"] = {"kind": exc.kind, "message": str(exc)}
        log(f"failed ({exc.kind}): {exc}")
        code = 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result["error"] = {"kind": "other", "message": f"{type(exc).__name__}: {exc}"}
        log(f"failed: {exc}")
        code = 1
    try:
        write_result(a.result, result)
    except OSError as exc:
        log(f"cannot write the result {a.result}: {exc}")
        return 1
    return code


if __name__ == "__main__":
    sys.exit(main())
