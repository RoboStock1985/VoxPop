export const meta = {
  name: 'voxpop-m1-units',
  description: "Split M1 into restartable build units in M0's format (docs/build/M1-PLAN.md and docs/build/m1-units.json): a skeleton of phases with its requirements and follow-ups placed and reviewed, one planner per phase, a merge, ten independent reviews, fixes by phase group, the owner's summary",
  phases: [
    { title: 'Skeleton', detail: 'architect; requirement and follow-up placers and the plan head; critic; fix' },
    { title: 'Plan', detail: 'one planner per phase, each writing units/<tag>.json as it goes' },
    { title: 'Merge', detail: 'units_tool.py merge, check and render' },
    { title: 'Check', detail: 'ten independent reviews' },
    { title: 'Fix', detail: 'fixers by phase group, the final merge, the summary' },
  ],
}

// Written 2026-12-23, revised after an independent review the same evening. units_tool.py (beside this file) does
// every mechanical check. Restarts:
// - Every agent saves its file as it goes and, when it starts, continues from what it finds (or returns at once if
//   its file is marked complete), so a re-run after a cut-off repeats nothing.
// - A step that finishes with a bad result (the tool still reports errors) is tried again, up to 3 times; each try's
//   prompt names its number and the last result, so a resume replays the finished tries from the journal.
// - A step that dies (null: e.g. a usage limit) stops the run at the next hand-off, which returns stopped_at:
//   resume the same run with Workflow({scriptPath, resumeFromRunId}). No prompt holds a date or anything else that
//   changes between runs, so a resume reuses every finished step.
// - To force one step to run again on a resume, pass args {redo: ['<label>']}: only that step's prompt changes
//   (it and every step after it then run live).
const R = 'c:/repos/VoxPop'
const MP = `${R}/docs/build/m1-planning`
const U = `${MP}/units`
const TOOL = `python -B ${MP}/units_tool.py`
const REDO = new Set(args && Array.isArray(args.redo) ? args.redo : [])

const CONTEXT = `You are part of workflow 4 of VoxPop's M1 planning: splitting M1 into restartable build units in M0's format. Repo: ${R} (Windows 11; Git Bash and WSL Ubuntu). You only read, except the files your job names.
Ground rules (the owner's standing instructions): no M1 code; no commits; no paid API calls; no GPU work (run nothing that touches the GPU or loads a model); never wsl --shutdown; never kill a process you didn't start; never modify ChapterStream or LyreBird. Plain English: the owner reads the plan.
Inputs:
- docs/SPEC.md is SPEC v2 draft 1 (§0–§34): §0–§20 are M0 as built (v1.1) with M1's changes written in; §21–§34 are M1's new sections. Read it by section: python docs/build/spec_excerpt.py --list, then e.g. python docs/build/spec_excerpt.py 21.3 26.4 (prints only those). ${MP}/spec-v2/SUMMARY.md says what v2 adds and gives every owner question with its default; ${MP}/spec-v2/spec-v1.1.md is v1.1.
- docs/PLAN.md v0.3 §15 (M1a, M1b, M1c and their done-when) is the product plan: on what the product does, the plan wins over the spec.
- ${MP}/inputs/INDEX.md is M1's brief: §1 what M1 is; §2 the owner questions; §3 the SPEC map; §4 decisions D1–D14; §5 the order (what M1a needs final, what M1a must not do); §6 the risks; §7 the M0 carry-overs that land before or inside M1a. The 729 requirement rows (A- M1a, B- M1b, C- M1c, X- cross-cutting) are in ${MP}/inputs/req-m1a.json, req-m1b.json, req-m1c.json and req-cross.json; ${MP}/spec-v2/coverage/*.json says where SPEC meets each (two are deferred, with the reason).
- The follow-ups M1 must place or defer: ${U}/followups.json (422 ids; fold: and review: are FOLD-SUMMARY §3's changes SPEC v1.1 requires of M0's code; carry: is inputs/carry-list.md; be: and bu: are inputs/baseline-engine.md §11 and inputs/baseline-ui.md §7). One issue can appear under several ids, and one unit may close several.
- M0's plan is the model: docs/build/M0-PLAN.md (how to read a unit, the rules for every unit, running and restarting, GPU rules G1–G5, decisions, errata, what the owner is asked for) and docs/build/m0-units.json (the fields). M0 is built: 149 units, their done markers are docs/build/done/<id>.md, and the code is under engine/, ui/, launcher/, setup/ and tools/. docs/STATUS.md holds the owner's standing decisions and the machine notes.
- The checker is ${TOOL} (read its docstring first: it gives every file format). Its commands: followups, skeleton-check, place-reqs, apply-placements, part-check <tag>, merge, check, render; each prints "<command>: N errors, M warnings" first. Its rules are the plan's: ids unique and prefixed "<tag>-"; deps earlier in the list; one owner per file (owns: files a unit creates or rewrites from scratch; also_edits: existing or earlier units' files it changes, and it depends on their owner); paths repo-relative; gpu units only in GPU-window phases, which go last in their slice; the slices in order, M1a then M1b then M1c (the merge adds the deps that enforce both); every requirement, every §21–§34 sub-section (except "Open for review" ones, or spec_not_built with a reason) and every follow-up placed.
A unit, as in M0: one module, or a small cohesive set of files, with its tests: about 10–15 minutes of focused work (est_minutes 10–15, never over 25). tests: the exact commands that must pass, in M0's form (engine: MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/<file>.py, then the whole T0 suite the same way with no file; UI: cd ui && npm test && npm run build; or the tool's own command). A real-GPU step needs VOXPOP_GPU_WINDOW or tools/gpu_window.py run, and only a gpu unit may use them. acceptance: one checkable sentence. reqs: the requirement ids it implements. closes: the follow-up ids it closes. port_sources: the ChapterStream files it ports, read only with git -C c:/repos/ChapterStream show <the commit SPEC §32 pins>:<path>. spec: the SPEC v2 sub-sections it implements, with the points that matter (pointers, not copies).`

