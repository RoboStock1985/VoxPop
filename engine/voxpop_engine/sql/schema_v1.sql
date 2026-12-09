-- ===== 1. Engine state =====
PRAGMA application_id = 1448103760;

CREATE TABLE migrations (
  version      INTEGER PRIMARY KEY CHECK (version >= 1),
  applied_at   TEXT NOT NULL,
  app_version  TEXT NOT NULL,
  backup_name  TEXT,                -- library:Backups file made first; NULL for version 1
  duration_ms  INTEGER NOT NULL CHECK (duration_ms >= 0)
) STRICT;

CREATE TABLE properties (
  key          TEXT PRIMARY KEY,
  value_json   TEXT NOT NULL CHECK (json_valid(value_json)),
  updated_at   TEXT NOT NULL
) STRICT;

CREATE TABLE settings (
  key          TEXT PRIMARY KEY,
  value_json   TEXT NOT NULL CHECK (json_valid(value_json)),
  updated_at   TEXT NOT NULL
) STRICT;

CREATE TABLE file_intents (
  id            INTEGER PRIMARY KEY,
  kind          TEXT NOT NULL CHECK (kind IN ('take','nq_words','render','export','mirror','asset','listening_copy')),
  record_id     TEXT NOT NULL,
  work_item_id  TEXT REFERENCES work_items(id),
  dispatch_n    INTEGER,
  files_json    TEXT NOT NULL CHECK (json_valid(files_json)),
  apply_json    TEXT NOT NULL CHECK (json_valid(apply_json)),  -- the rows to write on completion (§13.4.4)
  created_at    TEXT NOT NULL,
  UNIQUE (kind, record_id)
) STRICT;

-- ===== 2. Projects and the manuscript =====
CREATE TABLE projects (
  id             TEXT PRIMARY KEY CHECK (id GLOB 'p_*' AND length(id) = 18),
  kind           TEXT NOT NULL CHECK (kind IN ('book','script','show','line_list','booth','lab')),
  title          TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 300),
  author         TEXT,
  language       TEXT NOT NULL DEFAULT 'en-GB',
  narration      TEXT NOT NULL DEFAULT 'ai' CHECK (narration IN ('ai','owner','both')),
  folder         TEXT NOT NULL UNIQUE,   -- library-relative, fixed at creation: Projects/<slug>_<id6> (§1.8.6)
  settings_json  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(settings_json)),
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  archived_at    TEXT
) STRICT;
CREATE UNIQUE INDEX projects_one_booth ON projects(kind) WHERE kind = 'booth';

CREATE TABLE manuscript_revisions (
  id               TEXT PRIMARY KEY CHECK (id GLOB 'm_*' AND length(id) = 18),
  project_id       TEXT NOT NULL REFERENCES projects(id),
  n                INTEGER NOT NULL CHECK (n >= 1),
  parent_id        TEXT REFERENCES manuscript_revisions(id),
  reason           TEXT NOT NULL CHECK (reason IN ('import','reimport','edit')),
  note             TEXT NOT NULL DEFAULT '',
  source_asset_id  TEXT REFERENCES assets(id),
  parser_version   TEXT,
  created_at       TEXT NOT NULL,
  UNIQUE (project_id, n)
) STRICT;

CREATE TABLE chapters (
  id                 TEXT PRIMARY KEY CHECK (id GLOB 'c_*' AND length(id) = 18),
  project_id         TEXT NOT NULL REFERENCES projects(id),
  position           REAL NOT NULL,
  kind               TEXT NOT NULL DEFAULT 'chapter' CHECK (kind IN ('chapter','front_matter','back_matter','opening_credits','closing_credits','episode','booth','lab')),
  title              TEXT NOT NULL DEFAULT '',
  narrate            INTEGER NOT NULL DEFAULT 1 CHECK (narrate IN (0,1)),
  skip_reason        TEXT,
  narrator_role_id   TEXT REFERENCES roles(id),
  current_render_id  TEXT REFERENCES renders(id),   -- the working master Review plays
  frozen_render_id   TEXT REFERENCES renders(id),   -- the last approved master
  approved_at        TEXT,
  created_at         TEXT NOT NULL,
  updated_at         TEXT NOT NULL,
  removed_at         TEXT,
  UNIQUE (project_id, position),
  CHECK (narrate = 1 OR skip_reason IS NOT NULL),
  CHECK (approved_at IS NULL OR frozen_render_id IS NOT NULL)
) STRICT;
CREATE UNIQUE INDEX chapters_one_booth ON chapters(project_id) WHERE kind = 'booth';

CREATE TABLE blocks (
  id                 TEXT PRIMARY KEY CHECK (id GLOB 'b_*' AND length(id) = 18),
  chapter_id         TEXT NOT NULL REFERENCES chapters(id),
  position           REAL NOT NULL,
  kind               TEXT NOT NULL CHECK (kind IN ('heading','paragraph','scene_break','footnote','epigraph','quote','list_item','table','credits','other')),
  narrate            INTEGER NOT NULL DEFAULT 1 CHECK (narrate IN (0,1)),
  skip_reason        TEXT,
  manuscript_rev_id  TEXT REFERENCES manuscript_revisions(id),   -- current text: kept by block_texts_current
  text               TEXT NOT NULL DEFAULT '',
  text_sha256        TEXT,
  created_at         TEXT NOT NULL,
  removed_at         TEXT,
  UNIQUE (chapter_id, position),
  CHECK (narrate = 1 OR skip_reason IS NOT NULL)
) STRICT;

CREATE TABLE block_texts (
  block_id           TEXT NOT NULL REFERENCES blocks(id),
  manuscript_rev_id  TEXT NOT NULL REFERENCES manuscript_revisions(id),
  text               TEXT NOT NULL,
  text_sha256        TEXT NOT NULL CHECK (length(text_sha256) = 64),
  created_at         TEXT NOT NULL,
  PRIMARY KEY (block_id, manuscript_rev_id)
) STRICT;

CREATE TRIGGER block_texts_current AFTER INSERT ON block_texts BEGIN
  SELECT RAISE(ABORT, 'block text revisions must be added in revision order')
   WHERE (SELECT n FROM manuscript_revisions WHERE id = NEW.manuscript_rev_id)
         <= COALESCE((SELECT r.n FROM blocks b JOIN manuscript_revisions r ON r.id = b.manuscript_rev_id
                      WHERE b.id = NEW.block_id), 0);
  UPDATE blocks SET text = NEW.text, text_sha256 = NEW.text_sha256,
                    manuscript_rev_id = NEW.manuscript_rev_id
   WHERE id = NEW.block_id;
END;
CREATE TRIGGER block_texts_no_update BEFORE UPDATE ON block_texts BEGIN
  SELECT RAISE(ABORT, 'block_texts is append-only');
END;
CREATE TRIGGER block_texts_no_delete BEFORE DELETE ON block_texts BEGIN
  SELECT RAISE(ABORT, 'block_texts is append-only');
END;

