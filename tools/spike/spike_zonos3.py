#!/usr/bin/env python
"""M0 window 2 spike for ZONOS3-Mini (SPEC 17.5): Zyphra's CUDA server, and the ggml-CUDA server.

Run by tools/gpu_window.py in the `zonos3` environment, two ways:

    <env>/bin/python -s tools/spike/spike_zonos3.py --server-argv --job <job.json>
    <env>/bin/python -s tools/spike/spike_zonos3.py --job <job.json> --result <result.json>

The first prints the server's command line as a JSON array on stdout. It touches no GPU and
imports nothing beyond the standard library. gpu_window.py starts that command through the server
shim (SPEC 8.14): its own process group, PDEATHSIG SIGTERM, the ownership marker, the lease fd,
and an environment built from nothing plus the `host_env` of setup/envs/zonos3/env.lock.json.
The second is the server's client. It waits for `GET /v2/health`, renders g01 (the warm-up) and
then p01 with `POST /v2/generate`, cloning from r01 (`speaker_audio_base64`), and writes the result
JSON (`read_result`'s contract), also after a failure. The client creates no CUDA context.

Written from the pinned code's own documentation and source (Zyphra/ZONOS3-Mini at the commit
env.lock.json records; every file read is in its `reviewed` list):
- `servers/sgl/scripts/serve.sh` runs `python -m zonos3_sgl --attention-backend fa --cache-type naive
  --host 127.0.0.1 --port 1919 --max-running-requests 2 --cuda-graph-max-bs 2
  --max-prefill-length 256 --memory-ratio 0.5 --tts-default-voices-dir <assets/default_voices>
  --steer-bundle <assets/steering/studio_bundle_mect60k_x10.json> --phoneme-rows <the release
  text rows>`, after sourcing `servers/sgl/scripts/env.sh`. The CUDA server here takes the same
  flags, except: the port, host and memory ratio come from the job; the model and its text rows
  are the local snapshot's (`lm/zonos3_mini`), never an hf:// download; the preset voices are not
  loaded (evaluation-only until upstream #9 answers the consent question; the spike clones r01).
- `env.sh`'s fixed settings are the lock's `host_env`, with FLA_TILELANG=0 and
  ZONOS3_USE_TRAINING_SONIC_EXPERTS=0 because its Hopper test (compute capability >= 9) is wrong
  for sm_120 (PLAN 7). Its path settings are set here, through `/usr/bin/env` at the head of the
  command line: `PATH` with `$CUDA_HOME/bin` first, as env.sh does, and every compile cache under
  the job's `cache_dir` (<app home>/cache/zonos3/). `MAX_JOBS` is the job's `compile_jobs`.
- The ggml-CUDA server (`servers/ggml`, `zonos3-server <backbone.gguf>`) is started as its launcher
  `scripts/start-zonos3.sh` starts it: the backbone, the default decoder `zac-keep2.gguf` first
  and `zac.gguf` beside it, and the speaker and reference encoders when present, with `--gpu`. Its
  backbone is the highest-precision `backbone-*.gguf` in the snapshot's `gguf/` (the `-edit`
  variant left out).
- `POST /v2/generate` (docs/api.md): `{"text", "language", "stream": false, "format": "pcm",
  "seed", "speaker_audio_base64"}` returns float32 little-endian mono PCM at
  `X-Audio-Sample-Rate` (44100, `zonos3.generation.SAMPLE_RATE`), with the seed used in `X-Seed`.
  A reference clip is at most `audio_max_seconds.reference` (60 s); a longer r01 is trimmed here.
  Upstream gives no advice to split long text (a generation holds up to about 10 minutes), so p01
  is one request unless the job gives pieces.

Overrides (job `overrides`): kind `flag` goes on the server's command line (`--attn fi` sets
`--attention-backend fi`); kind `env` reaches the server through the shim (the lock's `host_env`
must name it) and is only noted here.
"""
from __future__ import annotations

import argparse
import base64
import http.client
import json
import os
import signal
import sys
import time
import traceback

