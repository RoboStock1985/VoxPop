# Spec errata: window-baseline-kit

Unit `window-baseline-kit` (`tools/gpu_window.py` `machine-baseline` and `kit-check`, and
`engine/tests/fixtures/golden/texts-v1.json`). Each item gives the SPEC section, the problem, and
the decision taken (by Claude, owner to review).

## §17.2 The machine baseline

1. **"Each command and its raw output" vs. volume.** On this machine, 180 days hold 584 display-driver
   events and 5,471 `LiveKernelEvent` entries. One line each would bury the note.
   *Decision:* both probes print a summary first: counts by provider and Id, or by P1 code with the
   first and last dates. The newest 200 then follow, one line each, and a last line says how many
   older ones aren't listed. Every other probe keeps its output whole.
2. **nvlddmkm events have no message text.** `Get-WinEvent` returns an empty `Message` for them,
   because the provider's message file isn't resolvable. *Decision:* the line falls back to the
   event's property values. These carry the useful part, for example "Graphics SM Warp Exception on
   (GPC 5, TPC 6, SM 1): MMU NACK Errors".
3. **"Whether `dmesg` and `/dev/kmsg` are readable".** The SPEC asks whether they are readable, not
   for their content. *Decision:* the note keeps `dmesg`'s exit code and its line count, not the log
   itself, which runs to thousands of lines and may hold anything. A failed `dmesg` is a measured
   answer ("not readable"), not `not_measurable`. For `/dev/kmsg`, the probe opens it read-only and
   non-blocking and reads one record. It keeps only readable or not, and the record's size.
4. **`/proc/meminfo` (three fields) and "CPU model".** *Decision:* the note shows the filtering
   command (`grep -E '^(MemTotal|MemAvailable|SwapTotal):' /proc/meminfo`,
   `grep -m1 '^model name' /proc/cpuinfo`) and what it prints. That is that command's raw output.
5. **"The summary of `<models>/MANIFEST.json`".** *Decision:* one line gives when it was updated,
   the number of models and how many are verified, the total size and the number of file records.
   Then one line per model gives its status, `repo@revision` (8 characters), file count, size and
   verification time. The 193 per-file records aren't copied.