const errorsIn = (line) => { const m = /:\s*(\d+) errors?/.exec(String(line || '')); return m ? Number(m[1]) : null }
const clean = (o) => o && errorsIn(o.check) === 0
const parsePhases = (line) => {
  const m = /^PHASES((?:\s+[a-z][a-z0-9]{1,4}\/M1[abc]\/[01])+)\s*$/.exec(String(line || '').trim())
  if (!m) return null
  return m[1].trim().split(/\s+/).map((t) => { const [tag, slice, g] = t.split('/'); return { tag, slice, gpu: g === '1' } })
}

// One step, tried up to `max` times while it finishes with a bad result. Returns {out, ok, died}.
async function step(label, prompt, opts, good, max = 3) {
  let out = null
  for (let n = 1; n <= max; n++) {
    const again = n === 1 ? '' : `\n\nAttempt ${n} of ${max}: the last attempt finished but reported this: ${JSON.stringify(out && (out.check || out.summary || out)).slice(0, 2000)}. Continue from the saved files and finish the job.`
    const redo = REDO.has(label) ? '\n\n(Redo requested when this run was resumed: run again, starting from your saved files.)' : ''
    out = await agent(prompt + again + redo, { ...opts, label: n === 1 ? label : `${label}#${n}` })
    if (!out) return { out: null, ok: false, died: true }
    if (good(out)) return { out, ok: true, died: false }
  }
  return { out, ok: false, died: false }
}
const stop = (at, why, extra) => { log(`stopping at ${at}: ${why}`); return { stopped_at: at, why, ...(extra || {}) } }

const CHECK_SCHEMA = { type: 'object', properties: { summary: { type: 'string' }, check: { type: 'string' } }, required: ['summary', 'check'] }
const FINDINGS = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    findings: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, where: { type: 'string' }, severity: { type: 'string', enum: ['blocker', 'major', 'minor'] }, issue: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['id', 'where', 'severity', 'issue', 'evidence', 'fix'] } },
  },
  required: ['summary', 'findings'],
}
const FINDINGS_FILE = (f) => `Save your findings to ${f} as you go, as {"complete": false, "findings": [...]}, and set "complete": true when you finish. If that file exists with "complete": true when you start, return its findings as they are; if it exists unfinished, continue it.`