SCHEMA = 1
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENV_LOCK = os.path.join(REPO, "setup", "envs", "zonos3", "env.lock.json")
CUDA_SERVER, GGML_CUDA = "cuda_server", "ggml_cuda"
CUDA_HOME_DEFAULT = "/usr/local/cuda-12.8"      # SPEC 17.5 prep 3; env.sh's default
RELEASE_LM = "lm/zonos3_mini"                    # inside the snapshot (zonos3.utils.release)
TEXT_ROWS = "lm/zonos3_mini/text_rows/pause_tokens_s5000.pt"
STEER_BUNDLE = "assets/steering/studio_bundle_mect60k_x10.json"   # inside the code checkout
SAMPLE_RATE = 44100                              # zonos3.generation.SAMPLE_RATE, docs/api.md
REFERENCE_MAX_S = 60.0                           # generation.json audio_max_seconds.reference
LANGUAGES = {"en": "en_us"}                      # the job's language -> a server code
HEALTH_POLL_S = 1.0
REQUEST_TIMEOUT_S = 1800.0
# The ggml backbones by precision, highest first (servers/ggml/README.md: --quant f16, q8_0, ptq, qat).
GGML_PRECISION = ("f32", "f16", "bf16", "q8_0", "ptq", "qat")
CUDA_FATAL = ("cuda error", "cudaerror", "device-side assert", "cublas_status", "cudnn_status",
              "illegal memory access", "unspecified launch failure", "cuda out of memory",
              "cuda_error", "an illegal instruction")


class ClientError(Exception):
    """A failure with its `error.kind` (load, generate, server_error, cuda_fatal, other)."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="spike_zonos3.py",
        description="ZONOS3-Mini spike (SPEC 17.5). --server-argv prints the CUDA or ggml-CUDA "
                    "server's command line for the job as a JSON array (no GPU). Otherwise it is "
                    "the server's client: it renders the job's lines over HTTP and writes the "
                    "result JSON. Run in the zonos3 environment by tools/gpu_window.py.")
    p.add_argument("--job", required=True, help="the job JSON (spike_job, schema 1)")
    p.add_argument("--result", help="where the client writes the result JSON (also on failure)")
    p.add_argument("--server-argv", action="store_true",
                   help="print the server's command line as a JSON array and exit")
    a = p.parse_args(argv)
    if not a.server_argv and not a.result:
        p.error("--result is required unless --server-argv is given")
    return a


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_result(path, doc):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def env_lock():
    try:
        return read_json(ENV_LOCK)
    except (OSError, ValueError):
        return {}


def lock_source(lock):
    """The pinned code: the lock's project source as SPEC 17.6's {repo, commit}."""
    for s in lock.get("sources") or []:
        if isinstance(s, dict) and s.get("install") == "project":
            return {"repo": s.get("repo"), "commit": s.get("commit")}
    return None


def checkout_dir(lock):
    """<env>/src/<project>: where the build put the pinned code (sys.prefix is the environment)."""
    for s in lock.get("sources") or []:
        if isinstance(s, dict) and s.get("install") == "project":
            return os.path.join(sys.prefix, "src", str(s.get("name")))
    return os.path.join(sys.prefix, "src", "ZONOS3-Mini")


# ---------------------------------------------------------------------------------------------
# --server-argv
# ---------------------------------------------------------------------------------------------

def flag_overrides(job):
    """The job's `flag` overrides as (name, value) pairs, in order."""
    return [(str(o["name"]), str(o["value"])) for o in job.get("overrides") or []
            if isinstance(o, dict) and o.get("kind") == "flag"]


def env_prefix(job, lock, *, ld_library_path=False):
    """`/usr/bin/env NAME=value ...`: PATH with $CUDA_HOME/bin first (env.sh) and every compile
    cache under the job's cache_dir; the fixed settings come from the lock's host_env instead."""
    host_env = lock.get("host_env") or {}
    cuda_home = host_env.get("CUDA_HOME") or os.environ.get("CUDA_HOME") or CUDA_HOME_DEFAULT
    cache = job.get("cache_dir")
    if not cache or not os.path.isabs(cache):
        raise ValueError("the job has no absolute cache_dir: %r" % (cache,))
    path = os.environ.get("PATH") or "/usr/bin:/bin"
    out = ["/usr/bin/env",
           "PATH=%s/bin:%s" % (cuda_home, path),
           "MAX_JOBS=%d" % int(job.get("compile_jobs") or 4),
           "TILELANG_CACHE_DIR=%s/tilelang" % cache,
           "TVM_FFI_CACHE_DIR=%s/tvm-ffi" % cache,
           "FLASHINFER_WORKSPACE_BASE=%s/flashinfer" % cache,
           "CUTE_DSL_CACHE_DIR=%s/cute-dsl" % cache,
           "TORCH_EXTENSIONS_DIR=%s/torch-extensions" % cache]
    if ld_library_path:
        out.append("LD_LIBRARY_PATH=%s/lib64" % cuda_home)
    return out


