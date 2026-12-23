export const meta = {
  name: 'voxpop-spec-v2',
  description: "Write M1's part of SPEC (v2 draft 1) on top of v1.1: ten authors from the INDEX brief, the registry's listings, integration by section, six independent reviews, grouped fixes, the owner's summary",
  phases: [
    { title: 'Author', detail: 'ten authors: new sections §21–§34 and amendment blocks for §0–§20' },
    { title: 'Registry', detail: "A10's second pass: every shared listing, checked against its defining section" },
    { title: 'Integrate', detail: 'split v1.1, apply the blocks section by section, join v2' },
    { title: 'Review', detail: "six lenses: traceability, consistency, M1a, M1b, M1c, the owner's experience" },
    { title: 'Fix', detail: "fixers by section group, then cross-section changes, the final join and the owner's summary" },
  ],
}

// Drafted 2026-12-23 ~01:50 and launched ~02:00 while the fold (workflow 2) was still finishing its last waves.
// The authors read v1.1 from spec-work/ until the fold has assembled docs/SPEC.md. The Integrate phase's first step
// waits (checking every 10 minutes, up to 6 hours) until errata/FOLD-SUMMARY.md and spec-work/STALE.txt exist and
// docs/SPEC.md (v1.1) differs from spec-v1-draft1.md, and stops the run if that never happens.

const R = 'c:/repos/VoxPop'
const MP = R + '/docs/build/m1-planning'
const IN = MP + '/inputs'
const V2 = MP + '/spec-v2'
const NEW = V2 + '/new'
const AMEND = V2 + '/amend'
const COV = V2 + '/coverage'
const WORK = V2 + '/work'

const CONTEXT = `VoxPop is a standalone, single-user desktop TTS studio ("a LyreBird for TTS") on its owner's Windows 11 + WSL2 Ubuntu machine with an RTX 5090, in c:/repos/VoxPop. Its primary jobs are professional audiobooks and testing TTS models. Milestone 0 (M0) is complete. This workflow writes Milestone 1's part of the technical contract: SPEC v2 draft 1. Today is 2026-12-23.

What you have:
- SPEC v1.1 (§0–§20) is the contract M0 was built against, with M0's build errata folded in by workflow 2 (its record: ${MP}/errata/, and FOLD-SUMMARY.md once it has finished). The fold may still be finishing while you work. Until ${MP}/spec-work/STALE.txt exists, v1.1 lives in the section files ${MP}/spec-work/pre.md and 00.md to 20.md (00.md is §0, 12.md is §12, and so on; read them with Read or grep), and docs/SPEC.md is still the older draft, so don't use spec_excerpt.py on it yet. Once STALE.txt exists, docs/SPEC.md is v1.1: read it section by section with python docs/build/spec_excerpt.py 12.4 13.6 (run in ${R}; --list prints the outline). §0–§3, §14, §17, §19 and §20 are folded last, so re-read a passage there just before you anchor a block on it. docs/SPEC.md is edited only from the Integrate phase on; v1.1 is then kept as ${V2}/spec-v1.1.md.
- ${IN}/INDEX.md is your brief. It holds what M1 is; the 39 owner questions and their defaults (§2); the SPEC map for v2: the new sections §21–§34, M1's changes to existing sections, and the shared names, each with its one definer (§3); the ten authors and their boundaries (§3.5); the cross-slice decisions D1–D14 (§4); the order (§5); risks (§6); and the M0 carry-overs (§7). Read all of INDEX.md before writing. Its SPEC citations are to the frozen v1 draft (${MP}/spec-v1-draft1.md): re-anchor them on v1.1 as you go.
- ${IN}/ also holds the inputs INDEX points to: req-m1a.md, req-m1b.md, req-m1c.md and req-cross.md (729 requirements with ids, each owned by one section), spec-a.md, spec-b.md and spec-c.md (what SPEC v1 already fixes for M1), port-text.md and port-audio.md (the ChapterStream sources to port, with file:line), baseline-engine.md and baseline-ui.md (M0's code as built, its seams and debts), carry-list.md (open M0 follow-ups) and gaps.md.
- docs/PLAN.md (v0.3) is the product plan. Where PLAN and SPEC disagree about what the product does, PLAN wins.
- The code: engine/voxpop_engine/, ui/src/, launcher/VoxPop.cs. ChapterStream (c:/repos/ChapterStream) and LyreBird (c:/repos/MusicPrompter) are read-only sources.

Owner questions (INDEX §2): the owner is away and has said to make sensible decisions that can be fixed later. Write every question to INDEX §2's default and mark it where the rule is stated: "*Default adopted (QB-2), owner to review:* <the rule in one line>". One exception, QB-15: its default contradicts PLAN §5.3 and PLAN wins, so write the purge rule as PLAN says (no master file is ever purged automatically, superseded working masters included) and mark it "*PLAN §5.3 followed (QB-15), owner to decide:* recommended instead: delete a superseded working master's file 1 h after a newer master replaces it".

How the spec is written (as v1, SPEC §0–§1):
- Exact names, formats, message and body shapes, states, limits, error codes and cases; tables and code blocks where clearest; every rule testable, and each section says which test tier checks what (SPEC §9.7). Plain British English. Cite (PLAN §n), SPEC §n.m and file:line. Where a section spans slices, tag rules with their slice, e.g. "(M1b)".
- "*Decided here:* <choice>. <reason in one line>" for every choice the plan leaves open (§20 indexes them).
- Nothing is defined twice: use INDEX §3.4's names exactly, and cite another section's contract (§n.m) rather than restating it. A shared name you need that §3.4 doesn't fix goes in your section's last sub-section, "Open for review"; the review step settles it.
- Every requirement you own is met in your text, or deferred with its reason in your coverage file.

Rules: write only the files named for you. Never edit docs/SPEC.md (until a step below names it), docs/PLAN.md, the inputs, the code, another author's files, ChapterStream, LyreBird or anything in WSL. Never start VoxPop, an engine, a model, ComfyUI or a GPU process. No paid calls; no git commits; never run wsl --shutdown. Save as you go, part by part. If one of your files already exists, it is your own earlier work from a run that was cut off: read it and continue from there.`

