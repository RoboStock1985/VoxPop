# M1 planning inputs: the critics' findings and what was done

Written 2026-12-22 by the inputs-correction step of workflow 1 (Gather). Status: **complete**: all 52 findings were checked against the sources and are closed below.

**How this was done.** Each finding was checked against PLAN v0.3 (`docs/PLAN.md`), the frozen SPEC copy (`docs/build/m1-planning/spec-v1-draft1.md`), M0's code at `661b16f`, ChapterStream (read only) and the other inputs. Every finding held, so none was rejected; two overstated a detail, and their entries correct it (K11, C1). The edits to `req-*.json` were made with a helper that rewrites each JSON in its own layout, regenerates the matching rows of its `.md`, recounts the totals and checks that every row matches. All four JSON files parse, and every requirement or question ID they cite exists. Only files in `inputs/` were changed.

**Counts after the fixes.** req-m1a: 134 requirements (was 120) and 10 owner questions (was 6). req-m1b: 249 (235) and 15 (9). req-m1c: 126 (118) and 7 (7). req-cross: 220 (219) and 5 (7, after QX-2 and QX-3 were merged into QC-1 and QC-5).

**New IDs.** req-m1a A-121 to A-134 and QA-7 to QA-10; req-m1b B-236 to B-249 and QB-10 to QB-15; req-m1c C-119 to C-126; req-cross X-220. Numbers follow on from each file's last ID, so some differ from the critics' suggestions: C14's "QA-7" is QA-9, because C6's pitch question took QA-7 and C12's start-up question QA-8.

## Summary

| Finding | Severity | Lens | Outcome |
|---|---|---|---|
| C1 | blocker | coverage | fixed |
| C2 | blocker | coverage | fixed |
| C3 | major | coverage | fixed |
| C4 | major | coverage | fixed |
| C5 | major | coverage | fixed |
| C6 | major | coverage | fixed |
| C7 | major | coverage | fixed |
| C8 | major | coverage | fixed |
| C9 | major | coverage | partly fixed |
| C10 | major | coverage | fixed |
| C11 | major | coverage | fixed |
| C12 | major | coverage | fixed |
| C13 | major | coverage | fixed |
| C14 | major | coverage | fixed |
| C15 | major | coverage | fixed |
| C16 | major | coverage | fixed |
| C17 | major | coverage | fixed |
| C18 | major | coverage | fixed |
| C19 | major | coverage | fixed |
| C20 | major | coverage | fixed |
| C21 | minor | coverage | fixed |
| C22 | minor | coverage | fixed |
| C23 | minor | coverage | fixed |
| C24 | minor | coverage | fixed |
| C25 | minor | coverage | fixed |
| C26 | minor | coverage | fixed |
| C27 | minor | coverage | fixed |
| C28 | minor | coverage | fixed |
| C29 | minor | coverage | fixed |
| K1 | major | accuracy | fixed |
| K2 | major | accuracy | fixed |
| K3 | major | accuracy | fixed |
| K4 | major | accuracy | fixed |
| K5 | major | accuracy | fixed |
| K6 | major | accuracy | fixed |
| K7 | major | accuracy | fixed |
| K8 | major | accuracy | fixed |
| K9 | major | accuracy | fixed |
| K10 | major | accuracy | fixed |
| K11 | minor | accuracy | fixed, with one correction to the finding |
| K12 | minor | accuracy | fixed |
| K13 | minor | accuracy | fixed |
| K14 | minor | accuracy | fixed |
| K15 | minor | accuracy | fixed |
| K16 | minor | accuracy | fixed |
| K17 | minor | accuracy | fixed |
| K18 | minor | accuracy | fixed |
| K19 | minor | accuracy | fixed |
| K20 | minor | accuracy | fixed |
| K21 | minor | accuracy | fixed |
| K22 | minor | accuracy | fixed |
| K23 | minor | accuracy | fixed |

## Outcomes

### C1 (blocker, coverage): fixed
Holds. A-034's verdict rule had no place for either finding, A-041 only reported them, C-080 counts a defect as caught only on Listen or Retry, C-082 gates both types, SPEC §17.4's K set (9003-9008) plants neither invented audio nor anything for it, QC-3's default blocks a type with fewer than 20 defects, and the real worker returns `vad.intervals` null (backends/faster_whisper.py:345-348, because `transcribe()` doesn't return them). One correction: the fake already has a `truncate` fault that "shows up as … a truncated ending" (SPEC §9.5.3; faults.py:48), so only invented audio lacks a fake.
Changed (req-m1a): new A-121 (either finding makes the verdict at least Listen with reason code `invented_audio` or `truncated_end`, never Pass; Retry only through A-034's rules, per PLAN §10 item 4, line 1100); A-034 lists the findings among the Listen causes; new A-122 (the real worker reports `vad.intervals` from faster-whisper's bundled Silero VAD; inside `asr.transcribe` or as `vad.detect`); new A-123 in Tests (an `invent` fake fault beside the existing `truncate`); A-041's notes put both checks in M1a's gate v1. (req-m1c): new C-119 (at least 20 defects per gated type; an invented-audio plant such as a reversed span appended after the last word; truncation uses `truncate_tail`); C-073, C-099 and C-100 now point to these.

