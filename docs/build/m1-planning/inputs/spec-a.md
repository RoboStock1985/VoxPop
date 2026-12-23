# M1 inputs, part A: what SPEC v1 §0–§7 already fixes for M1

Gatherer: SPEC v1 draft 1, §0–§7 (frozen copy `docs/build/m1-planning/spec-v1-draft1.md`, lines 54–3176).
Written 2026-12-22. Read-only survey: no code, SPEC or PLAN was changed.

## How to read this

- One row per item. "Line" is the line in the frozen copy, not in `docs/SPEC.md` (which the fold is changing).
- "What M1 must add" says what is missing for M1, not how to build it.
- Slice: M1a (Booth), M1b (one chapter end to end), M1c (Review), or M1 (more than one slice, or generally).
- "M0 code" is what is in `engine/voxpop_engine/` and `ui/src/` today: implemented, partly, stub, or none, with the path.
- Part 1 lists rules tagged M1, M1a, M1b, M1c, M1+ or "later". Part 2 lists M0 contracts M1 extends. Part 3 lists
  things reserved or stubbed. An item appears once, in the first part that fits; later parts point back to it.

## Summary

- **Counts.** 43 tagged rules (Part 1, A1–A43: 41 for M1, 2 "later"), 53 M0 contracts M1 extends (Part 2, B1–B52 and
  B4a), 6 further stubs (Part 3, C1–C6), 20 gaps (G1–G20) and 13 conflicts (K1–K13).
- **What §0–§7 fix in full for M1:** the bodies of `POST /segments/{id}/renders` and `/circle` (M1a); the Estimate and
  its action types (M1a waits, M1b chapter and book renders); `voice_id` in the Booth body; the `chapter:` topic; the
  `chapter.progress` and `render.done` payloads; the `run_finished` and `overnight` alert keys; StateView `chapters`;
  EngineView `install`; the `library_root_win` setting; upload rules; id prefixes for every M1 entity. Everything else
  in §6.14 is a path list ("shapes only"), to be specified in full when built.
- **What M0 built ahead:** a table for almost every M1 entity (assets, blocks, edits, flags, roles, lexicon, manuscript
  revisions, renders, voices, exports, listen log, approvals), plus plumbing that nothing uses yet: the `chapter:` topic, the
  per-chapter throttle, the alert keys, stub fields (`chapters: []`, `install: null`), stored peaks, the arbiter's wait
  estimate, the mirror item for paid takes. No M1 route exists.
- **Largest gaps:** the undefined default delivery preset (G1); no rules for copying from ChapterStream and no port
  ledger (G2); no route for chapter files (G4), the 15-minute checkpoint's approval (G5), run-level controls
  (G6), backups and restore (G7), Review's data (G15) or calibration labels (G16).
- **Largest conflicts:** "render" names both a take request and a master (K4); "the line's current recipe" isn't stored
  (K3); M1's first migration could run without its backup (K6); events are built from the database (K7); chapter takes
  would reach Booth streams (K1).

## Part 1. Rules tagged M1, M1a, M1b, M1c, M1+ or "later"

