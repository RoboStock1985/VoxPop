# ChapterStream / Serially: Soundbooth, post-processing, recording and podcast audio audit

> Research note, 2026-12-04. A read-only audit of `C:\repos\ChapterStream` made by a Claude Code
> subagent while VoxPop was being planned. Point-in-time: re-check file:line references before
> relying on them. Nothing was run.

**Path conventions.** `services/` is `backend/services`, `routers/` is `backend/routers`, `audio/`
is `backend/audio` and `fe/` is `frontend`.

**Start points.** All the start points exist, but four are not what their names suggest:
- `services/book_record.py` (476 LOC) is series-continuity bookkeeping with no audio in it.
- `audio/mix_assembler.py` has no callers.
- `audio/sof_reveal.py` is imported at `routers/podcasts.py:4131` and never called.
- `tools/rvc_server` contains a plan and some prototypes; nothing was ever built.

`fe/app/studio` is image/video only. `fe/app/producer` is the batch UI, with stages scripts,
narration, mix, director_video, produce and youtube (`producer/page.tsx:45-49`).

## 1. Soundbooth

**What it is.** Soundbooth is a voice-profile studio, not a mixer (`routers/soundbooth.py`,
`fe/app/soundbooth/page.tsx`, `docs/SOUNDBOOTH_GUIDE.md`).
- **Voice types.** The only type you can create is `standalone`, because Orpheus is retired
  (`routers/soundbooth.py:48-54`). It covers a Chatterbox zero-shot clone, on the English model or
  the 23-language Multilingual model, and a Google Cloud TTS voice (`provider='google'`,
  migration 316).
- **Legacy types.** Old `reskin` rows are voiced as standalone, and `orpheus_builtin` rows are
  refused (`:368-389`).
- **Where they show up.** Profiles are merged into every narration picker as provider `soundbooth`
  (`routers/audio.py:33-87`).

**Workflow** (`SOUNDBOOTH_GUIDE.md:107-117`): New Voice → guided recording of 10 phrases → star the
best clip as primary → tune (cfg about 0.3, exaggeration 0.5) → Generate Sample → assign the voice
as a show's narrator, along with a default speed.

**Script format.** `GUIDED_SCRIPT` is a list of `{id: guided_01..10, direction, text}`
(`soundbooth_script.py:20-90`). It is designed for phonetic breadth, accent anchors (BATH/TRAP,
STRUT/FOOT, non-rhotic endings), numbers and dates, and a mix of registers. Each phrase takes
6–12 s to read. Each clip is stored with `label=id`, so the UI re-offers only the phrases still
missing (`page.tsx:158-161`).

**Tags.** One Haiku call returns 5–10 lowercase tags covering timbre, age, gender, register, genre
and delivery (`soundbooth_tags.py:52-80`). It runs on create, after every Generate Sample, and on
demand. On any failure it returns `[]`.

**Profiles** (table `voice_profiles`).
- Fields: exaggeration, cfg_weight, temperature, repetition_penalty, min_p, top_p, seed,
  pitch_shift, model, language, tags, sample_output_url/text, pitch_profile, provider,
  provider_voice_id, speaking_rate, provider_pitch. `flow_cfg_scale` is dead.
- Database defaults for a new voice: temperature 0.4, repetition penalty 1.4, seed 42
  (migration 165); cfg 0.6 (migration 169); exaggeration 0.5; min_p 0.08; top_p 0.92.
- Duplicate copies both the parameters and the clips (`soundbooth_profiles.py:232-273`).

**Clips** (table `voice_clips`).
- Every clip goes through the quality gate (§3). The first accepted clip becomes primary.
- Any add, delete or primary change rebuilds the composite reference
  (`soundbooth_profiles.py:24-77`; `soundbooth_clips.py:246-290`): primary first, then by SNR
  descending; each clip loses another 0.2 s off its tail; clips are joined with 0.25 s gaps, capped
  at 30 s, and peak-normalised to 0.7.
- The composite is written to `tools/chatterbox_server/voices/{voice_id}.wav`, which is the only
  reference file the model reads.
- "Generate a Chatterbox clip" narrates four guided phrases with `seed=None` and stores the result
  as a normal clip labelled `cb_generated` (`:426-502`).

**Engine** (`soundbooth_engine.synthesize_long`, `:1859-2046`).
1. Text is split into pieces of at most 350 characters (Google: 550).
2. Pieces run concurrently across the `CHATTERBOX_LOCAL_URLS` pool.
3. Each piece goes through: `POST /v1/audio/speech` (3 tries, 180 s timeout) → Whisper → dead-air
   excision → derailment check → retry (up to 3, with seed+attempt) → noise-burst excision → the
   `wav_to_mp3` chain.
4. Pauses at the seams between pieces are shortened, then the pieces are concatenated.

**UI controls** (`page.tsx`)

