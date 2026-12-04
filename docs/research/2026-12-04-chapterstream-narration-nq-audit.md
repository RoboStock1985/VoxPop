# ChapterStream / Serially: TTS, narration and NQ audit (for VoxPop)

> Research note, 2026-12-04. A read-only audit of `C:\repos\ChapterStream` made by a Claude Code
> subagent while VoxPop was being planned. Paths are relative to that repo. These are point-in-time
> observations: re-check file:line references before relying on them. Nothing was run, and no
> secret values were read into this note.

## Headlines
- **The only live engine is Chatterbox.** It runs as a 2-instance WSL pool on ports 8772 and 8773,
  and `backend/.env` sets only `CHATTERBOX_LOCAL_URL(S)`. ElevenLabs, Azure, Kokoro and Google code
  paths exist, but none has a key in `.env`; ElevenLabs and Google keys could still exist per user
  in `user_api_keys`. Orpheus was deleted in commit `680e3ae` (2026-09-01); its server code is
  still in git history.
- **NQ scores takes; it does not gate them** ("Calibration tool, not a gate",
  `services/narration_quality.py:4`). Chapters have no NQ-based retry. The only retry is a 3-attempt
  derailment loop, and the **last** attempt ships even when it is worse. Assembly does not check
  scores.
- **Whisper large-v3 runs in the Windows backend on CUDA (via CTranslate2), at the same time as
  Chatterbox runs in WSL.** "CUDA error: unknown error" crashes are recorded.
- **Several start points are dead or unrelated to narration.** `_preprocess_for_tts` has no live
  caller. `book_pronunciation.update_pronunciation_dict` has no caller. `author_voice_sources.py`
  is prose-style research and `voice_sampling.py` is an LLM-prompt helper. `job_store.py` is not
  used by narration, and `dialogue_attribution.py` is used only by analytics. The three guards are
  writer-prompt text used by podcasts only.
- **Chapter "Multi-voice" mode is broken.** The UI lists Soundbooth voices only
  (`frontend/components/story/NarrationTab.tsx:602`), but the backend requires a Kokoro narrator
  (`backend/routers/audio.py:413-415`).
- **There are no unit tests for NQ, chunking or anchors.** The only related test is
  `tests/test_dialogue_attribution.py`.

## 1. Providers

| Engine | Status | How it is called | Voices / params | Native output | Keys and cost | Concurrency |
|---|---|---|---|---|---|---|
| Chatterbox | Live | HTTP `POST {url}/v1/audio/speech` (`services/soundbooth_engine.py:140-212`); server `tools/chatterbox_server/server.py` | Voice = `voices/<voice_profiles.id>.wav`. Params: exaggeration, cfg_weight, temperature, repetition_penalty, min_p, top_p, seed, model (english or multilingual), language_id (`server.py:340-366`) | 24 kHz mono 16-bit WAV, peak-normalised (`server.py:372-390`) | Free; nothing metered | Pool (below) |
| Google Cloud TTS | Live path, as a Soundbooth profile with `provider='google'` | REST `text:synthesize` with the key in the query string (`services/google_tts.py:115-257`) | `voice_profiles.provider_voice_id`, e.g. `en-GB-Chirp3-HD-Achernar`; speakingRate 0.25–4; pitch ±20 (not on Chirp) | MP3; 4,800-char hard limit | `keys.resolve("google_tts")`; usage meter `google_tts_usage` via RPC; free-tier table at `:50-59` | 4 workers (`soundbooth_engine.py:1994`) |
| ElevenLabs | Code live, no key set | `/v1/text-to-speech/{id}`, `eleven_multilingual_v2` (`services/tts_service.py:1296-1340`); Projects API for whole chapters (`:2286-2367`) | 21 stock voices (`:100-142`); stability 0.5, similarity 0.75 | MP3 | `keys.resolve("elevenlabs")`; credit gate `authorise_call` plus `record_external_cost` at $300 per million characters | Sequential |
| Azure | Code live, no key set | SSML POST (`tts_service.py:1369-1389`) | 5 voices | MP3, 24 kHz, 96 kbps, mono | `AZURE_TTS_KEY`; not metered | Sequential |
| Kokoro | Not configured; `pykokoro` not installed | Kokoro-FastAPI or DeepInfra (`tts_service.py:1472-1527`) | 29 voices including blends | MP3 | Only a cost estimate is stored | Sequential |
| Orpheus | Retired | — | WSL `~/orpheus-tts-setup` still holds Q4/Q8/F16 GGUF models, llama.cpp and `orpheus-server-env` | — | — | — |
| Browser "Read Aloud" | TrashFire only, not ChapterStream | `speechSynthesis`, one utterance per piece of up to 180 chars (`trashfire-web/src/components/reader/useReadAloud.ts`, `lib/reader/sentences.ts:105`) | Device voices; default "Google UK English Female" | — | — | — |

