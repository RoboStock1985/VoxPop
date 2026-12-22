# Done: w1-decide

Window 1's decisions, fixtures and research note, from window `20261216-w1`'s records, built on
2026-12-16 between 16:33 and 17:12 UTC. This is a gpu unit, but it loaded no model and used no
CUDA:
- every transcript was already in `judge-m0.json` and `nq-probe-data.json`;
- its only computation was pitch and energy, with librosa on the CPU.

Every decision is Claude's, owner to review. Details are in `docs/build/spec-errata/w1-decide.md`.

## What was built

- **`nq_placement`** (§16.8): `tools/nq_probe.py decide --window last-w1` fired **R1**, giving
  `cpu_int8`, provisional, because H wasn't recorded (D13).
  - The setting is stored as `cpu` in `~/.local/share/voxpop/db/voxpop.db`. The evidence is
    `<library>/Lab/gpu-windows/20261216-w1/nq-probe.json`.
  - `wrap_up` was re-run, so D12's copy is in `window.json`.
- **The golden manifest** `engine/tests/fixtures/golden/parity-v1-builtin.json` (§15.10, schema 1):
  - 30 cells with seeds, and run A and run B metrics with `library:` paths, plus the 6 repeats;
  - the tolerances, all at their floors because A and B are bit-identical;
  - a self-check of B against A, which passes;
  - the determinism summary, `env_lock_sha256`, `PATCH_VERSION`, the judge, items and settings;
  - `owner_verdict` null in every cell.
- **The capability manifest** `engine/voxpop_engine/capabilities/chatterbox.json` (§17.7, §15.8):
  - **`chatterbox-en`:**
    - determinism **`seed_reproducible`**;
    - safe length **500** (provisional; the limit stays 350);
    - `cfg_weight` and `exaggeration` both **fail**, so both are hidden (`effect: false`).
      `exaggeration` passes the pace metrics for information only;
    - expected call **64 s** and load **137 s**.
  - **`chatterbox-mtl-v2`:** 58 s and 80 s, from one render.
  - It also holds the evidence: the pairs, renders, F0 and energy features, and the times.
- **The NQ fixtures** `engine/tests/fixtures/nq/20261216-w1/*.json` (§16.10): 66 files, F 30 and
  K 36, each with all four judges' word rows, WER, CER and max gap. There's no H (D13).
- **The research note** `docs/research/2026-12-16-gpu-window-1.md`:
  - drafted by `gpu_window.py report`;
  - with hand-written "Results and decisions" and **"What waits for the owner"** sections.
