# Spec errata: machine-baseline

Unit `machine-baseline`: the research note `docs/research/2026-12-10-machine-baseline.md`. Each
item gives the section, the problem, and the decision taken (by Claude while the owner was away;
owner to review).

1. **§17.2's `nvidia-smi` probes in a unit that is "not gpu: never touch the real GPU".**
   - §17.2 asks for `nvidia-smi.exe -q`, `nvidia-smi.exe --query-gpu=…` and WSL's
     `nvidia-smi --query-gpu=…`, and this unit's required test runs all three. The unit is marked
     non-gpu.
   - *Decision:* they ran. They are NVML reads: no CUDA context, no lease, no model, and no change
     to the card's state. §17.2 calls the baseline read-only with no window needed, and the gpu
     units' own idle check uses the same queries.
   - No idle check was made first, since none is needed for a read. The readings show the card at
     P8 and 0 %.
2. **§17.2 "CUDA sysmem fallback policy": the owner's reading wasn't available.**
   - The owner was away, so `--sysmem-fallback` wasn't passed. The check is `not_measurable`, with
     the reason, as §17.2 and PLAN §6 Rule 3 allow. Nothing guesses it and nothing provokes it.
   - NVAPI's driver-settings (DRS) interface can read the profile setting; NVIDIA Profile
     Inspector uses it. It wasn't used: §17.2 says no command reads it, and it would mean adding a
     third-party tool or a hand-made NVAPI caller.
   - Window 1's preflight re-runs §17.2 and can take the reading then.
3. **§17.2 "raw output" and the owner's privacy.**
   - `nvidia-smi -q` lists every process with a context on the card: here 26, Windows' own and
     the owner's desktop programs, with full paths, some under `C:\Users\<user>`.
   - *Decision:* kept raw. This extends `window-baseline-kit` errata item 7: identifiers that aren't
     secrets are kept, since §5.4.4's filter covers secrets and the note is the owner's own. The
     redaction filter found nothing to replace.
   - The GPU UUID is kept too. The serial number reads `0` on this GeForce card.
   - The owner may want to trim that list before sharing the repo publicly.
4. **PLAN §5.4 vs. reality: CUDA 12.8.**
   - PLAN §5.4 says "12.8 and 13.3 already at `/usr/local`, so ZONOS3 needs no system change".
   - In fact `/usr/local/cuda-12.8` exists (M0-PLAN asked this unit to record that) but has no
     `nvcc`, and `cuda-nvcc-12-8` isn't installed. It holds the 12.x runtime libraries, `cicc` and
     the debugging and profiling tools. The only compiler is nvcc 13.3.33 (`cuda-toolkit-13-3`),
     and `/usr/local/cuda` points to 13.3.
   - *Decision:* recorded in the note, with the extra read-only commands and their output. PLAN
     isn't this unit's file, so it wasn't edited. See the done file's follow-ups for the ZONOS3
     units.
5. **PLAN §5.4's reading of the `LiveKernelEvent` entries: confirmed.**
   - This isn't an erratum. It's recorded because `window-baseline-kit`'s done file read the same
     entries as "display-driver trouble is frequent … the newest was today".
   - The 200 newest come in bursts about every four hours. Each burst is the same bundle: P1
     `193` ×5, `117` ×1 and `41a2` ×1.
   - `LiveKernelReports` holds only the 18 June dump, and the System log has no `Display` 4101
     event in 180 days.
   - *Decision:* the note reads these entries as Windows Error Reporting re-sending queued
     reports, as PLAN §5.4 does. The real GPU faults on record are the `nvlddmkm` events: an Id 13
     burst on 2026-07-11, and an Id 153 on 2026-09-25.
6. **A hand-written section in a generated note.**
   - §17.2 wants each command and its raw output. The reading, the comparison with PLAN §5.4 and
     the `cuda-12.8` details aren't the tool's output.
   - *Decision:* the tool's record stays exactly as it wrote it. A section at the end, marked
     "added by hand, not tool output", gives the reading and the extra read-only commands
     (`readlink`, `ls`, `dpkg-query`) with their raw output.
   - `machine-baseline --force` on the same UTC day would drop that section.
7. **The unit's test command can pass only once per UTC day.**
   - The note is named by the UTC date, and a second run is refused with exit 2 (`note_exists`).
     That's by design (`window-baseline-kit` errata item 9).
   - *Decision:* the test ran once, at 11:42Z, exit 0. To re-check without touching the note, use
     `--out <scratch file>`. `--force` rewrites the note.
8. **PLAN §5.4's disk figures give no unit.** "557 GB on 2026-12-08" could be GB or GiB.
   *Decision:* the note gives both: C: has 516.5 GB (481.1 GiB) free on 2026-12-10.