**Chatterbox environment (from dist-info).**
- Venv `~/orpheus-tts-setup/chatterbox-env`, Python 3.12.
- chatterbox-tts **0.1.7**, torch **2.12.1+cu130**, torchaudio 2.11.0+cu130, torchvision
  0.27.1+cu130, transformers 5.2.0, diffusers 0.29.0, resemble-perth 1.0.1, s3tokenizer 0.3.0,
  numpy 2.4.4.
- **Pin hazard:** the chatterbox-tts METADATA pins `torch==2.6.0`, `torchaudio==2.6.0` and
  `numpy<2` for Python below 3.14. The working env deliberately breaks those pins, and
  `requirements.txt` is unpinned, so a fresh `pip install -r requirements.txt` will not reproduce it.

**Weights.** HF snapshot `5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18`.
- The English model loads `t3_cfg.safetensors`, `s3gen.safetensors`, `ve.safetensors`,
  `tokenizer.json` and `conds.pt`.
- The cache also holds `t3_mtl23ls_v2.safetensors`, `s3gen.pt` and `ve.pt` (6.5 GB in total). The
  multilingual model is loaded lazily on first use (`server.py:307-335`).

**Server patches applied at load.**
- The watermarker is moved to CUDA (`server.py:100-112`).
- Unused attention output is switched off, about 12% faster (`:114-136`).
- T3 `max_new_tokens` is capped at 8× the text-token count, with a floor of 200 (`:138-201`).
- A repetition watcher logs but never acts (`:203-274`).
- A `cfg_weight=0` crash workaround (`:413-426`).
- Voice conditioning is cached per voice (`:445-454`).

**Voices.** There are 25 WAVs in `tools/chatterbox_server/voices/`, about 1.44 MB each: a 30 s,
24 kHz mono composite. Each filename is a Supabase `voice_profiles` UUID. The Windows backend writes
them (`services/soundbooth_clips.py:217-243`: primary clip first, 30 s cap, 0.25 s gaps), and WSL
reads them through `/mnt/c`.

**Pool and load balancing.**
- `_ChatterboxPool` (`soundbooth_engine.py:70-137`) is a FIFO queue of URLs; a caller blocks until
  any instance is free. There are no health checks or weights, and a dead URL stays in rotation.
- `synthesize_long` submits a chunk's pieces to a `ThreadPoolExecutor` sized to the pool
  (`:1994-2026`).
- Each server instance handles one request at a time, because its async route calls a blocking
  `generate` (`server.py:552-576`).
- The backend raises the anyio thread limit to 200 because narration tasks block on the pool
  (`main.py:128-131`).
- Launch: `start-chatterbox.bat` calls `launch_pool.sh`, which starts instances one at a time,
  health-checks each, and traps INT/TERM/HUP/EXIT.

**Whisper stack (Windows `Serially` env).** Python 3.13, torch **2.12.1+cpu**, faster-whisper
1.2.1, ctranslate2 4.8.0, nvidia-cublas-cu12 12.9.2.10 and nvidia-cudnn-cu12 9.24.0.43.

## 2. Narration pipeline (`backend/services/chapter_narration.py`)

**Input.** Narration reads `chapters.content`, which is either generated or imported. Import goes
through `document_text.py:26` (docx, doc, pdf, txt, md, rtf, odt) and `book_import/parse.py`
(deterministic chapter splitting, no model calls).

**Building the chunks** happens the first time the Narration tab opens: `build_chunks` →
`derive_chunk_texts` (`:224-254`), under a per-chapter lock.
1. `strip_scene_directions` removes `[SCENE:]`, `[BEAT:]` and short bracketed stage directions
   (`scene_directions.py:54-70`).
2. `prepare_tts_script` (`tts_script_prep.py:162-280`):
   - `_expand_acronyms` turns unknown 2–4-letter capitals into `A.B.C.`, but protects dictionary
     keys, character names and runs of capitals.
   - One Haiku call per 18k characters fixes heteronyms (read, lead, wound, tear, bow, row, minute,
     bass), turns spelled-out years into digits, and respells 10 place names.
   - The pronunciation dictionary is deliberately **not** applied at this stage.
3. `preprocess_text` (`tts_service.py:814-954`):
   - dates become ordinals ("the 6th of May"), and clock times are normalised;
   - markdown is stripped and Dr/Mr/Mrs/St are expanded;
   - em dashes become commas unless the flag `tts_keep_em_dashes` is on (it was seeded off);
   - `/` becomes ` - ` and hyphens inside words become spaces;
   - numerals become words ("nineteen sixty-eight"), but ordinals stay as digits.
4. `chunk_text(4500)` splits the result into chunks, stored as text in `chapters.narration_chunks`.

**Pieces** are derived up front by the same call the synthesiser uses (`:257-328`),
`split_for_synthesis` (`soundbooth_engine.py:1324-1368`). The size limit is 350 characters for
Chatterbox and 550 for Google. `merge_paragraphs=prose`, so for chapters paragraphs may share a
piece. The piece index is the key that retries and NQ takes are filed under.

**Segmentation limits.**
- A chunk is at most 4,500 characters, which leaves headroom under Google's 4,800 limit.
- `MIN_CHUNK_CHARS=50` controls tail-folding (`tts_service.py:1017, 1083-1177`).
- Sentence splitting is quote-safe for both curly and straight quotes. The rule that a quote must
  start a new chunk applies only to scripts, not chapters.