const AUTHOR_OUT = (k) => `Your files:
1. New sections: ${NEW}/NN.md for each new section you write. Each starts with exactly one heading "## NN. Title" (INDEX §3.2's title), then sub-sections "### NN.m Title" (and "#### NN.m.k"), and ends, if needed, with "### NN.<last> Open for review".
2. Changes to existing sections (§0–§20 of v1.1): ${AMEND}/${k}.md, one block per change:
   ### §6.9 <short title> (<requirement ids>)
   Where: <the sub-section, and a short quote of the v1.1 text to anchor on>; one of: insert after it, replace it, or add at the end of §n.m
   Text:
   <the final spec text, exactly as it should read>
   The integrators apply your blocks; never edit docs/SPEC.md yourself.
3. Coverage: ${COV}/${k}.json = {"author": "${k}", "met": [{"id": "A-001", "where": "§23.2"}], "deferred": [{"id": "...", "why": "..."}]}, one entry for each requirement INDEX §3.2 and §3.3 give you. Validate it: python -c "import json; json.load(open(r'${COV}/${k}.json', encoding='utf-8'))".`

const AUTHORS = [
  { k: 'A1', job: `You are A1, the Booth and Voices (M1a). Write §21 Voices and §23 The Booth (INDEX §3.2's rows: their requirements, port rows and M0 seams), plus these changes to existing sections (INDEX §3.3): §0 rule 13 (the default delivery preset is §23's booth-line with §27's chain, D10); §4.13 (the desktop shortcut returns to real mode at M1a's exit); §6.9 (voice: {voice_id}; when passed through); §6.10's /preview; §6.12's Estimate shape and the M1a types; §9's fixture sidecars for uploaded test clips; §9.10's M1a slice test; §15.6 (the composite reference and its derivation version); §15.8 (the measured manifest served). You define what INDEX §3.4 gives A1: the voices, lines-and-takes, estimates (shape and M1a types) and exports routes; the voice and export events and the voices topic; the Booth room, the Voices room, New voice and the Engine room's content. Not yours: gate v1 and the best-take rule (A2); the primitives (A3); the chip rows and GPU rules (A5); the chain module that booth-line configures, and the recovery of asset and export intents (A6).` },
  { k: 'A2', job: `You are A2, NQ gate v1 (M1a; used by M1b and M1c). Write §22 NQ gate v1 (INDEX §3.2's row), plus: §8's vad and pitch commands (§8.5–§8.7, §8.11.2, §8.16: ready.tasks, ModelInfo for a model with no weights of its own, their limits; progress lists command names); §9.3–§9.5's NQ fakes and faults (the fake pitch.track and VAD from the sidecar; asr_digits, asr_us_spelling, invent and the written-form faults; the gap row's post-cut wording); §14.1's nq note (librosa's pYIN and faster-whisper's bundled VAD: no new package); §15.10 rule 5 under gate v1; §16.5 (points to §22). You own D8 (how NQ results attach to takes), the nq_thresholds record's shape (A7's proof floor uses it too) and GET /api/v1/nq-checks/{check_id}. Port from ChapterStream as port-audio.md says (narration_quality.py's alignment and scoring, the 14 variant passes, the derailment check, narration_pitch.py), fixing the bugs it lists. Not yours: the flag vocabulary (A8); the normaliser's spoken forms (A4; you write the comparison's variants, A4 the golden cross-test); calibration and new threshold versions (A9).` },
  { k: 'A3', job: `You are A3, Projects, the rail and the studio shell (M1b; the shell from M1a). Write §24 Projects, import, the manuscript, Cast and search (INDEX §3.2), and M1's changes to §18 Studio shell (INDEX §3.3's §18 row and §3.4.6): every new primitive defined once in §18.7; room tabs, routing and sub-routes; one key handler with scopes; keyboard help; topics per screen; the drawer mounted with openSettings(section) and its sections table; the first-run checklist; the Continue card's frame; one words table; reduced motion; the styling convention; gallery sections and the shooter's room scripts; the "exactly one primary button" check; §18.6.5 pointing to §10.10.7. Plus: §0 rule 1's one exception (a tools/ script that calls the owner's ComfyUI on 127.0.0.1:8188 to make a picture; never the engine, a host or a test); §2.5 and §14.1's control packages (pypdf, python-docx with lxml, striprtf) and their notices; §6.8's install (the checklist shows each engine's health, size and setup command; no Install button before M4a); §9.5's manuscript fault tokens lifted out at import; §9.6.6's crash point for the import confirm. You define the projects and project:<id> topics, the project and chapter events (ProjectView, ChapterView; A5, A6, A7 and A8 publish through them), the imports, projects-and-chapters, cast, search and first-run routes, the first_run property, and the settings default_narrator_engine and reduce_motion. Not yours: each screen's content (its feature's author); segmentation (A4: you write which blocks changed and how old lines match new ones, A4 the segmenter as a function of a block's text); the chip rows (A5).` },
  { k: 'A4', job: `You are A4, the performance layer (M1b). Write §25 The performance layer (INDEX §3.2): the normaliser (rule order, its version, British readings, Roman numerals before acronyms, addresses); the spoken-to-manuscript word map (D12); NQ equivalence for every rule and the golden cross-test; the lexicon (scopes, regex, seeds, re-derivation, previews); segmentation (packing on spoken length, clause splits, boundaries, quotes); Booth lines through the layer from M1b; and the line editor that the Script step and Review's E key open, with the lexicon and line-edit routes and the lexicon event (INDEX §3.4). Port from ChapterStream and TrashFire as port-text.md says. Not yours: import and revisions (A3); NQ's variants (A2); Review's key handling (A8).` },
  { k: 'A5', job: `You are A5, the render queue, unattended work and GPU safety (M1b; GPU changes from M1a). Write §26 The render queue (INDEX §3.2) and M1's changes to §10 GPU safety (INDEX §3.3's §10 row and the §10 requirement rows in its second table), plus: §4.9 (the launcher shows a balloon for exactly the alerts whose tray field is true); §7.4 (the in-memory volume path for chapter runs; chapter takes never reach booth streams); §7.7 (run_finished and overnight, stored; one OS notification per alert); §8.12.3 ("no kernel image is available" is a host start-up failure, not cuda_fatal; QA-8); §9.10–§9.11's M1b tests (the M1b chapter on fakes; M0's fault tests with a chapter run in flight); §9.6.6's crash point for a run; §15.7 (the retry sampling band); §18.8's chip rows, fed. You own D3 (attempts, seeds, the retry ladder), D5 (the queue's model) and D6 (the checkpoint's span and record); the runs, queue and checkpoint routes; the run event and chapter.progress; the run_finished and overnight alerts; the GPU decision routes and GPU notice codes; the settings vram_headroom_mb, ram_headroom_mb and the residency setting; the meaning of gpu.idle_baseline, gpu.wedged_at and gpu.versions; gpu_guard_decisions' new shape (question 39); the overnight_summary property. Not yours: when a chapter is mastered (A6); proof windows (A7); storage (A6); the notification UI's mechanics (A3).` },
  { k: 'A6', job: `You are A6, assembly, mastering and storage safety (M1b). Write §27 Assembly and mastering (INDEX §3.2) and M1's changes to §13 Storage (INDEX §3.3's §13 row and the §13 requirement rows in its second table): superseded masters under the QB-15 rule above, sidecars, the placeholder claim, recovery of asset, export, render and mirror intents, mirroring through an io runner, reconcile, the maintenance loop and the backups with their routes, the purge and log retention, disk levels during a run, Settings › Backups and › Storage. Plus: §3.3 with §10.4.8 (a CPU-helper role in the start-up sweep; per-job timeouts for ffmpeg); §4.5's reconcile after recovery and the 6-hourly maintenance loop; §6.10's master audio; §9.6.6's crash points for master and mirror. You write the one chain module (D10) that §23's booth-line preset configures, the masters-and-sound and storage routes, render.done, the storage notice codes, and the writers of last_reconcile, last_purge and restored_from. Not yours: the booth-line preset's steps (A1); the queue's lanes and slots (A5); the proof and chapter files (A7); the frozen copy's transaction (A7).` },
  { k: 'A7', job: `You are A7, proof, delivery and approval (M1b, M1c). Write §28 Chapter proof, the timing map, chapter files and pre-delivery QA, and §30 Approval and frozen masters (INDEX §3.2), plus: §9.4's master sidecar (written after mastering in fake mode, replacing §9.4's composed sidecars); §10.4.1's bound for a proof; §16.3's proof judge input; §9.6.6's crash point for approval. You define the proof, timing-map, chapter-files, approve and reopen routes. Not yours: the flag vocabulary and coverage rules (A8); the proof's floor once calibrated (A9 writes new versions); storage of the frozen file (A6's §13 rules).` },
  { k: 'A8', job: `You are A8, Review (M1c). Write §29 Review (INDEX §3.2), including the flags model and its vocabularies and the flag states (§12.6.5 will point here); the listen log and coverage; the master player and text following the audio; the strips; the "why?" panel (reading A2's nq-checks route); the QC sheet; the triage keys; fixes, re-take with neighbours and listen again; patching through a new master; flags carried across masters; another voice or engine offered; the flag, listening and QC-sheet routes and the flag event; and §9.10's M1c keyboard e2e. Not yours: approval (A7); the line editor (A4); the Sound panel (A6); the "why?" panel's data (A2).` },
  { k: 'A9', job: `You are A9, calibration, placement, GPU windows and M1's acceptance (M1c, M1). Write §31 NQ calibration and placement and §33 M1's acceptance, GPU windows and the owner's time (INDEX §3.2), plus: §16.4, §16.8 and §16.9's pointers to §31; nq_placement's values (question 38); §17's M1 window-plan entries and §17.4's invented-audio plant. You define the calibration routes and what its records mean. Not yours: gate v1 itself (A2); the queue's checks and switching code paths (A5 writes the lane rules your switch triggers).` },
  { k: 'A10', job: `You are A10, the registry, pass 1 of 2 (all slices). Write §32 The port ledger and §34 Rules for every M1 unit, long jobs, and slice exits (INDEX §3.2; you own D7's engine-job mechanism with its routes and the job and job.progress events), and these changes to existing sections: §12 (INDEX §3.3's §12 row and §3.4.3: migrations 2 (M1b) and 3 (M1c) as SQL, D13; §12.1 what M1 builds; §12.3 rule 8; §12.6.1's state rule with D4's staleness; §12.6.5's pointer to §29; §12.7's transaction list, one line per owner; §12.8's registry rules, with an unknown key logged once; §12.9.6; §12.10.2 the fixtures); §1.1.5 and §1.2.2 (D1's names and D2's ids); §1.6 (API 1.1, 1.2 and 1.3 by slice; the app 0.1.x; db.APP_VERSION from config.VERSION); §2.2 (copying from ChapterStream: the pinned source commit, the origin record in §32, the hygiene test's exceptions; the LyreBird rows for export.py); §4.5's step order (the stored library read before the database opens; the Booth exists from start). The migration SQL must keep schema_v1 untouched and follow what test_db_schema.py and test_db_upgrade.py check (baseline-engine §4 and §9.2). Your second pass comes later, after the other nine have drafted: then you write every shared listing.` },
]