Found with `grep -n -E "M1|[Ll]ater|[Rr]eserved|[Ss]tub"` over lines 54–3176, then read in context. Tags for M2 and later
milestones are left out, except "later", which the brief asks for (rows A42–A43).

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code |
|---|---|---|---|---|---|
| A1 | §0 rule 4 (92–94) | NQ thresholds are never weakened to let a model pass. A threshold changes only with calibration data behind it, recorded per judge with that evidence. "Calibration is M1c." | The calibration protocol of PLAN §15 (1674–1680): about 300 labelled segments with planted defects, recall and false flags per defect type, pass targets the owner confirms before labelling (PLAN §19.18), the chapter proof's match-rate floor, and a fresh placement decision. Thresholds stored with their evidence. | M1c | Partly. Table `nq_thresholds` with `evidence_json` (`engine/voxpop_engine/sql/schema_v1.sql:426-431`). No calibration code, no labelling route or screen. |
| A2 | §0 rule 5 (95–98), tagged "(M1+)" | Manuscript text is stored per revision and never altered by normalisation, the lexicon, LLM passes or direction; those live in the performance layer. NQ compares a take with the expected spoken text (performance layer applied, markup removed), never with tags. | Manuscript revisions from import, the performance layer (spoken-form normalisation, lexicon, per-line edits), and one derivation of "expected spoken text" that NQ, chapter proof and the timing map all use. | M1b (edits in M1c) | Partly. The Booth keeps the typed text and derives `spoken_text` without fault tokens (`docs/build/spec-errata/pipeline-flow.md:8-12`). Schema has `manuscript_revisions`, append-only `block_texts` and `segment_texts` (with `normaliser_version`, `splitter_version`, `lexicon_sha256`), `edits`, `lexicon_entries` (`schema_v1.sql:52-124, 174-251, 253-269`). No importer, normaliser or lexicon code. |
| A3 | §1.2.2 `a` (328) | Asset: a stored file that isn't a take, render or export (reference clip, raw recording, room tone, cover, consent document, derived engine reference, ZONOS3 embedding, imported manuscript file). Random id. "Schema in M0; used M1+." | Assets for the first voice's clips and derived engine references (M1a); the imported manuscript file and the bed (M1b). | M1a, M1b | Stub. Table `assets` (`schema_v1.sql:272-292`; kinds include `reference_clip`, `derived_reference`, `manuscript_file`, `bed`, `upload`). Nothing mints `a_` ids. |
| A4 | §1.2.2 `b` (329) | Block: a manuscript unit within a chapter (heading, paragraph, scene break, footnote). Random id. "Schema in M0; M1." | Import and chapter detection create blocks and their per-revision texts; narrate or skip per item (PLAN §9.1). | M1b | Stub. Tables `blocks`, `block_texts` (append-only triggers) (`schema_v1.sql:86-124`). `states.py:37` reads `blocks` when it derives a line's state. Nothing creates blocks. |
| A5 | §1.2.2 `e` (332) | Edit: a performance-layer entry on a line or span (respelling, direction note, adaptation). Random id. "M1." | Per-line edits with their scope ("this line, this book, all books, or the manuscript", PLAN §4.3, §9.2). | M1b, M1c | Stub. Table `edits` (kinds `respell`, `direction`, `adaptation_*`, `pause`) (`schema_v1.sql:229-251`). No code. |
| A6 | §1.2.2 `f` (333) | Flag: a Review flag from NQ, a chapter-proof difference, or a mark made with X. Random id. "M1." | Flags from NQ Listen and chapter-proof differences (M1b); X marks, J/K, Enter-accept with a reason, and approval only with no unresolved flags (M1c). | M1b, M1c | Partly. Table `flags` (`schema_v1.sql:727-749`); the segment-state rule already counts `open` and `fixed` flags (`engine/voxpop_engine/states.py:28, 73`). Nothing creates flags. |
| A7 | §1.2.2 `k` (338) | Role: a castable part. Random id. "M1 (narrator); M6." | One narrator role per project (the Cast step with one narrator). | M1b | Stub. Table `roles`, one narrator per project (`schema_v1.sql:127-142`). No code. |
| A8 | §1.2.2 `l` (339) | Lexicon entry: global, per book, or a per-engine override. Random id. "M1." | The lexicon of PLAN §9.2 and its routes (row A32). | M1b | Stub. Table `lexicon_entries`, unique per (project, engine, term) (`schema_v1.sql:253-269`). No code. |
| A9 | §1.2.2 `m` (340) | Manuscript revision. Random id. "M1." | Revision 1 at import; a text edit makes a new revision and marks only the affected lines stale (PLAN §9.1). | M1b | Stub. Table `manuscript_revisions` (`schema_v1.sql:52`); `dbcheck.py` checks it. Nothing creates one. |
| A10 | §1.2.2 `r` (345) | Render: an assembled chapter master, or other assembly, with its segment manifest. Random id. "M1." | Assembly and mastering (M1b); freezing at approval (M1c). | M1b, M1c | Stub. Tables `renders`, `render_segments` (`schema_v1.sql:665-718`); path helper `Library.work_master()` (`engine/voxpop_engine/library.py:222-224`). No code. |
| A11 | §1.2.2 `v` (349) | Voice. Random id. "Schema in M0; M1." | The first voice: upload clips, the clip gate on the raw clips, Whisper-checked transcripts, one-tick "your own voice" rights (PLAN §15, 1647–1648). | M1a | Stub. Tables `voices`, `voice_rights`, `voice_engines`, `voice_clips` (`schema_v1.sql:300-394`). Only the fixture preset voice exists (`records.ensure_fixture_voice`, `engine/voxpop_engine/records.py:150-172`). |
| A12 | §1.2.2 `x` (351) | Export: one encoded deliverable file (chapter MP3, M4B, retail sample, sync file). Random id. "M1 (chapter files); M2." | Export of a Booth take (M1a, "circle; export"); chapter files with pre-delivery QA on the decoded MP3 (M1b). | M1a, M1b | Stub. Table `exports` (`schema_v1.sql:781-801`). No code. |
| A13 | §1.6 (514–516) | `config.VERSION` is SemVer `0.<milestone>.<patch>`; M1's builds are `0.1.x`. It appears in `VP_READY`, `/api/health`, logs and sidecars. | Bump to `0.1.x` everywhere the version lives, and keep them equal. | M1 | Partly. `config.py:16` says `0.0.1`; the launcher says `0.0.1` (`launcher/VoxPop.cs:53-54, 65`), kept equal by a T0 test (§2.6). `db.py:27` has its own `APP_VERSION = "0.0.0"`, recorded in `migrations.app_version`. `ui/package.json:4` already says `0.1.0`. |
| A14 | §1.8.6 (714) | `Projects\<slug>_<id6>\takes\`: circled, approved and paid takes, mirrored as FLAC named by take id. "(M1)" | Mirroring of circled and approved takes in the background, so the GPU never waits for the copy (PLAN §5.3); §13.6 has the detail. | M1b | Partly. A `mirror` work item (lane `io`) is queued for paid takes only (`states.py:270-278`); no `io` runner exists, since the flow registers only a `cpu` runner (`engine/voxpop_engine/scheduler.py:718`). Columns `takes.mirror_state`, `mirror_path` and their index exist (`schema_v1.sql:511`); recovery's purge already handles mirror files (`recovery.py:275-293`). |
| A15 | §1.8.6 (716) | `Voices\<slug>_<id6>\`: one folder per voice, holding clips, references and consent files. "(M1+)" | The first voice's clips and derived references in its folder (own-voice consent is a tick, with no document). | M1a | Partly. `Library.voice_dir()` (`library.py:210-211`); `Voices\` is made at start (`library.py:31, 163-168`). The fixture voice records a folder name but no files (`records.py:162`). |
| A16 | §2.1 (814) | `docs/engines/<engine key>.md`: "M1+: one per engine (PLAN §16)". PLAN §16 lists its content: source, revision, licence, size, environment, start command, endpoint, format, features, and the parameter mapping. | `docs/engines/chatterbox.md` for the parity engine, with its parameter mapping. | M1 | None. `docs/engines/` doesn't exist. |
| A17 | §4.3 (1192, 1219–1220) and §6.7 (2599) | Library sources in order: `--library`, `VOXPOP_LIBRARY`, the stored setting, `--default-library`. A changed setting takes effect at the next engine start; the engine never moves files; "moving the library is §13's (M1+)". Setting `library_root_win` (M1b): a Windows path on a local drive, the only path a client may send. | Changing the library from the first-run checklist and Settings (PLAN §4.4); whatever §13 says about moving. | M1b | Implemented ahead of M1b. `library_root_win` is registered (`engine/voxpop_engine/settings.py:121`) and read at start-up (`engine/voxpop_engine/__main__.py:359-368`, `config.py:276-277`). No move. §4.3 calls the setting `library_root`; the code and §6.7 use `library_root_win`. |
| A18 | §4.5 step 12 (1270) | `VP_STARTING recover`: interrupted work back to queued, GPU lane paused, `tmp/` and stale `.part` swept. "M1+: reconcile." | The start-up reconcile (§13.7) after recovery, and the reconcile after a restore. | M1b | Partly. `recovery.recover` does §13.5.2 steps 1–7 (`engine/voxpop_engine/recovery.py:1-12`). No reconcile: only the property name `last_reconcile` exists (`settings.py:228-229`). |
| A19 | §6.2 (2413) and §6.14 (2839–2840) | Upload routes (M1a+) state their own type and limit; they take `multipart/form-data` or a raw `audio/*` body, answer 413 `too_large` above the route's limit, and write through §1.8.8's `.part` files. | Each upload route's types and limit: voice clips (M1a), manuscript files (M1b). | M1a, M1b | Partly. The 1 MiB body rule has an opt-out list, `create_app(raw_body_prefixes=…)` (`engine/voxpop_engine/app.py:226-234, 490`); `python-multipart` is in `control`'s lock (`setup/envs/control/requirements.in:9`). No upload route. |
| A20 | §6.2 (2417) | 201 for a record created at once ("later routes"). | M1 routes that create records at once (project, voice, lexicon entry, flag) answer 201. | M1 | None. No route answers 201. |
| A21 | §6.4 (2474) and §6.9 (2688–2689) | `POST /api/v1/segments/{segment_id}/renders` (M1a): another take of a line. Same body as the Booth's, without `text`; omitted fields take "the line's current recipe"; 202 `{"segment", "work_item"}`. | The route. Also where "the line's current recipe" is stored (Conflict K3). It serves M1c's R key and "a fix re-takes the flagged line only". | M1a (used by M1c) | None. Segments store no recipe (`schema_v1.sql:145-170`). |
| A22 | §6.4 (2475) and §6.9 (2691–2692) | `POST /api/v1/segments/{segment_id}/circle` (M1a): `{"take_id"}` → 200 `{"segment"}`; a take of another line is 400 `bad_request`. | The route and the owner's circle in the UI (M1a), and M1c's C key. | M1a | Partly. NQ's automatic circle (`circled_by` `nq`, never replacing an owner's circle) is built (`scheduler.py:897-934`). No route; the UI can't circle. |
| A23 | §6.4 (2478) and §6.10 (2721–2726) | `GET, HEAD /api/v1/takes/{take_id}/preview` (M1a): the take through the code and settings of the default delivery preset, cached, with the same Range rules. From M1a the Booth plays `/preview`; M0's UI plays `/audio`, labelled "take (unmastered)". | The route, the cache, and a definition of "the default delivery preset", which no part of SPEC v1 gives (Gap G1). | M1a | None, and one leftover that contradicts it. `audio.preview_wav_bytes` (`engine/voxpop_engine/audio.py:206-224`) is an unused LyreBird copy that peak-normalises every preview to −1 dBFS ("video_edit"), which §6.10 rejects (Conflict K2). The UI plays `/audio` as "take N (unmastered)" (`ui/src/screens/booth/BoothPreview.tsx:149`). |
| A24 | §6.4 (2479) | `GET /api/v1/takes/{take_id}/peaks` (M1a): waveform peaks. §6 gives no response shape. | The response shape and the waveform on the take card. | M1a | Partly. Each take stores §13.4.5's peaks blob: min/max pairs as signed bytes, up to 600 bins (`engine/voxpop_engine/takes.py:61-80`, `schema_v1.sql:473`). A second, LyreBird form, `audio.compute_peaks` (JSON pairs, `audio.py:173`), also exists (`docs/build/followups-open.md:153-155`). No route. |
| A25 | §6.4 (2485) | `GET /api/v1/work-items` (M1b): list work items. Only §6.2's list rules apply. | Its filters (chapter, state, lane, kind) and paging. | M1b | None. Only one item and its cancel exist (`engine/voxpop_engine/routes/booth.py:354-358`). |
| A26 | §6.4 (2498) and §6.12 (2744–2791) | `POST /api/v1/estimates` (M1a waits; M2 costs). The Estimate shape is fixed: `estimate_id` (`est_` + 22 base64url characters, in memory for 10 minutes, single use), `expires_at`, `action_type`, `action_sha256`, `wait` (`kind`: `none`, `load`, `switch`, `compile`, `queue`; `min_s`, `max_s`, `source`, `pauses`, `choices`), `cost` (null for local engines), `needs_confirmation`, `confirmation_reasons`, `blocked`. Action types: `booth.perform`, `segment.render` (M1a); `chapter.render`, `book.render` (M1b). | The route for the M1a types (waits only), then the M1b types. The button wording that shows the wait (PLAN §4.3). | M1a, M1b | Partly. The arbiter builds §6.12's `wait` object (`Announcement`, `GpuArbiter.announce`; `engine/voxpop_engine/arbiter.py:960-985, 1394-1420`). No route, no estimate store, no `action_sha256`. |
| A27 | §6.7 (2581) | StateView `chapters`: a list of `chapter.progress` payloads; M1b: chapters with queued or running work; `[]` before. | Fill it from the in-memory chapter counters (§7.4). | M1b | Stub. `"chapters": []` and `"spend": None` (`engine/voxpop_engine/routes/state.py:88`). |
| A28 | §6.8 (2634) | EngineView `install`: `{"size_bytes", "expected_s", "notes"}` or null; M1b: the first-run checklist's "Install · size · time" (PLAN §4.4). | The values for each engine. What "Install" does is not fixed: §4.13 keeps building an environment a deliberate step inside WSL, and no install route is reserved (Gap G13). | M1b | Stub. `"install": None` and `"paid": None` (`engine/voxpop_engine/envs.py:230`). SPEC §18.9.2 (frozen copy 10027) dates the Install buttons M4a (Conflict K9). |
| A29 | §6.9 (2666) | `voice`: exactly one of `preset` (a key from the engine's `presets`) or `voice_id` (a `v_` id, "from M1a"). | Accept `voice_id`; resolve the voice's per-engine record and its prepared reference. | M1a | Stub. The route checks the shape (`routes/booth.py:258-262`); the flow refuses everything but `{"preset": "default"}` with `bad_request` (`scheduler.py:766-768`). The UI type already allows `voice_id` (`ui/src/api/types.ts:42-46`). |
| A30 | §6.10 (2727) | Chapter-length audio (M1b) is served from its file with the take audio's Range rules, never from memory. | `GET /api/v1/renders/{id}/audio` (row A33). | M1b | Partly. The take audio code streams from the file with Range, ETag, 304 and 416 (`serve_audio`, `routes/booth.py:183-243`); it is written for takes. |
| A31 | §6.14 (2830) | Projects and chapters (M1b): `/api/v1/projects`, `/projects/{id}`, `/projects/{id}/chapters`, `/chapters/{id}`, `/chapters/{id}/segments` (paged), `/chapters/{id}/renders`. Shapes only; each family is specified in full when built, with a row in §6.1's change log. | The full contracts: New project, chapters set to narrate or skip, the chapter's lines, and starting a chapter's render. Also which "render" `/chapters/{id}/renders` means (Conflict K4). | M1b | None. Only the Booth's own project and chapter rows (`records.ensure_booth`, `records.py:37-62`). |
| A32 | §6.14 (2831) | Manuscript and lexicon (M1b, M2): `/api/v1/projects/{id}/manuscripts`, `/api/v1/lexicon`, `/api/v1/suggestions`. | Import and revisions, and the lexicon (M1b). `/suggestions` is the LLM inbox, M2. | M1b | None. |
| A33 | §6.14 (2832) | Masters and Review (M1b–M1c): `/api/v1/renders/{id}`, `/renders/{id}/audio` (Range, from the file), `/api/v1/chapters/{id}/flags`, `/chapters/{id}/listening`, `/chapters/{id}/approve`. | Masters and their audio (M1b); flags, the listen log and approval (M1c). | M1b, M1c | None. |
| A34 | §6.14 (2833) | Voices (M1a): `/api/v1/voices`, `/voices/{id}`, `/voices/{id}/clips` (upload), `/voices/{id}/rights`. | The full contracts, including the clip gate's result, the Whisper transcript the owner confirms, and the one-tick rights. | M1a | None. |
| A35 | §6.14 (2834) | Exports and deliveries (M1a, M2): `/api/v1/takes/{id}/exports`, `/api/v1/exports/{id}/file`, `/api/v1/projects/{id}/deliveries`. | Take exports (M1a). M1b's chapter files have no route here (Gap G4). | M1a | None. |
| A36 | §6.16 (2869) | SegmentView `space`: `booth` in M0, `project` from M1b, `lab` from M4, `client` later; storage is §12's. | Project lines in every view and event. | M1b | Implemented: derived from the project's kind (`engine/voxpop_engine/views.py:296`). `client` has no storage: `projects.kind` has no such value (`schema_v1.sql:39`). |
| A37 | §7.2 (3011) | Topic `chapter:<chapter id>`: every line of a chapter, with no `take` events (M1b). The regex is fixed; a stream gets each change once, under its most specific topic. | Publish chapter lines' deltas under it, and keep chapter takes out of `booth` streams. | M1b | Partly. `TOPIC_RE` accepts it (`engine/voxpop_engine/events.py:51-52`), `parse_topics` checks the chapter exists (`routes/events.py:62-79`), and `wiring.segment_delta` already uses `chapter:<id>` for non-Booth lines (`engine/voxpop_engine/wiring.py:149-157`). But a `take` event goes to every `booth` subscriber without checking it is a Booth take (`events.py:200-205`; `docs/build/spec-errata/events-stream.md:3-8`). |
| A38 | §7.3 (3047, 3067) | `chapter.progress` (M1b): to every stream; a snapshot per chapter at most every 500 ms; payload `{"chapter_id", "project_id", "counts": {"<segment state>": int}, "eta_s", "updated_at"}`. | The publisher, fed by in-memory counters (§7.4, row B48). | M1b | Partly. The bus already throttles it per chapter (`events.py:207-209`). No publisher. |
| A39 | §7.3 (3048, 3068) | `render.done` (M1b): to every stream when a chapter master is built; a state change; `{"render_id", "chapter_id", "project_id"}`. | Publish it after each master build, including the re-masters after Review fixes (PLAN §9.8). | M1b | Partly. The bus delivers it as a state change (`events.py:15-16`). No publisher. |
| A40 | §7.7 (3142) | Alert `run_finished:<chapter id>:<YYYYMMDD-HHMMSSZ>`, level `info`, when a chapter render finishes (M1b). | Raise it at the end of a chapter run. | M1b | Partly. Key builder and title "Chapter finished" (`engine/voxpop_engine/evidence.py:168-169, 1324-1350`); the launcher shows each new alert as a tray balloon while no window is connected, `gpu_wedged` always (`ShowAlerts`, `launcher/VoxPop.cs:4802-4830`; `AlertItem.AlwaysShow`, `:2495-2498`). No publisher. |
| A41 | §7.7 (3143) | Alert `overnight:<YYYYMMDD>`, level `info`, when the overnight summary is ready (PLAN §4.4) (M1b). | The summary itself: lines rendered, lines that need the owner's ear, failures, GPU incidents (PLAN §4.4, 262–265; §10 counts the incidents, frozen copy 5847), what counts as "overnight", and where the Continue card reads it (Gap G9). | M1b | Partly. Key builder only (`evidence.py:1345-1346`). |
| A42 | Outside clients, "later": §0 rule 1 (74), §1.2.1 (309), §1.2.3 (382), §5.1 (1812), §5.3.1 (1889), §5.3.4 (1955), §5.3.6 (1976–1997), §6.14 (2837), §6.16 `space: client` (2869) | ChapterStream or another local program may later call API v1 with a `vpc_` bearer token, scopes `engines.read`, `tts.render`, `takes.read`, never admin, settings, keys, budgets or paid engines; only its SHA-256 is kept in the key file's `clients` section. In API 1.0 any `Authorization` header is 401. | Nothing. Not built until the owner asks (PLAN §15, "Later"). §5.3.6 is fixed now so that adding clients later changes nothing for the UI. | later (not M1) | None, by design. |
| A43 | §1.7.1 (561) | Ports 8688–8689: later served engines (vLLM-Omni, SGLang-Omni), "later". | Nothing. | later (not M1) | None. |

## Part 2. M0 contracts that M1 extends

Untagged rules (they hold from M0) that M1's features build on. Rows already in Part 1 are not repeated.

### Ground rules (§0)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code |
|---|---|---|---|---|---|
| B1 | §0 rule 3 (84–91) | No silent fallback of device, precision, model, engine or provider. Every check has an explicit state; `not_run` and `not_measurable` never count as passed. Every failure is recorded with a reason and shown. | The same for M1's new checks: the clip gate, chapter proof, mastering targets, pre-delivery QA, import warnings (the "abridged" warning, PLAN §9.1) and retries within limits. M1a's exit test: "no take ever shows 'passed' without a check" (PLAN §15, 1650). | M1 | Implemented for Booth takes: the verdict reads `not_run` until a check finishes (`engine/voxpop_engine/views.py:46, 230-232`). |
| B2 | §0 rule 6 (99–100) | Takes and masters are FLAC. Each deliverable is encoded exactly once, from its master, and every deliverable check runs on the decoded file. | Chapter MP3s encoded once from the master, with pre-delivery QA on the decoded MP3 (PLAN §15, 1660); a Booth take export follows the same rule. | M1a, M1b | Partly: takes are FLAC (`audio.encode_take`, `engine/voxpop_engine/audio.py:253`). No masters or exports. |
| B3 | §0 rule 7 (101–105) | Every take records who voiced it, the environment lock, device, precision, seed, resolved settings and every processing pass with its generative flag; no take without provenance. | A cloned voice in the provenance (voice id, reference hash); masters' per-second manifest; each mastering pass with its generative flag; each export's encoder settings. | M1a, M1b | Implemented for takes: derived recipes `q_` (`engine/voxpop_engine/records.py:85-123`; `voice_id` and `voice_ref_sha256` are recipe fields, `records.py:26`); TakeView `passes` and `generative` (`views.py:252`). |
| B4 | §0 rule 11 (127–136) | Every GPU-heavy action under lease v1; lazy loads; admission checks VRAM and RAM; idle unload; never kill a host in a GPU section or on a timeout; never `wsl --shutdown`. | Whole-chapter and overnight renders under the same rules. | M1b | Implemented on fakes. The real-mode engine path has never run (`docs/build/followups-open.md:24`). |
| B4a | §0 rule 10 (121–126) | The engine never imports torch, a CUDA library or a model library; a T0 test asserts `import torch` fails in `control`. Only hosts import them, and a library that starts CUDA on import loads only inside a leased `load`. §1.1.2 (213–214) adds that worker-side modules import only the standard library, numpy and soundfile at module level. | M1's ports that run in the engine (importers, normaliser, segmenter, assembly through ffmpeg) stay torch-free; anything that needs a model or torch (clip transcripts, the NQ port, chapter proof) runs in the `nq` worker or a host. | M1 | Implemented (the T0 test). |
| B5 | §0 rule 12 (137–138) | The UI offers, and the API accepts, only parameters whose capability test showed a measurable effect. | The Engine room "with only tested controls" (PLAN §15, 1649). | M1a | Implemented in the engine: `registry.manifest` offers a param only when its probe measured an effect, plus `seed` (`engine/voxpop_engine/registry.py:457-471`). But the measured manifest is never read: `DEFAULT_CAPABILITIES_DIR` is `<repo>/capabilities`, which doesn't exist (`registry.py:411`), and a missing file reads as `{}` (`registry.py:438-449`), so the engine serves the provisional facts (call 120 s, load 180 s, determinism `not_run`) instead of window 1's measured 64 s, 137 s and `seed_reproducible` in `engine/voxpop_engine/capabilities/chatterbox.json` (follow-up in `docs/build/done/w1-decide.md:110-111`). Even once it is read, that manifest (provisional under D13) gives `effect: false` for `cfg_weight` and `exaggeration` and did not probe `temperature`, `repetition_penalty`, `min_p` or `top_p`, so `chatterbox-en` offers `seed` only either way. No Engine room in the UI. |
| B6 | §0 rule 13 (139–141) | What the UI plays comes from the same code and settings as the default delivery preset; Review plays the master; any other audition is labelled. | M1a: the Booth plays `/preview` (A23). M1c: Review plays the master, re-mastered after each fix (PLAN §9.8). | M1a, M1c | Partly: the Booth plays the unmastered take and labels it so (`ui/src/screens/booth/BoothPreview.tsx:149`). |
| B7 | §0 rule 14 (142–147) | Tests use fake workers and never load a real model; real-GPU checks run only in a window, with the card checked idle, under the real lease. | Fakes for M1's new work (chapter renders, mastering, proof, import); M1b's exit runs "on fakes in the test suite and then on Chatterbox" (PLAN §15, 1664–1667). | M1 | Implemented: fake TTS and ASR with fault injection (`engine/voxpop_engine/fake_tts.py`, `fake_asr.py`, `faults.py`). |

### Names, ids, time, units, errors and versions (§1)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code |
|---|---|---|---|---|---|
| B8 | §1.1.3 (219–237) | Name grammar: registry keys (including delivery profiles and presets) kebab-case, at most 40 characters; JSON fields and settings keys snake_case; events dotted snake_case; paths lowercase, plural collections; database naming; British spelling. | Names for M1's routes, fields, events, delivery profile and presets. | M1 | Implemented as convention. |
| B9 | §1.1.4 (239–269) | `chatterbox` is the parity host; model `chatterbox-en` narrates; `chatterbox-mtl-v2` is Lab-only and never narrates (PLAN §19.15); the judge is `faster-whisper-large-v3`. | M1 narrates with `chatterbox-en` only. The default narrator engine is Chatterbox parity (PLAN §19.20), but no setting names it (Gap G11). | M1 | Implemented (`engine/voxpop_engine/registry.py`). |
| B10 | §1.1.5 (271–289) | The UI uses the studio's words (line, Perform, take, circle, pickup, book, narrator, Pass/Listen/Retry, the rail's Script, Cast, Perform, Review, Deliver) and never a code name where a studio word exists; `not_run` is never shown as Pass. | Every M1 screen. "Render" is both the code name for Perform and the name of the master entity (`r_`) (Conflict K4). | M1 | Partly: the Booth shows raw work-item states such as "dispatched" (`docs/build/followups-open.md:81`). |
| B11 | §1.2.1 (293–317) | Random ids of 16 hex digits, minted by the engine before a file is named after the record; derived ids for recipes and judges; short ids only in names people read; outside ids stored verbatim. | Ids for A3–A12. | M1 | Implemented (`engine/voxpop_engine/ids.py`). In use: `p c s t w n i v`, derived `q j`. |
| B12 | §1.2.2, entities without an id (355–373) | Rights record and per-engine voice record (keyed by the voice id, and voice id plus engine key); title record, narration record and production lock (project id; break-lock notes by row id); listen log, waiver, approval (chapter or render id plus a row id); lexicon snapshot, normaliser and splitter versions (a SHA-256 or a version string). | M1a: rights and per-engine records. M1b: the 15-minute checkpoint's approval (it locks nothing: the production lock and its break-lock notes are M2's, PLAN §15 M2 line 1702 and SPEC §12.9.6 at 7353), lexicon snapshots and normaliser and splitter versions. M1c: listen log, waiver, approval. | M1a, M1b, M1c | Partly, in the schema: `voice_rights`, `voice_engines` (`schema_v1.sql:325-376`), `plays`, `approvals` (`schema_v1.sql:751-773`), `segment_texts.normaliser_version`, `splitter_version`, `lexicon_sha256` (`schema_v1.sql:183-185`). Nothing stores a production lock: `projects` has no such column (`schema_v1.sql:37-49`). |
| B13 | §1.2.3 (375–388) | Worker request ids `<work item id>:<n>`, n counting dispatches; tokens; `_sha256` hashes; `_rev` revisions. | Retries of chapter lines keep one id per dispatch. | M1b | Implemented (`work_items.dispatch_n`, `schema_v1.sql:592`). |
| B14 | §1.3 (389–403) | Instants in UTC, 24 characters; names with `YYYYMMDD` or `YYYYMMDD-HHMMSSZ`; a daily job runs once per UTC day; the UI shows local time; timeouts on a monotonic clock; positions in audio in seconds. | The overnight summary's day (A41) is a UTC day; Review timecodes and the QC sheet's mm:ss are positions in seconds. | M1b, M1c | Implemented (`ids.py`). |
| B15 | §1.4.1 (407–435) | Units: dBFS without the sine correction (as ACX measures), LUFS, dBTP, LU, `_wpm`, `_char` spans, `_word`, `_frame`. | Mastering targets (RMS, peak, noise floor, LUFS reported), the pace check (wpm), anchors and the timing map (`_char`, `_word`). | M1b | Partly: dBFS analysis of takes (`audio.analyze`, `audio.py:104`). No LUFS or true-peak measurement anywhere in the engine. |
| B16 | §1.5 (457–510) | The error body; generic codes (409 `conflict`, 404 `file_missing`, 413, 416); checks record `pass`, `fail`, `not_run` or `not_measurable`, and sections may add states. | States for the clip gate, chapter proof (blocking and flagged differences), mastering targets and pre-delivery QA; M1's own error codes (B37). | M1 | Implemented for M0 (`engine/voxpop_engine/app.py`; `views.NQ_VERDICTS`, `views.py:46`). |
| B17 | §1.6 (512–546) | API minor versions only add; each milestone that adds routes, fields or events bumps the minor version and adds a row to §6.1's change log. Worker protocol v1 only adds optional fields, commands and events. The schema version is `PRAGMA user_version`; migrations are forward-only, numbered, each in one transaction after a backup; an engine refuses a newer database. JSON documents on disk carry `schema`. | An API 1.x bump with its change-log row and a regenerated `docs/api/openapi-v1.json` (§1.6 bumps per milestone; M1 ships three slices apart, so it must say whether each slice bumps); migration 2 (schema v2) for what M1 adds; `schema: 1` on new documents (mirror sidecars, master manifests, export sidecars). | M1 | Implemented: `API_VERSIONS` 1.0 (`app.py:45`; `routes/state.py:22`); `MIGRATIONS = [migration_1]` (`engine/voxpop_engine/db.py:64-65`); `tools/export_openapi.py` writes `docs/api/openapi-v1.json` (35 paths; its `info.version` holds the app version, 0.0.1, not the API version). |

### Paths and storage (§1.8)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code |
|---|---|---|---|---|---|
| B18 | §1.8.2 (621–647) | `work/` holds takes as FLAC, NQ word rows and transcripts; `work/_quarantine/` holds unknown files a reconcile finds, never deleted; `tmp/` is swept at start-up. | Working masters (§13 puts them in `work:masters/`) and the reconcile's quarantine. | M1b | Partly: `work:takes/…` and `work:nq/…` in use (`engine/voxpop_engine/library.py:214-220, 289-292`); `work_master()` and `work_quarantine()` exist but nothing calls them (`library.py:222-235`). |
| B19 | §1.8.6 (707–728) | The library's six folders (`Projects`, `Voices`, `Recordings`, `Lab`, `Exports`, `Backups`) plus `_quarantine\`; project and voice folders named `<slug>_<id6>`, fixed at creation; a local drive, not OneDrive. | Project folders at New project (M1b) and voice folders (M1a); frozen masters and chapter files inside the project folder (§13). | M1a, M1b | Implemented (`library.py:31, 106-111, 163-168, 206-211`; `config._check_library`, `engine/voxpop_engine/config.py:200-219`). Leftover: `Paths.library_dir` points at a `Library/` folder and `Paths.ensure()` would make it; neither is called (`config.py:184-198`; `docs/build/followups-open.md:66`). |
| B20 | §1.8.8 (744–767) | Stored paths `work:…` and `library:…`; no client sends a path except the library root; files are served by id; Windows paths only in `_win` fields; slug and Windows-name rules; relative paths of at most 200 characters; atomic writes through `.part`; a library file is never overwritten. | Uploads (clips, manuscripts) arrive as bytes, never paths; exports and masters are named by these rules; "show in Explorer" values are `_win` fields. | M1 | Implemented (`engine/voxpop_engine/library.py`). |
| B21 | §1.8.6 `Backups\` (720) with §4.5 step 18 (1276) | Database backups go to the library's `Backups\`; after ready, step 18 runs maintenance such as the daily backup. | `approval` backups (M1c); `manual` and `prerestore` backups and restore from Settings → Backups (§13.8.3, M1b); maintenance every 6 hours (§13). | M1b, M1c | Partly: `daily` and `premigrate` backups (`engine/voxpop_engine/backup.py`; the reasons `approval`, `prerestore` and `manual` are already listed, `backup.py:29-30`). Step 18 runs once after ready (`engine/voxpop_engine/__main__.py:541-555, 825`). No route (Gap G7). |

### Repository (§2)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code |
|---|---|---|---|---|---|
| B22 | §2.2 (851–880) | Copies come from LyreBird's commit only, are renamed in the same change, and nothing is copied "for later"; origins are recorded only in §2 and §19; the copy-hygiene test (§1.1.1) refuses any path into `repos/ChapterStream`. | M1 copies mostly from ChapterStream (importers, normaliser, NQ port, mastering chain, clip gate). §2.2 says nothing about that (Gap G2). | M1 | Implemented: the copy-hygiene test (T0). |
| B23 | §2.5 (916–936) | `THIRD_PARTY_NOTICES.md` is generated from the locks and records each input's SHA-256; a T0 test fails when an input changes. | Regenerate when M1b adds import packages to `control` (ChapterStream's `backend/services/document_text.py:44, 55, 68` imports `pypdf`, `docx` and `striprtf`; none is in `setup/envs/control/requirements.lock.txt`) and when the UI gains a package. A changed `control` is rebuilt from its new hash-checked lock, never by a resolving install (§0 rule 9, 112–120). | M1b | Implemented (`tools/make_notices.py`). |
| B24 | §2.4 (900–914) | Nothing writes into the repo at run time. | Importers and exports write only to `work:` and the library. | M1 | Implemented (an e2e check). |

### Processes, start-up and the launcher (§3, §4)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code |
|---|---|---|---|---|---|
| B25 | §3.2 (984) and §3.3 (1000–1026) | ffmpeg and ffprobe run as one-job helpers on the CPU lane. On a timeout or cancel: SIGTERM, 10 s, then the helper is abandoned and logged, never SIGKILLed; `subprocess.run(…, timeout=…)` is never used. | Mastering, encoding, decoding for QA and loudness measurement as helper jobs on the `cpu` lane, each with a timeout (§0–§7 fix none). | M1b | Partly: `engine/voxpop_engine/helpers.py` (never-killed helpers, `GRACE_S` 10 s). The scheduler has lanes `gpu`, `cloud`, `cpu`, `io` (`scheduler.py:52`) but only a `cpu` runner, for NQ checks (`scheduler.py:718`). No ffmpeg job. |
| B26 | §3.2, Tier 1 (989–990) | At most one GPU host alive; the CPU nq worker doesn't count. | If M1c's calibration moves NQ to the GPU (PLAN §6, 431–436), Tier 1 runs chapter-level passes (TTS, then NQ, then retries), and the switch contracts (§6.9 `when`, §6.12 `wait.kind` `switch`) come alive inside M1. | M1b, M1c | Implemented for one host. `nq_placement` is read only at start (`docs/build/followups-open.md:59`). |
| B27 | §4.5 (1255–1289) | Start-up steps 9 (database), 10 (library), 11 (migrate: back up, then migrate), 12 (recover), 18 (maintenance); steps 1–6 and 8–17 under 5 s on a fixture database. | The first migration (schema v2); the reconcile (A18); an M1 fixture database for the 5 s test. | M1 | Partly. With the library from the stored setting, step 9 opens (and would migrate) the database with no backups folder (`__main__.py:459-462`, `backups_dir=None if pending`), and `VP_STARTING migrate` is printed after the migration, not before (`__main__.py:481-482`) (Conflict K6). |
| B28 | §4.6 step 2 (1302–1307) | Quit finishes the current GPU line; CPU work in flight gets 10 s, then its helper is stopped and its `.part` files are left for the next start. | A long mastering or encode is cut at quit and redone at the next start; nothing in §0–§7 says whether the quit dialog mentions it. | M1b | Implemented (`CPU_FINISH_S`, `__main__.py:560`). |
| B29 | §4.9 (1517–1600) | Notifications come from the status's alerts and show in the tray only while no window is connected; keep-awake follows `busy`; the tray tooltip is the status chip's summary; the tray has "Open library folder". | Overnight renders (keep-awake), the alerts A40–A41, and the run wording, e.g. "Rendering ch 9 · 312/1,840 · about 2 h left" (PLAN §4.2). | M1b | Implemented generically: `EngineStatus.Parse` reads the alerts (`launcher/VoxPop.cs:2520-2544`), and `ShowAlerts` shows each new one as a tray balloon while no window is connected, `gpu_wedged` always (`:4802-4830`). The chip has run and mastering rows (`engine/voxpop_engine/chip.py:196, 304-310`), but the state feeds it Booth work only (`routes/state.py:71-78`; `docs/build/followups-open.md:61`). |
| B30 | §4.13 (1755–1771) | `install.ps1 -Fake` points `VoxPop.lnk` at `VoxPop.exe --fake`; a later `install.ps1` without `-Fake` restores the real shortcut. | Restore the real shortcut when M1's first real render is due. | M1a | Implemented in its fake form: the Desktop shortcut still starts `--fake` (`docs/build/spec-errata/m0-fake-exit.md:6-12`). |

### Auth, secrets and paid calls (§5)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code |
|---|---|---|---|---|---|
| B31 | §5.2 (1827–1871) | Host, Origin and `Sec-Fetch-Site` checks on every request, audio included. CSP: `media-src 'self' blob:`, `img-src 'self' data: blob:`, `worker-src 'self' blob:`, `connect-src 'self'`; no inline script. | Waveforms, the chapter player and uploads must work inside this policy (no CDN, no inline script). | M1 | Implemented (`engine/voxpop_engine/auth.py`). |
| B32 | §5.3.4 (1948–1960) | Every `/api/v1/` route that isn't public or admin is an App route: the session cookie or the launcher header. | Every M1 route is an App route. | M1 | Implemented (`auth.py:281`). |
| B33 | §5.4.3–§5.4.4 (2066–2126) | No secret in the database, backups, events, URLs or browser storage; `redact_text()` runs on every human-readable string, stored error text included. | M1's new text: flag reasons, import warnings, QA reports, sidecars, the QC sheet. | M1 | Implemented (`engine/voxpop_engine/redact.py`). |
| B34 | §5.5 (2178–2346) | Paid runs include "a chapter or book render on a cloud engine"; tests, fake mode and dev mode refuse paid calls. | Nothing: M1 makes no paid call (no cloud engine before M4b, no LLM stage before M2). M1c's optional Claude/GPT adjudication is not part of gate v1 (PLAN §10 item 4). | none in M1 | Partly: the guard exists (`engine/voxpop_engine/paid/guard.py`), but the engine never installs it in fake or dev mode (`docs/build/followups-open.md:47`), an M2 item. |

### HTTP API (§6)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code |
|---|---|---|---|---|---|
| B35 | §6.1 (2391–2406) | A change log with one row per minor version; `docs/api/openapi-v1.json` is regenerated by `tools/export_openapi.py` and checked by a T0 test; FastAPI's own docs routes stay off. | One change-log row per minor version M1 ships. | M1 | Implemented. |
| B36 | §6.2 (2408–2423) | JSON bodies of at most 1 MiB with unknown fields refused; only documented query parameters; lists with `limit` 1–500 and an opaque `cursor`, which never stop silently; no 204; 202 when the effect is queued; blocking work in threads. | Paged chapter lines, work items and flags; 202 for chapter renders, masters and exports. | M1 | Implemented (paging in `routes/booth.py`; cursors are `[sort key, rowid]` pairs, `docs/build/spec-errata/routes-booth.md:23-24`). |
| B37 | §6.3 (2425–2448) | The error codes of §5–§7, each with exactly one HTTP status; work-item and host errors reach clients inside views, never as HTTP errors; only VoxPop's own exception types map to codes. | M1's own codes: import and format errors, clip-gate refusals, approval with unresolved flags. None is reserved (Gap G12); a wrong upload type is already 415 `unsupported_media_type`. Rendering against the production lock is M2's code, with the lock (PLAN §15 M2, line 1702). | M1 | Implemented for M0's codes. |
| B38 | §6.6 (2542–2563) | AdminStatus is built from memory only, because the launcher polls it every 2 s; `busy`, `tooltip`, `work.left`, `alerts`; it answers within 50 ms with 10,000 items queued (§6.17 item 8). | Stay in memory with a book's worth of work queued. | M1b | Implemented (`admin_status`, `engine/voxpop_engine/routes/admin.py:135-159`). |
| B39 | §6.7, StateView (2567–2582) | What the UI reads at start, and what every `hello` carries. | `chapters` (A27). Nothing for the Continue card or the first-run checklist's state (Gaps G9, G10). | M1b | Implemented, plus a `chip` field and a `chip` event that §6.7 and §7.3 don't list (`routes/state.py:81-88`; `docs/build/spec-errata/e2e-slice-status.md:4-8`). |
| B40 | §6.7, Settings (2584–2605) | PATCH applies all or none; an unknown, bad or read-only key is 400; a stored value that no longer validates reads as its default; other sections add keys through a minor version. | M1's keys: at least the default narrator engine (§18.9.2, "Defaults", M1), the admission headrooms (`docs/build/followups-open.md:48`), and whatever M1 decides for the first-run checklist and the Sound panel's defaults. | M1 | Implemented with §6.7's keys and §13.11's storage keys (`purge_age_floor_days`, `purge_keep_rejects`, `trash_purge_days`, `disk_warn_free_gb`, `disk_stop_free_gb`, `wsl_disk_drive`, `cache_max_gb`) (`engine/voxpop_engine/settings.py:113-134`). |
| B41 | §6.8 (2608–2635) | EngineView: a fixed order (the default narrator engine first); `licence_class`, `pilot`, `models` with `lab_only`, `presets`, `params` (ParamSpec v1), `capabilities`, `install` (A28), `paid` (M4b). | The Engine room reads `params` and `capabilities` (B5); the "Not yet piloted" tag (§18.9.2, M1) reads `pilot`; the parity engine's `presets`. | M1a | Implemented; for Chatterbox `presets` is `[]` in real mode and `[{"key": "default", "label": "Built-in voice"}]` in fake mode (`engine/voxpop_engine/envs.py:229`), yet the Booth accepts only `{"preset": "default"}` in both (Conflict K5). |
| B42 | §6.9, perform (2637–2686) | The Booth's body and its checks (`text`, `engine_key`, `model_key`, `voice`, `params`, `seed`, `when`, `fault`, `confirm`); `interactive` priority; the event order. | `voice_id` (A29). `when` matters only if a host switch can happen (B26). | M1a | Implemented (`routes/booth.py:250-281`). `switch_needed` is never answered, and a non-null `confirm` is 400 (`docs/build/spec-errata/routes-booth.md:8-12`). |
| B43 | §6.9, queue and items (2694–2703) | Pause and resume the queue; after a restart it comes back paused; cancel one item at the next segment boundary, never killing a host. | Controls for a chapter or book run: pause, cancel and retry (PLAN §15, 1684–1685: "every long job shows progress and can be cancelled"; `cancel_run`, `docs/build/followups-open.md:156`). No run-level route is reserved (Gap G6). | M1b | Partly: per item only (`routes/booth.py:333-358`). Pausing moves each queued item to `waiting` one row at a time (`docs/build/spec-errata/scheduler-items.md:6`); worth timing with a book queued. |
| B44 | §6.10, take audio (2707–2719) | The take's FLAC byte for byte from its file; Range; `ETag` = `audio_sha256`; `immutable` caching; 304; 416; a missing file is 404 `file_missing` and sets `audio_state` to `missing`. | Reuse for masters (A30) and previews (A23). | M1a, M1b | Implemented (`routes/booth.py:183-243`). |
| B45 | §6.16 (2857–2953) | SegmentView; TakeView (`passes`, `generative`, `audio_state` from §13's reconcile, `nq` with `check_state`); WorkItemView (`kind` `generate`, `check`, …; `priority`); WorkSummary (`attention`); GpuStatus; IncidentView; AlertView. | `audio_state` set by the reconcile; WorkItemView kinds `master`, `encode`, `mirror`, `proof`, `prepare_voice`, `align`; views for projects, chapters, masters, flags, voices and exports, none of which §6.16 defines (Gap G14). | M1 | Implemented for M0's views (`engine/voxpop_engine/views.py`), with M0's mappings (`docs/build/spec-errata/views.md`). The schema already lists M1's item kinds (`schema_v1.sql:568`). |

### Events (§7)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code |
|---|---|---|---|---|---|
| B46 | §7.2, client rules (3026–3029) | After every `hello` a client sends its topics again; it subscribes before reading a chapter's or the Booth's lines, then applies only deltas newer than what it read (`updated_at`). | The chapter page and the Review screen follow it. | M1b, M1c | Implemented for the Booth (`liveMark`, `ui/src/state/booth.ts:25`). |
| B47 | §7.3 (3031–3076) | `work_item` and `work_item.progress` go out only for `interactive` items (Booth lines, Lab previews, single-line re-takes); `segments.delta` carries every field at its latest value; `notice` collapses repeats. | Review's re-takes are interactive; a book render shows only through `segments.delta`, `chapter.progress` and `work.summary`. | M1b, M1c | Implemented (`engine/voxpop_engine/events.py`, `wiring.py`). |
| B48 | §7.4, "Volume" (3101–3105) | No publisher reads the database to build an event; summaries and counts come from in-memory counters, rebuilt from the database only at start-up. | An in-memory path before chapter renders publish deltas (A38). | M1b | None: views are read from the database per change (`docs/build/spec-errata/engine-wiring.md:19-22`) (Conflict K7). |
| B49 | §7.5–§7.6 (3107–3128) | A buffer of 512 state-change and notice events per stream; an overflow gives a fresh `hello` with `resync: "overflow"`; clients reconnect, send their topics again and re-read what is on screen. | The chapter page re-reads after a resync. | M1b | Implemented (`events.py`; `ui/src/state/live.ts`). |
| B50 | §7.7 (3130–3153) | Alerts: the newest 20 from the last 24 h, titles of at most 63 characters and texts of at most 255; an in-app toast, plus a Chrome notification when the window is hidden and `notify_desktop` is on; the tray when no window is open. | A40–A41. | M1b | Implemented (`ui/src/lib/notify.ts`, `ui/src/shell/Toasts.tsx`). |

### UI parts and screens (as far as §0–§7 fix them)

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code |
|---|---|---|---|---|---|
| B51 | §1.1.1 (174), §5.3.3 (1918–1946), §5.4.3 (2066–2078) | Browser storage keys are `voxpop.*`; the UI holds the nonce in memory only and removes `#k=` before any request; no key or token in browser storage or the URL. | M1's UI state (Review preferences, for example) follows the same rules. | M1 | Implemented (`ui/src/lib/storage.ts`, `ui/src/state/bootstrap.ts`). |
| B52 | §6.10 (2721–2726), §6.12 (2744–2791), §7.6–§7.7 | §0–§7 fix the API side of M1's screens only: what the Booth plays, the wait on the button, live updates and notifications. The screens themselves are §18's. | M1a: the Booth (take cards with waveforms and NQ badges, circle, export, waits on the button), Voices, the Engine room. M1b: Projects and the rail, the chapter page, the Sound panel, Ctrl+K search, the first-run checklist, the Continue card. M1c: Review (chapter player, flags, the "why?" panel, keyboard triage, A/B, the QC sheet). | M1 | Partly: the M0 Booth preview (`ui/src/screens/booth/BoothPreview.tsx`), the shell (`ui/src/shell/`), the kit (`ui/src/kit/`, with no waveform or take card). `App.tsx` still mounts a placeholder drawer, not `SettingsDrawer` (`docs/build/followups-open.md:80`). |

**Used unchanged by M1:** §1.7 ports; §3.1 and §3.4–§3.7 (process tree, environments, threads, unexpected ends,
including resume from sleep stopping admission at a line boundary); §4.1–§4.2 (CLI, `run-engine.sh`); §4.4 identity;
§4.7–§4.12 (stdout protocol and the launcher, beyond B29–B30); §5.1–§5.3 (auth); §6.5–§6.6 (public and launcher
routes); §6.11 (GPU routes); §6.15 (static UI); §7.1 (the stream).

## Part 3. Reserved or stubbed for M1 (not already listed)

Most stubs sit in the Part 1 rows: A3–A12 (tables with no code), A14 (mirror item for paid takes only), A23–A24 (leftover
preview and peaks code), A26 (the arbiter's wait estimate), A27–A28 (`chapters: []`, `install: null`), A29 (`voice_id`
refused), A37–A41 (topic, event and alert plumbing with no publisher). These are the rest.

| # | SPEC § (line) | What it fixes now | What M1 must add | Slice | M0 code |
|---|---|---|---|---|---|
| C1 | §6.7 (2581), §6.9 (2666, 2669–2671), §6.16 (2869) | The UI's view of M1's reserved fields. | Fill them as the engine starts sending them. | M1 | Stub: `ui/src/api/types.ts:42-46` (`voice_id`), `:57` (`space` with `project`, `lab`, `client`), `:278-279` (`chapters`, `spend`), `:297-299` (`when`, `confirm`). |
| C2 | §4.5 step 12 (1270), §1.8.6 `Backups\` (720) | Start-up reconcile (M1+) and backups in the library. | Write the properties when the reconcile, the purge and a restore run (§13). | M1b | Stub: `settings.PROPERTY_KEYS` lists `last_reconcile`, `last_purge`, `restored_from` (`engine/voxpop_engine/settings.py:228-229`); nothing writes them. |
| C3 | §3.2 CPU helpers (984), §6.2 status codes (2417) | Long CPU work runs as helper jobs; a queued effect answers 202. | Decide whether any mastering or export route waits for ffmpeg, or all answer 202 and report through events. | M1b | Stub: `LONG_TIMEOUT_MS` = 180 s, "Mastering and exports run ffmpeg over long audio: routes that do it pass this." (`ui/src/api/client.ts:53-54`); unused. |
| C4 | §1.8.2 `work/` (641), §1.8.8 atomic writes (759–763) | Files are written through `.part` and renamed. | M1b's writers (masters, exports, mirror copies, assets) record and apply their write intents. | M1b | Stub: `file_intents.kind` already allows `render`, `export`, `mirror`, `asset` (`schema_v1.sql:26`); recovery leaves such intents for "later units" (`recovery.py:231-234`). |
| C5 | §6.16 SegmentView `state` (2873), §7.3 `chapter.progress` counts (3067) | A line's state is §12's; `chapter.progress` counts lines per state. | Use these states on the chapter page and in `chapter.progress`. | M1b | Partly: the states already include M1's (`pending`, `queued`, `rendering`, `checking`, `pass`, `listen`, `failed`, `skipped`, `removed`, `schema_v1.sql:153`), and `states.py` derives them: `skipped` from the block's or chapter's narrate flag, and no `pass` while a flag is unresolved (`segment_state`, `engine/voxpop_engine/states.py:31-80`). |
| C6 | none in §0–§7 (see G3) | — | A search route for Ctrl+K. | M1b | Stub: FTS5 index `segments_fts` over manuscript and spoken text, accents folded (`schema_v1.sql:209-227`). |

## Gaps: what M1 clearly needs that §0–§7 neither fix nor reserve

Each gap is about this part of SPEC: routes, events, settings, paths, ids, error codes or process rules. Other parts
(§8–§20) may cover some of the behaviour; where one does, it is named.

- **G1. The default delivery preset.** §0 rule 13 (139–141) and §6.10 (2722–2723) make `/preview` play the take "through
  the code and settings of the default delivery preset", and §6.4 (2478) builds `/preview` in M1a. No part of SPEC v1
  defines that preset: no key, format, level chain, or link to the chapter-MP3 profile. M1a needs it for `/preview`;
  M1b needs the chapter-file profile it implies.
- **G2. Copying from ChapterStream, and the port ledger.** §2.2 (851–880) governs copies from LyreBird only. §0 rule 1
  (61–63) allows copies from ChapterStream and Serially but says nothing of how: source commit, origin record, hygiene
  exceptions. PLAN §16 (1899–1901) says SPEC.md keeps a port ledger, and PLAN §15 (1581–1583) closes a milestone's rows
  at its exit; SPEC v1 has no ledger (the frozen copy mentions it twice: §9.12's exit check, 4609, which M1's exit will use, and §15.2, 8356). M1 ports more ChapterStream code than
  any milestone so far: importers, `preprocess_text`, `narration_quality.py`, the ACX chain, the clip gate.
- **G3. Ctrl+K search** (PLAN §15, 1654–1655; PLAN §4.2: "finds any line, take, voice or project"). No route is
  reserved. The schema's `segments_fts` index exists (C6).
- **G4. Chapter files.** PLAN §15 (1652) limits Deliver to chapter files in M1b; §1.2.2 (351) dates `x` exports "M1
  (chapter files)"; §13 (frozen 7416) puts chapter exports in M1b. §6.14 (2834) reserves only
  `/takes/{id}/exports`, `/exports/{id}/file` and M2's `/projects/{id}/deliveries`: no route builds a chapter's MP3 or
  returns its pre-delivery QA report.
- **G5. The 15-minute checkpoint's approval and book renders** (PLAN §15, 1656–1657; PLAN §9.5). §6.12
  (2756) names `chapter.render` and `book.render` as "M1b's render routes (6.14)", but §6.14 (2830) lists only
  `/chapters/{id}/renders`. Nothing reserves a book-level render or a record of the checkpoint's approval. The
  production lock and its "break lock" note are not M1's: PLAN §15 M2 (1702) and SPEC §12.9.6 (7353) put them in M2,
  so M1b needs neither (§1.2.2, 361, keys the lock by project id for M2).
- **G6. Run-level controls.** PLAN §15 (1666–1667, 1684–1685) needs a restart mid-chapter to resume, cancel and retry to
  work, and every long job to show progress and be cancellable. §6.4 (2483–2484) has per-item cancel only; nothing
  reserves pause, cancel or retry of a chapter or book run (M0's follow-up calls it `cancel_run`,
  `docs/build/followups-open.md:156`).
- **G7. Backups, restore and storage in Settings.** §13.8.3 (frozen 7726–7735) restores "from Settings → Backups" in
  M1b, and §13.10 (frozen 7819) shows storage figures in Settings → Storage. Neither §6.4 nor §6.14 reserves a route to
  list backups, make a manual one, restore, or read the disk figures.
- **G8. The Sound panel** (PLAN §15, 1658–1659; PLAN §4.2). No route or setting holds a project's mastering settings
  (pauses, bed, chain). `projects.settings_json` exists (`schema_v1.sql:45`), but §6.14 doesn't say that
  `/projects/{id}` carries it.
- **G9. The Continue card and the overnight summary** (PLAN §4.4, 262–265; PLAN §15, 1642–1643). StateView (§6.7,
  2567–2582) has no field for the active project and its next step, and no route or view carries the overnight summary;
  only its alert key is fixed (A41).
- **G10. The first-run checklist's state** (PLAN §4.4; §18.9.2, frozen 10032: "Open the first-run checklist (M1)"). No
  setting or property records which steps are done or skipped.
- **G11. The default narrator engine.** §18.9.2 (frozen 10031) puts "the default narrator engine (Chatterbox parity,
  PLAN §19.20)" under Settings → Defaults in M1, and §6.8 (2610–2611) orders engines by it; §6.7's settings table
  (2591–2603) has no key for it.
- **G12. M1's error codes.** §6.3 (2425–2448) lists none for import (an unsupported or unreadable file), the clip gate's
  refusals or approval (unresolved flags, no full listen or waiver); only a wrong upload type is covered, by 415
  `unsupported_media_type`. (The production lock's refusal is M2's, with the lock: PLAN §15 M2, 1702.) §13.10 (frozen
  7817) refuses a render with `disk_low`, which §6.3 doesn't list either.
- **G13. What "Install" does.** EngineView `install` (§6.8, 2634) feeds the first-run checklist's "Install · size ·
  time" (PLAN §4.4), but no install route is reserved, and §4.13 (1722–1727) keeps building an environment a deliberate
  step inside WSL. See K9.
- **G14. Views for M1's records.** §6.16 (2857–2953) defines views for lines, takes, work items, the GPU, incidents and
  alerts only. M1 needs views for projects, chapters (narrate or skip, proof and QA states), masters (with their manifest
  and proof result), flags, voices (rights, clips, per-engine readiness), exports, manuscript revisions, lexicon entries
  and edits.
- **G15. Review's data** (PLAN §15, 1669–1671; PLAN §9.7). §6.14 (2832) reserves flags, the listen log and approval,
  but nothing serves the "why?" panel (heard against expected, scores, gaps, pitch: the NQ check's transcript and word
  rows), the chapter's timing map for text that follows the audio, the chapter proof's result, or the QC sheet export
  (chapter, mm:ss, snippet). TakeView's `nq` (§6.16, 2902) carries only the verdict, score, check state, check id,
  judge id and reason.
- **G16. NQ calibration labels** (PLAN §15, 1674–1680; PLAN §9.7: Enter's reason "doubles as an NQ calibration label").
  No route, view or path holds the owner's ~300 labels or the calibration report.
- **G17. Events for M1's background jobs.** §7.3 (3033–3049) has no event for a voice or clip check finishing (the clip
  gate and the Whisper transcript, M1a), for a chapter's master being rebuilt ("master updating", PLAN §9.8), or for an
  import's progress. The schema's work-item kinds have no `import` (`schema_v1.sql:568`), so a long import isn't a job
  that can show progress or be cancelled. See K8.
- **G18. Disk use in estimates.** §13.10 (frozen 7817) says a chapter- or book-scale render shows its expected disk
  use, but §6.12's Estimate (2763–2786) has no field for it.
- **G19. Timeouts for ffmpeg jobs.** §3.3 (1016–1023) abandons a helper "on its timeout", but no part of SPEC v1 sets
  a timeout for mastering, encoding, decoding or loudness measurement.
- **G20. How `/preview` is cached.** §6.10 (2722–2724) says the preview is "cached, and served with the same Range
  rules", but not whether it takes the take's `ETag` and `immutable` caching (2715). If it does, a change to the default
  delivery preset leaves stale previews in the browser; the preview's validator needs the preset's version.

## Conflicts: reserved M1 contracts against PLAN v0.3 or M0's code

- **K1. Chapter takes would reach Booth streams.** §7.2 (3011) and §7.3 (3043) send `take` events only to `booth` and
  `segment:` topics, and `chapter:` topics carry no takes. M0's bus sends every `take` to any stream subscribed to
  `booth`, without checking that the take is a Booth take (`engine/voxpop_engine/events.py:200-205`;
  `docs/build/spec-errata/events-stream.md:3-8`). Harmless while every line is a Booth line; wrong once M1b renders
  chapters.
- **K2. `/preview` against M0's leftover preview code.** §6.10 (2721–2726) rejects LyreBird's per-preview peak
  normalisation, because it makes a narration's level jump from line to line. `audio.preview_wav_bytes`
  (`engine/voxpop_engine/audio.py:206-224`) does exactly that, to −1 dBFS, and its constant's comment calls LyreBird's
  "video_edit" preset the default export preset (`audio.py:41-43`). Nothing calls it today; M1a must not build
  `/preview` on it.
- **K3. "The line's current recipe".** §6.9 (2688–2689) says omitted fields of a re-take "take the line's current
  recipe", and §6.16 (2874) shows it on SegmentView. M0's segments store no recipe: SegmentView derives `engine_key`,
  `model_key` and `voice` from the newest non-cancelled `generate` item, else the newest take
  (`docs/build/spec-errata/views.md:18-21`). M1a must say where the recipe lives; for project lines PLAN §9.5 (827–829)
  puts it in the cast and the production lock, not in the last take. The lock is M2's (PLAN §15 M2, 1702), so in M1b
  the cast and the project's settings must hold it.
- **K4. "Render" means two things.** §1.1.5 (279) maps Perform to the code name `render`, so
  `POST /segments/{id}/renders` (§6.4, 2474) makes a take and `chapter.render` and `book.render` (§6.12, 2756) perform
  lines. But §1.2.2 (345) makes `r_` a render, "an assembled chapter master", and `/api/v1/renders/{id}` (§6.14, 2832)
  and `render.done` (§7.3, 3048: "a chapter master was built") use that meaning. `/api/v1/chapters/{id}/renders`
  (§6.14, 2830) could be either. M1b must give each path one meaning before building it.
- **K5. The Booth's preset.** §6.9 (2666) requires `preset` to be "a key from the engine's `presets`" (§6.8, 2631). In
  real mode M0's Chatterbox EngineView has `presets: []` (fake mode lists `default`, `engine/voxpop_engine/envs.py:229`),
  yet the flow accepts only `{"preset": "default"}` in both modes
  (`docs/build/spec-errata/routes-booth.md:12-14`; `engine/voxpop_engine/scheduler.py:766-768`), so real mode offers no
  preset the flow accepts. M1a must list the parity engine's presets, or drop the "default" preset once real voices
  exist (req-m1a QA-6).
- **K6. M1's first migration could run without its backup.** §1.6 (536–537) and §4.5 step 11 (1269) back up before every
  migration. When the library comes from the stored setting, M0 opens the database, which runs any migration, with no
  backups folder (`engine/voxpop_engine/__main__.py:459-462`, `backups_dir=None if pending`), and prints
  `VP_STARTING migrate` only after the migration (`__main__.py:481-482`). M1 brings the first migration (schema v2), so
  this must be fixed first (`docs/build/followups-open.md:70`).
- **K7. Events read the database.** §7.4 (3101–3103) forbids building an event from the database. M0 reads every view
  from the database per change (`docs/build/spec-errata/engine-wiring.md:19-22`), which is fine for Booth lines and
  too slow for a book: the erratum itself asks M1b for an in-memory path before chapter renders publish deltas.
- **K8. Progress for long jobs that aren't lines.** §7.3 (3040) and §7.4 (3104–3105) give per-item events only to
  `interactive` items; everything else shows through `segments.delta`, `chapter.progress` and `work.summary`. PLAN §15
  (1684–1685) wants every long job to show progress and be cancellable. A master, an encode, a chapter proof or an
  import is not a line, so none of those channels shows its progress. M1 must either count owner-started jobs as
  interactive or add an event (see G17).
- **K9. "Install" in the first-run checklist.** §6.8 (2634) dates `install` M1b for the checklist's "Install · size ·
  time" (PLAN §4.4, 254). §18.9.2 (frozen 10027) dates the "Install · {size} · {time}" buttons M4a, and §4.13
  (1726–1727) keeps building an environment a deliberate step inside WSL. M1b must decide whether the checklist shows
  the figures and the WSL command, or gets an install route (G13).
- **K10. A production lock against free re-takes (M2, not an M1 conflict).** `POST /segments/{id}/renders` (§6.9,
  2688–2689) accepts any engine, model, voice and params in its body. PLAN §9.5 (827–829) says that once the checkpoint
  is approved, rendering outside the book's locked recipe needs "break lock" with a note. PLAN §15 M2 (1702) and SPEC
  §12.9.6 (7353) put the lock in M2, so M1b's route needs no refusal; kept here only so that M2's spec adds the refusal
  or the note to this route.
- **K11. Three version numbers.** §1.6 (514–516) wants one app version, `0.1.x` for M1. M0 has `config.VERSION`
  `0.0.1` (`config.py:16`, matched by the launcher), a separate `db.APP_VERSION` `0.0.0` written into
  `migrations.app_version` (`engine/voxpop_engine/db.py:27`), and `ui/package.json` already at `0.1.0`.
- **K12. Two names for the library setting.** §4.3 (1192, 1219) calls it `library_root`; §6.7 (2599) and the code call
  it `library_root_win` (`settings.py:121`; `__main__.py:359-368`). Minor; the fold or M1b should settle it.
- **K13. `notify_desktop`'s milestone.** §6.7 (2595) has `notify_desktop` from M0, and M0 built it (`settings.py:117`),
  but §18.9.2 (frozen 10032) lists "Desktop notifications (M1b)" under Settings → General. Minor.