CREATE TABLE roles (
  id            TEXT PRIMARY KEY CHECK (id GLOB 'k_*' AND length(id) = 18),
  project_id    TEXT NOT NULL REFERENCES projects(id),
  kind          TEXT NOT NULL CHECK (kind IN ('narrator','section_narrator','character')),
  name          TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
  voice_id      TEXT REFERENCES voices(id),
  engine_key    TEXT,
  post_json     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(post_json)),     -- speed, pitch, tone filter (PLAN §12)
  profile_json  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(profile_json)),  -- character profile (PLAN §9.3)
  position      REAL NOT NULL,
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL,
  removed_at    TEXT,
  UNIQUE (project_id, name)
) STRICT;
CREATE UNIQUE INDEX roles_one_narrator ON roles(project_id) WHERE kind = 'narrator' AND removed_at IS NULL;

-- ===== 3. Segments and their text revisions =====
CREATE TABLE segments (
  id               TEXT PRIMARY KEY CHECK (id GLOB 's_*' AND length(id) = 18),
  chapter_id       TEXT NOT NULL REFERENCES chapters(id),
  block_id         TEXT REFERENCES blocks(id),
  position         REAL NOT NULL,
  role_id          TEXT REFERENCES roles(id),
  boundary         TEXT NOT NULL DEFAULT 'sentence' CHECK (boundary IN ('clause','sentence','dialogue_turn','narration_dialogue','paragraph','voice_change','scene','heading','chapter_end')),
  pause_after_ms   INTEGER CHECK (pause_after_ms IS NULL OR pause_after_ms BETWEEN 0 AND 10000),
  state            TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','queued','rendering','checking','pass','listen','failed','skipped','removed')),
  text_rev         INTEGER NOT NULL DEFAULT 0 CHECK (text_rev >= 0),   -- current revision: kept by segment_texts_current
  manuscript_text  TEXT NOT NULL DEFAULT '',
  spoken_text      TEXT NOT NULL DEFAULT '',
  spoken_sha256    TEXT,
  circled_take_id  TEXT REFERENCES takes(id),
  circled_by       TEXT CHECK (circled_by IN ('nq','owner')),
  circled_reason   TEXT,
  circled_at       TEXT,
  approved_at      TEXT,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL,
  removed_at       TEXT,
  UNIQUE (chapter_id, position),
  CHECK ((circled_take_id IS NULL) = (circled_by IS NULL)),
  CHECK ((circled_take_id IS NULL) = (circled_at IS NULL)),
  CHECK ((state = 'removed') = (removed_at IS NOT NULL))
) STRICT;
CREATE INDEX segments_state ON segments(chapter_id, state);
CREATE INDEX segments_block ON segments(block_id) WHERE block_id IS NOT NULL;

CREATE TABLE segment_texts (
  segment_id          TEXT NOT NULL REFERENCES segments(id),
  text_rev            INTEGER NOT NULL CHECK (text_rev >= 1),
  manuscript_rev_id   TEXT REFERENCES manuscript_revisions(id),
  span_start_char     INTEGER,
  span_end_char       INTEGER,
  manuscript_text     TEXT NOT NULL,
  spoken_text         TEXT NOT NULL CHECK (length(spoken_text) >= 1),
  spoken_sha256       TEXT NOT NULL CHECK (length(spoken_sha256) = 64),
  normaliser_version  TEXT,               -- performance layer that produced spoken_text (§9.2)
  splitter_version    TEXT,
  lexicon_sha256      TEXT,               -- snapshot of the lexicon entries applied
  edit_ids_json       TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(edit_ids_json)),
  reason              TEXT NOT NULL CHECK (reason IN ('new','manuscript_edit','lexicon','normaliser','edit','booth_edit')),
  created_at          TEXT NOT NULL,
  PRIMARY KEY (segment_id, text_rev),
  CHECK ((span_start_char IS NULL) = (span_end_char IS NULL)),
  CHECK (span_start_char IS NULL OR (span_start_char >= 0 AND span_end_char >= span_start_char))
) STRICT;

CREATE TRIGGER segment_texts_current AFTER INSERT ON segment_texts BEGIN
  SELECT RAISE(ABORT, 'segment text revisions must be consecutive')
   WHERE NEW.text_rev <> (SELECT text_rev FROM segments WHERE id = NEW.segment_id) + 1;
  UPDATE segments SET text_rev = NEW.text_rev, manuscript_text = NEW.manuscript_text,
                      spoken_text = NEW.spoken_text, spoken_sha256 = NEW.spoken_sha256,
                      updated_at = NEW.created_at
   WHERE id = NEW.segment_id;
END;
CREATE TRIGGER segment_texts_no_update BEFORE UPDATE ON segment_texts BEGIN
  SELECT RAISE(ABORT, 'segment_texts is append-only');
END;
CREATE TRIGGER segment_texts_no_delete BEFORE DELETE ON segment_texts BEGIN
  SELECT RAISE(ABORT, 'segment_texts is append-only');
END;

CREATE VIRTUAL TABLE segments_fts USING fts5(
  manuscript_text, spoken_text,
  content = 'segments', content_rowid = 'rowid',
  tokenize = 'unicode61 remove_diacritics 2'
);
CREATE TRIGGER segments_fts_ai AFTER INSERT ON segments BEGIN
  INSERT INTO segments_fts(rowid, manuscript_text, spoken_text)
  VALUES (NEW.rowid, NEW.manuscript_text, NEW.spoken_text);
END;
CREATE TRIGGER segments_fts_ad AFTER DELETE ON segments BEGIN
  INSERT INTO segments_fts(segments_fts, rowid, manuscript_text, spoken_text)
  VALUES ('delete', OLD.rowid, OLD.manuscript_text, OLD.spoken_text);
END;
CREATE TRIGGER segments_fts_au AFTER UPDATE OF manuscript_text, spoken_text ON segments BEGIN
  INSERT INTO segments_fts(segments_fts, rowid, manuscript_text, spoken_text)
  VALUES ('delete', OLD.rowid, OLD.manuscript_text, OLD.spoken_text);
  INSERT INTO segments_fts(rowid, manuscript_text, spoken_text)
  VALUES (NEW.rowid, NEW.manuscript_text, NEW.spoken_text);
END;

CREATE TABLE edits (
  id                 TEXT PRIMARY KEY CHECK (id GLOB 'e_*' AND length(id) = 18),
  project_id         TEXT NOT NULL REFERENCES projects(id),
  segment_id         TEXT REFERENCES segments(id),
  block_id           TEXT REFERENCES blocks(id),
  manuscript_rev_id  TEXT REFERENCES manuscript_revisions(id),
  span_start_char    INTEGER,
  span_end_char      INTEGER,
  kind               TEXT NOT NULL CHECK (kind IN ('respell','direction','adaptation_replace','adaptation_insert','adaptation_skip','pause')),
  text               TEXT NOT NULL DEFAULT '',
  reason             TEXT NOT NULL DEFAULT '',
  status             TEXT NOT NULL DEFAULT 'accepted' CHECK (status IN ('suggested','accepted','rejected','superseded')),
  author_approved    INTEGER NOT NULL DEFAULT 0 CHECK (author_approved IN (0,1)),
  source             TEXT NOT NULL CHECK (source IN ('owner','llm','normaliser','import')),
  source_ref         TEXT,
  created_at         TEXT NOT NULL,
  decided_at         TEXT,
  CHECK (segment_id IS NOT NULL OR block_id IS NOT NULL),
  CHECK ((span_start_char IS NULL) = (span_end_char IS NULL)),
  CHECK (span_start_char IS NULL OR (span_start_char >= 0 AND span_end_char >= span_start_char))
) STRICT;
CREATE INDEX edits_segment ON edits(segment_id, status) WHERE segment_id IS NOT NULL;
CREATE INDEX edits_block ON edits(block_id, status) WHERE block_id IS NOT NULL;