const AUTHOR_SCHEMA = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    sections: { type: 'array', items: { type: 'string' } },
    amendment_blocks: { type: 'number' },
    met: { type: 'number' },
    deferred: { type: 'number' },
    decisions: { type: 'array', items: { type: 'object', properties: { section: { type: 'string' }, decision: { type: 'string' }, why: { type: 'string' } }, required: ['section', 'decision', 'why'] } },
    open_for_review: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'sections', 'amendment_blocks', 'met', 'deferred', 'decisions', 'open_for_review'],
}

phase('Author')
const authored = await parallel(AUTHORS.map((a) => () =>
  agent(`${CONTEXT}\n\n${a.job}\n\n${AUTHOR_OUT(a.k)}`, { label: `author:${a.k}`, phase: 'Author', schema: AUTHOR_SCHEMA, agentType: 'general-purpose' })
    .then((out) => ({ k: a.k, out }))))
const authorsOk = authored.filter((x) => x && x.out)
const authorsMissing = AUTHORS.map((a) => a.k).filter((k) => !authorsOk.find((x) => x.k === k))
log(`authors done: ${authorsOk.length} of ${AUTHORS.length}${authorsMissing.length ? '; missing ' + authorsMissing.join(', ') : ''}`)
// Added 2026-12-23 14:15: each hand-off waits until every agent before it has finished, so a cut-off never lets a
// later step run on incomplete work. Resume the run to finish the missing agents.
if (authorsMissing.length) {
  log(`stopping before the registry: authors ${authorsMissing.join(', ')} have not finished`)
  return { stopped_at: 'after authors', authorsMissing, authors: authorsOk.map((x) => ({ k: x.k, summary: x.out.summary })) }
}

