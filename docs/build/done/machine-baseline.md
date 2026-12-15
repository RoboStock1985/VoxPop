# Done: machine-baseline

Ran SPEC §17.2's read-only machine baseline on the real machine and kept the dated research note,
`docs/research/2026-12-10-machine-baseline.md`. No code changed. Nothing created a CUDA context,
touched the GPU lease, loaded a model or called a paid API.

## What was built
- **The note**, written by `tools/gpu_window.py machine-baseline` (built by `window-baseline-kit`)
  at 2026-12-10T11:42:15Z:
  - 13 sections in §17.2's order, with 30 checks: 29 measured and 1 `not_measurable`. The one is
    the CUDA sysmem fallback policy: no command reads it, and the owner's reading wasn't given.
  - Each check keeps its command (the whole PowerShell script, or the shell line) and its raw
    output, through `redact.redact_text`. The filter had nothing to replace, and a scan for key-
    and token-like strings found none.
  - `/usr/local/cuda-12.8`: **present, but with no `nvcc`**.
- **A hand-written "Reading" section** at the end, marked as not tool output. It compares the
  results with PLAN §5.4, and gives a few extra read-only commands, with their output, showing
  what `cuda-12.8` holds.

## Key facts (2026-12-10)
- **System.**
  - Windows 11 Home 26200.9974 (25H2). WSL 2.7.8.0, kernel 6.18.33.1, Ubuntu 26.04 LTS.
  - `.wslconfig`: `memory=28GB`, `swap=16GB`.
  - ffmpeg 8.0.1, uv 0.11.21.
- **GPU.**
  - RTX 5090, 32,607 MiB, driver 610.62, CUDA UMD 13.3.
  - At 11:42Z: P8, 0 %, 3,387 MiB used, 24 °C, 31 W.
  - One compute context was on the card: a Windows `python.exe` from uv's `cpython-3.12.13` (PID
    427372).
- **Disk.** C: has 516.5 GB (481.1 GiB) free. Ubuntu's `ext4.vhdx` is 306.6 GiB.
- **CUDA.**
  - `cuda-12.8` has the 12.x runtime libraries but no `nvcc`; `cuda-nvcc-12-8` isn't installed.
  - nvcc 13.3.33 is in `cuda-13.3`, and `/usr/local/cuda` points to 13.3.
- **Display driver.**
  - No `Display` events, so no TDR 4101, in 180 days.
  - 584 `nvlddmkm` events. The newest Id 13 burst was on 2026-07-11; since then there has been
    one Id 153, on 2026-09-25.
  - The 5,471 `LiveKernelEvent` entries are one fixed bundle, re-sent about every four hours.
    The only dump is still the one from 18 June.
  - This corrects `window-baseline-kit`'s "display-driver trouble is frequent" reading.
- **Ports.** Nothing listens on VoxPop's ports (8680–8685, 8690–8696) on either side.
- **Kernel log.** `dmesg` and `/dev/kmsg` are readable, and `dmesg_restrict` is 0.
- **Model cache.** 9 models, all verified, 59.8 GB.

## Files
- `docs/research/2026-12-10-machine-baseline.md` (new)
- `docs/build/spec-errata/machine-baseline.md` (new, 8 items)

## Tests (2026-12-10)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py machine-baseline`:
  **exit 0**, in 19 s. It printed "wrote /mnt/c/repos/VoxPop/docs/research/2026-12-10-machine-baseline.md:
  13 sections, 30 checks, 29 measured, 1 not_measurable".
- **A second run on the same UTC day is refused** with exit 2 (`note_exists`), by design. To
  re-check, add `--out <scratch file>`. `--force` rewrites the note and drops the hand-written
  section.
- No code changed, so no unit tests were re-run.

## Acceptance: met
The note holds all 13 §17.2 checks, in order. Each has its command and redacted raw output, or
`not_measurable` with the reason; only the sysmem fallback policy is `not_measurable`.

## Decisions
See `docs/build/spec-errata/machine-baseline.md`. The main ones:
- The three `nvidia-smi` probes ran, although this unit is non-gpu. They are NVML reads, with no
  CUDA context.
- The sysmem fallback policy is `not_measurable`, because the owner was away.
- `nvidia-smi -q`'s process list (26 processes, with paths) is kept raw.
- The reading section was added by hand at the end. The tool's record is untouched.
- The `LiveKernelEvent` entries are read as re-sends, as in PLAN §5.4, not as new resets.

## Follow-ups from dependencies (`window-baseline-kit`)
- **"Run `machine-baseline`, adding `--sysmem-fallback` if the owner has given it": done**,
  without the flag. The owner hasn't given the reading.
- **"The three `nvidia-smi` probes have never run for real": done.** All three were measured
  through interop, with exit 0: `nvidia-smi.exe -q` (about 410 lines), its `--query-gpu`, and
  WSL's `/usr/lib/wsl/lib/nvidia-smi`.
- **"The note is named by the UTC date; `--force` is needed to redo it":** noted under Tests.
- **Left:** the items for `window1-steps`, the version record (§10.10.5) and the owner. They stay
  with those owners, as `window-baseline-kit`'s done file assigns them.

## Follow-ups
- **`w1-preflight-baseline` (window 1's idle check):**
  - At 11:42Z a Windows `python.exe` (uv's `cpython-3.12.13`, PID 427372) held a compute context
    on the card. Identify it before the window, and never kill it.
  - If the owner has given the sysmem reading by then, pass `--sysmem-fallback` to the §17.2
    re-run.
- **`w2-env-zonos3` and `w2-build-zonos3-ggml`:** `/usr/local/cuda-12.8` has no `nvcc`. Build with
  nvcc 13.3 (`/usr/local/cuda-13.3`). If 12.8 is really required, ask the owner to install
  `cuda-nvcc-12-8`, which is a system change.
- **The owner, for PLAN §5.4:**
  - Cite this note there.
  - Correct "12.8 and 13.3 already at `/usr/local`, so ZONOS3 needs no system change": 12.8 has
    no compiler.
  - Update C:'s free space: 516.5 GB on 2026-12-10.
  - Read NVIDIA Control Panel's "CUDA - Sysmem Fallback Policy", globally and for any program
    entry, for window 1's re-run.
  - The note keeps `nvidia-smi -q`'s process list (26 desktop and system programs, with their
    paths). Trim it before sharing the repo publicly, if you want to.
