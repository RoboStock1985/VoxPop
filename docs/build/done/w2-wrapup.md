# Done: w2-wrapup

Window 2 (`20261216-w2`) is judged, closed and written up, on 2026-12-16 between 19:14 and
19:23 UTC. **Every target engine has a final verdict with its evidence**, and the research note
`docs/research/2026-12-16-gpu-window-2.md` is drafted, with a hand-written results section.

| Engine | Verdict | p01 WER / CER (bar 0.15) | RTF |
|---|---|---|---|
| `chatterbox-v3` | **works** | 0.005 / 0.001 | 0.681 |
| `qwen3tts` | **works** | 0.005 / 0.006 | 1.870 |
| `voxcpm2` | **works** | 0.000 / 0.000 | 0.236 |
| ZONOS3-Mini, ggml-CUDA | **works** | 0.000 / 0.000 | 0.128 |
| ZONOS3-Mini, CUDA server | **blocked** (no p01; head_dim 32 has no attention path on sm_120) | — | — |

No verdict changed in judging: all four provisional `works` held, and the CUDA server's
`blocked` stands. Every decision is Claude's, for the owner to review; details are in
`docs/build/spec-errata/w2-wrapup.md` (8 items).

## What was done
- **G1 (19:14–19:15 UTC, read-only):**
  - Windows `nvidia-smi.exe` through WSL interop: 0–1 % over five samples, 2,687–2,709 MiB.
    The only compute context was RoboStock's idle worker, PID 31760, which is allowed and
    wasn't touched.
  - Windows process scan: no LyreBird or ComfyUI. ChapterStream's dev frontend and backend, and
    Ollama, held no context.
  - WSL: no VoxPop or GPU process, no `libcuda` mapping, and the lease free.
  - Both steps are CPU-only anyway (erratum 6).
- **`judge`** (19:15:27–19:17:53): **pass**.
  - The M0 judge `j_57d9ecf7dcd9a7c7`: large-v3 at `edaa852e…`, `cpu_int8`, faster-whisper 1.2.1
    on ctranslate2 4.9.2, run in a CPU `nq` host. It loaded in 51.7 s and took 20–25 s per p01.
    It made no CUDA context: `libcuda` was never mapped and `/dev/dxg` never opened.
  - It heard each of the four `p01`s. WER, CER and the transcript went into each
    `spikes\<engine>.json`, with `provisional: false`.
  - What the judge got wrong or heard differently:
    - `chatterbox-v3`: one substitution, "fated" for "faded";
    - `qwen3tts`: one repeated word, "every every";
    - `voxcpm2` and ZONOS3 ggml: none.
- **`wrap_up`** (19:19:58–19:20:00): **not_measurable**, rc 0.
  - No VoxPop process was left, and the lease was free.
  - `memory_back` couldn't be measured, because the tool finds no idle baseline (erratum 1).
    Read by hand instead: 2,691 MiB, +15 MiB from window 1's 2,676 MiB, so memory was back.
  - `decisions.spikes` was recorded with `complete: true`, `window.json` was closed, and
    `note-draft.md` was written.
- **`report`**: drafted the note from the records.
  - Then a section "Results and decisions (written by hand by `w2-wrapup`)" was added (erratum 7):
    - the verdict table;
    - what the judge heard;
    - each engine's findings for M4 and the owner;
    - the close, time and machine notes;
    - the owner's list.
  - A re-run of `report` leaves the edited note as it is (rc 0).

