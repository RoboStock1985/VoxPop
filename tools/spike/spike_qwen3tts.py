#!/usr/bin/env python3
"""Window 2 spike for Qwen3-TTS 1.7B Base, in process (SPEC 17.5, row `spike_qwen3tts`).

Run by tools/gpu_window.py in the `qwen3tts` environment:

    <env python> -s spike_qwen3tts.py --job <job.json> --result <result.json>

Written from qwen-tts 0.1.1's own API (`Qwen3TTSModel.from_pretrained`,
`create_voice_clone_prompt`, `generate_voice_clone`):

- loaded offline from the job's snapshot directory with `device_map="cuda:0"` and bfloat16;
- cloned from r01's first two sentences with their exact text (ICL mode, `x_vector_only_mode`
  False); the job has no word timings, so the clip is cut where the audio is quietest near the
  place the two sentences' share of r01's characters puts their end (see `cut_reference`);
- `non_streaming_mode=True` (PLAN 7); torch seed per line, best effort; p01 in one call unless the
  job gives pieces (then in pieces, joined in order);
- one warm-up line (g01), then p01. The result (schema 1, `gpu_window.read_result`) is written
  also after a failure. SIGTERM ends the run cleanly (exit 143) after writing the result.

Torch and qwen_tts are imported only in `run`, so `--help` touches neither.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import traceback

SCHEMA = 1
LANGUAGES = {"en": "English", "zh": "Chinese", "ja": "Japanese", "ko": "Korean", "de": "German",
             "fr": "French", "ru": "Russian", "pt": "Portuguese", "es": "Spanish", "it": "Italian"}
NVIDIA_SMI = ("nvidia-smi", "/usr/lib/wsl/lib/nvidia-smi")
CUT_SEARCH_S = 1.0       # look this far either side of the estimated end of sentence two
CUT_FRAME_S = 0.05
CUT_KEEP_TAIL_S = 0.05   # keep a little quiet after the cut


class Terminated(BaseException):
    """SIGTERM arrived: stop, write the result, exit 143."""


def _on_term(signum, frame):
    raise Terminated()


def proc_status_mb(field: str) -> float | None:
    try:
        with open("/proc/self/status", encoding="utf-8") as f:
            for line in f:
                if line.startswith(field + ":"):
                    return round(int(line.split()[1]) / 1024.0, 1)
    except OSError:
        pass
    return None


def device_used_mb() -> float | None:
    """Device-wide VRAM in use (nvidia-smi, read only), or None when it can't be read."""
    for exe in NVIDIA_SMI:
        try:
            out = subprocess.run([exe, "--query-gpu=memory.used", "--format=csv,noheader,nounits",
                                  "--id=0"], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            continue
        if out.returncode == 0:
            try:
                return float(out.stdout.strip().splitlines()[0])
            except (ValueError, IndexError):
                continue
    return None


def cut_reference(audio, rate: int, sentences: list[str]):
    """r01's first two sentences as a clip: (clip, text, note).

    The job has no word timings. Leading and trailing silence is dropped, the end of sentence two
    is estimated from its share of the characters, and the cut falls on the quietest 50 ms frame
    within +-1 s of that estimate. With two sentences or fewer the whole clip is used."""
    import numpy as np
    text = " ".join(sentences[:2])
    if len(sentences) <= 2:
        return audio, text, "r01 has two sentences or fewer: the whole clip"
    x = np.asarray(audio, dtype=np.float64)
    frame = max(1, int(CUT_FRAME_S * rate))
    n = len(x) // frame
    rms = np.sqrt((x[:n * frame].reshape(n, frame) ** 2).mean(axis=1)) if n else np.zeros(0)
    if n < 4 or rms.max() <= 0:
        return audio, text, "r01 too short to cut: the whole clip, with the first two sentences' text"
    voiced = np.nonzero(rms > rms.max() * 0.02)[0]
    first, last = int(voiced[0]), int(voiced[-1]) + 1
    share = sum(len(s) for s in sentences[:2]) / float(sum(len(s) for s in sentences))
    est = first + share * (last - first)
    lo = max(first + 1, int(est - CUT_SEARCH_S / CUT_FRAME_S))
    hi = min(last - 1, int(est + CUT_SEARCH_S / CUT_FRAME_S))
    if hi <= lo:
        lo, hi = max(first + 1, int(est) - 1), min(last - 1, int(est) + 1)
    k = lo + int(np.argmin(rms[lo:hi + 1]))
    end = min(len(audio), int((k + 0.5) * frame) + int(CUT_KEEP_TAIL_S * rate))
    start = max(0, first * frame - int(0.05 * rate))
    note = (f"r01 cut to its first two sentences by character share: estimated end "
            f"{est * CUT_FRAME_S:.2f} s, cut at the quietest frame, {end / rate:.2f} s of "
            f"{len(audio) / rate:.2f} s (no word timings; the cut is an estimate)")
    return audio[start:end], text, note


def is_cuda_fatal(exc: BaseException) -> bool:
    m = f"{type(exc).__name__}: {exc}".lower()
    return any(t in m for t in ("cuda error", "device-side assert", "cudaerror", "illegal memory access",
                                "cublas_status", "an illegal", "unspecified launch failure"))


def write_result(path: str, doc: dict) -> None:
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def run(job: dict, res: dict) -> None:
    t_start = time.time()
    # Offline, from the snapshot: nothing may reach the network (SPEC 17.5 prep 4).
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    snapshot = job.get("snapshot")
    if not snapshot or not os.path.isdir(snapshot):
        res["error"] = {"kind": "load", "message": f"the snapshot directory is missing: {snapshot!r}"}
        return
    import numpy as np
    import soundfile as sf
    import torch
    from qwen_tts import Qwen3TTSModel

    notes = res["notes"]
    seeds_note = "torch.manual_seed(seed) before each call; sampling kernels may still vary"
    ref = job["reference"]
    audio, rate = sf.read(ref["audio"], dtype="float32", always_2d=False)
    if audio.ndim > 1:
        audio = audio.mean(axis=-1)
    clip, ref_text, note = cut_reference(audio, int(rate), list(ref.get("sentences") or []))
    notes.append(note)
    notes.append(seeds_note)

    before_mb = device_used_mb()
    t0 = time.time()
    try:
        tts = Qwen3TTSModel.from_pretrained(snapshot, device_map="cuda:0", dtype=torch.bfloat16)
        torch.cuda.synchronize()
    except Exception as e:  # noqa: BLE001
        res["error"] = {"kind": "cuda_fatal" if is_cuda_fatal(e) else "load",
                        "message": f"{type(e).__name__}: {e}"}
        notes.append(traceback.format_exc(limit=6))
        return
    load_s = time.time() - t0
    res["times"].update({"load_s": round(load_s, 3), "jit_s": 0.0,
                         "first_start_s": round(time.time() - t_start, 3)})
    res["cuda"] = {"initialized": bool(torch.cuda.is_initialized()),
                   "params_on_cuda": all(p.is_cuda for p in tts.model.parameters())}
    res["ram"]["load_peak_mb"] = proc_status_mb("VmHWM")
    after_load_mb = device_used_mb()

    lang = LANGUAGES.get(str(job.get("language") or "en").lower(), job.get("language"))
    try:
        t0 = time.time()
        prompt = tts.create_voice_clone_prompt(ref_audio=(clip, int(rate)), ref_text=ref_text,
                                               x_vector_only_mode=False)
        torch.cuda.synchronize()
        notes.append(f"voice-clone prompt built in {time.time() - t0:.2f} s (not in any line's gen_s)")
        rate_out = None
        for line in job["lines"]:
            texts = line.get("pieces") or [line["text"]]
            torch.manual_seed(int(line["seed"]))
            torch.cuda.manual_seed_all(int(line["seed"]))
            parts, piece_recs, gen_total = [], [], 0.0
            for text in texts:
                t0 = time.time()
                wavs, sr = tts.generate_voice_clone(text=text, language=lang,
                                                    voice_clone_prompt=prompt,
                                                    non_streaming_mode=True)
                torch.cuda.synchronize()
                gen = time.time() - t0
                w = np.asarray(wavs[0], dtype=np.float32)
                parts.append(w)
                rate_out = int(sr)
                gen_total += gen
                piece_recs.append({"gen_s": round(gen, 3), "audio_s": round(len(w) / rate_out, 3)})
            wav = np.concatenate(parts)
            os.makedirs(os.path.dirname(line["out_wav"]) or ".", exist_ok=True)
            sf.write(line["out_wav"], wav, rate_out, format="WAV", subtype="PCM_24")
            rec = {"gen_s": round(gen_total, 3), "audio_s": round(len(wav) / rate_out, 3)}
            if line.get("pieces"):
                rec["pieces"] = piece_recs
            res["lines"][line["key"]] = rec
            if line.get("role") == "warmup":
                res["times"]["warmup_s"] = rec["gen_s"]
            res["sample_rate"] = rate_out
        res["ok"] = True
    except Exception as e:  # noqa: BLE001
        res["error"] = {"kind": "cuda_fatal" if is_cuda_fatal(e) else "generate",
                        "message": f"{type(e).__name__}: {e}"}
        notes.append(traceback.format_exc(limit=6))
        return
    finally:
        try:
            reserved = torch.cuda.max_memory_reserved() / 1048576.0
            ctx_mb = None
            if before_mb is not None and after_load_mb is not None:
                # device-wide delta across the context, minus what torch reserved at that point
                ctx_mb = max(0.0, after_load_mb - before_mb - torch.cuda.memory_reserved() / 1048576.0)
            res["vram"] = {"max_memory_reserved_mb": round(reserved, 1),
                           "context_mb": None if ctx_mb is None else round(ctx_mb, 1),
                           "peak_mb": round(reserved + (ctx_mb or 0.0), 1), "preallocated": False}
            if ctx_mb is None:
                notes.append("nvidia-smi could not be read: context_mb is null, peak_mb is reserved only")
        except Exception as e:  # noqa: BLE001
            notes.append(f"vram not measured: {type(e).__name__}: {e}")

    rest = float(job.get("rest_s") or 0)
    if rest > 0:
        time.sleep(rest)
    res["ram"]["steady_mb"] = proc_status_mb("VmRSS")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="spike_qwen3tts.py",
        description="Window 2 spike: Qwen3-TTS 1.7B Base in process (SPEC 17.5). Reads the job "
                    "tools/gpu_window.py wrote, renders its lines (g01 warm-up, then p01) with "
                    "voice cloning from r01's first two sentences, and writes the result JSON.")
    p.add_argument("--job", required=True, help="the spike_job JSON (schema 1)")
    p.add_argument("--result", required=True, help="where to write the result JSON (schema 1)")
    a = p.parse_args(argv)
    with open(a.job, encoding="utf-8") as f:
        job = json.load(f)
    res = {"schema": SCHEMA, "kind": "spike_result", "engine": "qwen3tts", "ok": False, "error": None,
           "model_rev": job.get("model_rev"), "times": {}, "lines": {}, "ram": {}, "notes": [],
           "source": {"repo": job.get("repo"), "commit": job.get("model_rev")}}
    signal.signal(signal.SIGTERM, _on_term)
    code = 0
    try:
        run(job, res)
    except Terminated:
        res["ok"] = False
        res["error"] = {"kind": "other", "message": "terminated by SIGTERM"}
        code = 143
    except BaseException as e:  # noqa: BLE001
        res["error"] = {"kind": "other", "message": f"{type(e).__name__}: {e}"}
        res["notes"].append(traceback.format_exc(limit=8))
        code = 1
    write_result(a.result, res)
    if code == 0 and not res["ok"]:
        code = 1
    return code


if __name__ == "__main__":
    sys.exit(main())
