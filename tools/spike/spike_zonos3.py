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

The client also reads the server's log (`server.log` beside the job file, where gpu_window.py puts
it) while it waits for health and for each reply. ZONOS3's launcher waits forever for the
scheduler's acknowledgement (servers/sgl `launch.py`), so a scheduler that dies while it starts (a
failed JIT compile, or FlashInfer refusing head_dim 32 during CUDA-graph capture, 2026-12-16)
would otherwise hold the client until the step's cap. multiprocessing's "Process <name>:" and
traceback there end the wait at once: `cuda_fatal` when the traceback shows a fatal CUDA error,
else `load` while starting and `generate` during a request. So does one of the server's spawned
workers exiting without a traceback (sgl-kernel's FA3 exits from C), seen through /proc.

The CUDA server's JIT compiles get a working toolchain on this machine (see `jit_toolchain`):
`NVCC_CCBIN` when CUDA 12.8's nvcc refuses the default g++, a VoxPop-owned toolkit view with
crt/math_functions.h patched for glibc 2.41+, and `TVM_FFI_CUDA_ARCH_LIST` from the job's arch.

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
import re
import signal
import sys
import threading
import time
import traceback

SCHEMA = 1
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENV_LOCK = os.path.join(REPO, "setup", "envs", "zonos3", "env.lock.json")
GGML_BUILD = os.path.join(REPO, "setup", "envs", "zonos3", "ggml-build.json")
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
# The server's log: gpu_window.py writes the server's stdout and stderr to server.log beside the
# job file. A server subprocess that dies of an unhandled exception prints multiprocessing's
# "Process <name>:" and then its traceback there.
SERVER_LOG = "server.log"
CHILD_DIED = re.compile(r"^Process ([^\s:]+):\s*$")
TRACEBACK = "Traceback (most recent call last):"
LOG_POLL_S = 1.0
LOG_TAIL_CHARS = 262144


class ServerWatch:
    """The server's log, read as it grows, for a subprocess that died (ZONOS3's launcher then
    waits forever for the dead scheduler's acknowledgement, servers/sgl launch.py, and a request
    in flight never gets its reply). ``poll`` returns ``(kind, message)`` once one has died, else
    None. ``kind`` is ``cuda_fatal`` when the traceback shows a fatal CUDA error (an out-of-memory
    line isn't one), else the caller's (``load`` while starting, ``generate`` during a request)."""

    def __init__(self, path, port=None, proc_root="/proc"):
        self.path = path
        self.pos = 0
        self.text = ""
        self.found = None
        self.port = None if port is None else str(int(port))
        self.proc_root = proc_root
        self.children = {}                 # pid -> start ticks: the server's spawned workers

    # A worker can also die without a traceback: sgl-kernel's FA3 launcher prints "CUDA error
    # (...): no kernel image ..." and exits from C (2026-12-16 run 3). So the server's own spawned
    # workers (direct children of `python -m zonos3_sgl ... --port <port>` started by
    # multiprocessing.spawn) are watched too: one seen running that has gone or is a zombie died.
    def _stat(self, pid):
        try:
            with open(os.path.join(self.proc_root, str(pid), "stat"), encoding="utf-8",
                      errors="replace") as f:
                text = f.read()
            fields = text[text.rfind(")") + 2:].split()
            return int(fields[1]), fields[0], int(fields[19])     # ppid, state, start ticks
        except (OSError, ValueError, IndexError):
            return None

    def _cmdline(self, pid):
        try:
            with open(os.path.join(self.proc_root, str(pid), "cmdline"), "rb") as f:
                return f.read().decode("utf-8", "replace").split("\0")
        except OSError:
            return []

    def _scan_children(self):
        if self.port is None:
            return
        try:
            pids = [int(n) for n in os.listdir(self.proc_root) if n.isdigit()]
        except OSError:
            return
        server = None
        for pid in pids:
            args = self._cmdline(pid)
            if "zonos3_sgl" in args and "-m" in args and "--port" in args:
                i = args.index("--port")
                if i + 1 < len(args) and args[i + 1] == self.port:
                    server = pid
                    break
        if server is None:
            return
        for pid in pids:
            st = self._stat(pid)
            if (st and st[0] == server and st[1] not in ("Z", "X") and pid not in self.children
                    and any("multiprocessing.spawn" in a for a in self._cmdline(pid))):
                self.children[pid] = st[2]

    def _gone(self):
        for pid, ticks in sorted(self.children.items()):
            st = self._stat(pid)
            if st is None or st[2] != ticks or st[1] in ("Z", "X"):
                return pid
        return None

    def _cuda_lines(self):
        return [ln.strip() for ln in self.text.splitlines()
                if any(m in ln.lower() for m in CUDA_FATAL) and "out of memory" not in ln.lower()]

    def _read(self):
        if not self.path:
            return
        try:
            with open(self.path, "rb") as f:
                f.seek(self.pos)
                data = f.read()
                self.pos = f.tell()
        except OSError:
            return
        if data:
            self.text = (self.text + data.decode("utf-8", "replace"))[-LOG_TAIL_CHARS:]

    def _death(self):
        lines = self.text.splitlines()
        for i in range(len(lines) - 1):
            m = CHILD_DIED.match(lines[i])
            if m and lines[i + 1].strip() == TRACEBACK:
                return m.group(1), lines[i + 1:i + 200]
        return None

    def poll(self, kind):
        if self.found is not None:
            return self.found
        self._read()
        death = self._death()
        if death is None:
            gone = self._gone()
            self._scan_children()
            if gone is None:
                return None
            time.sleep(2.0)                # let its last words reach the log
            self._read()
            cuda = self._cuda_lines()
            message = "the server's worker process %d exited without a traceback" % gone
            if cuda:
                kind = "cuda_fatal"
                message += ": %s" % cuda[-1][:300]
            self.found = (kind, message)
            return self.found
        time.sleep(2.0)                    # let the traceback finish
        self._read()
        name, tb = self._death() or death
        last = ""
        for line in tb[1:]:
            if line and not line[0].isspace() and not line.startswith(
                    ("Traceback", "During handling", "The above exception")):
                last = line.strip()
                break
        cuda = [ln for ln in tb if any(m in ln.lower() for m in CUDA_FATAL)
                and "out of memory" not in ln.lower()]
        message = "the server's subprocess %s died: %s" % (name, (last or "(no exception line)")[:600])
        if cuda:
            kind = "cuda_fatal"
            if cuda[-1].strip() not in message:
                message += " [%s]" % cuda[-1].strip()[:300]
        self.found = (kind, message)
        return self.found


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


# The JIT toolchain (decided by Claude, 2026-12-16; docs/build/spec-errata/w2-spike-zonos3-cuda.md).
# The server JIT-compiles kernels at its first start (ZONOS3's own tvm-ffi kernel; FlashInfer's for
# shapes its jit-cache wheel lacks, such as head_dim 32) with $CUDA_HOME/bin/nvcc: CUDA 12.8, the
# lock's (torch is cu128). On this machine 12.8's nvcc fails twice: its host_config.h refuses gcc
# later than 14 (the default is 15), and its crt/math_functions.h declares sinpi, cospi and rsqrt
# without the noexcept that glibc 2.41+ gives them. So, only when each is so, the server gets:
# - NVCC_CCBIN: the newest /usr/bin/g++-<n> that 12.8 accepts;
# - CUDA_HOME: a VoxPop-owned view of the toolkit, <cache_dir>/cuda-shim/<cuda-x.y>/, of symlinks to
#   every file but crt/math_functions.h, which is a copy patched with CUDA 13.3's own glibc guards
#   (nvcc finds its headers through the directory it was started from, so the view's nvcc uses it).
# Nothing outside VoxPop's own folders changes. The view is rebuilt when the source header changes.
SHIM_DIR = "cuda-shim"
SHIM_STAMP = "voxpop-shim.json"
SHIM_PATCH = 1
GLIBC_GUARDS = """
/* VoxPop shim (tools/spike/spike_zonos3.py): CUDA 13.3's own glibc guards. glibc 2.41+ declares
   sinpi and cospi (2.42+ rsqrt) noexcept; CUDA 12.8's declarations lack the specifier. */
#if defined(__GNUC__) && !defined(__ANDROID__) && !defined(__QNX__) && !defined(__APPLE__) && !defined(__HORIZON__)
#  include <features.h>
#  if __GLIBC_PREREQ(2,41) && (__GLIBC_USE_ISOC23 || defined(__STDC_WANT_IEC_60559_FUNCS_EXT__))
#    define __NV_GLIBC_PROVIDES_IEC_60559_FUNCS 1
#  else
#    define __NV_GLIBC_PROVIDES_IEC_60559_FUNCS 0
#  endif
#  if __GLIBC_PREREQ(2,42)
#    define _NV_GLIBC_VERSION_GE_2_42 1
#  endif
#else
#  define __NV_GLIBC_PROVIDES_IEC_60559_FUNCS 0
#endif
#if defined(_NV_GLIBC_VERSION_GE_2_42)
#  define _NV_RSQRT_SPECIFIER noexcept(true)
#else
#  define _NV_RSQRT_SPECIFIER
#endif
#if __NV_GLIBC_PROVIDES_IEC_60559_FUNCS
#  define __NV_IEC_60559_FUNCS_EXCEPTION_SPECIFIER __THROW
#else
#  define __NV_IEC_60559_FUNCS_EXCEPTION_SPECIFIER
#endif
"""


def glibc_version():
    """(major, minor) of this glibc, or None."""
    try:
        return tuple(int(x) for x in os.confstr("CS_GNU_LIBC_VERSION").split()[1].split(".")[:2])
    except (ValueError, IndexError, OSError, AttributeError):
        return None


def _header(cuda_home, name):
    """<cuda_home>/include/<name> as text, and the include directory's real path."""
    inc = os.path.realpath(os.path.join(cuda_home, "include"))
    with open(os.path.join(inc, name), encoding="utf-8", errors="replace") as f:
        return f.read(), inc


def patch_math_functions(text):
    """crt/math_functions.h with CUDA 13.3's glibc guards; ValueError if a declaration isn't there."""
    subs = [(r"(#define __MATH_FUNCTIONS_H__\n)", lambda m: m.group(1) + GLIBC_GUARDS)]
    for ret, name, arg in (("double", "rsqrt", "double"), ("float", "rsqrtf", "float")):
        subs.append((r"(__device_builtin__ %s +%s\(%s x\));" % (ret, name, arg),
                     lambda m: m.group(1) + " _NV_RSQRT_SPECIFIER;"))
        subs.append((r"__func__\(%s %s\(%s a\)\);" % (ret, name, arg),
                     lambda m, r=ret, n=name, a=arg: "__func__(%s %s(%s a) _NV_RSQRT_SPECIFIER);"
                     % (r, n, a)))
    for ret, name, arg in (("double", "sinpi", "double"), ("float", "sinpif", "float"),
                           ("double", "cospi", "double"), ("float", "cospif", "float")):
        subs.append((r"(__device_builtin__ %s +%s\(%s x\));" % (ret, name, arg),
                     lambda m: m.group(1) + " __NV_IEC_60559_FUNCS_EXCEPTION_SPECIFIER;"))
        subs.append((r"(__func__\(%s %s\(%s a\)\);)" % (ret, name, arg),
                     lambda m: "#if ! __NV_GLIBC_PROVIDES_IEC_60559_FUNCS\n%s\n#endif" % m.group(1)))
    for pattern, repl in subs:
        text, n = re.subn(pattern, repl, text, count=1)
        if n != 1:
            raise ValueError("crt/math_functions.h has no %r to patch" % pattern)
    return text


def _mirror(src, dest, keep_real):
    """``dest``: a directory of symlinks to every entry of ``src``, except the names in
    ``keep_real``, which the caller fills."""
    os.makedirs(dest)
    for name in sorted(os.listdir(src)):
        if name not in keep_real:
            os.symlink(os.path.join(src, name), os.path.join(dest, name))


def cuda_shim(cuda_home, cache_dir):
    """The toolkit view for ``cuda_home`` under ``cache_dir`` (built or reused), or None when its
    math_functions.h already matches this glibc."""
    text, inc = _header(cuda_home, os.path.join("crt", "math_functions.h"))
    libc = glibc_version()
    if "__NV_GLIBC_PROVIDES_IEC_60559_FUNCS" in text or libc is None or libc < (2, 41):
        return None
    import hashlib
    src = os.path.realpath(cuda_home)
    stamp = {"schema": 1, "source": src, "patch": SHIM_PATCH,
             "header_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
    dest = os.path.join(cache_dir, SHIM_DIR, os.path.basename(src))
    try:
        if read_json(os.path.join(dest, SHIM_STAMP)) == stamp:
            return dest
    except (OSError, ValueError):
        pass
    target = os.path.relpath(os.path.dirname(inc), src)        # targets/x86_64-linux
    if target.startswith(".."):
        raise ValueError("%s/include isn't inside the toolkit (%s)" % (cuda_home, inc))
    import shutil
    tmp = "%s.tmp-%d" % (dest, os.getpid())
    if os.path.lexists(tmp):
        shutil.rmtree(tmp)
    _mirror(src, tmp, {"bin", "include", target.split(os.sep)[0]})
    _mirror(os.path.join(src, "bin"), os.path.join(tmp, "bin"), set())
    parts = target.split(os.sep)
    for i in range(1, len(parts)):                              # targets/ above x86_64-linux/
        _mirror(os.path.join(src, *parts[:i]), os.path.join(tmp, *parts[:i]), {parts[i]})
    _mirror(os.path.join(src, target), os.path.join(tmp, target), {"include"})
    _mirror(inc, os.path.join(tmp, target, "include"), {"crt"})
    _mirror(os.path.join(inc, "crt"), os.path.join(tmp, target, "include", "crt"),
            {"math_functions.h"})
    with open(os.path.join(tmp, target, "include", "crt", "math_functions.h"), "w",
              encoding="utf-8", newline="\n") as f:
        f.write(patch_math_functions(text))
    os.symlink(os.path.join(target, "include"), os.path.join(tmp, "include"))
    with open(os.path.join(tmp, SHIM_STAMP), "w", encoding="utf-8") as f:
        json.dump(stamp, f, indent=2, sort_keys=True)
    if os.path.lexists(dest):
        shutil.rmtree(dest)
    os.replace(tmp, dest)
    return dest


def nvcc_host_compiler(cuda_home):
    """A g++ that ``cuda_home``'s nvcc accepts, when the default one is newer than its
    host_config.h allows: the newest /usr/bin/g++-<n> at or below the limit; else None."""
    import subprocess
    try:
        text, _ = _header(cuda_home, os.path.join("crt", "host_config.h"))
    except OSError:
        return None
    m = re.search(r"#if __GNUC__ > (\d+)[^\n]*\n\s*#error -- unsupported GNU version", text)
    if not m:
        return None
    limit = int(m.group(1))
    try:
        out = subprocess.run(["g++", "-dumpversion"], capture_output=True, text=True, timeout=30)
        default = int(out.stdout.strip().split(".")[0])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if default <= limit:
        return None
    for major in range(limit, limit - 4, -1):
        path = "/usr/bin/g++-%d" % major
        if os.access(path, os.X_OK):
            return path
    return None


def jit_toolchain(cuda_home, cache_dir):
    """(the CUDA_HOME the server gets, {name: value} more for its environment, notes)."""
    env, notes = {}, []
    ccbin = nvcc_host_compiler(cuda_home)
    if ccbin:
        env["NVCC_CCBIN"] = ccbin
        notes.append("NVCC_CCBIN=%s: %s's nvcc refuses the default g++" % (ccbin, cuda_home))
    shim = cuda_shim(cuda_home, cache_dir)
    if shim:
        notes.append("CUDA_HOME=%s: %s with crt/math_functions.h patched for glibc %s"
                     % (shim, cuda_home, ".".join(map(str, glibc_version() or ()))))
        cuda_home = shim
    return cuda_home, env, notes


def env_prefix(job, lock, *, ld_library_path=False, jit_fix=False, cuda_home=None):
    """`/usr/bin/env NAME=value ...`: PATH with $CUDA_HOME/bin first (env.sh) and every compile
    cache under the job's cache_dir; the fixed settings come from the lock's host_env instead.
    ``jit_fix``: the CUDA server's JIT toolchain (``jit_toolchain``) where this machine needs it.
    ``cuda_home``: the toolkit to use instead of the lock's (the ggml server's build toolkit)."""
    host_env = lock.get("host_env") or {}
    cuda_home = (cuda_home or host_env.get("CUDA_HOME") or os.environ.get("CUDA_HOME")
                 or CUDA_HOME_DEFAULT)
    cache = job.get("cache_dir")
    if not cache or not os.path.isabs(cache):
        raise ValueError("the job has no absolute cache_dir: %r" % (cache,))
    extra = []
    if jit_fix:
        cuda_home, more, notes = jit_toolchain(cuda_home, cache)
        if cuda_home != (host_env.get("CUDA_HOME") or CUDA_HOME_DEFAULT):
            extra.append("CUDA_HOME=%s" % cuda_home)
        # tvm-ffi (ZONOS3's own kernels) asks `nvidia-smi` for the card's arch; WSL keeps it in
        # /usr/lib/wsl/lib, off the server's PATH, and tvm-ffi's fallback builds sm_70 code only
        # ("no kernel image is available" on sm_120, 2026-12-16 run 2). The job's arch, given.
        arch = str(job.get("cuda_arch") or "")
        if re.fullmatch(r"\d{2,3}", arch):
            more["TVM_FFI_CUDA_ARCH_LIST"] = "%s.%s" % (arch[:-1], arch[-1])
            notes.append("TVM_FFI_CUDA_ARCH_LIST=%s.%s: tvm-ffi can't find nvidia-smi under WSL"
                         % (arch[:-1], arch[-1]))
        extra += ["%s=%s" % kv for kv in sorted(more.items())]
        for note in notes:
            print("spike_zonos3.py --server-argv: %s" % note, file=sys.stderr)
    path = os.environ.get("PATH") or "/usr/bin:/bin"
    out = ["/usr/bin/env", *extra,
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
    argv = env_prefix(job, lock, jit_fix=True) + [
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


def ggml_cuda_home():
    """The toolkit the ggml server was built with (setup/envs/zonos3/ggml-build.json:
    ``build_cuda_home``, else ``toolchain.cuda_home``), or None. The server links that toolkit's
    libcudart/libcublas (CUDA 13.3 on this machine, since 12.8's nvcc can't compile on glibc 2.43,
    2026-12-15), so its LD_LIBRARY_PATH names it rather than the lock's CUDA_HOME (12.8)."""
    try:
        build = read_json(GGML_BUILD)
    except (OSError, ValueError):
        return None
    if not isinstance(build, dict):
        return None
    home = build.get("build_cuda_home") or (build.get("toolchain") or {}).get("cuda_home")
    return str(home) if home and os.path.isdir(str(home)) else None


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
    cuda_home = ggml_cuda_home()
    if cuda_home:
        print("spike_zonos3.py --server-argv: LD_LIBRARY_PATH=%s/lib64: the toolkit the ggml server "
              "was built with (ggml-build.json)" % cuda_home, file=sys.stderr)
    argv = env_prefix(job, lock, ld_library_path=True, cuda_home=cuda_home) + [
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


def wait_ready(server, deadline, notes, watch=None):
    """Poll GET /v2/health until 200 {"status": "ok"} (the API starts only after the scheduler,
    the tokenizer and the detokenizer have loaded and acknowledged), or the deadline; a server
    subprocess that died meanwhile ends the wait at once (``watch``)."""
    last = None
    while True:
        died = watch.poll("load") if watch is not None else None
        if died is not None:
            raise ClientError(*died)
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


def watched_request(server, method, path, body, watch):
    """``request`` in a daemon thread, while ``watch`` reads the server's log: a server
    subprocess that dies during the request ends the wait (the reply would never come)."""
    if watch is None:
        return request(server, method, path, body)
    box = {}

    def call():
        try:
            box["value"] = request(server, method, path, body)
        except BaseException as e:  # noqa: BLE001 - re-raised in the caller's thread
            box["error"] = e

    t = threading.Thread(target=call, name="zonos3-request", daemon=True)
    t.start()
    while True:
        t.join(LOG_POLL_S)
        if not t.is_alive():
            break
        died = watch.poll("generate")
        if died is not None:
            raise ClientError(*died)
    if "error" in box:
        raise box["error"]
    return box["value"]


def generate(server, text, *, language, seed, speaker_b64, watch=None):
    """One POST /v2/generate: (float32 samples, sample rate, X-Seed, seconds)."""
    import numpy as np
    body = {"text": text, "language": language, "stream": False, "format": "pcm",
            "seed": int(seed) % (2 ** 32), "speaker_audio_base64": speaker_b64}
    t0 = time.monotonic()
    try:
        status, headers, data = watched_request(server, "POST", "/v2/generate", body, watch)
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


def run(job, result, log_path=None):
    import numpy as np
    import soundfile as sf

    notes = result["notes"]
    server = job.get("server") or {}
    watch = ServerWatch(server.get("log") or log_path, server.get("port"))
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
    ready_at = wait_ready(server, deadline, notes, watch)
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
                                            speaker_b64=speaker, watch=watch)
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
        run(job, result, os.path.join(os.path.dirname(os.path.abspath(args.job)), SERVER_LOG))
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