- A piece edit is capped at 700 characters (`:1165`).

**Generation loop (`narrate_chunk`, `:594-736`).**
1. `_pron_applied` applies the dictionary with a deterministic regex (`:389-416`).
2. `podcast_narrator._synthesize` (`:714-894`) strips scene directions, runs `preprocess_text`
   again, and draws a random seed.
3. `synthesize_long` runs `_synthesize_chatterbox_piece` for each piece
   (`soundbooth_engine.py:1464-1727`), with up to 3 attempts. Each attempt does the HTTP synthesis
   call (3 transport retries, 5 s apart), Whisper transcription, dead-air excision, the derailment
   check and noise-burst excision. The seed is the base seed plus the attempt number.
4. Each piece goes through `wav_to_mp3` (`:271-368`): pitch shift, then `atempo` for speed, then a
   noise gate (`agate`); one or more of 25 voice-filter presets (`tts_service.py:1590-1766`);
   de-esser EQ at 8 kHz, −4 dB; two-pass loudnorm at −16 LUFS, true peak −1.5, LRA 11
   (`tts_service.py:1769-1842`); output is 24 kHz mono VBR MP3.
5. Pieces are stitched with seam excision (`:1800-1856`).
6. `_persist_pieces` (`podcast_narrator.py:220-297`) uploads each piece, checks its pitch and stores
   its NQ rows.
7. The chunk's NQ score is its worst piece (`chapter_narration.py:645-669`).

**Multi-voice.**
- Chapters only have the legacy Kokoro path (`tts_multispeaker.py`): Haiku tags speakers and adds
  CAPS emphasis, the whole chapter is rendered in one pass, and there is no NQ. It is currently
  unreachable (see Headlines).
- Podcasts use `multi_voice_narration.py`: speaker labels are parsed by regex, each cast member's
  voice is resolved, and each span goes through `_synthesize`.
- `dialogue_attribution.py` attributes dialogue deterministically (tagged, alternating or unknown),
  but narration does not use it.

**Pronunciation.**
- Books use `stories.pronunciation_dict`, edited by hand. The "rebuild" endpoint is a no-op
  (`routers/stories.py:3869-3874`).
- Keys with punctuation are matched flexibly by regex (`podcast_narrator.py:431-456`).
- `/audio/word-preview` speaks a carrier sentence in "The Curator" voice
  (`routers/audio.py:549-570`).

**Voice notes and instructions.**
- `tts_voice_notes.py` uses Haiku to write `characters.voice_profile.narration_notes`. They are
  display-only; Chatterbox has no instruction input.
- `pace`, `narrator_style` and `tone` are accepted but ignored on the Chatterbox path.
- The book's narrator voice and filters are stored in `stories.tts_voice_config.narration`.

**Assembly (`assemble`, `:1269-1384`).**
1. Refuses if any chunk has no audio.
2. Concatenates chunks with the ffmpeg concat **filter** (24 kHz mono, CBR 128k). There is no
   crossfade, no inserted silence and no chapter-title intro.
3. Runs `acx_audio.process` (44.1 kHz, 192 kbps, −20 LUFS, true peak −3.5, no denoise).
4. Writes a `chapter_audio` row with `provider='chunked'`.
5. Calls `publication.register_audio`, which stores a hash of the chapter text the audio was made
   from.
6. Calls `rebuild_anchors`.

The legacy one-button path `generate_chapter_audio` (`tts_service.py:2385-2661`) still exists; it
adds a "Chapter N. Title" intro and 500 ms of silence.

**Timing map (`narration_anchors.py`).** Every layer stores `[{"w": word index, "t": seconds}]`,
with a point every 4 words plus every sentence start, kept strictly increasing.
- **Piece:** indexes the words Whisper heard, in the piece's own time, plus a `heard_words` count.
- **Chunk (`word_anchors`):** indexes script words in chunk time, normalised to the measured chunk
  length (only when the ratio is 0.8–1.25).
- **Chapter (`chapters.narration_anchors`):** at assembly every piece is re-transcribed with the
  tiny model and aligned to the **display** text. It is stored only if the served file's length is
  within 0.9–1.1 of the chunk total (`:1408-1603`).

**Outputs.** Supabase Storage bucket `audio` (private), under `u/{user_id}/chapters/{chapter_id}/`:
`chunk{i}_sub{j}_{ms}.mp3` for pieces; `chunk{i}_{ms}.mp3` for chunks; `full_{voice_id}_{ms}.mp3`
for the assembled chapter; `…_{upload|recording}_{ms}.mp3` for manual takes. `put_versioned` adds a
13-digit millisecond stamp and sweeps older versions (`media_storage.py:764-822`).
`prune_chapter_audio` reconciles stored files against references, with a 5-minute age floor.
Signed URLs last 24 h.

**Job lifecycle.**
- Each chunk or piece runs as a FastAPI `BackgroundTask` behind `require_gpu_access`.
- Status is `none → generating → ready | failed | edited`. It is set before the task is queued and
  patched atomically through the RPC `upsert_chapter_chunk`.
