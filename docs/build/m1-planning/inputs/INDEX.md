# M1 planning: the brief for writing M1's SPEC sections (INDEX)

Written 2026-12-22 to 2026-12-23 by workflow 1 (Gather), step Synthesize, for workflow 3 (write M1's sections of
SPEC as v2, with seven to ten authors in parallel, then review them). **Status: complete (2026-12-23):** sections
1–7 are final for workflow 3; its reviewers may correct them.

**Ground rules for every reader of this brief.** PLAN is `docs/PLAN.md` v0.3; where PLAN and SPEC disagree about what
the product does, PLAN wins. SPEC means the frozen copy `docs/build/m1-planning/spec-v1-draft1.md` (v1 draft 1), cited
SPEC §n.m; its line numbers are the frozen copy's. `docs/SPEC.md` is being folded into v1.1 by workflow 2; workflow 3
writes the v2 sections onto that v1.1 once the fold's Assemble step has run, and re-anchors these citations then.
Requirement ids (A-, B-, C-, X-nnn), owner-question ids (QA-, QB-, QC-, QX-n) and ledger row ids (port-audio's NQ1,
ED1 …; port-text's T1, N1 …; carry-list's A1 …; baseline-engine's D1 …; baseline-ui's D1 …) are the input files' own;
where two files use the same letters, the file is named ("carry-list A6", "baseline-ui D3"). No M1 code starts until
the owner has reviewed the v2 sections and the unit plan (req-cross X-024).

## 1. What M1 is

M1 is "First chapter on Chatterbox parity" (PLAN §15 M1, lines 1641–1689): three slices, built in order, each usable
for real work when it exits, every screen following PLAN §4 from its first version and offering only what is built
(lines 1642–1643).

- **M1a, the Booth** (lines 1644–1650): perform a line on Chatterbox parity with a voice cloned from your uploaded
  clips (the clip gate, Whisper-checked transcripts, one-tick rights); take cards with NQ badges, circle, preview and
  export; NQ gate v1 (the ported scorer, judged after the dead-air cuts); waits on the button; the Engine room with
  only tested controls; the first-run checklist. *Done when* you use it for real lines and no take shows "passed"
  without a check.
- **M1b, one chapter end to end** (lines 1651–1667): projects and the rail; import of every ported format plus EPUB;
  narrate or skip; British spoken-form normalisation, the lexicon, revisions, segmentation, Ctrl+K search; the
  persistent render queue with retries and the 15-minute checkpoint; always-mastered chapters with the Sound panel;
  chapter proof, the timing map, chapter MP3s with QA on the decoded files; storage safety. *Done when* a real chapter,
  on fakes and then on Chatterbox, reaches a master that passes proof and QA with 95% of anchors within 0.5 s, and
  restart, cancel and retry work.
- **M1c, Review** (lines 1668–1682): straight-through play with a listen log and text following the audio; flags
  with the "why?" panel; keyboard triage, A/B and the QC sheet; fixes that re-take one line; approval that freezes the
  master; NQ calibration on about 300 labelled segments, which also sets the proof's floor and re-decides NQ's
  placement. *Done when* calibration meets your targets and a chapter is proof-listened, fixed and approved.
- **M1 as a whole** (lines 1683–1688): one chapter from import to an approved master in one sitting, on defaults and
  without opening the Engine room; one primary action per screen; every long job shows progress and can be cancelled;
  you sign off a walkthrough. Your time: 2–3 h labelling, about 1.2× runtime per proof-listened chapter.

**Counts** (counted from the JSON files on 2026-12-23; each `.md` holds the same rows; the Fix step's totals are in
`gaps.md` line 7):

| File | Requirements | Areas | SPEC v1 coverage (full / partial / none) | Owner questions |
|---|---|---|---|---|
| `req-m1a.json` / `.md` (Booth) | 134 (A-001 to A-134) | 18 | 41 / 76 / 17 | 10 (QA-1 to QA-10) |
| `req-m1b.json` / `.md` (one chapter end to end) | 249 (B-001 to B-249) | 26 | 84 / 95 / 70 | 15 (QB-1 to QB-15) |
| `req-m1c.json` / `.md` (Review and calibration) | 126 (C-001 to C-126) | 15 | 19 / 72 / 35 | 7 (QC-1 to QC-7) |
| `req-cross.json` / `.md` (M1-wide) | 220 (X-001 to X-220) | 19 | 92 / 68 / 60 | 5 (QX-1, QX-4 to QX-7) |
| **Total** | **729** | **78** | **236 / 311 / 182** | **37**, all different; §2 adds 2 from carry-list (39) |

Coverage means: *full*, the frozen SPEC fixes it well enough to build; *partial*, SPEC names it or fixes part of it;
*none*, SPEC v1 says nothing. Only one requirement in three is *full*, so M1's SPEC work is mostly new writing: 493
requirements (311 partial, 182 none) need text that SPEC v1 doesn't have.

**The files to read** (all in `docs/build/m1-planning/inputs/`; the `.json` and `.md` of each req file hold the same
rows, and the `.md` is the one to read):