// ---------- Skeleton ----------
phase('Skeleton')
const arch = await step('skeleton:architect', `${CONTEXT}

Your job: design the skeleton of M1's build plan, ${U}/skeleton.json (format in units_tool.py's docstring): the phases, with everything but their requirements and follow-ups, which later steps place.
0. Check that SPEC v2 is in place: python docs/build/spec_excerpt.py --list must list §0–§34, and ${MP}/spec-v2/SUMMARY.md must exist. If not, stop: write nothing, and return check "spec missing: <what>".
1. Run ${TOOL} followups. If ${U}/skeleton.json exists already, an earlier run was cut off: read it and continue it.
2. Set "written" to today's date (date +%F). Phases: the slices in order (M1a, then M1b, then M1c), each split into phases of about 6–15 units, in build order. M1a's first phases are the M0 carry-overs INDEX §7 puts first: §7.1's shell work before M1a's first real lines, §7.2's GPU-safety work before M1a's first real use; §7.3's items go inside M1a's phases. Each slice's GPU units (anything that loads a real model or takes the real GPU lease: SPEC §33's acceptance runs, real-engine checks, calibration on real takes) go in GPU-window phases at the end of that slice (M0's G1–G5; SPEC §33 and §34's slice exits). Give the maintenance follow-ups (changes to M0's code, in followups.json) a home: the phase that first builds on that part, or a maintenance phase before it. Keep INDEX §5's "what M1a must not do" (no migration in M1a; carry-list B1 before migration 2, and migration 2 before M1b's first schema unit; migration 3 in M1c).
3. Each phase: tag (2–5 lowercase letters or digits, starting with a letter), slice, name, summary (one or two plain sentences), gpu_window (true or false), spec (the SPEC v2 sub-sections its units implement: every §21–§34 sub-section, and every M1 change in §0–§20, belongs to some phase; cite sub-sections such as §23.4, since a bare §23 covers none), files (the new files its units create, repo-relative, one phase per file; module names from SPEC §19's module map and the sections), edits (the M0 files and earlier phases' files it changes), est_units, notes (what its planner must know: the order inside the phase, seams with other phases, risks), and reqs and closes as empty lists. Also spec_not_built (a sub-section that needs no unit, with why), decisions (P1, P2, …: the planning decisions you take, each a plain sentence, owner to review) and runner_rules only if M1 needs rules beyond the tool's defaults (then the whole list).
4. Run ${TOOL} skeleton-check --stage structure until it reports 0 errors; read each warning and settle it, or keep it with a note in that phase's notes. Save skeleton.json as you go.
Return skeleton-check's first line in check.`,
  { phase: 'Skeleton', schema: CHECK_SCHEMA, agentType: 'general-purpose' },
  (o) => /^spec missing/.test(o.check) || clean(o))
if (!arch.out) return stop('skeleton:architect', 'the architect has not finished: resume this run')
if (/^spec missing/.test(arch.out.check)) return stop('skeleton:architect', `SPEC v2 is not in place (${arch.out.check}): start a new run once it is, rather than resuming this one`)
if (!arch.ok) return stop('skeleton:architect', `skeleton-check still reports errors after 3 attempts: ${arch.out.check}`)

