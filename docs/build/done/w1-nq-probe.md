# Done: w1-nq-probe

Window 1's NQ placement probe (SPEC §17.4 `nq_gpu` and `nq_cpu`, §16.7's no-CUDA confirmation),
plus the optional `v2_smoke` and `wrap_up`, in window `20261216-w1` on 2026-12-16 (UTC). A gpu
unit, run over three sessions: 15:37 (blocked by the judge's decode clash), 15:41–16:07 (`nq_cpu`
passed, `nq_gpu` hit a false incident) and 16:12–16:30 (everything else). Every decision is
Claude's, owner to review; details in `docs/build/spec-errata/w1-nq-probe.md`.

## What was built

Nothing: this unit owns no files. It ran the window's steps with `tools/gpu_window.py`. The two
code fixes it found were applied by the orchestrating session (see "Decisions").

## Results (evidence in `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w1\`)

| Judge | Placement | Load | rtf_J median F / K | Repeats identical | Errors | Memory |
|---|---|---|---|---|---|---|
| `large-v3` | `gpu_fp16` | 24.8 s | 0.140 / 0.130 | 5 of 5 | 0 | device +4,195 MiB alone (peak 7,211); `VmHWM` 3,155 MiB |
| `large-v3-turbo` | `gpu_fp16` | 3.4 s | 0.064 / 0.057 | 5 of 5 | 0 | device +2,090 MiB (peak 5,409); `VmHWM` 2,511 MiB |
| `large-v3` | `cpu_int8` | 12.6 s | 0.912 / 0.792 | 5 of 5 | 0 | `VmHWM` 3,742 MiB after load, 4,146 at the end |
| `large-v3-turbo` | `cpu_int8` | 5.7 s | 0.606 / 0.538 | 5 of 5 | 0 | `VmHWM` 3,216 MiB |

- Sets: H 0 (no owner kit, D13: `not_run`), F 30, K 36 for every judge.
- **No-CUDA confirmation (§16.7):** `libcuda_mapped` false and `dxg_opened` false in every sample
  of both CPU judges (187 for `large-v3`, 73 for turbo), after the load and after each
  transcription.
- `threads_16`: `not_run` (the worker's `cpu_threads` is fixed at 8, §16.4; H not recorded).
- **M0 judge:** `judge-m0.json` has all 144 golden renders transcribed, 0 missing.
- **rtf_cpu under load** (`golden_b` re-run): median **1.052** (29 of 30 under load), against
  0.912 alone. Run B's rtf_tts rose from 0.73 to 0.96 with the judge working beside it. The new
  B renders are bit-identical to the old ones, so `judge-m0.json` still matches.
- **`v2_smoke`:** pass. `chatterbox-mtl-v2`, built-in voice, one line: load 43.8 s, rtf 1.06,
  no CUDA at `ready`, peak 6,659 MiB device-wide, `VmHWM` 5,297 MiB.
- **`wrap_up`:** pass. No VoxPop process, lease free, Windows memory +17 MiB from the baseline;
  `window.json` closed with every step `pass`; `note-draft.md` drafted. `nq_placement` is
  `pending` for `tools/nq_probe.py decide`.
- Incident `i_82897b9925a7d5c8` (the false "no CUDA-capable device", 15:42) is `recovered`: the
  canary passed at 16:15.

## Tests (the unit's commands; window id `20261216-w1`)

- `... gpu_window.py run --window 20261216-w1 --plan w1 --only nq_gpu --continue-after-incident`:
  exit 0, "canary pass", "nq_gpu pass" (16:13:41–16:17:45). The bare `--only nq_gpu` is refused
  while the window is stopped by the incident, so the flag was needed (errata 5, 8).
- `... --only nq_cpu`: exit 0, "nq_cpu pass" (15:45:29–16:07:44, second session). Not re-run, as
  the resume note asked.
- `... --only golden_b` (optional, rtf_cpu under load): exit 0, "golden_b pass" (16:19:30–16:24:02).
- `... --only v2_smoke`: exit 0, "v2_smoke pass" (16:25:41–16:27:59).
- `... --only wrap_up`: exit 0, "wrap_up pass" (16:29:42–16:29:47).
- G1 before each GPU step: Windows `nvidia-smi.exe` 0–7 %, 2,725–2,862 MiB (baseline 2,676,
  RoboStock's context included); RoboStock's worker (PID 31760) 0.0–0.9 % at 1,161.7 MiB, allowed
  while idle and never touched; no LyreBird, ComfyUI, ChapterStream GPU work or VoxPop process;
  the lease free. RoboStock stayed idle throughout, so there was no wait.

## Decisions (owner to review; errata items in brackets)

- The judge's PyAV clash was fixed in `backends/faster_whisper.py` `judge_audio()` (decode with
  faster-whisper's own helpers minus `metadata_errors`; no re-lock) [1].
- §14.8's table wins over its note: a GPU `nq` host does not get the lock's
  `CUDA_VISIBLE_DEVICES=""`; fixed in `worker_client._environment()` [5].
- The 15:42 incident was configuration, not the device; continued with the canary [5, 8].
- `nq_cpu` ran while the window was stopped (allowed: CPU-only, `later_ok`) [6].
- `golden_b` was re-run for rtf_cpu under load; checked bit-identical by SHA-256 [8].
- `v2_smoke` ran last, after the required steps [3, 7].
- The drafted note's "1 running" (`wrap_up` itself) is left for the owner's hand edit [9].

## Follow-ups

- **Done from `w1-golden`:** ran `nq_gpu` and `nq_cpu` after the decode fix; re-ran `golden_b`
  for rtf_cpu under load (now measured).
- **Left, for others:**
  - `w1-decide`: run `tools/nq_probe.py decide --window last-w1` (R1, `nq_placement`). Inputs:
    `nq-probe-data.json` (4 judges, F and K), `judge-m0.json`, `golden_b`'s
    `rtf_cpu_under_load_median` 1.052 and the TTS slowdown under the CPU judge (0.73 to 0.96).
    The old `golden_b.aside-1/` and `nq_gpu.aside-1/` folders are kept, nothing deleted.
  - `backend-faster-whisper` owner: a T1 test that decodes one real FLAC through `judge_audio()`
    in the `nq` env (T0 never reaches PyAV) [1].
  - `gpu-worker-faults` / `window1-steps` owner: a fatal CUDA error before any context
    ("no CUDA-capable device" with the card hidden) should be a host start-up failure, not a
    device incident (§10.9.1) [5]; a judge that transcribed nothing should be `fail`
    (`w1-golden` errata 2).
  - `window-runner` owner: the note draft counts `wrap_up` as running [9].
  - `gpu_worker` owner: `v2_smoke`'s patch telemetry is null, like `golden_a`'s
    `speech_tokens` (`w1-golden` errata 4).
  - Owner (after the window, no GPU): the golden verdicts (15 min) and the capability A/B
    (10 min) listed in `note-draft.md`; the H label check is `not_run` without the kit (D13).
