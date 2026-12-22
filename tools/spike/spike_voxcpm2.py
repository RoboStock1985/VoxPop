#!/usr/bin/env python
"""M0 window 2 spike for VoxCPM2 (SPEC 17.5): `voxcpm2` in process.

Run by tools/gpu_window.py in the `voxcpm2` environment:

    <env>/bin/python -s tools/spike/spike_voxcpm2.py --job <job.json> --result <result.json>

It reads the job (the contract on `tools/gpu_window.py::spike_job`), loads VoxCPM2 offline from the
job's snapshot directory without the denoiser, renders the warm-up line g01 and then p01 with
"ultimate" cloning from r01 and its transcript, and writes the result JSON
(`read_result`'s contract), also after a failure.

Written from the pinned package's own source (voxcpm 2.0.3, `voxcpm/core.py`):
- `VoxCPM(voxcpm_model_path, zipenhancer_model_path=None, enable_denoiser=False, optimize=True,
  device="cuda")` loads a local directory; `optimize=True` (the default) torch.compiles the
  model and runs a warm-up generate inside the constructor. The device must be exactly "cuda":
  for "cuda:0" upstream's optimize() skips torch.compile with only a warning.
- `generate(text, prompt_wav_path=, prompt_text=, reference_wav_path=, ...)` returns one float32
  numpy array at `tts_model.sample_rate`. "Ultimate" cloning is the prompt audio with its exact
  transcript (continuation), plus the same audio as the reference.
- There is no seed argument: the seed is `torch.manual_seed` before each call.
- The documentation advises short inputs for long text: the passage is split at sentence ends
  into pieces of at most PIECE_CHARS, rendered one by one and joined in order.

Overrides (job `overrides`, kind `setting`): `optimize` `off` loads with `optimize=False`.
Nothing here imports torch or voxcpm until a job runs, so `--help` is cheap and touches no GPU.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
import traceback

SCHEMA = 1
PIECE_CHARS = 300                  # p01's pieces: whole sentences packed up to this many characters
CUDA_FATAL = ("cuda error", "cudaerror", "device-side assert", "cublas_status", "cudnn_status",
              "illegal memory access", "unspecified launch failure", "cuda out of memory")
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]*\s+")


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="spike_voxcpm2.py",
        description="VoxCPM2 spike (SPEC 17.5): renders the job's lines in process with ultimate "
                    "cloning from r01 and writes the result JSON. Run in the voxcpm2 environment "
                    "by tools/gpu_window.py; never touches the GPU for --help.")
    p.add_argument("--job", required=True, help="the job JSON (spike_job, schema 1)")
    p.add_argument("--result", required=True, help="where to write the result JSON (also on failure)")
    return p.parse_args(argv)


def write_result(path, doc):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def proc_kb(field):
    try:
        with open("/proc/self/status", encoding="utf-8") as f:
            for line in f:
                if line.startswith(field + ":"):
                    return int(line.split()[1])
    except OSError:
        pass
    return None


def mb(kb):
    return None if kb is None else round(kb / 1024.0, 1)


def device_used_mb():
    """Device-wide memory.used from nvidia-smi (read only); None when it can't be read."""
    for exe in ("nvidia-smi", "/usr/lib/wsl/lib/nvidia-smi"):
        try:
            out = subprocess.run([exe, "--query-gpu=memory.used", "--format=csv,noheader,nounits", "-i", "0"],
                                 capture_output=True, text=True, timeout=20)
            if out.returncode == 0:
                return float(out.stdout.strip().splitlines()[0])
        except (OSError, ValueError, subprocess.SubprocessError, IndexError):
            continue
    return None


def split_pieces(text, limit=PIECE_CHARS):
    pieces, cur = [], ""
    for s in (x.strip() for x in _SENTENCE_END.split(text.strip())):
        if not s:
            continue
        joined = (cur + " " + s) if cur else s
        if cur and len(joined) > limit:
            pieces.append(cur)
            cur = s
        else:
            cur = joined
    if cur:
        pieces.append(cur)
    return pieces


def error_kind(exc, phase):
    msg = (type(exc).__name__ + ": " + str(exc)).lower()
    if any(m in msg for m in CUDA_FATAL):
        return "cuda_fatal"
    return phase