const SCOPES = [
  { k: 'p1', prefixes: ['fold:s0-s1#', 'fold:s2-s3#', 'fold:s4#', 'fold:s5#', 'fold:s6-s7#'] },
  { k: 'p2', prefixes: ['fold:s8#', 'fold:s9#', 'fold:s10-s11#'] },
  { k: 'p3', prefixes: ['fold:s12#', 'fold:s13#', 'fold:s14#', 'fold:s15-s16#', 'fold:s17#', 'fold:s18#', 'fold:meta#'] },
  { k: 'p4', prefixes: ['fold:check:', 'review:'] },
  { k: 'p5', prefixes: ['carry:A', 'carry:B', 'carry:C'] },
  { k: 'p6', prefixes: ['carry:D', 'carry:E', 'be:', 'bu:'] },
]
const PLACER_SCHEMA = { type: 'object', properties: { summary: { type: 'string' }, expected: { type: 'number' }, checked: { type: 'number' }, deferred: { type: 'number' } }, required: ['summary', 'expected', 'checked', 'deferred'] }
const s2 = await parallel([
  () => step('skeleton:reqs', `${CONTEXT}

Your job: give every M1 requirement its phase in ${U}/skeleton.json. Run ${TOOL} place-reqs: it puts each requirement into the phase whose spec cites where SPEC meets it (spec-v2/coverage/*.json) and prints what it couldn't place or had to choose. Settle those by hand: read the requirement row and the phases, and put it in the phase that builds it (its own slice unless an earlier slice must build it). Check its other choices where its report says two phases cite the same place. Edit only the phases' reqs lists. Then run ${TOOL} skeleton-check --stage reqs until it reports 0 errors. Other agents read skeleton.json while you work; save it whole each time. Return skeleton-check's first line in check.`,
    { phase: 'Skeleton', schema: CHECK_SCHEMA, agentType: 'general-purpose' }, clean),
  ...SCOPES.map((s) => () => step(`skeleton:place-${s.k}`, `${CONTEXT}

Your job: place a share of the follow-ups. Run ${TOOL} followups --prefix ${s.prefixes.join(' ')}: it lists your ids, one per line, and ends with "COUNT n". For each id, read its text in ${U}/followups.json (and its source file's row), check the code it cites (is it still open?), then choose:
- the phase of ${U}/skeleton.json whose files it touches, no later than the first phase that builds on that part (read the phases' files, edits, spec and notes); or
- deferred, with to (a later milestone, "owner" for an owner step, or "closed" when the code already does it: give the file:line) and why. Work inside M1 is never deferred.
Write ${U}/placement-${s.k}.json in the format the tool's docstring gives ({"complete": false, "scope": [your prefixes], "placements": [...]}), adding placements as you go; set "complete": true at the end. If that file exists when you start, continue it, and if it is complete, just return its counts. Another agent edits skeleton.json's reqs meanwhile; if it fails to parse, read it again. Edit no other file. Return expected (the COUNT), checked (your placements) and deferred (how many you deferred).`,
    { phase: 'Skeleton', schema: PLACER_SCHEMA, agentType: 'general-purpose' }, (o) => o.expected > 0 && o.checked >= o.expected, 2)),
  () => step('skeleton:head', `${CONTEXT}

Your job: write ${U}/plan-head.md, the front matter of docs/build/M1-PLAN.md, in M0-PLAN.md's style and order, adapted to M1 and to ${U}/skeleton.json (read its phases and decisions; another agent edits its reqs meanwhile, so read it again if it fails to parse): the title and a short intro (contract: SPEC v2 draft 1; plan: PLAN v0.3 §15; the machine-readable copy docs/build/m1-units.json; restart markers in docs/build/m1/, named as M0's runner named them: running/<id>.json, done/<id>.md, blocked/<id>.md, spec-errata/<id>.md); Contents; How to read a unit (M0's table, plus reqs, closes, port sources and window steps); Rules for every unit (M0's, adapted: fakes only except gpu units; no paid calls; no commits; ChapterStream only read, at the commit SPEC §32 pins; LyreBird untouched; never wsl --shutdown and never kill a process VoxPop didn't start; decide and record; green tree); Running the units and restarting (M0's, with the docs/build/m1/ folders, the runner rules in units_tool.py's DEFAULT_RULES unless the skeleton gives its own, and the slice gates: the deps make each slice wait for the whole previous one, and the owner's go-ahead is recorded in STATUS.md); GPU units: rules G1–G5 (M0's, updated from STATUS.md: RoboStock's idle worker may stay; models load from their fast copies; the machine notes); Decisions taken in this plan (the skeleton's); Spec errata found while planning (none yet: later steps add them); Inputs saved for the build; What the owner will be asked for (per slice: the go-ahead after reviewing that slice's SPEC parts; the owner questions SUMMARY.md lists; recordings or sign-offs the slices need). Leave out "Phases at a glance" and the units: render adds them. If the file exists when you start, continue it. Return the section titles you wrote in summary.`,
    { phase: 'Skeleton', schema: CHECK_SCHEMA, agentType: 'general-purpose' }, () => true, 1),
])
const s2dead = ['reqs', ...SCOPES.map((s) => `place-${s.k}`), 'head'].filter((_, i) => !s2[i] || !s2[i].ok)
if (s2dead.length) return stop('skeleton step 2', `not finished: ${s2dead.join(', ')}`, { results: s2.map((x) => x && x.out) })

const critic = await step('skeleton:critic', `${CONTEXT}

Your job: review the skeleton before anything is planned from it. First, in ${R}: ${TOOL} apply-placements (it writes the follow-up placers' files into ${U}/skeleton.json's closes and deferred), then ${TOOL} skeleton-check, and read both reports. Then review ${U}/skeleton.json and ${U}/plan-head.md adversarially: a phase that needs something a later phase builds; slice boundaries and gates against INDEX §5; carry-overs not first (INDEX §7.1 and §7.2 before M1a's real use); GPU-window phases not last in their slice, or wrongly sized for what each slice's exit needs on the real GPU (PLAN §15's done-when; SPEC §33 and §34); M1a's must-not-do list broken; phases outside 6–15 units; file ownership wrong (a file split across phases, a module SPEC §19 lists with no phase, an M0 file listed as created); a requirement or follow-up in the wrong phase or slice (sample at least 60 requirements and 60 follow-ups, and check every deferral); phases that can't be tested on fakes; plan-head.md wrong or missing against M0-PLAN.md's parts. Edit no file but what the tool writes. ${FINDINGS_FILE(`${U}/review-skeleton.json`)} Up to about 40 findings, the most consequential first; where is the phase tag or "plan-head" or "skeleton".`,
  { phase: 'Skeleton', schema: FINDINGS, agentType: 'general-purpose' }, () => true, 1)
if (!critic.out) return stop('skeleton:critic', 'the critic has not finished: resume this run')

