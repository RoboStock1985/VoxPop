# Spec errata: w1-preflight-baseline

Unit `w1-preflight-baseline` (M0-PLAN unit 131): window 1's request note, preflight and idle
baseline. Each item gives the section, the problem and the decision. All were decided by Claude
while the owner was away; owner to review.

1. **G1 against the window tool's own idle test (D11, §10.8.5).**
   - G1 counts the card busy when a compute app other than the desktop's is on it.
     `gpu_window.check_card`'s D11 fallback (no baseline yet) only fails for apps in
     `foreign_apps.APPS` (§10.8.5's table) or `memory.used` above 4,096 MiB. An unknown
     compute-only context, such as RoboStock's `robostock.cli worker` here, passes that test.
     The guard's `judge` also ignores `unmatched_compute`.
   - *Decision:* G1 is checked first and is the stricter test, so it governs. On 2026-12-15 the
     unit stopped before running `gpu_window.py`. On 2026-12-16 the owner allowed this one
     context while it stays idle (item 8).
   - A follow-up for the guard's owner: treat an unmatched compute-only context (type `C` in
     `nvidia-smi.exe`'s process table) as a foreign app (`UNKNOWN`), at least while there is no
     baseline. Otherwise a later window could take its baseline with another app's CUDA context
     on the card.
2. **G1's "no compute app but the desktop's" on WDDM.**
   - `nvidia-smi.exe --query-compute-apps` on Windows lists every process with any context: 27
     here, from `dwm.exe` to Chrome, VS Code and Dropbox. `used_memory` is `[N/A]` for all of them.
   - *Decision:* "the desktop's" means the graphics contexts (type `C+G` in the plain
     `nvidia-smi.exe` table). A compute-only context (type `C`) is a foreign compute app. The
     check reads the table and matches it to the query by PID.
3. **G1's "utilisation at most 10 %".**
   - With the desktop alone at P8, some single samples read 12–26 %, while most read 0–6 %.
   - *Decision:* the test uses the median of G1's 5 samples (at most 10 %) and records every
     sample. Each check's median was 0 %, so this didn't decide the outcome.
4. **§17.1 "the owner's reply is recorded verbatim, with its time" with the owner away.**
   - G2 and D10 let the standing permission stand in.
   - *Decision (2026-12-15):* the request note quotes all three permissions verbatim, and the
     preflight would record the 2026-12-15 16:50 sentence as the reply.
   - *Changed 2026-12-16:* the owner then answered the window's actual question (close RoboStock's
     worker, or run alongside it) with "Let VoxPop run alongside it." That is the most recent
     and most specific go-ahead, so the preflight recorded it verbatim, with `--reply-at
     2026-12-16T14:45:00.000Z`. The time is approximate: STATUS.md gives 14:45. The request
     note quotes it with its question, because the sentence alone doesn't say what "it" is.