### C2 (blocker, coverage): fixed
Holds. C-058 refuses approval on `not_run` or `not_measurable`, C-060's spread had "nothing to compare" for a book's first chapter, C-059 left the spread out, and B-144 only flagged.
Decided (one place, C-060): the spread is the largest minus the smallest whole-file RMS over the approved chapters plus the one being approved; with one chapter it is 0 dB, a measured pass. Over 1 dB it refuses the approval and names the chapters at each end, because PLAN §9.8 lists the spread among the level targets the frozen master "must pass" (lines 890–891, 941); an acceptable flag was not chosen for that reason.
Changed: req-m1c C-060 (the rule) and C-059 (now lists the spread, and says LUFS is reported, not gated); req-m1b B-144 (the QA report warns over 1 dB across the current masters and gates nothing in M1b; from M1c approval uses C-060).

### C3 (major, coverage): fixed
Holds. B-224 and C-106 each claimed "migration 2"; X-021 wanted a fixture per slice, A-119 "the slice's fixture", X-017 only m1-exit.db; baseline-engine §4.9 and SPEC §12.9.6 planned no M1 migration, while B-104, B-164, C-087, A-057 and A-039 name schema needs.
Changed: req-cross X-022 states the rule (each slice that changes the schema adds the next numbered migration; no two share a number; none before X-023, which is carry-list B1) and lists the known needs per slice. X-021: every slice saves its exit fixture (m1a-exit.db, m1b-exit.db, then m1-exit.db at M1's exit), and the upgrade test runs on every earlier fixture and a copy of the latest live backup. B-224 and C-106 now say "the next number after the previous slice's"; A-119 points to X-021; baseline-engine §4.9 updated (and its stale "not yet committed" note fixed, K11). Choice beyond the finding: every slice saves a fixture, not only a slice that migrated, so a later migration is tested on that slice's rows too.

### C4 (major, coverage): fixed
Holds. A-035 derailed on raw gaps and said excision "doesn't arise in M1a"; B-134 and X-152 judged gaps after the planned cuts; port-audio ED1 ("Plan computed with the check (M1a)"), NQ1 ("judge on the post-cut words") and concern 1 agree with B-134. SPEC §17.4's `insert_gap` plants 3.00 s of silence (9006), which the 2.0 s dead-air tier cuts.
Decided: one gate v1 definition from M1a on, in ChapterStream's order (the choice port-audio, B-134 and PLAN §18 line 1945 already imply): the dead-air cut plan (over 2.0 s → 1.2 s; trailing over 2.0 s → 0.8 s; each cut verified) is computed with the check and stored with it, and the gate judges the post-cut words (length ratio 0.85 once a cut was made). The Booth's preview and export apply the same cuts (PLAN §2 rule 11).
Changed: req-m1a A-035 (restated, with PLAN §10 line 1055 and §2 rule 11, the post-cut port lines, and the gate-version rule); QA-4's default (the Booth preset starts from the cut take); req-m1b B-134 (shares the plan; A-035 owns the rule); req-cross X-152's notes; req-m1c C-119's notes (`insert_gap` counts as a dead-air plant that NQ must not flag; derailment plants must survive the cuts). No version bump is needed, because the definition no longer changes between slices.

### C5 (major, coverage): fixed
Holds. port-text C4 (459-468) and probe §5.5 (419-422) show "Henry the Eighth"/"VIII", "X.Y.Z."/"XYZ", a spoken e-mail address and "one thirty p.m."/"1:30 pm" failing to match after NQ's normaliser; B-040, B-043 and B-044 write such forms; B-226 adds only `asr_digits` and `asr_us_spelling`.
Changed (req-m1b): new B-237 (Normalisation: every normaliser rule ships with its NQ equivalence, a variant in gate v1's comparison or a text-normaliser rule, checked by a golden cross-test through NQ's comparison); new B-238 (Schema and tests: fake-ASR faults that write a regnal Roman numeral, a one-word acronym and clock digits). The e-mail form depends on whether M1b keeps an address rule at all (see C24).

### C6 (major, coverage): fixed
Holds. X-144 deferred narration_pitch.py ("pitch and pitch calibration (M2 or M6)") while A-039 ports it into gate v1 and A-120 closes it at M1a's exit; A-039 had no per-voice p95 although PLAN §10 (line 1052) and §18 (line 1964) name one; port-audio NQ6 and B1 give the unit bug and the fix; port-audio Q3 was not asked.
Changed: req-m1a A-039 adds the history-derived bar, max(10 st, p95 − centre), with B1's evidence (narration_pitch.py:147-149, 175-180, 270-276) and PLAN §18 line 1964; new owner question QA-7 (port or fix the bar bug; default fix). req-cross X-144 defers only voice_pitch_calibration.py (M6, PLAN §15 M6 lines 1838–1839); X-141 lists narration_pitch.py among M1a's rows; X-172 is now a cross-reference to A-039.

### C7 (major, coverage): fixed
Holds. B-132 switched on all four ChapterStream tiers; B-126 said gaps inside a line are never edited; PLAN §9.8 (903–905) edits inside a segment only after a Lab A/B; port-audio ED1 and Q2 keep the moderate and contextual tiers off.
Changed: req-m1b B-132 keeps only the dead-air tier (over 2.0 s → 1.2 s) and the trailing tier (over 2.0 s → 0.8 s) on, citing PLAN §9.8 (920–921); the other two are ported, off, until a Lab A/B. B-126 now excepts B-132's cuts. New owner question QB-10 carries port-audio Q2 with its default.

### C8 (major, coverage): fixed
Holds. spec-b C2: no gain-invariant key of the takes matches a master that adds pauses, a bed, a high-pass, compression, a limiter and 44.1 kHz resampling; spec-b C3: SPEC §9.5.1 strips tokens only at dispatch, after import, segmentation and normalisation have read the text.
Changed (req-m1b): B-159 restated (in fake mode the mastering step writes the master's own sidecar, keyed by the master's audio key, with each take's words moved through the timeline; SPEC §9.4's wording must change); new B-239 (fault tokens in a fixture manuscript are lifted out at import into a positional fault list that the segmenter and normaliser never see; real mode refuses a manuscript with a token).

### C9 (major, coverage): partly fixed
Holds. carry-list B11, B12, B13 and C6, baseline-engine D15 and spec-b G8 and C1 all check out against the code (scheduler.py:859-870, 938-952; wiring.py:721-722; arbiter.py:2028-2036) and SPEC §10.4.1 (4965–4966, 4973).
Changed (req-m1c, NQ placement): C-096 now says "its GPU value" and notes the `cpu`/`gpu` against `cpu_int8`/`gpu_fp16` conflict for the spec to settle (spec-c K1, carry-list D8); new C-120 (queued checks re-laned with the setting), C-121 (a GPU check error records `not_run`; full, since SPEC §16.4, 8701–8702, already says so), C-122 (the change takes effect without a silent restart, or asks for one), C-123 (chapter proof on a GPU host runs in windows within the maximum hold, or gets its own bound) and C-124 (a T2 run provokes the GPU judge's failure checks before the switch). Not done here: settling D8's values in SPEC itself, which is workflow 3's (SPEC files are outside this step).

### C10 (major, coverage): fixed
Holds, and is slightly worse than stated: the engine sets an alert's `tray` field false whenever a window is open at raise time (engine/voxpop_engine/evidence.py:1428), so honouring the field in the launcher alone would not notify a minimised window; the UI has to raise the Chrome notification. notify.ts is unused (baseline-ui D15; carry-list C36).
Changed: X-097 is the single rule (above). req-m1b B-216 is restated as X-097's M1b part (a Chrome notification, while the window is hidden, for each alert the tray doesn't show: incident, paused lane, finished run, overnight summary), now partial, with the §18.6.5 change noted for workflow 3. New req-m1b B-236 (safety): one Windows notification per alert, the launcher showing exactly the alerts whose `tray` field is true (followups-open.md:83), with a fake-mode e2e test. Placed in M1b because unattended renders and Chrome notifications start there (SPEC §18.6.5's own decision; X-098).

### C11 (major, coverage): fixed
Holds. routes/state.py:45-78 (`chip_view`) feeds only stopping, the two pauses, the lease wait, performing and idle; the erratum (docs/build/spec-errata/e2e-slice-status.md:13-16) records the chip reading "Ready" while the breaker had paused the lane; X-070 was full on SPEC alone.
Changed: new req-m1a A-124 (Real-mode readiness, safety): the engine feeds every chip row SPEC §18.8.3 tags M0, and an e2e test on fakes checks that each fault scenario shows its row and never "Ready". req-cross X-070's notes point to it.

### C12 (major, coverage): fixed
Holds. incidents.classify (incidents.py:133-143) makes every fatal `cuda` error a device incident; window 1 opened one for "no CUDA-capable device" (done/w1-nq-probe.md:78-80); carry-list A17 says "Owner decides the rule"; baseline-engine D23 (no `__context__ = None` in gpu_worker.py) blocks the free before the OOM retry.
Changed: new owner question QA-8 (default: both cases are a start-up failure of the host, not an incident); new req-m1a A-125 (GPU rules, safety) with a fault test on fakes; req-cross X-129 now requires the failed load's frames to be dropped so the free works, and is partial (SPEC fixes the retry, not the release).

### C13 (major, coverage): fixed
Holds. guard.py collects `unmatched_compute` (551, 601, 954) but its verdict ignores it (carry-list A19); SPEC §10.8.4 adds `unknown` only for memory above 1,536 MiB with no app (5473); §10.8.5 has no RoboStock row and "Adding an app is a SPEC change" (5482–5483); `unknown` can only be proceeded once (5522); the owner's rule is docs/STATUS.md:177-186.
Changed (req-m1a, GPU rules): new A-126 (an unmatched compute context counts as `unknown`, whatever its memory); new A-127 (a RoboStock row: its worker allowed while idle as a remembered "proceed while loaded" choice, waiting while active, any other RoboStock process unmatched; lands before X-117's re-measured baseline); A-089 and req-cross X-116 are now partial; X-117's notes give the order.

### C14 (major, coverage): fixed
Holds. carry-list A6 and baseline-engine D7 owe the decision before M1a; the first real take read `listen` for `encode_gain` alone (docs/STATUS.md:120; nq.py:266-282); 11 of 30 golden cells exceed full scale (docs/research/2026-12-16-gpu-window-1.md:58); QA-1–QA-6 didn't ask it.
Changed (req-m1a): new owner question QA-9 (the critic's QA-7; numbered after C6's and C12's questions), default: keep SPEC §13.4.5's lossless gain, record it as a non-generative pass, Listen only if clipping remains; new A-128 (NQ gate v1) states that outcome; A-040's notes point to both.

### C15 (major, coverage): fixed
Holds. baseline-engine D5 (no `DiskMonitor`, no disk hook: takes.py:115-123, scheduler.py:708-709), spec-c K12, SPEC §13.10's levels (7812–7815), baseline-engine D14 (recovery.py:229-233 leaves render, export, mirror and asset intents) and carry-list B5 (only the rolling record is pruned, evidence.py:893-899) all check out; B-096 and X-104 cover only the refusal before a run.
Changed: new req-m1b B-240 (stop and floor levels enforced item by item during a run, with one notice and an automatic resume), B-241 (14-day pruning of kernel and lease logs; the incident-note rule left to the M1b spec, kept meanwhile) and B-242 (recovery applies render and mirror intents); new req-m1a A-129 (recovery applies asset and export intents); B-122 and X-104 point to them.

### C16 (major, coverage): fixed
Holds. port-audio NQ7 put "retry items with `reason` `nq_retry`" in M1a with tests that "stop after 3", and §14 item 5 said "(M1a) … at most 3 attempts"; A-014 and QA-3's default re-perform nothing in M1a; B-106 puts the ladder in M1b; QB-1's default is 3 retries after the first take.
Changed: port-audio NQ7 (the gate rule stays M1a; the retry loop and its tests move to M1b, following QB-1's limit and the whole ladder) and §14 item 5; req-m1a A-108 (M1a's fault tests check verdicts only), A-014's notes; req-m1b B-106's notes. Follow-on from C4: under the post-cut gap rule the fake `gap` fault (2.5 s of digital silence) is cut back and no longer derails, so the tests now expect that, and A-108 notes that SPEC §9.5.3's `gap` row needs the post-cut wording.

### C17 (major, coverage): fixed
Holds. wiring.py:656-664 compares with a `gpu.versions` that nothing writes (carry-list A13, baseline-engine D3); the WSL header parse fails on driver 617.68 (gpu.py:282, carry-list C10); with no stored record `version_changes` returns no change (evidence.py:1238-1239), so nothing ever pauses; the driver moved from PLAN §5.4's 610.62 (line 362) to 617.68 (docs/research/2026-12-16-gpu-window-1.md:167). X-131 was full with only the key registration noted.
Changed: new req-m1a A-130 (GPU rules): store the record at every real start, parse 617.68's header, a read-only T2 test, and with no stored record start paused and ask for the smoke tests or "continue" (expected, since windows 1 and 2 ran on 617.68). req-cross X-131 now partial, with the true M0 state.

### C18 (major, coverage): fixed
Holds. baseline-ui D3 (keyboard.ts:115, :127; App.tsx:43-55, 63-72): hidden rooms keep their keys; X-059 adds Voices in M1a; SPEC §18.10.1 rule 1 wants one handler and §18.10.3 gives scopes, but nothing ties the scope to the visible room.
Changed: new req-m1a A-131 (Voices: room): one handler whose scope is the visible room or rail step, hidden rooms' shortcuts inert, with an e2e test that Space and Ctrl+Enter in Voices do nothing to the Booth. req-m1c C-042's notes point to it.

### C19 (major, coverage): fixed
Holds. B-023 removed "any contents page" (via parse.py:276, `_strip_contents`); port-text T13 says keep it as a skipped front-matter block, never delete it; PLAN §9.1 (line 723) skips contents by convention and §2 rule 4 keeps the manuscript intact.
Changed (req-m1b): B-023 removes only PDF extraction debris (running page numbers, repeated running headers) and no longer ports `_strip_contents`; new B-243 (all formats: only debris is removed, each removal listed in the preview; the contents page stays as a block of the front-matter item, labelled contents). Because skipping a single block is M2's (B-034), in M1b the contents page is skipped with the whole front-matter item (B-036), not as a block of its own as the critic proposed.

### C20 (major, coverage): fixed
Holds, with one addition. port-audio §12 (SA:380) already says to split soundbooth_engine.py; ED4 (splicing) and ED7 (seam pass) are M1b's; routers/soundbooth.py and routers/batch_producer.py have no ledger row (audit rows: soundbooth audit :385 "Adapt", :408 "Adapt ~330"); port-text L6 maps sof_pronunciation.py to M2; T9 (text_repair.py) and S2 (sentences.ts) are M1b's; plan-review.md:1172 dropped sentences.ts. Also found: X-142 listed segment_ambient_mixer.py, which port-audio AS3 skips, and X-141 said the "Generate a Chatterbox clip" row belongs to M1a, which port-audio SB7 skips.
Changed (req-cross): X-141 (M1a part of soundbooth_engine.py with line ranges; narration_pitch.py; a proposed Adapt verdict for routers/soundbooth.py; SB7's Skip noted); X-142 (M1b part of soundbooth_engine.py; text_repair.py and sentences.ts added, with the departure from the plan review recorded; sof_pronunciation.py and segment_ambient_mixer.py removed; batch_producer.py moved out of M1b: its runners make Serially show episodes (batch_producer.py:381-1347), so its queue is superseded by M0's and its episode runners go to M7 with X-144); the routers/soundbooth.py verdict is grounded in its route list (profiles, clips and preview to M1a; Google M4b; recording and guided script M3; duplicate, tags and pitch calibration M6; generate-clip skipped); X-144 (sof_pronunciation.py at M2); new X-220 (LyreBird copies need a SPEC §2.2 or §19 place, from b9f631f, before they are copied). req-m1a A-030's notes now cite export.py at b9f631f (FORMATS :96-126, BUILTIN_PRESETS :172-185; the old :95-125 and :172-186 were off by one).

### C21 (minor, coverage): fixed
Holds. Only port-audio Q1 (QB-6) and port-text Q1 (QB-8) had been carried.
Changed: port-audio Q2 is now req-m1b QB-10 (see C7) and Q3 is req-m1a QA-7 (see C6). port-audio Q4 is req-m1a QA-10 with the default changed to "no reading list in M1a", because PLAN §15 M3 (1748–1749) puts guided recording, its script included, in M3 and A-048 keeps it out; port-audio's Q4 now says so and keeps its first default as the alternative. port-text Q2–Q5 are req-m1b QB-11 (private manuscripts as fixtures; default no), QB-12 (British number readings; B-038's default), QB-13 (24-hour clock; B-040's 12-hour reading) and QB-14 (front matter skipped as one item; B-036, with B-243's contents block).

### C22 (minor, coverage): fixed
Holds. B-211 deletes a superseded master's file after 1 h; B-207 said masters are never purged without qualification; PLAN §5.3 (line 355): "Masters are never purged automatically"; SPEC §13.9.1 (7752) decided the exception.
Changed (req-m1b): B-207 now says current, frozen and retired masters are never purged; B-211's notes say it stands only on the owner's answer; new owner question QB-15 (default: a superseded working master is not a master in §5.3's sense, recorded as a PLAN erratum).

### C23 (minor, coverage): fixed
Holds. PLAN §15 M1 (1642–1643) and §4.4 (250–256) require the checklist; A-099 said "by the slice that ships it", X-085–X-089 named no slice, B-213 called it open, spec-a G10 notes no record of its state.
Decided: M1a ships it, with the library and engines steps (A-114 returns the shortcut to real mode at M1a's exit, and the library is set there). Changed: req-m1a A-099 restated; new A-132 (first launch is detected from a stored checklist record, not an empty database, so the owner's real home, which has a database from 2026-12-17 to 2026-12-22, gets it once with its stored library shown and unchanged); req-cross X-085 and req-m1b B-213 point to them.

### C24 (minor, coverage): fixed
Holds for every item named: port-text N5, N9, N12, T9, T10/C5, T11 and L4, and port-audio ED6, plan M1b work that no requirement asked for (B-059 had only the four en-GB seeds; B-133 said nothing of a burst over a word).
Changed (req-m1b), all added rather than deferred, since each ledger row puts the work in M1b: new B-244 (per cent, decimals, ranges, fractions, units, '&'), B-245 (dialogue dashes, em dashes, ellipses, slashes), B-246 (e-mail and web addresses; PLAN §9.2 doesn't name them, noted), B-247 (text repair in TXT and PDF imports, each repair listed), B-248 (EPUB DRM refusal); B-030 now has "split here", merge, retitle and skip-with-a-reason (never drop); B-059 adds the ten place names, each checked by ear first; B-133 turns a burst over a word into a `noise` flag. B-238 gained the address fault that B-246 needs.

### C25 (minor, coverage): fixed
Holds. No requirement passed `prefix_context` (PLAN §10 item 7, line 1129; narration_quality.py:261-290, 1947-1950); A-042's band was never learned (PLAN §10 item 5, line 1109; §8, line 661); B-111 gave the "another voice or engine" UI to M1c, which had no row for it.
Changed: new req-m1a A-133 (gate v1 passes `prefix_context`: empty for a Booth line, the preceding line's spoken text from M1b) and A-134 (a voice's band is learned per engine from its own passed takes; N and the width are for the M1a spec and M1c's calibration, else the check is deferred to M2 explicitly); A-042's notes point to A-134. New req-m1c C-125 (Fixes: Review offers another voice or engine, never switching by itself); B-111's notes point to it.

### C26 (minor, coverage): fixed
Holds. A-008 kept the typed text as spoken text "in M1a", A-007 counts the limit on typed text, and port-text C3 and §8 item 8 left M1b's Booth open; port-text N2 records Chatterbox clipping a bare "1968".
Decided: from M1b the Booth uses the performance layer (PLAN §2 rule 4 and §15 M1b), rather than staying literal. Changed: new req-m1b B-249 (normaliser and global lexicon for Booth lines; the 350 limit and NQ's expected text on the spoken text; the spoken text shown beside the typed line); A-007's and A-008's notes point to it.

### C27 (minor, coverage): fixed
Holds. C-084 proposes the proof's floor "with the data behind it", but the labelled set is segments and no requirement provided masters; PLAN §15 M1c (1678) and §9.8 (948) calibrate the floor in M1.
Changed: new req-m1c C-126 (calibration includes a few clean masters you judge and deterministic copies with planted master-level faults; the floor is proposed from their measured match rates); C-084's notes point to it.

### C28 (minor, coverage): fixed
Holds. The M1-wide exit was restated in req-m1a (A-115–A-118), req-m1b (B-017) and req-m1c (C-112–C-117) beside req-cross X-001–X-008; QC-1 duplicated QX-2 and QC-5 duplicated QX-3.
Changed: req-cross owns the M1-wide exit. The slice rows keep their IDs as the slice's own part and point to the owning X rows ("M1a's part of req-cross X-004: …"): A-115–A-118, C-112–C-117, and B-017's notes. Each owner question is asked once: QC-1 and QC-5 stay in req-m1c (QX-2's "heteronym and prosody misses are reported, not gated" and QX-3's "why" were merged into them); QX-2 and QX-3 were removed from req-cross, whose X-026, X-193 and X-194 now point to QC-1 and QC-5, and whose key findings and counts say five questions.

### C29 (minor, coverage): fixed
Holds for the pairs named: B-014/X-091 ("or script"), B-015–B-016/X-094–X-096 (two summary lists, "away" against "overnight", persistence only in X-096; spec-c G8: no record defines a run), A-074/X-092, A-095/X-120, A-100/X-063, A-101/X-212, B-190–B-211 and C-064/X-105–X-107, and X-151–X-172 against the slice rows.
Rule used: the slice file that builds a feature owns it; req-cross keeps cross-cutting rules and points to the owner. Changed: req-m1b B-014 drops "or script"; B-016 now owns the overnight summary with one list (PLAN §4.4's four items plus quarantined lines and paused time), defines "run" and "away" (SPEC §10.9.4's unattended), and holds the persistence. In req-cross, X-091, X-092, X-094–X-096, X-063, X-212, X-105–X-107 are restated as cross-references to their owners; X-120 keeps only M1b's dependency on A-095; X-151–X-153, X-155, X-157–X-165, X-167, X-168 and X-170–X-172 keep PLAN §18's wording as a checklist, with "Cross-reference: owned by …" in their notes. Not changed: rows the finding didn't name (X-173–X-183) and lessons with no slice owner (X-154, X-156, X-166, X-169).

### K1 (major, accuracy): fixed
Holds. `complete_generate` folds `sec_per_char`, `rtf`, `bytes_per_s` and `vram_peak_mb` into `perf_stats` after every generate (engine/voxpop_engine/states.py:282-292), and the fixture holds 4 rows (engine/tests/fixtures/db/m0-exit.json:26). `get_perf` is called only by tests (engine/tests/test_states.py:365, test_takes.py:335); `wire_gpu` gets no `costs` (wiring.py:707-718); `load_s` and the RAM metrics are never written.
Changed: carry-list A7; spec-b rows 13 and 67 (row 67 now "Partly"); req-m1a A-079 `m0_code`; req-cross X-132 `m0_code` (same wording slip).

### K2 (major, accuracy): fixed
Holds. PLAN §15 M2 (line 1702) lists "the production lock and its canary (§9.5)"; SPEC §12.1 (6082) and §12.9.6 (7353) put `production_locks` and `lock_breaks` in M2's migration. Only the checkpoint is M1b's (PLAN line 1657).
Changed in spec-a: B12 (M1b records the checkpoint's approval, which locks nothing); G5 (now the checkpoint's approval and book renders, citing PLAN 1702 and SPEC 7353); K10 retagged "M2, not an M1 conflict"; the summary's gap list; and, for the same slip, B37 and G12 (the lock's error code is M2's) and K3 (in M1b the cast and project settings hold the recipe).

### K3 (major, accuracy): fixed
Holds. SPEC §12.7 item 4 (spec-v1-draft1.md:7287) circles "where §16's best-take rule says so"; §16 (8593–8848) has no such rule, and SPEC only stores `circled_by` (6322, 6753). Both behaviours in A-025 are M0's erratum (docs/build/spec-errata/pipeline-flow.md:27-31; code at scheduler.py:897-922).
Changed: req-m1a A-025 is now partial, cites SPEC §12.4.5 and §12.7, and its notes say the rule is missing from §16 and must be folded from the erratum or replaced by PLAN §10 item 2's ranking (lines 1086–1088).

### K4 (major, accuracy): fixed
Holds. §16.1 (8601–8613) judges "the stored take file"; §16 never mentions clips. §9.11 test 8 and §16.4 fix only the CPU judge's isolation.
Changed: req-m1a A-088 is now partial (adds SPEC §16.1); its notes list what is unspecified for clips (placement, work-item kind, priority, the fake path) and link spec-b G1 and spec-c G12 (an `nq_checks` row needs a take or a render, 6734–6735).

### K5 (major, accuracy): fixed
Holds. §6.12 (2781): `wait.min_s`/`max_s` are null with `source: "none"` until measured; §10.5.5 (5214): the host bounds before there are measurements. A-079 proposes the manifest's measured load time.
Changed: req-m1a A-078 and req-cross X-076 are now partial, with the conflict and A-079's option in their notes; the choice is left to the M1a spec or the owner (A-078 notes that A-079's option meets PLAN §4.3, line 222, without a guess).

### K6 (major, accuracy): fixed
Holds. §10.10.7 (5831–5832) against §18.6.5 (9686–9691); spec-b C4 already records it.
Changed: req-cross X-097 is now partial; its notes cite the conflict, keep PLAN §4.4 (lines 264–265) as the rule, and say workflow 3 must change §18.6.5. Its `m0_code` now cites ShowAlerts at VoxPop.cs:4802–4830 and the engine's raise-time `tray` field (evidence.py:1428). See C10 for the M1b side.

### K7 (major, accuracy): fixed
Holds. `DEFAULT_CAPABILITIES_DIR` is `<repo>/capabilities` (engine/voxpop_engine/registry.py:411), which doesn't exist, and a missing file reads as `{}` (registry.py:438-449), so the engine serves the provisional 120 s, 180 s and `not_run` (registry.py:420-421) instead of the measured 64 s, 137 s and `seed_reproducible` in engine/voxpop_engine/capabilities/chatterbox.json.
Changed: spec-a B5 says the measured manifest is never read, and that its probes (`effect: false` for `cfg_weight` and `exaggeration`) leave `seed` as the only offered parameter even once it is read.

### K8 (major, accuracy): fixed
Holds. SPEC §3.3 (1016-1023) fixes timeout and cancel for CPU helpers (SIGTERM, 10 s, abandon, the next sweep removes it as a lease-free orphan); §4.6 step 2 (1304-1306) fixes quit; §10.4.8's role table (5111-5115) has only Engine, Host and Server.
Changed: spec-b G4 rewritten ("The start-up sweep and timeouts for CPU helpers"): only a CPU-helper row in §10.4.8 and the per-job timeouts (spec-a G19) are missing. Row 38's "what M1 must add" now says the same.

### K9 (major, accuracy): fixed
Holds. worker_client.py:75 and :852 pass `--oom-score-adj 500`; protocol.py:2532 writes it at start-up step 7 (`write_oom_score_adj`, :1534); test_worker_client.py:316-318 asserts it. `choom_argv` (admission.py:865) has no caller and `raise_oom_score_adj` (admission.py:870) is an unused duplicate.
Changed: req-cross X-112 `m0_code`; the key-findings bullet in req-cross.md; req-m1b B-151 (the +500 sentence deleted); carry-list C4 (only the ffmpeg half stays open).

### K10 (major, accuracy): fixed
Holds. SPEC §10.9.4 (5600-5604): B3 trips on a device incident within the first 5 GPU commands after a restart, attended or not; only B2 needs the owner away.
Changed: req-m1a A-095 restated: attended, B1 or B3 can pause the lane; B2 only when away; the last-action recording is kept.

### K11 (minor, accuracy): fixed, with one correction to the finding
Holds: 661b16f ("VoxPop Development", 2026-12-22 15:43:58 UTC, 187 files) commits M0, including engine/tests/fixtures/db/m0-exit.db and engine/voxpop_engine/capabilities/chatterbox.json; ChapterStream's HEAD is 1f8bd78 (2026-12-22 15:41:56 UTC). Correction: besides stories.py, epub_export.py and ChaptersTab.tsx, `services/publication.py` also changed, and its cited `register_audio` moved from 2534 to 2546 (author_voice_sources.py changed too, with no line cited). No ChapterStream file cited in the four req files changed between the two commits (checked with `git diff --quiet 7144803 1f8bd78` for each of the 34 paths).
Changed: carry-list D1 marked done; req-cross X-032 (the commit step done, the review still open); baseline-engine §11.3 (the fixture is committed at 661b16f; the owner's open steps no longer include the commit); req-m1a.md and spec-c.md source notes; port-audio §0 (a "Since then" note: every citation holds at both commits) and RV9; port-text §0 re-pinned to 1f8bd78 (see K12). docs/STATUS.md:103 still lists "Commit VoxPop" as open; STATUS.md is outside this step's files (noted in X-032).

### K12 (minor, accuracy): fixed
Holds. At 7144803 the pronunciation routes span stories.py:4118-4148 (no-op rebuild 4129-4134); at 1f8bd78 4214-4244 (rebuild 4225-4230); the working tree read on 2026-12-22 had 4202-4232, which matches no commit (today's working tree has them at 4226, so it keeps moving).
Changed: port-text is re-pinned to 1f8bd78, because its other stories.py lines (import routes 1050-1124, 1069-1070, 1072-1074) and `build_epub` at 211 already equal 1f8bd78's, and the code at both commits is identical apart from the shift (checked with diff). L3 now cites 4214-4244 and 4225-4230; the §2 audit row and the "line numbers that moved" note cite 4225-4230; R1 cites publication.py 2546-2576; T11 and the §2 epub note say the changes were committed in 1f8bd78. §0 gives the 7144803 equivalents.

### K13 (minor, accuracy): fixed
Holds. The four files defined `full` differently; req-cross's "stated as a contract, even if tagged for a later milestone" let rows such as X-048 read full with nothing to build from.
Changed: one definition in all four .md headers ("fixes it well enough to build, leaving nothing for the M1 SPEC writer"). req-cross's 101 `full` rows were re-read against it; six were re-graded to partial, each with the gap named: X-048 (the preset is undefined, spec-a G1), X-029 (what an Engine room with no tested control shows), X-064 (no settings key, spec-a G11), X-084 (no run-level cancel route, spec-a G6), X-098 (which events notify, X-097; 'run' and 'overnight' undefined), X-105 (no backup or restore routes, spec-a G7). X-076 and X-097 had already moved (K5, K6). The m1a, m1b and m1c rows were not re-graded wholesale: their old definitions were already close to this bar, and the rows the critics found wrong are fixed individually.

### K14 (minor, accuracy): fixed
Holds. SPEC §18.7.2 (9764) states the rule and §18.12 (10257) tests "at most one visible primary button per screen".
Changed: req-m1c C-113 is now partial with SPEC §18.7.2 and §18.12, and restated as M1c's part of X-004 (see C28); its notes record "at most one" against "exactly one". req-m1a A-115 had the same slip (full on §18.7.2 alone) and is now partial too.

### K15 (minor, accuracy): fixed
Holds. spec-v1-draft1.md:4609 (§9.12's exit checks: "the milestone's port-ledger rows closed") and 8356 (§15.2).
Changed: spec-a G2 says the frozen copy mentions the ledger twice; the gap (no ledger exists) is kept.

### K16 (minor, accuracy): fixed
Holds. The setting sentence is at spec-v1-draft1.md:8698-8700 (values `cpu_int8`, `gpu_fp16`); §6.7 at 2596 gives `cpu` or `gpu`, default `cpu`, and settings.py:118 follows §6.7. So it is a conflict inside SPEC.
Changed: spec-c K1 (cites 8698-8700 against 2596, notes §16.8's table uses §16.4's names; default "align §16.4 and §16.8 with §6.7"); carry-list D8 (it cited "SPEC §12" for `cpu`/`gpu`; now SPEC §6.7, 2596, against §16.4, 8698-8700).

### K17 (minor, accuracy): fixed
Holds. PLAN line 1702 and SPEC 7353 agree the lock is M2's, so there is no PLAN–SPEC clash.
Changed: spec-c K5 restated "(no clash)": the only open point is where M1b stores the checkpoint's approval (G9); the default is kept.

### K18 (minor, accuracy): fixed
Holds. VoxPop.cs:2520-2544 is `EngineStatus.Parse`; `ShowAlerts` is at 4802-4830 and shows each new alert as a balloon only while `UiClients` is 0, except `gpu_wedged` (`AlertItem.AlwaysShow`, 2495-2498).
Changed: spec-a A40 and B29 cite 4802-4830 and say what the launcher really shows.

### K19 (minor, accuracy): fixed
Holds. engine/voxpop_engine/envs.py:229 lists `[{"key": "default", "label": "Built-in voice"}]` in fake mode, else `[]`; the flow accepts only `{"preset": "default"}` (scheduler.py:766-768).
Changed: spec-a B41 and K5 say `presets` is `[]` in real mode only; K5 keeps its point (real mode offers no preset the flow accepts) and links QA-6.

### K20 (minor, accuracy): fixed
Holds. SPEC §12.6.1 row 8 (7209) and §12.4.7 (7016): unresolved means open or fixed; states.py:28 counts ('open', 'fixed').
Changed: req-m1a A-022 now says "no flag on it is unresolved (open, or fixed but not yet heard in context)", with the code and SPEC lines in its `m0_code` and notes. No other requirement had the same slip.

### K21 (minor, accuracy): fixed
Holds. setup/envs/nq/requirements.in:1 says "torch is forbidden here in M0"; SPEC §14.1's nq row (7886) says "none in M0", and rule 2 (7896-7897) keeps torch out of nq "in M0".
Changed: spec-b row 4 and C13 say nq excludes torch in M0 and that adding it is an M2 decision.

### K22 (minor, accuracy): fixed
Holds. scheduler.py:718 is `runners = {"cpu": self.run_check} if …`; spec-v1-draft1.md:7819 is "Settings → Storage shows the steps" (7817 is the Estimates paragraph).
Changed: spec-a A14 and B25 cite scheduler.py:718; G7 cites 7819. (G12's and G18's 7817 are right: that paragraph is where the estimate and the `disk_low` refusal are.)

### K23 (minor, accuracy): fixed
Holds. docs/STATUS.md:78 is the large-v3 row (0.140 GPU, 0.912 CPU); 79 is large-v3-turbo.
Changed: req-m1a A-065's notes cite docs/STATUS.md:78.

## Gaps not closed

**1. Owner decisions now waiting, each with its default.** The requirements are written to the defaults until you answer.
- req-m1a: QA-7 (port or fix the pitch bar's unit bug; default fix), QA-8 (a host that fails to start isn't a device incident; default yes), QA-9 (an encode gain alone never makes a take Listen, and no limiter; default yes), QA-10 (a guided-phrase reading list in M1a; default no).
- req-m1b: QB-10 (the moderate and contextual pause tiers ported but off), QB-11 (no private manuscripts as fixtures), QB-12 (British number readings), QB-13 (the 12-hour reading of 24-hour times), QB-14 (front matter skipped as one item), QB-15 (a superseded working master isn't a master in PLAN §5.3's sense, recorded as a PLAN erratum).

**2. SPEC changes the fixes rely on.** This step can't make them: the frozen copy is fixed, and `docs/SPEC.md` belongs to workflow 2. They are for workflow 3, which writes M1's SPEC sections.
- §16: a best-take rule (K3); gate v1's post-cut gap rule (C4) and the Listen verdict for invented audio and truncated endings (C1). §9.5.3: the `gap` row's wording and the new fakes (`invent`; the Roman-numeral, acronym, clock and address forms) (C1, C5, C16).
- §6.12 against §10.5.5 for waits with no measurement (K5); §6.7 against §16.4 and §16.8 for the `nq_placement` values (K16, C9).
- §18.6.5 against §10.10.7 for Chrome notifications (K6, C10).
- §9.4's composed sidecars, replaced by the master's own sidecar, and §9.5.1's tokens in manuscripts (C8).
- §10.4.1's bound for a whole-master proof on a GPU host (C9); §10.4.8's missing CPU-helper row, and the ffmpeg timeouts (K8, spec-a G19).
- §10.8.4 (an unmatched compute context counts as unknown) and §10.8.5 (a RoboStock row) (C13); §10.9.1 and §8.12.3 (start-up failures) (C12); §10.10.5 (a start with no stored version record) (C17).
- §17.4: an invented-audio plant for calibration (C1). §13.9.1 against PLAN §5.3 on superseded masters (C22, after QB-15). §2.2: rows for any LyreBird export or QC code M1 copies (C20, X-220).

**3. Checked only as far as the findings reached.**
- K13: the `full` rows of req-m1a, req-m1b and req-m1c were not re-graded one by one. Their old definitions were already close to the one now in all four files, and the rows the critics named were fixed.
- C29: only the named duplicates were made cross-references. Others remain, for example req-cross X-173–X-183 against req-m1b's mastering rows, and X-193 and X-194 against req-m1c C-053 and C-075–C-076.
- C20: the verdicts for `routers/soundbooth.py` and `routers/batch_producer.py` are proposals in req-cross X-141, X-142 and X-144, based on their route and function lists. Neither port ledger has a row analysing them, so the ledgers' owners should confirm them.
- The new requirements' PLAN and SPEC citations were read in the sources, and their M0-code claims were checked by reading the code. Nothing was run.

**4. Outside this step's files** (for whoever owns them).
- `docs/STATUS.md:103` still lists "Commit VoxPop" as open, although `661b16f` did it (K11).
- `docs/build/followups-open.md:48` says the NQ worker's `raise_oom_score_adj(500)` is never called. That is literally true, but the worker already writes +500 at start-up through `protocol.py:2532`; the wording misled three inputs (K9).
- PLAN §5.4 (line 362) still records driver 610.62, and SPEC §10.10.5's notice uses 610.62 as its example "from" value; the machine has run 617.68 since GPU window 1 (C17).