| Area | Controls |
|---|---|
| Header | New Voice menu: English, Multilingual, Google (`:1126-1152`); Chatterbox health banner (`:1228`); Google free-allowance meter per tier, amber at 80%, red at 100% (`:933-989`); tabs Voices / Test Studio |
| Voice card | Play sample, Edit, Duplicate, Delete (with confirm), clip and show counts, tags, language badge (`:795-852`) |
| Editor: identity | Name, Description, Save, Regenerate tags |
| Editor: clips (Chatterbox only) | Composite-reference player. Per clip: player, duration, quality label, CB badge, set-primary star, delete. Upload clip(s) (multi-file, sent one at a time); Generate a Chatterbox clip; Guided recording stepper; free recorder with live level meter and timer, preview, Save/Discard (`:41-216, 469-553`) |
| Editor: parameters (Chatterbox) | Language (multilingual only); expressiveness 0–2 step 0.01; cfg 0–1 step 0.05; temperature 0.05–1.5; repetition penalty 1–2; min_p 0–0.5; top_p 0.1–1; fixed-seed toggle (default 42); pitch shift ±6 semitones step 0.25 |
| Editor: parameters (Google) | Speaking rate 0.25–2 with reset-to-null; pitch shift ±6 semitones |
| Sample | Text, Generate Sample (sends the live slider values), player |
| Pitch calibration | Centre Hz, usual range, Calibrate (polls every 3 s) (`:732-781`) |
| Test Studio | Voice, text, Generate, last 5 results with download |

## 2. Post-processing and DSP

### 2a. Per-piece chain
Source: `wav_to_mp3` (`soundbooth_engine.py:271-368`) plus
`tts_service._apply_filters_two_pass_loudnorm` (`:1769-1842`). Audio is 24 kHz mono throughout.
1. **Pitch shift** of `s` semitones: `asetrate=24000*m,aresample=24000,atempo=1/m` where
   `m=2^(s/12)`. Pitch and formants move; duration is kept.
2. **Speed**: `atempo=<speed>`. This is a time-stretch, so **pitch is preserved**.
3. **Breath gate**: `agate=threshold=0.06:ratio=2:attack=5:release=150` (about −24 dBFS).
4. **Named filters**: multi-select, applied in the order chosen.
5. **"De-esser"**: a static `equalizer=f=8000:width_type=o:width=1.5:g=-4`. It is not ffmpeg's
   dynamic `deesser`.
6. **Render and level**: render the chain to WAV; measure with
   `loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json`; re-apply with the measured_* values and
   `linear=true`; encode with `-ar 24000 -ac 1 -q:a 2` (libmp3lame VBR, measured at 54–70 kbps).

Steps 3, 5 and 6 each have their own feature flag, all on by default.

**Raw-WAV editing before the chain** (numpy, with 10 ms linear fades at every splice;
`_excise_gaps`, `:1072-1130`)