- The UI polls every 4 s (`NarrationTab.tsx:731`). "Narrate remaining" posts every un-narrated
  chunk back-to-back, so they all queue at once (`:745-760`).
- Cancel is an in-process `threading.Event` keyed `chapter:{id}` (`tts_service.py:1539-1578`),
  checked only when a queued task starts. The chunk in flight finishes and is kept.
- There is no percentage progress and no recovery after a restart (`main.py:133-147` cleans up
  other job types only). Resuming means skipping chunks that already have audio.
- Retries: HTTP ×3, derailment ×3, upload ×3 with backoff (`podcast_narrator.py:163-188`).

## 3. NQ

**Whisper.**
- Runs in the **Windows backend** via `transcribe_for_nq` (`narration_quality.py:1836-1944`).
- Model `large-v3`, `cuda`, `float16` (`:1825`). CPU fallback is `medium` int8. A separate `tiny`
  model is used for timings only (`:1653, 1776-1793`).
- Called with `word_timestamps=True`, `condition_on_previous_text=False`, `vad_filter=True` and the
  profile's language (`:1888-1892`). `beam_size` is not set, so faster-whisper's default of 5
  applies.
- One global lock serialises all transcriptions (`:1660-1669`), and the model is released after
  180 s idle (`:1686`).
- After a CUDA failure at runtime it switches to CPU for the rest of the process (`:1906-1928`).

**Do Whisper and TTS share the GPU at the same time? Yes.** Each piece worker calls Chatterbox in
WSL and then Whisper in Windows, so with a 2-instance pool one piece is transcribed while the other
is generated, and "Narrate remaining" runs several chunks at once.

**Are CUDA crashes recorded? Yes.**
- "Chatterbox started failing with 'CUDA error: unknown error' on manual_seed", with the resident
  Whisper model given as part of the cause (`narration_quality.py:1673-1679`).
- The full set of services measured 31.8 GB on a 32 GB card, so batch mode releases Whisper before
  mixing (`routers/batch_producer.py:466-483`).
- `start-chatterbox.bat:9-11` warns that Chatterbox fails partway through a batch.
- LyreBird's notes record the same error with about 18 GB free.

**Derailment gate, run on every attempt** (`_chunk_looks_derailed`, `soundbooth_engine.py:425-569`).
A take counts as derailed if:
- no words were heard;
- any gap between words, or the trailing silence, exceeds 2.0 s (`:394, 475-484`);
- 3 or more inserted words occur in a row;
- fewer than 50% of source words matched;
- or, when match is below 100%, the transcript is under 0.5× the source length (0.85× after a gap
  was cut).

**Dead-air excision, run before that check** (`_find_dead_air_gaps`, `:927-1065`):
- gaps over 2.0 s are cut down to 1.2 s;
- gaps of 1.0–2.0 s are cut down to 1.0 s;
- a gap more than 4× the chunk's median and over 0.6 s is cut to 3× the median;
- trailing silence over 2.0 s keeps 0.8 s;
- every cut is first checked to contain no speech.

After a clean take, noise bursts more than 50× louder than their surroundings are cut out of silence
rather than retried.

**Normalisation and alignment** (`align_words`, `:1947-2029`).
- Words are tokenised Unicode-aware, with internal apostrophes kept.
- `_match_key` maps number words, ordinals and decades to digits, titles to abbreviations
  (doctor → dr), units (millimeter → mm), and about 200 British spellings to American (`:390-582`).
- Alignment uses difflib `SequenceMatcher`. **No WER or CER is computed.**

**False-positive passes.** 14 passes (`apply_variant_passes`, `:2032-2060`) retag known ASR quirks
as `equal_variant`: phrase variants; several words heard as one, and one word heard as several;
"the Second" heard as "II"; compound numbers, numbers written out by Whisper, digit sequences, and
"73%"; spelled-out and alphanumeric codes ("NK-78", "447B"); abbreviations such as O.K.; small words
swallowed into the previous word; names split into two tokens, and names spelled differently but
sounding alike; respellings from the dictionary or the heteronym pass reverting to the original
word.

**Score** (`score_from_word_rows`, `:2169-2248`), 1–10:

| Signal | Threshold | Effect |
|---|---|---|
| Derailed, no speech, or any gap over 2.0 s | `:41, 47` | Score floored to 1 |
| Dragged words (pace below median ÷ 3) / rushed words (above median × 3) | `:31, 38` | Rate × 4.0 each |
| ASR probability below 0.5 | `:30` | Rate × 3.0 |
| Gap over 0.6 s / long gap with no punctuation before it | `:40, 71` | Rate × 2.0 each |
| Each wrong or missing word | minor 0.2, moderate 0.2, severe 0.6; dropped words ×1.5 (`:92-104, 170-221`) | Flat per word |
| Pitch anomaly | `:2165-2166` | −3, but never below 4 |

