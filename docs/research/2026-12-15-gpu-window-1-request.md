# GPU window 1: request (parity and NQ)

Written 2026-12-15 at about 21:50 UTC by the build unit `w1-preflight-baseline` (M0-PLAN unit
131), under SPEC §17.1 and §17.4. Updated 2026-12-16 at about 15:05 UTC, when the window started.
The owner is away, so the standing permission below stands in for the go-ahead (M0-PLAN G2, D10),
together with the owner's reply of 2026-12-16. The status at the end says what happened.

## The window

- **Window id:** `20261216-w1` (UTC date, `-w1`), plan `w1` (SPEC §17.4), run by
  `tools/gpu_window.py run --window <id> --plan w1`. It was first planned as `20261215-w1`, but
  the card wasn't idle that day (see the status), so nothing ran under that id.
  - The go-ahead flag `VOXPOP_GPU_WINDOW` is that UTC date (M0-PLAN E11). If the window starts
    on a later UTC day, its id is that day's date: `<YYYYMMDD>-w1`.
  - Evidence: `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w1\` (`window.json`, one
    folder for each step).
  - A window that can't finish within its UTC day is closed at `wrap_up`, and the rest runs as
    `<YYYYMMDD>-w1b`, with its own preflight (D10).
- **Steps** (§17.4), with estimates:

  | Step | What | GPU | Estimate | Build unit |
  |---|---|---|---|---|
  | `preflight` | the go-ahead; §17.2 re-run; no VoxPop process; the lease free; the kernel log readable; the card idle (D11: Windows `memory.used` at most 4,096 MiB and no foreign app); standard checks and full weight checks for `chatterbox` and `nq`; the owner kit (`kit-check`, or D13's built-in conditionals) | no CUDA | 15 min | `w1-preflight-baseline` |
  | `idle_baseline` | 120 one-second samples of Windows `nvidia-smi.exe` and WSL device memory, with the lease held; median, p95 and max into `window.json` and the setting `gpu.idle_baseline` (D12) | no CUDA | 3 min | `w1-preflight-baseline` |
  | `parity_smoke` | a fresh `chatterbox` host: load `chatterbox-en`, `g01` with seed `smoke`, unload, VRAM settles; timings, memory and RAM | yes | 10 min | `w1-parity-smoke` |
  | `golden_a` | host process 1: golden run A and its 6 repeats, then `capability` (60 renders) and `safe_length` (18 renders) | yes | 20 min | `w1-golden` |
  | `golden_b` | host process 2: run B, with the CPU judge (`large-v3`, `cpu_int8`) on run A beside it | yes | 10 min | `w1-golden` |
  | `known_bad` | the planted defects (K) from run A; no GPU | no | 2 min | `w1-golden` |
  | `nq_gpu` | an `nq` host in `gpu_fp16`: `large-v3`, then `large-v3-turbo`, on H, F and K | yes | 15 min | `w1-nq-probe` |
  | `nq_cpu` | `cpu_int8` with nothing else running, the same sets | no | 25 min | `w1-nq-probe` |
  | `v2_smoke` | optional: `chatterbox-mtl-v2` in a fresh host, one line | yes | 5 min | `w1-nq-probe` |
  | `wrap_up` | no VoxPop process left; the lease free; Windows memory back within 256 MiB of the baseline; `window.json` closed | no | 10 min | `w1-nq-probe` / `w1-decide` |

- **Whole session:** 2 to 3 hours, of which about 1.5 hours uses the GPU (§17.4). The steps
  above add up to about 1 h 55 min, plus host starts and VRAM settles.
- **After the window, with no GPU** (`w1-decide`): the golden metrics and tolerances, the
  determinism class, the capability and safe-length results, `nq_probe.py decide`, the fixtures
  and the research note `docs/research/<YYYY-MM-DD>-gpu-window-1.md`.

## The owner's tasks

- **Before (about 10 min):**
  - Stop ChapterStream's GPU services (its Chatterbox pool, Whisper and the LLM service) and
    LyreBird. Close other GPU users: ComfyUI, games, video, **and any app holding a CUDA context,
    such as RoboStock's `robostock.cli worker` and models loaded in Ollama** (see the status
    below). On 2026-12-16 the owner allowed RoboStock's worker to stay while it's idle (the
    go-ahead, below).
  - Keep the PC awake, on mains power.
  - Optional: read NVIDIA Control Panel's "CUDA - Sysmem Fallback Policy" (globally and for any
    program entry), so the §17.2 re-run can record it (`run --sysmem-fallback TEXT`).
  - Optional: record the owner kit (§17.3: `r01`, `g01`–`g10`, `p01`). Without it, window 1 uses
    the model's built-in conditionals (D13): the golden set is `parity-v1-builtin` and is
    provisional, and the H-set measurements are `not_run`.
- **During:** be on hand to restart WSL if VoxPop reports a wedged GPU. VoxPop never restarts
  WSL (§0 rule 11). With the owner away, a wedged GPU stops the window as blocked, with the lease
  left held (G5).
- **After (about 30 min):** the golden verdicts on run A's 30 renders, the 10 capability A/B
  pairs (blind picks), and the H label check (§16.7).

## If something goes wrong (§17.1, §10)

- A fatal CUDA error is a device incident: the window's GPU steps stop, hosts stop, VRAM settles,
  and the owner decides whether to continue (`--continue-after-incident` runs a canary first).
- A hung host is never killed; the owner chooses.
- If VRAM doesn't settle, the GPU is wedged: the window stops and waits for the owner's WSL
  restart.
- Steps not reached are `not_run`, with the reason. The window changes only VoxPop's own records.

## The go-ahead

The question: **may VoxPop run window 1 (`<UTC date>-w1`, plan `w1`) on the RTX 5090 now?**

The owner is away. The standing permission stands in for the reply (G2, D10). Quoted verbatim
from `docs/STATUS.md`:

- 2026-12-08, late: "you can run GPU tests and make the lyre bird changes. you should be able to
  manage almost everything without the paid API calls."
- 2026-12-15, about 16:50 UTC: "Pause the work for now, I'll continue later and you can do all
  tests including GPU."
- 2026-12-15, 19:08 UTC: "continue VoxPop" (the restart of the build, including the real-GPU
  units).

The rules that come with it: check the card is idle first (G1); one GPU process at a time; never
`wsl --shutdown`; never kill a process VoxPop didn't start; no paid calls; no commits.

**The owner's reply, 2026-12-16, about 14:45 UTC.** On 2026-12-16 the card was still held by
RoboStock's worker (below). Claude offered two choices: close the RoboStock worker, or let VoxPop
run alongside it, with the risk that a RoboStock GPU job during VoxPop's generation could crash
both. The owner replied, verbatim: **"Let VoxPop run alongside it."** STATUS.md records the
decision (Machine notes, "Owner's decision, 2026-12-16 14:45"):

- the worker, PID 31760, may keep its idle CUDA context, and is never touched;
- if it becomes active (utilisation above about 10 % for more than a few seconds, or memory
  climbing), VoxPop starts no new model load or generation, and waits between steps until it is
  idle again, recording the wait;
- any other app on the card still blocks;
- the idle baseline taken now includes RoboStock's context. This note records that, so the
  baseline can be measured again on a truly idle card later.

The preflight recorded that sentence as the reply in `window.json`, with
`--reply-at 2026-12-16T14:45:00.000Z` (approximate: STATUS.md gives 14:45).

## Status, 2026-12-16: the preflight and the idle baseline passed

`w1-preflight-baseline` ran its G1 checks, read-only, from 14:44 to 14:59 UTC, then the window's
first two steps.

- **G1, with RoboStock's worker allowed while idle.**
  - Windows `nvidia-smi.exe`: memory.used 2,701–3,008 MiB of 32,607 MiB. Utilisation per sample
    0–25 %, at P8 with 14–28 W. The median of each 5-sample check was 0–14 %.
  - The only compute-only (type `C`) context was PID 31760, RoboStock's worker, at 0 % in the
    first checks. WSL had no foreign GPU process; WSL's `nvidia-smi` agreed on the memory.
  - Five checks from 14:46 to 14:52 had a median just above 10 % (11–14 %), with no new
    process and no memory climb. That's the desktop at P8, as on 2026-12-15 (errata 3). The
    checks at 14:57:03 (median 0 %) and 14:59:46 (all five samples 0 %) passed, and each
    step started straight after its check.
  - The Windows scan found no LyreBird, ComfyUI or ChapterStream GPU server. Two GPU-capable apps
    ran without a context on the card: **ChapterStream's backend** (`uvicorn main:app` on port
    8000, PID 41308, from a VS Code terminal, since 2026-12-15 20:52), which loads faster-whisper
    on CUDA in-process when ChapterStream checks narration; and **Ollama** (`ollama.exe serve`).
    Neither held a context during the steps. This unit creates no CUDA context, so they didn't
    block it (errata 7). The later units, which load models, must re-check them.
  - My own read-only check script (in the session scratchpad) had a self-match bug, so its
    10-minute loop marked every check busy. Its readings were right; the verdicts above are from
    the readings, and a corrected check passed before each step.
- **`preflight`: pass** (14:57:10 to 14:58:56 UTC).
  - The go-ahead: `VOXPOP_GPU_WINDOW=20261216`, with the owner's reply above.
  - No VoxPop process; the lease free (no holder, no lock); the kernel log readable.
  - The card idle by D11 (no baseline yet): no listed foreign app, Windows memory under
    4,096 MiB.
  - `chatterbox`: 9 checks pass in 63 s. Its full check has no `weights` check yet (follow-up in
    the done file).
  - `nq`: 9 checks pass in 19 s, including all 6,336 RECORD hashes and the 10 weight files of
    `large-v3` and `large-v3-turbo` re-hashed.
  - Owner kit: none at `C:\Users\david\Music\VoxPop\Lab\m0-owner-kit`, so D13 applies: the
    built-in conditionals, the golden set `parity-v1-builtin` (provisional), and H `not_run`.
  - §17.2 re-run: 30 checks, 29 measured, 1 `not_measurable`: the sysmem fallback policy, which
    the owner hasn't read yet.
- **`idle_baseline`: pass** (14:59:53 to 15:02:02 UTC). It held the real lease
  (`gpu_window:20261216-w1:idle_baseline`, acquired at once), and took 120 samples 1 s apart,
  all from `nvidia-smi.exe -lms`'s stream (no fallback queries: the stream flushes through
  interop).

  | Figure | Median | p95 | Max |
  |---|---|---|---|
  | Windows memory.used (MiB) | 2,675.5 | 2,748 | 2,857 |
  | WSL memory used (MiB) | 2,675.5 | 2,748 | 2,863 |
  | Utilisation (%) | 0 | 18 | 21 |
  | Memory utilisation (%) | 4 | 14 | 25 |
  | Power (W) | 14.9 | 46.0 | 48.7 |
  | SM clock (MHz) | 247 | 1,350 | 1,537 |
  | Temperature (°C) | 21 | 22 | 23 |

  - The guard's baseline: `{"used_mb": 2676, "util_p95_pct": 18.0, "driver_version": "617.68",
    "measured_at": "2026-12-16T15:02:01.700Z"}`. It's in `window.json` and in the setting
    `gpu.idle_baseline` of `/home/david/.local/share/voxpop/db/voxpop.db` (D12; no earlier value).
  - **It includes RoboStock's idle CUDA context.** On WDDM, `nvidia-smi.exe` gives no
    per-process memory, so its share can't be split out. Measure again once the worker is closed:
    `gpu_window.py run --window <date>-w<n> --only idle_baseline` replaces the setting.
    - Meanwhile, if RoboStock's worker closes, Windows memory drops below the baseline. The
      guard then under-counts other apps by that context's size, but still sees them above it.
    - If the worker loads a model, the guard sees the rise as foreign memory and reports
      `shared`.

Next: `w1-parity-smoke` (`--only parity_smoke`) in the same UTC day, which is the first step that
creates a CUDA context.

## Status, 2026-12-15: the idle check (G1) found the card in use, so the window didn't start

`w1-preflight-baseline` checked the card read-only on 2026-12-15: by hand at 21:44 and 21:46 UTC,
then 20 checks 30 s apart from 21:46:58 to 21:56:28 (G1's 10 minutes). Each check took 5 Windows
samples 1 s apart. Every check found the card busy, for the same reason.

- **Windows `nvidia-smi.exe`:** memory.used 2,549–2,718 MiB of 32,607 MiB across the loop's 100
  samples (WSL's `nvidia-smi` agreed, at 2,575–2,689 MiB). Utilisation was 0–7 %, with a
  median of 0–2 % per check. The first check by hand saw 12–26 %. Performance state P8, 42 W.
- **A foreign compute-only context:** PID 31760, `python.exe` (uv's `cpython-3.12.13`), type `C`
  in `nvidia-smi.exe`'s process table, which means a CUDA context, not the desktop's
  graphics. A read-only `Win32_Process` scan identified it as **RoboStock's worker**,
  `python -m robostock.cli worker`, from `C:\repos\RoboStock\RoboNews`. It was started at 21:27:59
  local time (UTC) from a `cmd /k` window, beside RoboStock's API (port 8100) and web front end
  (port 3100). It held the context through all 22 checks.
  - It is real GPU work, not a stray context. RoboStock's NLP scorers and model training
    (`robostock/nlp/runner.py`, `robostock/ml/boosters.py`) use the card whenever a job allows
    it (`device="auto"`), so its load can start at any time.
  - It is probably the "uv `cpython-3.12.13` python.exe" that the machine baseline saw holding a
    compute context at 11:42Z (PID 427372 then), the one its follow-up asked to identify.
- **Other GPU-capable apps running:** Ollama (`ollama.exe serve`, since 19:24). It held no
  context on the card when checked, but it can load a model at any time.
- **Not running:** ChapterStream's GPU servers (only its Next.js front end, `next dev`), LyreBird
  and ComfyUI. WSL had no foreign GPU process.
- **VoxPop's own fake test suite** (`pytest -q` in the `control` env, started 21:43:39, with fake
  engines and fake workers, no CUDA) was running for another build unit. The preflight's "no
  VoxPop process" check would fail while it runs, and M0-PLAN D16 runs a gpu unit only when
  nothing else runs.

**Decision (Claude, owner to review):** the card is not idle under G1 ("no compute app but the
desktop's"). The window did not start: no `window.json`, no lease taken, and no process touched.
RoboStock's worker was left running. The reasons:

- an idle baseline measured with another app's CUDA context on the card would count that
  context as "idle", and the guard would then under-count foreign memory by that much
  (§10.8.4's 1,536 MiB limit);
- every later window-1 step creates CUDA contexts. Two CUDA processes at once on this machine
  have crashed both before.

**What clears it:** stop RoboStock's worker (and unload any Ollama model) for the window, or tell
VoxPop that the worker's context is fine to share. Then the unit re-runs its idle check and
starts the window under that day's id. *(Cleared on 2026-12-16: the owner chose to let VoxPop
run alongside the worker.)*