| File | What it holds | Read it if you write |
|---|---|---|
| `req-m1a.md` | M1a's 134 requirements in 18 areas, and QA-1 to QA-10 | §21, §22, §23, §10's M1a changes |
| `req-m1b.md` | M1b's 249 requirements in 26 areas, and QB-1 to QB-15 | §24–§28, §13 |
| `req-m1c.md` | M1c's 126 requirements in 15 areas, and QC-1 to QC-7 | §29–§31 |
| `req-cross.md` | 220 M1-wide rules in 19 areas (done-when, shell, long jobs, GPU, the port ledger, PLAN §18's lessons, images), and QX-n | anything; it owns the M1-wide exit (X-001 to X-008) and the port-ledger rows (X-138 to X-145, X-220) |
| `spec-a.md` | What SPEC §0–§7 fix for M1: tagged rules A1–A43, extended contracts B1–B52, stubs C1–C6, gaps G1–G20, conflicts K1–K13 | routes, events, settings, ids, versions |
| `spec-b.md` | What SPEC §8–§11 fix: the worker protocol, fakes, GPU safety; gaps G1–G8, conflicts C1–C13 | worker commands, fakes, GPU rules |
| `spec-c.md` | What SPEC §12–§20 fix: schema, storage, environments, parity, NQ, windows, the shell; gaps G1–G18, conflicts K1–K14 | schema, storage, NQ, screens |
| `port-audio.md` | The audio port ledger, 74 rows (SB, PC, ED, NQ, AX, AS, MP, TM, RV, X), bugs B1–B16, concerns and Q1–Q4 | §21, §22, §27, §28, §29, §31 |
| `port-text.md` | The text port ledger (T, N, L, R, S, F rows) with probes of the real code, and Q1–Q5 | §24, §25 |
| `baseline-engine.md` | What M0's engine really does, module by module; its seams (§10) and debts D1–D23 (§11) | every engine-side section |
| `baseline-ui.md` | What M0's UI really does; its seams (§6) and debts D1–D16 (§7) | every screen, §18 |
| `carry-list.md` | Every open M0 follow-up, 111 rows: A (blocks M1a), B (rest of M1), C (shell and maintenance), D (owner), E (later) | the slice that inherits them; §7 of this brief |
| `critics-findings.json`, `gaps.md` | The two critics' 52 findings and what the Fix step changed; `gaps.md` "Gaps not closed" lists the SPEC changes the fixes rely on | workflow 3's reviewers |
| `INDEX.md` | This brief | everyone, first |

## 2. Owner questions

The four req files ask 37 questions, and no two ask the same thing (the Fix step merged QX-2 and QX-3 into QC-1 and
QC-5). The port ledgers' questions are the same ones, already carried: port-audio Q1 = QB-6, Q2 = QB-10, Q3 = QA-7,
Q4 = QA-10; port-text Q1 = QB-8, Q2 = QB-11, Q3 = QB-12, Q4 = QB-13, Q5 = QB-14. So are carry-list A6 (= QA-9), A17
(= QA-8) and A21 (= QA-1), and spec-c K1 is carry-list D8. Carry-list D8 and D9 are the two questions no req file
asks. That makes **39**, ranked below by how much of the spec the answer changes.

**Blocks** means: a different answer changes a schema, a route, a state machine or a slice boundary, so that part of
the spec can't be final until the owner answers; it is written to the default meanwhile. Every other section is
written to the default and marked "default adopted, owner to review" (req-cross X-190, X-211). The owner's tasks that
aren't questions (golden verdicts, the owner kit, sign-offs) are in §6.

| # | ID (also asked as) | Question | Default (what the spec says until answered) | Why it matters | Blocks |
|---|---|---|---|---|---|
| 1 | QA-4 (spec-a G1) | What do a Booth take's preview and export apply, when no delivery preset exists before M1b's mastering and M2's profiles? | One `booth-line` preset: the take after its planned dead-air cuts, high-pass at 80 Hz, static gain to about −20 dB RMS, true-peak limit at −3.5 dBFS, 44.1 kHz. The preview plays exactly that; Export writes it as 24-bit WAV by default, or MP3 (192 kbps CBR, measured after encoding). | It fixes `/preview`'s chain, the export formats, `exports.spec_json`, the export sidecar and the chain code M1b's mastering shares (§4 D10). | **Yes**: §23, §27 |
| 2 | QB-5 | When a narrated line has no usable take, is the chapter still mastered? | Yes: a bed-only gap of the line's estimated length in its place, a blocking "line missing" flag at that timecode, and the proof fails on it. | It adds a `gap` piece to SPEC §13.3.4's timeline and decides when mastering may run; the alternative holds the whole chapter back for one line. | **Yes**: §27, §28, §29 |
| 3 | QB-2 | Does the 15-minute checkpoint hold back every Perform in the book, including one chapter's, or only the whole-book Perform? | Every Perform in the book: until you approve the checkpoint, Perform performs only its span, whichever chapter you asked for. Approval is per book and is asked again after a cast change. §4 D6 proposes the span rule. | It gates §26's enqueue and needs the `checkpoints` record (migration 2). | **Yes**: §26 |
| 4 | QB-1 | PLAN §9.5's "local engines: 3 attempts": 3 retries after the first take (up to 4 takes), or 3 takes in all? | 3 retries, one per rung (a new seed, then a sampling change, then a clause split); ElevenLabs and Gemini-TTS 1 retry; deterministic engines 0. | It sets how many takes a line can cost, and whether M1b must specify the clause-split rung at all (§4 D3). | **Yes**: §26's split rung |
| 5 | QB-15 | PLAN §5.3 says masters are never purged automatically. Is a superseded working master a "master" in that sense? | No: its file is deleted 1 h after a newer master replaces it; its row and manifest stay; current, frozen and retired masters are never deleted. Recorded as a PLAN §5.3 erratum. | The default contradicts PLAN §5.3 (line 355), and PLAN wins, so SPEC §13.9.1's rule (spec-v1-draft1.md:7752) can't be final without you; "yes" means keeping every superseded file and adding a manual delete. | **Yes**: one purge rule (PLAN conflict) |
| 6 | QC-4 | Are the ~300 calibration labels made blind (verdicts hidden, order shuffled, planted and clean lines mixed), with Review's own labels (Enter's reasons, X marks) reported apart? | Yes to both: a blind labelling view, and Review's labels in a separate report that never counts towards the targets. | It adds a labelling screen and keeps the gated figures free of NQ's influence. | No |
| 7 | QX-6 | Should line lists come early, beside M1's first chapter, or stay in M7? | Stay in M7 (PLAN §19.23's default, adopted by Claude). | "Early" adds a project kind and its screens to M1. | No |
| 8 | QC-6 | Does A/B play each take on its own, or spliced into the chapter with a few seconds either side? | On its own, through the default delivery preset, loudness-matched and labelled as a take; you hear the chosen take in context once the master is rebuilt. | In context would need a temporary master per take, which changes §27's and §29's contracts. | No |
| 9 | QA-3 | When NQ gives a Booth take Retry, does the Booth perform the line again by itself? | No: the card shows Retry with its reason and offers Perform again. Automatic retries come with M1b's render queue, for chapters. | "Yes" pulls §26's retry ladder into M1a. | No |
| 10 | QB-7 | Do the Sound panel's settings belong to the whole book, or can each chapter have its own? | The whole book; a change re-masters every mastered chapter; no per-chapter override in M1b. | It shapes the data model (`projects.settings_json`) and what a Sound change re-masters. | No |
| 11 | QB-9 | Does choosing a different narrator voice on the same engine make the book's lines stale, as an engine move does? | Yes: a new narrator voice or engine marks every performed line stale and asks for the checkpoint again; old takes are kept; nothing is performed until you press Perform. | It extends the stale rule (§4 D4) from the engine to the voice. | No |
| 12 | QB-6 (port-audio Q1) | Is M1b's bed synthetic only, or may you upload your own room tone now? | Synthetic only: shaped noise at about −66 dBFS RMS, recorded in each master's chain. Your room tone comes with M3's recorder. | An upload adds a room-tone asset, checks on its level and length, and a Sound panel control. | No |
| 13 | QC-2 | What do "false flags" mean: the share of NQ's flags on lines you labelled clean, or the share of clean lines NQ flags? | The share of NQ's flags (Listen or Retry) on lines you labelled clean, on unplanted lines only; per type, by the reason's mapped type; a flag of the wrong type on a real defect goes into a confusion table. | The two readings give very different figures, and it is the gated figure. | No |
| 14 | QC-3 | How is "meets the target" judged: point estimate or interval bound, per type or pooled, and with how many defects per type? | Per gated type, on the point estimate, with at least 20 labelled defects of that type (planted ones included); the 95% interval and pooled figures are reported; fewer than 20 is "not measurable", which blocks the pass. | It decides when M1c is done. | No |
| 15 | QC-7 | If gate v1 at its starting thresholds misses a target, may calibration tune on the same labels? | No: a proposed change is adopted only after it meets the targets on about 100 freshly labelled lines, planted defects included (about an hour of labelling). | Tuning and judging on the same labels overstates recall (PLAN §2 rule 3); it adds owner time. | No |
| 16 | QC-1 (QX-2) | Do you confirm the targets before labelling: at least 95% recall and at most 20% false flags for each gated type (derailment, truncation, omission, insertion, invented audio)? | Yes; stored with the time before the first label and fixed from then on; heteronym and prosody misses are reported, not gated. | PLAN §15 M1c (lines 1676–1677) and §19.18 need your confirmation before labelling starts, not before the spec is written. | No (blocks labelling) |
| 17 | QC-5 (QX-3) | Do you confirm the full-listen bar for approval? | At least 98% of the master heard at up to 1.25×, or an explicit waiver printed as "not proof-listened"; ranges heard on an earlier master count only for lines whose audio hasn't changed. | It sets the approval gate, what the player logs as heard, and the waiver text (PLAN §9.7, lines 884–885; §19.19). | No |
| 18 | QB-4 | How is "95% of its anchors within 0.5 s of the proof alignment" measured? | Per word: for at least 95% of the manuscript words the proof matched, the timing map's interpolated time is within 0.5 s of the proof's time for that word. | It sets the timing map's source and the done-when test (B-161, B-231). | No |
| 19 | QB-3 | Before approval exists (M1c), may Deliver encode chapter files from a chapter's current master? | Yes, once its proof has passed, with the QA report and sidecar saying "not approved"; from M1c, only from approved (frozen) masters. | It sets the chapter files' source rule and the QA report's wording. | No |
| 20 | QA-9 (carry-list A6) | Should the take writer's lossless encode gain alone send a take to Listen, and should VoxPop add a limiter or peak normalisation? | No and no: keep the gain, record it as a non-generative pass, and send the take to Listen only if clipping remains in the stored take (A-128). Levels are set by the `booth-line` preset and by mastering. | It decides what most real Booth badges say: 11 of 30 golden cells exceed full scale. | No |
| 21 | QA-8 (carry-list A17) | Does a host that fails to start count as a device incident? | No: a fatal CUDA error before any context exists, or "no kernel image is available", fails the load or the line with its reason, opens no incident and counts towards no breaker; after a context exists it stays an incident. | SPEC §10.9.1 and §8.12.3 change; three false incidents trip breaker B1. | No |
| 22 | QA-5 | What does M1a's rights step record beyond the one tick? | That the voice is a real person's (yours), with your name asked once and reused; presentation "unspecified" until M2 needs it; both editable on the voice card. | `voice_rights` needs a name when `real_person` is 1, and M2's store labels read both. | No |
| 23 | QA-6 | Should Chatterbox's built-in voice appear as a preset in the real Booth? | No: the real Booth starts empty and asks for a reference clip; the built-in voice stays a fake-mode fixture. | It changes the engine's real-mode presets and the Booth's empty state. | No |
| 24 | QB-14 (port-text Q5) | Before M2's front-matter conventions, does everything before chapter one import as one skipped item? | Yes: one front-matter item, skipped with the reason "front matter, not yet classified", the contents page kept inside it; you can switch it on. | It fixes the import's front-matter rule (B-036, B-243). | No |
| 25 | QB-8 (port-text Q1) | Refuse a binary Word 97–2003 `.doc`, or add a converter? | Refuse it with "Save it as .docx and import again"; a `.doc` that is really a DOCX imports. | A converter (LibreOffice, headless) is a large new pinned dependency. | No |
| 26 | QA-1 (carry-list A21) | Should exaggeration, which failed its style test but changes pace, count as a pace control in the Engine room? | No: hidden under SPEC §17.7's style rule until its test is re-run on your voice (QA-2); the Engine room says in words why it shows no control. | It decides whether M1a's Engine room has any control at all (cfg_weight failed too). | No |
| 27 | QA-2 | Should Claude re-run the parity capability tests on your first uploaded voice, in a GPU window on an idle card? | Yes, once your first voice passes the clip gate; the owner kit stays the way to unlock parity-v1, the H set and a real placement decision. | It adds a GPU step to M1a; today's manifest is provisional (built-in voice). | No |
| 28 | QA-7 (port-audio Q3) | Port the pitch bar's unit bug (port-audio B1) exactly, or fix it? | Fix it: the bar is the larger of 10 semitones and the voice's history p95 above its centre (A-039). | It changes which takes are flagged for voices far from 100 Hz. | No |
| 29 | QB-10 (port-audio Q2) | Port ChapterStream's moderate and contextual pause tiers, switched off? | Yes: both ported, off, until a Lab A/B (M4a); the dead-air and trailing tiers are on from M1. | It decides whether ordinary pauses inside a take are ever shortened in M1. | No |
| 30 | QB-12 (port-text Q3) | British number readings: "and", and years? | "And" wherever a British reader says it; 2000–2009 as "two thousand and three"; 2010 onwards as "twenty ten". | It fixes B-038 and its NQ equivalence. | No |
| 31 | QB-13 (port-text Q4) | Read "13:30" as "one thirty p.m." or "thirteen thirty"? | ChapterStream's 12-hour reading, with "p.m." written dotted. | It fixes B-040 and its NQ equivalence (B-237). | No |
| 32 | QX-1 | Which chapter does M1's acceptance run use, and how long may "one sitting" be? | A real chapter you choose, of typical length (3,000–5,000 words, 20–35 minutes finished), in one session with no app restart: about 2–3 hours in all. | §33 must define the acceptance test; the chapter's length dominates the time. | No |
| 33 | QX-7 | Do the walkthrough's screenshots come from fakes, from your real acceptance run, or both? | Both: the shooter's repeatable pack on fakes, plus a few shots from the real run. | It sets the shooter's scope (room scripts on the mock, or driving the real app). | No |
| 34 | QX-4 | Do new projects default to Chatterbox parity as the narrator engine? | Yes (PLAN §19.20), changed only by you; it is the only narrator engine in M1. | It decides whether New project asks for an engine, and Settings › Defaults' key. | No |
| 35 | QX-5 | FLUX pictures anywhere in M1's screens? | None: M1 stays drawn in code; a picture is made only when a screen clearly needs one, offline, on an idle card. | "Yes" plans a `tools/` script, GPU time and SPEC's ComfyUI exception (X-214). | No |
| 36 | QA-10 (port-audio Q4) | Show ChapterStream's ten guided phrases as a reading list in M1a? | No: guided recording, script included, is M3's (PLAN §15 M3, lines 1748–1749). | "Yes" adds one requirement: the list beside the upload, with no recorder. | No |
| 37 | QB-11 (port-text Q2) | Can you give one of your own manuscripts (DOCX, EPUB, PDF) as private test fixtures? | No private files: synthetic fixtures built in code, plus public-domain Gutenberg excerpts. | The splitter's failures showed only on real books (5 of 14 split right). | No |
| 38 | carry-list D8 (spec-c K1) | `nq_placement`'s values: `cpu`/`gpu` (SPEC §6.7, the code, live databases) or `cpu_int8`/`gpu_fp16` (SPEC §16.4, §16.8)? | `cpu` and `gpu`; §16.4 and §16.8 are aligned with §6.7. | M1c's placement switch writes this setting. | No |
| 39 | carry-list D9 (spec-b C6) | Keep the remembered guard choices as `{app: choice}`, or add the instant SPEC §10.8.6 and §10.10.6 ask for? | Add it: `gpu_guard_decisions` holds `{app: {choice, chosen_at}}`; a stored value without an instant reads `chosen_at: null`. | Incident notes list each choice in force with its instant. | No |

## 3. The SPEC map for M1 (v2)

### 3.1 How v2 is laid out

1. **New top-level sections §21–§34 hold M1's features.** Each is complete enough for a build unit to read on its
   own: the behaviour; the meaning of its data; its routes with bodies; its events with payloads; its views; its
   error codes, settings and properties; its screens' content; its fakes, faults and crash points; its tests; the
   port-ledger rows it closes; its "Decided here" items.
2. **Shared listings stay complete by reference.** Each has one row per item that points at the defining section and
   restates nothing: §6.3 error codes, §6.4 route index, §6.7 settings and StateView, §6.16 views, §7.2 topics, §7.3
   event catalogue, §9.5.3 fault catalogue, §9.6.6 crash points, §12.6.2 work-item kinds, reasons and wait reasons,
   §19 module map, §20 decisions. One author (A10) keeps these listings.
3. **The schema is the one exception: every table and column change is written in §12**, as each migration's SQL,
   because `test_db_schema.py` keeps the SQL equal to SPEC §12.4's blocks (baseline-engine §4 and §9.2). A10 writes
   it from §3.4's list; feature sections use those names and define what the rows mean.
4. **Existing sections keep their M0 contracts**, and M1's changes to them are written into them (§3.3), each change
   by one named author.
5. **Nothing is defined twice.** A section that needs another's contract cites it (§n.m) and doesn't restate it. The
   names in §3.4 are fixed for the authors; an author who needs a shared name that isn't there writes it under "Open
   for review" at the end of their section, and the review step settles it.
6. **PLAN wins**: where a requirement row and PLAN differ, the author follows PLAN and notes it.

### 3.2 New sections

"Requirements" lists the req-file rows the section owns; every one of the 729 rows has exactly one owning section
here or in §3.3 (checked by script, 2026-12-23). "Port rows" are the ledger rows the section closes or re-maps (IDs
from `port-audio.md` and `port-text.md`, X-ids from `req-cross.md`). "M0 seams" are the places in M0's code it builds
on (baseline-engine §10, baseline-ui §6). Authors A1–A10 are in §3.5.