const SKFIX_SCHEMA = { type: 'object', properties: { summary: { type: 'string' }, check: { type: 'string' }, phases_line: { type: 'string' } }, required: ['summary', 'check', 'phases_line'] }
const skfix = await step('skeleton:fix', `${CONTEXT}

Your job: settle the skeleton. The critic's findings are in ${U}/review-skeleton.json (${critic.out.findings.length} findings) and ${U}/skeleton-report.md has skeleton-check's last report. For each finding, check it yourself (against the spec, INDEX, PLAN and the code); if it holds, change ${U}/skeleton.json or ${U}/plan-head.md; if not, leave them and say why. Keep the phases' reqs and closes consistent when you move or split a phase. Write your ledger ${U}/skeleton-fixes.md as you go (finding | applied or rejected | note); if it exists when you start, skip the findings already in it. Then run ${TOOL} skeleton-check until it reports 0 errors. Return its first line in check and its last line (it starts with "PHASES") in phases_line, copied exactly.`,
  { phase: 'Skeleton', schema: SKFIX_SCHEMA, agentType: 'general-purpose' }, (o) => clean(o) && !!parsePhases(o.phases_line))
if (!skfix.out) return stop('skeleton:fix', 'the skeleton fix has not finished: resume this run')
if (!skfix.ok) return stop('skeleton:fix', `the skeleton is not settled after 3 attempts: ${skfix.out.check}`)
const PHASES = parsePhases(skfix.out.phases_line)
const TAGS = PHASES.map((p) => p.tag)
log(`skeleton: ${PHASES.length} phases: ${skfix.out.phases_line}`)

// ---------- Plan ----------
phase('Plan')
const PLAN_SCHEMA = {
  type: 'object',
  properties: { summary: { type: 'string' }, units: { type: 'number' }, minutes: { type: 'number' }, check: { type: 'string' }, skeleton_issues: { type: 'array', items: { type: 'object', properties: { issue: { type: 'string' }, fix: { type: 'string' } }, required: ['issue', 'fix'] } } },
  required: ['summary', 'units', 'minutes', 'check', 'skeleton_issues'],
}
const planned = await parallel(PHASES.map((p) => () => step(`plan:${p.tag}`, `${CONTEXT}

Your job: plan phase ${p.tag} of M1's build (${p.slice}; ${p.gpu ? 'a GPU-window phase' : 'not a GPU window'}). Write ${U}/${p.tag}.json: {"tag": "${p.tag}", "complete": false, "units": [...], "notes": [...]}, each unit with the fields units_tool.py's docstring gives. Your phase's entry in ${U}/skeleton.json is authoritative: it gives its name, spec, reqs, closes, files, edits and notes; read the whole skeleton for what earlier phases provide and later ones need. If the skeleton's gpu_window for your phase disagrees with this prompt, stop and return the disagreement under skeleton_issues.
If ${U}/${p.tag}.json exists when you start, an earlier run was cut off: continue it; if it is marked complete and ${TOOL} part-check ${p.tag} reports 0 errors, just return its counts.
Read your SPEC sections (spec_excerpt.py), the requirement rows for your reqs, the follow-ups for your closes (followups.json, and the code they cite), the M0 code you extend, and §32's rows for anything you port. Then write the units in build order:
- each one module or a small cohesive set of files with its tests, 10–15 minutes; ids "${p.tag}-<short name>";
- deps: your own earlier units by id; earlier phases as "phase:<tag>", or "owner:<path>" for the unit that creates a file you need; never a later phase (the merge adds the slice and GPU gates itself);
- owns: only files your phase creates (the skeleton's files, each owned by one of your units, plus your own new tests); also_edits: the M0 files and earlier phases' files you change, never a later phase's; repo-relative paths, no globs;
- ${p.gpu ? 'a gpu unit begins with the idle check G1 (M0-PLAN.md), takes the real lease through the window tooling, and lists its window steps in window_steps; units that need no GPU stay gpu false' : 'gpu false for every unit, and no test or acceptance that needs the real GPU (VOXPOP_GPU_WINDOW, gpu_window.py run)'};
- tests in M0's form, runnable on fakes; acceptance one checkable sentence; every req and every close the skeleton gives your phase in some unit; every sub-section in your spec cited by some unit.
Save the file after every few units; set "complete": true when done. Finish with ${TOOL} part-check ${p.tag} at 0 errors (read its warnings and settle them). If the skeleton is wrong for your phase (a file another phase should own, a requirement in the wrong phase, something your phase needs that no earlier phase builds), don't edit the skeleton: return it under skeleton_issues and put it in notes. Return part-check's first line in check.`,
  { phase: 'Plan', schema: PLAN_SCHEMA, agentType: 'general-purpose' }, clean).then((r) => ({ tag: p.tag, ...r }))))