CREATE TABLE lexicon_entries (
  id              TEXT PRIMARY KEY CHECK (id GLOB 'l_*' AND length(id) = 18),
  project_id      TEXT REFERENCES projects(id),   -- NULL = the global lexicon
  engine_key      TEXT NOT NULL DEFAULT '',       -- '' = every engine; else a per-engine override
  term            TEXT NOT NULL CHECK (length(term) BETWEEN 1 AND 200),
  case_sensitive  INTEGER NOT NULL DEFAULT 0 CHECK (case_sensitive IN (0,1)),
  say_as          TEXT,                           -- ordinary-English respelling
  ipa             TEXT,
  status          TEXT NOT NULL CHECK (status IN ('suggested','accepted','author_confirmed','default_confirmed','rejected')),
  source          TEXT NOT NULL CHECK (source IN ('owner','llm_scan','seed','import','gate')),
  source_ref      TEXT,
  notes           TEXT NOT NULL DEFAULT '',
  created_at      TEXT NOT NULL,
  updated_at      TEXT NOT NULL,
  CHECK (status NOT IN ('accepted','author_confirmed') OR say_as IS NOT NULL OR ipa IS NOT NULL)
) STRICT;
CREATE UNIQUE INDEX lexicon_unique ON lexicon_entries(COALESCE(project_id, ''), engine_key, term);

-- ===== 4. Voices and assets =====
CREATE TABLE assets (
  id               TEXT PRIMARY KEY CHECK (id GLOB 'a_*' AND length(id) = 18),
  kind             TEXT NOT NULL CHECK (kind IN ('reference_clip','raw_recording','room_tone','bed','cover','consent_document','derived_reference','zonos3_embedding','manuscript_file','upload')),
  origin           TEXT NOT NULL CHECK (origin IN ('upload','recorded','derived','imported','generated')),
  path             TEXT NOT NULL UNIQUE,
  sha256           TEXT NOT NULL CHECK (length(sha256) = 64),
  bytes            INTEGER NOT NULL CHECK (bytes >= 0),
  media_type       TEXT NOT NULL,
  original_name    TEXT,
  sample_rate      INTEGER,
  channels         INTEGER,
  duration_s       REAL,
  parent_asset_id  TEXT REFERENCES assets(id),
  passes_json      TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(passes_json)),
  generative       INTEGER NOT NULL DEFAULT 0 CHECK (generative IN (0,1)),
  file_state       TEXT NOT NULL DEFAULT 'present' CHECK (file_state IN ('present','missing','corrupt')),
  verified_at      TEXT,
  created_at       TEXT NOT NULL,
  CHECK (origin <> 'derived' OR parent_asset_id IS NOT NULL)
) STRICT;
CREATE INDEX assets_sha256 ON assets(sha256);
CREATE TRIGGER assets_provenance_immutable BEFORE UPDATE OF
  kind, origin, path, sha256, bytes, media_type, original_name, sample_rate, channels, duration_s,
  parent_asset_id, passes_json, generative, created_at
ON assets BEGIN
  SELECT RAISE(ABORT, 'asset provenance is immutable');
END;

CREATE TABLE voices (
  id                         TEXT PRIMARY KEY CHECK (id GLOB 'v_*' AND length(id) = 18),
  name                       TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
  source                     TEXT NOT NULL CHECK (source IN ('clone','design','preset','cloud')),
  bound_engine_key           TEXT,          -- presets, cloud voices and embedding-only clones (PLAN §8)
  design_json                TEXT CHECK (design_json IS NULL OR json_valid(design_json)),
  design_state               TEXT CHECK (design_state IN ('designing','locked')),
  locked_reference_asset_id  TEXT REFERENCES assets(id),
  language                   TEXT NOT NULL DEFAULT 'en-GB',
  description                TEXT NOT NULL DEFAULT '',
  tags_json                  TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(tags_json)),
  folder                     TEXT NOT NULL UNIQUE,
  preview_take_id            TEXT REFERENCES takes(id),
  created_at                 TEXT NOT NULL,
  updated_at                 TEXT NOT NULL,
  archived_at                TEXT,
  CHECK (source NOT IN ('preset','cloud') OR bound_engine_key IS NOT NULL),
  CHECK (source <> 'design' OR bound_engine_key IS NULL),
  CHECK ((source = 'design') = (design_state IS NOT NULL)),
  CHECK (design_state IS NOT 'locked' OR locked_reference_asset_id IS NOT NULL)
) STRICT;
CREATE TRIGGER voices_binding_fixed BEFORE UPDATE OF source, bound_engine_key ON voices BEGIN
  SELECT RAISE(ABORT, 'a voice''s source and engine binding never change');
END;

CREATE TABLE voice_rights (
  voice_id                 TEXT PRIMARY KEY REFERENCES voices(id),
  basis                    TEXT NOT NULL CHECK (basis IN ('own_voice','licensed_person','engine_preset','designed','cloud')),
  label                    TEXT NOT NULL CHECK (label IN ('voice_replica','ai_voice')),
  self_declared_at         TEXT,
  declaration_version      INTEGER,
  consent_person           TEXT,
  consent_asset_id         TEXT REFERENCES assets(id),
  consent_scope            TEXT,
  consent_date             TEXT,
  commercial_use           TEXT NOT NULL DEFAULT 'unknown' CHECK (commercial_use IN ('yes','conditional','no','unknown')),
  commercial_note          TEXT NOT NULL DEFAULT '',
  watermark                TEXT NOT NULL DEFAULT 'none',   -- e.g. 'perth'
  presentation             TEXT NOT NULL DEFAULT 'unspecified' CHECK (presentation IN ('male','female','unspecified')),
  real_person              INTEGER NOT NULL DEFAULT 0 CHECK (real_person IN (0,1)),
  real_person_name         TEXT,
  real_person_consent_ref  TEXT,
  updated_at               TEXT NOT NULL,
  CHECK ((basis IN ('own_voice','licensed_person')) = (label = 'voice_replica')),
  CHECK (basis = 'licensed_person' OR (consent_person IS NULL AND consent_asset_id IS NULL AND consent_scope IS NULL AND consent_date IS NULL)),
  CHECK (basis = 'own_voice' OR self_declared_at IS NULL),
  CHECK ((self_declared_at IS NULL) = (declaration_version IS NULL)),
  CHECK (real_person = 0 OR real_person_name IS NOT NULL)
) STRICT;

