# A10's listing blocks for SPEC v1.1 (§6, §7, §9, §12.6.2, §19, §20)

Author A10 (the registry), pass 2 of 2, written 2026-12-23 from the drafts in `spec-v2/new/21.md` to `34.md` and
`spec-v2/amend/A1.md` to `A10.md` as they stood after 14:47. Every listing has one row per item, pointing at the
section that defines it and restating nothing (INDEX §3.1 rule 2); where a row needs a few words to say what the item
is, the defining section's words are the contract. Anchors are in v1.1's section files (`spec-work/`, before
`STALE.txt` existed). Where two drafts disagreed about a name, the row follows the settlement recorded in
`spec-v2/registry-issues.md` (cited as RI-n), and the sections that must change their text are named there. "M" is
the slice that builds the item; a slice's routes, fields and events are its API minor version (§1.6: M1a 1.1, M1b
1.2, M1c 1.3).

---

### §6.1 M1's minor versions in the change log (A-104, X-034)

Where: §6.1. (a) Replace the bullet "- A minor version only adds (§1.6). Each milestone that adds routes, fields or
events bumps the minor version and adds a row here:" with bullet (a). (b) In the table, after the row "| 1.0 | M0 |
2026-12-08 (draft) | First version: the routes marked M0 in 6.4 and the events marked M0 in §7.3 |", insert rows (b).
Text:
(a)
- A minor version only adds (§1.6). Each milestone that adds routes, fields or events bumps the minor version and
  adds a row here; in M1 each slice does, at its first unit that adds one (§1.6, §34.7):

(b)
| 1.1 | M1a | at M1a's exit | The routes marked M1a in 6.4: voices (§21.10); Perform again, the circle, a take's preview and peaks, and exports (§23); NQ details (§22.10); the GPU decisions (§10.9.6, §10.10.5); the first-run checklist (§18.6.7); the Engine room's openings (§33.2.3). The events and topic marked M1a in §7.2–§7.3 (`voice`, `export`; `voices`), and §34.3's events for work items that aren't lines. The fields marked M1a in 6.7, 6.8, 6.12 and 6.16, the settings marked M1a in 6.7, and the error code marked M1a in 6.3 |
| 1.2 | M1b | at M1b's exit | The routes marked M1b in 6.4: imports, projects and chapters, Cast and search (§24); the lexicon and line edits (§25.11); runs, the queue's lists, the checkpoint and the overnight summary (§26); masters and sound (§27.13); storage (§13.14); proof and delivery (§28.12); engine jobs (§34.4); a chapter's flags (§29.15). `dry_run` on a Booth line (§6.9, §25.10). The events and topics marked M1b in §7.2–§7.3 (`project`, `chapter`, `run`, `lexicon`, `job`, `job.progress`, `flag`; `projects`, `project:<id>`), `chapter.progress`'s `run_id`, and `bye`'s reason `restore`. The fields, settings and error codes marked M1b in 6.3, 6.7, 6.12, 6.16 and §18.8.2 |
| 1.3 | M1c | at M1c's exit (M1's) | The routes marked M1c in 6.4: Review (§29.15), approval (§30.7) and NQ calibration (§31.14). The fields marked M1c in 6.16 (ChapterView's `review` and `approval`), `nq_placement` changed while the engine runs (§31.12), and the error codes marked M1c in 6.3 |

---

### §6.3 M1's error codes (X-037, X-189)

Where: §6.3. (a) In the table, after the row "| 415 | `unsupported_media_type` | the body's type isn't the one the
route takes | `{"expected": str}` |", insert rows (a). (b) After the bullet "- Work-item and host errors
(`retry_cap_reached`, `env_not_allowed`, and §8's and §10's codes) reach clients inside views, as `work_item.error` or
a line's `last_error` (6.16), never as HTTP errors.", insert bullets (b).
Text:
(a)
| 400 | `unsupported_format` | M1b: an import's file isn't a format VoxPop reads | §24.4.2 |
| 409 | `voice_not_ready` | M1a: the voice can't be performed on that engine now | §21.10 |
| 409 | `run_active` | M1b: the book already has an active run | §26.3.3 |
| 409 | `narrator_not_ready` | M1b: the book's narrator has no voice ready on its engine | §26.3.3 |
| 409 | `checkpoint_pending` | M1b: the checkpoint isn't approved and none of its span is left to perform | §26.3.3 |
| 409 | `nothing_to_perform` | M1b: no line of the scope is left to perform | §26.3.3 |
| 409 | `checkpoint_not_ready` | M1b: the checkpoint can't be approved yet | §26.7.3 |
| 409 | `disk_low` | M1b: the work would take free space below the `stop` level | §13.10 |
| 409 | `library_unavailable` | M1b: the library can't be reached | §13.6 |
| 409 | `restore_unconfirmed` | M1b: a backup from another database was restored without saying so | §13.14 |
| 409 | `backup_unusable` | M1b: the backup fails its check before a restore | §13.14 |
| 409 | `job_running` | M1b: an engine job of the same kind and scope, or one that excludes it, is queued or running | §34.4 |
| 409 | `job_not_cancellable` | M1b: the engine job is in a step that can't stop | §34.4 |
| 409 | `proof_unavailable` | M1b: a proof asked of a master that was never finished | §28.12 |
| 409 | `proof_not_rerunnable` | M1b: Run proof again on a master that isn't current, or whose proof ran or runs | §28.12 |
| 409 | `timing_map_unavailable` | M1b: the master has no timing map | §28.12 |
| 409 | `chapter_files_not_ready` | M1b: Build chapter files with no deliverable master | §28.12 |
| 409 | `flag_not_acceptable` | M1c: the flag can't be accepted | §29.15 |
| 409 | `approval_refused` | M1c: the approval gate doesn't allow it | §30.7 |

(b)
- M1's codes that reach clients only inside a view, never as an HTTP error, each its section's: the work-item error
  codes `ffmpeg_failed`, `helper_timeout` and `helper_abandoned` (§27.5.3; a chapter file's failed encode included,
  RI-9), `host_start_failed` (§10.9.1) and, for a book line, `text_too_long` (§26.3.2), beside M0's (§12.6.2); an
  engine job's `error.code` (§34.4), such as `approval_refused`, `master_corrupt` and `write_failed` (§30.3.4); and an
  import's failure codes in ImportView's `error` (§24.4.9).
- 409 `conflict`'s `details.reason` values are their routes' (§21.10, §24, §25.11, §26.5, §27.13.7, §29.15, §30.5.1,
  §30.7, §31.15); a client acts on them only where its section says.

---

### §6.4 M1's routes in the index (D1, A-104, X-034)

Where: §6.4's table. (a) Replace the row "| POST | `/api/v1/segments/{segment_id}/renders` | app | M1a | another take
of a line |" with row (a). (b) Replace the rows "| POST | `/api/v1/segments/{segment_id}/circle` | …", "| GET, HEAD |
`/api/v1/takes/{take_id}/preview` | …", "| GET | `/api/v1/takes/{take_id}/peaks` | …", "| GET | `/api/v1/work-items` |
app | M1b | list work items |" and "| POST | `/api/v1/estimates` | …" with rows (b), each in its place. (c) After the
row "| PUT | `/api/v1/events/streams/{stream_id}/topics` | app | M0 | choose a stream's topics (§7.2) |", insert rows
(c), M1's other routes, by slice and family. (d) Replace the sentence after the table, "6.14 lists the route families
that later milestones add.", with sentence (d).
Text:
(a)
| POST | `/api/v1/segments/{segment_id}/perform` | app | M1a | Perform again: another take of a line (§23.3); v1.0's reserved `/renders` is dropped (§1.1.5) |

(b)
| POST | `/api/v1/segments/{segment_id}/circle` | app | M1a | circle a take (§23.5) |
| GET, HEAD | `/api/v1/takes/{take_id}/preview` | app | M1a | the take through the `booth-line` preset (§23.6) |
| GET | `/api/v1/takes/{take_id}/peaks` | app | M1a | a take's waveform peaks (§23.7) |
| GET | `/api/v1/work-items` | app | M1b | list work items, filtered and paged (§26.9.3) |
| POST | `/api/v1/estimates` | app | M1a (waits), M2 (costs) | what an action would wait for and cost (6.12); its M1 action types are §23.9's and §26.3.4's |

(c)
| GET, POST | `/api/v1/voices` | app | M1a | list voices; make one (§21.10) |
| GET, PATCH | `/api/v1/voices/{voice_id}` | app | M1a | one voice; rename, tag, archive, tweaks, derive (§21.10) |
| POST | `/api/v1/voices/{voice_id}/clips` | app | M1a | upload a clip (§21.3) |
| PATCH | `/api/v1/voices/{voice_id}/clips/{position}` | app | M1a | confirm or correct a transcript, make primary, remove, check again (§21.10) |
| GET, HEAD | `/api/v1/voices/{voice_id}/clips/{position}/audio` | app | M1a | a clip's file (§21.10) |
| PUT | `/api/v1/voices/{voice_id}/rights` | app | M1a | the rights record (§21.8) |
| POST | `/api/v1/voices/{voice_id}/preview` | app | M1a | perform the voice's preview line (§21.9) |
| GET, HEAD | `/api/v1/voices/{voice_id}/references/{engine_key}/audio` | app | M1a | an engine record's reference file (§21.10) |
| POST | `/api/v1/takes/{take_id}/exports` | app | M1a | export a take (§23.8) |
| GET | `/api/v1/exports/{export_id}` | app | M1a | one export (§23.8) |
| GET, HEAD | `/api/v1/exports/{export_id}/file` | app | M1a | an export's file (§23.8) |
| POST | `/api/v1/exports/{export_id}/reveal` | app | M1a | Open folder, with the file selected (§23.8) |
| GET | `/api/v1/nq-checks/{check_id}` | app | M1a | one NQ check in full (§22.10) |
| POST | `/api/v1/gpu/versions/decision` | app | M1a | continue after a version change, or re-run the smoke tests (§10.10.5) |
| POST | `/api/v1/gpu/lease/release` | app | M1a | "Release the GPU lease anyway" (§10.9.6) |
| GET, PATCH | `/api/v1/first-run` | app | M1a | the first-run checklist (§18.6.7) |
| POST | `/api/v1/engine-room/opened` | app | M1a | record that the Engine room was opened (§33.2.3) |
| POST | `/api/v1/imports` | app | M1b | upload a manuscript and build its preview (§24.4.12) |
| GET | `/api/v1/imports/{import_id}` | app | M1b | an import's preview (§24.4.12) |
| POST | `/api/v1/imports/{import_id}/confirm` | app | M1b | confirm an import (§24.4.12) |
| POST | `/api/v1/imports/{import_id}/cancel` | app | M1b | cancel an import (§24.4.12) |
| GET, POST | `/api/v1/projects` | app | M1b | list books; make one (§24.2.2) |
| GET, PATCH | `/api/v1/projects/{project_id}` | app | M1b | one book; rename, archive (§24.2.2) |
| GET | `/api/v1/projects/{project_id}/manuscripts` | app | M1b | a book's manuscript revisions (§24.2.2) |
| GET | `/api/v1/projects/{project_id}/chapters` | app | M1b | a book's chapters (§24.2.2) |
| GET, PATCH | `/api/v1/chapters/{chapter_id}` | app | M1b | one chapter; narrate or skip, retitle (§24.5) |
| GET | `/api/v1/chapters/{chapter_id}/blocks` | app | M1b | a chapter's blocks (§24.2.2) |
| GET | `/api/v1/chapters/{chapter_id}/segments` | app | M1b | a chapter's lines, paged (§24.2.2) |
| PATCH | `/api/v1/blocks/{block_id}` | app | M1b | edit a block's text, or one of its lines' manuscript text: a revision (§24.6.4) |
| GET, PUT | `/api/v1/projects/{project_id}/cast` | app | M1b | the book's cast (§24.7.2) |
| GET | `/api/v1/search` | app | M1b | Ctrl+K search (§24.8.2) |
| GET, POST | `/api/v1/lexicon` | app | M1b | lexicon entries; add one (§25.11.1) |
| PATCH | `/api/v1/lexicon/{entry_id}` | app | M1b | change an entry (§25.11.1) |
| POST | `/api/v1/lexicon/impact` | app | M1b | what a save would change (§25.11.1) |
| POST | `/api/v1/lexicon/{entry_id}/preview` | app | M1b | hear an entry (§25.11.1) |
| POST | `/api/v1/lexicon/preview` | app | M1b | hear a fix not yet saved (§25.11.1; RI-14) |
| POST | `/api/v1/segments/{segment_id}/edits` | app | M1b | a line edit (§25.11.2) |
| PATCH | `/api/v1/edits/{edit_id}` | app | M1b | change a line edit (§25.11.2) |
| POST | `/api/v1/chapters/{chapter_id}/perform` | app | M1b | Perform a chapter: a run (§26.3) |
| POST | `/api/v1/projects/{project_id}/perform` | app | M1b | Perform the book: a run (§26.3) |
| GET | `/api/v1/runs` | app | M1b | runs (§26.9.2) |
| GET | `/api/v1/runs/{run_id}` | app | M1b | one run (§26.9.2) |
| POST | `/api/v1/runs/{run_id}/cancel` | app | M1b | cancel a run: the chip's `cancel_run` (§26.5.2) |
| POST | `/api/v1/runs/{run_id}/restart` | app | M1b | perform the lines a cancelled run didn't reach (§26.5.3) |
| POST | `/api/v1/work-items/{work_item_id}/retry` | app | M1b | retry a quarantined item (§26.5.4) |
| GET | `/api/v1/projects/{project_id}/checkpoint` | app | M1b | the 15-minute checkpoint (§26.7.4) |
| POST | `/api/v1/projects/{project_id}/checkpoint/approve` | app | M1b | approve the checkpoint (§26.7.3) |
| POST | `/api/v1/overnight/seen` | app | M1b | mark the overnight summary read (§26.10.2) |
| GET | `/api/v1/chapters/{chapter_id}/renders` | app | M1b | a chapter's masters (§27.13.1) |
| GET | `/api/v1/renders/{render_id}` | app | M1b | one master, its manifest on request (§27.13.2) |
| GET, HEAD | `/api/v1/renders/{render_id}/audio` | app | M1b | a master's FLAC, from its file, with Range (§27.13.3; 6.10) |
| GET | `/api/v1/renders/{render_id}/peaks` | app | M1b | a master's waveform peaks (§27.13.4) |
| GET, PATCH | `/api/v1/projects/{project_id}/sound` | app | M1b | the book's Sound settings (§27.13.5) |
| POST | `/api/v1/chapters/{chapter_id}/master` | app | M1b | master the chapter now: "Try again", "Update master" (§27.13.7) |
| GET, POST | `/api/v1/backups` | app | M1b | backups; Back up now (§13.14) |
| POST | `/api/v1/backups/{name}/restore` | app | M1b | restore a backup (§13.8.3, §13.14) |
| GET | `/api/v1/storage` | app | M1b | disk, sizes, purge, reconcile, mirrors and maintenance (§13.14) |
| POST | `/api/v1/storage/quarantine/delete` | app | M1b | delete quarantined files (§13.14) |
| POST | `/api/v1/storage/superseded-masters/delete` | app | M1b | delete superseded masters' files, by hand (§13.9.5) |
| POST | `/api/v1/storage/check` | app | M1b | the consistency check (§13.14; §12.10.1) |
| GET | `/api/v1/renders/{render_id}/proof` | app | M1b | a master's proof (§28.12) |
| POST | `/api/v1/renders/{render_id}/proof` | app | M1b | Run proof again (§28.2, §28.12) |
| GET | `/api/v1/renders/{render_id}/timing-map` | app | M1b | a master's timing map (§28.12) |
| GET, POST | `/api/v1/projects/{project_id}/chapter-files` | app | M1b | the chapter files with their QA; build them (§28.12) |
| GET | `/api/v1/jobs/{job_id}` | app | M1b | one engine job (§34.4) |
| POST | `/api/v1/jobs/{job_id}/cancel` | app | M1b | cancel an engine job (§34.4) |
| GET | `/api/v1/chapters/{chapter_id}/flags` | app | M1b | a chapter's flags (§29.15) |
| POST | `/api/v1/chapters/{chapter_id}/flags` | app | M1c | mark with X (§29.15) |
| PATCH | `/api/v1/flags/{flag_id}` | app | M1c | accept with a reason, reopen, note (§29.15) |
| GET, POST | `/api/v1/chapters/{chapter_id}/listening` | app | M1c | listening coverage; append heard ranges (§29.15) |
| GET | `/api/v1/chapters/{chapter_id}/qc-sheet` | app | M1c | the QC sheet (§29.14, §29.15) |
| POST | `/api/v1/chapters/{chapter_id}/approve` | app | M1c | approve a chapter (§30.7) |
| POST | `/api/v1/chapters/{chapter_id}/reopen` | app | M1c | reopen an approved chapter (§30.7) |
| GET, POST | `/api/v1/nq/calibrations` | app | M1c | calibrations; start one (§31.14) |
| GET | `/api/v1/nq/calibrations/{calibration_id}` | app | M1c | one calibration (§31.14) |
| PUT | `/api/v1/nq/calibrations/{calibration_id}/targets` | app | M1c | confirm the targets (§31.4) |
| GET | `/api/v1/nq/calibrations/{calibration_id}/next` | app | M1c | the next line to label (§31.14) |
| GET, HEAD | `/api/v1/nq/calibrations/{calibration_id}/items/{position}/audio` | app | M1c | an item's audio (§31.14) |
| POST | `/api/v1/nq/calibrations/{calibration_id}/labels` | app | M1c | label a line (§31.7, §31.14) |
| GET | `/api/v1/nq/calibrations/{calibration_id}/report` | app | M1c | the calibration's report (§31.13) |
| POST | `/api/v1/nq/calibrations/{calibration_id}/measurements/cancel` | app | M1c | stop its measurements (§31.5.4) |
| POST | `/api/v1/nq/calibrations/{calibration_id}/measurements/resume` | app | M1c | resume its measurements (§31.5.4) |
| POST | `/api/v1/nq/calibrations/{calibration_id}/cancel` | app | M1c | cancel the calibration (§31.14) |
| POST | `/api/v1/nq/thresholds/{judge_id}/{version}/approve` | app | M1c | approve a thresholds version (§31.9) |

(d)
6.14 lists the route families that milestones after M1 add.

---

### §6.7 StateView's M1 fields, M1's settings and the properties routes serve (A-101, X-212; QX-4; carry-list D8, D9)

Where: §6.7. (a) In the StateView table, replace the row "| `api_version` | `"1.0"` | |" with row (a1), and after
the row "| `chapters` | list of `chapter.progress` payloads (§7.3) | M1b: chapters with queued or running work; `[]`
before |" insert rows (a2). (b) In the settings table, replace the rows of `nq_placement` and `gpu_guard_decisions`
with rows (b1), and after the row of `llm_stages` insert rows (b2). (c) After the bullet that begins "- `nq_placement`:
*Decided in the M0 build (engine-wiring), owner to review:* it is read once, at engine start.", insert bullets (c).
Text:
(a1)
| `api_version` | string | the API version served (6.1): `"1.0"` in M0, `"1.1"`, `"1.2"` and `"1.3"` from M1's slices (§1.6) |

(a2)
| `first_run` | FirstRunView | M1a: the first-run checklist (§18.6.7) |
| `continue` | ContinueView or null | M1b: the Continue card's content (§26.10.3) |
| `jobs` | list of JobView | M1b: the engine jobs queued or running (§34.4) |

(b1)
| `nq_placement` | `cpu` or `gpu` (§16.4) | `cpu` | where the one NQ judge runs, for every engine (PLAN §6 Rule 2; §16.4); from M1c it changes only as §31.12 says | M0 |
| `gpu_guard_decisions` | §10.13's object | §10.13's | the remembered per-app choices beside another app's models (PLAN §6 Rule 4; §10.8.6). Read-only here; changed by `POST /api/v1/gpu/guard/decisions` | M0; its shape M1a (§10.13) |

(b2)
| `reduce_motion` | §18.3.4 | §18.3.4 | reduced motion in the app (§18.3.4) | M1a |
| `vram_headroom_mb` | §10.13 | §10.13 | VRAM kept spare at every admission (§10.7.3) | M1a |
| `ram_headroom_mb` | §10.13 | §10.13 | WSL RAM kept spare at every load (§10.7.3) | M1a |
| `min_residency_s` | §10.13 | §10.13 | a host's minimum residency before a switch (§10.5.3) | M1a |
| `default_narrator_engine` | §24.7.1 | §24.7.1 | the narrator engine of new books (PLAN §19.20; §24.7.1) | M1b |

(c)
- From M1c, `nq_placement` changes while the engine runs, only as §31.12 says, and its two values are §16.4's
  (carry-list D8): the bullet above holds for M0 and M1a–M1b.
- The internal records `gpu.idle_baseline`, `gpu.wedged_at` and `gpu.versions` (§10.13) are registered from M1a but
  are neither settings nor served here; a patch naming one is 400 `bad_request` (§12.8).
- **Properties** (§12.8 lists every key and its writer) that M1's routes and views serve: `first_run` (FirstRunView,
  §18.6.7), `overnight_summary` (ContinueView, §26.10.3), `last_reconcile` and `last_purge` (StorageView, §13.14),
  `restored_from` (§13.8.3). `normaliser_version` (§25.8) and `engine_room_opens` (§33.2.3) are read by the engine and
  by §33's run record, and no route serves them.