phase('Registry')
const registry = await agent(`${CONTEXT}

You are A10, the registry, pass 2 of 2. The feature authors have drafted ${NEW}/21.md to 34.md and their blocks in ${AMEND}/A1.md to A9.md; your pass 1 is in ${NEW}/32.md, ${NEW}/34.md and ${AMEND}/A10.md. ${authorsMissing.length ? 'These authors returned no result, so their parts may be missing or incomplete: ' + authorsMissing.join(', ') + '. List what is missing in registry-issues.md. ' : ''}
Now write the shared listings, one row per item, each pointing at its defining section and restating nothing (INDEX §3.1 rule 2), as amendment blocks in ${AMEND}/A10-listings.md (same block format as the authors'): §6.1 change-log rows (API 1.1, 1.2, 1.3); §6.3 error codes; §6.4 the route index (§6.14 keeps only M2+ families); §6.7 settings, properties and StateView's new fields; §6.16 views; §7.2 topics and §7.3 the event catalogue; §9.5.3 the fault catalogue; §9.6.6 crash points; §12.6.2 work-item kinds, reasons and wait reasons; §19 module rows for every M1 module; and §20: an index of every "*Decided here*", "*Default adopted*" and "*PLAN … followed*" marker in the new sections and blocks, plus every owner question (INDEX §2) with where it is written.
Check each row against its defining section. Where a section uses a name differently from INDEX §3.4, or two sections define the same thing, or an "Open for review" item needs a shared name: settle it when INDEX's definer rule decides it, otherwise record it in ${V2}/registry-issues.md for the reviewers. Add to your migration blocks in ${AMEND}/A10.md any table or column the feature sections need that they don't have yet. Finally run python ${MP}/coverage_check.py (in ${R}) and give its first line in your summary.`,
  { label: 'registry:A10', phase: 'Registry', schema: {
    type: 'object',
    properties: { summary: { type: 'string' }, listing_blocks: { type: 'number' }, issues_open: { type: 'number' }, coverage: { type: 'string' } },
    required: ['summary', 'listing_blocks', 'issues_open', 'coverage'],
  }, agentType: 'general-purpose' })

