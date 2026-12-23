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

- **2026-12-23, M1's spec (owner asleep; the 01:01 wake-up's instructions):** SPEC v2 is written to the defaults
  in `docs/build/m1-planning/inputs/INDEX.md` §2 for all 39 owner questions, each marked "*Default adopted (Q-id),
  owner to review*" where its rule is stated. Five of them change a schema, route or slice boundary, so look at
  these first:
  - QA-4, the Booth's preview and export: one `booth-line` preset (dead-air cuts, 80 Hz high-pass, about −20 dB RMS,
    −3.5 dBFS true peak, 44.1 kHz; WAV 24-bit or MP3 192 kbps);
  - QB-5, a narrated line with no usable take: the chapter is still mastered, with a bed-only gap, a blocking
    "line missing" flag, and a failed proof;
  - QB-2, the 15-minute checkpoint: it holds back every Perform in the book until approved, per book, asked again
    after a cast change;
  - QB-1, local engines' attempts: 3 retries after the first take (new seed, sampling change, clause split);
  - **QB-15, superseded working masters: the one exception.** Its default (delete the file 1 h after a newer master
    replaces it) contradicts PLAN §5.3 ("masters are never purged automatically"), and PLAN wins, so the spec
    follows PLAN and keeps every master file. The deletion is written beside it as the recommended change, for the
    owner to decide.

