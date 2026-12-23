# M1 input: port ledger for audio and checking (ChapterStream / Serially)

Gathered 2026-12-22 by the M1 gather workflow (`voxpop-m1-gather`), for the M1 SPEC writers and the
unit split. Read-only: nothing in ChapterStream, LyreBird, WSL or VoxPop's code was changed or run.

**Status of this file:** complete (2026-12-22). Sections: 0 sources and revision; 1 how to read; 2 summary;
3–9 the ledger (A Soundbooth, B post chain, C editing the raw take, D NQ, E measurement and
mastering, F assembly and MP3, G alignment, timing and Review); 10 bugs; 11 concerns and owner
questions; 12 the audits' rows re-checked; 13 dependencies; 14 tests and fixtures.

## 0. What was read, and at which revision

- **ChapterStream HEAD:** `7144803` ("Latest", 2026-12-18 04:14 UTC), from
  `git -C c:/repos/ChapterStream rev-parse --short HEAD`.
- **Uncommitted changes:** `git status --short` lists 65 modified and 28 untracked paths (on
  2026-12-22): story writing (`backend/services/m*_*.py`, `story_*`, `kinks.py`,
  `epub_export.py`), security, LLM routing, tests, migrations, `frontend/components/story/*` and
  the `chapterstream-web` site. None has an audio-related name (a filename search for audio,
  sound, narration, NQ, ACX, loudness, TTS, voice, pitch, anchor, podcast, mix, Whisper, filter,
  duration and ambience found nothing). **Of the 30 files this ledger cites, only one has
  uncommitted changes** (checked with `git status --short -- <each cited file>`):
  `frontend/components/story/ChaptersTab.tsx`, cited once (RV9). Its change is a title rule at
  `:4224-4229`; the cited lines (`:127, 141-142`) are identical at HEAD.
- **Since then** HEAD moved to `1f8bd78` ("Big Updates", 2026-12-22 15:41:56 UTC), which committed
  the working-tree changes. Of the files this ledger cites, only `ChaptersTab.tsx` changed (that
  title rule), and its cited lines are identical, so every citation here holds at both `7144803`
  and `1f8bd78` (checked with `git diff 7144803 1f8bd78 -- <each cited file>`).
- **Changes since the audits** (2026-12-04) to the cited files, from `git log --since=2026-11-25`:
  - `fcca98d` (2026-12-17): `frontend/app/soundbooth/page.tsx:754` and
    `frontend/components/story/NarrationTab.tsx:60, 91` swap a stray ", " for an en dash in three
    labels. Cosmetic.
  - `fe38a2b` (2026-12-17): `backend/services/tts_script_prep.py` records LLM usage per call
    instead of per batch (280 → 256 lines). No audio effect.
  - Nothing else. The audio and NQ code is as the audits saw it, so their line numbers still hold
    except where §12 below corrects them.
- **Serially's Python environment** (`C:\Users\david\anaconda3\envs\Serially`): librosa 0.11.0,
  numpy 2.4.6, scipy 1.18.0, soundfile 0.14.0, pydub 0.25.1, av 17.1.0, faster-whisper 1.2.1,
  ctranslate2 4.8.0, numba 0.65.1, lameenc 1.8.2 (from the `*.dist-info` folder names).
- **VoxPop's environments** that would host ported code (from `setup/envs/*/requirements.lock.txt`):
  - `control` (the engine): numpy 2.4.6, soundfile 0.14.0, jiwer 4.0.0. **No scipy, no librosa.**
  - `nq`: faster-whisper 1.2.1, ctranslate2 4.9.2, av 19.0.2, onnxruntime 1.32.0, **librosa
    1.0.1**, scipy 1.18.1, numba 0.68.1, soxr 1.2.0, numpy 2.4.6, soundfile 0.14.0.
  - ffmpeg in WSL: 8.0.1-3ubuntu2, built with `--enable-gpl --enable-libmp3lame --enable-libsoxr
    --enable-librubberband` (`docs/research/2026-12-10-machine-baseline.md:1430-1432`).
- **Sources read:** the two ChapterStream audits
  (`docs/research/2026-12-04-chapterstream-soundbooth-post-audit.md`, `…-narration-nq-audit.md`),
  `docs/research/2026-12-04-production-spec.md`, PLAN §8 (646–711), §9.6–§9.8 (848–964), §10
  (1043–1156), §11 (1157–1234), §12 (1235–1288), §15 M1 (1641–1689), §16 (1874–1916), §18
  (1937–1994), the frozen SPEC (`docs/build/m1-planning/spec-v1-draft1.md`) §0, §1.4, §12.4–§12.6,
  §13.3–§13.4, §15, §16, and the ChapterStream code cited row by row below.

## 1. How to read the ledger

- **Verdicts.**
  - *Port as is*: copy the code, changing only names, imports and logging.
  - *Adapt*: keep the algorithm and its constants; change the I/O, the sample format, the storage
    or the configuration.
  - *Rewrite*: keep the idea and the hard-won numbers; write new code, because the old shape
    conflicts with a PLAN or SPEC rule.
  - *Skip*: not ported, with the reason.
- **Source lines** are at HEAD `7144803`. Paths are relative to `c:/repos/ChapterStream`;
  `services/` means `backend/services/`, `fe/` means `frontend/`.
- **VoxPop targets** name an existing module (`engine/voxpop_engine/<name>.py`, SPEC §19) or a
  proposed new one, marked *new*. The names of new modules are suggestions for the SPEC writers,
  not decisions.
- **Slices:** M1a Booth, M1b one chapter end to end, M1c Review (PLAN §15, 1641–1689). Rows that
  belong to a later milestone say so and are listed only so the port ledger (PLAN §16, 1898–1901)
  can close or defer them.
- **Licences.** ChapterStream is the owner's own code, so copying it carries no third-party
  licence. The licence column names what the ported code *pulls in*: Python packages, ffmpeg
  filters, models.

## 2. Summary

**74 ledger rows.** 51 land in M1, 13 are deferred to a later milestone with a reason, and 10 are
skipped or already closed by M0. By verdict: 10 port as is, 29 adapt, 15 rewrite, 1 "mine the
idea", 19 skip, defer or closed.

**By slice:**
- **M1a (Booth):** the clip gate and composite reference (SB2, SB3; SB1 as a reading list, SB5);
  NQ gate v1's text side ported from `narration_quality.py` (NQ2 alignment, NQ3 the 14
  false-positive passes, NQ4 the score, NQ5 the stored breakdown), the derailment rules (NQ1) and
  the pitch check with uncalibrated centres (NQ6); new code for Retry/Listen/Pass, uncertain
  versus confirmed, best take and the attempt log (NQ7–NQ9), keeping ChapterStream's numbers; the
  dead-air and noise-burst cut plan computed with each check (ED1–ED3, ED5, ED6); the badge (RV3).