| Pause tier | Fires when | Result |
|---|---|---|
| Severe | Gap > 2.0 s | Capped to 1.2 s |
| Moderate | Gap 1.0–2.0 s | Capped to 1.0 s |
| Contextual | Gap > max(0.6 s, 4× the chunk's median gap), with at least 3 gaps | Capped to max(3× median, 0.6 s) |
| Trailing | More than 2.0 s after the last word | 0.8 s kept |
| Seam between pieces | Gap > 1.0 s | Severe/moderate caps |

- Every cut is shrunk to the longest contiguous silent run (frames below 15% of the clip's peak
  frame energy) or dropped entirely (`:833-924`).
- Noise bursts: frames more than 50× the median of the surrounding ±0.4 s, excised only if no word
  overlaps them (`:1153-1245`).
- A piece counts as **derailed** if any of these hold (`:425-569`): no words were heard; any gap is
  over 2.0 s; 3 or more consecutive words were inserted; word overlap is below 0.5; length ratio is
  below 0.5 (0.85 after an excision) while overlap is below 1.0.

### 2b. Named filters
Source: `tts_service._VOICE_FILTERS` (`:1590-1766`); UI list in `fe/components/FilterPicker.tsx:5-31`.

Notation: `PS(x)` = `asetrate=24000*x,aresample=24000,atempo=1/x`. `EQ(f,w,g)` =
`equalizer=f=f:width_type=o:width=w:g=g`.

| Name | Chain |
|---|---|
| deep | PS(0.88), volume=-4dB, bass=g=4:f=110:width_type=o:width=1.5, EQ(3000,2,-2) |
| bright | PS(1.12), volume=-4dB, treble=g=3:f=6000, EQ(2500,2,2) |
| husky | PS(0.97), volume=-2dB, EQ(2000,1.5,-3), highpass=f=120, aecho=0.5:0.5:28:0.06 |
| youthful | PS(1.03), volume=-3dB, EQ(2000,1.5,3), highpass=f=100, treble=g=1.5:f=8000 |
| warm | PS(0.95), volume=-3dB, bass=g=2.5:f=200:width_type=o:width=1.2, treble=g=-2.5:f=7000 |
| silvery | PS(1.05), volume=-3dB, treble=g=3:f=7000, bass=g=-2.5:f=200:width_type=o:width=1.2 |
| crisp | PS(1.03), volume=-3dB, EQ(3500,1.5,2.5), treble=g=1.5:f=8500 |
| smoky | PS(0.93), volume=-3dB, EQ(2500,1.5,-2.5), aecho=0.6:0.4:30:0.05 |
| airy | PS(1.07), volume=-3dB, treble=g=2.5:f=6500, highpass=f=150, aecho=0.4:0.3:45:0.08 |
| smoky_dry | PS(0.944), volume=-2.4dB, EQ(2500,1.5,-2.0) |
| ethereal | PS(1.05), volume=-5dB, aecho=0.8:0.6:80:0.25, aphaser=in_gain=0.4:out_gain=0.74:delay=3:decay=0.4:speed=0.5:type=t |
| telephone | highpass=f=400, lowpass=f=2800, volume=-2dB, EQ(1800,1,4) |
| robot | PS(0.97), volume=-4dB, tremolo=f=35:d=0.7, EQ(1200,1,5), highpass=f=200 |
| cave | aecho=0.8:0.7:250\|500:0.4\|0.25, lowpass=f=5000, volume=-3dB |
| megaphone | highpass=f=500, lowpass=f=3000, acompressor=threshold=-20dB:ratio=6:attack=5:release=50:makeup=2dB, EQ(1800,1,3), volume=-4dB |
| chipmunk | PS(1.35), volume=-4dB, treble=g=2:f=6000 |
| titan | PS(0.80), volume=-6dB, bass=g=6:f=90:width_type=o:width=1.5, aecho=0.6:0.5:40:0.15 |
| underwater | lowpass=f=900, tremolo=f=2.5:d=0.3, volume=-2dB, EQ(350,1.2,3) |
| shortwave | highpass=f=600, lowpass=f=2600, EQ(1500,1,-3), aecho=0.5:0.4:28:0.07, volume=-2dB |
| glitch | acrusher=bits=8:mode=log:aa=1, EQ(2000,1.5,2), volume=-3dB |
| drone | tremolo=f=1.5:d=0.4, EQ(1200,1.5,-2), volume=-3dB |
| calm | PS(0.96), volume=-2dB, treble=g=-2:f=6000, EQ(2500,1.5,-1.5) |
| soothing | PS(0.94), volume=-2.5dB, bass=g=1.5:f=200:width_type=o:width=1.2, treble=g=-2.5:f=6500, aecho=0.5:0.3:30:0.08 |
| bedtime | PS(0.95), treble=g=-3:f=7000, EQ(3000,1.5,-2) |

### 2c. Speed and tempo elsewhere
- **Google voices:** native `speakingRate` = profile rate × requested speed, clamped to 0.25–4
  (`soundbooth_engine.py:1421-1430`). The rest of the chain then runs with speed 1.0.
- **Kokoro:** `asetrate=sr*speed` is applied, so speed **changes pitch**
  (`tts_service.py:2256-2266`).
- **Browser playback speed:** `playbackRate` (`ChaptersTab.tsx:111-126`).
- **`pace` setting:** an Orpheus leftover; it does nothing for Chatterbox.
- **Speed options offered:** Podcasts page 0.75, 0.8, 0.85, 0.87, 0.88, 0.9, 0.925, 0.95, 1.0,
  1.05, 1.1, 1.25 (`podcasts/page.tsx:143`); My Shows 0.8 to 1.2 in 0.05 steps
  (`podcast-shows/page.tsx:69`).

### 2d. Loudness targets

| Stage | Target |
|---|---|
| Every TTS piece | Two-pass −16 LUFS, −1.5 dBTP, LRA 11, linear |
| Mixer assets | pydub RMS normalised to −14 dBFS before layer offsets (`audio_mixer.py:116,1151`) |
| Podcast master | pydub peak-normalise with 3 dB headroom, then −1.84 dB, then two-pass −14 LUFS / −1.5 dBTP / LRA 11, re-encoded libmp3lame 192k. Verified to ±1 LU with true peak ≤ −1.0 (`podcasts.py:4102-4243`; `loudness.py`) |
| ACX | −20 LUFS, true peak −3.5, LRA 7, then `alimiter` at −3.5 dB |
| Soundbooth clips | Peak 0.7 (about −3.1 dBFS) |

### 2e. ACX check
`acx_audio.measure`/`verdict` (`:83-142`) runs one `astats=measure_perchannel=none` pass and parses
stderr:
- **RMS:** `RMS level dB` must be between −23 and −18.
- **Peak:** `Peak level dB` (sample peak) must be at most −3.
- **Noise floor:** `Noise floor dB` must be at most −60. A missing value (digital silence) counts as
  a pass.

The ACX room-tone rule (0.5–1 s at head and tail) is deliberately not applied (`:14-18`). The result
is shown as `AcxBadge` (`NarrationTab.tsx:66-96`).

### 2f. ACX fix
Source: `acx_audio._run_chain` (`:167-255`) and `process` (`:258-302`).
1. `atrim=start=0.1:end=dur-0.1`, then `asetpts=PTS-STARTPTS`.
2. `highpass=f=80`.
3. `afftdn=nr={12|20|28}:nf=-45:tn=1`.
4. `acompressor=threshold=-18dB:ratio=2.5:attack=5:release=120:makeup=1`.
5. Two-pass `loudnorm=I=-20:TP=-3.5:LRA=7`.
6. `alimiter=limit=-3.5dB:level=disabled`.
7. Encode with `-ac 1 -ar SR -b:a BR`.

The denoiser strength (`nr`) is escalated only while the noise floor still fails, and the first
passing result is kept. If nothing passes, the attempt with the lowest floor is returned along with
a report saying it still fails. Human takes are written at 24 kHz/128k with denoise on
(`chapter_narration.py:926`). The assembled chapter is written at 44.1 kHz/192k with denoise off
(`:1309`).

### 2g. Export formats

| Artifact | Format |
|---|---|
| Pieces | MP3, 24 kHz mono, VBR q2 |
| Chunks and stitches | ffmpeg concat filter with `aformat=sample_rates=24000:channel_layouts=mono`, MP3 128k CBR (`podcast_narrator.py:51-101, 2146-2152`) |
| Cinematic and produce masters | pydub MP3 192k |
| Ambient mixes and trims | MP3 128k |
| Audiobook chapter | MP3 44.1 kHz mono 192k |
| Clips and composite | 24 kHz mono WAV |
| Looped underscore | 44.1 kHz stereo (`loop_and_level.py`) |

There is no M4B export, no chapter markers and no ID3 writing anywhere (the "M4b" grep hits are a
prose-pipeline stage).

### 2h. Mixing and assembly
**Cinematic mix** (`mix_cinematic_audio`, `audio_mixer.py:1387-1979`, pydub). There is **no ducking
or sidechain anywhere**; every layer sits at a fixed offset. Volume percentages convert as
`20·log10(pct/100)`, and 0% becomes −100 dB (`:91-98`).

| Layer | Base level | House default % | Effective |
|---|---|---|---|
| Music | −28 dB | 80% | about −29.9 dB |
| Ambience (primary / secondary / tertiary) | −22.78 dB, then a further −4 / −7 | 50% | about −28.8 / −32.8 / −35.8 dB |
| SFX | −24.62 dB | 70% | about −27.7 dB |
| Intro/outro stings | −8 dB, not normalised | – | – |
| Segment SFX | −12 dB | – | – |

- **Music:** mood is smoothed so a change must hold at least 20 s; one track per mood, continuing
  from where it left off; 1.2 s crossfade at loop joins; 2 s crossfade (at most a quarter of the
  segment) at mood changes.
- **Ambience:** one buffer per run of identical values; starts from the middle of the file; 200 ms
  fade on the first run, 2 s fades inside.
- **SFX:** capped at 5 s; fade in at most 150 ms, fade out at most 400 ms; placed at the trigger
  point + 700 ms; skipped if it would run past the end of the audio.
- **Whole episode:** beds fade in over 2.5 s and out over 4 s, stretched to cover any padding;
  stings are concatenated, and padding is added last; narration itself is never re-levelled.

**Asset resolution order:** exact slug match in the library → fuzzy word match (Jaccard ≥ 0.35) in
the same folder, then in sibling folders → AudioGen (`POST {prompt, duration_s}` returns WAV; 30 s
for ambience, 5 s for SFX; 360 s timeout, 3 tries) → static library.

**Music resolution order:** the show's uploaded track, if underscore is enabled → MusicGen,
3 variants per (show, mood) (`audio/music_generator.py`; 30 s piece, 1800 s timeout) → library.

**Room-tone pass** (`segment_ambient_mixer.py`, legacy SOF show type only): a library clip from the
room_tone, fluorescent or office folders, or an AudioGen clip from "quiet interior room tone, deep
low ventilation hum, no voices, no music"; sits at −22.78 dB, fades over min(2 s, duration/4),
exported at 128k.

**Episode assembly** (`routers/podcasts.py:3627-4344`):
1. Segment order is cold_open, (intro sting), keeper_open, myth_recap, intro, story_a, transition,
   story_b, outro, reveal, (outro sting), sign_off.
2. Segments are separated by 500 ms of silence, plus optional per-segment before/after SFX.
3. Config-driven shows put the stings at the very start and very end of the episode.
4. The underscore sits at −19.42 dB plus the show's %: silent until story_a begins, then an 8 s fade
   in; an 8 s fade out ending where the outro ends, silent after.
5. Then the master loudness pass (2d).
6. A cue sheet is produced for the video Director.

## 3. Recording and uploads

| Path | Capture | Processing | Stored |
|---|---|---|---|
| Soundbooth clip: record, upload or Chatterbox-generated | MediaRecorder WebM (named `recording.wav`, `api.ts:3497-3502`) or any file; no size limit | `process_clip` (below) | `audio` bucket `soundbooth/{voice}/{ms}.wav`; composite in `tools/chatterbox_server/voices/{voice_id}.wav` |
| Book chapter takes, per chunk or per piece | `useRecorder` sends `take.webm` (`NarrationTab.tsx:222-267`), or upload; 25 MB cap | ACX chain (2f), then re-stitched; NQ score cleared | Chapter object, with `take_source` and `acx` fields |
| Podcast segment or story audio | Upload | **None**: stored raw as `.mp3`, duration estimated at 128 kbps (`podcasts.py:1524-1608`) | `podcast/{pair}/...` |
| Show stings, segment SFX, underscore | Upload, or MusicGen sting | Segment SFX can be trimmed to a stored start/end range (`podcast_shows.py:790-816`) | `u/{uid}/show_assets/{show}/...` |

**Clip quality gate** (`soundbooth_clips.py:114-202`): load at 24 kHz mono → trim 0.2 s off each
edge → remove a trailing click (an event no longer than 50 ms, preceded by at least 80 ms of quiet,
in the last 1.5 s) → reject if shorter than 3 s, peak above −1 dBFS, or estimated SNR (90th-percentile
frame RMS over 10th-percentile) below 20 dB → truncate to 30 s with a warning →
`librosa.effects.trim(top_db=40)` with 0.15 s padding kept on each side → peak-normalise to 0.7.
Quality labels shown: EXCELLENT at SNR ≥ 35, GOOD at ≥ 25, otherwise ACCEPTABLE.

**RVC.** Abandoned before anything was built; ffmpeg filter presets shipped instead
(`tools/rvc_server/PLAN.md:9-20, 82-91`). The `_filter_proto` folder holds scratch A/B renders; its
"alien" and "archival" presets never shipped.

**Enhancement.** The only enhancement passes are `afftdn` (human takes only), the click trims, the
breath gate, and dead-air/noise-burst excision. There is no machine-learning denoiser or enhancer.

## 4. Podcast and show audio production

**Script format.**
- Speaker labels `NAME:`: legacy ALL CAPS, or any known cast name in any case. An optional
  `(delivery note)` may sit before the colon. `NARRATOR:` must be written literally.
- Insets are written `[CONFESSIONAL — NAME]`.
- Chunk dividers are lines containing `---`. Chunks are at most 2500 characters, and anything under
  300 is merged into the shorter neighbour (`podcast_narrator.py:2173-2320`).
- `[SCENE:…]`, `[BEAT:…]` and stage directions like `[PAUSE]` are stripped before synthesis
  (`scene_directions.py:54-117`).
- Inline `[START voice FILTER pace]…[END]` tags are now stripped and the text is narrated in one
  voice (`podcast_narrator.py:900-908`).

**Casting** (`multi_voice_narration.py`). Multi-voice mode needs
`show_config.characters.multi_voice` and `dialogue_format="speaker_labels"`, plus at least 2
recognised speakers in the text. Voices are resolved in this order: `episode_characters[].voice_id`;
`characters.cast[].tts_voice_id`, checked to still exist; otherwise the narrator voice. Each span is
synthesised separately with its label removed. The spans are concatenated with no gap between
speakers. Saving a show config auto-creates an empty "Name (Show)" voice profile for each cast
member (`podcast_shows.py:1485-1547`).

**Intros, outros and stings.** Uploaded, or generated by MusicGen as a 10 s clip from a prompt
suggested by the show's tone and aesthetic (`podcast_shows.py:853-990`). Sting settings
(`audio_mixer.py:1278-1285`): use the first 30 s of intro, intro fade-in 0.25 s and fade-out 4 s;
skip the first 26.5 s of the outro, fade in 3 s, fade out 6 s. Also per-segment before/after SFX;
segment padding; a custom underscore track looped with 10 s triangular crossfades
(`loop_and_level.py`).

**Stages that are LLM content generation** (likely not worth porting): `podcast_show_generator`,
`show_architect` (cast, ambience_stacks, music_moods, classifier_prompt), `episode_*` briefs and
scripts (including per-episode voice picks), SOF/mythology research, the narrative gate, YouTube
metadata, sting-prompt suggestion (template only, no LLM), and series plans.

**LLM used inside audio production:** `audio_scene_classifier` (Haiku, `temperature=0`,
`max_tokens` 8192) and `soundbooth_tags`. Everything else is pure audio.

## 5. Dependencies
- **Binaries:** ffmpeg and ffprobe; no sox. Path resolution is `_ffmpeg_path()`
  (`video_generator.py:191-215`): pydub's converter → PATH → WinGet Links → conda `Library/bin` →
  next to the Python executable. `loudness.py` and `loop_and_level.py` call a bare
  `ffmpeg`/`ffprobe` instead.
- **ffmpeg filters relied on:** asetrate, aresample, atempo, agate, equalizer, bass, treble,
  highpass, lowpass, volume, aecho, aphaser, tremolo, acompressor, acrusher, loudnorm
  (`print_format=json`, `measured_*`, `linear`), astats, afftdn, alimiter, atrim, asetpts, aformat,
  the concat filter, acrossfade, afade.
- **Encoder:** libmp3lame, with `-q:a` and `-b:a`.
- **Python:** pydub 0.25.1; librosa ≥0.10 (trim, rms, pyin); soundfile, numpy, scipy (medfilt);
  httpx and requests; faster-whisper; lameenc (silence generation only); difflib.
- **Not used anywhere:** pyloudnorm, pedalboard, noisereduce, rubberband, demucs, mutagen.
- **JavaScript:** no audio libraries. Just native `<audio>`, MediaRecorder and a Web Audio
  AnalyserNode (fftSize 256) for the level meter.
- **Setting names:** `CHATTERBOX_LOCAL_URL(S)`, `AUDIOGEN_URL(S)`, `MUSICGEN_URL`,
  `GOOGLE_TTS_API_KEY`, `KOKORO_URL`, `AZURE_TTS_KEY`/`AZURE_TTS_REGION`.

## 6. Persistence, coupling and port verdicts

**Database tables and columns**
- `voice_profiles` and `voice_clips`: migrations 130, 135, 162–166, 169, 299, 316.
- `podcast_shows`: `narrator_voice_id`, `default_pace`, `default_speed` (170); `segment_padding`
  (180); `show_config.music.*`; `show_config.cinematic.*` (volume %, `segment_sfx_ranges`,
  `forbidden_sounds`, `sfx_density`, `use_custom_ambience`); `show_config.narration.default_voice_filter`;
  `show_config.characters.*`.
- `podcast_pairs`: `segment_audio_chunks` (113), `segment_ambient_mixes` (105), `sting_settings`
  (090); `combined_audio_*` (081, 138), `audio_cue_sheet` (188); `episode_characters`.
- `podcast_episodes`: `story_audio_chunks` (102), `story_cinematic_*` (082, 178).
- Book chapters: `chapter_audio.cinematic_chunks` (104), `cinematic_audio` (071), chapter narration
  chunks (259).
- `feature_flags` (043).

**Storage.** `audio` bucket: `soundbooth/`, `podcast/`, `produced_podcasts/`,
`defaults/sof_segment_sfx/`, `u/{uid}/audio_library/{kind}/{type}/`, `u/{uid}/show_assets/{show}/`.
Local files: `tools/chatterbox_server/voices/` (the composite references), `backend/produced_episodes/`,
`%TEMP%/chapterstream_*` scratch folders, and `cache/music/index.json` relative to the working
directory (`music_generator.py:20`).

**Coupling to strip.**
- **Supabase:** `database.supabase`, `db_retry`, `media_storage` (`put`, `put_versioned`,
  `sign_media`, `owner_id`, `u/{uid}` paths).
- **Auth:** `get_current_user_id`, `require_own_row`, `_assert_owner`.
- **LLM router:** `RoutedAnthropic`, `record_usage`.
- **Usage tracking:** `ctx_user_id` contextvars, `check_spend_budget`, `require_gpu_access`.
- **Feature flags:** read from the database on every call; three lookups per piece.
- **Hard-coded IDs:** a voice UUID for "The Curator" used by word preview (`routers/audio.py:552`);
  `DEFAULT_PODCAST_VOICE="orp_tara"`, a dead Orpheus ID (`podcast_narrator.py:421`;
  `batch_producer.py:1134`); a legacy media-owner constant in `media_storage`.
- **Show-type special cases:** SOF and Myth of Me are hard-coded in segment orders,
  `music_prompts.py` and classifier prompts.

**Port verdicts**

| Module | LOC | Verdict | Reason |
|---|---|---|---|
| `soundbooth_engine.py` | 2056 | Adapt | Core value. Turn the flags into config; it needs Whisper and alignment from the NQ port |
| `soundbooth_clips.py` | 290 | Copy | Pure librosa and numpy |
| `soundbooth_script.py` | 90 | Copy | Static data |
| `soundbooth_profiles.py` | 547 | Rewrite | Supabase CRUD. Keep the composite and primary rules |
| `soundbooth_tags.py` | 80 | Skip or adapt | Optional LLM call |
| `routers/soundbooth.py` | 498 | Adapt | Endpoints map cleanly once auth is removed |
| `soundbooth/page.tsx` | 1281 | Adapt | Logic reusable; restyle |
| `tts_service` filters and two-pass loudnorm | ~255 (`:1581-1842`) | Copy | Pure ffmpeg strings |
| `acx_audio.py` | 302 | Copy | Self-contained |
| `loudness.py` | 151 | Copy | Fix the bare ffmpeg call; pin `-ar` |
| `audio_mixer.py` | 1979 | Adapt | Keep pydub mixing, selector and smoothing; put the library on local disk |
| `segment_ambient_mixer.py` | 349 | Rewrite small | SOF-specific; the room-tone logic is about 60 lines |
| `audio_library.py` | 293 | Rewrite | Local folders; keep the slug/fuzzy-match algorithm |
| `show_assets.py` | 266 | Rewrite | Becomes trivial on local disk |
| `media_storage.py` | 852 | Skip | Supabase signing |
| `audio_scene_classifier.py` | 778 | Adapt | Prompts, trigger-phrase locating and word realignment are valuable; fix the ban bug (§7) |
| `sfx_banlist.py` | 140 | Copy | Pure |
| `podcast_cinematic.py` | 763 | Adapt | Database orchestration; keep the padding, race-guard and bed-preview patterns |
| `podcast_narrator.py` | 2851 | Mostly skip | Copy `_concat_mp3_bytes`, chunking and the pronunciation regex; the rest is database glue and Orpheus remnants |
| `multi_voice_narration.py` | 294 | Copy | Pure apart from one database read |
| `scene_directions.py` | 117 | Copy | Pure |
| `audio_duration.py` / `cinematic_defaults.py` | 140 / 58 | Copy | Pure |
| `audio/loop_and_level.py` | 99 | Copy | Fix the bare ffmpeg/ffprobe calls |
| `audio/music_generator.py` | 126 | Adapt | HTTP client for the MusicGen app |
| `audio/music_prompts.py` | 175 | Skip | Show-specific, or keep as presets |
| `audio/mix_assembler.py`, `audio/sof_reveal.py` | 55 / 28 | Skip | Dead code |
| `routers/podcasts.py` produce section | ~720 of 4888 | Rewrite | Becomes the VoxPop master/assemble module |
| `routers/podcast_shows.py` audio endpoints | ~450 of 1780 | Rewrite | Stings, SFX trim range and music on local storage |
| `routers/batch_producer.py` | 1449 | Adapt ~330 | Narration and mix runners for the queue |
| `routers/audio_design.py` | 425 | Adapt | Asset-preview and sound-preview endpoints |
| `chapter_narration` manual takes and assemble | ~200 | Adapt | Human takes plus ACX |
| `podcast_show_generator.py`, `episode_*.py`, `book_record.py` | 160 / 4539 / 476 | Skip | LLM content, or not audio |
| `FilterPicker.tsx`; NarrationTab `useRecorder` and `AcxBadge` | 95 / ~80 | Copy | Small and self-contained |
| `podcasts/page.tsx` | 9036 | Mine | `PodcastPlayerMini` with Cut (`:72-139`), `SegmentCard` classification editor (`:2979-3148`), sting settings (`:3303`) |
| `podcast-shows/page.tsx` | 2786 | Mine | `BlobPlayButton` and `SegmentSfxSlot` (`:378-557`), volume and padding controls |
| `tools/rvc_server` | – | Skip | Vestigial |

## 7. Hard-won lessons

**Splicing and dead air**
- "silenceremove … a 2-minute passage collapsed to ~15s of cuts. Do not re-add without that
  verification" (`soundbooth_engine.py:323-330`).
- Dead air is "the PREDOMINANT Chatterbox failure mode (a 9s and a separate 30s…)". The retry and
  excision thresholds must be equal: when they were 2.0/2.5, a 2.4 s pause burned all 3 retries and
  shipped anyway (`:373-394`).
- The excision threshold went 1.5 → 2.5 → 2.0; at 1.5 it was "over zealous" (`:572-585`). The
  padding went 0.25 → … → 1.2 → 0.8 (`:587-600`).
- Moderate-tier cap: 0.7 s was "too tight … words sounding cut off", so it is now 1.0 s
  (`:635-640`).
- A contextual outlier example: a 1.12 s gap among 0.18–0.36 s neighbours (`:657-702`).
- Whisper mistimes number words by up to 0.83 s ("1989"), so digit tokens get a 1.2 s trust cap
  (`:744-762`).
- An excision once deleted "eight" from "nineteen sixty eight". Cuts must sit in the longest
  contiguous silent run, measured against the clip's peak, not its RMS (`:843-924`).
- A hard splice clicks; use 10 ms fades on both sides of every cut (`:1077-1086`).
- Re-map word timestamps after a splice instead of re-running Whisper (saves about 6 s per chunk)
  (`:1144-1147`).
- A 1.74 s pause at a seam between pieces shipped untouched; hence the seam pass (`:1749-1752`).

**Derailment detection**
- Whisper words carry a leading space. Joining them padded the transcript, so a take whose true
  ratio was 0.84 measured 0.99 and "shipped truncated" (`:486-496`).
- "Thank you for watching this podcast." was hallucinated onto a take; hence the check for 3+
  inserted words (`:530-547`).
- Numbers shrink the transcript ("four dash ten ninety-two" → "4 -1092"), so the length ratio is
  skipped when overlap is 1.0 (`:553-564`).
- A missing final sentence passed at a ratio of 0.66, so the threshold tightens to 0.85 after an
  excision (`:457-470`).
- `profile.get(X) or default` silently sent cfg_weight 0 as 0.35 (`:1511-1518`).
- A seed must vary per retry, or the retry repeats the same derailment (`:1523-1528`).

**Chunk size and speed**
- Chatterbox runs at RTF 0.86–0.97 at 59 characters versus 0.65–0.72 at 225–236. A 289-character
  chunk produced a 15–20 s dead-air gap, which is why the size is 350 (`:1874-1891`).
- Google pieces: a 4,467-character request sounded robotic and about 490 sounded organic. The code
  says 550, while the comments say 600 and 1,200 (`:1326-1341, 1363`).
- Merging paragraphs for prose turned 44 pieces into 27 (`:1353-1361`).
- The tail-anchor phrase "Pineapple Bicycle…" did not fix early stops, so it is off by default
  (`:1488-1494`).
- Context variables do not cross into ThreadPoolExecutor workers, so the usage meter "would have
  recorded NOTHING" (`:2003-2017`).

**Filters and levels**
- rubberband gave an "audible wobble/warble"; asetrate+atempo is clean; cut volume before any EQ
  boost (`tts_service.py:1583-1588`; `PLAN.md:31-37`).
- An aecho delay of 8–18 ms causes comb-filter buzz ("~83Hz-spaced notches" at 12 ms); delays were
  moved to 28–30 ms (`tts_service.py:1602-1606, 1666-1672, 1725-1727`).
- `vibrato` "reliably crashes libmp3lame's psymodel (Assertion failed: el >= 0)"
  (`:1719-1720`; `proto3_filters.py:50-53`).
- Megaphone was netting +7 dB of gain, causing clipping (`:1695-1699`). Bass and echo on bedtime
  caused "vibration" on small speakers (`:1757-1761`).
- Single-pass loudnorm falls into "dynamic" mode and pumps, worst on smoky_dry; two-pass is linear
  (`:1777-1789`; `soundbooth_engine.py:349-358`).
- A lone short chunk "measures integrated loudness unreliably", so it is merged into the previous
  chunk (`tts_service.py:1107-1112`).

**ACX and recordings**
- Levelling alone took the noise floor from −66 to −54 dB; levelling with denoise reached −64 dB
  (`chapter_narration.py:918-924`).
- MP3 overshoot: a take limited to −3.0 measured −2.9, so the target is −3.5 (`acx_audio.py:43-46`).
- Anchoring the astats regex to the line start returned `None` for every metric, because each line
  has a "[Parsed_astats_0…]" prefix (`:97-99`).
- Trim before denoising, or the denoiser learns the mouse click as noise (`:203-205`).
- Don't denoise the assembled chapter, which would thin the voice twice
  (`chapter_narration.py:1302-1305`).
- Clip trimming at a low `top_db` cut mid-word. The comment still says 25 while the code uses 40
  (`soundbooth_clips.py:170-185`).
- A Supabase read-after-write 404 made `add_clip` look like it failed
  (`soundbooth_profiles.py:49-57, 386-395`).

**Mixing**
- Ambience was "far too quiet to hear", so it was raised 8 dB (`audio_mixer.py:73-78`).
- The music hold was cut from 45 s to 20 s after 63 s of correctly classified narration played
  unchanged music (`:105-112`).
- Ambience smoothing collapsed apartment → street → care home into "apartment" for 89 s, so it was
  removed (`:1483-1499`).
- `overlay` silently truncates; an SFX is now skipped if it would run past the end (`:1841-1859`).
- Duplicate ~6-minute AudioGen jobs for the same clip, hence the per-path lock (`:508-520`). A
  single AudioGen instance is serial, and a deep queue timed out and "silently" left files missing
  (`:1603-1633`).
- AudioGen ambience longer than about 10 s can show an audible seam (`:117-121`).
- Shows with no music prompts never attempted MusicGen (`:970-980, 1006-1012`).
- The master's room-tone mix used to be chosen over the real cinematic mix, which lost 5 music cues
  and 16 SFX (`podcasts.py:3700-3715`).
- Concatenating with the concat demuxer and `-c copy` gave non-monotonic timestamps, so seeking
  broke. Use the concat filter at CBR; `b"".join` of MP3s breaks seeking the same way
  (`podcasts.py:3786-3801`; `podcast_narrator.py:51-66, 2127-2145`).
- Byte-size duration estimates halve VBR pieces (36.96 s was stored as 15.54 s); walk the MP3
  frames instead (`audio_duration.py:1-30`).
- A failed music stage still marked the episode "ready", and `verify_loudness` had no callers until
  later (migration 138; `podcasts.py:4222-4229`).
- The cinematic timeline built from NQ data drifted about 1.7× (88.6 s against 152.3 s), so Whisper
  is re-run on the actual mix (`podcast_cinematic.py:91-111`).
- The classifier's `max_tokens` of 2048 silently dropped the last 12% of a chunk
  (`audio_scene_classifier.py:444-455`). LLM character positions were unreliable (580 against real
  positions 775 and 1798), so it quotes a trigger phrase instead (`:490-496`).
- Breath sounds read as "a stranger standing behind them", so they are banned; banning "groan" would
  have killed an old-hinge SFX (`sfx_banlist.py:6-13, 44-50`).
- Speaker labels in Title Case were spoken aloud, as were leading labels ("Dev. Ash, come here…")
  (`multi_voice_narration.py:61-68, 152-161`).
- GPU memory: Whisper large-v3 takes 4.6 GB, and the full set came to 31.8 GB on a 32 GB card.
  Chatterbox fails with "CUDA error: unknown error", so Whisper is released before the mix stage
  (`batch_producer.py:466-479`).
- The storage listing returned 100 entries, hiding folders after the 100th
  (`audio_library.py:100-104`). Long staged paths hit Windows' 260-character limit (`:172-182`).
- A replaced sting kept playing the old staged copy (`show_assets.py:117-126`); responses need
  `Cache-Control: no-store` (`podcast_shows.py:643-646`).

**Open bugs and drift to fix while porting**
- The multi-chunk path of `classify_scenes` never calls `_drop_banned_sfx`; only the single-pass
  path at `:730` does (`:734-778`).
- `delete_show_music` unlinks the staged temporary copy, not the stored file, so the music comes
  back (`podcast_shows.py:1031-1041`).
- `_concat_mp3_bytes` and `_concat_audio_files` ignore ffmpeg's return code
  (`podcast_narrator.py:93`; `podcasts.py:3813`).
- `loudness.py` does not pass `-ar`, and loudnorm resamples internally, so the master's output
  sample rate is unpinned. Unverified; worth checking.
- The filter presets hard-code a 24 kHz input.
- `episode_generic.py:417-422` builds the voice catalogue from Orpheus and Soundbooth entries in the
  static list, which has none.
- Defaults have drifted: cfg is 0.35 in the engine and the guide but 0.6 in the database;
  temperature and repetition penalty fall back to 0.8/1.2 in the engine and UI state while the
  database and UI help text say 0.4/1.4 (`page.tsx:226-227, 658-665`); `outro_offset_s` is 26.5 in
  code, 25 in the database and 26 in the UI.
- `tts_gap_energy_boundary` defaults to off in code but is "live in production"
  (`soundbooth_engine.py:649-651, 1632`).
- The UI shows `silence_injection` and `intensity`, which the backend never produces.
  `docs/cinematic-audio-guide.html` is stale (local asset folders, −18 dB music).
