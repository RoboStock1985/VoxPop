# VoxPop — status and how to resume

Last updated: **2026-12-08, evening.** The first planning session was on 2026-12-04; the build
session started on 2026-12-08.

## Where things stand

| Item | State | Where |
|---|---|---|
| Research and audits | Done: 9 notes | `docs/research/2026-12-04-*.md` |
| Review of plan v0.2 | **Done** (2026-12-08): 8 critics and 8 verifiers, 119 findings (50 major, 69 minor, no blockers after verification) | `docs/research/2026-12-08-plan-review.md` (what v0.3 did with each finding) and `…-plan-review-interim.md` (the first synthesis, superseded) |
| Plan | **Draft v0.3** (2026-12-08): review applied (93 findings applied, 18 partly, 7 deferred to SPEC, 1 not applied) and the owner's decisions folded in | `docs/PLAN.md` (2,100 lines) |
| Owner's decisions | §19 items 1–9 **answered** 2026-12-08 (5, cloud accounts, still open). Items 10–24 **open**; Claude adopted their defaults while the owner was AFK | `docs/PLAN.md` §19; "Decided by Claude" below |
| Model weights | **Done** (2026-12-08 13:43): 9 models, 59.8 GB, all verified | "Model downloads" below |
| `SPEC.md` (technical contract) | **v1 draft 1 assembled** (2026-12-09): 9,603 lines in §0–§20, with 184 decisions indexed in §20 (owner to review). The cross-section integration and the two reviews did **not** run; mismatches are fixed as the build finds them and logged in `docs/build/spec-errata/` | `docs/SPEC.md` |
| M0 build | **Starting** (2026-12-09): units with done-markers, at most 3 at a time | `docs/build/` |
| Code | `setup/` download tooling only. The owner committed the plan and notes on 2026-12-04 (`0c6308c`); the owner commits | — |

## Agreed with the owner
- **Product:** VoxPop is a new standalone repo, a "LyreBird for TTS", for use on the owner's machine
  only. Primary uses: professional audiobooks and testing new TTS models. Secondary: scripts,
  podcasts, multi-voice drama, and the owner's own recordings with improvement passes.
- **Carried over from ChapterStream/Serially, as copies with no runtime ties:** Soundbooth,
  NQ/Whisper checking, filters, speed, ACX check/fix, and podcast audio (PLAN §16 has the port
  ledger).
- **Engines:** ZONOS3-Mini, VoxCPM2, Qwen3-TTS 1.7B, Chatterbox Multilingual V3, Chatterbox as in
  Serially, Google TTS and ElevenLabs. Claude and GPT may be used where they help.
- **Design:** sleek and as simple as possible; it should make the user feel like a sound
  designer/voice artist.
- **The 2026-12-08 decisions** (PLAN §19 items 1–9):
  - WSL2 is approved.
  - Sell on every channel, including Audible with the owner's own narration, which is now M3.
  - Serially voices: start fresh, no import.
  - Library: `C:\Users\david\Music\VoxPop`.
  - LyreBird lease patch: approved, with the diff shown to the owner first.
  - ChapterStream gets wired in later, as a client of VoxPop's engine API.
  - GPU work waits for windows the owner gives.
  - Non-commercial Lab scorers are allowed, lab-only.
  - Still open: cloud accounts (item 5).

## Decided by Claude (owner to review)
The owner went AFK at about 18:00 on 2026-12-08 and said: "you can make sensible decisions without
asking - we can always fix later."
- **PLAN §19 items 10–24: every default adopted, except item 15.** Item 15: narration on the parity
  engine is English `t3_cfg` only, but Multilingual V2 stays available as an experimental, Lab-only
  voice. The owner named "Chatterbox v2 (as in Serially)", and its weights are already on disk.
  PLAN §7 and §19.15 say so.
- **Review notes:** both are kept. The interim synthesis (written at 12:58, before the usage limit
  stopped that run) is labelled as superseded by `2026-12-08-plan-review.md`. That note says PLAN
  §19 wins where they differ.