if (!registry) {
  log('stopping before the integration: the registry pass has not finished')
  return { stopped_at: 'after registry', authors: authorsOk.map((x) => ({ k: x.k, summary: x.out.summary })) }
}

phase('Integrate')
const prep = await agent(`${CONTEXT}

Your job: prepare the integration of SPEC v2. Steps:
1. Wait for the fold (workflow 2) to finish. It has finished when ${MP}/errata/FOLD-SUMMARY.md and ${MP}/spec-work/STALE.txt both exist and docs/SPEC.md differs from ${MP}/spec-v1-draft1.md (check with cmp or Python). Check now. If it hasn't finished, wait and check again every 10 minutes (one command each time: sleep 590, then the check), for up to 6 hours, touching no file meanwhile. If it still hasn't finished after 6 hours, stop: change nothing, and return ok=false with the reason.
2. Copy docs/SPEC.md to ${V2}/spec-v1.1.md, unless that file already exists.
3. If ${WORK}/00.md does not exist yet, run (in ${R}): python ${MP}/spec_parts.py split docs/SPEC.md ${WORK}. If it already exists, a run that was cut off already split it: don't split again.
4. For each NN from 21 to 34: if ${WORK}/NN.md doesn't exist, copy ${NEW}/NN.md there. If ${NEW}/NN.md is missing, write ${WORK}/NN.md as a placeholder ("## NN. <INDEX §3.2's title>" and one line: "Not written: its author's run returned nothing; see ${V2}/registry-issues.md."). Check each file opens with its one "## NN. " heading.
5. Run python ${MP}/spec_parts.py join ${WORK} ${V2}/check-join.md --check and report its output (it must say sections 0..34).
Edit nothing else.`,
  { label: 'integrate:prep', phase: 'Integrate', schema: {
    type: 'object',
    properties: { ok: { type: 'boolean' }, reason: { type: 'string' }, placeholders: { type: 'array', items: { type: 'string' } }, join_check: { type: 'string' } },
    required: ['ok', 'reason', 'placeholders', 'join_check'],
  }, agentType: 'general-purpose' })

if (!prep || !prep.ok) {
  log(`integration not started: ${prep ? prep.reason : 'the prep step returned nothing'}`)
  return { stopped_at: 'integrate:prep', prep, authors: authorsOk.map((x) => ({ k: x.k, summary: x.out.summary })), authorsMissing, registry }
}