CREATE TABLE voice_engines (
  voice_id              TEXT NOT NULL REFERENCES voices(id),
  engine_key            TEXT NOT NULL,
  state                 TEXT NOT NULL DEFAULT 'not_prepared' CHECK (state IN ('not_prepared','preparing','ready','failed','unsupported')),
  state_reason          TEXT,
  provider_voice_id     TEXT,                  -- preset name, ElevenLabs voice id, Google voice name
  reference_asset_id    TEXT REFERENCES assets(id),   -- the reference derived for this engine
  reference_sha256      TEXT,
  reference_transcript  TEXT,
  derivation_version    INTEGER,
  tweaks_json           TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(tweaks_json)),
  nq_calibration_json   TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(nq_calibration_json)),  -- §12.5.5
  prepared_at           TEXT,
  updated_at            TEXT NOT NULL,
  PRIMARY KEY (voice_id, engine_key),
  CHECK (state <> 'ready' OR reference_asset_id IS NOT NULL OR provider_voice_id IS NOT NULL),
  CHECK (state NOT IN ('failed','unsupported') OR state_reason IS NOT NULL),
  CHECK ((reference_asset_id IS NULL) = (reference_sha256 IS NULL))
) STRICT;
CREATE TRIGGER voice_engines_bound BEFORE INSERT ON voice_engines BEGIN
  SELECT RAISE(ABORT, 'this voice is bound to another engine')
   WHERE (SELECT bound_engine_key FROM voices WHERE id = NEW.voice_id) IS NOT NULL
     AND (SELECT bound_engine_key FROM voices WHERE id = NEW.voice_id) <> NEW.engine_key;
END;
CREATE TRIGGER voice_engines_key_fixed BEFORE UPDATE OF voice_id, engine_key ON voice_engines BEGIN
  SELECT RAISE(ABORT, 'a per-engine voice record never changes its voice or engine');
END;

CREATE TABLE voice_clips (
  voice_id           TEXT NOT NULL REFERENCES voices(id),
  position           INTEGER NOT NULL CHECK (position >= 1),
  asset_id           TEXT NOT NULL REFERENCES assets(id),
  transcript         TEXT,
  transcript_source  TEXT CHECK (transcript_source IN ('script','whisper','owner')),
  transcript_check   TEXT NOT NULL DEFAULT 'not_run' CHECK (transcript_check IN ('pass','fail','not_run')),
  confirmed_at       TEXT,
  gate_state         TEXT NOT NULL DEFAULT 'not_run' CHECK (gate_state IN ('pass','fail','not_run')),
  gate_json          TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(gate_json)),
  snr_db             REAL,
  created_at         TEXT NOT NULL,
  removed_at         TEXT,
  PRIMARY KEY (voice_id, position),
  CHECK ((transcript IS NULL) = (transcript_source IS NULL))
) STRICT;

-- ===== 5. Recipes, takes and NQ =====
CREATE TABLE recipes (
  id               TEXT PRIMARY KEY CHECK (id GLOB 'q_*' AND length(id) = 18),
  recipe_json      TEXT NOT NULL CHECK (json_valid(recipe_json)),   -- canonical JSON (§12.5.2); the columns below copy it
  engine_key       TEXT NOT NULL,
  model_key        TEXT,
  model_rev        TEXT,
  env_lock_sha256  TEXT,
  device           TEXT NOT NULL CHECK (device IN ('cuda','cpu','cloud')),
  precision        TEXT NOT NULL,
  voice_id         TEXT REFERENCES voices(id),
  fake             INTEGER NOT NULL CHECK (fake IN (0,1)),
  created_at       TEXT NOT NULL
) STRICT;
CREATE INDEX recipes_engine ON recipes(engine_key, model_key);
CREATE TRIGGER recipes_no_update BEFORE UPDATE ON recipes BEGIN
  SELECT RAISE(ABORT, 'recipes are immutable');
END;
CREATE TRIGGER recipes_no_delete BEFORE DELETE ON recipes BEGIN
  SELECT RAISE(ABORT, 'recipes are never deleted');
END;

CREATE TABLE judges (
  id           TEXT PRIMARY KEY CHECK (id GLOB 'j_*' AND length(id) = 18),
  config_json  TEXT NOT NULL CHECK (json_valid(config_json)),   -- canonical JSON of §16's judge configuration
  created_at   TEXT NOT NULL
) STRICT;
CREATE TRIGGER judges_no_update BEFORE UPDATE ON judges BEGIN
  SELECT RAISE(ABORT, 'judges are immutable');
END;

CREATE TABLE nq_thresholds (
  judge_id         TEXT NOT NULL REFERENCES judges(id),
  profile          TEXT NOT NULL CHECK (profile IN ('tts','human')),
  version          INTEGER NOT NULL CHECK (version >= 1),
  thresholds_json  TEXT NOT NULL CHECK (json_valid(thresholds_json)),
  evidence_json    TEXT NOT NULL CHECK (json_valid(evidence_json)),   -- the calibration data behind it (PLAN §2 rule 3)
  approved_at      TEXT,
  created_at       TEXT NOT NULL,
  PRIMARY KEY (judge_id, profile, version)
) STRICT;

