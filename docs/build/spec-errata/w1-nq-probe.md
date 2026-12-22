# Spec errata: w1-nq-probe

Window `20261216-w1`, steps `nq_gpu`, `nq_cpu`, `v2_smoke` and `wrap_up` (SPEC §16.7, §17.4).
All decisions are Claude's, for the owner to review. First run 2026-12-16 15:37–15:40 UTC (items 1–4);
resumed at 15:41 UTC after the decode fix landed (items 5 onwards).

## 1. The judge couldn't decode any file, so `nq_gpu` and `nq_cpu` would have measured nothing (§16.7, §17.4) — fixed 15:40 UTC

- **Status at the resume:** the fix below was applied to `backends/faster_whisper.py` as
  `judge_audio()` (by the orchestrating session, decided by Claude; see `docs/STATUS.md`). The
  rest of this item is the first run's record.

- **Problem:** this is `w1-golden`'s errata 1, and it isn't fixed yet.
  - The `nq` env pins `faster-whisper==1.2.1` and `av==19.0.2`.
  - `backends/faster_whisper.py` (`transcribe`, about line 526) passes the file path to
    `whisper.transcribe`.
  - faster-whisper's `decode_audio` then calls `av.open(..., metadata_errors="ignore")`, which
    PyAV 19 rejects.
  - I reproduced it at 15:37 UTC with no model loaded and CUDA hidden:
    `faster_whisper.audio.decode_audio(golden_a/A.g01-s1.flac)` gave
    `TypeError: open() got an unexpected keyword argument 'metadata_errors'`.
- **What running the steps now would record:**
  - Every `asr.transcribe` fails with `internal`.
  - `judge_one` records a non-fatal error but leaves the judge `pass` (`w1-golden` errata 2), so
    both steps would end `pass` with 0 transcripts.
  - The only figures left would be load times, VRAM and RSS. No rtf_J, no WER or CER, no
    agreement on F, no detection on K, and no stability repeats.
  - The no-CUDA confirmation would cover only the load and a failed decode, not "loaded and
    transcribing" as §16.7 asks.
  - So `nq_placement` (R1) couldn't be decided from them.
- **Decision:**
  - I did **not** run `nq_gpu` or `nq_cpu`.
  - This unit owns no files, so I didn't patch the backend or the env lock. Both belong to done
    units (`backend-faster-whisper`, `env-nq`).
  - The unit returns `blocked`. The window stays open, and its four steps stay `pending`.
- **The fix, checked on the CPU** (for whoever is allowed to edit `backends/faster_whisper.py`):
  - In `backends/faster_whisper.py`, decode the file with faster-whisper's own steps, minus the
    rejected keyword. Then pass the array to `transcribe`:

    ```python
    def decode_16k_mono(path: str | Path) -> "np.ndarray":
        """faster-whisper 1.2.1's decode_audio without ``metadata_errors``, which PyAV 19
        rejects: the same resampler (s16 mono 16 kHz) and frame helpers, as float32."""
        import gc, io
        import av
        import numpy as np
        from faster_whisper import audio as fw_audio
        resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
        raw, dtype = io.BytesIO(), None
        with av.open(str(path), mode="r") as container:
            frames = fw_audio._ignore_invalid_frames(container.decode(audio=0))
            frames = fw_audio._group_frames(frames, 500000)
            for frame in fw_audio._resample_frames(frames, resampler):
                arr = frame.to_ndarray()
                dtype = arr.dtype
                raw.write(arr)
        del resampler
        gc.collect()
        return np.frombuffer(raw.getbuffer(), dtype=dtype).astype(np.float32) / 32768.0

    # in transcribe():
    segments, info = whisper.transcribe(decode_16k_mono(job.audio), **transcribe_kwargs())
    ```
  - This keeps PyAV's resampler, so the judge hears the same 16 kHz audio faster-whisper would.
    That matters because the probe compares judges. It needs no new package and no re-lock.
  - Checked at 15:42 UTC in the `nq` env (no model loaded, `CUDA_VISIBLE_DEVICES` empty), with
    the scratch script
    `C:\Users\david\AppData\Local\Temp\claude\s\359586016014\scratchpad\decode_fix_check.py`.
    It decoded these three files to float32 at
    16 kHz, finite, with the same duration as the file:
    - `golden_a/A.g01-s1.flac`: 2.480 s;
    - `known_bad/g01-s1.insert_gap.flac`: 5.480 s;
    - `known_bad/g01-s1.truncate_tail.flac`: 1.803 s.
  - A T1 check in the `nq` env should decode one real FLAC through this path. T0 runs on fakes
    and never reaches PyAV, which is why the clash wasn't caught.
  - Another option is to pin `av` to a release that still accepts `metadata_errors`, then
    re-lock and rebuild `nq`. That's slower, and it touches `env-nq`'s lock.