---

### §6.12 M1b's action types and the Estimate's `run` (D1; B-018, B-089)

Where: §6.12. (a) In the action-type table, replace the row "| `chapter.render`, `book.render` | M1b's render routes
(6.14) | M1b |" with row (a). (b) In the field table, after the row that begins "| `blocked` | null, or `{"error",
"message"}` when the action would be refused now", insert row (b).
Text:
(a)
| `chapter.perform`, `book.perform` | `POST /api/v1/chapters/{chapter_id}/perform`, `POST /api/v1/projects/{project_id}/perform` (§26.3.4); `body` adds `chapter_id` or `project_id` | M1b |

(b)
| `run` | M1b: what a Perform would make, for `chapter.perform` and `book.perform` (§26.3.4); null for every other type |

v1.0's reserved `segment.render`, `chapter.render` and `book.render` are dropped (§1.1.5); `wait.pauses`' kind
`render`, which API 1.0 already serves, keeps its name and meaning (§1.1.5).

---

### §6.14 Later route families: M2 and after only

Where: §6.14, its table (from "| Family | Planned paths | M | Owner |" to the row "| Outside clients | `/api/v1/clients`:
the owner issues and revokes tokens | later | 5.3.6 |"); replace it with the table below. Then replace the bullet
"- **Uploads** (M1a+) take `multipart/form-data` or a raw `audio/*` body, with a per-route size limit (413 `too_large`
above it), and are written through §1.8.8's `.part` files." with the bullet given last.
Text:
| Family | Planned paths | M | Owner |
|---|---|---|---|
| Suggestions | `/api/v1/suggestions` | M2 | PLAN §9.1–9.2 |
| Deliveries | `/api/v1/projects/{id}/deliveries` | M2 | §13 |
| Recording | `/api/v1/recording-sessions`, `/api/v1/recordings` (upload) | M3 | §12 |
| Lab | `/api/v1/lab/runs`, `/api/v1/lab/trials`, `/api/v1/listening-copies/{id}/audio` | M4 | PLAN §13 |
| Outside clients | `/api/v1/clients`: the owner issues and revokes tokens | later | 5.3.6 |

M1's families (voices, takes and exports, projects and the manuscript, the lexicon, runs, masters, storage, proof
and delivery, Review, approval and calibration) are built, and 6.4 lists their routes.

- **Uploads** take `multipart/form-data` or a raw body of the route's type, with a per-route size limit (413
  `too_large` above it), and are written through §1.8.8's `.part` files: M1's are a voice's clips (§21.3) and a
  manuscript (§24.4.12), each exempt from 6.2's 1 MiB limit (`raw_body_prefixes`).

---

### §6.16 M1's views and the fields M1 adds to M0's (D2, D11)

Where: §6.16. (a) In the TakeView table, after the row "| `fake`, `mock` | bool | …", insert rows (a). (b) In the
WorkItemView table, after the row "| `error` | `{"code", "message"}` or null | §8's and §10's codes; redacted |",
insert row (b). (c) At the end of §6.16, after the paragraph that ends "**Drain:** `{"leased_sections", "bound_s"}`
(6.6).", add part (c).
Text:
(a)
| `retry_step` | int or null | M1b: the rung of the automatic retry that made it, null for every other take (§26.6.5) |
| `mirror` | §12.6.3's `mirror_state` | M1b: whether the take is backed up in the library (§13.6) |

(b)
| `run_id` | `g_` id or null | M1b: the run that queued it (§26.2.3) |

(c)
**M1's views.** Each is defined, field by field, in the section named; routes and events return the same objects.

| View | What it holds | Defined in | M |
|---|---|---|---|
| VoiceView | a voice: its rights, clips, engine records, preview and setup step | §21.10 | M1a |
| ClipView | one reference clip, its gate and its transcript | §21.10 | M1a |
| NqCheckView | one NQ check in full: words, score, cut plan, pitch, judge, gate and thresholds | §22.10 | M1a |
| ExportView | one export: its file, spec and QA | §23.8 | M1a |
| FirstRunView | the first-run checklist | §18.6.7 | M1a |
| ProjectView | a book | §24.9 | M1b |
| ChapterView | a chapter, with the summaries other sections own: `master` (§27.3.5), `proof` and `delivery` (§28.13), `review` (§29.16), `approval` (§30.8) | §24.9 | M1b; `review` and `approval` M1c |
| BlockView, ManuscriptRevisionView | a block; a manuscript revision | §24.9 | M1b |
| ImportView, ConfirmOutcome | an import's preview; what its confirm would write | §24.4.12 | M1b |
| LineCounts, DroppedEdit | what a manuscript change does to lines and line edits | §24.6.5 | M1b |
| CastView | the book's cast | §24.7.2 | M1b |
| SearchResult | one Ctrl+K result | §24.8.2 | M1b |
| LexiconEntryView, EditView, SpokenPreview | a lexicon entry; a line edit; a spoken text before it is saved | §25.11.3 | M1b |
| Impact | what a lexicon, line or manuscript change would make stale | §25.8 | M1b |
| RunView | a run | §26.9.1 | M1b |
| CheckpointView | the 15-minute checkpoint | §26.7.4 | M1b |
| ContinueView | the Continue card's content | §26.10.3 | M1b |
| RenderView, SoundView | a master; the book's Sound settings | §27.13.6 | M1b |
| ProofView, Difference | a master's proof; one difference | §28.13, §28.6 | M1b |
| TimingMapView | a master's timing map | §28.13 | M1b |
| ChapterFileSetView, ChapterFileRow | the chapter files and their QA | §28.13 | M1b |
| StorageView, BackupView | Settings › Storage's figures; one backup | §13.14 | M1b |
| JobView | an engine job | §34.4 | M1b |
| FlagView, FlagCounts | a Review flag; a chapter's flag counts | §29.16 | M1b |
| ListeningView, PlayRange | listening coverage; a heard range | §29.16, §29.15 | M1c |
| QcSheet | the QC sheet | §29.14 | M1c |
| ApprovalView, ApprovalGate, GateCheck | a chapter's approval; the gate and its checks | §30.8 | M1c |
| CalibrationView, NextItem | an NQ calibration; the next line to label | §31.14 | M1c |

M1's fields on M0's objects are written where those objects are: SegmentView's (§6.16, by §23, §24 and §25),
TakeView's `engine` (§23.4), `retry_step` and `mirror` (above); WorkItemView's `run_id` (above); EngineView's
`manifest`, `role`, `pilot` and `install` (6.8); the Estimate's (6.12); the chip's `run_id` (§18.8.2);
`chapter.progress`'s `run_id` and `work_item.progress`'s optional fields (§7.3).

---

### §7.2 M1's topics (D14)