CREATE TABLE takes (
  id                         TEXT PRIMARY KEY CHECK (id GLOB 't_*' AND length(id) = 18),
  segment_id                 TEXT NOT NULL REFERENCES segments(id),
  text_rev                   INTEGER NOT NULL CHECK (text_rev >= 1),
  attempt                    INTEGER NOT NULL CHECK (attempt >= 1),
  retry_step                 INTEGER NOT NULL DEFAULT 1 CHECK (retry_step IN (1,2,3)),
  source                     TEXT NOT NULL CHECK (source IN ('render','recording','import','derived')),
  recipe_id                  TEXT REFERENCES recipes(id),
  parent_take_id             TEXT REFERENCES takes(id),
  source_asset_id            TEXT REFERENCES assets(id),
  source_start_s             REAL,
  source_end_s               REAL,
  seed                       INTEGER,
  engine_text                TEXT,          -- exactly what was sent, when it differs from spoken_text
  spoken_text                TEXT NOT NULL, -- the expected spoken words NQ compares against
  spoken_sha256              TEXT NOT NULL CHECK (length(spoken_sha256) = 64),
  passes_json                TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(passes_json)),
  generative                 INTEGER NOT NULL DEFAULT 0 CHECK (generative IN (0,1)),
  paid                       INTEGER NOT NULL DEFAULT 0 CHECK (paid IN (0,1)),
  cost_usd_micro             INTEGER CHECK (cost_usd_micro IS NULL OR cost_usd_micro >= 0),
  billed_chars               INTEGER CHECK (billed_chars IS NULL OR billed_chars >= 0),
  provider_request_ids_json  TEXT CHECK (provider_request_ids_json IS NULL OR json_valid(provider_request_ids_json)),
  requested_at               TEXT,
  work_item_id               TEXT REFERENCES work_items(id),
  req_id                     TEXT,
  path                       TEXT NOT NULL UNIQUE,
  audio_sha256               TEXT NOT NULL CHECK (length(audio_sha256) = 64),
  bytes                      INTEGER NOT NULL CHECK (bytes > 0),
  sample_rate                INTEGER NOT NULL CHECK (sample_rate BETWEEN 8000 AND 192000),
  channels                   INTEGER NOT NULL DEFAULT 1 CHECK (channels IN (1,2)),
  bit_depth                  INTEGER NOT NULL DEFAULT 24 CHECK (bit_depth IN (16,24)),
  frames                     INTEGER NOT NULL CHECK (frames > 0),
  duration_s                 REAL NOT NULL CHECK (duration_s > 0),
  peak_dbfs                  REAL,
  rms_dbfs                   REAL,
  qc_json                    TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(qc_json)),
  peaks                      BLOB,          -- §13.4.5
  gen_s                      REAL,
  rtf                        REAL,
  vram_peak_mb               INTEGER,
  rss_mb                     INTEGER,
  nq_state                   TEXT NOT NULL DEFAULT 'not_run' CHECK (nq_state IN ('pass','listen','retry','not_run')),
  nq_score                   REAL,
  nq_check_id                TEXT REFERENCES nq_checks(id),
  keep                       INTEGER NOT NULL DEFAULT 0 CHECK (keep IN (0,1)),
  keep_reason                TEXT,
  rating                     INTEGER CHECK (rating IS NULL OR rating BETWEEN 1 AND 5),
  notes                      TEXT NOT NULL DEFAULT '',
  trashed_at                 TEXT,
  file_state                 TEXT NOT NULL DEFAULT 'present' CHECK (file_state IN ('present','missing','corrupt','purging','purged')),
  file_state_at              TEXT,
  verified_at                TEXT,
  mirror_state               TEXT NOT NULL DEFAULT 'none' CHECK (mirror_state IN ('none','pending','done','missing','failed')),
  mirror_path                TEXT,
  mirrored_at                TEXT,
  adopted                    TEXT CHECK (adopted IN ('crash','restore')),
  created_at                 TEXT NOT NULL,
  CHECK (CASE source
           WHEN 'render'    THEN recipe_id IS NOT NULL AND parent_take_id IS NULL AND source_asset_id IS NULL AND work_item_id IS NOT NULL
           WHEN 'recording' THEN recipe_id IS NULL AND parent_take_id IS NULL AND source_asset_id IS NOT NULL
           WHEN 'import'    THEN recipe_id IS NULL AND parent_take_id IS NULL AND source_asset_id IS NOT NULL
           WHEN 'derived'   THEN parent_take_id IS NOT NULL AND source_asset_id IS NULL
         END),
  CHECK (paid = 0 OR source = 'render'),
  CHECK (keep = 0 OR keep_reason IS NOT NULL),
  CHECK (nq_check_id IS NOT NULL OR (nq_state = 'not_run' AND nq_score IS NULL)),
  CHECK (mirror_state IN ('none','pending','failed') OR mirror_path IS NOT NULL),
  CHECK ((source_start_s IS NULL) = (source_end_s IS NULL))
) STRICT;
CREATE UNIQUE INDEX takes_one_per_attempt ON takes(segment_id, text_rev, attempt) WHERE source = 'render';
CREATE INDEX takes_segment ON takes(segment_id, created_at);
CREATE INDEX takes_recipe ON takes(recipe_id) WHERE recipe_id IS NOT NULL;
CREATE INDEX takes_work_item ON takes(work_item_id) WHERE work_item_id IS NOT NULL;
CREATE INDEX takes_parent ON takes(parent_take_id) WHERE parent_take_id IS NOT NULL;
CREATE INDEX takes_mirror_todo ON takes(mirror_state) WHERE mirror_state IN ('pending','missing','failed');
CREATE INDEX takes_file_problem ON takes(file_state) WHERE file_state <> 'present';
CREATE TRIGGER takes_provenance_immutable BEFORE UPDATE OF
  segment_id, text_rev, attempt, retry_step, source, recipe_id, parent_take_id, source_asset_id,
  source_start_s, source_end_s, seed, engine_text, spoken_text, spoken_sha256, passes_json, generative,
  paid, cost_usd_micro, billed_chars, provider_request_ids_json, requested_at, work_item_id, req_id,
  path, audio_sha256, bytes, sample_rate, channels, bit_depth, frames, duration_s, peak_dbfs, rms_dbfs,
  qc_json, peaks, gen_s, rtf, vram_peak_mb, rss_mb, adopted, created_at
ON takes BEGIN
  SELECT RAISE(ABORT, 'take provenance is immutable');
END;
CREATE TRIGGER takes_no_delete BEFORE DELETE ON takes BEGIN
  SELECT RAISE(ABORT, 'take rows are never deleted');
END;
CREATE TRIGGER segments_circle_check BEFORE UPDATE OF circled_take_id ON segments
WHEN NEW.circled_take_id IS NOT NULL BEGIN
  SELECT RAISE(ABORT, 'the circled take belongs to another segment')
   WHERE (SELECT segment_id FROM takes WHERE id = NEW.circled_take_id) IS NOT NEW.id;
  SELECT RAISE(ABORT, 'a purged take cannot be circled')
   WHERE (SELECT file_state FROM takes WHERE id = NEW.circled_take_id) IN ('purging','purged');
END;

CREATE TABLE nq_checks (
  id                  TEXT PRIMARY KEY CHECK (id GLOB 'n_*' AND length(id) = 18),
  kind                TEXT NOT NULL CHECK (kind IN ('take','proof')),
  take_id             TEXT REFERENCES takes(id),
  render_id           TEXT REFERENCES renders(id),
  judge_id            TEXT NOT NULL REFERENCES judges(id),
  role                TEXT NOT NULL DEFAULT 'primary' CHECK (role IN ('primary','second_opinion')),
  profile             TEXT NOT NULL DEFAULT 'tts' CHECK (profile IN ('tts','human')),
  thresholds_version  INTEGER,
  state               TEXT NOT NULL CHECK (state IN ('pass','listen','retry','fail','not_run')),
  score               REAL CHECK (score IS NULL OR (score >= 0 AND score <= 10)),
  reasons_json        TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(reasons_json)),
  components_json     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(components_json)),
  expected_sha256     TEXT NOT NULL CHECK (length(expected_sha256) = 64),
  heard_text          TEXT,
  words_path          TEXT,              -- work:nq/... word rows and transcript (§13.2)
  work_item_id        TEXT REFERENCES work_items(id),
  started_at          TEXT,
  finished_at         TEXT NOT NULL,
  CHECK ((kind = 'take' AND take_id IS NOT NULL AND render_id IS NULL AND state IN ('pass','listen','retry','not_run'))
      OR (kind = 'proof' AND render_id IS NOT NULL AND take_id IS NULL AND state IN ('pass','fail','not_run'))),
  CHECK (state <> 'not_run' OR json_array_length(reasons_json) >= 1)
) STRICT;
CREATE INDEX nq_checks_take ON nq_checks(take_id, finished_at) WHERE take_id IS NOT NULL;
CREATE INDEX nq_checks_render ON nq_checks(render_id, finished_at) WHERE render_id IS NOT NULL;
CREATE TRIGGER nq_checks_no_update BEFORE UPDATE ON nq_checks BEGIN
  SELECT RAISE(ABORT, 'NQ checks are immutable');
END;
CREATE TRIGGER nq_checks_no_delete BEFORE DELETE ON nq_checks BEGIN
  SELECT RAISE(ABORT, 'NQ checks are never deleted');
END;

