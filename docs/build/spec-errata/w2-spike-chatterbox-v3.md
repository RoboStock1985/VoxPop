# Spec errata: w2-spike-chatterbox-v3

Unit 137, window 2's preflight and the Chatterbox Multilingual V3 spike (SPEC G1, §17.1, §17.5,
§17.6). Every decision here is Claude's, owner to review.

1. **§17.1 / §10.8.3, the idle baseline of a window on the same UTC day as window 1.**
   - Problem: `tools/gpu_window.py` `find_baseline` takes "the newest earlier window's" baseline,
     comparing windows with `window_key`, which is `(date, part)` and leaves out the plan number.
     `20261216-w1` and `20261216-w2` therefore compare equal, window 1's baseline (2,676 MiB,
     p95 18 %, measured 15:02 UTC) is skipped, and the real machine has no further baseline source
     (`Machine.baseline` is None; the setting `gpu.idle_baseline` in the app home's database isn't
     read). The guard in window 2 says "The card's idle baseline isn't measured yet", and
     `check_card` falls back to D11's test (no foreign app, Windows `memory.used` at most
     4,096 MiB in 5 samples).
   - Decision: run window 2 on D11's test, as the tool does, and don't edit `gpu_window.py` (not
     this unit's file). D11's test is the conservative one on this 32 GB card: it still stops for
     any known foreign app, and 4,096 MiB leaves about 1.3 GB over today's reading with
     RoboStock's idle context. The G1 checks by hand, before each step, use the baseline's figures
     anyway. Every guard record in window 2 therefore has `fallback: true`.
   - Follow-up for the `window-runner` owner: compare `(date, n, part)` (or order windows by their
     `window.json` times) in `find_baseline`, or wire `Machine.baseline` to the setting
     `gpu.idle_baseline` (D12 writes it there for this purpose).

2. **§17.5 "loads weights offline from the snapshot directory", for `chatterbox-v3`.**
   - Problem: at the pin `ab55923c…`, `MTLTokenizer.__init__` always builds
     `ChineseCangjieConverter`, whatever the language:
     - `hf_hub_download("ResembleAI/chatterbox", "Cangjie5_TC.json", cache_dir=<snapshot dir>)`
       fails offline ("Could not load Cangjie mapping"). With the network on, it would write an HF
       cache tree *inside the model snapshot*;
     - `spacy_pkuseg.pkuseg()` fetched `spacy_ontonotes.zip` (34,567,143 bytes) from
       `github.com/explosion/spacy-pkuseg/releases/download/v0.0.26/` into the private `HOME`,
       `~/.local/share/voxpop/cache/chatterbox-v3/home/.pkuseg/`. `HF_HUB_OFFLINE` doesn't cover
       it. It isn't a cache leak by §17.5's definition (the real `~/.cache`, `~/.nv`, `~/.triton`),
       so the record's `cache_leaks` is empty, and the tool can't see it.
   - Decision: the verdict stands. The model's weights were loaded offline from the snapshot,
     and English text never reaches either Chinese path. The download is recorded here, in the
     request note and in the done file, and left where it is: it's in VoxPop's own cache, and
     deleting it would only make the next run fetch it again. It conflicts with the owner's rule
     of 2026-12-16 (new model downloads go to `E:\AI Models`), so it is flagged for the owner.
   - For M4 (the `chatterbox-v3` adapter): either provide the segmenter from a pinned, hashed copy
     under `E:\AI Models` (`HOME`'s `.pkuseg` pointing there), or patch `_init_segmenter` to be lazy
     (built only for `language_id` `zh`); and pass `Cangjie5_TC.json` from the snapshot, which ships
     it, rather than through `hf_hub_download(cache_dir=<snapshot>)`. Running spike and host
     processes with no network would turn the next such fetch into a visible failure.

3. **§17.6 "works" before the judge.**
   - Problem: the acceptance asks for a verdict, but §17.6's `works` needs `p01` at WER 0.15 or
     lower "judged after the window", which is `w2-wrapup`'s `judge` step.
   - Decision: the record's verdict `works` with `provisional: true` and
     `intelligibility.state: "pending"` meets this unit's acceptance. `judge` makes it final, or
     turns it to `blocked` if WER is above 0.15.

4. **§17.1 clipping in a spike's output.**
   - Problem: `p01` peaks at 1.0 with 117 clipped samples (the tool's count; 120 at |x| ≥ 0.999 by
     a separate check). §17.1 records clipping; §17.6 doesn't say whether it affects a verdict.
   - Decision: clipping is recorded and doesn't affect the verdict (quality is M4's and M5's,
     §17.6). It joins window 1's note that M1 should decide on a limiter for clipped output.

5. **§17.1 "linked from `STATUS.md`".**
   - Problem: the request note must be linked from `STATUS.md`, which isn't this unit's file.
   - Decision: the note is written and its link is left as a follow-up for the owner (or
     whichever unit next edits `STATUS.md`).

6. **§17.5 preflight, environment checks that fail.**
   - Problem: two of the five full checks failed (`qwen3tts`: SoX's warning on stdout breaks
     envcheck's JSON; `zonos3`: a RECORD hash mismatch on `site-packages/build_backend.py`).
   - Decision: as the tool does (D14), the preflight still passes; each failing environment makes
     only its own spike not ready. They are left to the units that own those spikes (see the done
     file), since this unit may not edit their files.