def run(job, result):
    t_start = time.monotonic()
    notes = result["notes"]
    overrides = {o["name"]: o["value"] for o in job.get("overrides") or []}
    unknown = sorted(set(overrides) - {"optimize"})
    if unknown:
        notes.append("ignored overrides this script has no use for: " + ", ".join(unknown))
    optimize = overrides.get("optimize", "on") != "off"
    result["optimize"] = optimize
    notes.append("optimize is on by default in voxcpm 2.0.3 (torch.compile plus a warm-up generate "
                 "inside the constructor); attempt 1 runs the stock settings (optimize on), "
                 "attempt 2 optimize off" if "optimize" not in overrides else
                 "optimize off (override): attempt 2, after the stock settings (optimize on, the "
                 "package default) failed")
    snapshot = job.get("snapshot")
    if not snapshot or not os.path.isdir(snapshot):
        raise FileNotFoundError("the job's snapshot directory is missing: %r" % (snapshot,))
    result["model_rev"] = job.get("model_rev")

    phase = "load"
    import numpy as np
    import soundfile as sf
    import torch
    from voxcpm import VoxCPM

    t_imports = time.monotonic()
    used_before = device_used_mb()
    t_load0 = time.monotonic()
    # device "cuda", not "cuda:0": voxcpm 2.0.3's optimize() tests `self.device != "cuda"` and
    # silently skips torch.compile for "cuda:0" (w2-spike-voxcpm2 erratum 1). "cuda" is what the
    # package's own default (device=None, auto) picks; the host sees one card.
    model = VoxCPM(snapshot, zipenhancer_model_path=None, enable_denoiser=False,
                   optimize=optimize, device="cuda")
    torch.cuda.synchronize()
    load_s = time.monotonic() - t_load0
    result["times"].update(load_s=round(load_s, 3),
                           first_start_s=round(time.monotonic() - t_start, 3),
                           jit_s=None)
    # optimize() sets _feat_encoder_raw only once it has wrapped the modules in torch.compile
    compiled = hasattr(model.tts_model, "_feat_encoder_raw")
    result["compiled"] = compiled
    if optimize and compiled:
        notes.append("torch.compile is active (mode reduce-overhead); its warm-up runs inside the "
                     "constructor: it is part of load_s and first_start_s, and not separable here "
                     "(jit_s is null)")
    elif optimize:
        notes.append("optimize was asked for but voxcpm disabled torch.compile (its warning is in "
                     "spike.log): this attempt ran eager")
    else:
        notes.append("torch.compile off: eager")
    rate = int(model.tts_model.sample_rate)
    result["sample_rate"] = rate
    result["cuda"] = {"initialized": bool(torch.cuda.is_initialized()),
                      "params_on_cuda": bool(next(model.tts_model.parameters()).is_cuda)}
    result["ram"]["load_peak_mb"] = mb(proc_kb("VmHWM"))
    t_imports_s = t_imports - t_start
    notes.append("imports took %.1f s of first_start_s" % t_imports_s)

    ref = job["reference"]
    ref_wav, ref_text = ref["audio"], ref["text"]
    phase = "generate"
    for line in job["lines"]:
        key = line["key"]
        pieces = line.get("pieces") or (split_pieces(line["text"]) if line["role"] == "passage" else [line["text"]])
        rec_pieces, chunks, gen_total = [], [], 0.0
        for i, piece in enumerate(pieces):
            torch.manual_seed(int(line["seed"]) % (2 ** 63))
            torch.cuda.manual_seed_all(int(line["seed"]) % (2 ** 63))
            t0 = time.monotonic()
            wav = model.generate(text=piece, prompt_wav_path=ref_wav, prompt_text=ref_text,
                                 reference_wav_path=ref_wav, denoise=False)
            torch.cuda.synchronize()
            dt = time.monotonic() - t0
            wav = np.asarray(wav, dtype=np.float32).reshape(-1)
            chunks.append(wav)
            gen_total += dt
            rec_pieces.append({"index": i, "chars": len(piece), "gen_s": round(dt, 3),
                               "audio_s": round(len(wav) / rate, 3)})
        audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
        os.makedirs(os.path.dirname(os.path.abspath(line["out_wav"])), exist_ok=True)
        sf.write(line["out_wav"], audio, rate, subtype="PCM_24")
        rec = {"gen_s": round(gen_total, 3), "audio_s": round(len(audio) / rate, 3)}
        if line["role"] == "passage":
            # gpu_window's passage record reads `pieces` as a count (w2-spike-voxcpm2 erratum 2)
            rec["pieces"] = len(rec_pieces)
            rec["piece_records"] = rec_pieces
        else:
            result["times"]["warmup_s"] = round(gen_total, 3)
        result["lines"][key] = rec

    reserved = torch.cuda.max_memory_reserved() / 1048576.0
    used_after = device_used_mb()
    context = None
    if used_before is not None and used_after is not None:
        context = max(0.0, used_after - used_before - torch.cuda.memory_reserved() / 1048576.0)
    result["vram"] = {"max_memory_reserved_mb": round(reserved, 1),
                      "context_mb": None if context is None else round(context, 1),
                      "peak_mb": round(reserved + (context or 0.0), 1), "preallocated": False}
    rest = float(job.get("rest_s") or 0.0)
    if rest > 0:
        time.sleep(rest)
    result["ram"]["steady_mb"] = mb(proc_kb("VmRSS"))
    result["ok"] = True
    return phase


def main(argv=None):
    args = parse_args(argv)
    with open(args.job, encoding="utf-8") as f:
        job = json.load(f)

    result = {"schema": SCHEMA, "kind": "spike_result", "engine": "voxcpm2", "ok": False, "error": None,
              "cuda": {"initialized": None, "params_on_cuda": None}, "sample_rate": None,
              "times": {"first_start_s": None, "jit_s": None, "load_s": None, "warmup_s": None},
              "lines": {}, "vram": {}, "ram": {"load_peak_mb": None, "steady_mb": None},
              "model_rev": job.get("model_rev"), "notes": []}

    def on_term(signum, _frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)
    phase = "load"
    code = 0
    try:
        run(job, result)
    except SystemExit as e:
        result["error"] = {"kind": "other", "message": "stopped by a signal (exit %s)" % e.code}
        code = int(e.code) if isinstance(e.code, int) else 1
    except BaseException as e:  # noqa: BLE001 - the result must be written whatever happened
        loaded = result["sample_rate"] is not None
        phase = "generate" if loaded else "load"
        result["error"] = {"kind": error_kind(e, phase), "message": "%s: %s" % (type(e).__name__, e),
                           "traceback": traceback.format_exc()[-4000:]}
        code = 1
    write_result(args.result, result)
    return code


if __name__ == "__main__":
    sys.exit(main())