-- ===== 6. Queue and incidents =====
CREATE TABLE work_items (
  id                   TEXT PRIMARY KEY CHECK (id GLOB 'w_*' AND length(id) = 18),
  kind                 TEXT NOT NULL CHECK (kind IN ('generate','check','proof','master','encode','mirror','prepare_voice','canary','score','listening_copy','enhance','align')),
  lane                 TEXT NOT NULL CHECK (lane IN ('gpu','cloud','cpu','io')),
  status               TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','waiting','dispatched','done','failed','cancelled','quarantined','check_before_resend')),
  origin               TEXT NOT NULL CHECK (origin IN ('booth','project','lab','system','client')),
  reason               TEXT NOT NULL,      -- why it exists (open list, §12.6.2)
  priority             INTEGER NOT NULL DEFAULT 0,   -- higher first; §10 sets the bands
  seq                  INTEGER NOT NULL,             -- enqueue order; reading order within a bulk enqueue
  project_id           TEXT REFERENCES projects(id),
  chapter_id           TEXT REFERENCES chapters(id),
  segment_id           TEXT REFERENCES segments(id),
  take_id              TEXT REFERENCES takes(id),
  render_id            TEXT REFERENCES renders(id),
  voice_id             TEXT REFERENCES voices(id),
  lab_run_id           TEXT REFERENCES lab_runs(id),
  engine_key           TEXT,
  model_key            TEXT,
  host_key             TEXT,
  text_rev             INTEGER,
  attempt              INTEGER CHECK (attempt IS NULL OR attempt >= 1),
  retry_step           INTEGER CHECK (retry_step IS NULL OR retry_step IN (1,2,3)),
  seed                 INTEGER,
  params_json          TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(params_json)),
  paid                 INTEGER NOT NULL DEFAULT 0 CHECK (paid IN (0,1)),
  est_cost_usd_micro   INTEGER CHECK (est_cost_usd_micro IS NULL OR est_cost_usd_micro >= 0),
  dispatch_n           INTEGER NOT NULL DEFAULT 0 CHECK (dispatch_n >= 0),   -- req_id = '<id>:<dispatch_n>' (§1.2.3)
  infra_attempts       INTEGER NOT NULL DEFAULT 0 CHECK (infra_attempts >= 0),
  not_before_at        TEXT,
  wait_reason          TEXT,
  cancel_requested_at  TEXT,
  error_code           TEXT,
  error_message        TEXT,
  incident_ids_json    TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(incident_ids_json)),
  result_json          TEXT CHECK (result_json IS NULL OR json_valid(result_json)),
  parent_item_id       TEXT REFERENCES work_items(id),
  created_at           TEXT NOT NULL,
  updated_at           TEXT NOT NULL,
  started_at           TEXT,
  finished_at          TEXT,
  CHECK (kind <> 'generate' OR (segment_id IS NOT NULL AND text_rev IS NOT NULL AND attempt IS NOT NULL AND engine_key IS NOT NULL)),
  CHECK (kind <> 'check' OR take_id IS NOT NULL),
  CHECK (kind NOT IN ('proof','master') OR chapter_id IS NOT NULL),
  CHECK ((status IN ('done','failed','cancelled','quarantined')) = (finished_at IS NOT NULL)),
  CHECK (status NOT IN ('failed','quarantined') OR (error_code IS NOT NULL AND error_message IS NOT NULL)),
  CHECK (status <> 'check_before_resend' OR paid = 1),
  CHECK (status <> 'dispatched' OR dispatch_n >= 1)
) STRICT;
CREATE INDEX work_runnable ON work_items(lane, status, priority DESC, seq) WHERE status IN ('queued','waiting');
CREATE INDEX work_active ON work_items(status) WHERE status IN ('dispatched','check_before_resend');
CREATE INDEX work_segment ON work_items(segment_id, kind, status) WHERE segment_id IS NOT NULL;
CREATE INDEX work_chapter ON work_items(chapter_id, status) WHERE chapter_id IS NOT NULL;
CREATE UNIQUE INDEX work_one_generate_per_attempt ON work_items(segment_id, text_rev, attempt)
  WHERE kind = 'generate' AND status <> 'cancelled';
CREATE TRIGGER work_items_no_delete BEFORE DELETE ON work_items BEGIN
  SELECT RAISE(ABORT, 'work items are never deleted');
END;

CREATE TABLE incidents (
  id                     TEXT PRIMARY KEY CHECK (id GLOB 'i_*' AND length(id) = 18),
  kind                   TEXT NOT NULL,      -- §10's list
  state                  TEXT NOT NULL,      -- §10's list
  summary                TEXT NOT NULL,
  opened_at              TEXT NOT NULL,
  closed_at              TEXT,
  host_key               TEXT,
  engine_key             TEXT,
  model_key              TEXT,
  work_items_json        TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(work_items_json)),
  quarantined_json       TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(quarantined_json)),
  lease_json             TEXT CHECK (lease_json IS NULL OR json_valid(lease_json)),
  memory_pressure        INTEGER NOT NULL DEFAULT 0 CHECK (memory_pressure IN (0,1)),
  vram_used_mb           INTEGER,
  vram_total_mb          INTEGER,
  proceed_unproven_json  TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(proceed_unproven_json)),
  breaker                TEXT,
  canary_state           TEXT NOT NULL DEFAULT 'not_run' CHECK (canary_state IN ('pass','fail','not_run')),
  kernel_log             TEXT NOT NULL CHECK (kernel_log IN ('captured','unavailable','fake')),
  versions_json          TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(versions_json)),
  fake                   INTEGER NOT NULL DEFAULT 0 CHECK (fake IN (0,1)),
  notes                  TEXT NOT NULL DEFAULT ''
) STRICT;
CREATE INDEX incidents_opened ON incidents(opened_at);
CREATE INDEX incidents_engine ON incidents(engine_key, opened_at) WHERE engine_key IS NOT NULL;

CREATE TABLE perf_stats (
  engine_key   TEXT NOT NULL,
  model_key    TEXT NOT NULL DEFAULT '',
  voice_id     TEXT NOT NULL DEFAULT '',
  metric       TEXT NOT NULL,
  ema          REAL,
  median       REAL,
  samples      INTEGER NOT NULL DEFAULT 0 CHECK (samples >= 0),
  window_json  TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(window_json) AND json_array_length(window_json) <= 64),
  updated_at   TEXT NOT NULL,
  PRIMARY KEY (engine_key, model_key, voice_id, metric)
) STRICT;