## Files
- **Written:**
  - `docs/research/2026-12-16-gpu-window-2.md` (the unit's own file: drafted, then edited);
  - `docs/build/spec-errata/w2-wrapup.md`;
  - this file.
- **Written by `gpu_window.py`**, in `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w2\`:
  - `judge\` (`step.json`, `judge.json`, `logs\`);
  - `wrap_up\step.json`;
  - the four judged `spikes\*.json`;
  - in `window.json`: the steps' states, `decisions.spikes` and `closed`;
  - `note-draft.md`.
- No code changed.

## Tests
1. `MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/gpu_window.py run --window last-w2 --only judge`
   gave **rc 0**: "judge pass".
2. `… run --window last-w2 --only wrap_up` gave **rc 0**: "wrap_up not_measurable (memory_back:
   no idle baseline …)" (erratum 1).
3. `… report --window last-w2` gave **rc 0**, twice:
   - first "drafted …/docs/research/2026-12-16-gpu-window-2.md from 20261216-w2";
   - after the hand edits, "exists and was left as it is; the fresh draft is …/note-draft.md".
4. `py.sh -m pytest -q -p no:cacheprovider tests/test_hygiene.py` (fakes): **3 passed**.

## Acceptance: met
- Every target engine of §17.5 has a final verdict in `spikes\<engine>.json`, with its evidence:
  `chatterbox-v3`, `qwen3tts`, `voxcpm2` and ZONOS3-Mini (`works` by ggml-CUDA, `blocked` by
  the CUDA server; erratum 5).
- The judged ones also have `judge\judge.json`.
- `window.json` `decisions.spikes.complete` is true.
- The window-2 note is drafted, with the hand-written results.

## Decisions (errata items in brackets)
- `wrap_up`'s `not_measurable` is accepted; memory was checked by hand [1].
- `spikes\<engine>.json` is the authoritative record; the step folders' `spike.json` copies are
  the in-window snapshot [2].
- The WER is over the judge's 203 normalised words, not `passage.words` (201) [3].
- The verdicts stay `works` despite the clipping and the doubled word; both are flagged for the
  owner's listening [4].
- ZONOS3-Mini's verdict is its working path's [5].
- G1 was done although the steps are CPU-only [6].
- The note keeps the draft, plus a hand-written section [7].
- `STATUS.md` isn't edited [8].

## Follow-ups
- **Taken from the dependency `w2-spike-zonos3-ggml`:**
  - "Run `judge` on `a1.p01.flac`, ideally before 00:00 UTC": **done**, at 19:15 UTC.
    WER 0.000.
  - "The note should give ZONOS3's outcome (CUDA server blocked, ggml-CUDA works, RTF 0.128,
    12.4 GB)": **done**.
- **Also addressed to `w2-wrapup` by the other w2 units, all done in the note:**
  - From `w2-spike-chatterbox-v3`: the final verdict, the `pkuseg` download and the clipping in
    `p01`.
  - From `w2-spike-qwen3tts`: the final verdict, and these figures:
    - RTF 1.87, without flash-attn and non-streaming;
    - the 28.5 s clone prompt;
    - both VRAM figures;
    - the 0 MB context reading.
  - From `w2-spike-voxcpm2`: the final verdict, and these findings:
    - compiled against eager RTF, and the 188 s against 98 s load;
    - 7,545 MB (7,673 MiB delta);
    - 11.4 GB RAM;
    - the `cuda:0` pitfall.
  - From `w2-spike-zonos3-cuda`: no p01, and the verdict stays `blocked`. The note also gives:
    - the three runs and the incident;
    - the toolchain workaround as an override;
    - the blocker analysis;
    - the 18.1 GB delta, about 8 GB of it the codec worker.
  - From `window2-steps`: `judge`, `wrap_up`, then `report`: done.
- **Left for others:**
  - **The `window-runner` owner (`tools/gpu_window.py`):**
    - `find_baseline` should compare `(date, n, part)`, so window 2 finds window 1's baseline on
      the same date. With that fix, `wrap_up`'s `memory_back` would measure [1].
    - Refresh `<step>/spike.json` after `judge`, or label it a snapshot [2].
  - **Whoever updates `docs/STATUS.md` next:** link `docs/research/2026-12-16-gpu-window-2.md`,
    and mark window 2 done (M0's window-2 exit) [8].
  - **M4:** the per-engine items in the note's "Per engine" section, and the earlier units'
    follow-ups. These include:
    - the ZONOS3 adapter on the ggml path;
    - flash-attn and streaming for Qwen;
    - VoxCPM2's `device="cuda"` and warm caches;
    - pre-provisioning `pkuseg`.
  - **The owner:**
    - Listen to the four `p01`s, starting with chatterbox-v3 (clipping, "fated") and qwen3tts
      ("every every").
    - Decide where `pkuseg`'s download should live.
    - Re-measure the idle baseline without RoboStock.
    - Optionally record the owner kit.
    - Review the errata and commit.