**Pitch check** (`narration_pitch.py`): pYIN pitch tracking at 16 kHz. A take is flagged when pitch
holds more than +10 semitones above the voice's centre (or the voice's own p95) for at least 0.20 s.
The centre comes from a calibration profile, else from the voice's recent pitch history, else from
the clip's own median. Google voices are skipped.

**Retries and best take.**
- Chapters retry only in the derailment loop, and the last attempt ships.
- Podcasts add the flag `auto_retry_low_score` (seeded off: minimum score 6, 3 attempts, retries
  only the bad pieces, still ships the last attempt) (`podcast_narrator.py:542-566, 1630-1705`).
- Podcasts also have a sentence-split fallback that is kept only if it scores higher. This is the
  only real best-of comparison anywhere.

**What is stored.** Discarded attempts store nothing; the derailment reason only goes to the log.
Each shipped piece gets one `take_id`, with every word row written append-only to
`narration_word_quality` (`:2473-2531`). The piece record carries the score, `take_id`, `derailed`,
the pitch verdict and its anchors.

**Review in the UI.** `NqBadge` shows the score on an 11-colour scale. A "why?" panel calls
`/nq-breakdown`, which runs `explain_score` with the current false-positive passes. Derailed pieces
get a red flag, and each piece has a thumbs up/down (`user_nq_ok`). Each chunk header shows
approved, rejected and unrated counts.

**Guards.** These are prompt text appended to the podcast and SOF writer prompts
(`episode_generic.py:726-753`). They are not runtime checks and are never used for chapters.
- **clause:** keep "that/who/which" and keep prepositions.
- **designation:** avoid invented IDs such as "YSM-2".
- **repetition:** no repeated phrases within 5 sentences, and no dropped "that" that creates a false
  full stop.

The runtime counterpart is NQ's unpunctuated-gap penalty.

## 4. Persistence

Supabase Postgres. Migrations are applied by hand, and the repo has no direct DB connection.

| Table or column | Contents |
|---|---|
| `chapters.narration_chunks` jsonb (259) | Each chunk: text, status, audio_url, duration_s, nq_score, take_id, derailed, voice_id, user_nq_ok, take_source, acx, word_anchors, and `sub_chunks[]` (pieces also carry pitch, anchors and heard_words). Written through the row-locked RPC `upsert_chapter_chunk`. |
| `chapters` narration columns (275, 317) | `narration_anchors`, plus `audio_status`, `audio_path`, `audio_duration_s`, `audio_text_hash`, `audio_voice_ref`, `audio_generated_at`, and a trigger that marks audio stale when the text changes. |
| `chapter_audio` (048, 051, 069, 260) | One row per chapter and voice: provider, status, progress, audio_url, duration, character_count, cost estimate, tts_script. |
| `narration_word_quality` (127 through 184, and 259) | Unique on take_id + word_index. Columns: word_intended, word_heard, match_type, probability, duration_s, pace, start_s, gap_before_s, proper_noun_hint, pron_substitute_of, punctuation_before_hint, chapter_id. |
| `narration_voice_pitch` (298) | Pitch percentiles and a flagged marker, per voice. There is no chapter_id. |
| `voice_profiles` and `voice_clips` (130–169, 299, 316) | Voice parameters, seed, model, language, pitch_shift, pitch_profile, provider, provider_voice_id. |
| `stories.pronunciation_dict`, `stories.tts_voice_config`, `characters.voice_profile.narration_notes` | Dictionary, voice assignments, voice notes. |
| `feature_flags`, `google_tts_usage`, `ai_usage_events`, `user_api_keys` | Flags, meters and encrypted keys. |
| `tts_word_avoidance` (136) | Orphaned: its service file is gone, but `game/chapter_stream_game.py:227` still imports it. |

Files outside the database: the Storage bucket `audio`, the local reference WAVs in
`tools/chatterbox_server/voices`, and the HF model caches in WSL and on Windows.

## 5. Coupling to strip
- **Supabase** is used directly by nearly every module, and storage goes through `media_storage`
  (per-user `u/{uid}/` prefix, signed URLs, version sweeps).
- **Auth:** `get_current_user_id`, `require_chapter`, and `require_gpu_access` (an admin
  allowlist). The `ctx_user_id` context variable must be copied into worker threads
  (`soundbooth_engine.py:2003-2022`).
- **User keys:** `llm/keys.py:295-348` resolves the user's saved key, then `.env`, then the sole
  local account's key, with Fernet encryption and BYOK refusal.
- **LLM router:** calls use Haiku `claude-haiku-4-5-20251001`, which can be re-pointed to GPT,
  Gemini or local Qwen. The chapter path makes one LLM call, `tts_script_prep`, which takes about
  27 s per chapter. Others: `tts_multispeaker`, `tts_voice_notes`, `m_tts_heteronym_fix`,
  `m_tts_pause_insert`, `sof_expand_sentences`, `tts_script_cleaner`, and `pronunciation` (SOF).
- **Usage and billing:** `record_usage`; `record_external_cost` with `authorise_call` (ElevenLabs
  only); the Google usage RPC. Azure and DeepInfra are not metered.