-- ===== 7. Renders, Review and exports =====
CREATE TABLE renders (
  id               TEXT PRIMARY KEY CHECK (id GLOB 'r_*' AND length(id) = 18),
  project_id       TEXT NOT NULL REFERENCES projects(id),
  chapter_id       TEXT NOT NULL REFERENCES chapters(id),
  kind             TEXT NOT NULL DEFAULT 'chapter_master' CHECK (kind IN ('chapter_master','sample')),
  state            TEXT NOT NULL CHECK (state IN ('building','current','superseded','frozen','retired','failed')),
  path             TEXT UNIQUE,
  audio_sha256     TEXT CHECK (audio_sha256 IS NULL OR length(audio_sha256) = 64),
  bytes            INTEGER,
  sample_rate      INTEGER NOT NULL DEFAULT 44100,
  bit_depth        INTEGER NOT NULL DEFAULT 24 CHECK (bit_depth IN (16,24)),
  channels         INTEGER NOT NULL DEFAULT 1 CHECK (channels IN (1,2)),
  duration_s       REAL,
  chain_json       TEXT NOT NULL CHECK (json_valid(chain_json)),           -- §13.3.4
  targets_json     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(targets_json)),   -- measured targets, each with a state
  timeline_json    TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(timeline_json)),  -- §13.3.4
  manifest_sha256  TEXT,
  frozen_from_id   TEXT REFERENCES renders(id),
  work_item_id     TEXT REFERENCES work_items(id),
  error_message    TEXT,
  file_state       TEXT NOT NULL DEFAULT 'present' CHECK (file_state IN ('present','missing','corrupt','deleted')),
  created_at       TEXT NOT NULL,
  frozen_at        TEXT,
  superseded_at    TEXT,
  CHECK (state IN ('building','failed') OR (path IS NOT NULL AND audio_sha256 IS NOT NULL AND duration_s IS NOT NULL AND manifest_sha256 IS NOT NULL)),
  CHECK ((state IN ('frozen','retired')) = (frozen_at IS NOT NULL)),
  CHECK (state <> 'failed' OR error_message IS NOT NULL),
  CHECK (file_state <> 'deleted' OR state IN ('superseded','failed'))
) STRICT;
CREATE INDEX renders_chapter ON renders(chapter_id, state);
CREATE UNIQUE INDEX renders_one_current ON renders(chapter_id, kind) WHERE state = 'current';
CREATE UNIQUE INDEX renders_one_frozen ON renders(chapter_id, kind) WHERE state = 'frozen';
CREATE TRIGGER renders_sealed BEFORE UPDATE OF
  project_id, chapter_id, kind, path, audio_sha256, bytes, sample_rate, bit_depth, channels,
  duration_s, chain_json, timeline_json, manifest_sha256, frozen_from_id
ON renders WHEN OLD.state <> 'building' BEGIN
  SELECT RAISE(ABORT, 'a finished render never changes');
END;

CREATE TABLE render_segments (
  render_id      TEXT NOT NULL REFERENCES renders(id),
  position       INTEGER NOT NULL CHECK (position >= 1),
  segment_id     TEXT NOT NULL REFERENCES segments(id),
  take_id        TEXT NOT NULL REFERENCES takes(id),
  text_rev       INTEGER NOT NULL CHECK (text_rev >= 1),
  start_s        REAL NOT NULL CHECK (start_s >= 0),
  end_s          REAL NOT NULL,
  gain_db        REAL NOT NULL DEFAULT 0,
  pause_after_s  REAL NOT NULL DEFAULT 0 CHECK (pause_after_s >= 0),
  clip_json      TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(clip_json)),   -- trims, excisions, fades applied to the take
  PRIMARY KEY (render_id, position),
  CHECK (end_s > start_s)
) STRICT;
CREATE INDEX render_segments_take ON render_segments(take_id);
CREATE INDEX render_segments_segment ON render_segments(segment_id);
CREATE TRIGGER render_segments_no_update BEFORE UPDATE ON render_segments BEGIN
  SELECT RAISE(ABORT, 'render manifests are append-only');
END;
CREATE TRIGGER render_segments_no_delete BEFORE DELETE ON render_segments BEGIN
  SELECT RAISE(ABORT, 'render manifests are append-only');
END;

CREATE TABLE flags (
  id            TEXT PRIMARY KEY CHECK (id GLOB 'f_*' AND length(id) = 18),
  chapter_id    TEXT NOT NULL REFERENCES chapters(id),
  segment_id    TEXT REFERENCES segments(id),
  take_id       TEXT REFERENCES takes(id),
  render_id     TEXT REFERENCES renders(id),
  at_s          REAL CHECK (at_s IS NULL OR at_s >= 0),
  source        TEXT NOT NULL CHECK (source IN ('nq','proof','owner','storage','system')),
  category      TEXT NOT NULL,
  nq_check_id   TEXT REFERENCES nq_checks(id),
  message       TEXT NOT NULL,
  state         TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open','accepted','fixed','closed','withdrawn')),
  reason_code   TEXT,
  note          TEXT NOT NULL DEFAULT '',
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL,
  resolved_at   TEXT,
  CHECK (state <> 'accepted' OR reason_code IS NOT NULL),
  CHECK ((state IN ('accepted','closed','withdrawn')) = (resolved_at IS NOT NULL)),
  CHECK (at_s IS NULL OR render_id IS NOT NULL)
) STRICT;
CREATE INDEX flags_chapter ON flags(chapter_id, state);
CREATE INDEX flags_segment ON flags(segment_id, state) WHERE segment_id IS NOT NULL;

CREATE TABLE plays (
  id          INTEGER PRIMARY KEY,
  chapter_id  TEXT NOT NULL REFERENCES chapters(id),
  render_id   TEXT NOT NULL REFERENCES renders(id),
  start_s     REAL NOT NULL CHECK (start_s >= 0),
  end_s       REAL NOT NULL,
  rate        REAL NOT NULL DEFAULT 1.0 CHECK (rate > 0 AND rate <= 4),
  started_at  TEXT NOT NULL,
  ended_at    TEXT NOT NULL,
  CHECK (end_s > start_s)
) STRICT;
CREATE INDEX plays_chapter ON plays(chapter_id, started_at);

CREATE TABLE approvals (
  id          INTEGER PRIMARY KEY,
  chapter_id  TEXT NOT NULL REFERENCES chapters(id),
  render_id   TEXT NOT NULL REFERENCES renders(id),
  action      TEXT NOT NULL CHECK (action IN ('approve','approve_waived','reopen')),
  heard_frac  REAL CHECK (heard_frac IS NULL OR (heard_frac >= 0 AND heard_frac <= 1)),
  note        TEXT NOT NULL DEFAULT '',
  created_at  TEXT NOT NULL
) STRICT;
CREATE INDEX approvals_chapter ON approvals(chapter_id, created_at);
CREATE TRIGGER plays_no_update BEFORE UPDATE ON plays BEGIN
  SELECT RAISE(ABORT, 'the listen log is append-only');
END;
CREATE TRIGGER approvals_no_update BEFORE UPDATE ON approvals BEGIN
  SELECT RAISE(ABORT, 'approvals are append-only');
END;

CREATE TABLE exports (
  id              TEXT PRIMARY KEY CHECK (id GLOB 'x_*' AND length(id) = 18),
  render_id       TEXT REFERENCES renders(id),
  take_id         TEXT REFERENCES takes(id),
  profile_key     TEXT NOT NULL,
  format          TEXT NOT NULL,
  path            TEXT NOT NULL UNIQUE,
  sha256          TEXT NOT NULL CHECK (length(sha256) = 64),
  bytes           INTEGER NOT NULL CHECK (bytes > 0),
  duration_s      REAL,
  master_start_s  REAL,              -- the span of the master this file holds (PLAN §9.9 offset map)
  master_end_s    REAL,
  spec_json       TEXT NOT NULL CHECK (json_valid(spec_json)),
  qa_state        TEXT NOT NULL DEFAULT 'not_run' CHECK (qa_state IN ('pass','fail','not_run')),
  qa_json         TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(qa_json)),
  file_state      TEXT NOT NULL DEFAULT 'present' CHECK (file_state IN ('present','missing','corrupt')),
  created_at      TEXT NOT NULL,
  CHECK ((render_id IS NULL) <> (take_id IS NULL)),
  CHECK ((master_start_s IS NULL) = (master_end_s IS NULL))
) STRICT;
CREATE INDEX exports_render ON exports(render_id) WHERE render_id IS NOT NULL;