const plannedOk = planned.filter((x) => x && x.ok)
const plannersBad = TAGS.filter((t) => !plannedOk.find((x) => x.tag === t))
log(`planners done: ${plannedOk.length} of ${TAGS.length}; units: ${plannedOk.reduce((a, x) => a + (x.out.units || 0), 0)}`)
if (plannersBad.length) return stop('after planners', `phases not planned cleanly: ${plannersBad.join(', ')}`, { checks: planned.filter(Boolean).map((x) => ({ tag: x.tag, check: x.out && x.out.check })) })
const skeletonIssues = plannedOk.flatMap((x) => x.out.skeleton_issues.map((s) => ({ phase: x.tag, ...s })))

// ---------- Merge ----------
phase('Merge')
const MERGE_SCHEMA = {
  type: 'object',
  properties: { summary: { type: 'string' }, merge: { type: 'string' }, check: { type: 'string' }, render: { type: 'string' }, units: { type: 'number' }, minutes: { type: 'number' }, gpu_units: { type: 'number' } },
  required: ['summary', 'merge', 'check', 'render', 'units', 'minutes', 'gpu_units'],
}
const merged = await step('merge', `${CONTEXT}

Your job: merge the phases into one plan. In ${R}: ${TOOL} merge. If it reports errors (two units owning one file, a dep on a missing or later unit, a duplicate id, a cycle), fix them with the smallest change to the phase files ${U}/<tag>.json: the earlier phase keeps a file and the later unit lists it under also_edits; a dep points at the unit that really provides the thing; a unit moves to another phase's file only if it must (then rename it to that phase's prefix and update every dep on it). Record every change in ${U}/merge-fixes.md (file | change | why) as you go; if it exists when you start, skip what it already records. Merge again until it reports 0 errors. Then run ${TOOL} check and ${TOOL} render. Don't fix check's findings beyond what the merge needs: the reviewers and fixers take them. Also read the planners' skeleton issues below: settle those that block the merge, and list the rest in merge-fixes.md for the reviewers. Return the first line of merge, check and render.
Planners' skeleton issues (JSON): ${JSON.stringify(skeletonIssues).slice(0, 60000)}`,
  { phase: 'Merge', schema: MERGE_SCHEMA, agentType: 'general-purpose' }, (o) => errorsIn(o.merge) === 0 && errorsIn(o.render) === 0)
if (!merged.out) return stop('merge', 'the merge step has not finished: resume this run')
if (!merged.ok) return stop('merge', `the merge is not clean after 3 attempts: ${merged.out.merge}; ${merged.out.render}`)
log(`merged: ${merged.out.units} units, ${merged.out.minutes} minutes, ${merged.out.gpu_units} gpu; ${merged.out.check}`)