- **The build scripts and their outputs**, kept with the window's evidence in
  `C:\Users\david\Music\VoxPop\Lab\gpu-windows\20261216-w1\w1-decide\`:
  - `w1_style_features.py`, run in `nq` with librosa on the CPU;
  - `w1_decide_build.py`, run in `control`;
  - `style-features.json` and `summary.json`.
  - Every rule comes from `tools/probe_rules.py`.

## Files

- `engine/voxpop_engine/capabilities/chatterbox.json` (new)
- `engine/tests/fixtures/golden/parity-v1-builtin.json` (new)
- `engine/tests/fixtures/nq/20261216-w1/` (new, 66 files)
- `docs/research/2026-12-16-gpu-window-1.md` (new)
- `docs/build/spec-errata/w1-decide.md` and this file
- Outside the repo:
  - the window's records: `nq-probe.json`, `window.json`, `wrap_up/` (with
    `wrap_up.aside-1` and `-2`), `note-draft.md` and `w1-decide/`;
  - the `nq_placement` row in the app home's database.

## Tests

- **G1 first (16:33 UTC):**
  - Windows `nvidia-smi.exe` showed 0–2 % and 2,684–2,697 MiB, five times;
  - the compute apps were the desktop's plus RoboStock's worker (PID 31760, allowed while idle);
  - the WSL `/proc` and Windows process scans found no LyreBird, ComfyUI, ChapterStream GPU work
    or VoxPop process. ChapterStream's backend and Ollama were up, with no context.
- **`... nq_probe.py decide --window last-w1`:** exit 0.
  - "R1: cpu_int8 (provisional), judge faster-whisper-large-v3 j_57d9ecf7dcd9a7c7 ...
    nq_placement = 'cpu' stored."
- **`... gpu_window.py report --window last-w1`:** exit 0.
  - "drafted .../docs/research/2026-12-16-gpu-window-1.md".
  - Re-run after the hand edit: exit 0, "exists and was left as it is".
- **`... -m pytest -q`** (run with `-p no:cacheprovider`): **2806 passed**, 3 warnings,
  28 min 12 s. This ran after the manifests and fixtures were written.
- **`... gpu_window.py run --window 20261216-w1 --plan w1 --only wrap_up`** (D12):
  - fail at 16:40, because of a foreign process; see errata 10;
  - **pass** at 17:10.

## Decisions (owner to review; errata items in brackets)

- The capability manifest is written at D6's path. The registry still reads the repo root's
  `capabilities/`, so the engine serves the provisional 120 s and 180 s until that's fixed [1].
- `exaggeration` is judged as style (§17.7), so it's hidden. Its pace effect is flagged for the
  owner, and the blind A/B is now optional [2].
- The pYIN and RMS parameters were fixed before any result was seen [3].
- Call time uses the p99 over all 146 renders; load time uses the worst (cold) host [4].
- Fixtures:
  - words are trimmed, per §8.9.2 against §16.10;
  - `owner_verdict` and `vad_speech_s` are null;
  - a few extra fields are added [5].
- The golden manifest:
  - reference: the built-in voice;
  - telemetry: from the host logs, checked 144 of 144;
  - additions: repeats and a self-check [6].
- `wrap_up` was re-run for D12, after waiting out a foreign GPU process, and was never touched
  [10].

## Follow-ups

- **Done, from the dependency and earlier window units:**
  - `w1-nq-probe`: ran `decide` with its inputs, R1. rtf_cpu under load (1.052) and the TTS
    slowdown (30 %) are in the note.
  - `window1-steps` / `window-rules`:
    - golden metrics and tolerances (`cell_metrics`, `golden_tolerances`);
    - determinism (`golden_pairs`, `compare_renders`, `determinism_class`);
    - capability (articulation rate from word rows; pitch and energy with librosa in `nq`);
    - safe length (`render_failures`, `safe_length`);
    - `decide`, then `wrap_up` for D12.
  - `w1-golden`: the manifest from `golden_a` and `golden_b`'s `renders.json`, with telemetry from
    the host logs, and the K set from the probe data.
  - `w1-parity-smoke`: host RAM and VRAM figures in the note.
- **Left, and for whom:**
  - **`registry` owner:** point `DEFAULT_CAPABILITIES_DIR` at
    `voxpop_engine/capabilities/`, so the measured times and determinism are served [1].
  - **Owner:**
    - the golden verdicts (15 min);
    - whether `exaggeration` counts as pace;
    - the optional blind A/B;
    - recording the owner kit (unlocks `parity-v1`, H, the label check and a real R2–R6
      decision);
    - re-measuring the idle baseline without RoboStock;
    - commits.
    - All of these are listed in the note's "What waits for the owner".
  - **`window1-steps` owner:** the H `label_checked` flag in `kit.json`. It's moot until there's
    a kit.
  - **Still open from earlier units, not this one's:**
    - `gpu_worker`: pass `engine` telemetry through;
    - `window1-steps`: a judge that transcribes nothing should be `fail`;
    - `window-runner`: the note draft counts `wrap_up` as running;
    - `backend-faster-whisper`: a T1 FLAC decode test.
  - **M4:** capability tests might use a narrower pYIN range, decided before their data [3].
  - **M1:** the scheduler should allow for the 30 % parity slowdown while the CPU judge runs, and
    decide on a limiter for clipped output.