-- ===== 8. Lab =====
CREATE TABLE lab_systems (
  id           TEXT PRIMARY KEY CHECK (id GLOB 'y_*' AND length(id) = 18),
  system_json  TEXT NOT NULL CHECK (json_valid(system_json)),   -- canonical JSON (§12.5.4)
  engine_key   TEXT NOT NULL,
  model_key    TEXT,
  created_at   TEXT NOT NULL
) STRICT;
CREATE TRIGGER lab_systems_no_update BEFORE UPDATE ON lab_systems BEGIN
  SELECT RAISE(ABORT, 'Lab systems are immutable');
END;

CREATE TABLE lab_runs (
  id               TEXT PRIMARY KEY CHECK (id GLOB 'u_*' AND length(id) = 18),
  kind             TEXT NOT NULL CHECK (kind IN ('shootout','screen','benchmark','pilot','canary','probe','rescore')),
  project_id       TEXT REFERENCES projects(id),
  state            TEXT NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','frozen','generating','scoring','listening','reported','cancelled','failed')),
  title            TEXT NOT NULL DEFAULT '',
  folder           TEXT NOT NULL UNIQUE,
  manifest_json    TEXT NOT NULL CHECK (json_valid(manifest_json)),
  manifest_sha256  TEXT,
  frozen_at        TEXT,
  uses_holdout     INTEGER NOT NULL DEFAULT 0 CHECK (uses_holdout IN (0,1)),
  estimate_json    TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(estimate_json)),
  report_path      TEXT,
  created_at       TEXT NOT NULL,
  finished_at      TEXT,
  CHECK (state IN ('draft','cancelled') OR (frozen_at IS NOT NULL AND manifest_sha256 IS NOT NULL)),
  CHECK (state <> 'reported' OR report_path IS NOT NULL)
) STRICT;
CREATE TRIGGER lab_runs_manifest_frozen BEFORE UPDATE OF manifest_json, manifest_sha256, frozen_at ON lab_runs
WHEN OLD.frozen_at IS NOT NULL BEGIN
  SELECT RAISE(ABORT, 'a frozen Lab manifest never changes');
END;

CREATE TABLE lab_entries (
  id           INTEGER PRIMARY KEY,
  run_id       TEXT NOT NULL REFERENCES lab_runs(id),
  system_id    TEXT REFERENCES lab_systems(id),
  voice_id     TEXT REFERENCES voices(id),
  item_key     TEXT,              -- '<suite>/<item>@<revision>' (§1.2.2)
  condition    TEXT CHECK (condition IN ('controlled','production','as_written','long_context')),
  seed         INTEGER,
  segment_id   TEXT REFERENCES segments(id),
  chapter_id   TEXT REFERENCES chapters(id),
  take_id      TEXT REFERENCES takes(id),
  listen_pick  INTEGER NOT NULL DEFAULT 0 CHECK (listen_pick IN (0,1)),
  state        TEXT NOT NULL DEFAULT 'planned' CHECK (state IN ('planned','rendered','failed','skipped')),
  created_at   TEXT NOT NULL,
  CHECK (segment_id IS NOT NULL OR chapter_id IS NOT NULL)
) STRICT;
CREATE INDEX lab_entries_run ON lab_entries(run_id);
CREATE INDEX lab_entries_take ON lab_entries(take_id) WHERE take_id IS NOT NULL;
CREATE INDEX lab_entries_chapter ON lab_entries(chapter_id) WHERE chapter_id IS NOT NULL;

CREATE TABLE lab_scorers (
  scorer_sha256  TEXT PRIMARY KEY CHECK (length(scorer_sha256) = 64),
  scorer_json    TEXT NOT NULL CHECK (json_valid(scorer_json)),
  lab_only       INTEGER NOT NULL CHECK (lab_only IN (0,1)),
  created_at     TEXT NOT NULL
) STRICT;

CREATE TABLE lab_scores (
  id             INTEGER PRIMARY KEY,
  take_id        TEXT NOT NULL REFERENCES takes(id),
  run_id         TEXT REFERENCES lab_runs(id),
  metric         TEXT NOT NULL,
  value          REAL,
  state          TEXT NOT NULL CHECK (state IN ('measured','pass','fail','not_run','not_measurable')),
  reason         TEXT,
  scorer_sha256  TEXT NOT NULL REFERENCES lab_scorers(scorer_sha256),
  created_at     TEXT NOT NULL,
  CHECK ((value IS NULL) = (state IN ('not_run','not_measurable'))),
  CHECK (state NOT IN ('not_run','not_measurable') OR reason IS NOT NULL)
) STRICT;
CREATE INDEX lab_scores_take ON lab_scores(take_id, metric);

CREATE TABLE listening_copies (
  id          TEXT PRIMARY KEY CHECK (id GLOB 'o_*' AND length(id) = 18),
  run_id      TEXT NOT NULL REFERENCES lab_runs(id),
  take_id     TEXT NOT NULL REFERENCES takes(id),
  mode        TEXT NOT NULL CHECK (mode IN ('matched','as_delivered')),
  path        TEXT UNIQUE,
  sha256      TEXT CHECK (sha256 IS NULL OR length(sha256) = 64),
  spec_json   TEXT NOT NULL CHECK (json_valid(spec_json)),
  file_state  TEXT NOT NULL DEFAULT 'present' CHECK (file_state IN ('present','missing','deleted')),
  created_at  TEXT NOT NULL
) STRICT;
CREATE INDEX listening_copies_take ON listening_copies(take_id);

CREATE TABLE lab_trials (
  id           INTEGER PRIMARY KEY,
  run_id       TEXT NOT NULL REFERENCES lab_runs(id),
  session_no   INTEGER NOT NULL CHECK (session_no >= 1),
  position     INTEGER NOT NULL CHECK (position >= 1),
  protocol     TEXT NOT NULL CHECK (protocol IN ('cmos','abx','mushra','mos','pronunciation')),
  mode         TEXT NOT NULL CHECK (mode IN ('matched','as_delivered')),
  copies_json  TEXT NOT NULL CHECK (json_valid(copies_json)),   -- listening copies in on-screen order
  takes_json   TEXT NOT NULL CHECK (json_valid(takes_json)),    -- the takes behind them, same order; never sent to the browser
  answer_json  TEXT CHECK (answer_json IS NULL OR json_valid(answer_json)),
  replays      INTEGER NOT NULL DEFAULT 0 CHECK (replays >= 0),
  repeat_of    INTEGER REFERENCES lab_trials(id),
  null_pair    INTEGER NOT NULL DEFAULT 0 CHECK (null_pair IN (0,1)),
  anchor       TEXT,
  excluded     TEXT,
  shown_at     TEXT,
  answered_at  TEXT,
  UNIQUE (run_id, session_no, position),
  CHECK ((answer_json IS NULL) = (answered_at IS NULL))
) STRICT;