// ---------- Check ----------
phase('Check')
const size = Math.ceil(TAGS.length / 5)
const GROUPS = []
for (let i = 0; i < TAGS.length; i += size) GROUPS.push({ k: `g${GROUPS.length + 1}`, tags: TAGS.slice(i, i + size) })
const LENSES = [
  ...GROUPS.map((g) => ({ k: `units-${g.k}`, prompt: `LENS: the units of phases ${g.tags.join(', ')}, one by one. Hidden dependencies (a unit that uses a module, route, table, setting, fixture or test helper that a unit it doesn't depend on, or a later unit, creates: read the SPEC sections and the M0 code to know what each unit needs); M0 files several units change where their order matters but isn't fixed by deps; units that can't be run again from the start (rewriting owned files must be safe; each also-edit checkable before it is made; outside effects guarded); test commands that wouldn't run as written (paths, the environment, the T0 suite) or aren't on fakes; test files nobody owns; units doing more than one module with its tests or over about 15 minutes (say how to split), trivial ones to merge; acceptance that can't be checked; est_minutes that are unrealistic; UI units without the screen-test harness INDEX §7.1 says must be decided first.` })),
  { k: 'cov-reqs', prompt: `LENS: requirement coverage. ${U}/check-report.md lists what the tool found. Check that the units really implement what they claim, against each unit's spec, tests and acceptance: every done-when requirement, every requirement behind INDEX §2's blocking questions, and at least 150 others across the four requirement files.` },
  { k: 'cov-spec', prompt: `LENS: SPEC coverage. Every §21–§34 sub-section and every part of §0–§20 that v2 changed has a unit that builds it (${U}/check-report.md's warnings list the uncited ones: settle each one), and the units' spec pointers point at the right sub-sections; check skeleton.json's spec_not_built reasons.` },
  { k: 'cov-fu', prompt: `LENS: follow-ups. At least 80 closed follow-ups (does the unit really fix it, and before anything builds on that code?) and every deferral in ${U}/skeleton.json (is it true: a later milestone, an owner step, or already closed in the code?).` },
  { k: 'order', prompt: `LENS: order, slices and the GPU. The slices in order with their gates (INDEX §5: what must be final before each slice's build, and the owner's go-ahead); the carry-overs first (INDEX §7.1 and §7.2 before M1a's first real lines and first real use; §7.3 inside M1a); M1a's must-not-do list; the migrations (none in M1a; carry-list B1 before migration 2; migration 2 before M1b's first schema unit; migration 3 in M1c); GPU-window phases last in each slice, with G1–G5 and window steps; every slice's exit (PLAN §15's done-when; SPEC §34's slice exits; §33's acceptance run) proven by some unit, on the real GPU where it must be; the owner's checkpoints and sign-offs where the plan needs them.` },
  { k: 'runner', prompt: `LENS: the plan as the M1 build will use it. Can docs/build/m1-units.json drive a build like M0's (the fields M0's build workflow read; runner_rules; the state folders under docs/build/m1/ with M0's marker names; restarting after a cut-off at any unit; adding a follow-up unit)? Note what an M1 build runner must do differently from M0's: compare files with the tool's overlap rule (a folder overlaps every file in it), run a gpu unit alone, and load 300 or more units (a workflow script can't read files: M0's got its units from one agent's structured output). Is ${U}/plan-head.md complete and accurate against M0-PLAN.md's parts, and is docs/build/M1-PLAN.md readable for the owner?` },
]
const reviews = await parallel(LENSES.map((l) => () => step(`check:${l.k}`, `${CONTEXT}

The merged plan is docs/build/M1-PLAN.md and docs/build/m1-units.json (made from ${U}/<tag>.json, ${U}/skeleton.json and ${U}/plan-head.md; ${U}/merge-fixes.md lists the merge's changes and any open skeleton issues). You are reviewing it before the owner does. ${l.prompt}
Each finding: id (${l.k}-1, ${l.k}-2, …), where (the unit id, the phase tag, or "plan-head"), severity (blocker: the build would fail or go wrong; major: a real error or gap; minor: polish), the issue, the evidence (unit id, SPEC §, requirement id, follow-up id or file:line) and a specific fix. Up to about 40 findings, the most consequential first. ${FINDINGS_FILE(`${U}/check-${l.k}.json`)} Edit no other file.`,
  { phase: 'Check', schema: FINDINGS, agentType: 'general-purpose' }, () => true, 1).then((r) => ({ lens: l.k, ...r }))))
const lensesDead = LENSES.map((l) => l.k).filter((k) => !reviews.find((x) => x && x.ok && x.lens === k))
if (lensesDead.length) return stop('before fixes', `reviews not finished: ${lensesDead.join(', ')}`)
const findings = reviews.flatMap((x) => x.out.findings.map((f) => ({ ...f, lens: x.lens })))
log(`review findings: ${findings.length} (${findings.filter((f) => f.severity !== 'minor').length} blocker or major)`)

