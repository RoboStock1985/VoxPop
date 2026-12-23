# Integration ledger: §18, §19, §20 (group g18-20)

Integrator for SPEC v2 draft 1, 2026-12-23. Files edited: `spec-v2/work/18.md`, `19.md`, `20.md` (each was
byte-identical to v1.1's section when this run started; checked by splitting `spec-v2/spec-v1.1.md`).

Blocks taken: every block whose heading names §18, §19 or §20: A3's 36 §18 blocks, A5's 11 §18.8 blocks and
A10-listings' 10 §19 and §20 blocks (57 in all). No other author's block names these sections (A6's §10.4.4 block
mentions "open questions, §20" only in its anchor; §20.1 question 4 is already answered in v1.1).
`registry-issues.md` read: RI-29 (§20.2), RI-20 and RI-21 (§19), RI-11 (§33.2.3's 204, quoted in §20's index),
RI-22 (met by §18.7.3); the Open items for §18 (OB-18, OB-20, OB-27) are noted at the end.

Status: **complete** (2026-12-23). 57 blocks: 47 applied as written, 10 merged (marked below), none rejected; two
further merges carry other blocks' content into these sections (the Advanced › GPU bullet, §20.4's note). The three
files stay LF-only, each opens with its one `## NN.` heading, every reference in `work/` to a §18, §19 or §20
sub-section resolves to a heading (the only misses are PLAN §19.x), and `spec_parts.py join work … --check` passes
(sections 0..34).