def cuda_server_argv(job, lock):
    server = job.get("server") or {}
    snapshot = job.get("snapshot")
    if not snapshot:
        raise ValueError("the job has no snapshot directory")
    attn, extra = "fa", []
    for name, value in flag_overrides(job):
        if name in ("--attn", "--attention-backend"):
            attn = value
        else:
            extra += [name, value]
    ratio = server.get("memory_ratio")
    argv = env_prefix(job, lock) + [
        os.path.join(sys.prefix, "bin", "python"), "-s", "-m", "zonos3_sgl",
        "--model-path", os.path.join(snapshot, RELEASE_LM),
        "--phoneme-rows", os.path.join(snapshot, TEXT_ROWS),
        "--attention-backend", attn, "--cache-type", "naive",
        "--host", str(server.get("host") or "127.0.0.1"), "--port", str(int(server["port"])),
        "--max-running-requests", "2", "--cuda-graph-max-bs", "2", "--max-prefill-length", "256",
        "--memory-ratio", str(0.5 if ratio is None else float(ratio)),
        "--steer-bundle", os.path.join(checkout_dir(lock), STEER_BUNDLE)]
    return argv + extra


def ggml_backbone(gguf_dir):
    """The highest-precision backbone in gguf/: backbone-<quant>.gguf by GGML_PRECISION (the
    speech-edit variant left out), else None."""
    try:
        names = sorted(os.listdir(gguf_dir))
    except OSError:
        return None
    found = {}
    for n in names:
        if n.startswith("backbone-") and n.endswith(".gguf") and not n.endswith("-edit.gguf"):
            found[n[len("backbone-"):-len(".gguf")]] = os.path.join(gguf_dir, n)
    for quant in GGML_PRECISION:
        if quant in found:
            return found[quant]
    return found[sorted(found)[0]] if found else None


def ggml_server_argv(job, lock):
    server = job.get("server") or {}
    binary, gguf = server.get("binary"), server.get("gguf_dir")
    if not binary:
        raise ValueError("the job names no ggml-CUDA server binary (setup/envs/zonos3/ggml-build.json)")
    if not gguf:
        raise ValueError("the job names no gguf directory")
    backbone = ggml_backbone(gguf)
    if backbone is None:
        raise ValueError("no backbone-*.gguf in %s" % gguf)
    argv = env_prefix(job, lock, ld_library_path=True) + [
        str(binary), backbone, "--gpu",
        "--host", str(server.get("host") or "127.0.0.1"), "--port", str(int(server["port"]))]
    for name in ("zac-keep2.gguf", "zac.gguf"):          # the default decoder first (the launcher's)
        if os.path.isfile(os.path.join(gguf, name)):
            argv += ["--zac", os.path.join(gguf, name)]
    for flag, name in (("--spk-encoder", "spk-encoder.gguf"), ("--zac-encoder", "zac-encoder.gguf"),
                       ("--ssl-teacher", "ssl-teacher.gguf")):
        if os.path.isfile(os.path.join(gguf, name)):
            argv += [flag, os.path.join(gguf, name)]
    for name, value in flag_overrides(job):
        argv += [name, value]
    return argv


def server_argv(job):
    lock = env_lock()
    path = job.get("path")
    if path == CUDA_SERVER:
        return cuda_server_argv(job, lock)
    if path == GGML_CUDA:
        return ggml_server_argv(job, lock)
    raise ValueError("path %r is not %s or %s" % (path, CUDA_SERVER, GGML_CUDA))


# ---------------------------------------------------------------------------------------------
# the client
# ---------------------------------------------------------------------------------------------

def request(server, method, path, body=None, timeout=REQUEST_TIMEOUT_S):
    """(status, headers, body bytes). A dropped connection is a server_error (SPEC 17.5)."""
    conn = http.client.HTTPConnection(str(server.get("host") or "127.0.0.1"), int(server["port"]),
                                      timeout=timeout)
    try:
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {} if data is None else {"Content-Type": "application/json"}
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        return resp.status, {k.lower(): v for k, v in resp.getheaders()}, resp.read()
    except (http.client.RemoteDisconnected, http.client.IncompleteRead, ConnectionResetError,
            BrokenPipeError) as e:
        raise ClientError("server_error", "the connection dropped during %s %s: %s: %s"
                          % (method, path, type(e).__name__, e))
    finally:
        conn.close()


