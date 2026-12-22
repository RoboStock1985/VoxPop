# Done: w1-preflight-baseline

GPU window 1's request note, its `preflight` and its `idle_baseline` (SPEC §17.1, §17.4; M0-PLAN
G1, D10–D12). The unit ran first on 2026-12-15 and stopped as blocked: RoboStock's worker held a
CUDA context. It finished on 2026-12-16 under the owner's reply, "Let VoxPop run alongside it."

## What was built and run

- **The request note:** `docs/research/2026-12-15-gpu-window-1-request.md`, updated for window
  `20261216-w1`. It has:
  - the steps with their estimates, the owner's tasks, and what happens on an incident;
  - the go-ahead question, the standing permissions quoted verbatim, and the owner's 2026-12-16
    reply with its question and the RoboStock conditions;
  - the status of 2026-12-16 (G1 readings, the preflight checks, the idle-baseline table) and of
    2026-12-15 (kept as history).
- **G1, read-only,** 14:44–14:59 UTC. RoboStock's worker (PID 31760, the only compute-only
  context) was allowed while idle, as the owner decided.
  - Memory 2.7–3.0 GB. The median utilisation per 5-sample check was 0–14 %, which is desktop
    noise at P8.
  - Nothing else ran in WSL.
  - ChapterStream's backend and Ollama were running, with no context on the card (errata 7).
  - Each step started straight after a passing check.
- **`preflight`: pass,** 14:57:10–14:58:56 UTC.
  - The go-ahead: `VOXPOP_GPU_WINDOW=20261216` and the reply.
  - No VoxPop process; the lease free; the kernel log readable.
  - The card idle by D11.
  - `chatterbox` full envcheck passed (9 checks, 63 s); `nq` full envcheck passed (9 checks, 19 s,
    10 weight files re-hashed).
  - The kit: D13 built-in, since there is no owner kit.
  - §17.2 re-run: 29 of 30 checks measured. The one not measured is the sysmem fallback policy,
    which the owner hasn't read yet.
- **`idle_baseline`: pass,** 14:59:53–15:02:02 UTC. It held the real lease, and all 120 samples
  came from the `-lms` stream.
  - `{"used_mb": 2676, "util_p95_pct": 18.0, "driver_version": "617.68", "measured_at":
    "2026-12-16T15:02:01.700Z"}`, in `window.json`.
  - The same value is in `gpu.idle_baseline` of `/home/david/.local/share/voxpop/db/voxpop.db`
    (`written: true`, no previous value).
  - **It includes RoboStock's idle context** (errata 9).
- **Evidence:** `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w1\`: `window.json`,
  `preflight\` (step.json, the two envcheck files, machine-baseline.json) and `idle_baseline\`.
- **Afterwards:** the lease file had no lock, and no VoxPop process was left. No CUDA context was
  created, no model was loaded, and no other app's process was touched.

## Files

- `docs/research/2026-12-15-gpu-window-1-request.md` (owned; updated)
- `docs/build/spec-errata/w1-preflight-baseline.md` (items 1–11)
- `docs/build/done/w1-preflight-baseline.md` (this file)

No code changed.

## Tests

The commands were run from Git Bash on 2026-12-16, with `$(date -u +%Y%m%d)` = `20261216`:

- `... gpu_window.py run --window 20261216-w1 --plan w1 --only preflight --reply "Let VoxPop run
  alongside it." --reply-at 2026-12-16T14:45:00.000Z` gave exit 0, "preflight pass".
  - `--reply` and `--reply-at` are added to the listed command, as window1-steps' follow-up asks.
- `... gpu_window.py run --window 20261216-w1 --plan w1 --only idle_baseline` gave exit 0,
  "idle_baseline pass".

## Decisions (Claude, owner to review; details in the errata)

- The reply recorded is the owner's 2026-12-16 sentence, not the 2026-12-15 one (errata 4).
- Under the owner's decision, RoboStock's idle context is allowed. Single samples up to 25 % at P8
  are desktop noise; G1 is judged on the median of 5 samples (errata 3, 8).
- ChapterStream's backend and Ollama hold no context, so they don't block the no-CUDA steps. This
  follows §10.8.5's `memory` residency (errata 7).
- The baseline is stored even though RoboStock's context is in it. Re-measure later (errata 9).
- The `chatterbox` envcheck has no weights check. That was recorded, not treated as a failure
  (errata 10).
- The request note keeps its 2026-12-15 name (errata 11).

## Follow-ups

- **Done from the dependencies:**
  - machine-baseline: "identify the uv `cpython-3.12.13` python.exe": it is RoboStock's
    worker. It wasn't killed.
  - window1-steps:
    - run `--only preflight` with `--reply`, then `--only idle_baseline`;
    - check `idle_baseline`'s sources: `stream` 120, `query` 0, so `-lms` flushes through
      interop;
    - note the real `envcheck --mode full` durations: 63 s for `chatterbox`, 19 s for `nq`.
- **Left from the dependencies:**
  - `--sysmem-fallback`: the owner hasn't given the reading.
  - db-settings: register `gpu.idle_baseline` in `settings.py`. It isn't registered yet, so
    `get_settings` logs "unknown key" for the row this unit wrote.
  - gpu_worker: the `engine` telemetry block.
  - spike_zonos3: ggml `LD_LIBRARY_PATH`.
  - env-nq's `chatterbox` weight rows, now errata 10: for the `chatterbox` backend or envcheck
    owner.
  - The rest of window1-steps' items: for `w1-decide`.
- **For `w1-parity-smoke` and the later window-1 units** (same UTC day, `20261216-w1`; the
  preflight gate has passed):
  - Before each model load, check that RoboStock's worker (PID 31760) is still idle. If it's
    active, wait between steps and record the wait (the owner's decision).
  - Check ChapterStream's backend (PID 41308, port 8000, can load faster-whisper on CUDA) and
    Ollama too. They held no context at 15:02, but either can start GPU work at any time. The
    guard sees a load as foreign memory above `used_mb` 2,676.
  - If the window crosses midnight UTC, re-run `--only preflight` and `--only idle_baseline` under
    the new date first (errata 5).
- **For the guard's owner:**
  - count an unmatched compute-only context as `unknown` (errata 1);
  - match ChapterStream's backend when it runs as `uvicorn main:app` (errata 7).
- **For the owner:**
  - Once RoboStock's worker is closed for a while, re-measure the idle baseline in a window whose
    preflight has passed: `gpu_window.py run --window <date>-w<n> --only idle_baseline`.
  - Optional: read the CUDA sysmem fallback policy.