| Block | Result | Where | Note |
|---|---|---|---|
| A3 §18.1 Scope and milestones | merged | §18.1, the table | Replaced as written, except the Status chip row's "Arrives later", which also names A5's M1a rows (the lane's other pauses, "Release the GPU lease anyway") and M1b's `run_id`, so the table agrees with §18.8 as A5 changes it. |
| A3 §18.2 Words, prefilled fields, only what's built, progress in the chip | applied | §18.2, the Words bullet → four bullets | |
| A3 §18.2 Browser storage: M1's keys | applied | §18.2, the Browser storage bullet | |
| A3 §18.2 The styling convention | applied | §18.2, the Styling bullet | Its *Decided here* is in §20.5's index. |
| A3 §18.3.4 Reduced motion that reaches the app | applied | §18.3.4 rule 4 | Its *Decided here* is in §20.5's index. |
| A3 §18.5.5 M1's icons | applied | §18.5.5, after the M0 set bullet | |
| A3 §18.5.6 Pictures | applied | new §18.5.6, after §18.5.5 | Its QX-5 marker is in §20.5 and §20.6. |
| A3 §18.6.1 Room tabs, breadcrumb and Search | applied | §18.6.1, the table's three rows | |
| A3 §18.6.1 The selected tab | applied | §18.6.1, after the tabs paragraph | |
| A3 §18.6.2 Routing and sub-routes | applied | §18.6.2, its paragraph → paragraph, route table and bullets | |
| A3 §18.6.5 OS notifications follow §10.10.7 | merged | §18.6.5, the Windows notifications bullet | The anchor quoted the stale draft ("one per event. The tray raises §10's notices…"); v1.1's bullet (after the fold's review) reads "one per event, follow §7.7's rule: …" and ends with its *Decided here*. The whole v1.1 bullet is replaced by A3's text, which drops that *Decided here* (§20.2's entry is removed, RI-29). v1.1's as-built sentence (the UI raises no Chrome notification, `notify.ts:30`) is kept at the bullet's end, reworded "(M0)… lands with M1b (carry-list C36)" as A5's §7.7 block words it, so §20.4's row for §18.6.5 still has its note. |
| A3 §18.6.7 The first-run checklist | applied | new §18.6.7 | |
| A3 §18.6.8 Empty rooms | applied | new §18.6.8 | |
| A3 §18.6.9 The Continue card's frame | applied | new §18.6.9 | |
| A3 §18.6.10 Words for states | applied | new §18.6.10 | |
| A3 §18.6.11 Live topics per screen | merged | new §18.6.11 | Applied as written, plus one sentence after its table: a chapter's view and a line's panel lie inside their book's page, so they also hold `project:<project id>`. RI-2 (settled) and §34.3 cite §18.6.11 for "a chapter's view holds its book's topic too", which the table alone didn't say. |
| A3 §18.7.1 M1's primitives | applied | §18.7.1, rows after `Icon`; its paragraph after the table | |
| A3 §18.7.1 The Modal: a window-sized width and its own key scope | applied | §18.7.1, the `Modal` row | |
| A3 §18.7.2 Exactly one primary button | applied | §18.7.2, the One primary button bullet → three bullets | |
| A3 §18.7.3 Check badges for proofs and QA | applied | §18.7.3, rows after Verdict `not_measurable` | RI-22's words (Not checked, Couldn't check) hold. |
| A3 §18.7.3 What the check badges are for | applied | §18.7.3, the paragraph after the table, at its end | Rewrapped to the paragraph's width. |
| A5 §18.8.2 The chip names its run | applied | §18.8.2, the field table, after `eta_s` | |
| A5 §18.8.3 The GPU lane's other pauses | applied | §18.8.3, rows 5a–5f after row 5 | |
| A5 §18.8.3 "Release the GPU lease anyway" on the wedged row | applied | §18.8.3, row 2 | |
| A5 §18.8.3 The details of the new pause rows | applied | §18.8.3, the `detail` table after `breaker` | |
| A5 §18.8.3 What feeds each row, and a run's rows | merged | §18.8.3, after the admission marker's paragraph | Applied as written; its as-built sentence ("only rows 1, 10, 11, 12 and 17 are fed") now also cites §18.8.1, whose as-built bullet states the same fact, so the two read as one. Its e2e test "(§18.12)" is written into §18.12's M1 e2e row (below). |
| A5 §18.8.3 `{k}` | applied | §18.8.3, the Placeholders bullet's `{k}` words | Continuation lines indented to the bullet. |
| A3 §18.8.4 The format vectors gain `wait_range` | applied | §18.8.4, after the `format_vectors.json` bullet | |
| A5 §18.8.5 The new actions | applied | §18.8.5, rows after `open_incident` | |
| A5 §18.8.5 The resume route for the lane's own pauses | applied | §18.8.5, the `resume` route bullet | |
| A5 §18.8.5 The routes of `cancel_run` and the new actions | applied | §18.8.5, the `restart_help`/`cancel_run` bullet → four bullets | |
| A5 §18.8.6 The popover's Work block | applied | §18.8.6, the Work row | |
| A5 §18.8.8 Fixtures for the new rows | applied | §18.8.8, a paragraph at its end | v1.1's "26 in all" stays M0's count; A5's sentence says the count follows the table. |
| A3 §18.9.1 The real drawer, mounted, and `openSettings(section)` | applied | §18.9.1, the Opening bullet → Mounted and Opening | |
| A3 §18.9.2 The drawer's sections in M1 | applied | §18.9.2, the whole table and a paragraph after it | |
| A3 §18.9.3 The Engines row's role comes from EngineView | applied | §18.9.3, the Engines table's Name and role row | |
| A3 §18.9.4 What M1 adds to the drawer | applied | new §18.9.4, after §18.9.3 | |
| A3 §18.10.1 One key handler, with scopes | applied | §18.10.1 rule 1 | |
| A3 §18.10.1 Rule 6: a modal with its own scope | applied | §18.10.1 rule 6 | |
| A3 §18.10.2 Rule 19: keyboard help | applied | §18.10.2 rule 19 | |
| A3 §18.10.3 The key map in M1 | applied | §18.10.3, the table and the sentence after it | |
| A3 §18.11.2 Gallery sections for M1's parts | applied | §18.11.2, rows 21–32 after row 20; the paragraph after the table | |
| A3 §18.11.3 The shooter's command line | applied | §18.11.3, the command line | |
| A3 §18.11.3 Room scripts replace the app steps | merged | §18.11.3 step 4 | Applied as written. Step 7's `pending` ("the app steps whose control the shell doesn't have yet") now reads "the room steps that step 4 doesn't run", since the new step 4 defines what is pending (a step later than `--upto`). |
| A3 §18.11.4 M1's walkthrough is §33.4's | applied | §18.11.4, its last bullet | |
| A3 §18.12 Unit and T0 tests for the M1 shell | applied | §18.12, rows after `test_palette.py` | The M0 `keyboard.test.ts` row stays; A3's (M1) row adds to it. |
| A3 §18.12 The M1 shell's e2e checks | merged | §18.12, a row after the M0 e2e row | A5's §18.8.3 test ("each of §9.11's fault tests and §10.11.2's tests 15–20 … its row shows, and Ready never does (§18.12)") added to this row, so §18.12 holds the test A5 cites. |
| A10 §19 M1's modules: the map's planned rows, and a letter for ChapterStream ports | applied | §19's opening: paragraph (a) after the first paragraph; sentence (b) after "**G** a generated file." in the Origin bullet | (b) rewrapped into the bullet. Both markers are in §20.5's index. §2.2 rules 6–8, which (b) cites, are A10's §2.2 block. |
| A10 §19.1 M1's engine modules | applied | §19.1, two tables after the module table | RI-20's module names and RI-21's `mp3check.py` (M1a) as listed. |
| A10 §19.2 The pitch tracker's adapter | applied | §19.2, a row after `backends/faster_whisper.py` | |
| A10 §19.5 M1's tools | applied | §19.5: five rows after `tools/lyrebird_patch.sh`, the `tools/make_fixture_db.py` row replaced in place, the paragraph after the table | |
| A10 §19.7 M1's UI modules | applied | §19.7, rows after `assets/fonts/` and the paragraph after the table | The rows match §18.7.1's primitives (nine M1a, three M1b), §18.6.2's `shell/routes.ts` and §18.6.10's `lib/words.ts`. |
| A10 §20 The status of v2 draft 1 | merged | §20, a paragraph after the v1.1 status paragraph | Its references renumbered to this file's sub-sections: owner questions §20.5 → §20.6, *Decided here* index §20.4 → §20.5 (see the §20.4 row below). "(QB-15 follows PLAN §5.3 instead)" added after "written to its default", as the brief's QB-15 rule says. |
| A10 §20.1 The open questions M1 answers | merged | §20.1: rows 2, 7, 9, 11, 12, 14 and 17 replaced in place | Applied as written. Row 18 (added to v1.1 by the fold's review, after A10's anchor copy was taken) is answered the same way: no, from M1a only a fake engine lists the built-in voice (§6.8, §23.11; QA-6). The intro's "**Answered** names …" also names v2 draft 1. |
| A10 §20.2 Entries whose markers M1 replaces (RI-29) | applied | §20.2: six entries removed, four reworded, six heading counts and the opening corrected (185 → 179) | Every M1 block that replaces a §0–§19 passage was checked against §20.2's 185 entries (anchors located in v1.1 by script, then each read). **Removed**, as their markers are gone: §1.2.2 two free letters (A10's §1.2.2 (a) has its own marker, in §20.5); §4.9 `gpu_wedged` on both surfaces (A5's §4.9 bullet has none and points at §7.7); §6.10 the M0 UI plays `/audio` (A1's §6.10 keeps it as history, no marker); §7.7 splitting by `ui_clients` (A5's new markers, in §20.5); §13.9.1 the 1 h purge (A6's QB-15 PLAN-followed marker, in §20.5 and §20.6); §18.6.5 Chrome notifications from M1b (A3's bullet has none). **Reworded** to the sentence their marker now follows: §10.7.3 (A5), §12.3 rule 8's enum list (A10; cut in the middle so the marker shows), §12.10.2 (A10), §13.4.4 (A6). Kept unchanged where the block keeps marker and sentence: §7.4 (A5), §12.1 (A10), §12.3 rule 9 (A10), §8.7.5 (A5's §8.12.3 block doesn't reach it). |
| A10 §20.4 Decisions taken in v2 draft 1 (M1) | merged | new **§20.5**, at the end of §20 | Renumbered: v1.1 already has a §20.4 ("Where M0 falls short", added by the fold's review after A10's anchor copy; `pre.md` cites it by number), so it isn't renumbered and the new index is §20.5 at §20's end, the owner questions §20.6; its "(§20.5)" now reads "(§20.6)". The index's counts were checked: 332 entries (283, 47, 2), every section heading's figure equal to its bullets. One entry changed: §33.2.3's quote "the engine answers 204" reads "answers 200 `{"ok": true}`", RI-11's settlement (§33.2.3 still says 204 and must follow, as RI-11 asks; §6.2 forbids 204). |
| A10 §20.5 The M1 brief's owner questions | merged | new **§20.6** | Renumbered as above. Each of the 39 rows' "Where its rule is written" was checked: the marker with that question's id is in each section named (§21–§34 in `work/`, §0–§20 in the blocks). QB-15's row follows PLAN §5.3 with the recommended change, as the brief says. |
| (no block) §20.4 Where M0 falls short: its intro | merged | §20.4, a paragraph after its intro | Not asked by any block. Several M1 blocks reword the as-built notes this table collects ("As built (M0) … M1a fixes it"), so the table's quotes no longer match their notes. One paragraph says so and names them (§4.3, §4.9, §6.8 `presets`, §7.4, §7.7, §8.6, §10.7.6, §10.9.4, §10.10.5, §10.12, §12.10.2, §13.1, §15.8, §16.4; found by the same script); the rows keep v1.1's wording, since other integrators' merges of those notes weren't final when this was written. |
| (A5's §10 blocks) Advanced › GPU in M1a | merged | §18.9.4, a bullet before Advanced › NQ | A5's §10.7.3, §10.8.6 and §10.12 blocks say "Settings → Advanced → GPU policy (§18.9)" edits the headroom and residency settings and lists each remembered guard choice "with the time each was made", but no §18 block said so, and §18.9.3 still reads "no date, because the setting keeps none". The bullet states A5's rules only (the four settings of A5's §10.13, its ranges, raise-only headrooms, `chosen_at`, Forget). The section keeps A3's name, **Advanced › GPU** (`advanced.gpu`, §18.9.2, A3 defines the drawer's sections); A5's "GPU policy" (PLAN §4.2's words) in §10.7.3, §10.8.6 and §10.12 is for §10's integrator or the fixers to align. |