## M0 COMPLETE: 149 of 149 units (2026-12-16 19:23)
- **Window 1 (`20261216-w1`):** every step passed.
  - The NQ judge's placement is **CPU int8**: rule R1, provisional until the H set is
    recorded (D13).
  - Judge speed on F (the time to transcribe ÷ the audio's length):

    | Judge | GPU fp16 | CPU int8 |
    |---|---|---|
    | large-v3 | 0.140 | 0.912 |
    | large-v3-turbo | 0.064 | 0.606 |

- **Window 2 (`20261216-w2`):** each engine's verdict, judged on p01 against a word-error-rate
  bar of 0.15:

  | Engine | Verdict | WER | RTF |
  |---|---|---|---|
  | Chatterbox V3 | works | 0.005 | 0.681 |
  | Qwen3-TTS 1.7B | works | 0.005 | 1.870 |
  | VoxCPM2 | works | 0.000 | 0.236 |
  | ZONOS3-Mini ggml-CUDA (built with CUDA 13.3) | works | 0.000 | 0.128 |
  | ZONOS3-Mini CUDA server | **blocked**: head_dim 32 has no attention path on sm_120 | – | – |

  - The research note is `docs/research/2026-12-16-gpu-window-2.md`.
  - Window 1's note is `docs/research/2026-12-15-gpu-window-1-request.md`; also see
    `note-draft.md` in Lab.
- **Owner to-do:**
  1. D17, the double-click. **Done by the owner 2026-12-18 in real mode:** the window opened as SPEC §18.6.6
     says it should with no voices: the Booth preview shows "No voices yet" and no Perform button. The owner
     found it "mostly a blank screen" (2026-12-22). The Perform steps in `docs/build/m0-fake-exit.md` work
     only in fake mode (`VoxPop.exe --fake`), which has a built-in voice; real voices arrive in M1a.
  2. After the windows, with no GPU: the golden verdicts (~15 min) and the capability A/B
     (~10 min). See `w1-nq-probe`'s and `w1-decide`'s done files.
  3. Review every "decided by Claude" item and `docs/build/spec-errata/`.
  4. Commit VoxPop.
  5. LyreBird: the lease patch is committed (154858e). The load-limit change was undone when its models went
     back to the fast disk; the repo is clean.
- **Open follow-ups:** `docs/build/followups-open.md`, plus each GPU unit's done file. Main ones:
  - a T1 real-FLAC test for `judge_audio()`;
  - a judge that transcribed nothing should `fail`;
  - a fatal CUDA error before any context should be a start-up failure, not a device incident;
  - patch telemetry is null.
- **Next:** plan M1 in small restartable units, once the owner has reviewed M0 (not started).
- **Models (owner, 2026-12-17): fast copies in use, full copy on E:.**
  - `~/.local/share/voxpop/models` is the original ext4 folder again (Whisper turbo loads in 4.8 s; 61 s from
    E:). The external copy is `E:\AI Models\VoxPop\models`, with the same files.
  - `config.py` still allows a model cache under `/mnt/` (SPEC §4.3), for models kept only on E:.
  - `setup/download_models.py` still writes to the ext4 folder; new models belong on E: (M1).
  - Everything else: `E:\AI Models\_migration\PROGRESS.md`.
- **First real run of the engine (2026-12-17 17:26, throwaway home and library): works.**
  - `chatterbox-en`, default voice, one line through `POST /booth/segments`: a 3.76 s take about 90 s after a
    cold start, then ~41 s for the CPU check. Word-perfect; verdict `listen` (QC flag `encode_gain`, peak 0.99).
    Clean shutdown, no incident, nothing left running.
  - ComfyUI started at 17:25:44 and shared the card for part of it; all its jobs succeeded.
  - The window in real mode, checked 2026-12-22 (headless Chrome, real home and library): no errors; the Booth
    preview shows SPEC §18.6.6's empty state, because real mode has no voices until M1a.
- **The desktop icon is back on demo mode** (2026-12-22: `setup\install.ps1 -Fake`, self-test passed; shortcut
  `VoxPop.exe --fake`), because real mode has nothing to do until M1a adds voices. It ran the real engine from
  2026-12-17 to 2026-12-22. *Claude's slip:* when switching it to real mode, Claude told the owner they could type
  a line and click Perform; that is true only in fake mode. Switch back with `install.ps1` (no `-Fake`) when M1a lands.
- **M1 planning started 2026-12-22** (owner: "Do it"). Four workflows: gather M1's inputs and fold M0's errata
  into SPEC (running together), then write M1's SPEC sections, then split M1 into units. Resume note and working
  files: `docs/build/m1-planning/README.md`. No M1 code until the owner has reviewed the spec and the units.
  Snapshot at 15:33 (owner low on usage): gather's 12 readers done, 16 files saved in `inputs/`, critics running;
  fold's classifiers 4 of 8 returned, SPEC.md not yet changed. The README says how to resume.
  2026-12-23 01:01 (owner's wake-up): gather 15 of 16 done (only INDEX.md left); fold: wave 1 of 3 folded and
  checked (§6–8, §12, §13, §15–16), wave 2 resumed part-way, wave 3 and the assembly not started; SPEC.md unchanged.
  ~02:00: gather finished (`inputs/INDEX.md`, the brief); workflow 3 (SPEC v2: ten authors, then integration once
  the fold has finished, six reviews and fixes) launched as run `wf_87b689f7-0d3` while the fold finished wave 2.
  02:15 workflow 3 paused (owner at 91%; its authors had saved nothing); 06:01 both resumed (fold: 29 of 38 done,
  wave 3 part-way; workflow 3's authors starting fresh).
  2026-12-23 15:59: **the fold finished, so `docs/SPEC.md` is v1.1 (M0 as built)**. The owner's review items are
  in §20; the fold's record is `docs/build/m1-planning/errata/FOLD-SUMMARY.md`. Workflow 3's ten authors and its
  registry finished by about 15:50, and all 729 M1 requirements are claimed: 727 met, 2 deferred with a reason. The
  5-hour limit stopped the integration step at about 16:01; resumed 20:18, same run, nothing redone.
  ~20:47: **SPEC v2 draft 1 joined** (`docs/SPEC.md`, 31,905 lines, §0–§34); its six reviews and fixes follow.
  Workflow 4 (the unit split) is written and was reviewed independently. The 13 major problems the review found
  are fixed and regression-tested, and it launches once SPEC v2 is final.
  *Decided by Claude, owner to review:*
  - M1's build markers go in `docs/build/m1/`, apart from M0's.
  - The plan's dependencies enforce slice order and keep GPU units last: each slice waits for the whole previous
    slice, and each GPU-window phase for the rest of its slice.
- **Images (owner, 2026-12-22):** new pictures may be made locally with FLUX through ComfyUI, as ChapterStream's
  `scripts/genre_banners.py` does; GPU rules apply. The icon, splash and UI icons stay code-drawn (SPEC §18.5).

## Machine notes for GPU and build units (2026-12-15, read before any CUDA work)
- **The owner's other models share this WSL:** Flux, other TTS apps, Whisper and more. Don't break
  their environments:
  - never install, remove or upgrade system packages, and never run sudo;
  - never change `/usr/local/cuda`, update-alternatives or `/etc/ld.so.conf.d`;
  - never change the default gcc or g++, or anything outside VoxPop's own folders: the repo and
    `~/.local/share/voxpop`.
  - If something system-wide is missing, record it as a blocker for the owner (D14).
- **Toolkits on the machine** (Ubuntu 26.04, glibc 2.43; the default g++ is 15.2):
  - `/usr/local/cuda` points to **13.3**, the system default. Leave it.
  - **12.8** is installed too (nvcc, cudart-dev). The owner added it on 2026-12-15, plus gcc-14
    and g++-14, cmake 4.2 and cargo 1.93.
- **CUDA 12.8's nvcc can't compile on this glibc.** `crt/math_functions.h` clashes on
  `cospi`, `sinpi` and `rsqrt` ("exception specification is incompatible"), with both g++-14 and
  g++-15.
  - CUDA 13.3 compiles sm_120 code fine with the default g++.
  - Any JIT compile through nvcc 12.8 (`PATH=$CUDA_HOME/bin`, e.g. the ZONOS3 CUDA spike's
    flashinfer, tilelang or torch extensions) may hit this. If it does, record it as a finding;
    don't patch system headers.
  - A VoxPop-owned workaround (e.g. an include shim inside VoxPop's own folders) is allowed if
    you record it as decided by Claude.
- **ZONOS3's ggml server is built with CUDA 13.3**
  (`setup/envs/zonos3/ggml-build.json` `build_cuda_home`; decided by Claude, owner to review).
  - The ZONOS3 environment's torch stays cu128 with `CUDA_HOME` 12.8.
  - `tools/spike/spike_zonos3.py` `ggml_server_argv` sets `LD_LIBRARY_PATH` from the lock's 12.8.
    The ggml spike should use the record's `toolchain.cuda_home` (13.3) instead.
- **Owner's rule, 2026-12-16 16:40: every newly downloaded AI model goes in `E:\AI Models`**
  (`/mnt/e/AI Models` in WSL). It already holds `Ollama`.
  - This applies to any VoxPop download from now on: new engines, new checkpoints and HF
    snapshots.
  - Never download a model into WSL's own disk or a cache folder again.
  - The 9 models already in `~/.local/share/voxpop/models` (54 GB, 2026-12-08) stay where they
    are unless the owner asks to move them.
  - M0 needs no new downloads.
  - **Follow-up for M1, the model manager:**
    - make `setup/download_models.py` and the engine's model root accept `E:\AI Models` (e.g.
      `E:\AI Models\hf\hub`, the HF layout);
    - support more than one model root, or a per-model link;
    - measure load times from `/mnt/e`: WSL reads Windows drives over 9P, which is much slower
      than ext4 for multi-GB checkpoints.
- **Owner's decision, 2026-12-16 14:45: VoxPop's GPU units may run alongside the RoboStock
  worker.**
  - The worker is `python -m robostock.cli worker`, PID 31760, from `C:\repos\RoboStock\RoboNews`.
    It holds an idle CUDA context: about 2.7 GB, 0% use.
  - For the idle check, treat that one process as allowed while it stays idle. Never touch it.
  - If it becomes active (utilisation above about 10% for more than a few seconds, or memory
    climbing), don't start a new model load or generation. Wait between steps until it is idle
    again, and record the wait.
  - Any other app on the card still blocks, as before.
  - The idle baseline measured now includes RoboStock's context. Record that in the window notes
    so it can be measured again on a truly idle card later.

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
  - **2026-12-15, 16:36: resumed after the PC restart** (owner: "continue VoxPop").
    - WSL started fresh, with no VoxPop processes left. The GPU showed 19 GB in use, which is the
      owner's tests, so the GPU hold stays.
    - *Decided by Claude, owner to review:* added unit `worker-orphans` for the leak above.
      `m0-fake-exit` now depends on it. `m0-units.json` has 149 units, `M0-PLAN.md` has an
      addendum, and the script's pre-patch copy is `.bak-1640`.
    - Resumed as task `w518sy130`, with the 132-unit done list and the 11 GPU units on `hold`.
    - Running: `w2-env-zonos3`, `worker-orphans` (Opus) and `fixture-db` (Sonnet).
    - Wake-up 7 is cron `4f2705ed` at 19:02. Its prompt also says to keep the GPU hold until the
      owner releases it.
  - **2026-12-15, about 16:45: PAUSED at the owner's request.**
    - The owner's own test reported that VoxPop's use of WSL was interfering with it. The build was
      stopped (TaskStop on `w518sy130`), and the wake-up cron `4f2705ed` was deleted.
    - **Do not restart until the owner says so.**
    - **Update, about 16:50:** the owner said "Pause the work for now, I'll continue later and you
      can do all tests including GPU."
      - **The GPU hold is released** for the next continue: resume with the done list only, no
        `hold`.
      - GPU units still check that the card is idle first, as the rules say.
      - Set the wake-up chain again only if the owner asks.
    - Cut off: `w2-env-zonos3`, `worker-orphans` and `fixture-db`. Each continues from its files.
    - One orphaned fake `gpu_worker` (VoxPop's own test process, parent PID 1) was left behind. It
      **ignored SIGTERM for over 8 s** and needed SIGKILL. This is more evidence for the
      `worker-orphans` bug: a worker that outlives its engine, and doesn't stop on SIGTERM.
    - WSL then had no VoxPop processes. `wsl --shutdown` was not used.
    - 132 of 149 units are done.
    - **19:02:** wake-up 7 fired anyway, although its cron had been deleted. It was ignored
      because of the pause: nothing was restarted and no wake-up 8 was set. No crons are left in
      the session.
  - **2026-12-15, 19:08: resumed at the owner's request ("continue VoxPop").**
    - Task `w0ed3dq1v`, with the 132-unit done list and **no GPU hold**.
    - Ready now: `w2-env-zonos3`, `worker-orphans` and `fixture-db`.
    - The GPU units still wait on `m0-fake-exit`. At 19:07 the card showed about 17.8 GB in use
      on the Windows side (not WSL); each GPU unit checks the card is idle before it starts.
    - **20:18:** 135 of 149 done: `w2-env-zonos3`, `fixture-db` and `w2-build-zonos3-ggml`.
      - `w2-build-zonos3-ggml` finished as **blocked (D14)**: WSL has no CUDA 12.8 toolchain.
      - **Owner action, a system change:** run
        `sudo apt install cuda-nvcc-12-8 cuda-cudart-dev-12-8 cmake cargo gcc-14 g++-14` in
        WSL, then `setup/setup-engine.sh zonos3 build-ggml`.
      - Until then, `w2-spike-zonos3-ggml` records "blocked" without using the GPU.
      - `worker-orphans` is still running; `m0-fake-exit` and the GPU units wait on it.
    - **20:48–21:10:** the owner installed the toolchain. The ggml build then found that CUDA
      12.8 can't compile on glibc 2.43 (see "Machine notes" above).
      - **Decided by Claude, owner to review:** build the ggml server with the installed CUDA
        13.3, through a new `build_cuda_home` in ggml-build.json that `setup-engine.sh` reads.
      - No system settings changed: `/usr/local/cuda` is still 13.3 and the default g++ is still
        15.2. The owner's install only added side-by-side packages.
      - The owner is AFK: "carry on until VoxPop is done", with the GPU available.
      - **21:06: built.** `zonos3-server`, `sm_120a`, SHA-256 `3c19622b…`. The setup and gpu_window tests pass (3 and 48).
    - **22:27: build run finished. 138 of 149 are done. Every unit without the GPU is done.**
      - **`m0-fake-exit` passed.**
        - `install.ps1 -Fake` gave exit 0, the desktop shortcut now starts `VoxPop.exe --fake`,
          and the self-test passed.
        - Full T0 suite: 2,804 passed and 1 failed. The failure is the flaky
          `test_a_hung_server_is_never_killed` (see `worker-orphans`). `spec-module-map` later
          gave 2,805 passed.
        - The e2e suite passes.
        - The record is `docs/build/m0-fake-exit.md`. Open follow-ups are in
          `docs/build/followups-open.md`.
      - **Owner's step (D17):** double-click the VoxPop desktop icon (fake mode). The steps are
        in `docs/build/m0-fake-exit.md`, "The owner's pending check".
      - **`spec-module-map` is done:** SPEC §19 now has the module table.
      - **`w1-preflight-baseline` blocked at its idle check, correctly.**
        - The owner's **RoboStock worker** (`python -m robostock.cli worker`, PID 31760, from
          `C:\repos\RoboStock\RoboNews`, started 21:28) holds a CUDA compute context.
        - Not touched: it is another app's process. No GPU work was done.
      - **23:51 (wake-up 8):** still held.
        - A background watcher (task `bz2o5cu5i`) checks every 2 min, for up to 11 h. Once the
          card has no other compute process for 3 checks in a row, it exits and the build
          resumes with the 11 GPU units.
        - Wake-up 9 is cron `f0cb6237` at 04:32.
      - **04:32 (wake-up 9):** still held by RoboStock PID 31760 (0% use, 2.7 GB). The watcher is still waiting. Wake-up 10 is cron `81cf8ae0` at 09:32.
      - **09:32 (wake-up 10, the last):** still held by RoboStock PID 31760.
        - The watcher (task `bz2o5cu5i`) keeps checking until about 11:00. It only resumes the
          build if this session is still open and the card has stayed clear.
        - The auto-continue chain is finished; no more wake-ups are set.
        - **For the owner:** close the RoboStock worker, then say "continue VoxPop" to run the
          11 GPU units.
      - **10:52:** the watcher timed out with the card still held by RoboStock PID 31760.
        Nothing is running. Waiting for the owner.
      - **14:45:** the owner allowed the GPU units to run alongside the RoboStock worker (see
        "Machine notes"). Build resumed with the 138-unit done list.
      - **~15:45: 141 of 149.** `w1-preflight-baseline`, `w1-parity-smoke` and `w1-golden` are
        done.
        - `w1-nq-probe` blocked: the real Whisper judge can't decode any file. The `nq` env pins
          faster-whisper 1.2.1 with PyAV 19, which rejects `av.open(metadata_errors=...)`. So
          `golden_b`'s CPU judge transcribed 0 of 30, and "rtf_cpu under load" is not measured.
        - **Decided by Claude, owner to review:** applied the unit's fix in
          `engine/voxpop_engine/backends/faster_whisper.py`.
          - The new `judge_audio()` decodes with faster-whisper's own frame helpers and PyAV
            resampler, minus the rejected keyword, and passes 16 kHz mono float32 to
            `transcribe`. The T0 stubs still get the path.
          - No new package and no re-lock.
          - `test_backend_faster_whisper.py`: 49 passed. A real `A.g01-s1.flac` decoded on the CPU
            in the `nq` env to 2.48 s, all values finite.
        - **Follow-ups:**
          - a T1 test that decodes one real FLAC through the backend;
          - re-measure `golden_b`'s rtf_cpu under load in a later window;
          - `window1-steps`: a judge that transcribed nothing should be `fail`, not `pass`.
        - `nq_gpu` and `v2_smoke` must run before 00:00 UTC on 2026-12-16 (the window's same-day
          rule). Resumed at once.
      - **~16:15:** `w1-nq-probe`, second run.
        - `nq_cpu` **passed**. On F, large-v3 `cpu_int8` had an rtf of 0.912 and large-v3-turbo
          0.606, with 0 errors and 5/5 identical repeats. The no-CUDA confirmation is recorded.
        - `nq_gpu` **failed**: "no CUDA-capable device is detected", incident
          `i_82897b9925a7d5c8`. The nq lock's `host_env` `CUDA_VISIBLE_DEVICES=""` was passed to
          the GPU nq host as well. RoboStock was not involved. The window is now stopped.
        - **Decided by Claude, owner to review:** `worker_client._environment()` drops the
          lock's `CUDA_VISIBLE_DEVICES` for a GPU nq host. §14.8's table wins over its note, and
          hostenv still sets the empty value for the CPU judge.
          - The lock and its hash are unchanged.
          - A new test, `test_the_nq_lock_hides_the_card_only_from_the_cpu_judge`, was added.
          - `test_worker_client.py` and `test_hostenv.py`: 52 passed.
        - **Next, for `w1-nq-probe` (before 00:00 UTC on 2026-12-17):**
          1. Check G1.
          2. Run `--only nq_gpu --continue-after-incident`.
          3. Optionally `--only golden_b` (rtf_cpu under load).
          4. `--only v2_smoke`.
          5. `--only wrap_up`.
    - Wake-ups back on at the owner's request: wake-up 8 of 10 is cron `7a2d53c3` at 23:51 (session-only), and each wake-up sets the next.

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