def wait_ready(server, deadline, notes):
    """Poll GET /v2/health until 200 {"status": "ok"} (the API starts only after the scheduler,
    the tokenizer and the detokenizer have loaded and acknowledged), or the deadline."""
    last = None
    while True:
        try:
            status, _, body = request(server, "GET", "/v2/health", timeout=10.0)
            if status == 200 and json.loads(body or b"null") == {"status": "ok"}:
                return time.time()
            last = "HTTP %d: %s" % (status, body[:200])
        except ClientError as e:
            last = str(e)
        except (OSError, ValueError) as e:      # refused while it loads, or a timeout
            last = "%s: %s" % (type(e).__name__, e)
        if time.monotonic() >= deadline:
            raise ClientError("load", "the server wasn't ready in time (last: %s)" % last)
        time.sleep(HEALTH_POLL_S)


def upstream_limits():
    """(native sample rate, longest reference clip in seconds) from the pinned code's own
    generation registry (zonos3.generation reads a JSON file; no torch), else the documented values."""
    try:
        from zonos3 import generation
        return int(generation.SAMPLE_RATE), float(generation.REFERENCE_AUDIO_MAX_SECONDS)
    except Exception:  # noqa: BLE001 - the documented values stand in
        return SAMPLE_RATE, REFERENCE_MAX_S


def reference_audio(job, out_dir, notes, max_s):
    """r01's WAV as base64; trimmed to ``max_s`` when longer (the server refuses more)."""
    ref = job["reference"]
    path = ref["audio"]
    duration = ref.get("duration_s")
    if isinstance(duration, (int, float)) and duration > max_s:
        import soundfile as sf
        data, rate = sf.read(path, dtype="float32", always_2d=False)
        data = data[: int(max_s * rate)]
        path = os.path.join(out_dir, "reference-trimmed.wav")
        sf.write(path, data, rate, subtype="PCM_24")
        notes.append("r01 lasts %.1f s: its first %.0f s were sent (the server's reference limit)"
                     % (duration, max_s))
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def generate(server, text, *, language, seed, speaker_b64):
    """One POST /v2/generate: (float32 samples, sample rate, X-Seed, seconds)."""
    import numpy as np
    body = {"text": text, "language": language, "stream": False, "format": "pcm",
            "seed": int(seed) % (2 ** 32), "speaker_audio_base64": speaker_b64}
    t0 = time.monotonic()
    try:
        status, headers, data = request(server, "POST", "/v2/generate", body)
    except ConnectionRefusedError as e:     # it answered /v2/health before: the server is gone
        raise ClientError("server_error", "the server refused /v2/generate after it was ready: %s" % e)
    except TimeoutError as e:
        raise ClientError("generate", "no response in %.0f s (a stall): %s" % (REQUEST_TIMEOUT_S, e))
    dt = time.monotonic() - t0
    if status >= 500:
        msg = data[:2000].decode("utf-8", "replace")
        kind = "cuda_fatal" if any(m in msg.lower() for m in CUDA_FATAL) else "server_error"
        raise ClientError(kind, "HTTP %d from /v2/generate: %s" % (status, msg))
    if status != 200:
        raise ClientError("generate", "HTTP %d from /v2/generate: %s"
                          % (status, data[:2000].decode("utf-8", "replace")))
    if headers.get("x-audio-format", "float32") != "float32" or len(data) % 4:
        raise ClientError("generate", "not float32 PCM (X-Audio-Format %r, %d bytes)"
                          % (headers.get("x-audio-format"), len(data)))
    rate = int(headers.get("x-audio-sample-rate") or upstream_limits()[0])
    audio = np.frombuffer(data, dtype="<f4").astype(np.float32)
    if audio.size == 0 or not np.isfinite(audio).all():
        raise ClientError("generate", "the audio is empty or not finite (%d samples)" % audio.size)
    return audio, rate, headers.get("x-seed"), dt