- **Updated by the owner late on 2026-12-08:** "you can run GPU tests and make the lyre bird
  changes. you should be able to manage almost everything without the paid API calls."
  - Claude may run GPU tests, probes and spikes, but only after checking the card is idle. It
    never runs `wsl --shutdown`, and never kills a process VoxPop didn't start.
  - Claude may apply the LyreBird lease patch to `c:\repos\MusicPrompter` and run LyreBird's tests
    on fakes. The owner commits it.
    - **Applied 2026-12-10 at 05:20** by the `lb-apply` unit, while LyreBird wasn't running.
    - It is uncommitted: 11 files, +1,556/−94 lines, on top of b9f631f.
    - LyreBird's fake suite passed 1,056 tests. In the first full run,
      `test_scheduler.py::test_an_unacknowledged_cancel_kills_the_worker` failed once on its 0.5 s
      cancel-ack timing. It passed alone twice and in the second full run, so it was judged a
      load-timing flake (decided by Claude, owner to review). Widening that timeout is an option.
    - Owner to do: review it with `git -C c:\repos\MusicPrompter diff`, then commit. To revert it,
      see `docs/build/lyrebird-patch/applied.md`.
  - **Still gated on the owner:** paid API calls (cloud accounts, PLAN §19.5), commits, and any
    change to ChapterStream.
  - SPEC.md was written while GPU windows were "given by the owner"; read that as "run by Claude
    when the card is idle" (PLAN §15, §19.8).

## Auto-continue chain (owner's request, 2026-12-09)
- Claude wakes just after each new 5-hour usage window starts, for 10 windows. The first wake-up is
  at 5:02pm on 2026-12-09.
- Each wake-up first schedules the next one: the current time rounded down to the half-hour, plus 5
  hours, plus 2 minutes. Then it carries on the work.
- The chain lives only in the Claude session that set it up. If that session is closed, the chain
  stops: say "continue VoxPop" in a new session.