// ---------- Fix ----------
phase('Fix')
const tagOf = (where) => {
  const w = String(where || '').trim().replace(/^`+|`+$/g, '')
  if (TAGS.includes(w)) return w
  const t = w.split('-')[0]
  return TAGS.includes(t) ? t : null
}
const unplaced = findings.filter((f) => !tagOf(f.where))
const FIX_SCHEMA = {
  type: 'object',
  properties: { summary: { type: 'string' }, applied: { type: 'array', items: { type: 'string' } }, rejected: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, why: { type: 'string' } }, required: ['id', 'why'] } }, cross_phase: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, where: { type: 'string' }, change: { type: 'string' } }, required: ['id', 'where', 'change'] } }, checks: { type: 'array', items: { type: 'string' } } },
  required: ['summary', 'applied', 'rejected', 'cross_phase', 'checks'],
}
const fixes = await parallel(GROUPS.map((g) => () => {
  const mine = findings.filter((f) => g.tags.includes(tagOf(f.where)))
  const text = JSON.stringify(mine)
  const given = text.length <= 60000 ? `The reviewers' findings for your phases (JSON):\n${text}` : `Your phases have ${mine.length} findings, too many to list here: read every ${U}/check-*.json and take the findings whose where is one of your phase tags or a unit id with one of their prefixes.`
  return step(`fix:${g.k}`, `${CONTEXT}

Your job: fix phases ${g.tags.join(', ')} of M1's plan: the files ${g.tags.map((t) => `${U}/${t}.json`).join(', ')}. Don't edit docs/build/m1-units.json or M1-PLAN.md (the final step merges and renders them again), the skeleton, or another phase's file. For each finding, check it yourself (against the spec, INDEX, PLAN and the code): if it holds, fix your files; if not, leave them and say why. Keep every existing unit id (other phases depend on them): to split a unit, keep its id on the first part and give the new parts new ids. A fix that needs a change in another phase's file, the skeleton or plan-head.md goes under cross_phase instead. Write your ledger ${U}/fix-${g.k}.md as you go; if it exists when you start, skip the findings already in it. After your edits, ${TOOL} part-check <tag> must report 0 errors for each of your phases: return those first lines in checks.
${given}`,
    { phase: 'Fix', schema: FIX_SCHEMA, agentType: 'general-purpose' },
    (o) => o.checks.length >= g.tags.length && o.checks.every((c) => errorsIn(c) === 0)).then((r) => ({ k: g.k, ...r }))
}))
const fixersBad = GROUPS.map((g) => g.k).filter((k) => !fixes.find((x) => x && x.ok && x.k === k))
if (fixersBad.length) return stop('before final', `fixers not finished cleanly: ${fixersBad.join(', ')}`, { checks: fixes.filter(Boolean).map((x) => ({ k: x.k, checks: x.out && x.out.checks })) })
const cross = fixes.flatMap((x) => x.out.cross_phase.map((c) => ({ from: x.k, ...c })))

const finalApply = await step('final:apply', `${CONTEXT}

Your job: finish M1's plan, part 1. Apply the cross-phase changes the fixers couldn't make, and the findings that named no phase (plan-head.md, the skeleton, the plan as a whole), checking each first as the fixers did; you may edit any ${U}/<tag>.json, ${U}/skeleton.json and ${U}/plan-head.md, keeping existing unit ids. Record each in ${U}/fix-final.md as you go; if it exists when you start, skip what it already records. Then in ${R}: ${TOOL} merge, ${TOOL} check and ${TOOL} render; merge and check must report 0 errors, so fix what they report and run them again. Read check's warnings and settle each one, or keep it with the reason in fix-final.md. Return the first line of merge, check and render.
Cross-phase changes (JSON): ${JSON.stringify(cross).slice(0, 60000)}
Findings with no phase (JSON): ${JSON.stringify(unplaced).slice(0, 60000)}`,
  { phase: 'Fix', schema: MERGE_SCHEMA, agentType: 'general-purpose' }, (o) => errorsIn(o.merge) === 0 && errorsIn(o.check) === 0)
if (!finalApply.out) return stop('final:apply', 'the final step has not finished: resume this run')
if (!finalApply.ok) return stop('final:apply', `merge or check still report errors after 3 attempts: ${finalApply.out.merge}; ${finalApply.out.check}`)

const finalSummary = await step('final:summary', `${CONTEXT}

Your job: finish M1's plan, part 2. The plan is merged and checked (${finalApply.out.check}).
1. Update ${U}/plan-head.md's decisions, errata and "What the owner will be asked for" to match the final plan (read ${U}/skeleton.json, the fix ledgers ${U}/fix-*.md and ${U}/merge-fixes.md), then run ${TOOL} render.
2. Write ${U}/SUMMARY.md for the owner, who reads it before the plan: what the plan is (the slices and phases, with units, minutes and gpu units for each, from docs/build/m1-units.json); what comes first (the carry-overs) and why; each slice's gate and what the owner will be asked for there; the planning decisions to review; the follow-ups placed, and those deferred (where to, and why); what the reviewers found and what was fixed; anything left open. Plain words, a few lines each. If it exists when you start, finish it rather than starting again.
Return render's first line in check.`,
  { phase: 'Fix', schema: CHECK_SCHEMA, agentType: 'general-purpose' }, clean)
if (!finalSummary.out) return stop('final:summary', 'the summary step has not finished: resume this run')

return {
  phases: skfix.out.phases_line,
  planned: plannedOk.map((x) => ({ tag: x.tag, units: x.out.units, minutes: x.out.minutes, check: x.out.check })),
  merged: merged.out,
  reviews: reviews.map((x) => ({ lens: x.lens, n: x.out.findings.length })),
  fixes: fixes.map((x) => ({ k: x.k, applied: x.out.applied.length, rejected: x.out.rejected.length, checks: x.out.checks })),
  final: { apply: finalApply.out, summary: finalSummary.out },
}