5. **D10's UTC day against the downstream units' test commands.**
   - Window 1 takes 2 to 3 hours (§17.4). Started at 21:44 UTC, it would cross midnight. D10
     then closes the window at `wrap_up`, and the rest runs as `<date>-w1b` with its own
     preflight.
   - The later units' test commands name `$(date -u +%Y%m%d)-w1`. After midnight, that is a new
     window (`<next date>-w1`) with no preflight. The tool refuses its GPU steps (the gate
     hasn't passed), and `check_steps_day` refuses earlier days' steps.
   - *Decision:* no change here. When the window does start, it should start early enough in a
     UTC day for all of `w1-preflight-baseline` to `w1-nq-probe`, about 2.5 hours. (It started
     on 2026-12-16 at 14:57 UTC, with about 9 hours of the UTC day left.) Otherwise the
     unit that crosses midnight re-runs `--only preflight` and `--only idle_baseline` under the
     new date first. The idle baseline is a database setting too, so a re-measure just replaces
     it.
6. **G1's `blocked/<id>.json` marker.**
   - G1 says to write `blocked/<id>.json` with the readings. This build's runner keeps no
     `blocked/` folder; the workflow reads the unit's returned status. This unit may write only
     its request note and these two files.
   - *Decision:* the readings and the processes found are in the request note's "Status"
     section (`docs/research/2026-12-15-gpu-window-1-request.md`), and the 2026-12-15 run returned
     `blocked`.
7. **G1's "no such process" for a GPU-capable app that holds no context (§10.8.5, 2026-12-16).**
   - G1 lists ChapterStream's backend among the processes that make the card busy. At 14:44 UTC,
     ChapterStream's backend was running: `python.exe -m uvicorn main:app --port 8000` (PID
     41308, from a VS Code terminal, since 2026-12-15 20:52). It can load faster-whisper on CUDA
     in-process (`director/audio_analyser.py`). It held no context on the card. Ollama
     (`ollama.exe serve`) was the same.
   - §10.8.5's row for ChapterStream's Whisper is a `memory`-residency app: the guard counts it
     only through memory on the card, not by its process alone (`guard.judge`). Its matcher
     (`backend/main.py` in the command line) doesn't match `uvicorn main:app` either.
   - The 2026-12-15 run of this unit listed ChapterStream as "not running". So the owner, when
     asked on 2026-12-16, heard only about RoboStock.
   - *Decision:* for this unit's two steps, which create no CUDA context, a GPU-capable app
     with no context on the card doesn't block. This follows §10.8.5's residency rule. A
     `process`-residency app (LyreBird's worker, ChapterStream's WSL servers, Qwen) would still
     have blocked.
   - Both apps are recorded in the request note's status. The later units, which load models,
     should check them again before each load. The guard does that before every context
     creation, and since the baseline (`used_mb` 2,676), a Whisper load shows as foreign memory.
   - Follow-up for the guard's owner: extend `chapterstream-whisper`'s matcher to
     `uvicorn main:app` run from `ChapterStream\backend`. The command line doesn't name the
     folder, so this needs the process's working folder or its listener on port 8000.
8. **The owner's 2026-12-16 decision against G1's "no compute app but the desktop's".**
   - *Decision:* G1 is applied with one exception. PID 31760 (RoboStock's worker), the only
     compute-only context, is allowed while it is idle. "Idle" uses the median-of-5 test of
     errata 3, plus steady memory.
   - From 14:46 to 14:52, five checks had a median of 11–14 % with no memory climb and no new
     process. The 2026-12-15 checks with no VoxPop work showed the same desktop noise at P8.
     The unit waited (G1's 30 s re-checks) and started each step straight after a passing
     check: 14:57:03 and 14:59:46.
9. **The idle baseline with another app's context (§17.4 "with nothing running", D12).**
   - The baseline (`used_mb` 2,676, `util_p95_pct` 18) includes RoboStock's idle context. On
     WDDM, `nvidia-smi.exe` gives no per-process memory, so its share can't be taken out.
   - *Decision:* store it anyway, as the owner's decision asks, and record it in the request
     note. Re-measuring once the worker is closed only needs `--only idle_baseline` in a window
     whose preflight has passed. It replaces the setting.
   - If the worker closes meanwhile, the guard under-counts other apps' memory by that context's
     size. `wrap_up`'s "within 256 MiB" only fails on memory above the baseline, so a drop is
     harmless there.
10. **§17.4 "weights verified (full check for the window's models)" for `chatterbox`.**
    - `envcheck --mode full` for `chatterbox` passed 9 checks with no `weights` check: its
      model rows aren't in `envcheck.py`'s `WEIGHT_MODELS` and `WEIGHT_FILES` yet. That's
      env-nq's open follow-up for the chatterbox owner. `nq`'s check re-hashed its 10 weight files.
    - *Decision:* not a failure here, since the preflight's gate is the envcheck state, and that
      passed. Recorded as a follow-up for the `chatterbox` backend owner. `parity_smoke`'s load
      reads the weights anyway, and a bad file would fail there.
11. **The request note's file name.** §17.1 names it `<YYYY-MM-DD>-gpu-window-1-request.md`.
    - *Decision:* keep `2026-12-15-gpu-window-1-request.md`, the day the request was written,
      and update it in place for window `20261216-w1`. The window's research note will carry
      the window's own date.