const GROUPS = [
  { k: 'g0-5', secs: [0, 1, 2, 3, 4, 5], pre: true },
  { k: 'g6-7', secs: [6, 7] },
  { k: 'g8-9', secs: [8, 9] },
  { k: 'g10-11', secs: [10, 11] },
  { k: 'g12', secs: [12] },
  { k: 'g13-17', secs: [13, 14, 15, 16, 17] },
  { k: 'g18-20', secs: [18, 19, 20] },
]
const files = (g) => [...(g.pre ? [`${WORK}/pre.md`] : []), ...g.secs.map((n) => `${WORK}/${String(n).padStart(2, '0')}.md`)]
const integrated = await parallel(GROUPS.map((g) => () =>
  agent(`${CONTEXT}

Your job: write M1's changes into SPEC ${g.secs.map((n) => '§' + n).join(', ')}${g.pre ? ' and the opening (pre.md)' : ''} by applying the authors' amendment blocks to ${files(g).join(', ')}. The blocks are in ${AMEND}/ (A1.md to A10.md and A10-listings.md); take every block whose heading names one of your sections, and read ${V2}/registry-issues.md. For each block, find its anchor and insert, replace or append its text as the block says. Where several blocks touch the same place, merge them so every author's content holds and nothing is said twice; where they conflict, the definer INDEX §3.3 and §3.4 name wins, and you record the conflict. Keep numbering, style and cross-references consistent (renumber a sub-section only if you must, then fix every reference to it in your files).${g.pre ? ` Also update pre.md: the version line becomes "v2 draft 1 · 2026-12-23 · M1 added (§21–§34) and M1's changes written into §0–§20, for the owner's review. v1.1 (M0 as built) is kept as docs/build/m1-planning/spec-v2/spec-v1.1.md", and add the contents rows for §21–§34 (titles from ${WORK}/21.md to 34.md).` : ''}
Write your ledger ${V2}/integrate-${g.k}.md as you go: block | applied, merged or rejected | where | note. Edit only your files.`,
    { label: `integrate:${g.k}`, phase: 'Integrate', schema: {
      type: 'object',
      properties: { summary: { type: 'string' }, applied: { type: 'number' }, merged: { type: 'number' }, rejected: { type: 'array', items: { type: 'object', properties: { block: { type: 'string' }, why: { type: 'string' } }, required: ['block', 'why'] } } },
      required: ['summary', 'applied', 'merged', 'rejected'],
    }, agentType: 'general-purpose' }).then((out) => ({ k: g.k, out }))))
log(`integrated ${integrated.filter((x) => x && x.out).length} of ${GROUPS.length} section groups`)
const notIntegrated = GROUPS.map((g) => g.k).filter((k) => !integrated.find((x) => x && x.out && x.k === k))
if (!registry || notIntegrated.length) {
  log(`stopping before the join: ${!registry ? 'the registry pass and ' : ''}groups ${notIntegrated.join(', ') || 'none'} not finished`)
  return { stopped_at: 'before join', registry: !!registry, notIntegrated }
}

const JOIN_SCHEMA = {
  type: 'object',
  properties: { summary: { type: 'string' }, lines: { type: 'number' }, coverage: { type: 'string' }, open_for_review: { type: 'number' }, decided_here: { type: 'number' }, defaults_adopted: { type: 'number' }, problems: { type: 'array', items: { type: 'string' } } },
  required: ['summary', 'lines', 'coverage', 'open_for_review', 'decided_here', 'defaults_adopted', 'problems'],
}
const joined = await agent(`${CONTEXT}

Your job: join SPEC v2 and check it. In ${R}, run python ${MP}/spec_parts.py join ${WORK} docs/SPEC.md --check, then the same without --check (docs/SPEC.md becomes v2 draft 1; v1.1 is kept in ${V2}/spec-v1.1.md). Then: python docs/build/spec_excerpt.py --list must list §0–§34 in order; run python ${MP}/coverage_check.py. Count the "Open for review" sub-sections and the "*Decided here", "*Default adopted" and "owner to decide" markers. Report the line count, the coverage line, the counts and any problem. Edit nothing else.`,
  { label: 'integrate:join', phase: 'Integrate', schema: JOIN_SCHEMA, agentType: 'general-purpose' })
// Added 2026-12-23 20:20: the reviews must read v2, so stop here if the join did not finish or did not produce it
// (v1.1 has 15,557 lines; v2 has about 28,500 before the amendments).
if (!joined || !(joined.lines > 20000)) {
  log(`stopping before the reviews: ${!joined ? 'the join has not finished' : 'the join reported ' + joined.lines + ' lines, so docs/SPEC.md may not be v2'}`)
  return { stopped_at: 'after join', joined }
}