| § | Title (slice) | Author | Requirements | Port rows | M0 seams it builds on |
|---|---|---|---|---|---|
| **21** | **Voices**: New voice, clip upload, the clip gate, Whisper-checked transcripts, rights, the composite reference, the per-engine record, the preview line, the Voices room (M1a) | A1 | A-002, A-006, A-048–A-074, A-105–A-106, X-041, X-092, X-191 (34) | SB2, SB3, SB5 (adapt); SB1 (not in M1a: QA-10; M3), SB4 (closed by M0), SB6 (M3), SB7 (skip); `soundbooth_profiles.py` (rewrite: primary and composite rules); `routers/soundbooth.py` (adapt the profile, clip and preview endpoints, a proposed verdict: X-141); `frontend/app/soundbooth/page.tsx` (adapt the clip section) | tables `voices`, `voice_rights`, `voice_engines`, `voice_clips`, `assets` and their triggers; `records.ensure_fixture_voice` as the insert pattern (records.py:150-170); `Library.voice_dir`, `place` (library.py:210-212, :263); `raw_body_prefixes` (app.py:222-235); `HostPool.cpu_nq`, `WorkerClient.transcribe` (host_pool.py:838, worker_client.py:461); the arbiter's `prepare` and `voice_unknown` retry (arbiter.py:1896-1916); `TtsHost`'s voice cache (gpu_worker.py:583-613); `ChatterboxAdapter.prepare`, `ConditionalsCache`; `audio.analyze` |
| **22** | **NQ gate v1**: alignment, the 14 variant passes, the score, Retry/Listen/Pass, derailment on the post-cut words, the cut plan, uncertain mismatches, invented audio and truncated endings (VAD), the pitch check, the duration band, integrity checks and the encode-gain rule, the best-take rule, thresholds v1, the `vad` and `pitch` worker commands, NQ's fakes (M1a; used by M1b and M1c) | A2 | A-025–A-026, A-033–A-047, A-108–A-109, A-111, A-113, A-121–A-123, A-128, A-133–A-134, B-061, B-112, B-226, B-238, X-147, X-152, X-166–X-172 (40) | NQ1–NQ4, NQ5 (the stored breakdown; the panel is §29's), NQ6, NQ7 (the Retry, Listen and Pass rule; the retry loop is §26's), NQ8 (the ranking; the attempt log is §26's), NQ9, NQ11; NQ10 (skip: superseded by M0's judge); NQ14 (M4); ED1, ED2, ED3, ED5 and ED6's detection (the plan, computed with the check); bugs B1, B5, B6, B7, B14, B15, B16; `narration_quality.py` (port the alignment and scoring core), `narration_pitch.py` (adapt; X-141) | `nq.gate_v0`, `Verdict`, `check_take`, `record_check`, `apply_check_cx` (nq.py:299, :518, :435-469); `textnorm.py` (`whisper-en-1`); `nq_thresholds`; `nq_object` (views.py:229-249); `Flow._circle_best` (scheduler.py:897-922); `vad_row` (backends/faster_whisper.py:345-348); the fake TTS sidecar's `f0_hz` and `speech` (fake_tts.py:240); the fault catalogue (faults.py:46-72); the 66 window-1 NQ fixtures; `parity-v1-builtin.json` |
| **23** | **The Booth**: perform with a voice, Perform again, the owner's circle, take cards and peaks, the preview and the `booth-line` preset, take export, waits on the button and estimates, the Engine room, empty states, take provenance, the M1a slice test and exit (M1a) | A1 | A-001, A-003–A-005, A-007–A-024, A-027, A-029–A-032, A-075–A-086, A-096–A-098, A-107, A-112, A-114–A-118, X-047–X-048, X-074–X-076, X-090, X-192 (56) | RV3 (adapt the badge: verdict first); LyreBird `engine/lyrebird_engine/export.py` at `b9f631f` (FORMATS :96-126, BUILTIN_PRESETS :172-185), copied only once §2.2 gives it a place (X-220) | `routes/booth.py` (perform :250-281, `serve_audio` :203-242, cancel :358); `Flow.perform_line`, `build_request` (scheduler.py:733-800, :804-825); the take's `peaks` BLOB (takes.py:61, :346); `CostTable`, `switch_cost`, `GpuArbiter.announce` (arbiter.py:902-976, :1394-1421); `perf_stats` writes (states.py:282-292); `registry.manifest`, `offered_params` (registry.py:456-472); `capabilities/chatterbox.json`; `BoothPreview.tsx`, the Booth store, the player, `Button`'s `note`, `VerdictBadge`; the e2e selectors in `ui/e2e/slice.e2e.ts` |
| **24** | **Projects, import, the manuscript, Cast and search**: the Projects room and the rail, New project, every import format and EPUB, text repair, chapter detection with split/merge/retitle/skip, narrate or skip, the front-matter item, manuscript revisions and the block diff, Cast (one narrator), Ctrl+K search (M1b) | A3 | B-001–B-014, B-017, B-019–B-036, B-062–B-067, B-076–B-079, B-239, B-243, B-247–B-248, X-061, X-069, X-091, X-195 (51) | T1–T18 (T5: refuse a binary `.doc`; T11: new EPUB reader), R1 (lesson only), R2 (rewrite: the block diff), R3 (adapt the lessons), R4 (skip), F1; `document_text.py` (rewrite the readers), `book_import/parse.py` (adapt), `text_repair.py` (adapt), `book_import/__init__.py` (skip, except `preview()`'s shape), `ImportBookSetup.tsx` (adapt the shape) | tables `projects`, `manuscript_revisions`, `chapters`, `blocks`, `block_texts` (trigger `block_texts_current`), `roles`, `segments`, `segment_texts` (trigger `segment_texts_current`), `segments_fts`; `records.mint_base_seed` (records.py:31); `Library.project_dir` (library.py:206-208); `db.write()` for bulk inserts; `dbcheck.fts_query`, `search_segments` (dbcheck.py:40-78); `envs` pilot tags (envs.py:184) |
| **25** | **The performance layer**: the normaliser (rule order, version, British readings, Roman numerals before acronyms, addresses), the spoken-to-manuscript word map, NQ equivalence for every rule, the lexicon (scopes, regex, seeds, re-derivation, previews), segmentation (packing on spoken length, clause splits, boundaries, quotes), Booth lines through the layer from M1b (M1b) | A4 | B-037–B-060, B-068–B-075, B-237, B-244–B-246, B-249, X-039, X-148, X-151, X-157–X-165 (49) | N1–N12 (rewrite or adapt), N13 (skip for books; M7), N14 (M2, except the ten place names, seeded via L4), N15 (skip); L1–L5, L6 (M2); S1–S4, S5 (M7); `tts_service.py`, `tts_script_prep.py`, `podcast_narrator.py`'s dictionary regex, TrashFire's `sentences.ts` (rules only), `backend/scripts/test_pron_dict_pipeline.py` (as a T0 test) | `segment_texts` columns `normaliser_version`, `splitter_version`, `lexicon_sha256`, `edit_ids_json` and the span columns; tables `lexicon_entries`, `edits`; `textnorm.py` (NQ's side of the cross-test); the 350-character check (scheduler.py:761-765); the fake TTS says the host's text (SPEC §9.3.2) |
| **26** | **The render queue**: runs, Perform for a chapter, a book or the checkpoint, lanes and slots, backpressure, pause/cancel/restart, the retry ladder and limits, the 15-minute checkpoint, the chapter-level in-memory event path, ETAs, run_finished and the overnight summary, the Continue card's content, notifications, the Perform step, the M1b slice test (M1b) | A5 | B-015–B-016, B-018, B-080–B-111, B-113–B-114, B-214, B-216, B-225, B-232–B-234, B-236, X-077, X-083–X-084, X-094–X-099, X-113, X-119, X-125–X-126, X-155, X-186 (59) | NQ7 (the retry loop: M1b's part), NQ8 (the attempt log; the ranking is §22's), NQ13; `chapter_narration.py`'s chunk and piece state machine (rewrite); `chunk_store.py`, `job_store.py`, `feature_flags.py` (rewritten as VoxPop's transactions, queue and config); X2, RV10 (skip); `routers/batch_producer.py` (proposed: its queue superseded by M0's, its episode runners M7; X-142) | `WorkStore` `batch`, `enqueue`, `requeue`, `quarantine`, `retry_quarantined` (scheduler.py:106-399); `Scheduler` lanes and slots (scheduler.py:408-666; `gpu` 2, `cpu` 1 at :430); priority classes, `chapter_id`, `after_chapter` (arbiter.py:74-85, :264-284, :387); `states.complete_generate` (states.py:230-293); `seeds.seed_for` (seeds.py:89); recovery's requeue (recovery.py:243); the queue starts paused (wiring.py:724-726); the chip's run wording (chip.py:189-201); alert keys `run_finished`, `overnight` (evidence.py:163-171, :1324-1346); `QueueTracker` as the in-memory pattern (routes/admin.py:43-88); the `chapter:` topic and `chapter.progress` throttle (events.py:51-52, :207-209); `notify.ts`; the launcher's `ShowAlerts` (VoxPop.cs:4802-4830) |
| **27** | **Assembly and mastering**: the master's trigger and debounce, the manifest and timeline, missing lines, pauses and clamping, head and tail, the constant bed, cuts applied from the check's plan, noise bursts, the chain in PLAN §9.8's order, measured targets, the book's RMS spread, the clip cache, the ffmpeg runner, master audio and peaks, the Sound panel (M1b) | A6 | B-115–B-150, B-215, B-218, B-222, X-040, X-042, X-153–X-154, X-173–X-179, X-187 (51) | ED4, ED6 (removal at assembly), ED7 (rewrite), ED8, ED9 (skip); AS1–AS4, AS5 (M7); AX1–AX4, AX6 (in the Sound panel), AX7 (measure LUFS only), AX5 (M3), AX8 (M7); PC7 (keep the two-pass technique; skip per take), PC1–PC6 (M2, M6), PC8 (skip); X1 (one ffmpeg runner); `acx_audio.py` (rewrite), `loudness.py` (adapt, measure only), `audio/loop_and_level.py` (looping only), `segment_ambient_mixer.py` (skip); bugs B2, B3, B4, B9, B10, B11, B12, B13 | tables `renders`, `render_segments` (triggers `renders_sealed`, append-only); `Library.work_master` (library.py:222-224); `file_intents` kind `render`; `Scheduler(runners=…)` (scheduler.py:414-439); `helpers.run_helper` (SIGTERM, then abandon); `admission.choom_argv` (admission.py:865); `disk.STOP_KINDS`; the chip's mastering row (chip.py:308-310); `serve_audio` for master audio |
| **28** | **Chapter proof, the timing map, chapter files and pre-delivery QA**: transcribing a master in windows, alignment, blocking differences and flags, the match rate and its floor, anchors and their storage, the master's fake sidecar, chapter MP3s encoded once, ID3 tags, QA on the decoded files, the Deliver step (M1b) | A7 | B-151–B-182, B-229–B-231, B-235, X-062, X-180–X-182 (40) | TM1 (new), TM2 (port as is), TM3 (adapt), TM4 (rewrite), TM5 (adapt the rule); MP1–MP3 (adapt), MP4 (skip); `narration_anchors.py`, `audio_duration.py`; bug B5 | `asr.transcribe` with its result file (nq_worker.py:514); `nq_checks` kind `proof` with `render_id`; the word-rows format's `render_id` field (SPEC §13.3.6); `nq.record_check` (take-only today, nq.py:518); the `exports` table; `textnorm.py` |
| **29** | **Review**: the master player, the listen log and coverage, text following the audio, the flags model and its vocabularies, the strips, the "why?" panel, the QC sheet, the triage keys, fixes, "re-take with neighbours" and "listen again", patching through a new master, flags carried across masters, another voice or engine offered, the Review step (M1c) | A8 | B-221, B-223, C-001–C-051, C-070–C-071, C-102–C-103, C-105, C-113–C-116, C-118, C-125, X-078, X-183 (66) | RV1 (mine and adapt), RV2, RV5, RV9 (adapt), RV4 (mine the idea), NQ5 (the panel), NQ16 (adapt); RV6, RV7 (M3), RV8 (skip); `NarrationTab.tsx`, `NarrationSettings.tsx` (mine) | tables `flags`, `plays` (no-update trigger); unresolved flags in `states.py` (:28, :70-76); the `review` scope and `KEY_MAP` (keyboard.ts:32-52); `player.ts` (`seek`, `setLoop`); `VerdictBadge`; `fmtTimecode` (format.ts:129) |
| **30** | **Approval and frozen masters**: the approval gate and its refusals, the waiver, the book's RMS spread, the approval transaction (frozen copy, retired masters, the approval backup), reopening, approved lines never regenerated on their own (M1c) | A7 | C-052–C-063, C-065–C-066, C-069, C-101, C-108–C-111, X-150, X-194 (22) | AX6 (its Review and approval part: each check's state shown, never folded into a pass) | table `approvals` (append-only); render states `frozen`, `retired` and `renders_one_frozen`; `chapters.approved_at`, `frozen_render_id` (CHECK); `backup.make_backup(reason="approval", chapter_id=…)` (backup.py:103-106); `Library.place` |
| **31** | **NQ calibration and placement**: the labelled set and its plants (invented audio, master-level faults), the blind labelling view, labels, targets fixed before labelling, recall and false flags with intervals, threshold versions and the fresh batch, the proof's floor, the placement re-decision and switching NQ to the GPU (M1c) | A9 | C-072–C-099, C-104, C-107, C-119–C-124, C-126, X-114, X-149, X-193 (40) | NQ12, NQ15 (rewrite); `backend/scripts/analyze_narration_quality.py` (rewrite, keeping its report sections) | `plant_defect`, `plant_file` (tools/gpu_window.py:3055, :3130); `paired_bootstrap`, `signature`, `detected` (tools/probe_rules.py:725, :775, :793); `decide` (tools/nq_probe.py:180); `nq_thresholds` (`thresholds_json`, `evidence_json`, `approved_at`); SPEC §16.8's R1–R6; §16.10's fixture format; the judge's placements (backends/faster_whisper.py:117-120); `nq_placement` (settings.py:118) |
| **32** | **The port ledger** (PLAN §16, lines 1899–1901): one row per module of both audits' port-verdict tables, plus the plan review's extra rows, each mapped to a VoxPop section and milestone or "Dropped: reason"; how a row closes at a slice exit; copying from ChapterStream and parity fixtures (M1, then every milestone) | A10 | X-033, X-138–X-145, X-220 (10) | all of them: the narration audit's table (`…-narration-nq-audit.md:345–375`), the soundbooth audit's (`…-soundbooth-post-audit.md:378–415`), the plan review's rows (`plan-review.md:1168–1175`); port-audio's 74 rows and port-text's rows as the evidence; M0's closed rows (X-140); deferred rows (X-144); dropped rows for your sign-off (X-145); LyreBird copies (X-220) | `test_hygiene.py` (no `repos/ChapterStream` path outside `docs/`); SPEC §2.2 (copying from LyreBird) and §19 (origin letters) |
| **33** | **M1's acceptance, GPU windows and the owner's time**: the acceptance run and its run record (no setting changed, the Engine room never opened), the walkthrough sign-off, M1's GPU-window plan, the owner-time budget (M1) | A9 | A-102, A-110, B-217, C-100, C-112, X-001–X-008, X-014, X-024–X-032, X-073 (24) | none | `tools/gpu_window.py` (the window runner and idle check); `engine/tests_gpu/`; `ui/mock/shoot.ts`; SPEC §17.1 (rules for every window) |
| **34** | **Rules for every M1 unit, long jobs, and slice exits**: the rule for a long job, the list of M1's long jobs and the engine-job mechanism (§4 D7); what each slice's exit checks (its fixture database, the upgrade on every earlier fixture and a live backup, its API minor version with the change-log row and a regenerated `openapi-v1.json`, SPEC and STATUS updated, ledger rows closed, follow-ups swept); M1's ground and session rules by reference (M1) | A10 | A-104, A-119–A-120, C-117, X-009–X-013, X-015–X-021, X-034–X-038, X-043–X-045, X-049, X-080–X-081, X-133–X-137, X-156, X-189–X-190, X-196–X-199, X-202–X-211 (49) | none | `tools/make_fixture_db.py` (m0 only, :150-153); `engine/tests/test_db_upgrade.py`; `engine/tests/fixtures/db/m0-exit.db`; the unit rules of `docs/build/M0-PLAN.md` (:40-49); the T0 guards in `engine/tests/conftest.py` |

### 3.3 Existing sections that need M1 additions

Each change is written into the existing section by the author named. "Source" is the requirement or input row that
asks for it; which section owns each requirement row is in §3.2 and in the table after this one.

| SPEC § | M1 addition | Author | Source |
|---|---|---|---|
| §0 | Rule 1: the one exception, a `tools/` script that calls your ComfyUI on 127.0.0.1:8188 to make a picture (never the engine, a host or a test). Rule 13: the default delivery preset is §23's `booth-line` and §27's chain (§4 D10) | A3; A1 | X-214; X-048, spec-a G1 |
| §1.1.5, §1.2.2 | "Perform" is the code word for making takes; "render" means a master only; runs take a free letter | A10 | §4 D1, D2; spec-a K4 |
| §1.6 | API v1 rises to 1.1 (M1a), 1.2 (M1b), 1.3 (M1c); the app is `0.1.x` everywhere; `db.APP_VERSION` takes `config.VERSION` | A10 | A-104, X-034 (owned by §34), B-193; spec-a K11 |
| §2.2, §2.5 | Copying from ChapterStream (the pinned source commit, the origin record in §32, the hygiene test's exceptions); the LyreBird rows for `export.py`. The notices for `control`'s new packages | A10; A3 | X-220, spec-a G2; B-020–B-023 |
| §3.3, §10.4.8 | A CPU-helper role in the start-up sweep; per-job timeouts for ffmpeg | A6 | spec-b G4, spec-a G19 |
| §4.5 | The stored library is read before the database opens; the Booth exists from start. Reconcile after recovery (§13.5.2 step 8) and the 6-hourly maintenance loop | A10; A6 | X-023, carry-list B1, baseline-engine §11.3; B-190, B-196, baseline-engine D6 |
| §4.9 | The launcher shows a balloon for exactly the alerts whose `tray` field is true | A5 | B-236, carry-list C36 |
| §4.13 | The desktop shortcut returns to real mode at M1a's exit | A1 | A-114, X-209 |
| §6.1, §6.3, §6.4, §6.7, §6.14, §6.16 | Index rows for every M1 route, error code, setting, property and view; §6.14 keeps only the M2+ families. StateView gains `first_run` (A3), `continue` (A5) and `chapters` (A5) | A10 | §3.4; spec-a G9–G12, G14 |
| §6.8 | EngineView's `install`: the checklist shows each engine's health, size and setup command; no Install button before M4a | A3 | X-088; spec-a K9, spec-c K2 |
| §6.9 | `voice: {voice_id}` for a voice ready on the engine; `when` passed through | A1 | A-005; spec-a A29 |
| §6.10 | `/preview`: cached, Range, an ETag that carries the preset's version. Master audio from its file | A1; A6 | A-017; spec-a A23, G20; B-221 |
| §6.12 | The Estimate gains disk use and one rule for a wait with no measurement; action types renamed. The M1b types' meaning | A1; A5 | A-078, spec-a G18, K5; B-018 |
| §7.2, §7.3 | Topics `voices`, `projects`, `project:<id>`; catalogue rows | A10 | §3.4.2 |
| §7.4 | The in-memory volume path for chapter runs; chapter takes never reach `booth` streams | A5 | X-099, B-098, B-099; spec-a K1, K7 |
| §7.7 | `run_finished` and `overnight` (stored); one OS notification per alert | A5 | B-016, B-214, X-097 |
| §8.5–§8.7, §8.11.2, §8.16 | The `vad` and `pitch` commands (defined in §22), `ready.tasks`, ModelInfo for a model with no weights of its own (pYIN; the Silero VAD in faster-whisper's wheel), their limits; `progress` lists command names | A2 | A-122, A-039; spec-b G3, rows 1, 4; carry-list C17 |
| §8.12.3 | "No kernel image is available" is a host start-up failure, not `cuda_fatal` | A5 | A-125, QA-8 |
| §9.3–§9.5 | The fake `pitch.track` and VAD from the sidecar; faults `asr_digits`, `asr_us_spelling`, `invent` and the written-form faults (regnal numerals, acronyms, clock times, addresses); the `gap` row's post-cut wording (A2). Fixture sidecars for uploaded test clips (A1). The master's own sidecar, written after mastering in fake mode, replacing §9.4's composed sidecars (A7). Fault tokens lifted out of a manuscript at import (A3). Catalogue rows (A10) | A2; A1; A7; A3; A10 | A-108, A-123, B-226, B-238; A-106, spec-b G1; B-159, spec-b C2; B-239, spec-b C3 |
| §9.6.6 | Crash points for each M1 writer, named by its author (import confirm A3, run A5, master and mirror A6, approval A7); listed by A10 | A3, A5, A6, A7; A10 | B-232, X-119 |
| §9.10, §9.11 | Slice tests: M1a (A1), the M1b chapter on fakes (A5), M1c's keyboard e2e (A8); M0's fault tests with a chapter run in flight (A5) | A1, A5, A8 | A-107, B-225, C-105, X-119 |
| §9.12 | A fixture per slice exit; one name for the upgrade-check tool | A10 | X-019, X-021 |
| §10 | §10.4.1 learned `expected_s`; §10.5 production requests (`chapter_id`, grouping by engine and voice); §10.6.1 chapter-level passes; §10.7.3, §10.12 headroom and residency settings; §10.8.4 an unmatched compute context is `unknown`; §10.8.5 the RoboStock row; §10.8.6 the choice's instant; §10.9.1 start-up failures; §10.9.4 the record of your last action; §10.9.6 "Release the GPU lease anyway"; §10.10.5 the version record stored, and a start with none; §10.10.7 notices and Chrome notifications. A7: §10.4.1's bound for a proof | A5; A7 | A-087–A-095, A-125–A-127, A-130, X-108–X-132; spec-b C5, C9; carry-list D9; C-123, spec-b C1 |
| §12 | §12.1 what M1 builds; §12.3 rule 8 points to §29's vocabularies; migrations 2 (M1b) and 3 (M1c) as SQL (§4 D13); §12.6.1's state rule (stale by cast, §4 D4); §12.6.5 points to §29's flag states; §12.7's transaction list (each rule written by its owner); §12.8's registry rules (an unknown key is logged once); §12.9.6; §12.10.2 the fixtures | A10 | §3.4.3; A-101, B-224, C-106, X-022, X-023; spec-c G9, G10 |
| §13 | §13.2.5 superseded masters (QB-15); §13.3.5 sidecars for assets, exports, mirrored takes and masters; §13.4.1 the placeholder claim for human-named files; §13.5.2 recovery of `asset`, `export`, `render` and `mirror` intents; §13.6 mirroring through an `io` runner; §13.7 reconcile; §13.8 the maintenance loop, manual, prerestore and approval backups, restore, and their routes; §13.9 the purge and log retention; §13.10 disk levels during a run; the content of Settings › Backups and › Storage | A6 | A-028, A-129, B-183–B-213, B-240–B-242, C-064, C-067–C-068, X-067; spec-c G14, K7, K12, K14 |
| §14.1 | `control` gains pypdf, python-docx (with lxml) and striprtf. `nq` uses librosa's pYIN and faster-whisper's bundled VAD: no new package | A3; A2 | B-020–B-023, port-text §4; spec-b row 4 |
| §15 | §15.6 the composite reference and its derivation version; §15.8 the measured manifest served (A1). §15.7 the retry sampling band (A5). §15.10 rule 5 under gate v1 (A2) | A1; A5; A2 | A-058, A-084, carry-list A10; B-107; A-109 |
| §16 | §16.5 points to §22 (A2); §16.3 a proof's judge input (A7); §16.4, §16.8, §16.9 point to §31 (A9) | A2; A7; A9 | spec-c G1, G6; C-093–C-098 |
| §17 | M1's window-plan entries; §17.4's invented-audio plant | A9 | X-014, C-119, C-124 |
| §18 | The new primitives, room tabs, routing and sub-routes, one key handler with scopes, keyboard help, topics per screen, the drawer mounted with `openSettings(section)` and its sections table, the first-run checklist, the Continue card's frame, one words table, reduced motion, the styling convention, gallery sections and the shooter's room scripts, the "exactly one primary button" check; §18.6.5 points to §10.10.7 (A3). §18.8's chip rows fed (A5) | A3; A5 | §3.4.6; baseline-ui D1–D16; A-124, X-070 |
| §19, §20 | Module rows for every M1 module; the index of "Decided here" items | A10 | spec-c Part 4 |

Four existing sections also own requirement rows outright (with §3.2, every one of the 729 rows has one owner). None
of them closes a ChapterStream ledger row: GPU safety, the schema, storage and the shell are VoxPop's own, from M0.

| SPEC § | Author | Requirements it owns | M0 seams it builds on |
|---|---|---|---|
| §10 (with §18.8's chip rows) | A5 | A-087–A-095, A-124–A-127, A-130, X-046, X-070, X-082, X-108–X-112, X-115–X-118, X-120–X-124, X-127–X-132, X-146, X-188, X-200–X-201 (41) | `guard.py` (`unmatched_compute` :551, :601, :954); `foreign_apps.py` (the apps table, :163-185); `incidents.py` (`classify` :133-143, `is_unattended` :480); `wiring.py` (the version compare :656-664, `wire_gpu` :707-718); `gpu.py:282` (the WSL header parse); `admission.py` (`Headroom` :316-336); `chip.py` and `chip_view` (routes/state.py:45-78) |
| §12 | A10 | A-101, B-224, B-228, C-106, X-022–X-023, X-101, X-184, X-212 (9) | `db.py` (`MIGRATIONS` :64-65, the open sequence :132-177, the premigrate backup :179-184); `sql/schema_v1.sql`; `settings.py` (`_REGISTRY` :114-133, `PROPERTY_KEYS` :228-229); `states.segment_state` (:31-91); `test_db_schema.py`, `test_db_upgrade.py`; `m0-exit.db`; `tools/make_fixture_db.py` |
| §13 | A6 | A-028, A-129, B-183–B-213, B-227, B-240–B-242, C-064, C-067–C-068, X-067, X-102–X-107, X-185 (48) | `library.py` (`place` :263-287, `work_quarantine`, the no-clobber link :318-353); `backup.py` (`make_backup` :103-151, `KEEP` :31); `disk.py` (`DiskMonitor`, `admits`, `would_cross_stop`); `recovery.py` (deferred intents :229-233, `finish_purges` :274-296); `background_maintenance` (__main__.py:541-556); mirror queueing for paid takes (states.py:275-278) |
| §18 | A3 | A-099–A-100, A-103, A-131–A-132, B-219–B-220, X-050–X-060, X-063–X-066, X-068, X-071–X-072, X-079, X-085–X-089, X-093, X-100, X-213–X-219 (40) | `App.tsx` (rooms :61-74, the placeholder drawer :75-77); `TopBar.tsx` (`ROOM_TABS` :16); `title.ts` (:34-47); `keyboard.ts` (`KEY_MAP` :32-52, `installShortcuts` :115-129); `live.ts` (`setTopics` :59-78); `SettingsDrawer.tsx`; the kit (`Button`'s `note`, `EmptyState`); the gallery; `ui/mock/shoot.ts`; `motion.ts`, `notify.ts`, `appIcon.ts` |

### 3.4 Shared names, each with its one definer

These names are fixed for the authors (rule 5 of §3.1). The defining section writes the contract; A10 writes the
index rows. Paths follow §4 D1 ("perform" makes takes; "renders" are masters).

**3.4.1 Routes** (all App routes, SPEC §5.3.4; every family gets a §6.1 change-log row in its slice's API version)

| Family | Method and path | Slice | Defined in |
|---|---|---|---|
| Voices | `GET, POST /api/v1/voices`; `GET, PATCH /api/v1/voices/{voice_id}` (rename, tags, archive); `POST /api/v1/voices/{voice_id}/clips` (upload: multipart or raw `audio/*`, with a size limit); `PATCH /api/v1/voices/{voice_id}/clips/{position}` (confirm or correct the transcript, make primary, remove); `GET, HEAD /api/v1/voices/{voice_id}/clips/{position}/audio`; `PUT /api/v1/voices/{voice_id}/rights`; `POST /api/v1/voices/{voice_id}/preview`; `GET, HEAD /api/v1/voices/{voice_id}/references/{engine_key}/audio` | M1a | §21 (A1) |
| Lines and takes | `POST /api/v1/segments/{segment_id}/perform` (Perform again; replaces SPEC §6.4's reserved `/renders`); `POST /api/v1/segments/{segment_id}/circle`; `GET, HEAD /api/v1/takes/{take_id}/preview`; `GET /api/v1/takes/{take_id}/peaks` | M1a | §23 (A1) |
| Estimates | `POST /api/v1/estimates`: the shape and the `booth.perform`, `segment.perform` types (A1); `chapter.perform`, `book.perform` (A5) | M1a; M1b | §23 (A1); §26 (A5) |
| Exports | `POST /api/v1/takes/{take_id}/exports`; `GET /api/v1/exports/{export_id}`; `GET, HEAD /api/v1/exports/{export_id}/file`; `POST /api/v1/exports/{export_id}/reveal` (Open folder). The record, file and sidecar rules serve takes and chapter files alike | M1a | §23 (A1) |
| NQ details | `GET /api/v1/nq-checks/{check_id}`: heard against expected words, the score's penalties, gaps, pitch, the cut plan, judge, gate and thresholds version (the Booth's reason line and Review's "why?" panel read it) | M1a | §22 (A2) |
| GPU decisions | `POST /api/v1/gpu/versions/decision` (continue, or re-run the smoke tests); `POST /api/v1/gpu/lease/release` ("Release the GPU lease anyway") | M1a | §10 (A5) |
| First run | `GET, PATCH /api/v1/first-run` (each step done or skipped, with the time) | M1a | §18 (A3) |
| Engine jobs | `GET /api/v1/jobs/{job_id}`; `POST /api/v1/jobs/{job_id}/cancel` (§4 D7) | M1a | §34 (A10) |
| Imports | `POST /api/v1/imports` (upload a manuscript; builds a preview, writes nothing); `GET /api/v1/imports/{import_id}`; `POST /api/v1/imports/{import_id}/confirm` (split, merge, retitle, skip; makes the project, or a `reimport` revision); `POST /api/v1/imports/{import_id}/cancel` | M1b | §24 (A3) |
| Projects and chapters | `GET, POST /api/v1/projects`; `GET, PATCH /api/v1/projects/{project_id}`; `GET /api/v1/projects/{project_id}/manuscripts`; `GET /api/v1/projects/{project_id}/chapters`; `GET, PATCH /api/v1/chapters/{chapter_id}` (narrate or skip with a reason, title); `GET /api/v1/chapters/{chapter_id}/segments` (paged); `GET /api/v1/chapters/{chapter_id}/blocks`; `PATCH /api/v1/blocks/{block_id}` (an edit makes a revision; `dry_run` gives the stale count); `GET, PUT /api/v1/projects/{project_id}/cast` | M1b | §24 (A3) |
| Search | `GET /api/v1/search` (lines, takes, voices, projects) | M1b | §24 (A3) |
| Lexicon and line edits | `GET, POST /api/v1/lexicon`; `PATCH /api/v1/lexicon/{entry_id}`; `POST /api/v1/lexicon/impact` (the stale count before saving); `POST /api/v1/lexicon/{entry_id}/preview` (carrier sentence, Booth priority); `POST /api/v1/segments/{segment_id}/edits`; `PATCH /api/v1/edits/{edit_id}` | M1b | §25 (A4) |
| Runs and the queue | `POST /api/v1/chapters/{chapter_id}/perform`; `POST /api/v1/projects/{project_id}/perform`; `GET /api/v1/runs`; `GET /api/v1/runs/{run_id}`; `POST /api/v1/runs/{run_id}/cancel` (the chip's `cancel_run`); `POST /api/v1/runs/{run_id}/restart` (the lines it didn't reach); `GET /api/v1/work-items` (filtered, paged); `POST /api/v1/work-items/{work_item_id}/retry` (a quarantined item); `GET /api/v1/projects/{project_id}/checkpoint`; `POST /api/v1/projects/{project_id}/checkpoint/approve` | M1b | §26 (A5) |
| Masters and sound | `GET /api/v1/chapters/{chapter_id}/renders`; `GET /api/v1/renders/{render_id}`; `GET, HEAD /api/v1/renders/{render_id}/audio`; `GET /api/v1/renders/{render_id}/peaks`; `GET, PATCH /api/v1/projects/{project_id}/sound` | M1b | §27 (A6) |
| Storage | `GET, POST /api/v1/backups` (list; Back up now); `POST /api/v1/backups/{name}/restore`; `GET /api/v1/storage` (disk readings, quarantine size, the next purge, the last reconcile); `POST /api/v1/storage/quarantine/delete`; `POST /api/v1/storage/check` (SPEC §12.10.1's consistency check) | M1b | §13 (A6) |
| Proof and delivery | `GET /api/v1/renders/{render_id}/proof`; `GET /api/v1/renders/{render_id}/timing-map`; `GET, POST /api/v1/projects/{project_id}/chapter-files` (the set with its QA; encode the narrated chapters' files) | M1b | §28 (A7) |
| Review | `GET, POST /api/v1/chapters/{chapter_id}/flags` (list; mark with X); `PATCH /api/v1/flags/{flag_id}` (accept with a reason; reopen); `GET, POST /api/v1/chapters/{chapter_id}/listening` (coverage; append heard ranges); `GET /api/v1/chapters/{chapter_id}/qc-sheet` | M1c | §29 (A8) |
| Approval | `POST /api/v1/chapters/{chapter_id}/approve` (with an optional waiver and note); `POST /api/v1/chapters/{chapter_id}/reopen` | M1c | §30 (A7) |
| Calibration | `POST /api/v1/nq/calibrations`; `GET /api/v1/nq/calibrations/{calibration_id}`; `PUT …/{calibration_id}/targets`; `GET …/{calibration_id}/next`; `POST …/{calibration_id}/labels`; `GET …/{calibration_id}/report`; `POST /api/v1/nq/thresholds/{judge_id}/{version}/approve` | M1c | §31 (A9) |

**3.4.2 Events and topics.** New topics: `voices` (A1), `projects` and `project:<project_id>` (A3); `chapter:<id>`
exists. Events: `voice` (VoiceView snapshot, A1); `export` (when an export finishes, A1); `project` and `chapter`
(ProjectView and ChapterView snapshots: narrate or skip, current master and its state, proof and QA states,
approval; A3 defines them, and A5, A6, A7 and A8 publish through them); `run` (RunView: state, counts, ETA; A5);
`chapter.progress` (exists; A5 publishes it from in-memory counters); `render.done` (exists; A6); `flag` (FlagView,
A8); `lexicon` (an entry changed, A4); `job` and `job.progress` (engine jobs, A10, §4 D7). Alerts `run_finished` and
`overnight` (A5). Notice codes: storage ones (`disk_low`, `disk_floor`, `library_unavailable`, `mirror_conflict`,
`reconcile_found`, `backup_failed`, `maintenance_failed`) by A6; GPU ones by A5.

**3.4.3 Records and schema** (the migration plan of §4 D13; A10 writes the SQL)

| Record | Home | Migration | Meaning defined in |
|---|---|---|---|
| A voice's primary clip | `voice_clips.position` 1 | none | §21 |
| A composite reference's other parents | the derived asset's `passes_json` | none | §21 |
| A clip's Whisper check | `voice_clips.transcript_check`, `gate_json`; the heard words in a word-rows file | none | §21 |
| A voice's pitch history; its duration band | computed from the voice's recent checks; the band in `voice_engines.nq_calibration_json` | none | §22 |
| The cut plan and gate v1's components | the check's `components_json` and word-rows file | none | §22 |
| Engine-room tweaks kept for a voice | `voice_engines.tweaks_json` | none | §23 |
| The first-run checklist | property `first_run` | none | §18 |
| Runs | new table `runs`; new column `work_items.run_id` | 2 (M1b) | §26 |
| The checkpoint's approvals | new append-only table `checkpoints` | 2 (M1b) | §26 |
| The overnight summary | property `overnight_summary` | none | §26 |
| The spoken-to-manuscript word map | new column `segment_texts.word_map_json` | 2 (M1b) | §25 |
| A master's timing map | new append-only table `timing_maps`, one row per render | 2 (M1b) | §28 |
| Sound settings; the base seed | `projects.settings_json.sound`; `projects.settings_json.base_seed` | none | §27; §24 |
| Master peaks | `work:cache/peaks/` (regenerable) | none | §27 |
| A proof's result | the `proof` check's `components_json` and `reasons_json` | none | §28 |
| The QC sheet; listening coverage | generated on request; computed from `plays` | none | §29 |
| Calibration targets, items with their plantings, labels | new tables `nq_calibrations`, `nq_calibration_items`, `nq_labels` | 3 (M1c) | §31 |
| The calibration report and each judge's transcripts | files under `library:Lab/nq-calibration/<id>/`, with sidecars | none | §31 |

**3.4.4 Settings and properties.** New settings: `default_narrator_engine` (A3; QX-4), `reduce_motion` (A3; spec-c
K13), `vram_headroom_mb`, `ram_headroom_mb` and the residency setting (A5; carry-list C3, spec-b C5); the internal
read-only keys `gpu.idle_baseline`, `gpu.wedged_at`, `gpu.versions` registered (A5 for meaning, A10 for the
registry rule); `gpu_guard_decisions`' new shape (A5; question 39); `nq_placement`'s values (A9; question 38).
Properties: `first_run` (A3), `overnight_summary` (A5); `last_reconcile`, `last_purge`, `restored_from` get their
writers (A6); `last_open`, `created_version`, `last_clean_shutdown_at` and `last_daily_backup`'s `YYYYMMDD` form
(A10; baseline-engine §4.9).

**3.4.5 Work items.** Kinds used in M1, all already in schema v1: `generate` (A1 Booth, A5 runs), `check` (A2),
`prepare_voice` (A1: a clip's gate and transcript, a reference derivation, on the `cpu` lane), `master` (A6), `proof`
(A7), `encode` (A7), `mirror` (A6), `canary` (exists). Reasons (open text; A10 keeps the list): `booth` (M0 writes
`perform`; A10 settles one), `perform_chapter`, `perform_book`, `nq_retry`, `owner_retake`, `voice_clip`,
`voice_preview`, `lexicon_preview`, `remaster`, `proof`, `chapter_files`, `mirror`, `canary`. Wait reasons:
`backpressure` (A5), `disk_low` and `library_unavailable` (A6), plus M0's.

**3.4.6 Screens and primitives.** A3 defines every new primitive once in §18.7: waveform with markers, take card,
virtual list, disclosure, upload drop zone, menu, selectable list row, rail (stepper), breadcrumb, search palette,
keyboard-help panel, loading placeholder. Each feature author defines its screens' content and behaviour: the Booth
room, the Voices room and New voice, the Engine room's content (A1); the Projects room, the import preview, the
Script and Cast steps, search results (A3); the lexicon panel and the line editor that Review's E key opens (A4); the
Perform step, the checkpoint screen, the chip's run rows, the Continue card's content (A5); the Sound panel shown in
Review, Settings › Backups and › Storage (A6); the Deliver step, the proof panel and the approval controls and waiver
dialog inside Review (A7); the Review step's layout, player, text, strips, flag list, "why?" panel and QC sheet (A8);
the labelling view and the calibration report (A9).

### 3.5 The author split: ten authors

Load is the requirements each author owns (§3.2, §3.3), and a weighted figure for the new writing they need: each
`none` row counts 1, each `partial` 0.6 and each `full` 0.15 (a full row still has to be checked and cited). The
weighted loads run from 40 to 45, except A2 and A10, whose rows are fewer but whose extra work is the largest port
(A2) and the schema and the listings (A10).

| Author | Writes | Requirements (all / partial+none / weighted) | Boundaries: what they don't write |
|---|---|---|---|
| **A1 The Booth and Voices** (M1a) | §21, §23; and §0 rule 13, §4.13, §6.9, §6.10's `/preview`, §6.12's shape, §9's clip fixtures, §9.10's M1a slice test, §15.6, §15.8 | 90 / 60 / 44.1 | Gate v1 and the best-take rule (A2); the primitives (A3); the chip rows and GPU rules (A5); the chain module that `booth-line` configures, and the recovery of asset and export intents (A6) |
| **A2 NQ gate v1** (M1a, used by M1b and M1c) | §22; and §8's `vad` and `pitch` commands, §9.3–§9.5's NQ fakes and faults, §14.1's `nq` note, §15.10 rule 5, §16.5; the `nq_thresholds` record's shape, which A7's proof floor uses too | 40 / 33 / 26.1, plus `narration_quality.py`, the derailment check and the pitch tracker | The flag vocabulary (A8); the normaliser's spoken forms (A4: A2 writes the comparison's variants, A4 the golden cross-test); calibration and new threshold versions (A9) |
| **A3 Projects, the rail and the studio shell** (M1b; the shell from M1a) | §24, §18; and §0 rule 1's exception, §2.5 and §14.1's `control` packages, §6.8's `install`, §9.5's manuscript tokens | 91 / 58 / 44.9 | Each screen's content (its feature's author); segmentation (A4: A3 writes which blocks changed and how old lines match new ones, A4 the segmenter as a function of a block's text); the chip rows (A5) |
| **A4 The performance layer** (M1b) | §25, including the line editor that the Script step and Review's E key open | 49 / 45 / 40.0 | Import and revisions (A3); NQ's variants (A2); Review's key handling (A8) |
| **A5 Render queue, unattended work and GPU safety** (M1b; GPU changes from M1a) | §26, §10; and §4.9, §7.4, §7.7, §8.12.3, §9.10–§9.11's M1b tests, §15.7, §18.8's chip rows | 100 / 51 / 41.6 | When a chapter is mastered (A6); proof windows (A7); storage (A6); the notification UI's mechanics (A3) |
| **A6 Assembly, mastering and storage safety** (M1b) | §27, §13; and §3.3 with §10.4.8's CPU helpers, §4.5's reconcile and maintenance loop; the one chain module (§4 D10) | 99 / 44 / 43.8 | The `booth-line` preset's steps (A1); the queue's lanes and slots (A5); the proof and chapter files (A7); the frozen copy's transaction (A7) |
| **A7 Proof, delivery and approval** (M1b, M1c) | §28, §30; and §9.4's master sidecar, §10.4.1's bound for a proof, §16.3's proof judge input | 62 / 51 / 42.6 | The flag vocabulary and coverage rules (A8); the proof's floor once calibrated (A9 writes new versions); storage of the frozen file (A6's §13 rules) |
| **A8 Review** (M1c) | §29, including the flag states (§12.6.5 then points here) | 66 / 62 / 44.6 | Approval (A7); the line editor (A4); the Sound panel (A6); the "why?" panel's data (A2) |
| **A9 Calibration, placement, GPU windows and M1's acceptance** (M1c, M1) | §31, §33; and §16.4, §16.8, §16.9's pointers, §17 | 64 / 56 / 45.2 | Gate v1 itself (A2); the checks and switching code paths of the queue (A5 writes the lane rules that A9's switch triggers) |
| **A10 The registry** (all slices) | §12, §32, §34; and §1.1.5, §1.2.2, §1.6, §2.2, §4.5's step order, the §6, §7 and §9 listings, §19, §20; long jobs and engine jobs (§4 D7) | 68 / 33 / 31.0, plus the SQL and every listing | Any feature's behaviour: A10 lists and indexes, and writes only the schema, versions, ids, the port ledger and the rules every unit follows |

**Order of work inside workflow 3.** All ten write at once from this brief. A10 works in two passes: first the
schema, ids, versions, port ledger, rules and exits; then, once the feature sections are drafted, the listings, each
row checked against its defining section. The review step then checks: every route, event, setting, error code,
fault and table named in §3.4 is defined once and listed once; every requirement of §3.2 is met or carries a
reason; every "Open for review" item is settled.

## 4. Decisions the spec makes once, across slices

Each decision is written in the section named and cited by the others. Each is "decided here" in v2 and listed in
§20 for the owner to review.

**D1. One meaning for "render"** (A10, §1.1.5). *Recommended:* `render` (`r_`) means an assembled master only;
making takes is "perform" in code as in the UI. So a line's Perform again is `POST /api/v1/segments/{id}/perform`
(not SPEC §6.4's reserved `/renders`), runs are `POST /api/v1/chapters/{id}/perform` and
`/projects/{id}/perform`, the estimate types are `booth.perform`, `segment.perform`, `chapter.perform` and
`book.perform`, the run reasons are `perform_chapter` and `perform_book`, and `/api/v1/chapters/{id}/renders` lists a
chapter's masters. *Why:* SPEC §1.2.2 (`r_`), §7.3 (`render.done`) and §6.14 (`/renders/{id}`) already mean a
master; the other sense appears only in reserved names that M0 never built (spec-a K4, A21, A26), so one meaning
costs nothing now and removes the conflict.

**D2. Ids and relations** (A10, §1.2 and §12; each feature section uses them). *Recommended:*
- A project `p_` has chapters `c_` (REAL positions; the front-matter item is a chapter of kind `front_matter`); a
  chapter has blocks `b_`, whose text is kept per manuscript revision `m_`; a block has segments (lines) `s_`, each
  with numbered text revisions (`text_rev` from 1) holding the manuscript text, the spoken text and the word map.
- A take `t_` is one attempt at one text revision of one segment: unique (`segment`, `text_rev`, `attempt`), with
  its recipe `q_`, its work item `w_` and its deciding check `n_`.
- A render `r_` is one master of one chapter, with its manifest (`render_segments`: position → segment, take,
  text revision, start, end, pause, clip edits), timeline, chain and targets; it moves building → current →
  superseded, or frozen → retired; a chapter has at most one current and one frozen master. Its proof is one
  `nq_checks` row of kind `proof`; its timing map is one `timing_maps` row.
- An export `x_` is one encoded file, from a take (a Booth export) or a span of a render (a chapter file).
- A flag `f_` belongs to a chapter, and to a segment, take or render and time where they apply (D9).
- A run (new, with the free letter `g`) is one Perform of a chapter, a book or the checkpoint span, and owns the
  work items it queued (`work_items.run_id`). §1.2.2's "two letters stay free" becomes one: owner to review.
- The Booth is a project of kind `booth` with one chapter; its lines are segments with the same take model, and a
  voice's preview is a Booth take (SPEC §12.5.1).

*Why:* this is schema v1's model (SPEC §12.4; baseline-engine §4) with two additions, runs and timing maps. One take
model for the Booth and books lets Perform again, Review's R key and automatic retries share one path and one
attempt counter.

**D3. Attempts, seeds and the retry ladder** (A5 in §26; A1 for Perform again). *Recommended:* `attempt` counts every
take of one text revision from 1, whatever made it (Perform, Perform again, R, an automatic retry). Its seed is
`seed_for(base_seed, segment, attempt)` (SPEC §17.7); an infrastructure re-dispatch reuses the attempt and its seed.
`retry_step` is set only on automatic retries: 1 a new seed, 2 a sampling change (temperature or top_p within a fixed
band), 3 a clause split. The clause split makes one *derived* take of the same segment: two child generate items
(`parent_item_id`) perform the two halves, which are joined with the clause pause into one take (source `derived`;
both halves' seeds and texts in `passes_json`); NQ checks it against the whole spoken text. Limits count retries
(question 4). A take from step 2 or 3 opens a Review flag (D9), so its line reads Listen (B-110). *Why:* one counter
fits schema v1's unique index `work_one_generate_per_attempt` and the seed schedule. A derived take keeps
segmentation a pure function of the text, so re-segmenting after an edit never has to remember a retry, and a
master's manifest keeps one take per line. B-108's other option, splitting the line into two segments, would
change the chapter's lines whenever NQ fails.

**D4. Staleness** (A10 in §12.6.1; A3 defines the cast). *Recommended:* computed, never stored. A take is stale when
its text revision is older than its segment's, or when its recipe's voice or engine differs from the chapter's
narrator role (B-013; question 11). A stale circled take keeps its circle, and its line reads pending until it is
performed again; a master is stale when its manifest differs from what would be built now (SPEC §12.4.7). *Why:*
SPEC already computes text and render staleness; adding the cast covers PLAN §8 (lines 666–667) with no new column.

**D5. The render queue's model** (A5, §26). *Recommended:*
- Perform (a chapter, the book, or the checkpoint span) makes a run and, in one transaction, sets each line's state
  and queues one `generate` item per narrated line without a circled take of its current text, in reading order,
  at `production` priority (B-080, B-081).
- Generating and checking are separate items (B-091). A retry is a new `generate` item (reason `nq_retry`, its
  `retry_step`), queued by the NQ-result transaction.
- Lanes: `gpu` (generating, and checks under GPU placement), `cpu`, `io` (mirrors). The `cpu` lane gets two slots:
  one for the single CPU NQ worker (by priority: interactive checks and clip transcripts, then production checks,
  then proof windows), one for ffmpeg work (masters, encodes, QA decodes). A chapter has at most one queued `master` item; a newer change replaces it.
- Backpressure: a new production `generate` is admitted only while the run's unchecked takes number fewer than a
  bound (start at 8; tune from measurements), else it waits with reason `backpressure` (B-090, X-113).
- With NQ on the GPU, a chapter runs in passes: all its lines, then their checks, then the retries (B-093; SPEC
  §10.6.1).
- Interactive work (Booth lines, previews, R) goes ahead of the run's next line; nothing in flight is pre-empted.
- Cancel cancels the run's queued items at the next line boundary and keeps the take in flight; restart queues
  the lines it didn't reach (B-088, B-114).
- ETA: the run's remaining spoken characters × the voice's learned seconds per character, adjusted by the measured
  slowdown while the CPU judge runs, shown beside 1.2 × the runtime for proof-listening (B-089, X-113).

*Why:* it reuses M0's work store, scheduler and arbiter as they are (baseline-engine §5.8). The second `cpu` slot
stops an 18-minute proof or a long master holding up every check (spec-b G2). Runs give `cancel_run`, the chip's
progress, `run_finished` and the overnight summary the id they assume (spec-c G8; spec-a G6).

**D6. The checkpoint's span and record** (A5, §26). *Recommended:* the span is the narrated chapters in reading
order, up to and including the chapter in which the fifteenth minute of estimated narrated audio falls (the whole
book if it is shorter). You approve it by listening to those chapters' masters. Each approval or clearing is a
row of the append-only `checkpoints` table: the masters, the cast at approval, your note and the time. A cast change
adds a clearing row. It locks nothing until M2's production lock. *Why:* a span that ends at a chapter's end needs
no partial master and no new render kind (`renders.kind` has only `chapter_master` and `sample`; B-102), and M1b's
one chapter is then usually the checkpoint itself. The cost is more than 15 minutes rendered before approval when
chapter one is long; nothing rendered is wasted, and the span always contains the "first 15 minutes" of PLAN §9.5.

**D7. Long jobs that aren't lines** (A10 in §34; each job's owner names its phases). *Recommended:* every long job
is either a work item (anything a worker or a CPU helper runs: `generate`, `check`, `prepare_voice` for a clip's
gate and transcript or a reference derivation, `master`, `proof`, `encode`, `mirror`) or an engine job (work inside
the engine process: building an import's preview, backup and restore, reconcile and deep verify, the purge,
calibration statistics). An engine job has an in-memory record (id, kind, scope, phase, done and total, start
time), a `job` event and `POST /api/v1/jobs/{id}/cancel`, and writes nothing until its last transaction, so a cancel
or a restart leaves nothing half-made. Work items of the non-line kinds send `work_item` and `work_item.progress` to
their scope's topic, as interactive items do. "Long" means queued, or expected to take more than 2 s (X-081).
*Why:* spec-a K8 and G17 need one answer, used first by M1a's New voice flow and then by M1b's import, masters,
proofs and encodes and M1c's calibration; schema v1's work-item kinds already include these, so no CHECK changes;
an import must create nothing until you confirm it (B-032).

**D8. How NQ results attach to takes** (A2, §22). *Recommended:* every judging is one immutable `nq_checks` row
with its gate, thresholds version and judge, its components (the score's parts, the cut plan, pitch and duration
figures, the uncertain words), its reasons and a word-rows file. A take points at its deciding check: the newest
primary check (`takes.nq_check_id`, `nq_state`, `nq_score`). Gate v1 judges the words left after the planned cuts,
and assembly applies the plan stored with the circled take's check (`render_segments.clip_json`). A changed
comparator, threshold or judge makes new rows; old checks keep their gate and are shown as not comparable (C-097).
The owner's real database keeps its M0 gate-v0 checks, and nothing re-checks a take silently. Calibration sweeps
write to §31's store, never to a take's checks. A clip's Whisper check is not an `nq_checks` row (that row needs a
take or a render); it lives with the clip (§3.4.3). Thresholds are versioned `nq_thresholds` records per judge and
profile, in one shape (A2): gate v1's bounds under the take judge, and the proof's match-rate floor (version 1: 97%)
under the proof's judge (A7, §16.3). *Why:* SPEC §12.4.5 already makes
checks immutable; keeping the cut plan with the check means the gate and the master never disagree about what was
cut (port-audio concern 1; B-134); spec-c G12 found the clip case.

**D9. How Review flags relate to NQ results** (A8 defines flags in §29; A2 and A7 open them). *Recommended:* a
flag is the one record of "this needs your ear"; approval and the line's state both read flags (SPEC §12.6.1 row 8;
C-015, C-052).
- NQ opens flags only on project lines, never on Booth lines: one flag per line (source `nq`) while its circled
  take reads Listen, Retry with its retries used up, or Couldn't check, or came from retry step 2 or 3. Its category
  comes from the reason code, through one vocabulary defined in §29.
- An automatic retry that passes before Review has played the line withdraws the flag. Once Review has played it,
  a replacement take moves the flag to `fixed`, which closes only after an in-context listen with 5 s either side
  (C-049, C-050; PLAN wins over SPEC §12.6.5's "withdrawn when replaced").
- A proof difference opens a flag (source `proof`), and an X mark one (source `owner`), each anchored to the render,
  the segment and the offset in its take; when a newer master is built, every open flag is re-anchored through the
  manifests (C-026). A proof difference that an accepted flag already covers for the same words opens none (C-016).
- Enter's reason is stored on the flag and reported in Review's label report, which never feeds the gated
  calibration figures (question 6).

*Why:* one record keeps the badge, the flag list, J/K, the QC sheet and the approval gate in agreement. Booth lines
have no Review step, so flags there would block nothing and confuse the Booth's own badge.

**D10. The default delivery preset and one chain module** (A6 writes the module; A1 the `booth-line` preset).
*Recommended:* one audio chain module serves mastering, previews and exports. Presets are registry keys with
versions: `booth-line` (question 1's default) for Booth previews and take exports; `chapter-mp3` (MP3 192 kbps CBR,
44.1 kHz, mono, encoded once from the master) for M1b's chapter files. A book line played on its own uses its
chapter's current master chain and gain (B-222), else `booth-line`. "The default delivery preset" of SPEC §0 rule 13
means these until M2's delivery profiles. The preview's cache key and ETag carry the preset's key and version.
*Why:* PLAN §2 rule 11 (line 121): what you hear is what ships; one module stops a Booth line and a chapter sounding
different; SPEC v1 never defines the preset (spec-a G1, G20).

**D11. One peaks format** (A1 for takes; A6 for masters; A3's waveform primitive draws both). *Recommended:* SPEC
§13.4.5's signed-byte min and max pairs everywhere: `/takes/{id}/peaks` serves a take's stored 600 bins;
`/renders/{id}/peaks` serves a master's, computed at mastering at 50 bins per second and cached under
`work:cache/peaks/` (made again if missing). LyreBird's JSON-pair `audio.compute_peaks` (audio.py:173) goes. *Why:*
the Booth's take cards and Review's chapter waveform share one primitive and one route shape; a master needs
finer bins than 600.

**D12. One expected text, and the word map** (A4, §25). *Recommended:* a text revision's spoken text is NQ's
expected text; a chapter's expected text for its proof is the narrated lines' spoken texts in manifest order,
headings included (B-151). With each spoken text the normaliser writes a map from spoken words to manuscript
character spans (`segment_texts.word_map_json`); M1a's Booth lines have none (identity). The timing map counts
manuscript words through it. *Why:* NQ, the proof, the timing map and Review's text must agree on one text (spec-a
A2); a map recomputed later by newer normaliser code could shift Review's highlighting without any text change.

**D13. Where M1's new records live, and the migrations** (A10, §12; the full list is §3.4.3). *Recommended:* M1a
needs no migration: each of its needs fits a column, a JSON field or a property that schema v1 has. M1b's migration
2 adds `runs` (with `work_items.run_id`), `checkpoints`, `timing_maps` and `segment_texts.word_map_json`. M1c's
migration 3 adds the calibration tables. Everything else is JSON, a property, a cache file or computed. *Why:* every
change takes SPEC §12.9.3's light path (new tables and nullable columns; no CHECK rebuild). With nothing in M1a,
carry-list B1 (read the stored library before the database opens) can land as M1b's first schema unit, and the
owner's real database, in use since 2026-12-17, is not migrated before M1b. Labels go in tables because labelling
must survive a crash and resume (C-078).

**D14. Five rules stated once** (owners as named). *Recommended:*
- *API versions* (A10): M1a raises API v1 to 1.1, M1b to 1.2, M1c to 1.3, each with its change-log row and a
  regenerated `docs/api/openapi-v1.json` (A-104, X-034).
- *Words* (A3): one table gives every work-item status and line state its UI word, shared by the Booth, the Perform
  step and Review (A-012; baseline-ui D7).
- *Keyboard* (A3): one handler; its scope is the visible room or rail step; a hidden room's keys do nothing (A-131,
  C-042).
- *Topics* (A3): each screen adds and removes its own topics, and the client sends their union (baseline-ui D4).
- *Notifications* (A5): each alert raises exactly one OS notification: a tray balloon when no window is open (the
  launcher honours the alert's `tray` field), else a Chrome notification while the window is hidden, for incidents,
  a paused lane, finished runs and the overnight summary (X-097, B-216, B-236). SPEC §18.6.5 then follows §10.10.7
  (spec-b C4).

*Why:* each rule would otherwise be restated, slightly differently, by several sections.

## 5. Order: what M1a needs fixed now, and what can wait

All of v2 is written at once (§3.5). The order is about review and sign-off: what must be final before M1a's units
are planned and built, and what may still change until M1b's or M1c's build starts. (D1–D14 are §4's decisions.)

**Final before M1a's build** (the owner's review of these parts, and M1a's questions answered or their defaults
accepted: questions 1, 9, 20–23, 26–28, 36 and 39 of §2; only question 1 blocks):

1. **D1's names**: M1a builds the line's Perform-again route and the estimate types, so their names are fixed
   before any M1b route exists.
2. **D2 and D3's take model**: Perform again and the owner's circle (M1a) write attempts, seeds and circles that
   M1b's retry ladder and M1c's C and R keys extend; the meaning of `attempt` and `retry_step` can't change after.
3. **§22 whole**, with D8: the check rows and their components, the stored cut plan (M1b's assembly applies it),
   the best-take rule, the reason codes and their flag categories (M1b and M1c open flags from them), the
   `nq_thresholds` shape, which the proof's floor uses too (M1c calibrates both), `prefix_context` and the lexicon hook
   (M1b). Any later change to gate v1 bumps the gate version (A-035), so calibration (M1c) measures exactly what
   M1a ships.
4. **D9's first rule**: Booth lines never open flags; flags start with M1b's project lines.
5. **D10 and the exports contract**: the chain module, the `booth-line` preset, the preview's cache key, and the
   export record, file route, sidecar, `spec_json` and `qa_json` shapes, which M1b's chapter files reuse.
6. **§21's voice records**: the per-engine states, `derivation_version`, the reference rule and the rights fields
   (question 22): M1b's Cast lists voices "ready on the engine", and M2's store labels read the rights.
7. **§6.12's Estimate shape**, with the disk-use field and the rule for a wait with no measurement: M1b adds only
   action types, because an API minor version only adds.
8. **D11's peaks format** and the `/peaks` response, which Review's master waveform shares.
9. **D14's keyboard, topics, words and API-version rules**: M1a adds the second room (Voices), and Review's keys
   depend on the scopes.
10. **D7's long jobs**: M1a's New voice flow is the first long job that isn't a line.
11. **D13's "no migration in M1a"**, the slice fixtures and the upgrade-check tool (needed at M1a's exit: X-021).
12. **§13's rules that M1a's writes use**: recovery of `asset` and `export` intents (A-129), the placeholder claim
    for human-named library files (spec-c K7 dates the first to M1b, but M1a's take exports come first: A-029,
    A-032), and the sidecars of assets and exports.
13. **§18's primitives that M1a uses first** (waveform, take card, disclosure, upload drop zone), which Review and
    the Projects room reuse.
14. **The first-run checklist and the library-root rule** (A-099, A-132, B-213): the checklist ships in M1a.
15. **§10's M1a changes** (A-124–A-127, A-130; question 21): M1a is the first slice used for real, on the GPU.

**What M1a must not do**, because each would box M1b in: build `/preview` on `audio.preview_wav_bytes`, which
peak-normalises every line (spec-a K2); mint any `/renders` route for takes (§4 D1); write flags for Booth lines (§4 D9);
keep the cut plan anywhere but with the check (§4 D8); add a migration, which would need carry-list B1 first (§4 D13);
send `voice_key: None` or skip `voice.prepare` for real voices (A-006); queue `mirror` items before an `io`
runner exists to take them, since they would wait for ever and count as work left in the tray's status (SPEC
§6.6): a circle sets the take's `mirror_state` to pending instead (A-028), and M1b's first start queues them.

**Can wait until the slice that builds it** (written now, reviewed before that slice's units):
- M1b: §24 (import, revisions, Cast, search; questions 24, 25, 34, 37); §25 (the normaliser, lexicon and segmenter;
  questions 30, 31; M1a only stores the typed text as its spoken text with no normaliser version, and B-249 changes
  new Booth lines from M1b); §26 (runs, the ladder's details, the checkpoint, backpressure numbers, CPU slots;
  questions 3, 4, 11); §27 (assembly and mastering beyond the shared chain module, and the Sound panel; questions 2,
  10, 12, 29); §28 (proof windows, the timing map, chapter files and QA; questions 18, 19); §13's mirrors,
  reconcile, backups and restore, purge, disk levels during a run and log retention (question 5); migration 2's SQL
  (final before M1b's first schema unit).
- M1c: §29 (question 8), §30 (question 17), §31 (questions 6, 13–16, 38), §33 (questions 32, 33); migration 3's
  SQL.
- Later milestones' scope, kept out of M1 by their defaults: questions 7 (line lists, M7) and 35 (pictures).

## 6. Risks for the build

| Risk | Where it bites | What the spec or the unit plan does about it |
|---|---|---|
| **The biggest port:** `narration_quality.py`'s alignment and scoring core (about lines 25–1638 and 1947–2470 of 2,554), its 14 variant passes, and four bugs to fix while porting (B5, B6, B15, B16) | §22, M1a | Parity fixtures: run ChapterStream's own functions once on the window-1 fixtures and synthetic inputs, from a scratch copy, outside VoxPop's runtime, writing nothing into ChapterStream, and store the outputs with the source commit (port-audio concern 3). §32 must say how a unit does this within SPEC §0 rule 1 and the hygiene test |
| `soundbooth_engine.py` (2,056 lines) splits across slices, and every editing function reads and writes 16-bit WAV through `wave` | §22 (M1a), §27 (M1b) | Adapt to float arrays read with soundfile; the cut plan in M1a, splicing and the seam pass in M1b (port-audio §5, §12) |
| Chapter detection: the threshold bug imports named-chapter books as one chapter; 5 of 14 Gutenberg books split correctly | §24 | A Christmas Carol and The Return of Sherlock Holmes as regression fixtures; "split here" in the import preview (port-text T12, C5) |
| The revision diff that keeps line ids across edits, "the riskiest text unit in M1b" | §24, §25 | Property tests (port-text C6, R2); the segmenter as a pure function of a block's text (§3.5) |
| The normaliser is a rewrite (port-text's 35 probe cases show its defects), and every rule needs an NQ equivalence, or correct readings count as M1c's false flags | §25, §22 | One ordered, versioned rule list; B-237's golden cross-test through NQ's comparison (port-text N1, C4) |
| New code with no source: chapter proof, the timing map's layering, designed pauses, the bed, the chain in PLAN §9.8's order, pre-delivery QA, the best take and the attempt log | §26–§28 | Write them to PLAN §9.5–§9.8's numbers; T0 tests on fakes first (port-audio summary item 2, §14) |
| **New libraries** in `control`: pypdf (BSD-3), python-docx (MIT) with lxml (BSD-3, compiled wheels), striprtf (BSD-3); defusedxml optional (PSF); EbookLib avoided (AGPLv3+). Untrusted files are parsed in the engine process | §24, M1b | Each is a hash-checked lock change (SPEC §0 rule 9) with new notices (§2.5); size, unpacked-size, entry-count and time limits; imports run as engine jobs (port-text §4, C2) |
| `nq`'s librosa is 1.0.1 where Serially ran 0.11.0 (pYIN, trim); Silero VAD ships inside faster-whisper's wheel and has no `models.lock` entry | §22, M1a | A parity check before thresholds are trusted (port-audio concern 2); a §8.6 rule for a model with no weights of its own (spec-b G3) |
| ffmpeg 8.0.1: `alimiter` limits sample peaks, not true peak; astats' noise floor isn't ACX's measure; MP3 decoding by soundfile is unverified | §27, §28 | Oversample or keep a margin and verify true peak on the decoded MP3 (port-audio concern 5); measure the floor in numpy (AX2); decode with ffmpeg; T1 checks of libmp3lame CBR, ebur128 and loudnorm (port-audio §14 item 6) |
| **GPU windows**, each only after the card is checked idle, one GPU process at a time, never beside ComfyUI or FLUX (X-014, X-201, X-215, X-216): M1a's smoke test with your first voice (A-110) and the capability re-run (question 27); the idle baseline measured again after RoboStock's row (X-117); the owner-kit window (carry-list D5); M1b's real chapter (B-230); M1c's ~300 calibration renders, each candidate judge's transcription and the GPU judge's failure checks (C-093, C-124); the acceptance run (X-001) | §17, §33 | §33 lists the windows with their order and rough length; §17 gains their plan entries; Claude runs them (PLAN §19.8; docs/STATUS.md:51–54) |
| **One CPU judge for everything:** RTF 0.91 alone and 1.05 under load, and parity generation slows by about 30% beside it; a 20-minute chapter's proof takes about 18 minutes | §26, §28, §33 | §4 D5's second `cpu` slot, proof windows, backpressure, and an ETA that allows for the slowdown (carry-list B6; X-113); question 32's "one sitting" depends on it |
| The T0 suite takes 24–28 minutes, a unit is done only when the whole suite passes, M1 adds most of the tests, and two tests are flaky | every unit | The unit plan (workflow 4) adds faster tiers or markers and fixes the flakes first (baseline-engine §9.1; X-203; carry-list C21, C22) |
| **The fold**: v2 is written onto `docs/SPEC.md` v1.1, which workflow 2 was still assembling at 2026-12-23 01:01 | all of v2 | Re-anchor every frozen-copy citation after the fold's Assemble step; some conflicts may already be settled there (`progress.json`; spec-b C12) |
| Duplicates left in the req files: X-173–X-183 against M1b's mastering rows; X-193, X-194 against C-053, C-075–C-076 | §27, §30, §31 | The owning section of §3.2 wins; the cross row stays a checklist (`gaps.md`, "Gaps not closed" item 3) |
| Your real home already holds a database from the real runs of 2026-12-17 to 2026-12-22 | M1a | No migration in M1a (§4 D13); the checklist opens once on it and keeps its library (A-132; docs/STATUS.md:118–128) |
| Stale lines in your own documents, outside the inputs: `docs/STATUS.md:103` still lists "Commit VoxPop"; PLAN §5.4 (line 362) records driver 610.62, now 617.68; `docs/build/followups-open.md:48`'s wording misled three inputs | STATUS, PLAN | For you to correct (`gaps.md`, item 4); the spec cites 617.68 |

**The owner's time** (estimates; building carries on with fakes meanwhile, X-025):
- Before any M1 code: review the v2 sections and the unit plan (X-024); answer §2's 39 questions (5 block).
- M0 steps M1 leans on: the golden verdicts (about 15 min) and the optional capability A/B (about 10 min), before
  M1a's Engine room (X-029); recording the owner kit, then a short window (X-030; carry-list D5); signing off the
  gallery, icon, splash and a fresh shot pack (X-031; carry-list C39, D10); reviewing the "decided by Claude" items,
  the errata and the arbiter's choices (X-032; carry-list D2, D3).
- At each slice's exit, three times: your OK to run the upgrade check on a copy of your latest live backup (X-019,
  X-021), and using the slice for real.
- M1c: labelling, 2–3 h (X-026), plus about 1 h for a fresh batch if a threshold changes (question 15);
  proof-listening, about 1.2× the runtime of each chapter (X-027): at least M1c's chapter and the acceptance chapter.
- M1's exit: the acceptance run, about 2–3 h (question 32), and the walkthrough sign-off (X-028).
- The plan's usage limits (weekly and 5-hourly) bound the agents' time too, so units stay small, restartable and
  saved as they go (X-202).

## 7. M0 carry-overs that land before or inside M1a

From `carry-list.md` (A, B, C, D rows), `baseline-engine.md` §11 (D1–D23) and `baseline-ui.md` §7 (D1–D16). Sizes
are carry-list's: S under one unit, M one or two units, L a slice's own feature.

**7.1 One M1 shell unit before M1a's first real lines** (all S; carry-list A.2 and baseline-ui D1–D7):

| Item | What | Requirement it serves |
|---|---|---|
| carry-list A10 (baseline-engine D1) | The engine reads the measured capability manifest (the folder is wrong today), and the JSON ships with the package | A-084; waits, the Engine room |
| A11 (part of baseline-engine D4) | `build_ready` passes `patch_set` and `adapter_version`; `tts.generate`'s `done` carries the engine block | A-097 |
| A12 (part of baseline-engine D3) | `gpu.idle_baseline`, `gpu.wedged_at`, `gpu.versions` registered as internal read-only settings; an unknown key logged once | A-101, X-212 |
| A13 (part of baseline-engine D3), C10 | The version record stored at every real start; driver 617.68's WSL header parsed; a read-only T2 query test | A-130 |
| A14 (baseline-engine D2) | Your last state-changing request recorded and passed to `wire_gpu` | A-095, X-120 |
| A15 (baseline-ui D1) | The real Settings drawer mounted, with `openSettings(section)` and focus returning to the gear | A-100, X-063 |
| A16 (baseline-engine D23) | A failed load drops its `__context__` frames, so the out-of-memory retry can free them | X-129 |
| A18 | A T1 test decodes a real FLAC through `judge_audio()` in `nq` | PLAN §15 M1a (lines 1645–1646, 1650) |
| A20 | The real start timed against the 5 s budget | SPEC §4.5's start-up budget |
| C1, C3, C37, C41, C42 | `engine_code_sha256()` pinned at start; the headroom settings; tests for the chip in StateView and events; tidy-ups; `openapi-v1.json` regenerated with `chip` | A-090, A-104, X-034 |
| baseline-ui D2–D7, D11 | Reduced motion that works; **one key handler with scopes** (before Voices lands); topics per screen; routes only to rooms with a tab; load failures shown (`LoadFailed` styled); one words table (= carry-list A4); the mock gains `chip` | A-131, A-012 |
| baseline-ui D10, D16 | Two decisions to record before M1a's UI units: how screens are tested (a DOM harness, more e2e on the mock, or both), and the styling convention (SPEC adopts the kit's utility classes, or the kit moves to `vp-` classes) | A3, §18 |

**7.2 GPU-safety work before M1a's first real use** (M):
- carry-list A17 (baseline-engine D22; question 21): a host's start-up failure is not a device incident (A-125).
- A19 with A-127 and C9: an unmatched compute context counts as unknown (A-126), with RoboStock's row landing
  first (A-127) and the guard's matchers checked (ChapterStream's `uvicorn`, ComfyUI).
- Then carry-list D6 (X-117): the idle baseline measured again, with RoboStock's worker closed.
- Optional: C8, the settle discounting a stopped host's own memory.

**7.3 Inside M1a, as its own scope:**
- carry-list A1 (baseline-engine D8): voices end to end: `voice_id` on items, `voice_key` and `prepare` in
  `build_request`, the reference's hash in the recipe, real-mode presets as question 23 says (A-005, A-006).
- A2: `/preview`, Perform again, the circle route, the peaks route (§4 D11), project base seeds.
- A3 (after A11): the take writer stores the engine block and `patch_set`, and flags `hit_token_cap` (A-097).
- A5: the words for NQ reasons on the badge (A-019); the words for work states are 7.1's table.
- A6 (question 20): the encode-gain rule (A-128).
- A7 (baseline-engine D10): the perf store fed (`load_s`, RAM peaks, lifecycle metrics) and read, with a `CostBook` for `wire_gpu`
  (A-079).
- A8 (baseline-engine D19): every chip row tagged M0 fed (A-124).
- baseline-engine D9 (carry-list C11): LRU eviction on `load`, only if one host must hold two models.
- baseline-engine D14: recovery applies `asset` and `export` intents (A-129).
- carry-list C6 (baseline-engine D16, D20): the routes M0 left half-done: `drain_s` in the shutdown answer,
  `admin_eta`, `hosts_info`'s fields, and the NQ worker's state in the GPU status.
- baseline-ui D8, D14; carry-list C38: the chip popover's "GPU settings" opens Advanced › GPU and `cancel_wait`
  cancels only the waiting item; the Booth's empty state offers "Upload a reference clip"; e2e checks for fonts,
  dialogs and the drawer.
- carry-list B2, B3: the upgrade-check tool under one name (X-019), and dbcheck skipping the `perf_stats` sentinel,
  by M1a's exit (X-021).
- baseline-ui D9, carry-list C39: the shooter fixed and a fresh shot pack, before your sign-off.
- carry-list A9: at M1a's exit the desktop shortcut runs real mode (`install.ps1` without `-Fake`; A-114).

**7.4 Your answers M1a needs:** carry-list A6 (question 20), A17 (question 21) and A21 (question 26), and questions
1, 9, 22, 23, 27, 28, 36 and 39.

**7.5 Not needed before or in M1a:** carry-list B1 (before M1b's migration 2, §4 D13); baseline-engine D5 and D6, disk
levels and the maintenance loop (M1b's first storage unit; spec-c K12); baseline-engine D11–D13, D15, D17, D18 and
D21, and carry-list B4–B14 (M1b, M1c); carry-list C2 and C4–C36 apart from those above (maintenance between slices);
carry-list's remaining D rows (yours); carry-list E1–E11 (M2 and later).
