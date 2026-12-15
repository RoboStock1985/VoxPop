# Done: window-baseline-kit

Built `machine-baseline` (SPEC §17.2) and `kit-check` (§17.3) in `tools/gpu_window.py`,
replacing the window-runner's stubs. Also wrote the fixed texts,
`engine/tests/fixtures/golden/texts-v1.json`. The tests use fixtures only: nothing touched the
GPU, the lease, a model or a paid API.

## What it does
- **`machine-baseline [--sysmem-fallback TEXT] [--out FILE] [--force] [--json FILE]
  [--models DIR] [--home DIR]`**
  - Runs §17.2's table row by row, in order: 13 sections and 25 read-only probes, plus
    `nvcc --version` for each `cuda-*` toolkit and the owner's sysmem reading.
  - The probes are PowerShell (`Get-*` cmdlets only), Windows `wsl.exe` and `nvidia-smi.exe`
    through interop, WSL programs, and file reads. Each has a timeout; a program that overruns is
    sent SIGTERM and then abandoned, never killed.
  - Writes `docs/research/<UTC date>-machine-baseline.md`:
    - a summary table;
    - each section with every command (the whole PowerShell script, or the shell line) and its
      raw output, through `redact.redact_text` (§5.4.4);
    - or `not_measurable` with the reason (PLAN §6 Rule 3).
  - Never overwrites a note without `--force` (exit 2). `--json` also writes the record
    (schema 1).
  - Needs no window, no go-ahead and no lease, and creates no CUDA context.
  - Credential variables are registered for redaction and kept out of the programs'
    environment. The programs get the §3.4 tool environment (`hostenv.tool_env`).
- **`kit-check [--verbatim all|KEYS] [--label KEY=TEXT]... [--library DIR]`**
  - Measures `<library>/Lab/m0-owner-kit/<key>.wav|.flac` for r01, g01–g10 and p01:
    container, sample format, rate, channels, duration, peak, RMS, and the silence at each end.
  - Writes `kit.json` (schema 1). For each file it holds the SHA-256, the script text, the
    measurements, its defects and the owner's confirmation: `verbatim`, or the corrected
    `label`, which becomes the `transcript`.
  - `r01`'s record also has `trim`: the span that keeps at most 0.3 s of silence at each end.
  - Confirmations carry over while a file's SHA-256 and script are unchanged; a re-recorded
    file must be confirmed again.
  - Defects:
    - `missing`;
    - `ambiguous`: a `.wav` and a `.flac` for one key;
    - `format`;
    - `unreadable`;
    - `bit_depth`;
    - `sample_rate`: below 44.1 kHz;
    - `channels`: more than 2;
    - `peak`: at or above −1 dBFS;
    - `silent`;
    - `unconfirmed`.
  - Warnings (never blocking): `stereo` (mixed down), `ignored_file`, `pace` (a likely wrong
    text).
  - Exit codes: 0 accepted, 1 defects (`kit.json` is still written, with `accepted: false`),
    2 refused or bad usage.
- **`texts-v1.json`**
  - Schema 1, version `v1`, `en-GB`.
  - Each text has `key`, `role` (`reference`, `golden` or `passage`), `text` and `purpose`.
    `r01` also has `prompt_text`, the Qwen3-TTS clone prompt.
  - The texts were extracted from SPEC §17.3's table by script, so they are byte-exact.
- **The API for window 1's preflight:**
  - `collect_baseline(shell, models_dir=, sysmem_fallback=)` returns the record, and
    `render_baseline(doc)` renders it.
  - `real_shell(env, paths)` builds the real shell.
  - `check_kit(folder, texts, verbatim=, labels=, previous=, texts_info=)`, with `load_texts()`,
    `text_map()`, `kit_dir()` and `KIT_FILE`.

## Files
- `tools/gpu_window.py` (edited: the two subcommands, their parser entries and `main()`)
- `engine/tests/test_gpu_window_baseline.py` (new, 20 tests)
- `engine/tests/fixtures/golden/texts-v1.json` (new)
- `docs/build/spec-errata/window-baseline-kit.md` (20 items)