- **Feature flags** are read from the database on every call with no cache, about 10 round trips
  per piece. Seeded values differ from live ones: `tts_gap_energy_boundary` was seeded off but
  `soundbooth_engine.py:648-650` calls it live, and `tts_expand_short_sentences` was seeded on while
  the code defaults it off. VoxPop should hard-code its own values.
- **Book, story and character models:** chapters, stories, character names (used to protect
  acronyms), scene markup, `publication.register_audio`/`bootstrap` (TrashFire), and
  `video_generator._ffmpeg_path`.

## 6. Port verdicts (LOC)

| Module | LOC | Verdict | Reason |
|---|---|---|---|
| narration_quality.py | 2,554 | Copy; swap the DB layer | Pure Python plus faster-whisper |
| narration_anchors.py, audio_duration.py | 309, 140 | Copy as-is | Pure functions |
| soundbooth_engine.py | 2,056 | Adapt | Core Chatterbox piece loop, gap excision and seam stitching |
| chatterbox server.py, download_model.py | 639, 73 | Copy | The load-time patches are valuable |
| launch.sh, launch_pool.sh, setup_env.sh | 72, 145, 34 | Adapt | Paths and ports |
| requirements.txt | 4 | Rewrite with pins | As written it would pull torch 2.6 |
| voices/*.wav (25 files) | — | Copy | Keyed by UUID; export the matching profile parameters too |
| tts_service.py | 2,661 | Adapt (take about 900 lines) | `chunk_text`, `preprocess_text`, number and date handling, filters, loudnorm, cancel registry |
| podcast_narrator.py | 2,851 | Adapt (take about 700 of lines 1–980) | `_synthesize`, `_persist_pieces`, `_concat_mp3_bytes`, `_estimate_duration`, dictionary regex |
| chapter_narration.py | 1,603 | Adapt | Chunk/piece state machine, manual takes, assembly, anchor rebuild; move to SQLite and local files |
| narration_pitch.py, voice_pitch_calibration.py | 331, 229 | Adapt | Swap the DB layer |
| tts_script_prep.py | 280 | Adapt | Keep acronym expansion and the deterministic dictionary; make the LLM pass optional |
| dialogue_attribution.py (+ 291-line test) | 405 | Copy | Deterministic; a good base for casting |
| multi_voice_narration.py | 294 | Adapt | Per-span voices for labelled scripts |
| tts_multispeaker.py | 314 | Rewrite | Kokoro-only and broken in the UI |
| google_tts.py | 302 | Copy | REST only; move the meter to SQLite |
| document_text.py, book_import/parse.py | 128, 976 | Copy | Deterministic import and splitting |
| book_import/__init__.py, extract.py | 949, 395 | Skip | Story creation and LLM metadata |
| scene_directions.py | 117 | Copy | Only if scripts use `[SCENE:]` |
| chunk_store.py, feature_flags.py, job_store.py | 62, 23, 175 | Rewrite | Replace with a local transaction, config and queue |
| sof_pronunciation.py | 225 | Optional | Keep its "ordinary-English respelling" rule |
| tts_script_cleaner.py, tts_voice_notes.py, the three guards | 140, 121, 129 | Skip (keep guards as docs) | Orpheus-era or display-only |
| book_pronunciation.py, voice_sampling.py, author_voice_sources.py | 134, 25, 1,055 | Skip | Dead or unrelated |
| gpu_hosts.py, routers gpu.py and user_keys.py | 214, 69, 229 | Skip | Hosting concerns |
| routers chapter_narration.py, audio.py | 443, 570 | Rewrite | Local API without auth or signing |
| NarrationTab.tsx, NarrationSettings.tsx | 1,064, 434 | Adapt | Chunk → piece → retry/edit/record, "why?" panel, verdicts |
| NqBadge.tsx, lib/nq.ts | 31, 32 | Copy | Tiny |
| TrashFire useReadAloud.ts, sentences.ts, narrationSync.ts | 352, 121, 146 | Copy if read-along is wanted | Browser voice and anchor consumer |
| scripts analyze_narration_quality.py, test_pron_dict_pipeline.py | 418, 76 | Adapt | Calibration report and real-pipeline test |

## 7. Hard-won lessons

**GPU, CUDA and VRAM**
- About 4.8 GB per Chatterbox instance (`tools/chatterbox_server/launch_pool.sh:5`). "4.9GB per
  instance at rest, growing under load to around 7GB each… allocates a CUDA context on every
  request" (`start-chatterbox.bat:9-11`). The launcher wants 5,500 MiB free per instance (`:27`).
- Four instances are only about 13.5% faster than two ("2m02 vs 2m21", `launch_pool.sh:10`).
  Measured 1/2/3/4 instances: 3m15 / 2m21 / 2m17 / 2m02 (ChapterStream memory
  `chatterbox-multi-instance-pool`). The Whisper lock limits the speed-up to about 2.3–2.5×.
- Whisper large-v3 uses about 4.4 GB (`narration_quality.py:1673`), "4.6GB, measured"
  (`batch_producer.py:468`). 31.8 GB for the whole set, and "the shortfall lands on Chatterbox…
  'CUDA error: unknown error'" (`:471-473`).
- Free VRAM is not a safe signal: a second CUDA process crashed both jobs with about 18 GB free
  (LyreBird notes).
- Never kill a request in flight. "Killing it is what leaves CUDA needing a WSL restart"
  (`chapter_narration.py:586-587`). `wsl --shutdown` is needed after any hard kill
  (`CLAUDE.md:269`). Closing a launcher window sends SIGHUP, and an AudioGen instance "held 5.8GB
  until it was killed by hand" (`launch_pool.sh:136-140`).
- On Windows, the Whisper model loads fine and the first transcription then fails with
  "cublas64_12.dll is not found". It needs both `add_dll_directory` and PATH, and it broke when
  torch became a CPU-only build (`narration_quality.py:1738-1755`). Before the fallback existed,
  every clip was transcribed as "(nothing heard)" and flagged as a false derailment (`:1909-1919`).
- Installing chatterbox-tts into the Orpheus venv "downgraded torch there and broke Orpheus"
  (`setup_env.sh:4-8`).

**Chatterbox behaviour**
- At a 650-character cap, a 289-character chunk produced about 29 s of audio for about 15 s of
  content and shipped a 15–20 s dead-air gap; this led to the 350 cap
  (`soundbooth_engine.py:1878-1888`). Shorter pieces are slower per character: RTF 0.86–0.97 at
  59 characters against 0.65–0.72 at about 230 (`:1874-1876`).
- Dead air is "the PREDOMINANT Chatterbox failure mode" (9 s and 30 s gaps seen) (`:373-376`). The
  two gap thresholds must stay equal: at 2.0/2.5, a 2.4 s pause burned all 3 retries and shipped
  unchanged (`:377-385`).
- Reusing the same seed reproduces the same derailment (`:1523-1528`). Some failures happen
  whatever the seed (`podcast_narrator.py:663-667`). The "Pineapple Bicycle" tail phrase did not
  fix early stops (`soundbooth_engine.py:1488-1494`).
- Two speakers in one call bleed register into each other (`tts_service.py:1024-1037`), and quote
  openings destabilise mid-call (`:1006-1014`).
- A short final sentence ("Suction cups.") was dropped in 4 of 4 regenerations
  (`:2063-2078`).
- T3 has a hard-coded 1,000-token limit, which means about 40 s of silence when the model fails to
  stop (`server.py:138-155`).
- The multilingual model's repetition check stops after 2 identical tokens, which truncated real
  speech (`:203-216`).
- `cfg_weight=0` crashes chatterbox-tts 0.1.7 (`:413-426`).
- `profile.get(k) or default` silently replaced a stored 0 with 0.35
  (`soundbooth_engine.py:1511-1521`).
- Three sets of defaults disagree:

  | Source | cfg_weight | temperature | rep. penalty |
  |---|---|---|---|
  | DB (plus seed 42) | 0.6 | 0.4 | 1.4 |
  | Engine fallback | 0.35 | 0.8 | 1.2 |
  | Server | 0.5 | 0.8 | 1.2 |

- `cfg_weight` is the accent control, and the primary clip must come first in the reference because
  the first ~10 s condition the voice (`docs/SOUNDBOOTH_GUIDE.md`).

**Text preparation**
- "1968" got 0.64 s of audio against about 1.1 s needed (`tts_service.py:692-695`). Ordinals are
  left as digits so they don't trigger NQ false positives (`:789-799`).
- "8:00 a.m." was read as "8th hour am" (`:847-863`).
- Semicolons are ignored, so they become full stops (`:1914-1921`).
- A doubled terminator, `."` followed by `.`, derailed 6 of 6 attempts (`:1953-1961`).
- `---` section markers were read aloud for months (`:1886-1891`).
- The LLM prep pass used to insert 5–55 ellipses per chapter and raised capitalised words from 2 to
  14 (`tts_script_prep.py:132-140`).
- Asking the LLM to apply the dictionary substituted only 2 of 3 occurrences, so it is now a regex
  (`:186-193`).
- Acronym expansion turned "CIAN" into "C.I.A.N." and "TOM JOYCE" into "T.O.M. JOYCE" (`:45-58`).
- Dictionary keys containing punctuation silently never matched (`podcast_narrator.py:431-443`).
- Hyphen or CAPS phonetic spellings are read inconsistently; plain ordinary-English respellings
  work (`sof_pronunciation.py:9-20`).
- Automatic respelling of codes such as "YSM-SPEC-1973" was abandoned after 7 attempts
  (ChapterStream memory `pron-dict-system`).
- A 4,467-character Google request sounded robotic while about 490 characters sounded natural
  (`soundbooth_engine.py:1326-1341`). The docstrings say 600 and 1,200 but the code uses 550.
- Three overlapping requests each paid the full 27 s LLM prep cost, so there is now a per-chapter
  lock (`chapter_narration.py:344-356`).
- **New silent no-ops found in this audit:** curly double quotes are never normalised (the
  `"\u201c"` literals on `tts_service.py:914` have been mangled into `"""`), and
  `_preprocess_for_tts` (`:1871-1966`) has no live caller.

**Post-processing and assembly**
- `silenceremove` collapsed a 2-minute passage to about 15 s and was reverted
  (`soundbooth_engine.py:323-330`). The excision threshold went 1.5 → 2.5 → 2.0 s, and the padding
  through 0.25 → … → 1.2 → 0.8 s (`:572-600`).
- Whisper mistimes the end of numbers by up to 0.83 s, which clipped their final syllable
  (`:744-762`).
- Pauses of 1.74 s at piece seams shipped untouched until seam excision was added (`:1749-1752`).
- Single-pass loudnorm pumps audibly, so it is two-pass (`tts_service.py:1774-1791`).
- Short echo delays cause a comb-filter "buzz" (`:1665-1672`), and the vibrato filter crashes
  libmp3lame (`:1719-1720`).
- Joining MP3s with `b"".join` broke seeking at six call sites, so joins use the concat filter
  (`podcast_narrator.py:51-66`).
- Duration estimated at 128 kbps for VBR pieces came out at about half (36.96 s stored as 15.54 s),
  and the read-along map ran backwards (`audio_duration.py:3-20`). Walking the MP3 frames agrees
  with ffprobe within 0.094 s. The sum of chunk lengths is 0.06–0.1% longer than the assembled file
  (`chapter_narration.py:1353-1355`).
- Anchors every 10 words gave p95 0.88 s and worst 1.44 s; every 4 words gives p95 0.48 s
  (`narration_anchors.py:41-53`). Stale anchors lagged 15.3 s, so they are cleared instead
  (`chapter_narration.py:1233-1240`).
- A race in pruning deleted 7 of 20 freshly written files, fixed with a 5-minute age floor
  (`:135-152`).
- Context variables don't cross into executor threads, so usage was silently dropped
  (`soundbooth_engine.py:2003-2016`).
- Concurrent writes to the JSON chunk array lost updates; a row-locked RPC fixed it
  (`chunk_store.py:1-11`).
- Status must be set before queuing, or the UI never starts polling
  (`chapter_narration.py:545-557`).
- Cancelling before the first task registered did nothing (`tts_service.py:1541-1547`).

**NQ**
- When mismatch penalties were diluted by chunk length, "unidentified → identified" and
  "nineteenth → ninth" scored 10 out of 10 (`narration_quality.py:73-82`).
- Flat penalties then scored a 267-word chunk the listener called "basically fine" at 1 out of 10,
  which led to severity weights (`:82-92`).
- A dropped clause still scored 8, which led to the ×1.5 dropped-word multiplier (`:94-104`). An
  8.32 s gap scored 10, which led to the catastrophic-gap floor (`:41-46`).
- Pitch used as a floor sank 11 of 35 word-perfect sub-chunks, so it became a penalty
  (`:2500-2506`). A fixed +10 semitone bar flagged 28 of 28 sub-chunks, so it became per-voice p95
  (`narration_pitch.py:260-266`).
- `condition_on_previous_text=True` produced a phantom "I'm still here" ×9
  (`narration_quality.py:1875-1880`).
- Leading spaces in Whisper's word list silently disabled the length check: a truncated chunk read
  0.99 instead of 0.84 (`soundbooth_engine.py:486-496`).
- "Thank you for watching this podcast." was appended to takes and went unseen until the
  inserted-run check (`:530-534`).
- Scoring the combined chunk gave 8 against a worst piece of 9, so the chunk takes its worst piece
  (`chapter_narration.py:646-656`).
- Don't score a deterministic engine: a Google chapter scored NQ 1 and was auto-retried 3 times at
  per-character prices (`tts_service.py:2436-2441`). The tiny model is 28× faster for timings
  (`narration_quality.py:1640-1652`).
- Adding a new key to the word rows without a matching column silently dropped whole batches
  (ChapterStream memory `whisper-nq-accuracy`).
- **New gaps found in this audit:** chapters pass only `_SOF_DEFAULT_PRON` into alignment
  (`podcast_narrator.py:842`), so the leniency for respelled words never covers the book's own
  dictionary; and `prefix_context` is never passed, so a name that opens a piece loses its
  proper-noun leniency (`narration_quality.py:272-279`).
- The owner's stated priority: never trade QC accuracy for speed (ChapterStream memory
  `qc-accuracy-over-speed`).

**Browser speech**
- Chrome silently stops utterances longer than about 15 s, hence pieces of at most 180 characters
  (`sentences.ts:100-105`).
- `pause()` is unreliable on mobile, so pause cancels and remembers the position
  (`useReadAloud.ts:13-15`).
- Chrome drops an utterance queued in the same tick as a cancel (`:241-244`).

**Docs and memories that are now stale**
- Migration 171 says noise bursts trigger a retry; they are now cut out instead.
- Migration 317 says anchors are about every 10 words; it is now every 4.
- The pitch memory says pitch "floors to 1" and that chapters are not wired; both have changed.
- `chapter_narration.py:227` mentions word avoidance, but that module was deleted.
- `docs/chapterstream_tts_audio_system_improvements.pdf` recommends pause markers, which were later
  removed.