6. **Toolkits: `cuda-*` and toolkits without `nvcc`.**
   - *Decision:* `cuda-*` is taken literally, so the `cuda-12` and `cuda-13` symlinks are listed and
     `nvcc --version` runs for each name.
   - *Decision:* a toolkit with no `bin/nvcc` is recorded as **measured** ("no compiler: … doesn't
     exist"), not `not_measurable`: the absence is the answer.
   - The section also records whether `/usr/local/cuda-12.8` exists (M0-PLAN unit
     `machine-baseline`).
   - Reality on 2026-12-10: `/usr/local/cuda-12.8` exists but has no `nvcc`; `cuda-13.3` has
     `nvcc` 13.3.
7. **"Through §5's redaction filter".**
   - *Decision:* `redact.redact_text` (§5.4.4) runs on every command, output and reason, and on
     the owner's sysmem reading.
   - In the tool, credential variables (the names §5.4.5 classes as credentials) are registered as
     live secrets and kept out of every program's environment.
   - Machine identifiers that aren't secrets are kept: the GPU's UUID and serial in
     `nvidia-smi -q`, the user name in paths, and the process names on ports. §5.4.4 doesn't
     cover them, and the note is the owner's own.
8. **The CUDA sysmem fallback policy.**
   - *Decision:* `machine-baseline --sysmem-fallback TEXT` records the owner's reading verbatim,
     redacted.
   - A token for the version record (§10.10.5, `evidence.version_record(sysmem_fallback=...)`) is
     taken from the first clause: `prefer_no_fallback`, `prefer_fallback` or `driver_default`. It
     is null when the text isn't recognised.
   - Without the flag, the check is `not_measurable` with the reason. Nothing provokes the fallback.
9. **Where the note goes, and overwriting.**
   - *Decision:* the default is `docs/research/<UTC date>-machine-baseline.md`.
   - An existing note is never overwritten without `--force`. Without it the run is refused
     (exit 2) and nothing is changed, like `report`'s rule.
   - `--json FILE` also writes the structured record (schema 1), for window 1's preflight or the
     version record.
10. **"Read-only, no window needed".** *Decision:* `machine-baseline` needs no go-ahead flag and
    no window, takes no lease, and isn't refused in fake mode, since it only reads. It never creates
    a CUDA context: `nvidia-smi` reads through NVML, and `nvcc --version` only prints. A test checks
    that every PowerShell probe uses only `Get`, `Test`, `Join`, `Sort`, `Group`, `ForEach`,
    `Select` and `Where` cmdlets, and that every program is on a fixed list.
11. **"The distro's `BasePath`".**
    - *Decision:* every registered distro is listed, marked `(default)` and `(this distro)`
      (`$WSL_DISTRO_NAME`), with the `.vhdx` files in its `BasePath`. The SPEC names `ext4.vhdx`;
      the probe lists any `*.vhdx` there.
    - `Lxss` subkeys without a `DistributionName` are skipped. This machine has one, and it made
      the first real run fail.
12. **PowerShell output.** *Decision:* every PowerShell probe first sets UTF-8 console output, and
    prints explicit strings rather than PowerShell's width-dependent tables. Times are UTC ISO-8601.
    The scripts were run once for real (read-only, with no GPU probe) to check them; see the done
    file.

## §17.3 The owner kit and the fixed texts

13. **What kit-check reports.**
    - *Decision: defects* (any one stops the kit being accepted):
      - `missing`;
      - `ambiguous`: both `.wav` and `.flac` for one key;
      - `format`: not WAV or FLAC, or not lossless PCM;
      - `unreadable`;
      - `bit_depth`: 8-bit, 32-bit or float;
      - `sample_rate`: below 44.1 kHz;
      - `channels`: more than 2;
      - `peak`: at or above −1 dBFS;
      - `silent`: peak below −60 dBFS, `audio.SILENT_PEAK_DBFS`;
      - `unconfirmed`.
    - *Warnings* (never blocking): `stereo` (it is mixed down), `ignored_file`, `pace`.
    - Exit codes: 0 accepted, 1 defects, 2 refused or bad usage (no kit folder, an unknown key,
      or `--verbatim` and `--label` for the same key).
    - `kit.json` is written even when the kit isn't accepted, with `accepted: false` and the list
      of defects.
14. **"No noise suppression or other processing"** can't be measured from the file. *Decision:*
    it isn't checked. The peak defect's message repeats the rule.
15. **The owner's confirmation.**
    - *Decision:* `--verbatim all|r01,g03,...` confirms that files were read as written.
      `--label KEY=TEXT` records the corrected label, and the transcript becomes the label.
    - A confirmation is kept while the file's SHA-256 and its script text don't change, so a
      re-run needs no flags. A re-recorded file has to be confirmed again.
    - An unconfirmed file is a defect, because the labels feed the golden set's WER.
16. **"`r01` … with silence trimmed to at most 0.3 s at each end".**
    - *Decision:* kit-check never changes the file. `r01`'s record carries
      `trim: {start_s, end_s, keep_silence_s: 0.3}`, measured with the take QC's lead/tail rule:
      per-sample level below −50 dBFS, `audio.SILENCE_LEVEL_DBFS`.
    - §15.6 says the host is given the reference file unchanged. The trim is for whoever cuts the
      clip.
17. **File names, formats, peak.**
    - *Decision:* file names are compared case-insensitively, so `R01.WAV` is `r01`. Other files
      in the folder are `ignored_file` warnings.
    - WAVEX (WAVE_FORMAT_EXTENSIBLE, common for 24-bit) counts as WAV.
    - The peak is measured over all channels, which is stricter than the mixdown.
18. **A plausibility check, added here.** *Decision:* a `pace` warning when the reading pace over
    the sounding part is outside 1.2–4.5 words a second. It catches a file saved under the wrong
    key, and never blocks.
19. **"About 525 words"** (§16's H set, the owner kit). The twelve texts in §17.3's table hold 482
    words (484 by whitespace). *Decision:* the texts are copied exactly from the table, which is
    the source. The 525 is approximate.
20. **`texts-v1.json`'s format isn't specified.** *Decision:* `{"schema": 1, "version": "v1",
    "language": "en-GB", "source", "texts": [{"key", "role", "text", "purpose"}]}`, where `role` is
    `reference` (r01), `golden` (g01–g10) or `passage` (p01).
    - `r01` also has `prompt_text`: its first two sentences, Qwen3-TTS's clone prompt per §17.3.
    - The texts were extracted from the SPEC table by script, so they are byte-exact. This
      includes the em dashes in g09 and the straight quotes and apostrophes.