Where: §7.2. (a) In its table, after the row "| `chapter:<chapter id>` | every line of a chapter (no `take` events) |
M1b |", insert rows (a). (b) Replace the bullet "- A topic matches
`^(booth|segment:s_[0-9a-f]{16}|chapter:c_[0-9a-f]{16}|lab:u_[0-9a-f]{16})$` (§1.2.2's prefixes)." with bullet (b).
Text:
(a)
| `voices` | every voice: its `voice` events and its `prepare_voice` items' `work_item` events | M1a (§21.11) |
| `projects` | every book's `project` events | M1b (§24.9) |
| `project:<project id>` | one book: its `project` and `chapter` events, and the `work_item` events of its chapters' items that aren't lines (`master`, `proof`, a chapter file's `encode`) | M1b (§24.9; §34.3) |

(b)
- A topic matches `^(booth|voices|projects|segment:s_[0-9a-f]{16}|chapter:c_[0-9a-f]{16}|project:p_[0-9a-f]{16}|lab:u_[0-9a-f]{16})$`
  (§1.2.2's prefixes). Which events each topic carries is the defining section's (§21.11, §24.9, §29.16, §34.3), and
  which screen holds which topic is §18.6.11's.

---

### §7.3 M1's events, payloads and notice codes (A-105, X-099)

Where: §7.3. (a) In the first table, after the row "| `render.done` | every stream | a chapter master was built |
state change | M1b |", insert rows (a). (b) In the payload table, replace the row "| `chapter.progress` (M1b) |
`{"chapter_id", "project_id", "counts": {"<segment state>": int}, "eta_s", "updated_at"}` |" with row (b1), and after
the row "| `render.done` (M1b) | `{"render_id", "chapter_id", "project_id"}` |" insert rows (b2). (c) After the
bullet that begins "- In M0, `work_item.progress` marks only an `interactive` item's own GPU section.", insert part
(c).
Text:
(a)
| `voice` | topic `voices` | a voice's rows changed | state change | M1a (§21.11) |
| `export` | every stream | an export's file is in place | state change | M1a (§23.8) |
| `project` | topics `projects`, `project:<id>` | a ProjectView changed | snapshot, per project, 500 ms | M1b (§24.9) |
| `chapter` | topic `project:<id>` | a ChapterView changed, apart from its `progress` | snapshot, per chapter, 500 ms | M1b (§24.9) |
| `run` | every stream | a run was made, or its state, counts, ETA or current chapter changed | snapshot, per run, 500 ms | M1b (§26.9.4) |
| `lexicon` | every stream | a lexicon entry was added, changed, removed or restored | state change | M1b (§25.12) |
| `job` | every stream | an engine job started, changed phase or state, or ended | state change | M1b (§34.4) |
| `job.progress` | every stream | an engine job's counts or ETA | progress, per job, 250 ms | M1b (§34.4) |
| `flag` | topics `chapter:<id>`, `segment:<id>` | a Review flag changed | per flag, 250 ms | M1b (§29.16) |

(b1)
| `chapter.progress` (M1b) | `{"chapter_id", "project_id", "run_id", "counts": {"<segment state>": int}, "eta_s", "updated_at"}`; `run_id` is §26.9.4's |

(b2)
| `voice` (M1a) | `{"voice": VoiceView}` (§21.11) |
| `export` (M1a) | `{"export": ExportView}` (§23.8) |
| `project` (M1b) | `{"project": ProjectView}` (§24.9) |
| `chapter` (M1b) | `{"chapter": ChapterView}` (§24.9) |
| `run` (M1b) | `{"run": RunView}` (§26.9.4) |
| `lexicon` (M1b) | `{"entry", "change", "impact"}` (§25.12) |
| `job` (M1b) | `{"job": JobView}` (§34.4) |
| `job.progress` (M1b) | §34.4's |
| `flag` (M1b) | `{"flag": FlagView}` (§29.16) |

(c)
- **M1's changes to M0's events**, each its section's: `work_item` and `work_item.progress` also go, for the work
  items that aren't lines, to their scope's topic only, and `work_item.progress` gains five optional fields (§34.3;
  M1a); a `take` reaches `booth` streams only for a Booth line, and a run's takes only `segment:` (§7.2 as amended,
  §26.9.4; M1b); `bye` gains the reason `restore` (§13.8.3; M1b); a chapter run's counts and deltas come from memory
  (§7.4 as amended; M1b).
- **Notice codes M1 adds** (the `notice` event's `code`; each section says when and with what `level` and `ref`).
  None is an alert unless §7.7 lists it.

| `code` | Defined in | M |
|---|---|---|
| `voice_reference_failed` | §21.11 | M1a |
| `lease_released` | §10.10.7 | M1a |
| `gpu_paused` with the reason `host_start_failed` | §10.10.7 | M1a |
| `normaliser_updated` | §25.8 | M1b |
| `master_failed` | §27.11.6 | M1b |
| `proof_failed`, `proof_not_run`, `chapter_file_qa` | §28.13 | M1b |
| `disk_low`, `disk_floor`, `library_unavailable`, `mirror_conflict`, `reconcile_found`, `backup_failed`, `maintenance_failed` | §13.16 | M1b |

  M0's `daily_backup_failed` becomes `backup_failed` (§13.8.2). M1's alerts are §7.7's (`run_finished`, `overnight`).

---

### §7.4 M1's events by delivery kind (X-099)

Where: §7.4's first table. (a) After the row "| Snapshot | `chapter.progress` | chapter id | the same, per chapter |",
insert row (a1); after the row "| Progress | `work_item.progress` | work item id | …", insert row (a2); after the row "|
Delta | `segments.delta` | topic | …", insert row (a3). (b) Replace the row "| State change | `bye`, `settings`, `chip`,
`work_item`, `take`, `engine`, `incident`, `render.done` | — | delivered in publish order; never merged, and dropped
only by 7.5 |" with row (b).
Text:
(a1)
| Snapshot | `project`, `chapter`, `run` | project, chapter or run id | the same, per id (§24.9, §26.9.4) |

(a2)
| Progress | `job.progress` | job id | the same, per 250 ms; a `job` event discards its held update (§34.4) |

(a3)
| Delta | `flag` | flag id | merged per flag within 250 ms, the newest FlagView winning, so a proof that opens many flags can't overflow a stream (§29.16) |

(b)
| State change | `bye`, `settings`, `chip`, `work_item`, `take`, `engine`, `incident`, `render.done`, `voice`, `export`, `lexicon`, `job` | — | delivered in publish order; never merged, and dropped only by 7.5 |

---

### §9.5.3 M1's faults in the catalogue (A-108, A-123, A-125, B-160, B-226, B-238, B-232)

Where: §9.5.3, the catalogue table, after its last row "| `asr_hang` | asr | seconds (for ever) | … | a hung CPU
worker |"; insert rows (a). Then, after the paragraph that begins "The fake TTS applies the generate, load and prepare
faults; the fake ASR applies the `asr` ones", insert paragraph (b).
Text:
(a)
| `invent` | generate | §22.11.2 | §22.11.2 (M1a) | §22.11.2 |
| `pitch_jump` | generate | §22.11.2 | §22.11.2 (M1a) | §22.11.2 |
| `pitch_fail` | pitch | §22.11.2 | §22.11.2 (M1a) | §22.11.2 |
| `asr_digits`, `asr_us_spelling`, `asr_roman`, `asr_acronym`, `asr_clock`, `asr_address` | asr | §22.11.2 | §22.11.2, §22.11.3 (M1a) | §22.11.2 |
| `no_device` | load | §10.11.1 | §10.11.1 (M1a) | §8.12.3's start-up failure |
| `no_kernel` | load, or generate | §10.11.1 | §10.11.1 (M1a) | §8.12.3's start-up failure |
| `until` | — (the dispatcher's scope for the line's other faults) | §26.13 | §26.13 (M1b) | §26.13 |
| `hiss` | generate | §28.15.3 | §28.15.3 (M1b) | §28.15.3 |
| `drop_line`, `repeat_line`, `swap_line`, `splice_cut` | master | §28.15.3 | §28.15.3 (M1b) | §28.15.3 |

(b)
M1 adds two stages: `pitch`, the NQ worker's `pitch.track` (§22.11.2; §9.5.2 as amended), and `master`, which only
the master's fake sidecar applies (§28.15.3; §9.5.2 as amended); from M1b the five `asr` faults may also be placed at
`master` (§28.15.3). Each new fault's value range is its defining section's, refused as this section's are. Fault
tokens in an imported manuscript are lifted out at import (§24.11; §9.5.1 as amended).

---

### §9.6.5 The engine-job step delay among the fake seams (D7)

Where: §9.6.5, its table, after the row "| `VOXPOP_FAKE_TIME_SCALE` | 1.0 | … |"; insert this row, and after the
table the sentence given last.
Text:
| `VOXPOP_FAKE_JOB_STEP_S` | 0 | M1b: 0 to 10; wall seconds each engine job sleeps at every progress report, so a test can watch and cancel it (§34.4) |

From M1b, `VOXPOP_FAKE_TIME_SCALE` also scales a master's debounce, its 5-minute retry and the voice-noise check's
cache (§27.16).

---

### §9.6.6 Every crash point, by writer (B-232, X-119)

Where: §9.6.6, at its end, after the paragraph "A section adds its points with `faults.register_crash_point`. An
unknown point or a bad count stops the engine at start-up (`VP_ERROR` `startup`)." and after the paragraphs and
tables that A3's, A5's, A6's and A7's §9.6.6 blocks add; add this part. It is the index the blocks above feed: each
writer's points, where each falls and what a crash there leaves are its section's.
Text:
**M1's crash points** (M1a–M1c). Two writers that no block above lists add theirs at the points §13.5.1 gives the
take writer's:

| Point | Where |
|---|---|
| `asset.part_written` (M1a) | an asset's file and sidecar `.part` written, fsynced and hashed, before its `asset` intent: a clip upload (§21.3) or a reference derivation (§21.6) |
| `asset.file_placed` (M1a) | the asset's files renamed into the library, before the transaction |
| `asset.in_transaction` (M1a) | inside the asset's transaction, after its writes, before `COMMIT` |
| `asset.committed` (M1a) | after `COMMIT`, before its events |
| `export.part_written` (M1a) | an export's file and sidecar `.part` written, fsynced and hashed, before its `export` intent (§23.8 step 4): a take export, or a chapter file (§28.10.4) |
| `export.file_placed` (M1a) | the sidecar and then the file renamed over the placeholder, before the transaction (§23.8 step 4) |
| `export.in_transaction` (M1a) | inside §23.8 step 5's transaction, after its writes, before `COMMIT` |
| `export.committed` (M1a) | after `COMMIT`, before the `export` event (§23.8 step 6) |

Every crash point, by writer:

| Writer | Points | Defined in | M |
|---|---|---|---|
| a take | `take.part_written`, `take.file_placed`, `take.in_transaction`, `take.committed` | §13.5.1 (above) | M0 |
| an asset (clip, derived reference) | `asset.*` (above) | §21.3, §21.6; recovery §13.5.2 | M1a |
| an export (take export, chapter file) | `export.*` (above) | §23.8, §28.10.4 | M1a |
| an engine job | `job.started`, `job.step_committed`, `job.before_commit` | §34.4 | M1b |
| an import's confirm | `import.source_placed`, `import.committed` (with `job.before_commit`) | §24.11 | M1b |
| a lexicon save; a line edit | `lexicon.in_transaction`; `edit.in_transaction` (a `rederive` job: `job.before_commit`; a normaliser upgrade: `job.step_committed`) | §25.14 | M1b |
| a Perform | `run.in_transaction`, `run.committed` | §26.13 | M1b |
| a master | `master.part_written`, `master.file_placed`, `master.in_transaction`, `master.committed` | §27.11.7 | M1b |
| a mirror | `mirror.part_written`, `mirror.file_placed`, `mirror.in_transaction`, `mirror.committed` | §13.6 | M1b |
| a chapter proof | `proof.file_placed`, `proof.in_transaction`, `proof.committed` | §28.9 | M1b |
| an approval | `approve.part_written`, `approve.file_placed`, `approve.in_transaction`, `approve.committed` (inside the `approve` job) | §30.3, §30.10 | M1c |

§9.11's test 6 kills the engine once at every point of this index (`test_fault_engine_killed.py`), and each section's
tests check what its points leave.

---

### §12.6.2 Work-item kinds, reasons, wait reasons and error codes in M1 (D3, D5, D7)

Where: §12.6.2. (a) In the transition table's row "| `queued` | `waiting` | it can't be dispatched yet, and
`wait_reason` says why (an open list: `host_switch`, `lease`, `backoff`, `backpressure`, `lane_paused`, `disk_low`,
`library_unavailable` and so on). …", replace the words "(an open list: `host_switch`, `lease`, `backoff`,
`backpressure`, `lane_paused`, `disk_low`, `library_unavailable` and so on)" with "(an open list, below)". (b) In the
paragraph that begins "`done`, `failed`, `cancelled` and `quarantined` are final", replace its last sentence, "Every
item's `reason` says why it exists (an open list: `perform` for a Booth line, §6.9; `nq_check` and `mirror` for the
items a take brings, §12.7 item 3; later `render_chapter`, `render_book`, `nq_retry`, `owner_retake`, `lab`, `canary`
and so on).", with the sentence (b). (c) At the end of §12.6.2, after the paragraph (b) completes, add the tables (c).
Text:
(b)
Every item's `reason` says why it exists, from the open list below.

(c)
**Kinds used in M1** (all schema v1's, §12.4.6, so no CHECK changes; §34.3 says which are long jobs):

| Kind | What it does | Defined in | M |
|---|---|---|---|
| `generate` | makes one take of a line: a Booth line, Perform again, a run's line, a retry, a preview | §23.2, §23.3, §26.3, §26.6, §21.9, §25.6.4 | M0; M1a–M1b |
| `check` | judges a take with gate v1 | §22.2 | M0; gate v1 M1a |
| `prepare_voice` | a clip's gate or transcript, or a reference derivation | §21.11 | M1a |
| `encode` | a take export, or a chapter file with its QA | §23.8, §28.10.4 | M1a; M1b |
| `master` | assembles and masters a chapter; its `params_json.triggers` and `result_json` outcomes are §27.3.2's and §27.3.3's | §27.3.2 | M1b |
| `proof` | transcribes one window of a master for its proof | §28.4.3 | M1b |
| `mirror` | copies a take into the library | §13.6 | M0 (paid takes); M1b |
| `score` | one calibration measurement | §31.5.3 | M1c |
| `canary` | the canary after an incident | §10.9 | M0 |

**Reasons** (`work_items.reason`, an open list; the database layer validates it against this table, §12.3 rule 8):

| Reason | Kind | Why it exists | Defined in | M |
|---|---|---|---|---|
| `perform` | `generate` | a Booth line's first take (RI-13) | §6.9, §23.2 | M0 |
| `owner_retake` | `generate` | Perform again, R, "Re-take with neighbours", the editor's re-take | §23.3, §29.13 | M1a |
| `voice_offer` | `generate` | Perform again in a voice other than the line's | §23.3, §29.13.5 | M1a |
| `voice_preview` | `generate` | a voice's preview line | §21.9 | M1a |
| `voice_clip` | `prepare_voice` | a clip's decode and gate | §21.11 | M1a |
| `voice_transcript` | `prepare_voice` | a clip's Whisper check | §21.11 | M1a |
| `voice_reference` | `prepare_voice` | a reference derivation | §21.11 | M1a |
| `take_export` | `encode` | a take export | §23.8 | M1a |
| `nq_check` | `check` | a take's check, which every take brings | §12.7 item 3; §22.2 | M0 |
| `mirror` | `mirror` | a take's library copy | §12.7 item 3; §13.6 | M0 |
| `canary` | `canary` | the canary | §10.9 | M0 |
| `perform_chapter`, `perform_book` | `generate` | a run's first takes, by what was asked | §26.3.2 | M1b |
| `nq_retry` | `generate` | an automatic retry on the ladder | §26.6 | M1b |
| `lexicon_preview` | `generate` | a lexicon preview line | §25.6.4, §25.11.1 | M1b |
| `remaster` | `master` | a chapter's master, built or built again | §27.3.2 | M1b |
| `proof` | `proof` | a master's proof windows | §28.4.3 | M1b |
| `chapter_files` | `encode` | Build chapter files | §28.10.4 | M1b |
| `nq_calibration` | `score` | a calibration's measurements | §31.5.3 | M1c |
| `lab` | Lab kinds | Lab runs | PLAN §13 | M4 |

v1.0's `render_chapter` and `render_book` are dropped (§1.1.5). An owner's retry of a quarantined item keeps the
item's reason (§26.5.4).

**Wait reasons** (`work_items.wait_reason`, an open list):

| Wait reason | Defined in | M |
|---|---|---|
| `host_switch`, `lease`, `backoff` | §10.5 | M0 |
| `lane_paused` | §6.9, §10.5.6 | M0 |
| `backpressure` | §26.4.3 | M1b |
| `disk_low` | §13.10 | M1b |
| `library_unavailable` | §13.6 | M1b |

**Error codes M1 adds** (`work_items.error_code`, an open list beside §8's, §10's and §13.5's; they reach clients in
views only, §6.3): `ffmpeg_failed`, `helper_timeout` and `helper_abandoned` (§27.5.3, for every job of the ffmpeg
runner; RI-9), `host_start_failed` (§10.9.1), and `text_too_long` for a book line whose spoken text passes its
model's limit at dispatch (§25.9.7, §26.3.2).

---

### §19 M1's modules: the map's planned rows, and a letter for ChapterStream ports (X-138, X-220)

Where: §19's opening. (a) After the paragraph that ends "and lists the UI and launcher modules, which the first
version summarised by folder.", insert paragraph (a). (b) In the bullet that begins "- **Origin** uses §2.1's
letters", after the sentence "**G** a generated file.", insert sentence (b).
Text:
(a)
M1 adds the rows marked M1a, M1b or M1c in §19.1–§19.7. They are planned: each names the section that defines the
module, and each slice's exit checks its rows against the tree as built (§34.7), as v1.1 checked M0's. A module whose
name no feature section fixed is named here, *decided here* so §19 can list it; its section may rename it, and the
row follows (RI-20). Each row's Unit is filled in from `docs/build/m1-units.json` once the unit split has run.

(b)
**C** (M1+) marks a module that ports ChapterStream code under a §32 row; its docstring names the source path at the
pinned commit and each deliberate change (§2.2 rules 6–8). *Decided here:* a letter of its own, because §2.1's
letters describe LyreBird's code, and a ported module must be findable from the map as well as from §32.

---

### §19.1 M1's engine modules (`engine/voxpop_engine/`)

Where: §19.1, after its table's last row "| `worker_client.py` | the engine-side client of one host process
(`WorkerClient`): … | A |  | §3.2, §8.2, §8.11.2, §8.12.2, §8.13 | worker-client |"; add the two tables below after the
table.
Text:
**New in M1** (Unit: from `m1-units.json`):

| Module | Responsibility | Origin | W | Defined in | M |
|---|---|---|---|---|---|
| `voices.py` | voice records: the voice, its rights, its per-engine records and their states, the preview line; VoiceView and ClipView | N |  | §21.2, §21.7–§21.10 | M1a |
| `clips.py` | the clip gate, the transcript check's comparison, the primary clip and the composite reference with its derivation | C |  | §21.4–§21.6 (port SB2, SB3) | M1a |
| `routes/voices.py` | the voices routes | N |  | §21.10 | M1a |
| `nq_align.py` | gate v1's comparison: alignment, the variant passes and the score; also the chapter-scale comparison the proof calls | C |  | §22.4, §22.6.2; §28.5.1 (port NQ1–NQ4) | M1a |
| `excise.py` | gate v1's cut plan, numpy only | C |  | §22.5 (port ED1–ED3, ED5, ED6) | M1a |
| `chain.py` | the one audio chain module: its step vocabulary and its presets (`booth-line`, `chapter-master`, `chapter-mp3`, `chapter-line`), shared by previews, exports and masters | N |  | §27.4; §23.6 | M1a |
| `ffmpeg.py` | the one ffmpeg and ffprobe runner, as a CPU helper with per-job timeouts | N |  | §27.5; §3.3 | M1a |
| `exports.py` | the export writer that take exports and chapter files share: the name claim, the encode, its QA hook, the placing and the transaction; LyreBird's format table, tag helpers and ffprobe check (§2.2's row) | A |  | §23.8; §28.10.4 | M1a |
| `mp3check.py` | the MP3 frame walker, standard library only | N |  | §28.11.2 (RI-21) | M1a |
| `jobs.py` | engine jobs: the runner, JobView, one-at-a-time and the forgetting of ended jobs | N |  | §34.4 | M1b |
| `routes/jobs.py` | the engine-job routes | N |  | §34.4 | M1b |
| `projects.py` | book, chapter and narrator records; ProjectView, ChapterView, CastView | N |  | §24.2, §24.7, §24.9 | M1b |
| `imports.py` | the import store, the read and confirm jobs, the confirm transaction | N |  | §24.4 | M1b |
| `manuscript_read.py` | format detection, the readers for TXT, MD, DOCX, RTF, ODT and PDF, and the reading helper's entry point | C |  | §24.4 (port T1–T8, rewritten) | M1b |
| `epub_read.py` | the EPUB reader | N |  | §24.4 (T11) | M1b |
| `text_repair.py` | mojibake, invisible characters, broken lines, unhyphenation | C |  | §24.4 (T9) | M1b |
| `chapter_split.py` | debris removal, the contents page, the heading-style splitter, titles and the author | C |  | §24.4 (T12–T18) | M1b |
| `manuscript.py` | revisions, the block diff, line matching, the edit transaction, the counts a change answers | N |  | §24.6 (R2) | M1b |
| `search.py` | Ctrl+K search over lines, takes, voices and books | N |  | §24.8 (F1) | M1b |
| `routes/projects.py`, `routes/imports.py`, `routes/search.py` | the projects, chapters, blocks, cast, imports and search routes | N |  | §24.2.2, §24.4.12, §24.5, §24.6.4, §24.7.2, §24.8.2 | M1b |
| `spoken.py` | the derivation of a spoken text, protected spans, the word map, `lexicon_sha256` | C |  | §25.2, §25.3 | M1b |
| `normaliser.py` | `spoken-en-gb-1`'s rules, word lists and `NORMALISER_VERSION` | C |  | §25.4 (N1–N12) | M1b |
| `lexicon.py` | lexicon entries, matching, precedence, seeds, previews, re-deriving and the impact count | C |  | §25.6, §25.8 (L1–L5) | M1b |
| `segmenter.py` | `lines-en-1`: sentences, quotations, packing and clause points, `SPLITTER_VERSION` | C |  | §25.9 (S1–S4) | M1b |
| `routes/lexicon.py` | the lexicon and line-edit routes | N |  | §25.11 | M1b |
| `runs.py` | runs and Perform, cancel and restart, the retry ladder, backpressure, the checkpoint, the ETA, the in-memory counters behind RunView and `chapter.progress`, finished runs and the overnight summary | N |  | §26.2–§26.10 | M1b |
| `routes/runs.py` | the runs, work-item list and retry, checkpoint and overnight routes | N |  | §26.5, §26.7.3, §26.7.4, §26.9, §26.10.2 | M1b |
| `mastering.py` | when a chapter is mastered (`touch_cx`), the manifest and timeline, clips from takes, assembly, the bed, the mastering chain's run, measured targets and writing a master | N |  | §27.3, §27.6–§27.12 | M1b |
| `routes/masters.py` | the masters and Sound routes | N |  | §27.13 | M1b |
| `chapter_align.py` | the one chapter-scale alignment, pure | N |  | §28.4.6–§28.6 | M1b |
| `proof.py` | the proof runner: its work items, window files, result transaction and flags | N |  | §28.2, §28.4, §28.7, §28.9 | M1b |
| `timing.py` | the timing map, and take time to master time, pure | C |  | §28.8 (TM2–TM5) | M1b |
| `encode.py` | chapter files: the `chapter-mp3` preset's encode item | N |  | §28.10 | M1b |
| `qa.py` | pre-delivery QA on the decoded files and on the set | N |  | §28.11 | M1b |
| `fake_master.py` | the master's fake sidecar, window sidecars and the master-stage faults; fake mode only | N |  | §28.15 | M1b |
| `routes/delivery.py` | the proof, timing-map and chapter-files routes | N |  | §28.12 | M1b |
| `mirror.py` | the `io` runner and its mirror items | N |  | §13.6 | M1b |
| `reconcile.py` | reconcile in two parts, its report, and deep verify | N |  | §13.7 | M1b |
| `maintenance.py` | the 6-hourly maintenance loop, its parts and the purge | N |  | §13.9.3, §13.9.4 | M1b |
| `routes/storage.py` | the backups and storage routes | N |  | §13.14 | M1b |
| `review.py` | Review's vocabularies, the flag rules, places, piece keys and coverage, and the QC sheet | N |  | §29.17 | M1c (the flag rules M1b) |
| `routes/review.py` | the flags, listening and QC-sheet routes | N |  | §29.15 | M1b (flags list); M1c |
| `approval.py` | the approval gate, the `approve` job, the frozen copy, pending changes and reopening, `done_when` | N |  | §30.1 | M1c |
| `routes/approval.py` | the approve and reopen routes | N |  | §30.7 | M1c |
| `calibration.py` | NQ calibration: the set, the build and report jobs, measurements, labels, figures, threshold versions, the floor and the placement switch | C |  | §31 (NQ12, NQ15) | M1c |
| `plants.py` | the plant generator (§17.4's, moved) with §31.3.4's master faults | N |  | §31.3, §17.4 | M1c |
| `nqstats.py` | the statistics calibration and the probes share | N |  | §31.8 | M1c |
| `routes/calibration.py` | the calibration routes | N |  | §31.14 | M1c |

**M0 modules M1 changes** (each change is its section's):

| Module | What M1 adds | Defined in |
|---|---|---|
| `__main__.py` | the stored library read before the database opens, the Booth made at the open, reconcile after recovery and the maintenance loop | §4.3, §4.5, §13.7, §13.9.4 |
| `admission.py` | the headroom settings; RAM measured per model; loads in progress reserved | §10.7.3, §10.7.4 |
| `arbiter.py`, `host_pool.py` | production requests from runs, grouping by engine and voice, passes, learned `expected_s` | §10.4.1, §10.5.1, §10.6.1 |
| `audio.py` | its peaks stay §13.4.5's format for takes; the preview stream gives way to `chain.py` (§23.6) | §13.4.5, §23.6, §23.7 |
| `backup.py` | manual, approval and prerestore backups, one at a time, and restore as an engine job | §13.8 |
| `chip.py` | a run's rows and `run_id`, the lane's new pauses, "Release the GPU lease anyway" | §18.8 |
| `db.py` | migrations 2 and 3; `APP_VERSION` is `config.VERSION` | §1.6, §12.9.7, §12.9.8 |
| `dbcheck.py` | the consistency checks for runs, checkpoints, timing maps and calibration; the `perf_stats` sentinel skipped | §12.10.1 |
| `disk.py` | disk levels during a run | §13.10 |
| `events.py`, `wiring.py` | M1's topics, the per-id snapshot and per-flag deliveries, and the in-memory path for chapter runs | §7.2–§7.4, §24.9, §29.16 |
| `evidence.py`, `incidents.py`, `guard.py`, `foreign_apps.py` | the version record stored, a host's start-up failure, the last-action record, one notification per alert, unmatched compute contexts, RoboStock's row | §10.8–§10.10 |
| `fake_asr.py`, `fake_tts.py`, `faults.py` | the fake pitch tracker and the written forms; M1's faults, stages and crash points | §22.11, §28.15, §9.5.3, §9.6.6 |
| `helpers.py`, `lifecycle.py` | M1's CPU helpers (ffmpeg, ffprobe, the manuscript reader) and their role in the start-up sweep | §3.3, §10.4.8 |
| `library.py` | the placeholder claim for human-named library files | §13.4.1 |
| `nq.py` | gate v1 beside gate v0, its check rows and thresholds versions | §22.7, §22.8 |
| `nq_worker.py`, `protocol.py`, `registry.py` | `pitch.track`, a model with no weights of its own, the measured manifest read where it ships | §8.5–§8.7, §22.3, §15.8 |
| `recovery.py` | the appliers of `asset`, `export`, `render` and `mirror` intents | §13.4.4, §13.5.2 |
| `records.py` | voices made through New voice, books' base seeds | §21.2, §24.2 |
| `routes/booth.py` | Perform again, the circle, a take's preview and peaks, exports, an NQ check's details | §22.10, §23 |
| `routes/gpu.py` | the version decision and "Release the GPU lease anyway" | §10.9.6, §10.10.5 |
| `routes/state.py` | StateView's M1 fields, the first-run checklist, the Engine room's openings | §6.7, §18.6.7, §33.2.3 |
| `routes/__init__.py` | registers M1's route modules | §6.4 |
| `scheduler.py` | runs' items, the `cpu` lane's two slots, backpressure, voices on items, quarantined retries | §23.2, §26.4–§26.6 |
| `settings.py` | the registry's three kinds of key, an unknown key logged once, M1's settings and properties | §12.8 |
| `states.py` | staleness by cast, a run's end | §12.6.1, §26.2.2 |
| `takes.py` | the engine block, `patch_set`, the encode-gain rule | §22.6, §23.4 |
| `views.py` | M1's views | §6.16 |
| `backends/chatterbox.py`, `gpu_worker.py` | real-mode presets, voices prepared from references, the engine block in `done` | §21.7, §23.4 |

---

### §19.2 The pitch tracker's adapter (`engine/voxpop_engine/backends/`)

Where: §19.2, after its table's last row "| `backends/faster_whisper.py` | the NQ judge's adapter: … | N | W | §8.15,
§14.9, §16.1–§16.4 | backend-faster-whisper |"; insert this row.
Text:
| `backends/librosa_pyin.py` | M1a: the NQ worker's pitch tracker for `pitch.track` (librosa's pYIN), which imports librosa and scipy only inside its `load` | C | W | §22.3; §8.7.9 (port NQ6) | (from `m1-units.json`) |

---

### §19.5 M1's tools (`tools/`)

Where: §19.5, after its table's last row "| `tools/lyrebird_patch.sh` | … | N | §11.4 | lb-patch-lease |"; insert these rows.
Then replace the row of `tools/make_fixture_db.py` with the row given last.
Text:
| `tools/db_upgrade_check.py` | M1a: the live-backup upgrade check, run on a copy of a backup at each slice's exit | N | §9.12, §12.10.2 | (from `m1-units.json`) |
| `tools/export_review_vocab.py` | M1c: writes `ui/src/review/vocab.json` from §29.3's vocabularies, with `--check` | N | §29.3, §29.17 | (from `m1-units.json`) |
| `tools/nq_fixtures.py` | M1c: writes a calibration's labelled lines as §16.10's fixtures | N | §31.16 | (from `m1-units.json`) |
| `tools/m1_acceptance.py` | M1: the acceptance run's record and its checks | N | §33.2 | (from `m1-units.json`) |
| `tools/make_picture.ps1` | a picture from your ComfyUI, made by hand on an idle card; built only when a screen first needs a picture (QX-5) | N | §18.5.6; §0 rule 1 | — |
| `tools/make_fixture_db.py` | saves a slice's or milestone's exit fixture database (`--milestone m0`, `m1a`, `m1b`, `m1`) | N | §9.12, §12.10.2 | fixture-db; M1's scenarios from `m1-units.json` |

`tools/gpu_window.py` gains M1's windows 3–5 (§17.9–§17.11), and `tools/nq_probe.py` stops writing `nq_placement` in
M1c (§17.1).

---

### §19.7 M1's UI modules (`ui/src/`)

Where: §19.7, after its table's last row "| `assets/fonts/` | … | N | §18.4 | ui-fonts |"; insert these rows.
Text:
| `kit/Waveform.tsx`, `kit/TakeCard.tsx`, `kit/ListRow.tsx`, `kit/Disclosure.tsx`, `kit/DropZone.tsx`, `kit/Menu.tsx`, `kit/Rail.tsx`, `kit/KeyboardHelp.tsx`, `kit/Placeholder.tsx` | M1a: M1's primitives | N | §18.7.1 | (from `m1-units.json`) |
| `kit/VirtualList.tsx`, `kit/Breadcrumb.tsx`, `kit/SearchPalette.tsx` | M1b: M1's primitives | N | §18.7.1 | (from `m1-units.json`) |
| `shell/routes.ts` | M1a: hash routes and sub-routes, rooms and key scopes | N | §18.6.2 | (from `m1-units.json`) |
| `lib/words.ts` | M1a: one words table for every work-item status, line state and reason | N | §18.6.10 | (from `m1-units.json`) |
| `state/liveMark.ts` | M1b: the stores' shared race guard, moved from `state/booth.ts` | A | §24.1 | (from `m1-units.json`) |
| `state/projects.ts`, `state/imports.ts` | M1b: the stores for books, chapters, lines and imports | N | §24.1 | (from `m1-units.json`) |
| `screens/booth/` | M1a: the Booth room, its take cards and the Engine room's content | A | §23.10, §23.11 | (from `m1-units.json`) |
| `screens/voices/` | M1a: the Voices room and New voice (folder named here, RI-20) | N | §21.12 | (from `m1-units.json`) |
| `screens/first-run/` | M1a: the first-run checklist page (folder named here, RI-20) | N | §18.6.7 | (from `m1-units.json`) |
| `screens/projects/` | M1b: the Projects room, the book page, the import preview, the Script and Cast steps | C | §24.1, §24.3 | (from `m1-units.json`) |
| `screens/perform/` | M1b: the Perform step and the checkpoint screen (folder named here, RI-20) | N | §26.11 | (from `m1-units.json`) |
| `screens/deliver/` | M1b: the Deliver step | N | §28.14 | (from `m1-units.json`) |
| `screens/review/` | M1b–M1c: the Review step and its parts, the proof panel (`ProofPanel.tsx`, M1b) and the approval controls (`Approval.tsx`, M1c) | C | §29.17, §28.14, §30.9 | (from `m1-units.json`) |
| `review/` | M1c: Review's plain `.ts` logic (`listenLog.ts`, `textSync.ts`, `triage.ts`, `playheadMap.ts`) and `vocab.json` | N | §29.17 | (from `m1-units.json`) |
| `screens/calibration/` | M1c: the labelling view, the targets panel and the report (folder named here, RI-20) | N | §31.6, §31.13 | (from `m1-units.json`) |

M1 also changes M0's `App.tsx` (the real drawer, M1's rooms), `shell/TopBar.tsx` and `shell/title.ts` (tabs,
breadcrumb, Search), `shell/SettingsDrawer.tsx` (M1's sections, §18.9.4), `lib/keyboard.ts` (scopes, §18.10),
`lib/motion.ts` (§18.3.4), `lib/notify.ts` (§18.6.5), `state/live.ts` (topics per screen, §18.6.11), `audio/player.ts`
(master sources and the rate, §29.17), `kit/Badge.tsx` (check badges, §18.7.3), `kit/Overlay.tsx` (the window-sized
Modal, §18.7.1) and `kit/icons.ts` (M1's icons, §18.5.5). `ui/mock/` gains the room scripts and the `walkthrough`
book (§18.11.3), and `ui/e2e/` M1's suites, `acceptance.e2e.ts` among them (§33.3).

---

### §20 The status of v2 draft 1

Where: §20, after the paragraph that begins "**Status (v1.1).**" and ends "Every decision below was taken while the
owner was away: owner to review."; insert this paragraph.
Text:
**Status (v2 draft 1).** v2 draft 1 (2026-12-23) adds M1's sections §21–§34 and writes M1's changes into §0–§20,
from the M1 brief (`docs/build/m1-planning/inputs/INDEX.md`). It was written while the owner was away, who asked for
sensible decisions that can be fixed later: every owner question the brief asks is written to its default and marked
where its rule is stated (§20.5), and every choice the plan left open is marked "*Decided here:*" (§20.4). No M1 code
starts until the owner has reviewed these sections and M1's unit plan (§34.1).

---

### §20.1 The open questions M1 answers

Where: §20.1's table: replace the rows numbered 2, 7, 9, 11, 12, 14 and 17 with the rows below, in their places.
Text:
| 2 | `estimate_id` is a new kind of identifier, which §1.2's tables don't list yet. | §6.12 | **Answered** (v2 draft 1): §1.2.2's table of entities without an id lists it with M1's other in-memory ids, `imp_` and `job_`. |
| 7 | Whether VoxPop ever ports voice conversion. | §15.2 | **Answered for M1** (v2 draft 1), owner to review: M1 ports none, and §32 drops ChapterStream's `tools/rvc_server` (§32.4 row 63, for your sign-off in §32.8); a later milestone that wants voice conversion adds it through PLAN. |
| 9 | Are a host's RAM figures (`rss_load_peak_mb`, `rss_steady_mb`) keyed by model, as §10.7.4 says, or by engine, as §12.4.6's table has them? | §10.7.4, §12.4.6 | **Answered** (v2 draft 1): by engine and model (§10.7.4), and §12.4.6's table follows. |
| 11 | Should a CUDA error that isn't sticky, such as "no kernel image is available for execution on the device" (an architecture mismatch), be a `load` failure rather than a fatal error and a device incident? | §8.12.3, §10.9.1 | **Answered** (v2 draft 1), owner to review: yes; a host that fails to start fails the load or the line with its reason, opens no device incident and counts towards no breaker (§8.12.3, §10.9.1; QA-8). |
| 12 | §10.9.6 lets the owner "Release the GPU lease anyway (§6)" after a wedge, but §6 has no such route and M0 builds none. | §10.9.6 | **Answered** (v2 draft 1): `POST /api/v1/gpu/lease/release` (§10.9.6; M1a). |
| 14 | `exaggeration` passes §17.7's pace metrics but not its style metrics (F0 spread, energy range): should it count as a pace control? | §15.8, §17.7 | **Answered** (v2 draft 1), owner to review: no; it stays hidden until its test is re-run on your voice, and the Engine room says why (§23.10; QA-1, QA-2). |
| 17 | Generated audio over full scale: window 1 found 46 of 114 `golden_a` and 11 of 30 `golden_b` renders at or past ±1.0, and window 2's Chatterbox V3 `p01` peaked at 1.0. A take over full scale gets §13.4.5's `encode_gain`, a QC flag that makes gate v0's verdict `listen` (§16.5). Should M1's take path add a limiter or peak normalisation? | §13.4.5, §15.10 | **Answered** (v2 draft 1), owner to review: no; an encode gain alone never makes a take Listen, and levels are set by the `booth-line` preset and by mastering (§22.6.7, §23.6, §27.9; QA-9). |

---

### §20.2 Entries whose markers M1 replaces

Where: §20.2's index. For each entry whose "*Decided here:*" sentence an M1 block replaces or rewords, remove the
entry, or reword it as its section now reads (RI-29). Known: §1.2.2 (two free letters become one, A10's §1.2.2 block),
§7.7 (A5's §7.7 blocks), §10.7.3 (A5's §10.7.3 block), §13.9.1 (A6's §13.9.1 block: the QB-15 marker replaces the 1 h
purge, and §20.4 and §20.5 index it) and §18.6.5 (A3's §18.6.5 block). Then correct the count in §20.2's opening
("This index gives all 185").
Text:
(no new text: the entries named above are removed or reworded in place)

---

### §20.4 Decisions taken in v2 draft 1 (M1)

Where: §20, at its end, after §20.3 (its last table, under "#### PLAN (4)"); add this sub-section.
Text:
### 20.4 Decisions taken in v2 draft 1 (M1)

Each "*Decided here:*" marker in §21–§34 and in M1's changes to §0–§20 is a choice v2 draft 1 made where PLAN and the
M1 brief left it open, with its reason. Each "*Default adopted (<id>), owner to review:*" marker states a rule that
rests on the default of one of the brief's owner questions (§20.5), and each "*PLAN § followed (<id>), owner to
decide:*" marker a rule where PLAN overrides a question's default, with the recommended change beside it (§34.8).
This index gives all 332 (283 decided here, 47 defaults adopted, 2 PLAN followed), each with its marker's
sentence, by section, from the drafts of 2026-12-23 (generated by the registry's second pass; a long entry is cut
and ends "…"). Markers that v1.1 already had are §20.2's and §20.3's. Every decision here was taken while the owner
was away: owner to review. A unit that settles a point SPEC leaves open records it as "*Decided in the M1 build
(<unit>), owner to review:*", and each slice's exit adds those here (§34.7 row 9).

**§0 Ground rules** (1)

- §0 rule 1: *Decided here:* a hand-run `tools/` script is the one VoxPop code that may call another app's service, and only ComfyUI's, to make a picture.

**§1 Conventions** (6)

- §1.1.5: *Decided here:* *perform* is the code name for making takes, as it is the UI's word, and *render* means a master only (§1.2.2's `r`, §7.3's `render.done`).
- §1.2.2: *Decided here:* a letter follows the entity's name where it is free (`p`roject, `t`ake, `v`oice), and later entities take the rest.
- §1.2.2: *Decided here:* the three in-memory ids (`est_`, `imp_`, `job_`) are not record ids: their prefixes are longer than one letter, so they can never collide with §1.2.1's grammar, and none is ever stored or survives a restart (§20.1's question 2 is answered so).
- §1.2.2: *Decided here:* schema v1's model (§12.4) with two additions, runs and timing maps.
- §1.6: *Decided here:* the database rows and sidecars each exit's build writes then name the slice that wrote them.
- §1.6: *Decided here:* M0's export wrote the app version there (`0.0.1`), which would make every patch release a change to the API's document.

**§2 Repository layout and ownership** (1)

- §2.2: *Decided here:* both port ledgers' citations hold at `1f8bd78`; ChapterStream's HEAD has since moved (`474fdc7`, 2026-12-23 01:55 UTC), changing three of the cited files (`backend/routers/stories.py`, `backend/services/epub_export.py` and `frontend/components/story/ChaptersTab.tsx`), so a pinned …

**§6 HTTP API v1** (2)

- §6.8: *Decided here:* the checklist shows each engine's health, size and setup command, and no install before M4a.
- §6.12: *Decided here (M1a), replacing the M0 build's host bounds:* the button then says "up to about…" for `bounds` and names the wait with no time for `none` (§23.9), so a timeout is never shown as a wait

**§7 Events (SSE)** (2)

- §7.7: *Decided here:* keyed by the moment it is raised, as `run_finished` is, so two summaries in one UTC day each get their alert under the 24-hour rule above; M0's `alert_key` builds `overnight:<YYYYMMDD>` (`evidence.py:1345-1346`)
- §7.7: *Decided here:* the surface is fixed when the alert is raised, so the launcher's poll and the UI's connection can't race into two notifications or none, and the Chrome notification comes only while the window is hidden, because otherwise its toast is in view.

**§8 Worker protocol v1 (TTS hosts and the NQ worker)** (1)

- §8.12.3: *Default adopted (QA-8), owner to review:* a host that fails to start (a fatal CUDA error before any context exists, or "no kernel image is available") fails its load or line with its reason, opens no incident and counts towards no breaker; after a context exists, every other fatal CUDA error stays …

**§9 Fake workers, test tiers, the e2e harness and dev commands** (2)

- §9.4: *Decided here:* no key of the takes, however it survives gain, can match a master, which adds pauses, a bed, an 80 Hz high-pass, a limiter and a resampling to 44.1 kHz to its takes (spec-b C2), so a master gets a sidecar of its own, written from its final samples.
- §9.12: *Decided here:* one name, `db_upgrade_check.py`, the one §12.10 already used; v1's second name, `check_upgrade.py`, is dropped

**§10 GPU safety** (13)

- §10.4.1: *Decided here:* windows of about two minutes rather than a bound for proofs alone, so the lease rule and the CPU slot's turn-taking (§26.4.5) stay as they are, and a failed window costs two minutes rather than a chapter.
- §10.7.4: *Decided here:* keyed by engine and model, because a host's peak follows the model it loads (§12.4.6's table then reads "engine, model" for both; §26.16).
- §10.7.4: *Decided here.*
- §10.8.1: *Decided here:* the context and handover checks don't run while VoxPop's host keeps its context and no other app takes the lease, so without this an app outside the lease could start computing unseen beside a whole chapter; one run every 10 minutes costs about 1% of a run's GPU time (5–8 s each, …
- §10.8.2: *Decided here*, until M1a's first GPU window records what `nvidia-smi.exe` lists while a WSL host holds a context (M0's open follow-up, `docs/build/done/guard.md:63`); the list follows that record, and a fixture of it joins §10.10.5's T2 fixtures.
- §10.8.4: *Decided here:* an unidentified CUDA app could be anything, such as a test run of another app, so its context blocks even when it holds little memory; §10.8.5's rows land first, so the owner's known apps don't read as unknown.
- §10.8.5: *Decided here:* 2,800 MiB is STATUS's "about 2.7 GB" rounded up, and 512 MiB is the guard's reuse band (§10.8.1); both change once the worker is measured.
- §10.8.6: *Default adopted (carry-list D9), owner to review:* each remembered choice keeps its instant, `{app: {choice, chosen_at}}`, and a choice stored without one reads `chosen_at: null`.
- §10.9.1: *Decided here:* the pause stops a run failing line after line on a broken setup; a start-up failure is reported once and waits for the owner, who fixes the environment.
- §10.9.4: *Decided here:* the UI's background calls and the launcher's polls aren't the owner's actions; the tray's Pause, Resume and Unload are.
- §10.10.5: *Decided here:* the parse takes both label sets because driver 617.68's line, which M0's parse rejects (`gpu.py:275-284`), wasn't recorded; the T2 test records it.
- §10.13: *Decided here:* `gpu_guard_decisions`' default holds the owner's choice of 2026-12-16 for RoboStock's worker (§10.8.5), so an idle worker asks nothing; "Forget" in Settings sets it to `wait`.
- §10.13: *Decided here:* the minimum residency and the warm-preference bound stay one value, as §10.5.3 decided, so one setting moves both.

**§12 Database schema v1 and migrations** (7)

- §12.1: *Decided here:* M1a adds no migration (M1), because each of its needs fits a column, a JSON field or a property that schema v1 has: a voice's primary clip is `voice_clips.position` 1, a composite reference's other parents are its asset's `passes_json`, a clip's Whisper check is …
- §12.6.1: *Decided here:* staleness is computed, never stored, so a cast change writes no take column and changes only the recomputed `segments.state` of the lines it affects (§12.7).
- §12.6.1: *Default adopted (QB-9), owner to review:* choosing a new narrator voice makes the book's performed lines stale, as moving to another engine does; their takes are kept, and nothing is performed until you press Perform (§26 also asks for the checkpoint again).
- §12.6.1: *Decided here:* the `voice_offer` exception holds through a later change of narrator, because it records your choice for that one line, and without it the take that "Try another voice" makes could never be circled or mastered (§29.13.5).
- §12.6.4: *PLAN §5.3 followed (QB-15), owner to decide:* recommended instead: delete a superseded working master's file 1 h after a newer master replaces it.
- §12.8: *Decided here:* M0 logged it on every read, 1,289 lines in three minutes on the owner's real home on 2026-12-18, which buried every other message.
- §12.9.6: *Default adopted (QX-6), owner to review:* line lists stay in M7 (PLAN §19.23).

**§13 Storage, provenance, mirrors, backups and retention** (8)

- §13.4.1: *Decided here:* a zero-byte file with VoxPop's own id-bearing name in a folder VoxPop names files in is the claim's leftover, never your file, so deleting it keeps §13.2.3's promise.
- §13.6: *Decided here:* the queue's pause neither moves nor holds `mirror` items, so they run while the queue is paused, and after every restart, which always comes back paused (PLAN §9.5).
- §13.7: *Decided here:* a wrong or unmounted path must not turn into thousands of "audio missing" marks (B-201)
- §13.8.2: *Decided here:* one code for every failed backup, so M0's `daily_backup_failed` (`__main__.py:552`) becomes `backup_failed`; no screen keys on it (nothing in `ui/src` reads it).
- §13.8.3: *Decided here:* the engine restores in place and rebuilds its in-memory state, with `bye` telling every window to reload, rather than restarting itself, which only the launcher could do (§4.9).
- §13.9.1: *PLAN §5.3 followed (QB-15), owner to decide:* recommended instead: delete a superseded working master's file 1 h after a newer master replaces it.
- §13.9.1: *Decided here:* they are the evidence for incidents whose rows are kept for good (PLAN §6 Rule 6), a few MB each, and Settings › Storage shows their size
- §13.10: *Decided here:* three masters, not one, because superseded masters are kept (§13.9.1) and Review masters a chapter again after each fix.

**§14 Environments, locks and the model cache** (1)

- §14.1: *Decided here:* the standard library wherever it reads the format well, so only three packages, all permissively licensed, join the lock (port-text §4).

**§15 The parity engine (Chatterbox)** (1)

- §15.7: *Decided here:* a lower temperature makes T3's token sampling more conservative, which is what a derailed or truncated take needs, and 0.2 is a small move inside the range ChapterStream used (0.4 to 0.8); a take from rung 2 always goes to Review (§26.6.5).

**§16 NQ in M0** (2)

- §16.3: *Decided here:* a master window (44.1 kHz, with a bed under the speech, up to three minutes long) is a different input from a take file, so it is a different judge (B-151's question).
- §16.4: *Default adopted (carry-list D8), owner to review:* its values are `cpu` and `gpu`, the values §6.7, the code and the live databases already use; `cpu_int8` and `gpu_fp16` stay the names of the placements they select (§16.2), here, in §16.8's rule and in `nq-probe.json`: `cpu` selects `cpu_int8` …

**§17 GPU windows: probes and engine spikes** (6)

- §17.1: *Decided here:* a fresh home, so a window never writes into your own database, driven through the real engine, because the path is what the step tests.
- §17.4: *Decided here:* window 1's K set keeps its four kinds, so its windows stay comparable; the new kinds serve §31's calibration.
- §17.4: *Decided here:* invented audio is planted as the line's own speech reversed: it sounds like speech, holds no word of the text, and lies after the last word, which is how PLAN §10 item 5 names it ("VAD speech with no aligned word, or speech after the last word").
- §17.9: *Decided here:* the clip is `r01`, because it is your voice, its text is known for the transcript check, and it is the kit's first item; nobody else's voice is ever used (§17.4).
- §17.10: *Decided here:* the chapter is the one you name in the request's reply, from a manuscript you save in `<library>\Lab\m1-chapter\` (one file, in any import format of §24); without one, Stave One of *A Christmas Carol* from §24's public-domain fixtures, cut at the paragraph end nearest 4,000 words, …
- §17.11: *Decided here:* check 6 loads copies of the judge inside one process until the card is full, because a second CUDA process never starts beside a first (PLAN §6), and only a real allocation failure shows CTranslate2's own words.

**§18 Studio shell** (3)

- §18.2: *Decided here:* the kit's convention as built, not a move to `vp-` component classes (baseline-ui D16).
- §18.3.4: *Decided here:* one attribute, set from both inputs in the app itself (baseline-ui D2).
- §18.5.6: *Default adopted (QX-5), owner to review:* M1's screens use no picture; everything stays drawn in code, and a picture is made only when a screen clearly needs one, offline, on an idle card (A-103, X-213).

**§19 Module map** (2)

- §19: *decided here* so §19 can list it; its section may rename it, and the row follows (RI-20).
- §19: *Decided here:* a letter of its own, because §2.1's letters describe LyreBird's code, and a ported module must be findable from the map as well as from §32.

**§21 Voices** (22)

- §21.1: *Default adopted (QA-10), owner to review:* New voice shows no reading list of ChapterStream's ten guided phrases; they arrive with M3's recorder (PLAN §15 M3), and the upload step says only what makes a good clip (21.12).
- §21.3: *Decided here:* 64 MiB and 20 clips. 64 MiB holds almost four minutes of 48 kHz 24-bit stereo WAV, far more than the 30 s a clip can contribute (21.4), and 20 clips is several times what a 30 s composite can use (21.6); together they bound the work and the library space one voice can take.
- §21.4: *Decided here:* the gate runs in the engine, in numpy over that decode, rather than in the `nq` worker, which alone has librosa: it needs no new worker command, and its T0 tests need no worker (port-audio SB2).
- §21.4: *Decided here:* a 48 kHz recording is judged on its own samples, with each constant meaning the same length of time as in ChapterStream.
- §21.4: *Decided here:* the gate's rule is version 1; any change to a step or constant makes version 2, recorded in `gate_json.version`, and never re-judges a stored clip by itself.
- §21.5: *Decided here:* a clip that failed or couldn't be checked isn't transcribed: it is never used, and a 30 s clip costs about 27 s of the one CPU judge (large-v3 int8 at 0.912 × real time, window 1; `docs/STATUS.md`, "Judge speed on F").
- §21.5: *Decided here:* a clip's check is not an `nq_checks` row, whose CHECK needs a take or a render (§12.4.5); it lives with the clip.
- §21.5: *Decided here:* the check is a comparison with the stored heard words, so it is instant and repeatable, and a corrected transcript never re-runs the judge.
- §21.6: *Decided here:* no column flags it, so M1a needs no migration (§12):
- §21.6: *Decided here:* the composite must start with a clip that passed, so a failed or removed primary is replaced by rule, not left in place (ChapterStream promotes the next clip on a delete, `soundbooth_profiles.py:505-517`).
- §21.6: *Decided here:* the reference is 24 kHz, S3Gen's rate: Chatterbox resamples whatever it is given (§15.6), and an engine that wants more derives its own reference from the clips (PLAN §8).
- §21.6: *Decided here:* the Chatterbox record keeps no `reference_transcript` (null), because Chatterbox's `voice.inputs` is `["ref_audio"]` alone (§15.8); an engine that conditions on text derives its own reference with its transcript.
- §21.7: *Decided here:* `ready` needs no GPU work.
- §21.7: *Decided here:* there is no copy in `work:`: the host reads the file once per prepare (P7 then caches the conditioning by the bytes' SHA-256), and a cache hit reads nothing, so a second copy would only have to be kept in step. §8.7.3's example path under `work/voices/` is only an example.
- §21.7: *Decided here:* an unusable reference shouldn't fail every later line one by one; a change to the clips derives a new reference and the record becomes `ready` again.
- §21.8: *Decided here:* the wording above, which names what you agree to (a replica, for your own projects) in one sentence.
- §21.8: *Default adopted (QA-5), owner to review:* the tick also records that the voice is a real person's, yours: `real_person` 1 with `real_person_name`, which the rights step asks for once (1–100 characters, NFC, trimmed) and prefills for every later voice from the newest own-voice rights row that has …
- §21.8: *Decided here:* `voice_rights.watermark` describes the voice's own material, so a clone from your clips records `none`.
- §21.9: *decided here*: "Night came in off the estuary like a slow tide of ink, and the last ferry sounded its horn." (91 characters: the line of PLAN §4.3's Review sketch, line 245, with a second clause for sentence-level variety).
- §21.11: *Decided here:* the view is read from the database after the change commits, as M0's Booth events are (§7.4's in-memory rule is for a chapter's volume; a voice changes a few times a minute at most).
- §21.12: *Decided here:* there is no "draft" state and no Save button: the voice's `setup` is computed from its rows (21.10), and the last step's button is "Done".
- §21.13: *Decided here:* these tolerances, not §32.3's relative 10⁻⁶, because the gate computes in numpy what ChapterStream computed with librosa

**§22 NQ gate v1** (26)

- §22.1: *Decided here:* no engine-specific input feeds a verdict, because a verdict must mean the same whichever engine made the take (PLAN §10, "One judge for every engine").
- §22.2: *Decided here:* `pitch.track` always runs on the CPU worker, whatever the placement.
- §22.3.1: *Decided here:* the intervals come inside `asr.transcribe`, not from a separate `vad.detect`.
- §22.3.2: *Decided here:* the worker returns the cleaned contour and the engine judges it (§22.6.5), because judging needs the voice's history from the database, and `control` has neither librosa nor scipy (§14.1).
- §22.3.2: *Decided here:* the contour goes to a file, as a transcript does, so a long input never meets the 1 MiB line limit (§8.4).
- §22.4.3: *Decided here:* the dot-free comparison never applies to digits, so "£999" can't pass for a line that says "£9.99".
- §22.4.3: *Decided here:* passes 15–20 ship in gate v1 (M1a), so the forms M1b's normaliser writes (B-038 to B-044, B-244 to B-246) are matched by the gate M1c calibrates, with no gate change at M1b (pass 19 simply finds no map before M1b).
- §22.4.4: *Decided here:* the leniency comes from the take's own text revision, never from the lexicon as it stands when the check runs.
- §22.5.1: *Decided here:* the refined edges measure every silence between or around words in gate v1 (the plan's gaps, the derailment gaps and trailing silence, the score's gaps, invented audio, the truncated ending and the speech span), so a pause has one length everywhere; a word's own duration and pace …
- §22.5.2: *Default adopted (QB-10), owner to review:* the moderate and contextual tiers are ported and switched off (`cuts.moderate` and `cuts.contextual` false, §22.8) until a Lab A/B shows they help (PLAN §9.8, lines 915–916; M4a); the severe and trailing tiers are on from M1a.
- §22.5.3: *Decided here:* a burst over a word makes the take Listen instead of being left in silently, as ChapterStream left it (`:1704-1707`), since nothing hidden ships unheard (PLAN §2 rule 2).
- §22.5.5: *Decided here:* the plan is computed with the check and stored with it (port-audio concern 1), so the words the gate judged are the words the master holds.
- §22.6.2: *Decided here:* the bounds are on the stored, unrounded score: Retry below 5.5 and Pass above 8.5 (§22.8).
- §22.6.3: *Decided here:* "Whisper may have repaired a mispronunciation" (PLAN, line 1104) is made testable as the near miss, because a close surface match is where the judge's language model can bend what was said towards a spelling it knows, or hear a mispronounced word as its neighbour; only a second …
- §22.6.4: *Decided here:* speech before the first word counts, as the mirror of speech after the last; "VAD speech with no aligned word" includes it.
- §22.6.4: *Decided here:* either finding makes the take Listen with its reason (`invented_audio` or `truncated_end`) and its times, never Pass (PLAN gives them no verdict).
- §22.6.5: *Default adopted (QA-7), owner to review:* the bar is the larger of 10 semitones and the voice's history p95 above its centre.
- §22.6.6: *Decided here:* 20 passing takes and 3 standard deviations, a band wide enough not to flag ordinary variation, learned once so that it can't drift with the takes it judges; z-scoring per voice and engine lets one bound serve every engine (PLAN §10 item 5).
- §22.6.7: *Default adopted (QA-9), owner to review:* an encode gain alone never makes a take Listen.
- §22.6.7: *Decided here:* clipping is a run of identical samples.
- §22.6.7: *Decided here:* the starting bounds for the DC offset (0.01) and the silence ratio (0.5), which PLAN doesn't give; M1c's calibration may change them (§22.8).
- §22.7: *Decided here:* every judging is one immutable `nq_checks` row (§12.4.5) with its gate, judge, thresholds version, components, reasons and a word-rows file; a take points at its deciding check (`takes.nq_check_id`, with `nq_state` and `nq_score` copied from it).
- §22.7.5: *Decided here:* the circle is made inside this transaction, as §12.7 item 4 always said, and M0's separate circle transaction (§16.5) goes, so a verdict and its circle are never seen apart.
- §22.8: *Decided here:* every bound gate v1's rules use is a threshold, so calibration can tune any of them for one judge without a code change, while the rules stay fixed with the gate version.
- §22.9: *Decided here:* criterion 1 stops a take NQ couldn't hear outranking one it could; criterion 4 counts the audio findings with pitch and duration, so a take with invented audio can't win on its score.
- §22.9: *Decided here:* a take you asked for wins a tie with NQ's circle (§29's proposal), because two clean takes usually rank the same (both score 10) and you re-take a line NQ passed only for something NQ can't hear; it never wins over your own circle, and a worse take still never replaces a better one …

**§23 The Booth** (17)

- §23.1: *Decided here:* M0's Engine select goes; a voice ready on several engines (M4a) brings the choice back.
- §23.2: *Decided here:* M1a, like M0 and §26.5.2's runs, sends no mid-call cancel (`mid_call_cancel_kinds` stays empty), so the card's Cancel on a line that is performing is titled "Stops after this take": a Booth call lasts seconds, and a take you didn't want costs nothing to ignore.
- §23.3: *Decided here:* "the line's current recipe" is read from the line's newest item, not stored again (spec-a K3), because a Booth line has no cast.
- §23.4: *Default adopted (QA-3), owner to review:* a Booth take whose verdict is Retry is never performed again by itself: its card shows Retry with its reason, and the line offers Perform again (23.3).
- §23.4: *Decided here:* M1a has no trash, so Booth takes accumulate (a 10 s take is about 0.5 MB); the trash, and its 30-day purge, come with the milestone that needs them.
- §23.5: *Decided here:* M1a has no un-circle: you change the circle by circling another take.
- §23.6: *Default adopted (QA-4), owner to review:* one `booth-line` preset: the take after its planned dead-air cuts, high-passed at 80 Hz, brought by one static gain to about −20 dB RMS and true-peak limited at −3.5 dBTP, at 44.1 kHz; the Booth's preview plays exactly that, and Export writes it as a …
- §23.6: *Decided here:* no `edge_trim`, no noise-burst mutes, no bed, no pauses and no level match: a single line isn't a chapter, and those are mastering's (§27) and M2's; QA-4's default names only the steps above, and a mute with no bed under it would leave digital silence in the line.
- §23.6: *Decided here:* not `immutable`, because the URL's content follows the preset and the take's check (spec-a G20)
- §23.7: *Decided here:* JSON with base64, like every other JSON body, rather than a binary body; a take's peaks are under 2 KB.
- §23.8: *Decided here:* a take export is a work item, as a chapter file is (§28), so both share one writer with progress, cancel and crash recovery; a Booth line's export usually takes under a second.
- §23.8: *Decided here:* the file is named after the line, because a folder of exports is read by people; the voice, the take and every setting are in its sidecar.
- §23.9: *Decided here:* no time is given for a queue in M1a, since a line's generation time depends on its length and learned per-voice times aren't yet established
- §23.10: *Default adopted (QA-1), owner to review:* `exaggeration`, which failed its style test although it changes pace, is not offered as a pace control: it stays hidden under §17.7's style rule until its test is run again on your voice, and the Engine room says in words why it shows no control.
- §23.11: *Default adopted (QA-6), owner to review:* the real Booth lists no engine preset.
- §23.11: *Decided here:* the list holds only the lines you performed from the composer, because a voice's page can make many preview takes, and none of them is a line you wrote.
- §23.11: *Decided here:* the attempt, so a card's name matches its seed and its API record

**§24 Projects, import, the manuscript, Cast and search** (23)

- §24.2.1: *Default adopted (QX-6), owner to review:* line lists stay in M7, so in M1 New project proposes a book from every file (B-014), and scripts and shows arrive in M7
- §24.2.1: *Decided here:* New project states the narration as text until M3.
- §24.2.2: *Decided here:* `POST /api/v1/projects` makes a project with no manuscript, and the UI never calls it: New project in the UI starts from a file (24.4), because the details are read from it.
- §24.4.1: *Decided here:* an import is two engine jobs with a held preview between them, so the API answers and events flow throughout (B-032), and nothing exists until the confirm's transaction commits (§4 D7).
- §24.4.2: *Default adopted (QB-8), owner to review:* a binary Word 97–2003 `.doc` is refused with how to convert it, and a `.doc` that is really a DOCX imports; no converter is added.
- §24.4.3: *Decided here:* other white space becomes a space and is never deleted.
- §24.4.3: *Decided here:* emphasis isn't kept in M1b.
- §24.4.4: *Decided here:* tables, footnotes (EPUB) and code (MD) import skipped, each block with its reason, because read cell by cell or mark by mark they are rarely narration, and PLAN §9.1–§9.2 give them to M2's footnote policy and adaptations; their text stays in the manuscript.
- §24.4.4: *Decided here:* untrusted files are parsed outside the engine process, so a pathological PDF or a decompression bomb can neither hang nor crash the process that holds the database and the GPU lane (port-text C2; INDEX §6).
- §24.4.6: *Decided here:* a sparse top level over a level four times as full is read as parts.
- §24.4.6: *Decided here:* the threshold is 0.24 of a style's highest score.
- §24.4.6: *Decided here:* a chapter's rename never changes its spoken heading.
- §24.4.7: *Default adopted (QB-14), owner to review:* until M2's front-matter conventions, everything before chapter one imports as one front-matter item, skipped, with the contents page kept inside it, and you can switch it on.
- §24.4.7: *Decided here:* the contents block carries its own skip.
- §24.4.11: *Decided here:* the import's intent is never replayed.
- §24.6.1: *Decided here:* one instant per revision dates every row it writes.
- §24.6.3: *Decided here:* a line keeps its id while its text is unchanged, or when it is the most similar line in its stretch of a changed block, so a one-word edit stales one line and a sentence split in two keeps its id on the half most like it; takes and circles survive exactly as far as the text does …
- §24.6.4: *Decided here:* the manuscript under an approved master changes only after you reopen it, as Review's own fixes do (§29.7.3) and line edits do (§25.7), so approval never goes stale behind your back (C-066).
- §24.7.1: *Default adopted (QX-4), owner to review:* new projects default to Chatterbox parity as the narrator engine, New project doesn't ask for one, and it is M1's only narration engine.
- §24.7.1: *Default adopted (QB-9), owner to review:* a new narrator voice on the same engine stales the book's performed lines just as a new engine does.
- §24.7.2: *Decided here:* the narrator never changes under a running Perform, so a run never mixes voices.
- §24.8.1: *Decided here:* takes are found by id and through their lines, voices and projects by name, with no new full-text index: schema v1 indexes only lines, and the other tables are small (port-text F1; spec-c K6).
- §24.12: *Default adopted (QB-11), owner to review:* no private manuscripts as fixtures: synthetic files built in code, plus public-domain Project Gutenberg excerpts.

**§25 The performance layer** (37)

- §25.1: *Decided here:* four modules, one concern each (§1.1.2), rather than port-text's single `normaliser.py`: the segmenter must call the derivation to measure spoken length, and the routes must not import the rule list.
- §25.2.1: *Decided here:* the aligner's tokens, so that a check's aligned rows, the word map and the timing map (§28) count the same words (§25.17).
- §25.2.2: *Decided here:* line edits, then the lexicon, then the normaliser (port-text N1, L2).
- §25.2.2: *Decided here:* the spoken text is derived for one engine, so a per-engine lexicon override (§25.6.1) changes the spoken text rather than only the engine text, and one text-revision counter still catches every change to what is said.
- §25.2.3: *Decided here:* `lexicon_sha256` covers only the entries applied, with their values, so a lexicon change that doesn't touch a line leaves its hash and its text revision alone (B-057).
- §25.2.4: *Decided here:* the map is stored with the text revision and never recomputed, so newer normaliser code can't shift Review's highlighting without a new text revision (§4 D12).
- §25.3: *Decided here:* spans into both texts as well as one entry per aligner token, so a reader that splits words another way (Whisper's normaliser joins and splits differently, §16.6) can still map through characters.
- §25.4.1: *Decided here:* one normaliser for every `en` tag until an engine or a book needs another.
- §25.4.2: *Decided here:* `--` and `---` between words are an em dash typed in plain text, not a marker, so they become a pause (step 12) rather than being read or dropped.
- §25.4.3: *Decided here:* the connectors are exactly the words §22's address pass reads (`at`, `dot`, `slash`, `dash`, `underscore`; §22.4.3 pass 17), letters and digits are left for the engine, and `www` is three single letters, which the pass joins; so every spoken address turns back into the written one …
- §25.4.4: *Decided here:* the regnal reading needs a name from a fixed list, and a lone `I` is never regnal, because "Did you tell Mary I was here?" is far commoner in fiction than "Mary I".
- §25.4.4: *Decided here:* regnal numbers stop at XX, where §22's regnal pass stops (`the first` to `the twentieth`, §22.4.3 pass 15), so every regnal reading the normaliser writes is one NQ matches; higher ones are rare in fiction and a lexicon entry covers one that matters.
- §25.4.5: *Decided here:* numeric dates are always day first (PLAN §13.4's British probe set reads `4/12/1887` day first), and a comma goes before the year, as B-039's example reads.
- §25.4.5: *Decided here:* a bare `H.MM` is a time only after one of those words, the way British prose writes "at 9.30"; anywhere else it is a decimal (step 8).
- §25.4.5: *Default adopted (QB-13), owner to review:* a 24-hour time is read on the 12-hour clock ("13:30" → "one thirty p.m."), with "a.m." and "p.m." written dotted.
- §25.4.5: *Decided here:* an hour of 1–12 with no marker gets none, because "10:30" in British prose doesn't say which half of the day it is.
- §25.4.6: *Decided here:* pence follow the pounds without "and" ("nine pounds ninety-nine"), as a British reader says a price; "zero point five", not "nought", because Whisper's normaliser reads "zero" (§25.5); phone numbers digit by digit, because "oh eight hundred" for "0800" fails for most other numbers.
- §25.4.6: *Decided here:* pre-decimal sums ("£3 4s 6d", "4s. 6d.") aren't read in `spoken-en-gb-1`: `money` skips an amount followed by a shillings or pence figure, so the whole sum stays as written.
- §25.4.7: *Decided here:* "Ms" is "Mizz", the British reading; ChapterStream's "Miss" is wrong (port-text N6).
- §25.4.8: *Decided here:* ordinals stay as digits (PLAN §18: "ordinals left as digits for NQ"); engines read them as ordinals, and `whisper-en-1` matches either form (port-text §5.5).
- §25.4.8: *Default adopted (QB-12), owner to review:* "and" wherever a British reader says it ("one hundred and five", "two thousand and three"); 2000–2009 as "two thousand and three"; 2010 onwards as "twenty ten".
- §25.4.8: *Decided here:* a bare four-digit number is a year, as ChapterStream reads it (`tts_service.py: 793-796`), with the range widened from 1100 down to 1000 so that "1066" reads "ten sixty-six".
- §25.4.9: *Decided here:* the common-word list, which ChapterStream lacks: its rule spelt any short shouted word ("NO!" → "N.O.!"), a far commoner case in dialogue than an unknown initialism.
- §25.4.10: *Decided here:* an em dash becomes a comma, ChapterStream's default (`tts_service.py:930-933`, `keep_em_dashes` off), because parity gets no other pause cue from it.
- §25.4.10: *Decided here:* a final full stop is added to a line with no terminal punctuation (a heading, a fragment), so that the engine ends a sentence it was given; the doubled-terminator lesson (`docs/research/2026-12-04-chapterstream-narration-nq-audit.md:440`) shows parity is sensitive to how a line ends.
- §25.4.10: *Decided here:* a slash reads "or" between two ordinary words, "and" between two roles held at once, and a space otherwise (B-245; port-text N9), after dates (step 6), fractions and number pairs (step 8) have taken theirs.
- §25.4.11: *Decided here:* not ported
- §25.6.1: *Decided here:* scope before engine.
- §25.6.1: *Decided here:* the editor proposes a respelling by default, with an ordinary-English hint, and keeps IPA behind a disclosure for engines that take it (X-165; §25.13): PLAN §18 ("ordinary-English respellings work best") and `backend/services/sof_pronunciation.py:9-20` found hyphens, capitals and …
- §25.6.3: *Decided here:* a spelt acronym's Z stays "Z.", and a book entry covers one that matters
- §25.7: *Decided here:* spans are kept relative to the block, not the line, so a re-split block keeps its edits without rewriting them, and only a change to the block's own text re-anchors them.
- §25.8: *Decided here:* the bound is 2,000 lines, which derive in under a second (a T0 timing test checks it), so a save in the request stays inside the 2 s that makes work a long job (§34.3); M1b's one book rarely has more lines that use one term.
- §25.8: *Decided here:* a normaliser upgrade re-derives on its own, as PLAN §9.5 says a lexicon or normaliser fix re-renders every affected line; nothing performed is lost (stale takes are kept), a chapter never mixes two versions, and the notice says what changed.
- §25.8: *Decided here:* a new splitter version never re-splits existing lines: re-splitting moves line boundaries and leaves takes on removed lines.
- §25.9.3: *Decided here:* no line breaks at a quotation's opening for its own sake in M1.
- §25.10: *Decided here:* a lexicon change never re-derives Booth lines on its own (§25.8): the Booth holds hundreds of one-off lines, and re-deriving them would make their takes stale with nobody listening.
- §25.15: *Default adopted (QB-11), owner to review:* every text fixture of this section is synthetic, built in code, or a public-domain excerpt (Project Gutenberg) copied into `engine/tests/fixtures/text/`; no private manuscript is used.

**§26 The render queue** (21)

- §26.2.1: *Decided here:* one active run per project, so a line is never in two runs and a Perform needs no merging rules; a second Perform while one runs is refused with the run's id (§26.3.3).
- §26.3.2: *Decided here:* a run performs each of its lines once, at the text current when the run reaches it; a line it has already performed that goes stale later waits for the next Perform (PLAN §9.5: "a take of text that changed while it rendered is kept as stale").
- §26.3.2: *Decided here:* a Perform queues every line in scope at once, in reading order, so the chapter shows each line queued from the moment Perform is pressed (B-081) and the queue survives a restart as rows (B-082); backpressure (§26.4.3) and passes (§26.4.4) decide when each is sent.
- §26.4.1: *Decided here:* a second `cpu` slot for ffmpeg work, so a long master or an encode never holds up the checks behind it, and one NQ slot, because there is one CPU NQ worker and it takes one command at a time (§8.4, §8.13; spec-b G2).
- §26.4.1: *Decided here:* the two `cpu` slots land with M1b.
- §26.4.3: *Decided here:* counted over every production check, not per run as the brief's §4 D5 put it.
- §26.4.3: *Decided here:* 8 to start.
- §26.4.4: *Decided here:* rule 3 makes the passes chapter by chapter, as PLAN §6 Rule 2 says, so a chapter's master isn't held back by the rest of a book's first takes.
- §26.4.5: *Decided here:* checking is the slower stage, so the NQ worker's time given to a proof is taken from the run whichever way they are ordered, and all the work ends at about the same time; ageing lets a finished chapter be proofed, and reviewed, while the rest of the book is still being performed.
- §26.5.1: *Decided here:* one pause for the whole queue, as in M0, with no per-run pause in M1b: two runs rarely run at once, and a per-run pause would need its own state in every view.
- §26.5.4: *Decided here:* the retry isn't attached to the old run, which may have ended.
- §26.6.3: *Decided here:* a split line still makes one take, so segmentation stays a pure function of the text and a master's manifest keeps one take per line; it is recorded as a `render` take with its halves in `passes_json`, not as `source` `derived`: §12.4.5's CHECK gives a derived take a parent take, …
- §26.6.3: *Decided here:* the pauses are inside PLAN §9.8's comma and sentence ranges, and every join gets PLAN §9.8's 10 ms fades.
- §26.6.4: *Default adopted (QB-1), owner to review:* PLAN §9.5's "local engines: 3 attempts" is 3 retries after the first take, one per rung (a new seed, a sampling change, a clause split), so a text revision costs at most 4 takes; ElevenLabs and Gemini-TTS get 1 retry, deterministic engines 0.
- §26.7.1: *Decided here:* the span ends at a chapter's end, so it needs no partial master and no new render kind (`renders.kind` has only `chapter_master` and `sample`), and M1b's one chapter is usually the checkpoint itself.
- §26.7.2: *Default adopted (QB-2), owner to review:* until the checkpoint is approved, every Perform in the book, of a chapter or of the book, makes a `checkpoint` run that performs only the span's lines, whichever chapter was asked for; approval is per book, and is asked again after the narrator's voice or …
- §26.7.3: *Decided here:* the checkpoint is about voice, pace and pronunciation, which the owner judges by ear; proof and QA gate approval and delivery (§28, §30).
- §26.7.3: *Default adopted (QB-9), owner to review:* a new narrator voice, not only a new engine, asks for the checkpoint again (QB-9's stale rule is §24's).
- §26.7.3: *Decided here:* mastering and pickups are checked by proof, QA and Review, not by the checkpoint.
- §26.8.2: *Decided here:* the ETA uses both measured rates, generation's and the judge's (X-113), so it stays right when checking is the slower stage.
- §26.10.2: *Decided here:* the summary covers the runs that finish while the owner is away, whatever the hour: PLAN §4.4's "after an overnight run" is about the owner being away, not the clock.

**§27 Assembly and mastering** (19)

- §27.3.1: *Decided here:* a chapter with a line still `pending` (performed never, or edited and not yet performed again) waits rather than being mastered with holes, because only a line whose performance failed gets a gap (§27.7.2); its current master, if any, stays playable and reads `stale` (§27.3.5).
- §27.3.2: *Decided here:* changes close together give one master (B-116): 10 s of quiet, and at most 60 s after the first change, so a burst of fixes in Review costs one build and a steady stream still gets one a minute.
- §27.4.2: *Decided here:* ffmpeg's `pcm_s24le` from float drops the low bits rather than rounding, so its samples can differ from soundfile's by one step, and one writer keeps "what you hear is what ships" exact.
- §27.5.2: *Decided here:* concatenating decoded samples is what the concat filter does, sample-exact and testable without a subprocess; the lesson's failure was joining encoded files, which nothing here does.
- §27.5.4: *Decided here:* generous multiples of the measured ffmpeg speeds keep a slow but healthy job from failing, and the 2 h cap bounds a stuck one.
- §27.7.2: *Default adopted (QB-5), owner to review:* a narrated line with no usable take doesn't stop the chapter being mastered: its place gets a bed-only gap of the line's estimated length, a blocking flag at that timecode, and the proof fails on it (§28).
- §27.7.3: *Decided here:* a direction given for one line wins over its class's range.
- §27.7.3: *Decided here:* clamping goes to the nearer bound, so a gap moves no further than PLAN's range needs; and the heading gap is clamped like the four classes PLAN names (lines 903–904), because a heading's own trailing silence is far shorter than 1.2 s and its range would otherwise never hold.
- §27.7.4: *Decided here:* PLAN's "about 1 s" head sits on pre-delivery QA's 1 s floor (PLAN §9.8; §28.11.2), so the default head is 0.2 s inside it.
- §27.7.5: *Decided here:* `clip_json` holds no master time, so an unchanged line keeps the same `clip_json` when the lines before it change, and §29.6.3's piece keys, which include it, still match.
- §27.8.1: *Default adopted (QB-6), owner to review:* M1b's bed is synthetic only, shaped noise at about −66 dBFS RMS, recorded in each master's chain; your own room tone as the bed comes with M3's recorder.
- §27.8.1: *Decided here:* pink noise band-limited to 80 Hz–6 kHz sounds like a quiet room rather than hiss, and generating it from a seed keeps masters reproducible.
- §27.9.2: *Decided here:* the gain aims the speech-only RMS at −20.0, the middle of PLAN's −22 to −19 band; the whole-file RMS then reads lower by the share of pauses (about 0.5–1 dB in narration), still inside it.
- §27.9.3: *Decided here:* LRA over 8 LU is "the loudness range needs it" (PLAN §9.8 step 2): a measured figure that a gain doesn't change, which ordinary TTS narration (about 4–7 LU) stays under, so the compressor normally stays out.
- §27.9.4: *Decided here:* oversampling, a margin and a measured check together are the true-peak limiter PLAN asks for (§9.8 step 4; §18: "target −3.5 dB peaks, because MP3 overshoots"; X-177), with the filters ffmpeg 8.0.1 has.
- §27.10.1: *Decided here:* the takes' own word edges, known when the master is written, rather than the proof's alignment (B-142's note), so the targets are measured with the master and never wait the 0.9 × runtime its proof takes (§28); the proof and the timing map then check the words themselves.
- §27.13.5: *Default adopted (QB-7), owner to review:* the Sound settings belong to the whole book: every chapter is mastered with them, a change masters every mastered chapter again, and there is no per-chapter override in M1b.
- §27.13.5: *Decided here:* the panel edits what PLAN gives as starting heuristics (the pauses, the head and tail, the bed's level and compression); the high-pass, the RMS target and the limiter's ceiling are PLAN's fixed numbers, shown but not editable.
- §27.13.7: *Decided here:* one route for both buttons, a touch like any other, so "Try again" can never start a second build beside a running one.

**§28 Chapter proof, the timing map, chapter files and pre-delivery QA** (21)

- §28.1: *Decided here:* one alignment per master, so Review's text, the proof's flags and the sync files can never disagree about where a word is.
- §28.2: *Decided here:* the judge is deterministic (§16.2), so a second transcription of identical audio would cost about 0.9× the runtime and give the same result.
- §28.4.1: *Decided here:* windows are cut in the designed pauses between lines, overlap by 2 s at each inner edge, and keep each word only from the window whose core holds it (§28.4.6), so no word is split at a cut and every kept word was heard with at least 2 s of context on each side.
- §28.4.2: *Decided here:* a master window is a different input from a take file, so it is a different judge (B-151's question), while the model, its settings and its decoder stay the take judge's.
- §28.5.2: *Decided here:* the 80% bounds, because a judge's ordinary errors never remove four words in five of a line, while a dropped, repeated or moved line always does; and the 2n + 2 bound, so a long insertion that happens to contain a short line's words isn't taken for it.
- §28.5.2: *Default adopted (QB-5), owner to review:* a narrated line with no usable take is a missing line, so a master built with §27's bed-only gap for it fails its proof, and Review can still play the rest.
- §28.5.3: *Decided here:* a word the take judge heard and the proof judge didn't, beside a join or a cut, is a word lost at a splice (the "eight" case), because nothing but the assembly lies between the two hearings; a word the take judge already missed is the take's omission, which NQ owns.
- §28.5.4: *Decided here:* a splice loss can be covered, so that a word the proof judge mishears at a join, and that you have heard is there, doesn't block the chapter for ever; you accept its flag with a reason (Enter, §29), and later masters with the same take don't flag or block it again.
- §28.6.1: *Decided here:* expected words matched by §22's comparison, its variant passes included, so the proof's "matched" means what a take check's means and a correct reading the normaliser wrote is never a difference; `whisper-en-1`'s WER (§16.6) of the joined transcript against the expected text is …
- §28.6.2: *Decided here:* a recorded proof is never re-judged silently (C-097); approval reads it as recorded (§30.2.1).
- §28.8.2: *Decided here:* each line's first word is also a candidate, because VoxPop's designed pauses (0.5–3 s) fall between lines, and interpolating across a pause is where a 4-word map errs most.
- §28.8.3: *Default adopted (QB-4), owner to review:* "95% of its anchors within 0.5 s of the proof alignment" (PLAN §15 M1b, lines 1679–1680) is measured per word: at least 95% of the manuscript words the proof matched have an interpolated time within 0.5 s of their proof time.
- §28.8.4: *Decided here:* the words are stored with the anchors, so the map stays readable after its lines' texts gain newer revisions.
- §28.10.1: *Default adopted (QB-3), owner to review:* before approval exists (M1b), Deliver encodes chapter files from a chapter's current master once its proof has passed, and the QA report and sidecar say "not approved"; from M1c, chapter files come only from approved (frozen) masters.
- §28.10.1: *Decided here:* an M1b master must also not be stale, so a file never ships audio that no longer matches its lines.
- §28.10.2: *Decided here:* LAME quality 2 (`-compression_level 2`), its high-quality setting at little cost; ID3v2.3, which every store's tools read; the Info frame, so decoders trim LAME's encoder delay and padding; and bit-exact output, so the same master, preset and tags always give the same bytes.
- §28.10.4: *Decided here:* QA runs on the encoded bytes before they are placed, so the row, the QA report and the sidecar are written once and together.
- §28.11.2: *Decided here:* a level comparison of the decoded file against its master, as the plan review proposes, with no second ASR (`docs/research/2026-12-08-plan-review.md:1208`).
- §28.11.2: *Decided here:* the decoded file is gated at ACX's −23 to −18 dB, which is what ACX checks; the master's tighter −22 to −19 dB is the master's own target (§27.10.1) and approval's (§30.2.3), and QA only reports it.
- §28.11.4: *Decided here:* a file whose check couldn't be measured isn't deliverable, so the column says `fail`, while every screen reads the report and shows "Couldn't check".
- §28.15.3: *Decided here:* the proof's faults change only what the fake ASR hears, so the proof's tests need no change to §27's chain or its targets, and each fault is exactly the error class PLAN §9.8 names.

**§29 Review** (27)

- §29.1: *Decided here:* the Booth has no Review step, so a flag there would block nothing and would compete with the take card's own badge and reason line (§23; D9).
- §29.3: *Decided here:* one source with a checked copy, so the UI's menus, the flag list and the QC sheet's words can't drift from the engine.
- §29.3.1: *Decided here:* categories say what is wrong, whoever found it, so a missing word reads the same from NQ, the proof or your mark, and the source says who found it.
- §29.3.3: *Decided here:* the plan review's six issue categories (pronunciation, performance, wrong voice, noise, join, pace; `docs/research/2026-12-08-plan-review.md:1193`) plus the five defect types NQ is gated on and "other", folded into ten so each has one digit: "wrong voice" joins performance and …
- §29.3.4: *Decided here:* the plan review's reason chips (Whisper misheard, fine as read, mispronounced, pacing, noise, other; plan-review.md:1193), worded so that each says whether the flag was right, which is what a calibration label needs (PLAN §9.7, line 881).
- §29.3.5: *Default adopted (QC-4), owner to review:* Review's labels (Enter's reasons and X marks) are reported apart from the blind labelling set and never count towards calibration's gated figures (§31).
- §29.4.2: *Decided here:* one NQ flag per line, re-pointed to the current circled take while that take needs your decision, so J/K, the flag list and the QC sheet show one row per line and problem; every check it was raised from stays in `nq_checks` for good (§12.4.5).
- §29.4.3: *Decided here:* every change you make, and every change to a line you have already heard, is heard again before approval, through a flag: a fix (C-049, C-050), a neighbour re-taken with it (C-044, C-045), and a line re-performed because of an edit elsewhere, such as a lexicon change.
- §29.4.4: *Decided here:* the context is the union of counted ranges rather than one unbroken play, so a fix heard across a pause and a resume still closes, and the 10 s flushes, which split every long listen into several ranges, don't matter.
- §29.4.6: *Decided here:* accepting never rewrites NQ's verdict, so Pass on screen always means NQ found nothing (PLAN §10 item 1, lines 1087–1096), and Review shows the acceptance beside the verdict (§29.10).
- §29.5.1: *Decided here:* unresolved flags are re-anchored inside the master's own transaction, so §28.7's proof and §27's flags find them on the master they judge; resolved flags aren't rewritten, so where each was resolved stays on record, and their place is computed.
- §29.5.2: *Decided here:* "the same words on the same take" makes PLAN's "covers" testable: the same take is the same audio and the expected span is the place in it you judged, so a judge that hears that audio differently from one proof to the next needs nothing more from you, while a new take or another …
- §29.5.3: *Default adopted (QB-5), owner to review:* a narrated line with no usable take is mastered as a bed-only `gap` piece of its estimated length, with a blocking `line_missing` flag (source `system`) at the gap's start (§27.7.2); the flag can't be accepted, and the chapter proof fails on the gap (§28).
- §29.6.1: *Decided here:* muted play isn't logged at all, rather than logged and left out of the count, because the log records what you actually heard (PLAN §9.7, line 875), and `plays` then needs no new column.
- §29.6.2: *Default adopted (QC-5), owner to review:* only audio heard at up to 1.25× counts towards the full listen, and a range heard on an earlier master counts only where that master's audio is unchanged (§29.6.3); the bar itself, at least 98% of the master, is §30's.
- §29.6.3: *Decided here:* listening carries by the keys that the manifest and timeline already give (§13.3.4), so a fix leaves every unchanged line and join heard.
- §29.7.3: *Decided here:* an approved chapter's master must stay the one that was approved, so a change waits for a reopen (§30), as C-066 already asks of changes made elsewhere.
- §29.8.2: *Decided here:* filters narrow what you see, never what you hear.
- §29.8.3: *Decided here:* the move waits for the end of the line being heard, so it never cuts a word and the log's ranges stay whole lines.
- §29.9: *Decided here:* a word is lit only inside its own line's take piece, because §28.8.3's interpolation runs on across the designed pause after a line, and lighting the line's last words during that pause would put the highlight ahead of the audio.
- §29.12.2: *Decided here:* a fixed flag's stop is 5 s before its line, so J then Space is all it takes to hear a fix in context.
- §29.12.3: *Decided here:* Enter accepts the line rather than one of its flags, as PLAN says ("Enter accepts a flagged line", §9.7, lines 880–881), so triage costs two keys per line.
- §29.12.5: *Default adopted (QC-6), owner to review:* A/B plays each take of the line on its own, through the default delivery preset, loudness-matched and labelled as a take rather than the master; you hear the chosen take in context once it is circled and the master is rebuilt, which closing its flag needs …
- §29.13.2: *Decided here:* one line on each side, as the pickup rule hears "the sentence before and after" (PLAN §9.7, lines 889–891).
- §29.13.3: *Decided here:* lines changed elsewhere by a lexicon or manuscript fix wait for you, because a run you didn't ask for would re-take more than the flagged line (C-043); the count in the header says what is waiting.
- §29.14: *Decided here:* each mark is a row of the sheet and an item to fix, as the plan review asks (`docs/research/2026-12-08-plan-review.md:1193`), because the sheet is the flag list; CSV opens in any spreadsheet; the apostrophe follows OWASP's advice against formula injection.
- §29.15: *Decided here:* the instants are stored as the window sends them.

**§30 Approval and frozen masters** (13)

- §30.2.1: *Decided here:* a proof that passed against the floor in force when it was recorded stays a pass for approval after calibration raises the floor (C-097; §28.6.2), because a master is never proved a second time (§28.2) and an unchanged chapter could otherwise never be approved; the check's details …
- §30.2.1: *Decided here:* nothing is transcribed or measured again at approval: the judge is deterministic (§16.2) and the measurements are too (§27.10), so a second run on the same bytes would cost about the chapter's length in time and give the same results.
- §30.2.2: *Default adopted (QC-5; PLAN §19.19), owner to review:* approval needs a full QC listen, at least 98% of the master heard at up to 1.25× (§29.6.2's counted ranges, carried from earlier masters only where the audio is unchanged, §29.6.3), or an explicit waiver, which the chapter's files print as …
- §30.2.2: *Decided here:* a waiver needs a note (1 to 2,000 characters, not only white space), because it ships audio nobody has heard in full, and the note is what M2's QC summary prints beside it (PLAN §9.9: "every accepted flag and waiver with its note"); a plain approval's note is optional.
- §30.2.3: *Decided here:* the spread refuses the approval rather than opening a flag that could be accepted, because PLAN lists "chapters within 1 dB RMS of each other" among the level targets the frozen master must pass (lines 904–905, 955); and it is taken over the approved chapters plus this one, so a …
- §30.3.1: *Decided here:* the `stop` level doesn't hold an approval back, because approval protects work, as mirroring and backups do (§13.10).
- §30.3.3: *Decided here:* the frozen master's sidecar carries the approval as well as the manifest, so what was signed off, and how, survives the loss of the database (PLAN §5.3: each library file has its sidecar recipe; §27.9.6).
- §30.3.6: *Decided here:* an approval never waits for the library, as mirrors and encodes do (§13.6): you are there pressing Approve, and a waiting approval would leave the chapter neither approved nor open for an unknown time.
- §30.4.1: *Decided here:* a frozen master copies its source's records along with its audio, so its manifest stands on its own once the source is superseded, or its file is deleted by hand (§13.9.5): the purge keeps every take a frozen or retired master lists (§13.9.2 condition 4), §29.6.3's piece keys stay …
- §30.4.2: *Decided here:* one frozen copy for each approved master, so approving again never writes a second identical file.
- §30.5.1: *Decided here:* an approved chapter is held as a whole, master and lines alike, so what you approved is what ships and what Review plays until you reopen it.
- §30.5.2: *Decided here:* pending changes are computed, never stored (D4), so a restart, a restore or a change undone (a lexicon entry removed again) can't leave a stale mark.
- §30.6: *Decided here:* the reopen applies the pending changes in its own transaction, because one chapter's lines re-derive in well under a second (inside §34.3's 2 s line), and a separate job could leave a reopened chapter with changes not yet applied after a crash.

**§31 NQ calibration and placement** (35)

- §31.1: *Decided here:* M1c writes no per-voice penalty; the sample that can justify one is M4's validation work (PLAN §10 item 6, line 1136).
- §31.2: *Decided here:* calibrations and labels are keyed by integer row ids, and an item by its calibration and position, as approvals and the listen log are (§1.2.2's second table), so §1.2.2 keeps its last free letter.
- §31.2.1: *Decided here:* the state names are §12.9.8's draft's, and `building` there names a set that is built but not yet labelled: an engine job writes nothing until its last transaction (§34.4), so no row exists while the files are being made.
- §31.2.3: *Decided here:* each line's audio is copied into the folder, so the labelled set outlives the purge (§13.9), and a later judge can be measured on the same labels (PLAN §10, line 1081).
- §31.3.1: *Decided here:* no lines are performed for calibration; the pool is the lines of your book projects, so the set measures NQ on the takes it really judges, with the performance layer's spoken text (§25) as the expected text.
- §31.3.1: *decided here*, one take per segment, chosen at random among its pool takes, so a line that NQ sent back for retries appears at the rate NQ meets its takes, and you never hear the same text twice.
- §31.3.2: *Decided here:* 300 lines in all, with the plants a little over the 20-defect minimum; PLAN budgets 2–3 h, that is 24–36 s a line (lines 1698–1699).
- §31.3.2: *Decided here:* a passed take is the likeliest to carry no defect of its own, so the plant is the one you hear.
- §31.3.4: *Decided here:* the masters you have already proof-listened, so the floor costs you no extra listening.
- §31.3.4: *Decided here:* the names carry `master_` so they can't be taken for §28.15.3's fake faults, which keep the master's length; these edit a real master's audio as a broken assembly would.
- §31.4: *Default adopted (QC-1), owner to review:* each gated type needs at least 95% recall and at most 20% false flags; you confirm them in the calibration view before labelling starts, they are stored with the time, and they are fixed from the first label on.
- §31.5.1: *Decided here:* turbo's proof isn't measured, because adopting turbo needs a SPEC change anyway (§31.11.2).
- §31.5.1: *Decided here:* the CPU judge's proofs of the masters you approved exist already, so only their planted copies cost CPU time.
- §31.5.3: *Decided here:* the lowest place, because nothing waits on calibration but you, and you can label meanwhile.
- §31.5.4: *Decided here:* the measurements send no event: the view refreshes at each label anyway, and a calibration-wide event would be a new catalogue row for one screen.
- §31.6.1: *Decided here:* no waveform, so the eye can't find a planted edit before the ear does.
- §31.6.3: *Default adopted (QC-4), owner to review:* the calibration's labels are made blind, with NQ's verdicts, scores and reasons hidden, the order shuffled and planted and clean lines mixed.
- §31.6.3: *Decided here:* counts seen in advance invite guessing ("only ten loops so far").
- §31.6.4: *Decided here:* it can't be heard as it would ship, so a label on it would measure something else.
- §31.7: *Decided here:* labels can be changed (by labelling again) until the calibration's first report job starts, and are fixed from then on, because the report shows NQ's verdicts.
- §31.8.3: *Default adopted (QC-2), owner to review:* false flags are the share of NQ's flags (Listen or Retry) that fall on lines you labelled clean, counted on natural (unplanted) lines only; a flag counts against type t when one of its types is t, and a flag on a real defect of another type goes in the …
- §31.8.4: *Decided here:* the 95% interval of every proportion k ÷ n is Wilson's score interval, which keeps its coverage near 0 and 1 with a few dozen items, where the normal approximation doesn't.
- §31.8.5: *Default adopted (QC-3), owner to review:* each gated type is judged on its point estimates, with at least 20 labelled defects of that type (planted ones included); the 95% intervals and the pooled figures are reported beside them, and a type with fewer than 20 is `not_measurable`, which blocks the …
- §31.9.2: *Decided here:* a new version even when the values don't change, so every check made after your approval names a version that has calibration evidence behind it.
- §31.9.3: *Decided here:* the proposal is the eligible candidate nearest the values in force (the smallest |Δ`retry_below`| + |Δ`pass_above`|), ties going to the higher `pass_above`, then the higher `retry_below`, so the change is as small as the data allows and leans towards sending lines to your ear.
- §31.9.3: *Default adopted (QC-7), owner to review:* calibration never tunes and judges on the same labels: a tuned change is adopted only after it meets the targets on a fresh batch of newly labelled lines, planted defects included.
- §31.9.3: *Decided here:* the batch is 150 lines (100 plants, 20 per gated type, and 50 natural lines) rather than QC-7's "about 100", because QC-3's minimum of 20 labelled defects per gated type needs 100 plants on the batch alone and false flags need natural lines; it takes about 1–1.5 h of labelling …
- §31.10: *Decided here:* two points under the worst master you approved, never under PLAN's 97%, so a chapter that matches as well as the ones you approved passes, and one that drifts further is held for your ear.
- §31.10: *Decided here:* a new `labelled_set` rather than re-measuring an old set's lines with the new judge, so the judge is measured on takes it has really judged; re-measuring a stored set is M4's validation work (PLAN §10 item 6).
- §31.11.1: *Decided here:* no disagreement step: your labels already decide every defect, and a clean line's text is what was said, so there is nothing left to play you.
- §31.11.2: *Decided here:* even when it qualifies, turbo doesn't become the judge in M1: the judge's model is fixed in the code (`scheduler.py:683`), so adopting turbo needs a SPEC change (a judge-model setting, with its proof floor calibrated) that you decide on with the report in hand.
- §31.12.2: *Decided here:* the switch is your action, **Move NQ to the GPU** in Settings › Advanced › NQ, never automatic, because it changes the judge of every verdict from then on (PLAN §2 rule 3).
- §31.12.3: *Decided here:* it takes effect without a restart, because a restart would stop the work in flight for nothing.
- §31.16.2: *Decided here:* the fixtures go into the repository (`engine/tests/fixtures/nq/cal-<stamp>/`) only with your go-ahead, because their texts are from your book, and QB-11's default keeps private manuscripts out of the repository (§24); `tools/nq_fixtures.py copy <stamp>` copies and validates them, …
- §31.18: *Decided here:* both land in the engine (`voxpop_engine/calibration.py`), not port-audio's proposed `tools/nq_calibrate.py`, so calibration shows progress and can be cancelled like every long job (X-005, X-006).

**§32 The port ledger** (2)

- §32.3: *Decided here:* the scripts that make parity fixtures are not kept in the repository.
- §32.8: *Default adopted (PLAN §19.16), owner to review:* these rows are signed off as listed until you name what you want back (for example Read Aloud as a read-through before performing, or the breath gate on by default).

**§33 M1's acceptance, GPU windows and the owner's time** (7)

- §33.2.1: *Default adopted (QX-1), owner to review:* the acceptance run uses a real chapter you choose, of typical length (3,000–5,000 words, 20–35 minutes finished), taken from import to an approved master in one session with no app restart, about 2–3 hours in all.
- §33.2.1: *Decided here:* the chapter is imported into a new project with only that chapter set to narrate (a book with its other chapters skipped, or a file with that chapter alone).
- §33.2.3: *Decided here:* `library_root_win` (a place, set by the first-run checklist), `nq_placement` (§31's decision, not a tuning), `gpu_guard_decisions` (a safety choice, which the run's `card` check covers instead), and `close_behaviour`, `notify_desktop` and `reduce_motion` (preferences that change …
- §33.2.3: *Decided here:* each time the Engine room is opened, the UI calls `POST /api/v1/engine-room/opened` with `{"engine_key"}`, and the engine answers 204 and appends `{"at", "engine_key"}` to the property `engine_room_opens` (the newest 50, oldest dropped first).
- §33.4: *Default adopted (QX-7), owner to review:* the walkthrough's screenshots come from both the shooter's repeatable pack on fakes and a few shots taken during your real acceptance run.
- §33.4: *Decided here:* four screenshots of your own window during the acceptance run, which you take (Win+Shift+S) and save in `<library>\Lab\m1-acceptance\shots\` as `01-import.png` (the import preview with the chapter set to narrate), `02-perform.png` (the chapter performing), `03-review.png` (Review …
- §33.5.2: *Default adopted (QA-2), owner to review:* Claude re-runs the parity capability tests on your first uploaded voice in window 3, on an idle card, once it passes the clip gate (§17.9's `capability_voice`).

**§34 Rules for every M1 unit, long jobs, and slice exits** (4)

- §34.3: *Decided here:* the 2 s line.
- §34.3: *Decided here:* schema v1's work-item kinds already cover everything a worker or helper runs, so no CHECK changes, and work inside the engine needs no row of its own, because an atomic job writes nothing until its last transaction and a stepwise one keeps only finished steps (§34.4); an import, for …
- §34.3: *Decided here:* the book's topic, not the chapter's: the Deliver step shows every chapter's encodes at once, and a book can have more chapters than a stream's 64 topics (§7.2), while one book topic covers them all; a chapter's view holds its book's topic too (§18.6.11).
- §34.4: *Decided here:* no store of its own.

---

### §20.5 The M1 brief's owner questions, and where each rule is written

Where: §20, at its end, after the new §20.4; add this sub-section.
Text:
### 20.5 Owner questions (M1)

The M1 brief asks 39 questions (`docs/build/m1-planning/inputs/INDEX.md` §2, ranked by how much of the spec an answer
changes). Each is written to its default and marked where its rule is stated (§34.8), apart from QB-15, where PLAN
§5.3 is followed and the default is the recommended change. **Blocks** marks the five whose answer changes a schema,
a route, a state machine or a slice boundary; they can't be final until you answer.

| # | Question (also asked as) | In short | Default written | Where its rule is written | Blocks |
|---|---|---|---|---|---|
| 1 | QA-4 (spec-a G1) | what a Booth take's preview and export apply | one `booth-line` preset | §23.6 | yes |
| 2 | QB-5 | a narrated line with no usable take: is the chapter mastered? | yes, with a bed-only gap, a blocking flag and a failed proof | §27.7.2, §28.5.2, §29.5.3 | yes |
| 3 | QB-2 | does the checkpoint hold back every Perform in the book? | yes: until approved, any Perform performs only the span | §26.7.2 | yes |
| 4 | QB-1 | "3 attempts": retries after the first take, or takes in all? | 3 retries, one per rung | §26.6.4 | yes |
| 5 | QB-15 | is a superseded working master a master PLAN §5.3 never purges? | PLAN §5.3 followed, owner to decide: no master file is purged automatically; recommended instead: delete a superseded working master's file 1 h after a newer master replaces it | §12.6.4, §13.9.1 | yes |
| 6 | QC-4 | blind labelling, with Review's own labels reported apart? | yes to both | §29.3.5, §31.6.3 | no |
| 7 | QX-6 | line lists early, or in M7? | M7 | §12.9.6, §24.2.1 | no |
| 8 | QC-6 | A/B: a take on its own, or in context? | on its own | §29.12.5 | no |
| 9 | QA-3 | does the Booth perform a Retry take again by itself? | no | §23.4 | no |
| 10 | QB-7 | Sound settings per book, or per chapter? | per book | §27.13.5 | no |
| 11 | QB-9 | does a new narrator voice make the lines stale? | yes | §12.6.1, §24.7.1, §26.7.3 | no |
| 12 | QB-6 (port-audio Q1) | a synthetic bed only, or your room tone too? | synthetic only | §27.8.1 | no |
| 13 | QC-2 | what "false flags" means | NQ's flags on lines you labelled clean | §31.8.3 | no |
| 14 | QC-3 | how "meets the target" is judged | per gated type, on the point estimate, with at least 20 defects | §31.8.5 | no |
| 15 | QC-7 | may calibration tune on the same labels? | no: a fresh batch decides | §31.9.3 | no |
| 16 | QC-1 (QX-2) | the targets, confirmed before labelling | 95% recall and 20% false flags per gated type | §31.4 | no (blocks labelling) |
| 17 | QC-5 (QX-3) | the full-listen bar for approval | 98% heard at up to 1.25×, or a waiver | §29.6.2, §30.2.2 | no |
| 18 | QB-4 | how "95% of anchors within 0.5 s" is measured | per manuscript word | §28.8.3 | no |
| 19 | QB-3 | may Deliver encode before approval exists? | yes, once the proof passes, marked "not approved" | §28.10.1 | no |
| 20 | QA-9 (carry-list A6) | does an encode gain send a take to Listen; a limiter? | no and no | §22.6.7 | no |
| 21 | QA-8 (carry-list A17) | is a host that fails to start a device incident? | no | §8.12.3 | no |
| 22 | QA-5 | what M1a's rights step records | a real person's voice, your name, presentation unspecified | §21.8 | no |
| 23 | QA-6 | Chatterbox's built-in voice as a preset in the real Booth? | no | §23.11 | no |
| 24 | QB-14 (port-text Q5) | front matter as one skipped item? | yes | §24.4.7 | no |
| 25 | QB-8 (port-text Q1) | a binary `.doc`: refuse, or convert? | refuse | §24.4.2 | no |
| 26 | QA-1 (carry-list A21) | exaggeration as a pace control? | no: hidden, with the reason | §23.10 | no |
| 27 | QA-2 | re-run the capability tests on your first voice? | yes, in a GPU window | §33.5.2 | no |
| 28 | QA-7 (port-audio Q3) | port the pitch bar's unit bug, or fix it? | fix it | §22.6.5 | no |
| 29 | QB-10 (port-audio Q2) | port the moderate and contextual pause tiers? | ported, switched off | §22.5.2 | no |
| 30 | QB-12 (port-text Q3) | British readings: "and", and years | "and" as a British reader says it; "two thousand and three", "twenty ten" | §25.4.8 | no |
| 31 | QB-13 (port-text Q4) | "13:30" | "one thirty p.m." | §25.4.5 | no |
| 32 | QX-1 | the acceptance chapter, and how long "one sitting" is | a real chapter of 3,000–5,000 words, in one session | §33.2.1 | no |
| 33 | QX-7 | the walkthrough's screenshots: fakes, the real run, or both? | both | §33.4 | no |
| 34 | QX-4 | Chatterbox parity the default narrator engine? | yes | §24.7.1 | no |
| 35 | QX-5 | FLUX pictures in M1's screens? | none | §18.5.6 | no |
| 36 | QA-10 (port-audio Q4) | ChapterStream's ten guided phrases as a reading list? | no | §21.1 | no |
| 37 | QB-11 (port-text Q2) | your manuscripts as private test fixtures? | no | §24.12, §25.15 | no |
| 38 | carry-list D8 (spec-c K1) | `nq_placement`'s values | `cpu` and `gpu` | §16.4 | no |
| 39 | carry-list D9 (spec-b C6) | remembered guard choices with their instant? | yes: `{"choice", "chosen_at"}` | §10.8.6 | no |

PLAN §19's defaults that bear on M1 are marked the same way where M1 states them (§34.8): §19.16 (§32.8), §19.18
(§31.4), §19.19 (§30.2.2), §19.20 (§24.7.1) and §19.23 (§12.9.6).

---