phase('Review')
const FINDINGS = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    findings: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, section: { type: 'string' }, severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, issue: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['id', 'section', 'severity', 'issue', 'evidence', 'fix'] } },
  },
  required: ['summary', 'findings'],
}
const LENSES = [
  { k: 'trace', prompt: `LENS: traceability and PLAN fidelity. ${V2}/coverage-report.md lists every requirement's claim. Check claims against the text: at least 120 "met" requirements across the four req files (all done_when rows, and the rules behind INDEX §2's five blocking questions), and every "deferred" one's reason (PLAN wins, an owner question, a later milestone). Check that no rule contradicts PLAN v0.3, and that every owner question is written to INDEX §2's default and marked (QB-15 follows PLAN §5.3).` },
  { k: 'consistency', prompt: `LENS: one consistent contract. Every route, event, topic, view, setting, property, error code, fault, crash point, table, column, work-item kind and reason named in INDEX §3.4 is defined once, in its definer's section, and listed once in its listing (§6.3, §6.4, §6.7, §6.16, §7.2, §7.3, §9.5.3, §9.6.6, §12.6.2, §19, §20). Names match everywhere; cross-references point at the right place; no two sections contradict each other; §12's migration SQL has every table and column the feature sections use; ${V2}/registry-issues.md's items are settled; every "Open for review" item has an answer or a reason it needs the owner.` },
  { k: 'build-m1a', prompt: `LENS: the engineer who builds M1a next, from SPEC alone. Read §21, §22, §23, §18's M1 changes, §10's changes and the §6, §7, §8, §9, §15 and §16 changes M1a needs, then the M0 code they extend (INDEX §3.2's seams). Report every place you could not build or test without guessing: undefined formats, missing states or error cases, fields used but never defined, contracts that contradict M0's code without saying the code changes, steps that would break a ground rule (§0), anything untestable. Check that the M0 carry-overs INDEX §7 places before or inside M1a are specified.` },
  { k: 'build-m1b', prompt: `LENS: the engineer who builds M1b, from SPEC alone. Read §24–§28, §13's changes, §12's migration 2, §26 with §10's lane rules and the listings, then the M0 code they extend. Report every place you could not build or test without guessing (as an M1a builder would: undefined formats, missing states or error cases, undefined fields, unstated code changes, ground-rule breaks, untestable rules), and anything M1b needs from M1a's sections that they don't fix.` },
  { k: 'build-m1c', prompt: `LENS: the engineer who builds M1c, from SPEC alone. Read §29–§31, §33, §34, §12's migration 3 and the parts of §22 and §28 they extend, then the M0 code they build on. Report every place you could not build or test without guessing, and whether M1c's done-when and M1's acceptance run (§33) can actually be checked as written.` },
  { k: 'experience', prompt: `LENS: the owner's experience. PLAN §4 (feel; the four rooms plus settings and search; the simplicity rules; first run and empty states) and PLAN §15 M1's exit (one sitting on defaults without opening the Engine room; one primary action per screen; every long job shows progress and can be cancelled; keyboard triage; a signed-off walkthrough). Read every screen the new sections define and §18's changes. Report any screen with more than one primary action, any long job without progress or cancel, any empty state or first-run step that offers what isn't built, wording that isn't plain, keyboard gaps, and anything that would make the acceptance run (§33) fail.` },
]
const reviews = await parallel(LENSES.map((l) => () =>
  agent(`${CONTEXT}

docs/SPEC.md is now v2 draft 1 (§0–§34); read it section by section with spec_excerpt.py. You are reviewing it before the owner does. ${l.prompt}
Each finding: id (${l.k}-1, ${l.k}-2, ...), the SPEC section it is in (e.g. "§26.4"; the most specific one), severity (blocker: M1 would be built on a wrong or missing contract; major: a real error or gap; minor: polish), the issue, the evidence (SPEC §, PLAN line, requirement id or file:line) and a specific fix. Up to about 40 findings, the most consequential first. Don't edit any file.`,
    { label: `review:${l.k}`, phase: 'Review', schema: FINDINGS, agentType: 'general-purpose' })
    .then((out) => ({ lens: l.k, out }))))
const findings = reviews.filter((x) => x && x.out).flatMap((x) => x.out.findings.map((f) => ({ ...f, lens: x.lens })))
log(`review findings: ${findings.length} (${findings.filter((f) => f.severity !== 'minor').length} blocker or major)`)
const lensesMissing = LENSES.map((l) => l.k).filter((k) => !reviews.find((x) => x && x.out && x.lens === k))
if (!joined || lensesMissing.length) {
  log(`stopping before the fixes: ${!joined ? 'the join and ' : ''}reviews ${lensesMissing.join(', ') || 'none'} not finished`)
  return { stopped_at: 'before fixes', joined: !!joined, lensesMissing }
}