- **M1b (one chapter):** cuts applied at assembly (ED4, ED5, ED7); assembly, pauses, the bed and
  the spoken heading (AS1–AS4); measurement, targets and the mastering chain in PLAN §9.8's order
  (AX1–AX4, AX7 measure only, PC7's two-pass technique for LUFS); one MP3 encode and QA on the
  decoded MP3 (MP1–MP3); chapter proof and the timing map (TM1–TM5); one ffmpeg runner (X1).
- **M1c (Review):** the master-first player with "why?", verdicts and A/B (RV1, RV2, RV5, RV9,
  NQ5, NQ16, AX6); the heatmap idea for strips (RV4); calibration tooling (NQ12, NQ15).
- **Later:** speed, pitch, filters, breath gate, de-ess (PC1–PC6, M2 and M6); human takes, the
  denoise escalation and the recorder (AX5, RV6, RV7, SB6, M3); deterministic engines (NQ14, M4);
  podcast master and MP3 joins (AX8, AS5, M7).

**What matters most:**
1. **The code is as the audits saw it.** Between 2026-12-04 and HEAD `7144803` the cited audio
   files changed only cosmetically (§0). Most of the audits' line numbers hold; §12 corrects their
   verdicts.
2. **Much of M1 is new code around ported numbers.** ChapterStream has no chapter proof, no
   designed pauses, no room-tone bed for books, no best take, no attempt log and no
   uncertain-versus-confirmed class; it ships the last attempt. What ports is the hard-won
   thresholds, the alignment and scoring core, and the lessons.
3. **Its ACX check can't be ported as is.** A missing noise floor counts as a pass, and astats'
   floor is not ACX's "quietest 500 ms" measure; PLAN §9.8 defines its own (AX2, AX3, B9).
4. **Eight bugs the audits missed** (§10): the pitch bar mixes absolute and relative semitones
   (B1); word times aren't remapped after noise-burst cuts (B2) or scaled by speed, so with a
   speed other than 1 the seam pass cuts in the wrong place (B3, live for podcasts); seam cuts
   skip the silence check (B4); `align_words` keeps difflib's `autojunk`, wrong for a chapter (B5);
   the pitch penalty triggers retries (B6); a missing score counts as a pass (B7); a noise event's
   end is one frame short (B13). B16 notes the half-to-even rounding.
5. **Every editing function reads and writes 16-bit WAV** through `wave`; VoxPop's takes are
   float32 from hosts and 24-bit FLAC on disk, so they are adapted, not copied.
6. **librosa lives only in the `nq` environment** (1.0.1, where Serially ran 0.11.0), so the clip
   gate and pitch tracker run there or are re-implemented in numpy (concern 2).
7. **Four owner questions** (§11): the M1 bed, the optional pause-shortening tiers, fixing the
   pitch bug, and the guided script in M1a.

## 3. Ledger A: Soundbooth (a new voice from clips)

M1a needs "a first voice: upload clips, the clip gate on the raw clips, Whisper-checked
transcripts and one-tick 'your own voice' rights" (PLAN §15, 1647–1648). PLAN §8 (679–688) lists what comes from
Soundbooth. Pitch calibration, tags and duplicate wait for M6 (PLAN §15, 1849–1850); the recorder
waits for M3 (PLAN §11).

| Id · feature | Source (HEAD `7144803`) | What it does | Verdict and why | Dependencies, licences | VoxPop target (module, slice) | Tests and fixtures |
|---|---|---|---|---|---|---|
| **SB1** Guided recording script | `services/soundbooth_script.py:20-90` | Ten phrases `guided_01`–`guided_10`, each with a direction line, built for phonetic breadth, British accent anchors (BATH/TRAP, STRUT/FOOT, non-rhotic endings), numbers and registers; 6–12 s each | **Port as is.** Static data that PLAN §8 (680–681) names. In M1a it is a reading list for clips recorded elsewhere and uploaded; the step-by-step recorder (`fe/app/soundbooth/page.tsx:144-217`, which re-offers only the phrases still missing by `label = id`) waits for M3's recorder | none | `voxpop_engine/voice_script.py` *new*; shown in the New-voice flow. M1a (text), M3 (stepper) | T0: ten unique ids, texts non-empty, unchanged from source (snapshot of the list) |
| **SB2** Clip quality gate | `services/soundbooth_clips.py:18-24` (limits), `27-35` (`_estimate_snr`), `38-111` (`_trim_trailing_click`), `114-202` (`process_clip`), `205-214` (`quality_label`) | Loads at 24 kHz mono; cuts 0.2 s off both edges; removes a trailing click (≤ 50 ms event after ≥ 80 ms of quiet, in the last 1.5 s); **rejects** < 3 s, peak > −1 dBFS, SNR < 20 dB (90th over 10th percentile of 2048-sample frame RMS); warns outside 5–20 s; truncates to 30 s; trims silence (`top_db=40`, 0.15 s kept each side); peak-normalises to 0.7. Labels EXCELLENT ≥ 35 dB SNR, GOOD ≥ 25, else ACCEPTABLE | **Adapt.** Keep every threshold and the click detector. Change: (1) measure at the clip's own rate, not after a resample to 24 kHz, since VoxPop records 48 kHz/24-bit (PLAN §11, 1164); (2) split *gate* (it judges the raw clip, PLAN §8, 671–673, and the raw file is always kept, as PLAN §11, 1200, asks of takes) from *derive reference* (edge trims, silence trim and normalisation become recorded passes, SPEC §13.3.3); (3) report reasons in plain words, per clip ("2 clips too noisy: re-record?", PLAN §8, 671–672). Drift to fix: the comment says `top_db` 25, the code uses 40 (`:170-181`) | librosa (ISC): `load`, `feature.rms`, `effects.trim`; numpy, soundfile. **librosa is only in the `nq` environment** (1.0.1; Serially ran 0.11.0), so either run the gate in the `nq` worker as a CPU command, or re-implement the framed RMS and trim in numpy for `control` | `voxpop_engine/clips.py` *new* (gate and reference derivation). M1a | T0 on synthetic WAVs (no model): 2 s tone → rejected short; 0 dBFS square → rejected clipping; speech-like bursts plus noise at 15 dB SNR → rejected noisy; clean 8 s → accepted; a click 0.3 s after the last burst → removed; a click inside a burst → kept. Expected values: run ChapterStream's function once on the same files and store them with the source commit (see §11, concern 3) |
| **SB3** Composite reference | `services/soundbooth_profiles.py:24-77` (`rebuild_reference_file`: primary first, then SNR descending; rebuilt on every add, delete or primary change); `services/soundbooth_clips.py:236-290` (`build_composite_reference`) | Joins processed clips with 0.25 s of digital silence between them; trims another 0.2 s off each clip's tail; caps the total at 30 s and skips a sliver under 0.5 s; peak-normalises the whole file to 0.7 (about −3.1 dBFS); writes 24 kHz WAV to `tools/chatterbox_server/voices/{id}.wav` | **Adapt.** Keep the order, gap, cap and peak rule (PLAN §8, 683). Store the result as a derived asset with its passes (SPEC §12.4.4 `assets`; §13.3.3) and its SHA-256 in `voice_engines.reference_sha256`, which the recipe copies (SPEC §12.5.2 `voice_ref_sha256`). P7's conditionals cache is keyed by that hash (SPEC §15.3), so a rebuilt composite is a new conditioning with no extra code. Never written into another app's folder (SPEC §0 rule 1). Why the order matters: Chatterbox conditions T3 on the first 6 s and S3Gen on the first 10 s (SPEC §15.6); the voice encoder uses the whole file | librosa (`load` with resample) or soundfile plus soxr (both in `nq`); numpy | `voxpop_engine/clips.py` *new*; `voice_engines` row. M1a | T0: primary first then SNR order; total ≤ 30.0 s; (n − 1) gaps of exactly 0.25 s; peak 0.7 ± 1e-4; a clip leaving < 0.5 s is skipped; a primary change changes the SHA-256 |
| **SB4** Profile parameters and defaults | `services/soundbooth_engine.py:1519-1552` (`_val` with `is not None`; exaggeration 0.5, cfg 0.35, temperature 0.8, repetition 1.2, min_p 0.08, top_p 0.92; seed + attempt) | Reads a voice profile's settings for each Chatterbox call | **Closed by M0.** SPEC §15.7 adopted these defaults and the `is None` rule; SPEC §15.5 fixed per-retry seeds | — | — | — |
| **SB5** Clip list and composite player | `fe/app/soundbooth/page.tsx:476-527` (composite player, clip rows with duration, quality label, primary star, delete; multi-file upload) | The voice editor's clip section | **Adapt (layout only).** The M1a voice editor needs the same rows plus each clip's Whisper-checked transcript and confirm (PLAN §8, 676–677), which Soundbooth never had (no transcription anywhere in `soundbooth_profiles.py` or `routers/soundbooth.py`) | React; none new | `ui/` voice editor. M1a | UI test: upload two clips, one rejected with its reason; star moves primary; composite replays |
| **SB6** Recorder and level meter | `fe/app/soundbooth/page.tsx:41-142` (`VoiceRecorder`: MediaRecorder, AnalyserNode `fftSize` 256 at `:82-83`) | Browser recording of clips | **Skip for M1; rewrite in M3.** MediaRecorder gives WebM with Chrome's echo cancellation, noise suppression and auto-gain on (default `getUserMedia({audio: true})`, `:60`); PLAN §11 (1164–1167) wants AudioWorklet PCM with raw input | — | M3 recorder | — |
| **SB7** "Generate a Chatterbox clip" as a reference | `services/soundbooth_profiles.py:426-502` | Narrates four guided phrases (about 600 characters) with `seed=None` and stores the result as a clip labelled `cb_generated` | **Skip.** An engine-made clip is not the owner's voice and would confuse the rights record (PLAN §8, 694–708); every VoxPop call is seeded (SPEC §15.5). Not in PLAN §8's port list | — | — | — |

## 4. Ledger B: the per-take post chain, speed and filters

ChapterStream runs this chain on every piece, before the MP3 encode. VoxPop keeps takes lossless
and unprocessed (SPEC §0 rule 6; §15.3 "Not copied": "The client's … MP3 chain … VoxPop's queue,
NQ and mastering own these"), so post settings become passes applied when a master is built.
PLAN puts each voice's speed, pitch and tone in Cast in **M2** (PLAN §15, 1707–1708) and per-line
effects in **M6** (1851). M1 ports none of these rows except PC7's two-pass measurement, used to
report LUFS; the rest are listed so the ledger can defer them with a reason.

| Id · feature | Source | What it does | Verdict and why | Dependencies, licences | VoxPop target (module, slice) | Tests and fixtures |
|---|---|---|---|---|---|---|
| **PC1** The chain and its order | `services/soundbooth_engine.py:271-368` (`wav_to_mp3`) | Pitch shift → `atempo` speed → breath gate → named filters → static de-ess EQ → two-pass loudnorm → MP3 VBR `-q:a 2` at 24 kHz mono | **Rewrite** as VoxPop's post passes, applied at assembly to the lossless take and recorded in `passes_json` (SPEC §13.3.3), never encoded per take. Per-piece loudness goes: levels are set at mastering (PLAN §9.8, 925–933). Keep the order pitch → speed → effects, and "cut gain before any EQ boost" (`tts_service.py:1586-1588`) | ffmpeg filters `asetrate`, `aresample`, `atempo`, `agate`, `equalizer` | `voxpop_engine/post.py` *new*. **M2** (Cast), M6 (per-line) | T0: every pass declares `generative: false`; durations preserved where the pass claims to |
| **PC2** Speed | `soundbooth_engine.py:321-322` (`atempo={speed:.3f}`); Google native rate `:1421-1431` (profile rate × speed, clamped 0.25–4) | Time-stretch that keeps pitch; Google asks for the rate up front | **Adapt** (PLAN §12, 1242–1243). Speed is a `_ratio` (SPEC §1.4.1). **Bug not to port:** word timings are never rescaled by the speed (see bug list §10, B3) | ffmpeg `atempo` | `post.py`. **M2** | T0: a 10.00 s take at 0.9 gives 11.11 s ± 1 frame, and its word rows scale by 1/0.9 |
| **PC3** Pitch shift | `soundbooth_engine.py:318-320` | `asetrate=24000*m,aresample=24000,atempo=1/m`, m = 2^(st/12): pitch and formants move, duration kept | **Adapt:** the rate comes from the take, not a constant 24000 (PLAN §12, 1247). rubberband stays out ("audible wobble/warble", `tts_service.py:1583-1585`; PLAN §12, 1244) even though WSL's ffmpeg has `--enable-librubberband` (baseline `:1432`) | ffmpeg | `post.py`. **M2** | T0: ±2 st on a 24 kHz and a 48 kHz sine move the frequency by the same ratio; duration within 1 frame |
| **PC4** The 24 voice filters | `services/tts_service.py:1581-1766` (`_VOICE_FILTERS`); `fe/components/FilterPicker.tsx:5-31` (24 options plus None) | ffmpeg strings: pitch-by-resample, volume cut, EQ colouring, some echo, tremolo or crusher | **Port as is** (strings), with `{sr}` from the take's rate. Keep the hard-won rules: no `vibrato` (crashes libmp3lame, `:1719-1720`); `aecho` delays ≥ 28 ms (comb-filter buzz, `:1602-1606, 1665-1672, 1725-1727`); gain cut before boosts (megaphone and titan fixes, `:1695-1699, 1709-1713`). **Correction:** there are 24 presets, not 25 as the narration audit says (`…-narration-nq-audit.md:131`); PLAN §12 (1245) is right | ffmpeg filters `bass`, `treble`, `highpass`, `lowpass`, `aecho`, `aphaser`, `tremolo`, `acompressor`, `acrusher` | `post.py` registry. **M2** (per-voice tone), **M6** (per-line effects) | T0: no preset contains `vibrato`; every `aecho` delay ≥ 28 ms; every preset parses. T1 with ffmpeg: each preset runs on 3 s of a 24 kHz and a 48 kHz sine and never clips |
| **PC5** Breath gate | `soundbooth_engine.py:337-338` (`agate=threshold=0.06:ratio=2:attack=5:release=150`, flag on by default) | Expands quiet passages per piece | **Adapt as a per-voice option, off by default** (PLAN §12, 1250–1251; §16, 1910–1912): a gate makes the background switch on and off, which ACX rejects (PLAN §9.8, 918) | ffmpeg `agate` | `post.py`. **M2** | T0: off unless set; when on, recorded as a pass |
| **PC6** Static de-ess EQ | `soundbooth_engine.py:346-347` (`equalizer=f=8000:width_type=o:width=1.5:g=-4`) | A fixed −4 dB cut at 8 kHz; not ffmpeg's dynamic `deesser` | **Adapt as a per-voice option, off by default** (PLAN §12, 1250; §16, 1910) | ffmpeg `equalizer` | `post.py`. **M2** | as PC5 |
| **PC7** Two-pass loudnorm per piece | `services/tts_service.py:1769-1842` (`_apply_filters_two_pass_loudnorm`: −16 LUFS, −1.5 dBTP, LRA 11, `linear=true`) | Measures, then applies one linear gain | **Skip per take** (SPEC §15.3). **Keep the technique** for LUFS reporting (M1b), recordings' preset levelling (PLAN §11, 1215, M3) and podcast presets (M7): two-pass, `linear=true`, parse the last `{…}` block. **Bug not to port:** a measurement that doesn't parse falls back to single-pass (`:1829-1832`), which is the "pumping" mode this function exists to avoid; VoxPop fails the step with its reason (SPEC §0 rule 3) | ffmpeg `loudnorm` | `voxpop_engine/loudness.py` *new* (measure only in M1b) | T0 parser test on captured ffmpeg 8 stderr; T1: two-pass reports `normalization_type` linear |
| **PC8** Kokoro speed by resample | `services/tts_service.py:2256-2266` | `asetrate=sr*speed`, which changes pitch | **Skip:** the Kokoro path isn't ported (PLAN §16, 1906) | — | — | — |

## 5. Ledger C: editing the raw take (dead air, noise bursts, seams)

PLAN §9.8 (920–921) carries over "dead-air and noise-burst excision with its hard-learned
thresholds; the seam pass", and PLAN §10 (1055) "dead-air and noise-burst excision with timestamp
re-mapping". In VoxPop a take is immutable FLAC (SPEC §12.4.5 trigger `takes_provenance_immutable`),
so a cut is an **edit list** applied when the master is built: SPEC §12.4.7 already gives
`render_segments.clip_json` "trims, excisions, fades applied to the take". The cut plan is computed
from the judge's word rows plus the take's audio, at check time, because the derailment gate is
judged on the post-cut words (ChapterStream's order, `soundbooth_engine.py:1639-1662`).

PLAN §9.8 (904–905) also says "gaps inside a segment are edited only once a Lab A/B shows it
helps". The dead-air tier (> 2.0 s) repairs a defect the derailment gate would otherwise retry, so
it is on in M1; the moderate and contextual tiers shorten ordinary pauses, so they are ported but
off until a Lab A/B (owner question Q2).

All of ChapterStream's editing code reads and writes 16-bit WAV through the `wave` module and
`np.int16` (for example `:820-830, 1090-1096, 1125`). VoxPop hosts write float32 WAV and takes are
24-bit FLAC (SPEC §8, §13.4.5), so every row below is at least **adapt**: the same arithmetic on
float arrays read with soundfile.

| Id · feature | Source | What it does | Verdict and why | Dependencies, licences | VoxPop target (module, slice) | Tests and fixtures |
|---|---|---|---|---|---|---|
| **ED1** Dead-air and long-pause finder | `services/soundbooth_engine.py:572-702` (constants), `927-1065` (`_find_dead_air_gaps`) | Four tiers on the gaps between Whisper words: **severe** > 2.0 s → capped to 1.2 s; **moderate** 1.0–2.0 s → 1.0 s; **contextual** > max(0.6 s, 4 × the median of the take's normal gaps, needing ≥ 3 of them) → max(3 × median, 0.6 s); **trailing** > 2.0 s after the last word → 0.8 s kept. Every proposed cut is then verified (ED3). A leading-silence tier was tried and reverted (`:938-940`) | **Adapt.** Output a cut plan, not new audio. Keep the numbers and the rule that the excision and derailment thresholds stay equal at 2.0 s (`:373-394`; PLAN §18, 1945). Severe and trailing tiers on; moderate and contextual tiers off until a Lab A/B (PLAN §9.8, 904–905; Q2). `_UNSALVAGEABLE_GAP_S` = 8 s (`:705-715`) is log-only: keep it as a reason string | numpy | `voxpop_engine/excise.py` *new* (pure functions, `control`). Plan computed with the check (M1a); applied at assembly via `clip_json` (M1b) | T0 on synthetic word rows plus synthetic audio: a 2.4 s pause → 1.2 s; trailing 3.0 s → 0.8 s kept; with the optional tiers on, 1.6 s → 1.0 s and 1.12 s among 0.18–0.36 s neighbours → 3 × median (`:657-670`); a gap ≤ 1.0 s is never touched |
| **ED2** Word-edge refinement by energy | `soundbooth_engine.py:718-817` (`_refine_gap_edge_with_energy`; 10 ms frames, silence < 15 % of the search window's peak frame RMS held for 30 ms, trust cap 0.3 s, **1.2 s for tokens with a digit**) | Moves a word's end later (or start earlier) to where the audio actually goes quiet; never cuts closer than Whisper's own time | **Port as is** (numpy), and **on by default**. It is one-directional, so it only protects speech. ChapterStream gates it behind a flag that is off in code (`:1632`) yet "live in production" (`:649-651`), the drift the soundbooth audit noted (`…-soundbooth-post-audit.md:544-545`). Whisper ends "1989" up to 0.83 s early (`:744-762`) | numpy | `excise.py`. M1a (plan), M1b (apply) | T0: a synthetic "1989" whose reported end is 0.83 s early is extended by ≤ 1.2 s; an ordinary word by ≤ 0.3 s; never moved inward |
| **ED3** Cut verification | `soundbooth_engine.py:833-924` (`_shrink_gap_to_silence`) | Narrows a proposed cut to the **longest contiguous** run of frames below 15 % of the clip's peak frame RMS, or drops it (minimum cut 0.1 s, `:611`) | **Port as is, and make it mandatory for every cut** (dead air, noise burst, seam, head and tail trims). ChapterStream skips it in the seam pass (bug B4). The "nineteen sixty eight" lesson (`:843-846`) is why | numpy | `excise.py`. M1a/M1b | T0: a proposed cut spanning silence → word → silence keeps the word; an all-speech span returns no cut; a 0.08 s silent run returns no cut |
| **ED4** Splicing with 10 ms fades | `soundbooth_engine.py:1068-1130` (`_excise_gaps`) | Removes the cut regions and applies a 10 ms linear fade out before and fade in after every cut | **Adapt** to float arrays. The fades dip to zero for 20 ms; under VoxPop's constant bed (PLAN §9.8, 911–913) the bed fills the dip, so the background never drops out | numpy | `voxpop_engine/assemble.py` *new*. M1b | T0: output frames = input − Σ cut frames exactly; no sample step above a threshold at any splice; fades exactly 10 ms at the take's rate |
| **ED5** Word-time remap after cuts | `soundbooth_engine.py:1133-1150` (`_remap_heard_after_excision`) | Shifts each word by the total cut before it, instead of transcribing again (saves about 6 s per chunk, `:1144-1147`) | **Port as is**, and apply it after **every** cut and every time-changing pass. ChapterStream forgets it after noise-burst cuts (bug B2) and never applies the speed factor (bug B3) | none | `excise.py`. M1a/M1b | T0: words after a cut move by exactly its length; words before it don't move; composing two cut lists equals cutting once |
| **ED6** Noise-burst detector | `soundbooth_engine.py:1153-1167` (ratio 50 × the local median over ± 0.4 s; 10 ms window, 5 ms hop; merge within 50 ms), `1170-1232` (`_find_noise_anomalies`), `1235-1245` (`_noise_overlaps_speech`), use at `1663-1708` | Finds clicks, pops and blips that Whisper can't hear; removes those that touch no word; never retries for them | **Adapt.** Keep the constants, marked provisional: they come from one real case (`:1156-1163`). Fixes: an event ends at the *start* of its last flagged frame (`:1222-1231`), so add one window; remap word times after removal (B2); a burst that overlaps a word becomes a Review flag (category `noise`, SPEC §16.10's defect list) instead of being left in silently (`:1704-1707`) | numpy | `excise.py`. Detection with the check (M1a); removal at assembly (M1b) | T0: a −72 dBFS, 0.35 s blip in a −90 dBFS pause is removed (the calibrating case, `:1156-1160`); a plosive onset at 27 × its baseline is kept; a burst overlapping a word gives a flag |
| **ED7** Seam pass between pieces | `soundbooth_engine.py:1741-1767` (`_seam_gap_target`), `1800-1856` (`_stitch_pieces_with_seam_excision`) | Measures the pause across each piece boundary from both pieces' word times and shortens it with the severe/moderate tiers (no contextual tier). Fixed a 1.74 s seam pause that shipped untouched (`:1749-1752`) | **Rewrite.** In VoxPop a seam is a designed pause between segments (`render_segments.pause_after_s`, SPEC §12.4.7): each take's leading and trailing silence is trimmed to its refined first and last word (ED2, ED3) and the pause class value is laid instead (PLAN §9.8, 892–905). Keep the 1.0 s / 2.0 s tiers only as the detector for an over-long seam measured from the audio. Bugs not to port: cuts never verified (B4); positions from pre-`atempo` word times when speed ≠ 1 (B3); MP3 decoded and re-encoded at 128 kbps (`:1770-1797`) | numpy | `assemble.py`. M1b | T0: head and tail trims never enter a word; a pause measured after assembly equals the pause class value ± 10 ms |
| **ED8** Tail-anchor phrase | `soundbooth_engine.py:1248-1321`; off by default at `:1488-1494` | Appends "— Pineapple Bicycle is my favourite song." and cuts at it | **Skip.** It did not fix early stops (`:1488-1493`) | — | — | — |
| **ED9** Blind tail trim | `soundbooth_engine.py:403-422` (`_TAIL_TRIM_SECS = 0.0`) | A fixed cut off the last piece | **Skip:** a no-op at 0.0 s | — | — | — |

## 6. Ledger D: the derailment gate and NQ (gate v1)

M1a ships NQ **gate v1**: "Whisper alone, with every uncertain mismatch sent to Review" (PLAN
§15, 1645–1646; §10 item 4, 1101–1104), replacing M0's strict gate v0 (SPEC §16.5). The judge
itself (faster-whisper large-v3 in the `nq` worker) is M0's and is not re-ported. What M1 ports is
ChapterStream's text side: alignment, the 14 false-positive passes, severity and the 1–10 score
(PLAN §10, 1048–1058), plus the derailment rules. These are pure Python with no I/O apart from two
module-level imports to cut (`from database import supabase, db_retry`, `narration_quality.py:23`;
`from services.tts_service import HETERONYM_PHONETIC_SPELLINGS`, `:358`) and one feature-flag
read (`:2140-2144`). They run in `control` on the word rows the worker returns.

ChapterStream never gates: it scores, and "the **last** attempt ships even when it is worse"
(narration audit, 14–17). The retry policy, uncertain-versus-confirmed, the attempt log and best
take are therefore new VoxPop code that keeps ChapterStream's numbers.

| Id · feature | Source | What it does | Verdict and why | Dependencies, licences | VoxPop target (module, slice) | Tests and fixtures |
|---|---|---|---|---|---|---|
| **NQ1** Derailment check | `services/soundbooth_engine.py:371-394` (2.0 s), `425-569` (`_chunk_looks_derailed`) | Derailed if: no words heard; any gap, or the trailing silence (needs the real duration), > 2.0 s; ≥ 3 consecutive inserted words; matched share of source words < 0.5; or, when that share is below 1.0, transcript length / source length < 0.5 (0.85 after a cut). Returns the first reason | **Adapt** as gate v1's `derailed` component (PLAN §10, 1053–1054). Keep the per-word `.strip()` before joining (`:486-497`; the 0.84 → 0.99 lesson) and the "skip the length ratio at full overlap" rule for numbers (`:553-565`). Change: return **every** reason, not the first; judge on the post-cut words with the stricter ratio, as `:1639-1662` does; an empty transcript is *uncertain* (`listen`) when the audio holds speech, and derailed only when the audio itself has none (PLAN §10, 1134–1136: "derailed only if the second opinion hears nothing too"); until `vad.detect` exists (SPEC §8.16) the take's own QC tells the two apart (its `silence_frac` in `qc_json`, SPEC §13.4.5) | stdlib (`re`) plus NQ2 | `voxpop_engine/nq.py` (`gate_v1`), `control`. M1a | T0 on SPEC §16.10's window-1 fixtures (`engine/tests/fixtures/nq/…`, raw word rows with leading spaces) and planted-defect set K; hand cases: a truncation at true ratio 0.84 after a cut → derailed; "Thank you for watching this podcast." appended → 3+ inserts; "four dash ten ninety-two" heard as "4 -1092" → not derailed; the fake ASR's `deaf` fault (SPEC §9.5) → `listen`, not derailed |
| **NQ2** Alignment | `services/narration_quality.py:238-339` (word split; proper-noun and punctuation hints), `361-388` (lexicon reverse map), `390-595` (`_NUMBER_WORDS`, about 200 British→American `_SPELLING_VARIANTS` at `:423-532`, titles, units, `_match_key` at `:561`), `1572-1638` (`_split_glued_heard_words`), `1947-2029` (`align_words`) | difflib `SequenceMatcher` over normalised keys; one row per word (`equal`, `replace`, `delete`, `insert`) with probability, duration, pace, gap before, proper-noun hint, lexicon original and punctuation hint. No WER or CER | **Port as is**, swapping the heteronym import for VoxPop's lexicon tables and dropping `tokens_est` (`AUDIO_TOKENS_PER_SEC = 84`, an Orpheus SNAC leftover, `:25, 2097`). Fixes (PLAN §10 item 7, 1127–1130): pass the book's lexicon (chapters only ever get `_SOF_DEFAULT_PRON`, `podcast_narrator.py:842`) and `prefix_context` (no caller passes it). **New finding:** `SequenceMatcher(None, …)` at `:2005` uses difflib's default `autojunk=True`, harmless on a ≤ 350-character piece (under 200 heard words) but wrong for chapter proof: with 200 or more items, every token above 1 % frequency ("the", "and") becomes junk. Use `autojunk=False`, as `narration_anchors.py:244-245` already does. VoxPop's WER/CER stay on the vendored Whisper normaliser (SPEC §16.6); the two normalisations are not mixed | stdlib (`difflib`, `re`, `itertools`) | `voxpop_engine/nq_align.py` *new*, `control`. M1a | T0 parity: the same rows as ChapterStream's function on the window-1 fixtures (see concern 3); one hand case per `_match_key` family (number words, ordinals, decades, titles, units, spellings) |
| **NQ3** The 14 false-positive passes | `narration_quality.py:640-1571`, run by `apply_variant_passes` `2032-2060` | Retags known ASR quirks as `equal_variant`: phrase variants, word merges and splits, "the Second" as "II", compound and reverse-compound numbers, digit sequences, spelled-out and alphanumeric codes, abbreviation letters, swallowed small words, split names, sound-alike names, lexicon reverts | **Port as is**, keeping idempotence. **Change:** ChapterStream re-runs the passes when a score is read (`:2297, 2553`), so an old take's verdict silently changes when the comparator does. VoxPop checks are immutable (SPEC §12.4.5 `nq_checks_no_update`): a comparator change bumps the gate version and makes new check rows | stdlib | `nq_align.py`. M1a | T0: one case per pass from the code's own comments ("NK-78", "447B", "73%", "O.K.", Leif/life revert, the Second/II, a split name) |
| **NQ4** Severity and the 1–10 score | `narration_quality.py:27-104` (constants), `156-235` (`_mismatch_severity`, `_mismatch_penalty`), `2105-2158` (`_defect_stats`), `2169-2248` (`score_from_word_rows`) | Starts at 10. Rate-based: dragged (pace < median ÷ 3) and rushed (> median × 3) words ×4 each; probability < 0.5 ×3; gaps > 0.6 s ×2; long gaps with no punctuation before them ×2. Flat per word: minor 0.2 (function words), moderate 0.2 (near-miss or proper noun), severe 0.6 (dissimilar content word, negation flip, wrong number, dropped negation); dropped words ×1.5. Floors to 1 when derailed, nothing heard, or any gap > 2.0 s. `round()` to an integer, clamped 1–10 | **Port as is** (PLAN §10, 1049–1051), with thresholds unchanged until M1c's calibration (SPEC §0 rule 4). Store the unrounded score with the components (SPEC §12.4.5 `score REAL`, `components_json`). Note: Python's `round()` rounds halves to even (8.5 → 8), so the SPEC should fix the rounding the gate compares with. "Nothing heard" is `listen`/`not_run` in VoxPop, not a score of 1 (SPEC §16.5) | stdlib | `nq_align.py` (score), `nq.py` (gate). M1a | T0 from the code's own examples: "unidentified"→"identified" and "nineteenth"→"ninth" are severe (`:73-82`); 15 function-word slips in 267 words don't sink to 1 (`:82-91`); a dropped half-sentence scores below 8 (`:94-104`); an 8.32 s gap floors (`:41-46`) |
| **NQ5** "Why this score?" | `narration_quality.py:2251-2460` (`explain_score`, `_explain_word_score`); `routers/chapter_narration.py:397-443`; `fe/components/story/NarrationTab.tsx:482-539` (`NqWhy`) | Per-category penalties, counts and flagged words, recomputed on demand | **Adapt:** write the breakdown once, into the check's `components_json` and word-rows file (SPEC §12.4.5, §13.3.6), and read it back; don't recompute with a newer comparator (`:2290-2297`) | stdlib; React | `nq.py`; UI "why?" (M1a badge, M1c panel) | T0: the penalties add up to 10 − unrounded score; the panel shows the stored judge id |
| **NQ6** Pitch check | `services/narration_pitch.py:1-331`; penalty `narration_quality.py:2161-2166, 2500-2509`; history and calibration `services/voice_pitch_calibration.py:1-229` | pYIN at 16 kHz, 10 ms hop, 55–600 Hz; drops tracker-ceiling frames (≥ 550 Hz) and outliers (> median + 22.75 st); median-filters each stretch (9 frames) and drops 2.5 st spikes; flags when pitch holds > +10 st (or the voice's p95) above the centre for ≥ 0.20 s. Centre: calibrated profile → median of ≥ 12 recent unflagged pieces → the clip's own median. Google voices skipped. Costs −3, never below 4 | **Adapt.** Gate v1 needs the uncalibrated centres (PLAN §10, 1102–1104); per-voice calibration is M6 (PLAN §15, 1849–1850). Changes: a pitch flag is a **Listen** trigger, not part of the Retry score (PLAN §10, 1080–1081). ChapterStream subtracts it before its retry test, so a pitch-flagged 8 becomes 5 and is retried (`podcast_narrator.py:1859-1862`; B6). **New finding (B1):** the per-voice bar mixes units: `_rolling_reference` takes the p95 of the per-clip p95s (`:270-276`), which `stats()` stores as absolute semitones re 100 Hz (`:175-180`), while `judge` compares against semitones above the centre (`:147-149`). The bar should be p95 − centre. For the ~107 Hz voice it was calibrated on the error is about 1.2 st; for a 200 Hz voice about 12 st too lenient. The docstring still says the check "floors the score" (`:6`) | librosa `pyin` (1.0.1 in `nq`; Serially had 0.11.0, so re-check outputs), scipy `medfilt` (1.18.1 in `nq`), numpy | `nq_worker.py`: the reserved `pitch.track` command (SPEC §8.16); judging in `nq.py`; history in `voice_engines.nq_calibration_json` (SPEC §12.5.5, whose `pitch_p95_hz` is in Hz, so convert or add the semitone fields). M1a | T0 on synthetic f0 contours (no librosa): a 0.41 s glide to +19 st is flagged; +8.5 st held 2 s is not; a 200 Hz voice whose history p95 is +6 st over its centre gets a bar of max(10, 6) st (the corrected rule). T1 (`nq`): `pitch.track` on a synthetic sweep returns the expected Hz ± 2 % |
| **NQ7** Retry thresholds and limits | `services/podcast_narrator.py:542-566` (`auto_retry_low_score`: min score 6, 3 attempts, off by default), `1629-1705`; `services/soundbooth_engine.py:371, 1500-1718` (3 derailment attempts, seed + attempt) | Retries a piece while derailed (3 tries) and, for podcasts if enabled, while the score is below 6 | **Rewrite** as gate v1's Retry / Listen / Pass rule (PLAN §10, 1076–1085): Retry when derailed or score < 6; Listen for 6–8, uncertain results and pitch flags; Pass otherwise. Store version 1 of these numbers in `nq_thresholds` for the judge, marked uncalibrated until M1c (SPEC §12.4.5). Local engines get PLAN §9.5's limit (842); what "3 attempts" counts is req-m1b QB-1 (default: 3 retries after the first take). **Bugs not to port:** a `None` score counts as a pass (`podcast_narrator.py:1414, 1690, 1862, 2029, 2432, 2573`) and as an improvement (`:1882, 2049, 2593`) (B7); the last attempt ships, while the log says "best available" (`soundbooth_engine.py:1716-1718`; `podcast_narrator.py:1629-1638, 1703-1705`) (B8) | stdlib | `nq.py` (`gate_v1`: the Retry, Listen and Pass rule), M1a. `scheduler.py` (retry items with `reason` `nq_retry`, SPEC §12.6.2): **M1b**, with the render queue (req-m1b B-106), because M1a re-performs nothing by itself (req-m1a A-014, QA-3) | T0 on fakes (SPEC §9.5 faults), M1a: `truncate`, `insert` and `silent` give Retry; `gap` (2.5 s of digital silence) is cut to 1.2 s by the dead-air plan and isn't derailed (req-m1a A-035); `mishear` and `deaf` go to `listen`; `asr_fail` gives `not_run`, which never passes or circles. M1b: a Retry take climbs the whole ladder (a new seed, SPEC §15.5, then a sampling change, then a clause split) and stops at QB-1's limit, best take circled |
| **NQ8** Best take and the attempt log | No ChapterStream equivalent. The only best-of comparison is the sentence-split fallback, kept if it scores higher (`podcast_narrator.py:655-711, 1871-1890`) | — | **Rewrite (new)**: rank by not derailed → confirmed word errors → consistency → score (PLAN §10, 1086–1088); every attempt is a take with its check (SPEC §12.4.5: one rendered take per attempt; `circled_by` `nq`, `circled_reason`). ChapterStream stores nothing for discarded attempts. The sentence-split fallback is **deferred**: segments are sentence-packed up to 350 characters (PLAN §9.4, 794–797), so it only matters for a multi-sentence segment that keeps derailing; a Lab A/B decides | stdlib | `nq.py`, `records.py`. M1a | T0: a worse later attempt never replaces a better circled one; the owner's circle is never overridden; every attempt keeps its seed, transcript, reasons and judge |
| **NQ9** Uncertain versus confirmed | No equivalent. Inputs exist: probability < 0.5 (`narration_quality.py:30`), `proper_noun_hint` (`:261-306`), lexicon originals (`:361-388`), function words (`:124-132`) | — | **Rewrite (new)**: a mismatch is *uncertain* when the word has low probability, is a proper noun or a lexicon word (PLAN §10, 1092–1093). In gate v1 every uncertain mismatch goes to Review: never retried, never shown as passed (1101–1102) | stdlib | `nq.py`. M1a | T0: the fake ASR's `mishear` fault (probability 0.30, SPEC §9.5) gives `listen`, not `retry`; a mismatch on a lexicon word gives `listen` |
| **NQ10** Whisper transcription | `narration_quality.py:1640-1945` (`transcribe_for_nq`: large-v3 CUDA fp16, CPU `medium` int8 fallback; `tiny` for timings; idle release after 180 s; a global lock) | Produces the word rows | **Skip: superseded by M0.** The judge, its settings and "no silent fallback" are SPEC §16.1–16.3; ChapterStream's swap to CPU `medium` "isn't ported" (SPEC §16.2). Its `return []` on any failure (`:1937-1939`), which once made every clip a false derailment (`:1909-1919`), is `not_run` in VoxPop. The `tiny` timing model isn't in `setup/models.lock.json`; VoxPop's timing map comes from the judge (PLAN §9.8, 943–950) | — | — | — |
| **NQ11** Persisting word rows | `narration_quality.py:2473-2531` (`persist_word_quality`; a database failure is only printed, `:2525-2530`) | One row per word under a fresh `take_id` per attempt | **Closed by M0, extended in M1a:** the word-rows file and the immutable check row under a write intent (SPEC §13.3.6, §13.4.4), validated before writing (PLAN §10, 1131). M1a adds the gate v1 components | — | `nq.py` | covered by M0's tests plus the components fields |
| **NQ12** Re-scoring stored rows | `narration_quality.py:2534-2554`; `podcast_narrator.py:363-430` | Recomputes a score with the current formula and overwrites it | **Rewrite** for M1c: a re-score under new thresholds is a new check with a new `thresholds_version`, never an overwrite (SPEC §12.4.5). Useful for calibration sweeps | stdlib | `tools/nq_calibrate.py` *new*. M1c | T0: re-scoring adds rows and changes none |
| **NQ13** A chunk scores as its worst piece | `services/chapter_narration.py:645-669`; `podcast_narrator.py:300-360` | Chunk score = min of piece scores, never a re-score of the joined audio | **Adapt** for the chapter summary: show the worst segment verdict and counts; no combined re-score | — | UI (chapter row). M1b | UI test |
| **NQ14** Deterministic engines unscored | `podcast_narrator.py:251-270`; `narration_pitch.py:303-318`; `soundbooth_engine.py:1389-1398` | Google pieces are transcribed for timings but never scored or retried | **Rewrite** (PLAN §10 item 8, 1137–1139): VoxPop *does* check them and sends a flag to Review instead of retrying; deterministic only when the capability manifest says so. Out of M1 (Google is M4b) | — | `nq.py`. M4 | — |
| **NQ15** Calibration report | `backend/scripts/analyze_narration_quality.py:1-418` | Read-only report: match types, gaps, confidence against mismatch, pace by word length, top offenders; Pearson r of score against the owner's binary "good enough?" (`:295-335`) | **Rewrite** for M1c: recall and false flags **per defect type** on about 300 labelled segments (PLAN §15, 1674–1680), a threshold sweep per judge, and the chapter-proof match-rate floor. Keep its report sections (`:136-242`) | stdlib | `tools/nq_calibrate.py` *new*. M1c | T0 on a synthetic labelled set with known recall |
| **NQ16** The owner's thumbs up/down | `fe/components/story/NarrationTab.tsx:160-170, 294-295`; `services/chapter_narration.py:1211-1227` (`user_nq_ok`) | A binary verdict per piece, cleared when the take changes | **Adapt** into M1c's verdicts: one key per verdict, Enter needs a reason, which doubles as a calibration label (PLAN §9.7, 869–871); defect types from SPEC §16.10 | — | UI Review; `flags`. M1c | UI test: accepting a flag without a reason is refused |

### 6.1 Where ChapterStream bypasses a check, and what VoxPop shows instead

The brief asks that nothing bypassed shows as passed (PLAN §16, 1893; M1b's exit, PLAN §15,
1667). ChapterStream skips or loses a check in these places; in VoxPop each one is a check with
state `not_run` (or `not_measurable`) and a reason, shown as such, never counted as passed (SPEC
§1.5.4). A segment whose circled take reads `not_run` is `listen`, not `pass` (SPEC §12.6.1, row
10), and a chapter can't be approved with it unresolved (PLAN §9.7, 882–885).

| ChapterStream bypass | Where | VoxPop |
|---|---|---|
| A deterministic (Google) piece is never scored; its score is `None` and no badge shows | `podcast_narrator.py:251-264` | checked, and sent to Review instead of retried (NQ14, M4) |
| A human take's score is cleared | `chapter_narration.py:906-910, 946, 973` | human-narration profile (PLAN §10 item 11, M3) |
| The pitch check returns nothing when its flag is off, for Google voices, or under 0.3 s of voiced speech | `narration_pitch.py:302, 318, 323` | `pitch` component `not_run` or `not_measurable` with the reason |
| Silence excision and noise-burst detection can be switched off by flag | `soundbooth_engine.py:1626, 1683` | always on; each run recorded with its version |
| A failed transcription returns an empty word list, which scores 1 as "no speech" | `narration_quality.py:1937-1939`, `2224-2225` | `not_run` with the error (SPEC §16.5) |
| A `None` score passes the retry test or wins the fallback | B7 | `not_run` never passes or wins |
| A chunk with no scored pieces shows no score | `chapter_narration.py:665-667` | the worst segment state, `not_run` included (NQ13) |
| Assembly checks that audio exists, never its scores | `chapter_narration.py:1285-1291` | a master is built from what exists, but approval needs no unresolved flags (PLAN §9.7, 882–885) |
| A missing noise floor passes ACX | B9 | `not_measurable` (AX3) |
| ACX processing that fails ships the unprocessed audio | B10 | the render or export fails with its reason |

## 7. Ledger E: loudness, peak and noise-floor measurement; the ACX check and fix; the mastering chain

PLAN §9.8 (925–942) takes ChapterStream's ACX chain but **reorders** it so the bed isn't raised
with the speech, pins the output rate, levels by static gain to an RMS target (loudnorm "targets
LUFS, not ACX's RMS", 932–933) and never denoises assembled TTS (933). It also defines its own
measurements: whole-file *and* speech-only RMS within −22 to −19 dB, peak −3.5 dBFS on the master
and ACX's −3 dB on the decoded deliverable, and a noise floor that is "the RMS of the quietest
0.5 s between the first and last word, computed from the decoded samples. A floor that can't be
measured is 'not measurable', never a pass" (934–942). SPEC §1.4.1 fixes the units (dBFS with no
+3.01 dB sine correction, LUFS, dBTP) and §1.5.4 the states (`pass`, `fail`, `not_run`,
`not_measurable`).

| Id · feature | Source | What it does | Verdict and why | Dependencies, licences | VoxPop target (module, slice) | Tests and fixtures |
|---|---|---|---|---|---|---|
| **AX1** ACX numbers | `services/acx_audio.py:32-46` | RMS −23 to −18 dB, peak ≤ −3 dB, floor ≤ −60 dB; target −20 LUFS and −3.5 dBTP because "a take limited exactly to -3.0 can measure -2.9 afterwards and fail" (`:43-46`) | **Port the numbers** into a targets table with PLAN's tighter internal band (RMS −22 to −19 dB whole and speech-only; master peak −3.5 dBFS; chapters within 1 dB RMS of each other; PLAN §9.8, 934–942), shown in the Sound panel | none | `voxpop_engine/master.py` *new* (targets), settings. M1b | T0: targets table equals PLAN's numbers |
| **AX2** Measuring RMS, peak and noise floor | `acx_audio.py:83-116` (`measure`: one `astats=measure_perchannel=none` pass; reads `RMS level dB`, `Peak level dB`, `Noise floor dB` and the duration from stderr) | Whole-file RMS, sample peak and astats' noise floor | **Rewrite** in numpy on decoded samples (`control` has numpy and soundfile), plus ffmpeg `ebur128=peak=true` (or two-pass loudnorm's JSON) for LUFS and true peak. Why: astats' `Noise floor dB` is not ACX's measure. ffmpeg documents it as a minimum local *peak* over a short window (50 ms by default; to be confirmed against ffmpeg 8.0.1 in a T1 test), where ACX Check uses "the RMS level of the quietest 500 milliseconds" (production spec, `…-production-spec.md:40`), and on digital silence it reads `-inf`, which `measure` turns into `None` (`:100-105`). Keep the lesson that astats lines carry a `[Parsed_astats_0 @ …]` prefix, so a regex must not anchor to the line start (`:97-99`). Speech-only RMS comes from the master's `timeline_json` `take` pieces (SPEC §13.3.4), which ChapterStream has no equivalent for | numpy, soundfile (`control`); ffmpeg `ebur128`/`loudnorm` as a CPU helper (SPEC §3.2) | `voxpop_engine/measure.py` *new*. M1b (master targets, pre-delivery QA); M1c (approval's ACX checks) | T0 on synthetic signals: a full-scale sine reads −3.01 dBFS RMS (SPEC §1.4.1); bursts over a −65 dBFS noise bed give a floor of −65 ± 0.5 dB; digital silence between the first and last word gives `not_measurable`; speech-only RMS ignores pauses. T1: ebur128 on a −23 LUFS EBU test signal reads −23 ± 0.1 |
| **AX3** ACX verdict | `acx_audio.py:119-142` (`verdict`) | `{checks: {rms, peak, noise_floor: {value, pass, requirement}}, pass}`; **a missing floor counts as a pass** (`:133-139`) | **Rewrite** to SPEC §1.5.4 states: a value that can't be computed is `not_measurable`, never `pass` (PLAN §9.8, 939–940; bug B9). Keep the shape `{value, state, requirement}` per criterion, which maps onto `renders.targets_json` "measured targets, each with a state" and `exports.qa_json` (SPEC §12.4.7) | none | `measure.py`. M1b | T0: a `None` floor gives `not_measurable` and the overall result is not `pass` |
| **AX4** The ACX fix chain, as the mastering chain | `acx_audio.py:167-255` (`_run_chain`): `atrim` 0.1 s each end → `highpass=f=80` → `afftdn=nr={12,20,28}:nf=-45:tn=1` → `acompressor=threshold=-18dB:ratio=2.5:attack=5:release=120:makeup=1` → two-pass `loudnorm=I=-20:TP=-3.5:LRA=7` → `alimiter=limit=-3.5dB:level=disabled` → encode `-ac 1 -ar SR -b:a BR` | Brings a take or the joined chapter to ACX levels, then measures the result again and reports it honestly, "including when it still fails" (`:20-23`) | **Rewrite** in PLAN §9.8's order (927–930): (1) assemble the segments, high-pass at 80 Hz (always write `f`: ffmpeg's default is 3000 Hz, PLAN §11, 1204); (2) one static gain to about −20 dB RMS, with the compressor above only if the loudness range needs it; (3) lay the bed; (4) the limiter at −3.5 dB. A missed target changes the speech gain and lays the bed again (932). Keep: the measure-after-and-report design (`:20-23, 243-253`), the compressor and limiter settings as starting values. Drop on TTS: `atrim` (VoxPop's head and tail are designed, not trimmed), `afftdn` (PLAN §9.8, 933; it would thin the voice a second time, `chapter_narration.py:1302-1305`), loudnorm levelling (932–933). Note: `alimiter` limits sample peaks; PLAN asks for a **true-peak** limiter (930), so either oversample around it or keep a margin and verify true peak by measurement on the decoded MP3 (concern 5). The codec, rate and channels are always named (PLAN §18, 1967) | ffmpeg filters `highpass`, `volume`, `acompressor`, `alimiter`, `aresample` (soxr is built in, baseline `:1432`), as a CPU helper started with `choom -n 700` (SPEC §10.7) | `master.py` *new* on the CPU lane (SPEC §12.6.4 `building` → `current`). M1b | T0 on fakes: a fake chapter from fake takes lands within −22 to −19 dB RMS, whole and speech-only; master sample peak ≤ −3.5 dBFS; a quieter fake voice gets more gain; the bed's level is the same before and after the speech gain changes; `chain_json` records chain key, version and settings (SPEC §13.3.4) |
| **AX5** Denoise escalation for human takes | `acx_audio.py:57-61` (steps 12, 20, 28 dB), `258-302` (`process`: escalate only while the floor fails; keep the first pass that passes, else the lowest floor); trim before denoise `:48-55, 202-210`; used for manual takes at 24 kHz/128k (`chapter_narration.py:925-932`) | Cleans microphone takes to ACX | **Skip in M1 → M3.** PLAN §11's default denoiser is DeepFilterNet3 with attenuation limited to about 12–20 dB, and MossFormer2 SE for heavy noise (1207–1211). Keep for M3: the "least processing that passes" escalation, "escalate only for a failing floor" (`:275-276, 288-290`) and "trim before denoising" (PLAN §18, 1968). **Bug not to port:** when processing fails the take is stored as a plain transcode (`chapter_narration.py:928-932`) and the chapter ships "the raw join" (`:1308-1312`) (B10) | ffmpeg `afftdn` | M3 recording chain | — |
| **AX6** ACX badge | `fe/components/story/NarrationTab.tsx:66-96` (`AcxBadge`) | "ACX pass/check" plus the three numbers; a missing value shows "–"; a processing error shows "audio processing skipped" | **Adapt:** show each target's value *and state*; `not_measurable` and `not_run` are named, never folded into "pass" (SPEC §1.5.4) | React | UI: Sound panel (M1b), Review and approval (M1c) | UI test: a `not_measurable` floor shows as such and the badge isn't green |
| **AX7** LUFS measure, normalise, verify | `services/loudness.py:1-151` (−14 LUFS, −1.5 dBTP, LRA 11; verify ±1 LU, TP ≤ −1.0) | Two-pass loudnorm for podcast masters, and a check | **Adapt:** measurement only in M1b ("LUFS reported too", PLAN §9.8, 942); normalising and verifying return in M7's per-destination presets (PLAN §12, 1259–1262). Fix: bare `ffmpeg` (`:28, 73`) → CPU helper with `-nostdin` (SPEC §3.2); pin `-ar` (loudnorm resamples internally; the audits left the output rate "unverified", `…-soundbooth-post-audit.md:535-536`); `normalize_in_place` never raises and returns `None` (`:128-151`) (B10); the regex takes the first `{…}` in the last 4,000 characters (`:34`) | ffmpeg `loudnorm` | `loudness.py` *new* (measure); M7 (presets) | T0 parser test on captured stderr; T1: the output rate equals the requested `-ar` |
| **AX8** Podcast master | `routers/podcasts.py:4095-4110` (pydub normalise with 3 dB headroom, then a narration gain), `4215-4243` (export MP3 192k, then normalise in place and verify) | Episode master | **Skip in M1; rewrite in M7.** The master is encoded to MP3 and then re-encoded by the loudness pass (`:4217, 4231`) (B12) | pydub (MIT) | M7 | — |

## 8. Ledger F: assembly with pauses and the room-tone bed; MP3 encoding and QA on the decoded MP3

ChapterStream's chapter assembly joins MP3 chunks end to end with **no inserted pause, no room
tone, no head or tail and no heading** (narration audit, 161–165), then runs the ACX pass. Its
only silences are a 500 ms lead-in on the legacy one-button path and 500 ms between podcast
segments. PLAN §9.8 (892–919) asks for designed pauses, a constant bed under the whole chapter
"well below −60 dB", never digital silence, a head of about 1 s and a tail of 2–3 s. So most of
this is new code; what ports is the refusal rules, the measured durations and the join lessons.

| Id · feature | Source | What it does | Verdict and why | Dependencies, licences | VoxPop target (module, slice) | Tests and fixtures |
|---|---|---|---|---|---|---|
| **AS1** Chapter assembly | `services/chapter_narration.py:1269-1384` (`assemble`) | Refuses if any chunk has no audio (`:1285-1291`); joins the chunk MP3s with the concat filter at 24 kHz, CBR 128k; runs the ACX pass at 44.1 kHz/192k with denoise off; files the chapter, binds it to a hash of the text, rebuilds the anchors; measures the duration from the file, not the sum of chunks (`:1353-1355`) | **Rewrite.** VoxPop builds the master on the CPU lane from FLAC takes: each segment's circled take → its edit list (Ledger C) → resample to 44.1 kHz → designed pauses → bed → mastering (AX4) → FLAC 44.1 kHz/24-bit mono (SPEC §13.4.5) with `render_segments` and a `timeline_json` that tiles every second (SPEC §12.4.7, §13.3.4). Keep: refuse on a missing segment, with the list; measure, never sum. Drop: three lossy generations (piece MP3 VBR → chunk 128k → chapter 192k) (B12); the silent "shipping the raw join" (`:1308-1312`) (B10) | numpy, soundfile; ffmpeg `aresample` (soxr) | `voxpop_engine/assemble.py` *new*, `master.py`; renders (SPEC §12.6.4). M1b | T0: every fake-slice master tiles exactly (SPEC §13.3.4); a segment with no circled take fails the render with its id; the master's `duration_s` equals its frames ÷ 44,100 |
| **AS2** Pauses between segments | No chapter equivalent. Legacy path: `services/tts_service.py:264-277` (`_silence_mp3`, lameenc, 22,050 Hz **stereo**), used at `:2620-2623`; podcasts: 500 ms between segments (`routers/podcasts.py`, episode assembly) | A fixed silence clip | **Rewrite (new):** PLAN §9.8's pause classes (892–905): sentence 0.5–0.8 s, paragraph 0.9–1.4 s, scene 2–3 s, after a heading 1.2–2 s; dialogue-turn classes are M2 (PLAN §15, 1703). Gaps are measured from the audio's own silences (ED2, ED3) and only sentence, paragraph, dialogue and scene gaps outside their range are clamped; comma gaps never lengthened. **Skip** `_silence_mp3`: digital silence is banned under the bed, and its 22,050 Hz stereo output caused a seam (`:2620-2621`) | numpy | `assemble.py`. M1b | T0: each `pause` piece in `timeline_json` carries its `boundary` and lies inside its class range; no digital zero anywhere in the master (the bed is under it) |
| **AS3** Room tone and the bed | `services/segment_ambient_mixer.py:68-115` (SOF room tone: a library clip or AudioGen "quiet interior room tone, deep low ventilation hum…"), `183-198` (laid at the ambience level, fades min(2 s, duration ÷ 4)); `backend/audio/loop_and_level.py:21-99` (`loop_to_duration`: loops with 10 s triangular `acrossfade`, fades in and out, level, writes 44.1 kHz **stereo**) | An audible ambience bed for podcasts; a looper | **Skip the SOF pass** (PLAN §12.1, 1286: "Not ported: the SOF room-tone pass, since §9.8 covers room tone"): it is an audible ambience around −23 dB, not ACX room tone below −60 dB. **Adapt only the looping** (triangular crossfades, starting from the middle of the source) to lay a room-tone asset under a whole chapter, with: mono 44.1 kHz; no long fade at the head or tail, because the bed must never switch on and off (PLAN §9.8, 918–919); `ffprobe`/`ffmpeg` as CPU helpers, not bare (`:14, 46, 90`). The **synthetic bed** M1 needs (no recordings until M3) has no ChapterStream source: new code (owner question Q1) | ffmpeg `acrossfade`, `afade`, `volume`; numpy for a synthetic bed | `voxpop_engine/bed.py` *new*; `chain_json.bed` (SPEC §13.3.4). M1b | T0: the bed's RMS over every 10 s window is within ±1 dB of its target; target below −60 dBFS; its length equals the master's in frames; no discontinuity at a loop join |
| **AS4** Spoken chapter heading | `services/tts_service.py:2486-2497` | "Chapter {n}. {title}", with a leading "Chapter N" stripped from the title; none for short formats | **Adapt** (PLAN §9.8, 920–921: "a spoken chapter heading in the narrator's voice"): a heading segment voiced by the narrator, then the 1.2–2 s heading pause. The text rule belongs to segmentation (another gatherer); the pause belongs here | none | segmentation; `assemble.py`. M1b | T0: title "Chapter 3: The Fall" → "Chapter 3. The Fall"; the pause after it is in 1.2–2 s |
| **AS5** Joining MP3s | `services/podcast_narrator.py:51-101` (`_concat_mp3_bytes`); `routers/podcasts.py:3783-3813` (`_concat_audio_files`) | Decodes and re-encodes through the concat **filter** (never `-c copy`, never byte joins, which break seeking: `:55-65`, `:3784-3801`), forcing 24 kHz mono 128k | **Skip in M1:** VoxPop assembles PCM and encodes each deliverable once (SPEC §0 rule 6). Keep the rule for M7's mixing (PLAN §12, 1256–1257). Bug: both ignore ffmpeg's return code (`:93`, `:3813`) (B10) | ffmpeg concat filter | M7 | — |
| **MP1** Encoding the chapter MP3 | `acx_audio.py:235-239` (`-ac 1 -ar 44100 -b:a 192k`, codec left to the file extension) | One encode per chapter | **Adapt:** encode each chapter file once from its master with the codec named: `-c:a libmp3lame -b:a 192k -ar 44100 -ac 1` (libmp3lame is CBR when only `-b:a` is given), and record the encoder version and arguments in `exports.spec_json` (SPEC §12.4.7). WSL's ffmpeg 8.0.1 has libmp3lame (baseline `:1432`). M1b's Deliver is "limited to chapter files" (PLAN §15, 1652) | ffmpeg with libmp3lame (LGPL; this ffmpeg build is `--enable-gpl`, used as a separate process, not linked) | `voxpop_engine/encode.py` *new*. M1b | T1: the encoded file decodes to 44.1 kHz mono; MP2 shows every audio frame at 192 kbps |
| **MP2** Walking MP3 frames | `services/audio_duration.py:1-140` (`mp3_duration`: skips ID3v2, resynchronises, sums each frame's own duration; within 0.094 s of ffprobe on 48 real pieces, `podcast_narrator.py:118-120`) | Duration of VBR pieces without a subprocess | **Adapt** as pre-delivery QA's header check: also collect every audio frame's bitrate (CBR means one bitrate), sample rate, channel mode (mono; ACX bans joint stereo, production spec `:25`), MPEG version and layer, and the Xing/Info frame. Durations themselves come from decoding: the walker counts the Info frame and ignores LAME's encoder delay and padding. Returns `None` when it can't parse → QA `not_measurable`, never a pass | stdlib | `voxpop_engine/mp3check.py` *new*. M1b | T0 on small ffmpeg-encoded fixtures: CBR 192k mono passes; a VBR file fails CBR; joint stereo fails; a truncated file is `not_measurable` |
| **MP3** QA on the decoded MP3 | `acx_audio.py:243` (`after = measure(out)`: the written MP3 is measured again) | Re-measures the deliverable, not the WAV | **Adapt the principle; the checks are mostly new.** PLAN §9.8 (951–960) and SPEC §0 rule 6: decode the deliverable and check RMS, peak (ACX −3 dB), noise floor (AX2), bit rate and CBR, sample rate (MP2), channels consistent, no duplicate files, head and tail each 1–5 s, length ≤ 119 min, size within the cap, right list and order, each file true to its master, no long silence mid-file, no click at an edge. ChapterStream checks only the first three | numpy, soundfile; decode with ffmpeg to WAV (one decoder for every format), or with soundfile if the `control` wheel's libsndfile reads MP3 (libsndfile added MPEG in 1.1.0; to check) | `voxpop_engine/qa.py` *new*; `exports.qa_state`, `qa_json` (SPEC §12.4.7). M1b | T0: a known-good fake export passes every check; a 6 s tail fails spacing; a master with a clipped burst fails peak; a file encoded from the wrong master fails "true to its master" |
| **MP4** Byte-size duration estimate | `services/podcast_narrator.py:106-127` (`_estimate_duration`: frames, else bytes at 128 kbps) | Fallback that reports about half the length of a VBR piece (`audio_duration.py:3-20`) | **Skip:** FLAC frames give exact durations, and deliverables are decoded | — | — | — |

## 9. Ledger G: chapter alignment and timing maps; Review, pickups and proof-listening

### 9.1 What ChapterStream aligns with, and how

- **At narration time, per piece** (≤ 350 characters): faster-whisper `large-v3` on CUDA fp16,
  with a silent switch to CPU `medium` int8 (`narration_quality.py:1796-1833, 1906-1928`),
  `word_timestamps=True`, `condition_on_previous_text=False`, `vad_filter=True`, the voice's
  language (`:1887-1892`). The words are aligned to the piece's text by `align_words` (NQ2):
  difflib over `_match_key` tokens. These rows feed the score and the piece's anchors
  (`podcast_narrator.py:285-294`).
- **At assembly, for the read-along map** (`chapter_narration.py:1408-1603`, `rebuild_anchors`):
  every piece's MP3 is downloaded and transcribed again with the **`tiny`** model
  (`anchors_only=True`; "tiny is 28x faster with a worst case under half a second",
  `narration_quality.py:1640-1653`). Word times are lifted into "sum of chunk durations" time, rescaled by the served
  file's measured length if the ratio is within 0.9–1.1 (otherwise **no map is stored**,
  `:1565-1584`), then aligned to the chapter's **display text** by `align_to_display`: difflib with
  `autojunk=False` on crude keys (lower-case, non-alphanumerics stripped), keeping every 4th word
  and every sentence start (`narration_anchors.py:201-268`).
- **It never transcribes the assembled file** and never checks the chapter against its text after
  assembly. A word lost at a splice is invisible to it, which is PLAN's reason for chapter proof
  ("an excision once deleted 'eight'", §9.8, 943–945).
- **VoxPop instead** transcribes each master with the judge (`large-v3`) and aligns it to the
  chapter's expected text; that alignment is the chapter proof and the source of the delivered
  timing map (PLAN §9.8, 943–950). M1b's exit needs "95% of its anchors within 0.5 s of the proof
  alignment" (PLAN §15, 1664–1666). ChapterStream's measurements support that bar: anchors every
  4 words gave p95 0.48 s and worst 0.83 s against every word's real time (`narration_anchors.py:
  41-53`).

### 9.2 Rows

| Id · feature | Source | What it does | Verdict and why | Dependencies, licences | VoxPop target (module, slice) | Tests and fixtures |
|---|---|---|---|---|---|---|
| **TM1** Chapter proof | none (see §9.1) | — | **Rewrite (new):** transcribe the master with the judge; align with NQ2's `align_words` and `autojunk=False` (B5); map differences to segments through `render_segments` and the timeline. A missing, repeated or out-of-order segment, or a word lost at a splice, blocks delivery; other differences become flags at their timecode; match rate ≥ 97 % to start, calibrated in M1c; a proof that didn't run is `not_run` (PLAN §9.8, 943–950; SPEC §12.4.5 `kind` `proof`, states `pass`, `fail`, `not_run`). Reuse NQ1's derailment classes for the per-segment reasons | stdlib; the `nq` worker | `voxpop_engine/proof.py` *new*. M1b | T0 on fake ASR output for a fake master: a dropped segment, a repeated segment, a swapped pair and one word deleted at a splice each block; a mishear flags at its time; ASR failure gives `not_run` |
| **TM2** Anchor thinning | `services/narration_anchors.py:39-60` (`ANCHOR_EVERY = 4`; sentence ends), `67-101` (`piece_anchors`), `185-198` (`_monotonic`) | One anchor `{w, t}` every 4 words plus every sentence start; drops a back-dated time; strictly increasing in index and time | **Port as is** (pure). Used for the proof-derived map and for the take-level map that lets text follow audio in Review (PLAN §9.7, 865) | none | `voxpop_engine/timing.py` *new*. M1b (M1c player) | T0: anchors at words 0, 4, 8 and after each ".", "!", "?", "…" (quotes and brackets stripped first); a back-dated time is dropped; output strictly increasing |
| **TM3** Aligning to the display text | `narration_anchors.py:201-268` (`align_to_display`) | Aligns transcribed words to the words the reader sees, not the TTS script, removing the growing lag between the two word counts (up to 11 words, 0.8 s a chapter, `:220-224`) | **Adapt:** align the proof transcript to the manuscript revision's display words with NQ2's `align_words` and its variant passes instead of the crude `_key` (`:204-205`), so "Dr" meets "doctor" (`_match_key`) and "1968" meets "nineteen sixty eight" (`_apply_reverse_compound_numbers`, `narration_quality.py:1055`); keep `autojunk=False`; an unmatched word carries no time, never an interpolated one | stdlib (`difflib`) | `timing.py`; anchors keyed to the manuscript revision (SPEC §1.4.1 `_word`, `_char`). M1b | T0: display "In 1968, Dr Lee…" against heard "in nineteen sixty eight doctor lee" aligns every word; an extra heard word doesn't shift later anchors |
| **TM4** Piece → chunk → chapter layering | `narration_anchors.py:104-165` (`chunk_anchors`: rescales heard indices to script words per piece; normalises durations onto the measured chunk if the ratio is 0.8–1.25), `271-309` (`chapter_anchors`); `chapter_narration.py:431-450`, `1250-1266` | Builds the chapter map from piece maps and measured durations | **Rewrite:** VoxPop knows each take's exact place in the master (`render_segments.start_s`, `end_s`, the edit list), so segment word times map to master time exactly, through every cut (ED5) and speed change (B3). The 0.8–1.25 and 0.9–1.1 rescaling windows existed only because MP3 durations were estimated; drop them. Keep the principle "refuse rather than stretch": a timeline that doesn't tile fails the map with a reason | none | `timing.py`. M1b | T0 (the M1b exit check, on fakes): ≥ 95 % of take-derived anchors within 0.5 s of the fake proof alignment; a deliberately mis-tiled timeline fails |
| **TM5** Clearing stale maps | `chapter_narration.py:1228-1247` (`invalidate_anchors`: a 15.3 s lag from a stale map, `:1233-1236`); `narration_anchors.py:168-182` (`legacy_anchors_suspect`) | Drops a map when the audio it describes changes | **Adapt the rule:** a map belongs to one sealed render (SPEC §12.4.7 `renders_sealed`); a new master brings its own; Review never shows a map from another render. **Skip** `legacy_anchors_suspect`: VoxPop has no legacy maps | none | `timing.py`, renders. M1b | T0: after a re-master, the old render's map is never served for the new one |
| **RV1** Chunk and piece review list | `fe/components/story/NarrationTab.tsx:98-220` (`SubChunkRow`: play, NQ badge, "why?", derailed flag, thumbs, ACX badge, retry piece, edit text, record or upload a take, delete take), `269-479` (`ChunkCard`, with approved, rejected and unrated counts at `:294-295`) | Per-piece review and repair | **Mine and adapt.** VoxPop's Review plays the **master** straight through with flags highlighted and logs what was heard (PLAN §9.7, 858, 864); the per-segment card is the secondary view with A/B between takes (868). Keep the per-segment actions and per-chapter counts; set status before queuing (`chapter_narration.py:545-557`; PLAN §18, 1980) | React | `ui/` Review. M1c | UI tests: keyboard triage (PLAN §4.3); A/B switches takes without losing the playhead |
| **RV2** "why?" panel | `NarrationTab.tsx:482-539`; `routers/chapter_narration.py:397-443` | On-demand breakdown | **Adapt** on top of NQ5's stored components; show the judge and gate version | React | `ui/` Booth (M1a), Review (M1c) | UI test |
| **RV3** NQ badge and colour scale | `fe/components/NqBadge.tsx:1-31`; `fe/lib/nq.ts:1-32` (11 hand-picked colours from red to green, so 7–10 stay distinguishable) | Shows a 1–10 score | **Adapt:** show the verdict first (`pass`, `listen`, `retry`, `not_run`; SPEC §12.4.5) and the score second; take colours from SPEC §18.3's tokens, keeping the "adjacent high scores must differ" lesson | React | `ui/` primitives. M1a | UI test: `not_run` never renders as a score or in green |
| **RV4** Production Overview heatmap | `fe/app/podcasts/page.tsx:5823` onwards (`renderProductionOverview`: one cell per piece coloured by score; a click jumps to the piece) | Chapter-at-a-glance quality map | **Mine the idea** for Review's strips (NQ, level, pace; PLAN §9.7, 866). The code is podcast-specific | — | `ui/` Review. M1c | — |
| **RV5** Re-take one piece | `services/chapter_narration.py:739-838` (`narrate_subchunk`) | Re-narrates one piece and re-stitches the chunk | **Adapt** as "a TTS fix re-takes only the flagged segment" (PLAN §9.7, 873–874): a generate item with `reason` `owner_retake` (SPEC §12.6.2), then a re-master on the CPU lane (PLAN §9.8, 888–890); a fix stays open until heard in context (877; SPEC §12.6.5) | — | `scheduler.py`, `master.py`. M1c | T0 on fakes: a re-take changes only its segment; the master rebuilds; the flag goes `fixed`, then `closed` after 5 s either side are heard |
| **RV6** Manual takes per piece | `chapter_narration.py:843-980` (`_to_mp3`, `set_manual_take`: ACX-processed at 24 kHz/128k; NQ cleared, `:906-910`) | Upload or record a human take for a piece or chunk | **Skip in M1 → M3** (recorded pickups get the same chain, level-matched, and NQ's human profile; PLAN §10 item 11, 1147–1155; §11, 1183–1185) | — | M3 | — |
| **RV7** Browser recorder | `NarrationTab.tsx:228-267` (`useRecorder`, MediaRecorder WebM) | Records a take | **Skip → M3 rewrite** (AudioWorklet PCM, raw input; PLAN §11, 1164–1167) | — | M3 | — |
| **RV8** Player with a destructive Cut | `fe/app/podcasts/page.tsx:72-139` (`PodcastPlayerMini`) | Plays, seeks, and cuts the file at the playhead | **Skip:** VoxPop edits through non-destructive edit lists (PLAN §11, 1192–1198) | — | — | — |
| **RV9** Playback rate | `fe/components/story/ChaptersTab.tsx:127, 141-142` (`playbackRate`). The file's one change since `7144803`, a title rule at `:4224-4229`, unrelated, was committed in `1f8bd78`; these lines are the same at both commits | Speeds up listening | **Adapt:** Review's player rate is recorded in the listen log (`plays.rate`, 0 < rate ≤ 4, SPEC §12.4.7), because the full-listen rule may depend on it (PLAN §19.19) | — | `ui/` Review. M1c | UI test: a play at 1.5× logs `rate` 1.5 |
| **RV10** Polling every 4 s | `NarrationTab.tsx:727-731` | Refreshes chunk state | **Skip:** VoxPop uses SSE (SPEC §7) | — | — | — |
| **X1** ffmpeg discovery and invocation | `services/video_generator.py:191-215` (`_ffmpeg_path`, Windows search order); bare `ffmpeg`/`ffprobe` in `loudness.py` and `audio/loop_and_level.py` | Finds and runs ffmpeg on Windows | **Skip:** VoxPop runs WSL's ffmpeg 8.0.1 as a CPU helper, `ffmpeg -nostdin …` (SPEC §3.2), started through `choom -n 700` (SPEC §10.7), and checks the return code and output every time | — | `voxpop_engine/ffmpeg.py` *new* (one runner). M1b | T0: a non-zero exit or an empty output raises with stderr's tail |
| **X2** Feature flags read from the database | `services/feature_flags.py`; about ten reads per piece (narration audit, 335–338) | Toggles each stage at run time | **Skip:** constants in code, and Sound-panel settings where the owner may change them. ChapterStream's seeded and live values disagree (`tts_gap_energy_boundary`, `tts_expand_short_sentences`) | — | — | — |

## 10. Bugs and drift to fix while porting

"New" means this read found it; the 2026-12-04 audits don't mention it. Every line is at HEAD
`7144803`.

| Id | Where | What is wrong | What VoxPop does instead | New? |
|---|---|---|---|---|
| **B1** | `services/narration_pitch.py:147-149, 175-180, 270-276` | The per-voice pitch bar is the p95 of per-clip p95s in **absolute** semitones re 100 Hz, compared with semitones **above the centre**. Off by the centre itself: about 1.2 st for the ~107 Hz voice it was calibrated on, about 12 st too lenient for a 200 Hz voice | bar = max(10 st, p95 − centre) (NQ6) | yes |
| **B2** | `services/soundbooth_engine.py:1697-1703` (compare `:1646`) | After noise bursts are cut out, the word times are **not** remapped, so piece anchors and the seam pass use times that are late by the removed length | remap after every cut (ED5) | yes |
| **B3** | `soundbooth_engine.py:1720-1727` (speed applied after the word times are final), `1800-1846` (seam pass: pre-`atempo` word times against post-`atempo` durations); `services/podcast_narrator.py:290-294` (piece anchors from pre-`atempo` times) | With speed ≠ 1 a seam cut is computed in the wrong time base and can land inside a word (e.g. at 0.9 a word ending at 10.0 s really ends at 11.1 s), and within-piece anchors drift by (1/speed − 1) × t. Live for podcasts, which offer speeds of 0.75–1.25 (`fe/app/podcasts/page.tsx:143`; `fe/app/podcast-shows/page.tsx:69`) and pass them through (`podcast_narrator.py:1618, 1657`); latent for chapters, whose Narration tab sends no speed (router default 1.0, `routers/chapter_narration.py:28`) | every time-changing pass carries its time map (PC2, ED5) | yes |
| **B4** | `soundbooth_engine.py:1833-1852` (compare `:1047-1063`) | Seam cuts skip the "contains only silence" verification that intra-piece cuts get | ED3 on every cut | yes |
| **B5** | `services/narration_quality.py:2005` | `SequenceMatcher(None, …)` keeps difflib's default `autojunk=True`: harmless on pieces, wrong on chapter-length text (tokens above 1 % frequency become junk once there are 200 or more) | `autojunk=False` (NQ2, TM1) | yes |
| **B6** | `narration_quality.py:2507-2509`; `podcast_narrator.py:1859-1862` | The pitch penalty is applied before the retry test, so a pitch-flagged word-perfect 8 becomes 5 and is re-synthesised | pitch is a Listen trigger only (NQ6, PLAN §10, 1080–1081) | yes |
| **B7** | `podcast_narrator.py:1414, 1690, 1862, 2029, 2432, 2573` and `1882, 2049, 2593` | `nq_score is None` counts as a pass, and a `None` fallback score counts as an improvement | `not_run` never passes or wins (SPEC §1.5.4) | yes |
| **B8** | `soundbooth_engine.py:1716-1718`; `podcast_narrator.py:1629-1638, 1703-1705` | The last attempt ships, while the log says "best available take"; discarded attempts leave no record | best-take ranking and an attempt log (NQ8) | no (narration audit, 14–17, 276–285) |
| **B9** | `services/acx_audio.py:112-114, 133-139` | A missing noise floor passes; astats' floor is a peak measure over a short window, not ACX's "RMS of the quietest 500 ms" | `not_measurable`; PLAN's own floor definition (AX2, AX3) | the missing-floor pass is known (soundbooth audit, 183–184); the definition mismatch is new |
| **B10** | `services/tts_service.py:1829-1832`; `services/chapter_narration.py:928-932, 1308-1312`; `services/loudness.py:128-151`; `narration_quality.py:1906-1928, 1937-1939, 2525-2530`; `podcast_narrator.py:93, 564-566`; `routers/podcasts.py:3813`; `narration_pitch.py:222-225, 253-256, 289-291` | Silent fallbacks: single-pass loudnorm on a parse failure; a raw transcode or "the raw join" when ACX processing fails; a normaliser that returns `None`; a CPU `medium` judge after a CUDA error; an empty transcript on any ASR failure; word rows lost with only a print; ffmpeg return codes ignored; the retry flag "fails open" to no retries; pitch lookups that quietly disable themselves | fail with a reason, or record what really ran (SPEC §0 rule 3) | partly (narration audit, 397–398; soundbooth audit, 533–534) |
| **B11** | `loudness.py:28, 73-78`; `audio/loop_and_level.py:14, 46, 90-95` | Bare `ffmpeg`/`ffprobe`; the loudnorm output rate isn't pinned; the looper writes 44.1 kHz **stereo** | the CPU-helper runner (X1) with the rate, channels and codec always named | partly (soundbooth audit, 535–537) |
| **B12** | piece MP3 VBR (`tts_service.py:1833-1837`) → seam stitch at 128k (`soundbooth_engine.py:1788`) → chunk join at 128k (`podcast_narrator.py:91-92`) → chapter at 192k (`acx_audio.py:235-237`); podcast master MP3 then re-encoded by the loudness pass (`routers/podcasts.py:4217, 4231`) | Up to four lossy generations before delivery | lossless until one encode per deliverable (SPEC §0 rule 6) | the principle is PLAN's; the count is new |
| **B13** | `soundbooth_engine.py:1222-1231` | A noise event ends at the *start* of its last flagged frame, so a one-frame click becomes a zero-length cut whose fades merely attenuate it | end = last frame start + window (ED6) | yes |
| **B14** | `soundbooth_engine.py:1617-1625` against `1639-1660`; `narration_pitch.py:4-7`; `soundbooth_clips.py:170-181`; `soundbooth_engine.py:649-651` against `1632` | Stale comments: "unsalvageable gaps are deliberately left completely untouched" (the code excises them, and its log says so); "floors the score" (now a penalty); `top_db` 25 (code 40); an energy-boundary flag "live in production" whose code default is off | port the code's behaviour, not the comments | partly |
| **B15** | `podcast_narrator.py:842`; `narration_quality.py:1947-1950` | Chapters align with `_SOF_DEFAULT_PRON` only, not the book's dictionary; `prefix_context` is never passed | pass both (PLAN §10 item 7) | no (narration audit, 512–515) |
| **B16** | `narration_quality.py:2248, 2365-2368` | `round()` rounds halves to the even integer (4.5 → 4, 5.5 → 6, 8.5 → 8), so the integer the retry threshold sees depends on parity | the SPEC states which value the gate compares, and stores the unrounded score | yes |

## 11. Concerns and open questions

**For the SPEC writers (decide in SPEC; no owner input needed):**

1. **Where the cut plan lives.** SPEC §12.4.7 gives `render_segments.clip_json` for "trims,
   excisions, fades applied to the take", but gate v1 must judge the post-cut words at check time
   (ChapterStream's order). The plan must therefore be computed with the check and stored with it
   (for example in the check's components or the word-rows file), then copied into `clip_json`
   when a master is built. Otherwise the gate and the master can disagree about what was cut.
2. **librosa is only in `nq`.** The clip gate (SB2), the composite (SB3) and the pitch tracker
   (NQ6) use librosa (and scipy for `medfilt`), which `control` doesn't have and mustn't grow
   casually (SPEC §14 locks). Either they run in the `nq` worker as CPU commands (`pitch.track` is
   already reserved, SPEC §8.16), or the gate's framed RMS and trim are re-implemented in numpy.
   librosa moves from 0.11.0 (Serially) to 1.0.1 (`nq`), so `pyin` and `effects.trim` outputs need
   a parity check before thresholds are trusted.
3. **Parity fixtures.** The cheapest proof that a port is faithful is ChapterStream's own function
   run once on the same inputs (window-1 NQ fixtures for NQ1–NQ4; synthetic WAVs for SB2, ED1–ED6),
   with outputs stored next to the fixture and the source commit `7144803`. That means importing
   ChapterStream code once, from a scratch copy, outside VoxPop's runtime. SPEC §0 rule 1 forbids
   runtime imports only; a build unit should still say how it is done and that nothing is written
   to ChapterStream.
4. **astats' noise floor.** This ledger relies on ffmpeg's documentation for what astats' `Noise
   floor dB` measures. A T1 test on ffmpeg 8.0.1 should confirm it before the rewrite is justified
   on that ground alone; PLAN's own definition (§9.8, 938–940) is reason enough either way.
5. **True peak.** PLAN §9.8 (930) asks for a true-peak limiter at −3.5 dBFS. ffmpeg's `alimiter`
   (ChapterStream's ceiling) limits sample peaks. The SPEC should choose: oversample around the
   limiter, or keep a measured margin and verify true peak (ebur128 `peak=true`) on the master
   and the decoded MP3.
6. **Resampling.** Takes are 24 kHz (Chatterbox); masters are 44.1 kHz. The resampler (soxr is
   built in) and its settings change true peak slightly; record them in `chain_json`.
7. **Noise-burst constants** come from one real case (`soundbooth_engine.py:1156-1163`). Treat
   them as provisional and include planted bursts in M1c's calibration set.
8. **Which score the gate compares** (B16): the unrounded score is safer; the SPEC should say.

**For the owner** (the same questions go into the structured result with defaults):

- **Q1. The bed for TTS chapters in M1.** There are no recordings before M3, so M1's bed is
  synthetic or an uploaded room-tone file. *Default:* a synthetic, steady, low-level noise bed at
  about −66 dB RMS (6 dB inside ACX's −60), set in the Sound panel; an uploaded room tone can
  replace it.
- **Q2. Shortening ordinary pauses inside a take.** ChapterStream caps 1.0–2.0 s pauses at 1.0 s
  and trims pauses that are outliers for the take. PLAN §9.8 (904–905) says gaps inside a segment
  are edited only after a Lab A/B shows it helps. *Default:* port both tiers, off, and run the A/B
  later; dead-air (> 2.0 s) and trailing-silence trimming are on from M1.
- **Q3. The pitch-check bug (B1).** Porting it exactly keeps Serially's behaviour; fixing it
  changes which takes are flagged for voices far from 100 Hz. *Default:* fix it, since NQ is
  re-calibrated in M1c anyway (PLAN §10, 1065–1067).
- **Q4. The guided script in M1a.** *Default (revised 2026-12-22, req-m1a QA-10):* no reading list in
  M1a, because PLAN puts guided recording, its script included, in M3 (§15 M3, lines 1748–1749) and
  req-m1a A-048 keeps it out; the phrases come with M3's recorder. (The first default, a reading
  list for clips recorded elsewhere and uploaded, is the alternative QA-10 offers.)

## 12. The audits' verdict rows, re-checked

The rows of the two audits' port-verdict tables that cover this ledger's features, as written on
2026-12-04, then checked against HEAD `7144803`. The code hasn't changed since (§0), so the
corrections come from reading it closely, and from PLAN and SPEC decisions made after the audits.
"SA" is `docs/research/2026-12-04-chapterstream-soundbooth-post-audit.md`; "NA" is
`…-narration-nq-audit.md`.

| Audit row (as written) | Still true at `7144803`? | Corrected verdict | Ledger rows |
|---|---|---|---|
| SA:380 `soundbooth_engine.py` 2056 · Adapt · "turn the flags into config; it needs Whisper and alignment from the NQ port" | Yes, 2,056 lines | Split it. Excision, edge refinement, cut verification, splicing, remap, noise bursts and the derailment check: **adapt** to float arrays (16-bit `wave` I/O throughout). The HTTP client, pool, retry loop and MP3 chain: **skip**, VoxPop's queue, NQ and mastering own them (SPEC §15.3). Seam pass: **rewrite** | ED1–ED9, NQ1, PC1 |
| NA:349 `soundbooth_engine.py` · Adapt · "piece loop, gap excision and seam stitching" | Yes | as above | as above |
| SA:381 `soundbooth_clips.py` 290 · Copy · "pure librosa and numpy" | Yes, 290 lines | **Adapt:** gate at the clip's own rate, separate the gate from the derived reference, plain-word reasons; librosa exists only in `nq` | SB2, SB3 |
| SA:382 `soundbooth_script.py` 90 · Copy | Yes | **Port as is** | SB1 |
| SA:383 `soundbooth_profiles.py` 547 · Rewrite · "keep the composite and primary rules" | Yes | **Rewrite**; the composite and primary rules come over in SB3; `generate_cb_reference_clip` is skipped | SB3, SB7 |
| SA:386 `soundbooth/page.tsx` 1281 · Adapt | Yes, 1,281 lines (one cosmetic change, `fcca98d`) | **Adapt** the clip section for M1a; the recorder waits for M3; Google meter, tags, calibration and Test Studio belong to other milestones | SB5, SB6 |
| SA:387 `tts_service` filters and two-pass loudnorm ~255 · Copy | Yes | Filters: **port as is**, with the rate as a parameter (M2/M6). Per-piece loudnorm: **skip** (SPEC §15.3); keep the two-pass technique for LUFS reporting. **Correction to NA:131:** there are 24 presets, not 25 | PC1–PC7 |
| SA:388 `acx_audio.py` 302 · Copy · "self-contained" | Yes | **Rewrite** the measurement and verdict (a missing floor passes; astats' floor isn't ACX's; SPEC §1.5.4 states) and the chain order (PLAN §9.8, 925–933); the denoise escalation moves to M3 | AX1–AX6 |
| SA:389 `loudness.py` 151 · Copy · "fix the bare ffmpeg call; pin `-ar`" | Yes | **Adapt:** measure only in M1b, presets in M7; also fix the silent `normalize_in_place` | AX7 |
| SA:391 `segment_ambient_mixer.py` 349 · Rewrite small · "the room-tone logic is about 60 lines" | Yes | **Skip:** PLAN §12.1 (1286) drops the SOF room-tone pass; its bed is audible ambience, not ACX room tone | AS3 |
| SA:398 `podcast_narrator.py` 2851 · Mostly skip · copy `_concat_mp3_bytes`, chunking, pronunciation regex | Yes | Nothing in M1's audio path; `_concat_mp3_bytes` waits for M7 (and must check ffmpeg's return code) | AS5, MP4 |
| NA:355 `podcast_narrator.py` · Adapt about 700 lines | Yes | For audio and checking: `_persist_pieces` is replaced by M0's take writer and NQ checks; `_estimate_duration` is skipped; the retry loops are rewritten (B7, B8) | NQ7, NQ11, MP4 |
| SA:401 / NA:348 `audio_duration.py` 140 · Copy | Yes | **Adapt** as pre-delivery QA's header check (CBR, rate, mono); exact durations come from decoding | MP2 |
| SA:402 `audio/loop_and_level.py` 99 · Copy · "fix the bare ffmpeg/ffprobe calls" | Yes | **Adapt** the looping only: it writes stereo and fades in and out, both wrong for an ACX bed | AS3 |
| SA:406 `routers/podcasts.py` produce section · Rewrite | Yes | **M7**; the master is encoded twice (B12) | AX8 |
| SA:410 `chapter_narration` manual takes and assemble ~200 · Adapt | Yes | Assembly: **rewrite** (M1b). Manual takes: **M3** | AS1, RV6 |
| NA:356 `chapter_narration.py` 1,603 · Adapt | Yes | Assembly and anchor rebuild: **rewrite** (M1b); manual takes M3; the chunk and piece state machine belongs to the segmentation ledger | AS1, TM4, TM5 |
| SA:412 `FilterPicker.tsx`; NarrationTab `useRecorder` and `AcxBadge` · Copy | Yes (`AcxBadge` changed cosmetically in `fcca98d`) | `FilterPicker`: **port** (M2/M6). `useRecorder`: **skip**, M3 rewrites it (PLAN §11 bans MediaRecorder WebM). `AcxBadge`: **adapt** to states | PC4, RV7, AX6 |
| SA:413 `podcasts/page.tsx` · Mine | Yes | `PodcastPlayerMini`: **skip** (destructive cut). The heatmap idea: **mine** for Review's strips | RV4, RV8 |
| NA:347 `narration_quality.py` 2,554 · Copy, swap the DB layer | Yes | **Port** the alignment and scoring core (about lines 25–1638 and 1947–2470), cutting the two module-level imports and the feature flag; the Whisper loading (1640–1945) is superseded by M0's worker; persistence and rescans are rewritten. Fix B5, B6, B15, B16 | NQ2–NQ5, NQ10–NQ12 |
| NA:348 `narration_anchors.py` 309 · Copy as-is | Yes | Thinning and `_monotonic`: **port as is**; display alignment: **adapt**; the layering: **rewrite** (VoxPop knows exact placement) | TM2–TM5 |
| NA:357 `narration_pitch.py`, `voice_pitch_calibration.py` 331, 229 · Adapt, swap the DB layer | Yes | **Adapt**, and fix B1 and B6; calibration itself is M6 | NQ6 |
| NA:372 `NarrationTab.tsx`, `NarrationSettings.tsx` · Adapt | Yes (cosmetic change in `fcca98d`) | **Mine:** VoxPop's Review is master-first, with a segment view for A/B and repairs | RV1, RV2, NQ16 |
| NA:373 `NqBadge.tsx`, `lib/nq.ts` · Copy | Yes | **Adapt:** verdict first, colours from SPEC §18.3 | RV3 |
| NA:375 `analyze_narration_quality.py` 418 · Adapt | Yes, at `backend/scripts/` (the audit's path omits `backend/`) | **Rewrite** for M1c's per-defect recall and false flags | NQ15 |

## 13. Dependencies and licences this ledger brings

- **No new Python package for `control`** if the clip gate's framed RMS and trim are written in
  numpy (concern 2). Otherwise the gate and pitch tracker run in `nq`, which already has librosa
  1.0.1 (ISC), scipy 1.18.1 (BSD-3), numba (BSD-2) and soxr (LGPL-2.1, as a wheel).
- **stdlib only** for the NQ text side (`difflib`, `re`, `itertools`) and the MP3 frame walker.
- **ffmpeg 8.0.1** in WSL, already present, run as a separate CPU-helper process: filters
  `highpass`, `volume`, `acompressor`, `alimiter`, `aresample` (soxr), `ebur128`, `loudnorm`,
  `astats` (measurement checks only), `acrossfade`, `afade`, `atempo`, `asetrate`, `agate`,
  `equalizer`, `bass`, `treble`, `lowpass`, `aecho`, `aphaser`, `tremolo`, `acrusher`; encoder
  `libmp3lame`. The Ubuntu build is configured `--enable-gpl`; VoxPop calls it as a program and
  links nothing, so its licence doesn't reach VoxPop's code. `THIRD_PARTY_NOTICES.md`
  (`tools/make_notices.py`, SPEC §2.5) should still name ffmpeg and LAME as tools used.
- **Not brought:** pydub, lameenc, httpx calls, Supabase, feature flags, Haiku calls,
  pyloudnorm, pedalboard, noisereduce, rubberband (the audits found the last four unused anyway,
  SA:336).
- **Models:** none new. The `tiny` timing model ChapterStream uses is not needed: VoxPop's map
  comes from the judge (PLAN §9.8, 950).

## 14. Tests and fixtures to bring

ChapterStream has no tests for NQ, chunking or anchors (NA:28-29); PLAN §10 item 9 (1140–1142)
asks VoxPop to write them from day one. Everything below runs at T0 on fakes or synthetic data
unless marked T1 (needs ffmpeg or the `nq` environment, still no model).

1. **Window-1 NQ fixtures** (SPEC §16.10, `engine/tests/fixtures/nq/<window id>/…`): raw word rows
   with leading spaces and the owner's verdicts. Use them for NQ1–NQ4 and TM1, and for the
   port-parity outputs of concern 3.
2. **A synthetic audio kit** (`engine/tests/fixtures/audio/`, generated by a script, no recorded
   voice): tone bursts with set pauses (2.4 s, 1.6 s, 1.12 s among 0.2–0.36 s), a "number word"
   whose reported end is 0.83 s early, a −72 dBFS blip in a −90 dBFS pause, a plosive-like onset at
   27× baseline, clips at 0 dBFS, at 15 dB SNR, at 2 s and at 8 s, a click 0.3 s after the last
   burst, and a −65 dBFS noise bed. Expected outputs come from ChapterStream's functions once
   (concern 3) and from hand arithmetic.
3. **Hand cases from ChapterStream's own comments**, one per lesson: "nineteen sixty eight" (ED3),
   "1989" (ED2), the 1.74 s seam (ED7), the 0.84 truncation hidden by leading spaces (NQ1), "Thank
   you for watching this podcast." (NQ1), "4 -1092" (NQ1), "unidentified"/"identified" and
   "nineteenth"/"ninth" (NQ4), the 8.32 s gap (NQ4), Leif/life (NQ3), "Voluntary" at +19 st for
   0.41 s (NQ6).
4. **Fake-slice chapter tests** (M1b): a fake chapter from fake takes is assembled, mastered and
   encoded; the timeline tiles; targets are inside PLAN's band; QA on the decoded MP3 passes; the
   proof catches a dropped, repeated or swapped segment and a word lost at a splice; ≥ 95 % of
   anchors are within 0.5 s of the fake proof alignment.
5. **Fault-driven gate tests** (M1a) with SPEC §9.5's faults: `truncate`, `insert`, `silent` →
   Retry; `gap` → cut back by the dead-air plan, not derailed (req-m1a A-035); `mishear`, `deaf` →
   listen; `asr_fail` → `not_run`, never passed. The automatic retries are tested in M1b, with the
   render queue (req-m1b B-106, B-234): the whole ladder (a new seed, a sampling change, a clause
   split), up to req-m1b QB-1's limit (by default 3 retries after the first take), best take
   circled. M1a re-performs nothing by itself unless the owner answers req-m1a QA-3 the other way.
6. **T1 checks with ffmpeg 8.0.1:** every voice-filter string runs and never clips; `astats`'
   noise-floor semantics (concern 4); ebur128 reads an EBU test tone correctly; libmp3lame with
   `-b:a 192k` writes CBR mono 44.1 kHz; loudnorm's output rate equals the pinned `-ar`.
7. **T1 checks in `nq`:** `pitch.track` on a synthetic sweep; `pyin`, `feature.rms` and
   `effects.trim` from `nq`'s librosa 1.0.1 on the synthetic kit match the values recorded once from
   Serially's 0.11.0 (concerns 2 and 3; tests never use another app's environment).