## Tests (2026-12-10)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_gpu_window_baseline.py`:
  **20 passed** (about 7 s).
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`
  (run with `-p no:cacheprovider`): **2721 passed, 2 failed, 1 xfailed** in 23 min. Neither
  failure is in this unit's files; both are known and already recorded by `window-runner`:
  - `test_hygiene::test_no_sister_app_names_outside_docs`: hits in other units' files
    (`setup/make_icon.py:311`, `ui/src/kit/fields.tsx:130`, `ui/src/state/booth.ts:6`,
    `ui/tests/chip.test.ts:27,58-60`). This unit's files are clean.
  - `test_launcher_source::test_quit_chain_steps`: stale since `launcher-selftest` (D19).
- The full run collected before this unit's last edits: `real_shell` taking the paths, and
  line wrapping. On the final code,
  `pytest -q tests/test_gpu_window_baseline.py tests/test_gpu_window.py tests/test_hygiene.py` gave
  **58 passed**, plus the one known hygiene failure.

How the tests stay safe:
- An autouse guard records any call of `interop.run_powershell`, `helpers.run_helper`,
  `gpu.real_readings`, `real_machine`, `spawn_keeper` or `real_shell`, and fails the test.
  (A probe swallows its own errors, so every reach is recorded rather than raised.)
- The real lease directory is guarded.
- Notes and kits go under `tmp_path` only.

**Checked by hand, outside the tests.** Every probe except the three `nvidia-smi` ones ran once
through the real shell. The full CLI also ran once, with the GPU probes refused, writing only to
the scratchpad: 13 sections, 30 checks, 26 measured. This found three things, all fixed:
- an `Lxss` subkey with no distro, which broke the WSL-disk probe;
- 5,471 `LiveKernelEvent` lines, now summarised by P1 code with the newest 200 listed;
- `nvlddmkm` events with no message text, which now show their property values.

**Acceptance: met.**
- On fixtures, `machine-baseline` renders all 13 §17.2 sections, in order. Each command and
  its redacted raw output is kept, or `not_measurable` with the reason.
- `kit-check` accepts a good kit: WAV and FLAC, 16- and 24-bit, 44.1 and 48 kHz.
- It reports each defect of a bad kit: missing, ambiguous, format, sample_rate, bit_depth,
  channels, peak, silent, unreadable and unconfirmed, one per file. The stereo warning and a
  corrected label don't block.

## Decisions
See `docs/build/spec-errata/window-baseline-kit.md`. The main ones:
- The event logs are summarised, with the newest 200 listed.
- `dmesg` keeps its exit code and line count, not the log.
- A toolkit without `nvcc` is measured ("no compiler"), not `not_measurable`.
- Machine identifiers that aren't secrets are kept.
- `--sysmem-fallback` is kept verbatim, with a token for §10.10.5.
- A note is never overwritten without `--force`.
- An unconfirmed file is a defect, and confirmations carry over by SHA-256.
- `r01`'s trim is recorded; the file is never changed.
- The `pace` warning is added here.
- "About 525 words" is in fact 482.

## Seen on the real machine (read-only, 2026-12-10)
For unit `machine-baseline` and the owner:
- **Display-driver trouble is frequent.**
  - 5,471 `LiveKernelEvent` entries in 180 days: P1 `193` ×3,695, `117` ×888 and `41a2` ×888.
    `117` is `VIDEO_TDR_TIMEOUT_DETECTED`. The first was on 2026-08-06; **the newest was today,
    2026-12-10T08:28:13Z**.
  - 584 `nvlddmkm` events: Id 13 ×511 ("Graphics SM Warp Exception … MMU NACK Errors"),
    Id 153 ×72 and Id 14 ×1. The newest was on 2026-09-25.
- `/usr/local/cuda-12.8` exists but has no `nvcc`; `cuda-13.3` has `nvcc` 13.3.
- `dmesg` and `/dev/kmsg` are readable, and `dmesg_restrict` is 0.
- The model cache is 9 models, all verified, 59.8 GB.

## Follow-ups from dependencies
- **window-runner, "replace the `kit-check` and `machine-baseline` stubs in `main()`": done.**
- **guard's GPU-window items, passed on by window-runner: left** for the first gpu unit
  (`w1-preflight-baseline`). They are: record a real PowerShell scan as a fixture; see what
  `--query-compute-apps` lists; confirm the ComfyUI match; run the scan in parallel with the
  samples. Each needs `nvidia-smi` or the guard's own files, which this non-gpu unit may not
  touch.
- **evidence-trail, "confirm that `nvidia-smi.exe -lms` flushes each line through interop":
  left** for the first gpu unit, for the same reason.
- **guard, "store the (idle) baseline": not this unit's.** It is the idle baseline, not the
  machine baseline. Left for `window1-steps`, as window-runner said.
- Nothing else in window-runner's follow-ups is meant for this unit.

## Follow-ups
- **machine-baseline (unit 129):**
  - Run `engine/py.sh ../tools/gpu_window.py machine-baseline`, adding `--sysmem-fallback "<the
    owner's reading>"` if the owner has given it. Without it, that check is `not_measurable`.
  - The three `nvidia-smi` probes have never run for real: `nvidia-smi.exe -q`, its
    `--query-gpu`, and WSL's `nvidia-smi`. They are read-only NVML queries.
  - The note is named by the UTC date. `--force` is needed to redo it.
- **window1-steps (the preflight):**
  - "§17.2 re-run": `collect_baseline(real_shell(env, paths), models_dir=paths.models_dir,
    sysmem_fallback=...)`. Keep the record with the window, for example
    `window.json["machine_baseline"]` or `preflight/machine-baseline.json`.
  - "The kernel log is readable": the `kernel.kmsg` entry's output starts with `readable`.
  - "The owner kit passes kit-check": `check_kit(kit_dir(library),
    text_map(load_texts()), previous=read_json(kit_dir(library) / KIT_FILE))["accepted"]`. A
    re-run keeps the owner's confirmations.
- **Whoever wires the version record (§10.10.5).** `evidence.version_record(sysmem_fallback=...)`
  wants the baseline's `doc["sysmem_fallback"]["value"]`: `prefer_no_fallback`,
  `prefer_fallback`, `driver_default`, `not_measurable`, or null if not recognised. Nothing
  stores it for the engine yet. Read it from the newest window's record, or make it a setting.
- **The owner:**
  - Record the kit (r01, g01–g10 and p01, texts in `texts-v1.json`) into
    `C:\Users\david\Music\VoxPop\Lab\m0-owner-kit\`.
  - Then run `kit-check --verbatim all`, or `--label KEY=TEXT` for anything misread.
  - Read NVIDIA Control Panel's "CUDA - Sysmem Fallback Policy" for `--sysmem-fallback`.