phase('Fix')
const FIX_GROUPS = [
  { k: 'f0-9', lo: 0, hi: 9, pre: true },
  { k: 'f10-20', lo: 10, hi: 20 },
  { k: 'f21-23', lo: 21, hi: 23 },
  { k: 'f24-26', lo: 24, hi: 26 },
  { k: 'f27-30', lo: 27, hi: 30 },
  { k: 'f31-34', lo: 31, hi: 34 },
]
const secNum = (s) => { const m = /(\d+)/.exec(String(s || '')); return m ? Number(m[1]) : null }
const groupFor = (f) => { const n = secNum(f.section); return n === null ? null : FIX_GROUPS.find((g) => n >= g.lo && n <= g.hi) || null }
const unplaced = findings.filter((f) => !groupFor(f))
const fixFiles = (g) => [...(g.pre ? [`${WORK}/pre.md`] : []), ...Array.from({ length: g.hi - g.lo + 1 }, (_, i) => `${WORK}/${String(g.lo + i).padStart(2, '0')}.md`)]
const fixes = await parallel(FIX_GROUPS.map((g) => () => {
  const mine = findings.filter((f) => groupFor(f) === g)
  return agent(`${CONTEXT}

Your job: fix SPEC v2 §${g.lo}–§${g.hi}${g.pre ? ' and the opening (pre.md)' : ''}: the files ${fixFiles(g).join(', ')}. docs/SPEC.md is joined from these files afterwards: don't edit it. The reviewers' findings for your sections are below${mine.length ? '' : ' (none)'}. For each one, check it yourself against the spec, INDEX, PLAN and the code: if it holds, fix your files; if not, leave them and say why. Where a fix needs a change outside your files, report it under cross_section instead of making it. Also settle every "Open for review" sub-section in your files: write each answer into the right place and remove the item, or keep it with the reason it needs the owner. Write your ledger ${V2}/fix-${g.k}.md as you go.
Findings (JSON):
${JSON.stringify(mine)}`,
    { label: `fix:${g.k}`, phase: 'Fix', schema: {
      type: 'object',
      properties: { summary: { type: 'string' }, applied: { type: 'array', items: { type: 'string' } }, rejected: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, why: { type: 'string' } }, required: ['id', 'why'] } }, open_items_left: { type: 'number' }, cross_section: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, section: { type: 'string' }, change: { type: 'string' } }, required: ['id', 'section', 'change'] } } },
      required: ['summary', 'applied', 'rejected', 'open_items_left', 'cross_section'],
    }, agentType: 'general-purpose' }).then((out) => ({ k: g.k, out }))
}))
const cross = fixes.filter((x) => x && x.out).flatMap((x) => x.out.cross_section.map((c) => ({ from: x.k, ...c })))
const fixersMissing = FIX_GROUPS.map((g) => g.k).filter((k) => !fixes.find((x) => x && x.out && x.k === k))
if (fixersMissing.length) {
  log(`stopping before the final step: fixers ${fixersMissing.join(', ')} not finished`)
  return { stopped_at: 'before final', fixersMissing }
}

const final = await agent(`${CONTEXT}

Your job: finish SPEC v2 draft 1.
1. Apply the cross-section changes below that the fixers could not make, and the review findings that named no section (edit the files in ${WORK}; check each one first, as the fixers did).
2. Join: in ${R} run python ${MP}/spec_parts.py join ${WORK} docs/SPEC.md --check, then without --check. python docs/build/spec_excerpt.py --list must show §0–§34; python ${MP}/coverage_check.py must exit 0, or explain every gap it reports.
3. Write ${V2}/SUMMARY.md for the owner, who reads it before the spec: what v2 adds, by slice and section, a few lines each; every owner question with its default and where it is written, the blocking ones first and QB-15 with its PLAN conflict; how many "Decided here" items there are and where §20 indexes them; the requirement coverage (met, and deferred with reasons); what the reviewers found and what was fixed; anything left open. Plain words.
Cross-section changes (JSON): ${JSON.stringify(cross)}
Findings with no section (JSON): ${JSON.stringify(unplaced)}`,
  { label: 'fix:final', phase: 'Fix', schema: JOIN_SCHEMA, agentType: 'general-purpose' })

return {
  authors: authorsOk.map((x) => ({ k: x.k, summary: x.out.summary, met: x.out.met, deferred: x.out.deferred, open: x.out.open_for_review.length })),
  authorsMissing,
  registry,
  prep,
  integrated: integrated.filter(Boolean).map((x) => ({ k: x.k, summary: x.out && x.out.summary })),
  joined,
  reviews: reviews.filter(Boolean).map((x) => ({ lens: x.lens, n: x.out ? x.out.findings.length : 0, summary: x.out && x.out.summary })),
  fixes: fixes.filter(Boolean).map((x) => ({ k: x.k, summary: x.out && x.out.summary, applied: x.out ? x.out.applied.length : 0, rejected: x.out ? x.out.rejected.length : 0 })),
  final,
}