def run(job, result):
    import numpy as np
    import soundfile as sf

    notes = result["notes"]
    server = job.get("server") or {}
    if not server.get("port"):
        raise ClientError("other", "the job has no server")
    result["server"] = {k: server.get(k) for k in ("url", "port", "start", "memory_ratio")}
    for o in job.get("overrides") or []:
        if isinstance(o, dict) and o.get("kind") == "env":
            notes.append("override %s=%s reached the server through its environment (host_env)"
                         % (o.get("name"), o.get("value")))
    language = LANGUAGES.get(str(job.get("language") or "en"), str(job.get("language") or "en_us"))
    out_dir = job.get("out_dir") or os.path.dirname(os.path.abspath(job["lines"][0]["out_wav"]))
    os.makedirs(out_dir, exist_ok=True)

    started = server.get("started_at")
    wait_s = server.get("ready_timeout_s")
    deadline = time.monotonic() + (float(wait_s) if isinstance(wait_s, (int, float)) else 7200.0)
    ready_at = wait_ready(server, deadline, notes)
    if isinstance(started, (int, float)):
        first = round(ready_at - float(started), 3)
        result["times"].update(first_start_s=first, load_s=first)
        notes.append("first_start_s and load_s are the server's start to its first healthy answer: "
                     "the JIT compile can't be told apart from outside (jit_s is null); the second "
                     "start, with warm caches, shows the load alone")
    try:
        status, _, body = request(server, "GET", "/v2/capabilities", timeout=30.0)
        if status == 200:
            caps = json.loads(body)
            result["capabilities"] = {k: caps.get(k) for k in (
                "speaker_conditioning_type", "speaker_modes", "decoder", "decoders", "audio_codec",
                "max_tokens", "laci_languages")}
    except (ClientError, OSError, ValueError) as e:
        notes.append("GET /v2/capabilities failed: %s" % e)
    native_rate, reference_max_s = upstream_limits()
    result["sample_rate"] = native_rate

    speaker = reference_audio(job, out_dir, notes, reference_max_s)
    for line in job["lines"]:
        key = line["key"]
        pieces = line.get("pieces") or [line["text"]]
        if line["role"] == "passage" and not line.get("pieces"):
            notes.append("%s is one request: upstream gives no advice to split long text" % key)
        chunks, details, gen_total, rate = [], [], 0.0, None
        for i, piece in enumerate(pieces):
            audio, r, x_seed, dt = generate(server, piece, language=language, seed=line["seed"],
                                            speaker_b64=speaker)
            if rate is not None and r != rate:
                raise ClientError("generate", "%s: piece %d came at %d Hz, not %d" % (key, i, r, rate))
            rate = r
            chunks.append(audio)
            gen_total += dt
            details.append({"index": i, "chars": len(piece), "gen_s": round(dt, 3),
                            "audio_s": round(audio.size / r, 3), "x_seed": x_seed})
        audio = np.concatenate(chunks)
        os.makedirs(os.path.dirname(os.path.abspath(line["out_wav"])), exist_ok=True)
        sf.write(line["out_wav"], audio, rate, subtype="PCM_24")
        result["sample_rate"] = rate
        rec = {"gen_s": round(gen_total, 3), "audio_s": round(audio.size / rate, 3),
               "seed": int(line["seed"]) % (2 ** 32), "language": language}
        if line["role"] == "passage":
            rec.update(pieces=len(details), piece_details=details)
        else:
            rec["x_seed"] = details[0]["x_seed"]
            result["times"]["warmup_s"] = round(gen_total, 3)
        result["lines"][key] = rec
    result["ok"] = True


def client_main(args):
    job = read_json(args.job)
    lock = env_lock()
    path = job.get("path")
    result = {"schema": SCHEMA, "kind": "spike_result", "engine": "zonos3", "path": path,
              "ok": False, "error": None, "cuda": {"initialized": None, "params_on_cuda": None},
              "sample_rate": None,
              "times": {"first_start_s": None, "jit_s": None, "load_s": None, "warmup_s": None},
              "lines": {}, "vram": {"preallocated": True if path == CUDA_SERVER else None},
              "ram": {"load_peak_mb": None, "steady_mb": None},
              "source": lock_source(lock), "model_rev": job.get("model_rev"), "notes": []}
    if path == CUDA_SERVER:
        result["notes"].append("the CUDA server reserves its KV cache at start (--memory-ratio of "
                               "the free memory): VRAM is pre-allocated")

    def on_term(signum, _frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)
    code = 0
    try:
        run(job, result)
    except SystemExit as e:
        result["error"] = {"kind": "other", "message": "stopped by a signal (exit %s)" % e.code}
        code = int(e.code) if isinstance(e.code, int) else 1
    except ClientError as e:
        result["error"] = {"kind": e.kind, "message": str(e)}
        code = 1
    except BaseException as e:  # noqa: BLE001 - the result must be written whatever happened
        result["error"] = {"kind": "other", "message": "%s: %s" % (type(e).__name__, e),
                           "traceback": traceback.format_exc()[-4000:]}
        code = 1
    write_result(args.result, result)
    return code


def main(argv=None):
    args = parse_args(argv)
    if args.server_argv:
        try:
            argv_out = server_argv(read_json(args.job))
        except (OSError, ValueError, KeyError, TypeError) as e:
            print("spike_zonos3.py --server-argv: %s: %s" % (type(e).__name__, e), file=sys.stderr)
            return 1
        sys.stdout.write(json.dumps(argv_out) + "\n")
        return 0
    return client_main(args)


if __name__ == "__main__":
    sys.exit(main())