## In flight (updated 2026-12-15, 14:10)
- **M0 build: running** (workflow `voxpop-m0-build`, run `wf_d4d7ed8a-992`).
  - A planner writes `docs/build/M0-PLAN.md` and `docs/build/m0-units.json`: units of about 10–15
    minutes, each owning its own files, with dependencies and tests.
  - A pool then builds them, at most 3 at once. Each unit writes code as it goes, records spec
    problems in `docs/build/spec-errata/<unit>.md`, and writes `docs/build/done/<unit>.md` when its
    acceptance criterion is met.
  - **To restart after a cut-off:**
    - In this session: `Workflow({scriptPath: "...\workflows\scripts\voxpop-m0-build-wf_d4d7ed8a-992.js",
      resumeFromRunId: "wf_d4d7ed8a-992"})`.
    - In a new session: re-run the same pool over `docs/build/m0-units.json`. Units with a done file
      return at once, and partly built units continue from their files on disk.
  - **The done-list is the folder `docs/build/done/`.**
  - **13:04:** the plan was saved: 146 units (11 of them GPU), an estimated 2,022 minutes of agent
    time.
  - **13:15:** the build resumed from a patched script to cut usage (decided by Claude, owner to
    review):
    - each unit reads only its own spec sections, through `docs/build/spec_excerpt.py`;
    - mechanical units run on Sonnet;
    - units touching SPEC §8, §10, §11 or §15–§17, and GPU units, run on the default model (Opus);
    - at most 3 run at once.
  - **2026-12-09, 17:05 (wake-up 1):** 33 of 146 units were done (`docs/build/done/`). The 13:15
    run reached 32 before the 5pm usage limit cut off 6 units in progress; they continue from
    their files. Resumed with the done list passed in, so finished units aren't re-spawned. Next
    wake-up: 22:02.
    - *Decided by Claude, owner to review:* `skel-engine-media` was accepted as done, even though
      `tests/test_auth.py` can't run until `tests/test_api.py` (a later unit) exists. Its done file
      makes that test a required follow-up. Leaving it partial would have blocked 5 units.
  - **2026-12-09, about 19:00 (owner reported 82% usage):**
    - 52 of 146 units are done: 19 since 17:05, and none failed.
    - Running: `gpu-worker-host`, `arbiter-lane` and `nq-gate`.
    - Queued: `ui-tokens` and `env-clone-tools`. The 5pm limit cut them off, their partial files are
      on disk, and they haven't restarted yet.
    - 94 units are left, 11 of them GPU units, which run last. The pace so far is about 10 units an
      hour.
    - The `test_auth` follow-up is closed: `auth-requests` and `auth-sessions` made
      `tests/test_auth.py` pass, and the full suite passed 855 tests.
    - If usage runs out, wake-up 2 (cron `f3a716d5` at 22:02, checked at 18:55) resumes the run with
      the done list.
  - **2026-12-09, 22:05 (wake-up 2):**
    - The usage limit stopped the run at about 19:35. At that point 60 of 146 units were done,
      including `arbiter-lane`, which wrote its done file just before the cut-off.
    - Eight units were cut off and will continue from their files: `launcher-look`,
      `chatterbox-patches`, `env-clone-tools`, `server-shim`, `window-rules`, `lb-patch-lease`,
      `ui-icons` and `nq-worker-fake`.
    - LyreBird (`c:\repos\MusicPrompter`) is still untouched: its working tree is clean at b9f631f.
    - Resumed as task `w4wrbks4c`, with the 60-unit done list.
    - Wake-up 3 is cron `237f9d56` at 03:02 on 2026-12-10.
    - *Decided by Claude, owner to review:* the unit prompt gained step 0a. Each unit now reads the
      Follow-ups in its dependencies' done files and says which it did. Before this, follow-ups only
      reached later units when an agent happened to look; `app-core` did wire `AuthMiddleware`
      outermost, as `auth-requests` had asked.
    - Also decided: `m0-fake-exit` now goes through every done file's follow-ups and lists any still
      open in `docs/build/followups-open.md`.
    - The script's pre-patch copy is saved next to it as `.bak-2202`.
  - **2026-12-10, 03:05 (wake-up 3):**
    - The 22:03 run built 18 units, with no failures and no partial results, before the usage
      limit stopped it at about 00:45.
    - 78 of 146 units are done.
    - Two units were cut off and will continue from their files:
      - `arbiter-hosts`;
      - `lb-patch-lease`, which had written `tools/lyrebird_patch.sh`. It has not changed LyreBird:
        `c:\repos\MusicPrompter` is still clean.
    - Resumed as task `wr1ypkvvj`, with the 78-unit done list.
    - Wake-up 4 is cron `1a58e5bf` at 08:02.
    - Pace: one usage window builds about 18–19 units, so about 4 more windows are needed for the
      68 units left, including the 11 GPU units.
  - **2026-12-10, 08:05 (wake-up 4):**
    - The 03:02 run is still going (task `wr1ypkvvj`). It didn't hit the usage limit in the 03:00
      window, so it carries on.
    - 95 of 146 units are done: 17 since 03:00, with no failures and no partial results. They
      include the scheduler, take writing, the pipeline, recovery, views, the routes, the event
      stream, and the four LyreBird patch units. The patch was applied; see "Decided by Claude"
      above.
    - Running: `engine-startup`, the only unit ready now. Most of the 51 left depend on it, so the
      pool runs 1 unit for now and widens again after it.
    - Wake-up 5 is cron `25633704` at 13:02.
  - **2026-12-10, 13:15 (wake-up 5):**
    - The 03:02 run (task `wr1ypkvvj`) is still going.
    - 118 units are done: 23 since 08:00, out of 148 now (146 + the 2 added below). The 23 include:
      - engine start-up and shutdown, the dev scripts, OpenAPI and the NQ env;
      - the UI shell, settings, chip and booth, the UI mock, the gallery and the screenshot pack;
      - the e2e harness, the launcher self-test and `install.ps1`;
      - env parity and notices;
      - the GPU-window runner, the GPU tests, the baseline kit, the machine baseline and the
        window-1 steps.
    - **`slice-t0` returned partial because of a gap in the plan.** No unit wires `wire_gpu`, a
      `Flow` or the scheduler→SSE event mapping into the live engine. On a live fake engine,
      `POST /api/v1/booth/segments` answers 503, "The flow isn't running yet". 26 of the units left
      depend on `slice-t0`, including every GPU unit.
    - *Decided by Claude, owner to review:*
      - Added unit `engine-wiring`. `slice-t0` now depends on it. It is running now as a separate
        background agent, outside the pool: its files don't overlap the pool's current units, and
        stopping the pool would have thrown away `window2-steps`' work in progress.
      - Added unit `suite-green`, which clears the three full-suite failures every unit since about
        07:00 has reported as "not mine":
        - sister-app names in comments or test data, in `setup/make_icon.py`,
          `ui/src/kit/fields.tsx`, `ui/src/state/booth.ts` and `ui/tests/chip.test.ts`;
        - `test_quit_chain_steps`, stale since the launcher's D19 change;
        - the `test_fake_device` timing flake.
      - `m0-fake-exit` now depends on `suite-green`.
      - `m0-units.json` and `M0-PLAN.md` (addendum) record both units.
      - The script gained `EXTRA_UNITS`, `DEP_ADDS` and an `args.hold` list. The pre-patch copy is
        saved as `.bak-1315`.
    - **On the next restart**, pass `args.done` as usual. If `engine-wiring` has no done file and its
      agent is still running, also pass `hold: ["engine-wiring"]`, so the pool doesn't start a
      second copy.
    - Running now: `window2-steps` (pool) and `engine-wiring` (separate agent). Next in the pool:
      the four window-2 engine environments (`w2-env-*`), then the ZONOS3 ggml build.
    - The full engine suite now has about 2,730 tests and takes about 24 minutes, which is why
      units take longer.
    - Wake-up 6 is cron `fb304a1a` at 18:02.
  - **2026-12-10, 14:30:**
    - **`engine-wiring` is done** (14:23). On a live fake engine, `POST /api/v1/booth/segments` now
      answers 202 and the line runs through the whole GPU stack.
    - Bugs it found and fixed along the way:
      - shutdown's drain called `pool.wedged()`, which is a property;
      - the guard's 4 s lock could freeze the event loop;
      - a fresh fake engine had no idle baseline;
      - `test_shutdown` looped forever on an early engine death.
    - Its follow-ups that are still open (the `m0-fake-exit` sweep will list them):
      - `settings.py` should register the `gpu.versions`, `gpu.idle_baseline` and `gpu.wedged_at`
        internal keys;
      - `last_user_action` is never recorded, so incident handling treats the owner as away;
      - the take records device `cuda`, but §9.10 expects `fake` (`slice-t0` decides);
      - M1b needs an in-memory event path;
      - first GPU window: real mode is wired but has never run, including whether step 13's
        `nvidia-smi` calls fit the 5 s start budget.
    - *Decided by Claude, owner to review:* `suite-green` also takes two more problems:
      - `test_gpu_window_w1`'s stale assertion, which `window2-steps` made stale;
      - port clashes between concurrent test runs. `helpers/live_engine.py` gets a per-port
        cross-process lock, because concurrent runs on the fixed ports 8691–8693 were making units
        fail spuriously.
    - **Running outside the pool:** `slice-t0` (re-run) and `suite-green`, both started at about
      14:30 on Sonnet, as the pool would. Their files don't overlap the pool's current units, which
      are `w2-env-voxcpm2`, `w2-env-chatterbox-v3` and `w2-env-qwen3tts`.
    - **On the next restart**, pass `hold` for whichever of `slice-t0` and `suite-green` has no done
      file and is still running.
    - 120 of 148 units are done.
  - **14:29:**
    - **`slice-t0` is done.** `test_slice.py` passes for real: all 9 steps plus the garble variant,
      26 s on a live fake engine, with the 503 xfail removed.
    - Its full-suite run was still going when it reported; the log is `C:\tmp\slice-full.log`.
    - *Decided by Claude, owner to review:* the test asserts device `cuda` with precision `fake`,
      not §9.10's device `fake`. The take writer records the device the host reported, and every
      TTS host is a GPU process (§8.1). Precision `fake` and the all-zero `model_rev` still mark the
      take as fake. Follow-up for SPEC: amend §9.10 step 3.
    - Also done: `w2-env-qwen3tts` and `w2-env-voxcpm2`.
    - 123 of 148 units are done.
    - The pool run will end once the window-2 environment units finish, because it still counts
      `slice-t0` as failed. Restart it then with the done list, so the fault-test units start.
  - **14:58:**
    - `slice-t0`'s full suite finished: 2,765 passed, 4 failed.
    - Three of the four passed on rerun. They were port clashes with tests other units were running:
      `test_gpu_window_w2::test_a_hung_server_is_never_killed`, plus the two tests in
      `test_live_engine_ports.py`, which `suite-green` was writing at the time.
    - The fourth, `test_setup_scripts::test_no_forbidden_installs`, flagged `setup/setup-engine.sh:177`.
      That line is `"$UV" pip install --no-deps --no-build-isolation --no-index`, added by a window-2
      env unit.
    - *Decided by Claude, owner to review:* the line complies with the rule (uv, `--no-deps`); the
      test just didn't know that `"$UV"` is uv. The test now reads `"$UV"`, `$UV` and `${UV}` as
      uv, but not `$UV_*`, and it still flags bare `pip install` and uv installs without
      `--no-deps`. `tests/test_setup_scripts.py` gives 3 passed. Claude edited only the test,
      because `w2-env-zonos3` is editing `setup-engine.sh` now.
    - 124 of 148 units are done.
  - **15:05:**
    - **`suite-green` is done** (14:59). All five problems are fixed:
      - the hygiene hits are reworded; the chip test builds the foreign name as `'Lyre' + 'Bird'`;
      - the quit-chain test expects the D19 `mode` body;
      - the fake-device test uses a marker-file barrier instead of timing (10 of 10 runs passed);
      - the w1 test compares the run plans' names;
      - `helpers/live_engine.py` takes a per-port `flock` (`<tmp>/voxpop-live-engine-<port>.lock`, a
        900 s wait), and `test_live_engine_ports.py` proves concurrent runs take turns.
    - Its full suite gave 2,768 passed and 1 failed. The failure was `test_no_forbidden_installs`,
      fixed at 14:58 above.
    - 125 of 148 units are done.
    - The pool run is down to 1 slot (`w2-env-zonos3`, then `w2-build-zonos3-ggml`), and still
      counts `slice-t0` as failed. *Decided by Claude, owner to review:* rather than kill a unit
      mid-way through an environment build, two more units run outside the pool:
      - `fault-cuda-incident` (Opus, as the pool would, since it touches §10), the dependency of
        `fixture-db`;
      - `e2e-slice-status` (Sonnet).
    - **On the next restart**, `hold` whichever of these two has no done file and is still running.
  - **2026-12-15, 14:10 (wake-up 6, with the owner's "Continue"):**
    - The **weekly** usage limit stopped everything on 2026-12-10 at about 15:10. It reset on
      2026-12-15 at 09:00. Wake-up 6, set for 2026-12-10 at 18:02, couldn't run until now.
    - 125 of 148 units are done; 23 are left, including the 11 GPU units.
    - The two units running outside the pool, `fault-cuda-incident` and `e2e-slice-status`, were
      cut off before they wrote any files. `w2-env-zonos3` left `env.lock.json`, `uv.lock` and
      `tools/spike/spike_zonos3.py` to continue from.
    - No VoxPop processes were left running in WSL.
    - Resumed as task `w8r3s5evw`, with the 125-unit done list. No `hold` is needed: the units
      outside the pool are stopped, and the pool runs them now.
    - Running: `fault-cuda-incident`, `e2e-slice-status` and `fault-foreign-holder`, all on Sonnet
      under the pool's rule.
    - The LyreBird lease patch is still uncommitted in `c:\repos\MusicPrompter` (11 files), waiting
      for the owner's review.
    - Wake-up 7 is cron `300039dc` at 19:02 on 2026-12-15.
  - **2026-12-15, 15:00:**
    - The Claude Code session closed at about 14:46. That stopped the run, and the session-only
      wake-up cron went with it.
    - 129 of 148 units were done by then:
      - `e2e-slice-status` (14:29, which reported its result);
      - `fault-foreign-holder`, `fault-cuda-incident` and `fault-vram-poison`. Each wrote its done
        file, with the scenario test passing 3 runs, but was cut off during its full-suite run, so
        no full-suite result is recorded. `m0-fake-exit` runs the full suites anyway.
    - Resumed in the new session as task `w1mogrgwk`, with the 129-unit done list.
    - Running: `fault-fork-cpu-isolation`, `fault-hung-host` and `fault-engine-killed`.
    - Wake-up 7 was re-made as cron `88fdf753` at 19:02.
    - Note: closing the Claude Code session stops the build and the wake-up chain. Say "continue
      VoxPop" in a new session to restart both.
  - **2026-12-15, about 16:00: the owner is running their own GPU tests.**
    - **Hold every GPU unit until the owner says the card is free.** On every restart, pass
      `hold: ["w1-preflight-baseline", "w1-parity-smoke", "w1-golden", "w1-nq-probe", "w1-decide",
      "w2-spike-chatterbox-v3", "w2-spike-qwen3tts", "w2-spike-voxcpm2", "w2-spike-zonos3-cuda",
      "w2-spike-zonos3-ggml", "w2-wrapup"]` alongside `done`.
    - A GPU unit's own idle check isn't enough here. The owner's tests load and unload, so a gap can
      look idle, and two CUDA processes at once crash both.
    - Non-GPU units carry on. `w2-env-zonos3` checks for no CUDA context; the ggml build only
      compiles (CMake, at most 4 jobs); `m0-fake-exit` and `spec-module-map` use fakes or docs.
    - `fault-engine-killed` returned "partial" only because its full-suite run didn't finish. Its
      scenario passes at all 4 kill points, and it wrote its done file, so it counts as done
      (decided by Claude, owner to review).
    - This run counts `fault-engine-killed` as failed, so it won't start `m0-fake-exit`. When it
      ends, restart with the done list plus the hold above.
  - **2026-12-15, 16:20: build stopped for the owner's PC restart** (TaskStop on `w1mogrgwk`).
    - 132 of 148 units are done; `fault-hung-host` and `fault-fork-cpu-isolation` finished since
      15:00.
    - Cut off, to continue from their files:
      - `fixture-db`, in its full-suite run;
      - `w2-env-zonos3`, one minute into its `uv sync`. Downloaded wheels stay in uv's cache.
    - **To resume after the restart:** say "continue VoxPop". Pass the done list, plus the GPU-unit
      `hold` above, until the owner says their GPU tests are finished. The wake-up cron dies with
      the session, so set wake-ups again if the owner wants them.
    - **Follow-up, a possible real bug:** five fake `voxpop_engine.gpu_worker --host chatterbox`
      processes from tests (`--home /tmp/vp-test-*`) were still running about 1 h after their
      tests, most likely after the fault tests killed or hung their engine. They are fake, with no
      torch, so they never touched the GPU, and the PC restart clears them. But a real worker that
      outlives its engine would keep holding VRAM. Find which test leaks them, and check that a
      worker exits when its engine dies (stdin EOF, or parent gone, per SPEC). Suggested home: a
      small fix unit before `m0-fake-exit`, or `m0-fake-exit`'s own check.

## Earlier (2026-12-08)
- **`docs/SPEC.md` v1: in progress** (workflow `voxpop-spec-v1`, run `wf_5f53c71e-191`, started
  about 18:15 on 2026-12-08). Working files are in this session's scratchpad (`...\scratchpad\spec\`).
  `spec-inputs.json` there gathers every SPEC item from the review.
  - A conventions author writes §0–§1 and the section map.
  - Seven authors write §2–§18.
  - An integrator assembles `docs/SPEC.md` and adds §19 (module map) and §20 (decisions and open
    questions).
  - Two reviewers check it: traceability to PLAN v0.3, and buildability against the LyreBird and
    ChapterStream code. A fixer applies the findings that hold up.
  - **If cut off in this session:** resume with `resumeFromRunId: "wf_5f53c71e-191"` and the script
    in `workflows\scripts\voxpop-spec-v1-*.js`; finished agents replay from cache.
  - **History:** the first attempt hit the 5-hour usage limit before any agent finished. It was
    restarted at 9:31pm, after the reset. At the owner's request, a continuation is scheduled in
    this session for 2:31am on 2026-12-09, after the next reset. It resumes the spec if it was cut
    off, then builds M0 in small, restartable units with a done-list here.
- **Then:** build M0 on fake workers (PLAN §15).
- **The owner asked to continue at 9.31pm on 2026-12-08.** A one-shot resume prompt is scheduled
  in this session for then. If the session was closed, say "continue VoxPop" in a new one.
- **Workflow records** (for recovery; each journal has one `result` line per finished agent), all
  under `C:\Users\david\.claude\projects\c--repos-VoxPop\0d2c1463-8958-40b1-975b-1859db45a4c0\subagents\workflows\`:
  - `wf_62a8c7a1-f7c`: the review;
  - `wf_7e1b22bc-3a0`: plan v0.3.

## Model downloads (done: 2026-12-08 12:44–13:43; all 9 verified)
- Every model is pinned to an exact Hugging Face commit in `setup/models.lock.json`:
  - Chatterbox `5bb1f6ee`: English, Multilingual V2 and V3;
  - faster-whisper large-v3 and large-v3-turbo;
  - VoxCPM2;
  - Qwen3-TTS 1.7B Base, CustomVoice and VoiceDesign, plus Tokenizer-12Hz;
  - ZONOS3-Mini, without its browser build.
- Chatterbox English + V2 and both Whispers were copied from existing caches; the rest was
  downloaded. 59.8 GB in all.
- **Where:** `~/.local/share/voxpop/models/hf/hub` in WSL, in the standard Hugging Face layout.
  `refs/main` points at the pinned commit, so offline loads resolve to it.
  `models/MANIFEST.json` records the verification.
- **Tool:** `setup\download-models.ps1` (keeps the PC awake) runs `setup/download-models.sh`
  (a hash-pinned tools venv from `setup/tools.lock.txt`) and `setup/download_models.py`.
  - Each file is checked against Hugging Face's size and SHA-256.
  - Re-running skips verified files and resumes partial ones; `--check` reports without
    downloading. Logs are in `~/.local/share/voxpop/logs/`.

## Rules for any session working on VoxPop
- Read this file, then `docs/PLAN.md`. Read `docs/research/` notes as needed. They are
  subagent-produced and point-in-time, so check file:line references before relying on them.
- Don't commit; the owner commits.
- Never call, start, stop or modify ChapterStream or LyreBird. The approved LyreBird lease patch is
  shown to the owner as a diff before it's applied.
- Before any real GPU test, check nothing else is using the card and get the owner's go-ahead.
- Make no paid API calls (ElevenLabs, Google, Claude, GPT) without approval.
- Save progress to files as each phase finishes. The owner may run out of usage mid-session.