## 2. Same-day limit: `nq_gpu` and `v2_smoke` must run on 2026-12-16 UTC (§17.1, `gpu_window.py` go-ahead check)

- **Finding:** `run` lets only CPU-only `later_ok` steps (`nq_cpu`, `wrap_up`) run on a later
  day. `nq_gpu` and `v2_smoke` are GPU steps, so they can run in `20261216-w1` only before
  00:00 UTC on 2026-12-17 (the end of 2026-12-16 UTC; midnight in London).
- **Decision:** I left the window open, and I didn't run `wrap_up`. Once the decode fix is in,
  re-running this unit today runs all four steps in §17.4's order.
  - If the fix lands after midnight UTC, `nq_gpu` (and the optional `v2_smoke`) need a
    continuation window with its own preflight. `nq_cpu` and `wrap_up` can still run in
    `20261216-w1` on a later day.

## 3. `v2_smoke` not run ahead of the NQ steps (§17.4 "optional, last")

- **Problem:** `v2_smoke` doesn't need the judge, so it could have run now.
- **Decision:** not run. §17.4 puts it last because it is optional. An incident there (a fatal
  CUDA error stops the window's GPU steps, §17.1) must not cost the required `nq_gpu`. It runs
  last in the re-run.

## 4. G1 at 15:37–15:40 UTC: idle, with RoboStock allowed (owner's decision of 2026-12-16)

- **Windows:** five samples of `nvidia-smi.exe` read 0–1 % utilisation and 2,667–2,758 MiB.
  The baseline is 2,676 MiB.
- **Compute apps:** desktop apps, plus RoboStock's worker, PID 31760.
  - The worker read 0.0 % and 1,161.7 MiB by `\GPU Engine(pid_31760*)` and
    `\GPU Process Memory(pid_31760*)`. It is allowed while idle, and I didn't touch it.
- **Windows process scan:** ChapterStream's backend (PID 41308, uvicorn) and its Next.js
  frontend, Ollama, and RoboStock's api, web, worker and Postgres processes are running. None of
  them has GPU work, as in `w1-golden`. No LyreBird and no ComfyUI.
- **WSL:**
  - No VoxPop, LyreBird, ComfyUI or ChapterStream process is running, and WSL `nvidia-smi`
    reads 2,671 MiB.
  - The lease is free. `/proc/locks` has one FLOCK, from PID 182 (cron) on inode 782. That's
    not the lease file `~/.local/state/gpu-lease/nvidia0.lock` (inode 1714).
- **Result:** the card was idle. No GPU step was started, for the reason in item 1.

## 5. `nq_gpu` hit a false "device incident": the `nq` lock hides the GPU from the GPU host too (§14.8, §17.1)

- **What happened** (15:42:30–15:42:46 UTC, after G1 at 15:41–15:42 read idle):
  - `--only nq_gpu` started an `nq` host in `gpu_fp16` (PID 61695) under the lease. The guard said
    `clear` (99 MiB foreign, RoboStock's idle context).
  - `WhisperModel(..., device="cuda")` failed at once: `CUDA failed with error no CUDA-capable
    device is detected`. The host exited 2 (`EXIT_FATAL_CUDA`).
  - The runner classed that as a device incident, `i_82897b9925a7d5c8` (`cuda_error`). VRAM
    settled (2,784 to 2,660 MiB in 2.7 s). The step is `fail`, and `window.json` `stopped` is
    `device_incident`. No NVRM or Xid line in `nq_gpu/logs/kernel.log`, only WSL's usual
    `dxgkio_escape: Ioctl failed: -22`.
- **Cause: configuration, not the device.**
  - `setup/envs/nq/env.lock.json` has `"host_env": {"CUDA_VISIBLE_DEVICES": ""}`.
  - `worker_client._environment()` passes the lock's `host_env` as `extra` to `hostenv.build()`,
    and `extra` overrides `host_settings()`. So **every** `nq` host, the GPU one included, gets
    `CUDA_VISIBLE_DEVICES=""`.
  - Checked by hand in the `nq` env (no model, no lease; a device count only):
    `ctranslate2.get_cuda_device_count()` is **1** with §14.8's GPU environment and **0** with
    `CUDA_VISIBLE_DEVICES=""`.
  - The GPU placement had never been started in real mode before; T0 uses fakes, and T1's
    self-check runs `--device cpu`.
- **SPEC conflict:** §14.8's table says `CUDA_VISIBLE_DEVICES` empty is for "`nq` in CPU mode"
  only, but the note under it says the fixed values are the env's `host_env`, which "every host in
  this env gets" (§14.6's lock table). `envcheck`'s `ctranslate2` row (§14.7) also wants it empty,
  and reads it from `host_env`.
- **Decision (owner to review):**
  - The table wins: the GPU `nq` host must not get `CUDA_VISIBLE_DEVICES`.
  - **The fix, for the `worker-client` or `hostenv` owner** (this unit owns no files, so I didn't
    make it). In `worker_client._environment()`, before `hostenv.build()`:

    ```python
    if self.host == NQ_HOST and not self.cpu_nq:      # §14.8: CPU mode only
        host_env = {k: v for k, v in host_env.items() if k != "CUDA_VISIBLE_DEVICES"}
    ```

    That keeps the lock (and `env_lock_sha256`) unchanged, so `nq` needs no re-stamp. A T0 test:
    a real-mode `nq` client with `device="cuda"` builds an environment without
    `CUDA_VISIBLE_DEVICES`; with `device="cpu"` it is `""`.
  - Moving the variable out of `host_env` instead would change the lock's hash and the stamp, and
    `envcheck`'s `ctranslate2` row would need the CPU value from elsewhere: slower.
  - **The incident is a false positive.** Re-running `nq_gpu` needs
    `--continue-after-incident`, which runs the plan's canary (a fresh `chatterbox` host, one short
    line) first. I recommend that, once the fix is in: the device did nothing wrong, the settle
    was clean and the canary checks it anyway.
  - Suggest (for the `window1-steps` or `gpu-worker-faults` owner): a fatal CUDA error raised
    before any context could exist ("no CUDA-capable device", with `CUDA_VISIBLE_DEVICES` empty)
    should be a start-up failure of the host, not a device incident (§10.9.1).

## 6. `nq_cpu` ran while the window was stopped, and passed (§17.4, §16.7)

- **Decision:** I ran `nq_cpu` (15:45:29–16:07:44 UTC) without waiting for `nq_gpu`.
  - The runner allows it: the incident stop holds back GPU steps only, and `nq_cpu` is a CPU-only
    `later_ok` step.
  - Its figures don't depend on `nq_gpu`. §17.4 lists `nq_gpu` first only so the GPU steps stay
    on the window's day, and so the CPU runs with "nothing else running".
- **Nothing else running:** the WSL load average was 0.10 at the start. On Windows, ChapterStream's
  backend, Ollama, RoboStock's processes and another session's ChapterStream poll script were up,
  but idle. No GPU step ran meanwhile.
- **Results** (`nq_cpu/step.json`, `nq_cpu/judges.json`, `judge-m0.json`): H 0 (no kit, D13),
  F 30 and K 36 for each judge, with 0 errors.
  - `large-v3` `cpu_int8` (`j_57d9ecf7dcd9a7c7`):
    - load 12.57 s (built 7.54 s, warm-up 4.50 s);
    - rtf_J median over F **0.912** (0.506–2.013), and 0.792 over K;
    - 5 of 5 repeats identical (words and timestamps);
    - `VmHWM` 3,742 MiB after load and 4,146 MiB at the end; `VmRSS` 3,637 and 3,976 MiB.
  - `large-v3-turbo` `cpu_int8` (`j_9efedc7ff8201e9c`):
    - load 5.72 s (warm-up 3.27 s);
    - rtf_J median over F **0.606** (0.265–1.456), and 0.538 over K;
    - 5 of 5 repeats identical;
    - `VmHWM` 3,216 MiB; `VmRSS` 3,047 MiB.
  - **No-CUDA confirmation (§16.7):** `libcuda_mapped` false and `dxg_opened` false in every
    sample: 187 for large-v3 and 73 for turbo, taken after the load and after each transcription.
  - **M0 judge:** all 144 golden renders transcribed (114 from `golden_a`, 30 from `golden_b`),
    none missing, so `w1-decide` has the per-cell judge metrics' inputs.
- **The decode fix works for real:** 2 × 71 probe transcriptions plus 114 more, with no error.
  Spot check: `g01-s1` is heard word for word as its script; `g01-s1.truncate_tail` loses
  "noticed".
- **`threads_16`: `not_run`.** The worker's `cpu_threads` is fixed at 8 (§16.4), and H isn't
  recorded without the kit.
- **Not measured yet: rtf_cpu under load** (`golden_b` ran while the judge couldn't decode). It
  needs a `golden_b` re-run (about 4 min of GPU). I suggest doing that in the continuation, after
  `nq_gpu` (item 7). Otherwise `w1-decide` records it as `not_run`.

## 7. `v2_smoke` and `wrap_up` not run yet (§17.4 order)

- **Decision:** both wait for `nq_gpu`.
  - `v2_smoke` is optional and last, so an incident there can't cost the required `nq_gpu` (item 3).
    It is also a GPU step, so it now needs `--continue-after-incident`.
  - `wrap_up` closes the window and drafts the note, so it goes after every other step.
- **The window stays open:** `nq_gpu` `fail`, `nq_cpu` `pass`, `v2_smoke` and `wrap_up` `pending`,
  and `stopped` is `device_incident` (`i_82897b9925a7d5c8`, outcome `open`).
- **To finish, once item 5's fix is in, before 00:00 UTC on 2026-12-17:**
  1. G1, with RoboStock allowed while idle.
  2. `... gpu_window.py run --window 20261216-w1 --plan w1 --only nq_gpu --continue-after-incident`.
     The canary runs first, then `nq_gpu`.
  3. Optional: `--only golden_b` (rtf_cpu under load, item 6).
  4. `--only v2_smoke`, then `--only wrap_up`.

## 8. Third run (resumed 16:12 UTC): both fixes in, G1 idle, `nq_gpu` re-run after the incident

- **Fixes checked in the tree:** `judge_audio()` in `backends/faster_whisper.py` (item 1) and
  `worker_client._environment()` dropping the lock's `CUDA_VISIBLE_DEVICES` for a GPU `nq` host
  (item 5), both applied by the orchestrating session.
- **G1 at 16:13 UTC:** Windows `nvidia-smi.exe` five samples 0–7 % (one 7 % blip, the desktop),
  2,752–2,862 MiB against the 2,676 MiB baseline. Compute apps: desktop apps and RoboStock's worker
  (PID 31760) at 0.0–0.9 % and 1,161.7 MiB by its GPU counters: allowed while idle, not touched.
  Windows scan: ChapterStream's Next.js frontend, Ollama (idle), RoboStock's api, web, worker and
  Postgres processes, another session's ChapterStream poll script; no ChapterStream backend this
  time, no LyreBird, no ComfyUI. WSL: no VoxPop, LyreBird, ComfyUI or ChapterStream process,
  load 0.23; `/proc/locks` has only cron's FLOCK (inode 782), not the lease (inode 1714).
- **Decision:** ran `--only nq_gpu --continue-after-incident` at 16:14 UTC (the canary first), as
  item 5 recommends: the incident was a configuration fault, not the device.
- **Result (16:13:41–16:17:45 UTC, exit 0):** the canary passed (16:13:53–16:15:08), incident
  `i_82897b9925a7d5c8` is now `recovered` and `stopped` is cleared. `nq_gpu` **passed**
  (16:15:09–16:17:45): guard `clear` (136 MiB foreign, RoboStock idle), H 0, F 30, K 36 for
  each judge, 0 errors, settle clean (3,324 to 2,784 MiB in 2.3 s, host 0 MiB).
  - `large-v3` `gpu_fp16` (`j_d9463a120049ee78`): load 24.8 s; rtf_J median **0.140**; 5 of 5
    repeats identical; device delta 4,195 MiB alone (peak 7,211 MiB device-wide); `VmHWM`
    3,155 MiB after load, `VmRSS` 922 MiB after load and 994 MiB at the end.
  - `large-v3-turbo` `gpu_fp16` (`j_f6a0fbfa09f2a613`): load 3.4 s; rtf_J median **0.064**;
    5 of 5 identical; device delta 2,090 MiB (peak 5,409 MiB); `VmHWM` 2,511 MiB, `VmRSS`
    987–997 MiB.
- **G1 between steps (16:19 UTC):** 0–3 %, 2,728–2,748 MiB, RoboStock 0.0 % at 1,161.7 MiB.
- **Decision: re-ran `golden_b` (16:19 UTC) for rtf_cpu under load** (`w1-golden`'s follow-up):
  about 4 minutes of GPU. The old folder moves to `golden_b.aside-*`, nothing deleted.
  `judge-m0.json` (written by `nq_cpu` only) names the B renders by path; runs A and B were
  bit-identical in `w1-golden` (its errata 3), so I compare the new B renders' hashes with the
  old ones afterwards.
- **`golden_b` re-run result (16:19:30–16:24:02 UTC, exit 0): pass.** 30 renders, 0 missing,
  settle clean (7,084 to 2,714 MiB in 2.2 s). The CPU judge (`large-v3` `cpu_int8`,
  `j_57d9ecf7dcd9a7c7`) transcribed 30 of run A's files, 29 of them while run B generated:
  **rtf_cpu under load median 1.052** (0.912 alone on F in `nq_cpu`).
  - Run B's rtf_tts median rose from **0.73** (old run, judge failing at once) to **0.96** with
    the judge really transcribing beside it: CPU contention slows the TTS host by about a third.
    A finding for `w1-decide` and the placement decision (R1).
  - **All 30 new B renders are bit-identical** (SHA-256) to the old ones in
    `golden_b.aside-1/`, so `judge-m0.json`'s 30 B transcripts still match the files; no `nq_cpu`
    re-run needed.
  - `nq-probe-data.json` was rewritten by `golden_b` and still holds all four judges (sources
    `nq_gpu` and `nq_cpu`) and `tts` `rtf_a`/`rtf_b`.
- **G1 before `v2_smoke` (16:25 UTC):** 0 %, 2,725 MiB; RoboStock 0.0 % at 1,161.7 MiB;
  ChapterStream's backend (PID 41308) running but with no GPU context. Ran `--only v2_smoke`.
- **`v2_smoke` result (16:25:41–16:27:59 UTC, exit 0): pass.** `chatterbox-mtl-v2`, built-in
  conditionals (D13), one line (`g01`, `language_id` `en`): no CUDA at `ready`; start 6.4 s,
  load 43.8 s, warm-up 9.5 s, generation 2.8 s, rtf 1.06; device 2,679 MiB before CUDA, 6,639
  after weights, peak 6,659; `max_memory_reserved` 3,322 MiB; `VmHWM` 5,297 MiB after load,
  `VmRSS` 3,205 MiB after 60 s at rest; settle clean (6,647 to 2,678 MiB, host 60 MiB). Patch
  telemetry is null (as `golden_a`'s `speech_tokens`: `w1-golden`'s errata 4).
- **`wrap_up` result (16:29:42–16:29:47 UTC, exit 0): pass.** No VoxPop process left; the lease
  free; Windows 2,693 MiB used, +17 MiB from the 2,676 MiB idle baseline (at most +256).
  `window.json` `closed` at 16:29:45.858Z with every step `pass`; incident
  `i_82897b9925a7d5c8` `recovered`; `note-draft.md` written. `nq_placement` is `pending` until
  `tools/nq_probe.py decide` runs (`w1-decide`).
- **`nq_gpu` per set** (from `nq_gpu/judges.json`): `large-v3` rtf_J median 0.140 over F
  (0.109–0.212) and 0.130 over K; turbo 0.064 over F (0.046–0.121) and 0.057 over K.

## 9. The drafted note counts `wrap_up` as "running" (§17.1, `gpu_window.py report`)

- **Problem:** `wrap_up` drafts `note-draft.md` during its own run, so the summary reads
  "Steps: 10 pass, 1 running" although `window.json` ends with all 11 (canary included) `pass`.
- **Decision:** left as is; the note is a draft the owner edits by hand (its own header says so),
  and `window.json` is the record. Follow-up for the `window-runner` owner: count `wrap_up` as
  passing when it drafts the note, or redraft after the step's state is saved.