## Numbering

- §18 gains §18.5.6, §18.6.7–§18.6.11 and §18.9.4, as A3's blocks number them; nothing in §18 is renumbered.
- §20: v1.1 already has §20.1–§20.4 (§20.4, "Where M0 falls short", came from the fold's review and is cited by
  number in `pre.md` and in §20's own status and §20.1). So no existing sub-section is renumbered, and A10's two new
  sub-sections are **§20.5** (decisions in v2 draft 1) and **§20.6** (owner questions) at §20's end, A10's own
  cross-references between them changed to match. No file in `work/`, `new/` or `amend/` other than A10-listings
  cites §20.4 or §20.5 for the new sub-sections (grep, 2026-12-23), so nothing outside these files needs a change.

## Left open, for the review (not in any block; owners' text needed)

- **OB-18** (A5): no chip row for items waiting with `disk_low`; §18.6.10 gives the wait reason its words, but
  §18.8.3 has no row for it.
- **OB-27** (A3), first half: §18.6.10's list of state families with words has no approval states (§30.9.4). The
  second half (the screen states with no primary button) is met by §18.7.2's list.
- **OB-20** (A3) is met by the text as applied (the Menu's one-key items, `open({anchor})` and keyboard hold; the
  `projects` room script's Review steps; labels for §29.12.1's and §31.6.2's bindings).
- **"GPU policy"**: A5's §10.7.3, §10.8.6 and §10.12 blocks call the drawer's section "Settings → Advanced → GPU
  policy"; §18.9.2 (A3, the definer) names it Advanced › GPU (`advanced.gpu`). §10's text should follow §18.9.2.
- **§33.2.3's 204** (RI-11): §20.5 already quotes the settled 200 `{"ok": true}`; §33.2.3 and §33.7 still say 204.
- **`shell/title.ts`**: §18.2's "Testable logic" and §18.12's `shell.test.ts` row still give M0's `title.ts` the
  hash routes, which §18.6.2 moves to `shell/routes.ts` from M1a (both are M0 descriptions; left as they are).
- **§20.4's rows** keep v1.1's wording; the paragraph added to its intro names the sections whose notes M1 rewords.
  Once the other groups' integrations are final, the rows could be reworded to the notes as M1 words them.
