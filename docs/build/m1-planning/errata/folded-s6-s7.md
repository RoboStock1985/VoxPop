# Errata folded into SPEC §6 and §7

Files edited: `docs/build/m1-planning/spec-work/06.md`, `docs/build/m1-planning/spec-work/07.md`.
One row per item. Status: applied, partly, rejected or code follow-up (superseded and
already-in-spec items checked and recorded as rejected, with the reason, unless something was folded).

Resume note: all 156 items have a row (2026-12-22): 55 applied, 21 partly, 64 rejected (already in
the spec, superseded, or with nothing in §6/§7: see each note and the cross-section list), 16 code
follow-ups. "Partly" means the rest of the item lies in another section. A table of discrepancies
seen while folding, with no erratum, is at the end.

| Errata file and item | Kind | Status | Where | Note |
|---|---|---|---|---|
| openapi.md 1 (non-deterministic document) | spec_gap | applied | §6.1 Documentation | Each operation and its response title named `<name>_<method>` (`tools/export_openapi.py:39-62`); cites the T0 test and `--check`. |
| openapi.md 3 (serialisation) | spec_gap | applied | §6.1 Documentation | UTF-8, sorted keys, two-space indents, LF, final newline (`export_openapi.py:62`, `:74`). Also says it is built over a throwaway fake engine. |
| ui-api-state.md 1 (response typing) | spec_gap | partly | §6.1 Documentation | Hand-written view types in `ui/src/api/types.ts`; `client.test.ts` checks each call's method and path. The §18.12 table row is outside my files (cross-section). |
| app-core.md §6.2 query parameters | spec_gap | applied | §6.2 Query parameters | `Query`-declared names compared on `/api/` paths only; `details.params`; `GET /api/health?x=1` is 400 (`app.py:322-345`). |
| app-core.md §6.2 request bodies | spec_gap | applied | §6.2 Request bodies | Only when a body is present; order 413 (declared, then counted), 415, 400; `details.limit_bytes`, `details.expected`; a route's own model still refuses a missing body (every M0 body route takes at least `{}`). |
| app-core.md §6.2 405 | spec_gap | applied | §6.2 new Methods row | Known path, wrong method: 405 `method_not_allowed`; no route under `/api/`: 404 (`app.py:536-542`). |
| app-core.md §6.2 shutting down | spec_change | applied | §6.2 Shutting down; §6.17 test 6 | Every path but health and admin, static and unknown included, is 503 after auth. Two changes made beyond the fold, both code follow-ups: (1) the hung-choice route `POST /api/v1/hosts/{host_key}/decision` is kept working, as §4.6 step 1 requires; as built `app.py:246-249` answers 503 for it, so the launcher's "Stop it" during the quit chain (`VoxPop.cs:3186-3189`, `:3253-3258`) is refused; (2) open streams keep running until step 5 (see engine-shutdown 1). |
| launcher-window.md (4.9 Session end vs 6.6's session_ending) | spec_change | applied | §6.6 shutdown row | `session_ending` = stdin EOF for the drain; the M0 launcher closes stdin at logoff (`VoxPop.cs:4444-4459`, `:3306-3313`). |
| engine-wiring.md 11 (shutdown_mode session_ending) | spec_gap | partly | §6.6 shutdown row | Owner-review marker added; `graceful` is the normal drain; both modes give `VP_EXIT` reason `shutdown`. The §4.6 edits are outside my files (cross-section). |
| engine-shutdown.md 3 (VP_EXIT.reason vs the admin route) | spec_gap | partly | §6.6 shutdown row | "Either mode gives `VP_EXIT` the reason `shutdown`" (`__main__.py:828-832`). §4.6/§4.7 wording is cross-section. |
| engine-shutdown.md 4 (§10.4.7 drain_s) | spec_change | partly | §6.6 AdminStatus `drain` | `bound_s` is §10.4.7's `drain_s` (`__main__.py:597-614`), null without a GPU stack; `leased_sections` is 0 or 1 in M0 (`:807-809`). §4.6 step 1 and §10.4.7 "carries `drain_s`" wording is cross-section. |
| routes-admin.md (AdminStatus memory only) | spec_gap | applied | §6.6 AdminStatus `work.left`, `busy` | Statuses `queued`, `waiting`, `dispatched`, `check_before_resend`, counted in memory (one start-up read, then the store's changes); `busy` = `left` > 0 or a leased section. |
| e2e-slice-status.md 1b (`chip` in StateView and a `chip` event) | spec_gap | partly | §6.7 StateView `chip` row; §7.3 catalogue and payload rows; §7.4 State change row | StateView carries `chip` (`routes/state.py:45-87`). The event is published on the 250 ms tick when state, reason, text, detail, actions or gpu_text change (`wiring.py:535-560`), and delivered as a state change (the bus routes unlisted types so, `events.py:217-218`). The §18.8.1 wording is outside my files (cross-section). |
| routes-state.md §6.7 PATCH body | spec_gap | applied | §6.7 PATCH paragraph | `settings` published only when a value changed; `{}` is 400 (`routes/state.py:104-117`). |
| engine-wiring.md 16 (idle_unload_s at once; nq_placement at start) | spec_gap | applied | §6.7 settings table and the bullets under it | Owner-review markers under the table, keyed by setting (`wiring.py:249-271`, `:722-723`). |
| host-pool.md (idle unload: the setting's range) | spec_change | partly | §6.7 bullet under the table | §6.7 already says 60–86400 (matches `settings.py:116`); owner-review marker added there. The §10.12 row change is outside my files (cross-section). |
| db-settings.md §6.7 llm_stages default | spec_change | applied | §6.7 `llm_stages` row | Default `{}`; stage → `{provider, model, effort}`, no other fields, effort `low`..`max`, default `medium` (`settings.py:101-110`, `:125`). |
| db-settings.md library_root_win validation | spec_gap | applied | §6.7 `library_root_win` row | Drive-letter form only (`^[A-Za-z]:[\\/]`, no NUL); UNC is 400; existence and local drive left to §13 (I didn't claim the library checks it). |
| nq-worker-fake.md 1 (--placement or --device) | spec_change | partly | §6.7 `nq_placement` row and bullet | §6.7 already says `cpu`/`gpu`; added that they name §16.4's `cpu_int8`/`gpu_fp16`, plus the owner-review marker. §16.1/§16.4 edits are cross-section. |
| w1-decide.md 8b (nq_placement stored as cpu) | spec_change | partly | §6.7 `nq_placement` row and bullet | As above; §16.4/§16.8 cross-section. |
| window-rules.md 21 (setting values) | spec_change | partly | §6.7 `nq_placement` row and bullet | As above; §16.4/§16.8 cross-section. |
| routes-state.md §6.8 catalogue contents | spec_gap | applied | §6.8 `GET /api/v1/engines` bullet | Engines with a `tts` model; ASR models are the judge's; labels and `pilot` from `envs.py:179-197`; no cloud engine before M4b. |
| routes-state.md §6.8 health.state not installed | spec_change | partly | §6.8 EngineView `health` row | No stamp: `installed: false`, `not_run`, reason names `setup/setup-engine.sh <env>`; stale lock, missing interpreter, drifted packages: `fail` (`envs.py:94-142`). The §14.7 `stamp` row is cross-section. |
| e2e-slice-status.md 1c (fake mode lists one preset) | spec_gap | partly | §6.8 EngineView `presets` row | Fake: `[{"key": "default", "label": "Built-in voice"}]`; real: `[]` (`envs.py:229`). §9.3.1 is cross-section. |
| routes-booth.md §6.9 voice | spec_change | applied | §6.9 `voice` row; §6.8 `presets` row | Shape check, then only `{"preset": "default"}` in M0; `voice_id` from M1a. |
| pipeline-flow.md Voices | spec_gap | applied | §6.9 `voice` row | One M0 voice, the built-in conditionals; host gets `voice_key: null` (`scheduler.py:766-768`, `:815-816`). |
| pipeline-flow.md §6.9 vs §15.8 (350 limit) | spec_change | partly | §6.3 `text_too_long` row; §6.8 `models` row; §6.9 `text` row | Safe call length (350) on NFC text without fault tokens; details `{"field": "text", "limit_chars": int}` (no `chars`: the code sends none); host `max_chars` 1,000 noted in §6.8. §15.8 is cross-section (15.md already shows it folded by its own worker). |
| routes-booth.md §6.9 fault field | spec_gap | applied | §6.9 `fault` row | One object or a list; appended as `{{fault:…}}` tokens; `details.field` `fault` (`routes/booth.py:70-90`). |
| routes-booth.md §6.9 when / switch_needed | spec_gap | applied | §6.9 `when` row | Bad value 400 (`details.field` `when`); M0 never answers `switch_needed`. |
| routes-booth.md §6.9 confirm | spec_gap | applied | §6.9 `confirm` row | Non-null `confirm` on a free engine is 400 (`details.field` `confirm`). |
| routes-booth.md §6.9 error order | spec_gap | applied | §6.9 bullet after the 202 | Order taken from the code, which has two checks the fold's list lacks: fault tokens typed without `--fake` (route) and the M0 voice and ParamSpec checks inside the flow (`routes/booth.py:250-278`, `scheduler.py:733-780`). |
| routes-booth.md §6.9 paging | spec_gap | applied | §6.2 Lists row; §6.9 list routes | A cursor the route didn't issue is 400 with its message; Booth list newest first by creation order, takes by `created_at` then creation order. |
| pipeline-flow.md §6.9 event order | spec_change | applied | §6.9 Events bullet; §7.4 ordering rule 2 | Numbered order: generate's events, take, check's first event, generate done, check's later events, verdict take before check done. Deltas and `work_item.progress` stated outside the strict order, since §7.4 flushes deltas at 250 ms and throttles progress (a held progress is dropped by `done`). §7.4 rule 2 now also puts the verdict's `take` before the check item's `done`. |
| scheduler-items.md §6.9 pause | spec_gap | applied | §6.9 queue paragraph | Queued → `waiting`/`lane_paused`; new items wait while paused; resume releases only those; the GPU lane pauses `owner` unless already paused (`scheduler.py:458-487`). |
| fault-engine-killed.md (queue's pause reason after a restart) | spec_gap | partly | §6.9 queue paragraph | `<check>_failed` (M0: only `lease_dir_failed`), else `restart_recovery`, else `restart` (`__main__.py:494-502`). The §13.5.2 step 7 edit is cross-section. |
| engine-wiring.md 10 (queue resume also resumes the lane) | spec_gap | applied | §6.9 queue paragraph; §6.11 `lane/resume` row | `owner` or `restart` lane pauses resume with the queue (owed canary first); others need `POST /api/v1/gpu/lane/resume`; owner-review marker. |
| scheduler-items.md §6.9 cancel of a running item | spec_gap | applied | §6.9 cancel paragraph | Queued/waiting cancel at once; dispatched only sets `cancel_requested_at` unless still waiting in the arbiter; owner-review marker (empty `mid_call_cancel_kinds`, `registry.py:311` declares `step`). |
| routes-booth.md §6.10 missing file | spec_change | applied | §6.10 `If-None-Match` and Missing file rows | Non-`present` `file_state` or a failed stat is 404 (`details` `{"take_id"}`); only a `present` row is set to `missing`; 304 before Range with the base headers. |
| routes-booth.md §6.10 HEAD | spec_gap | applied | §6.10 audio paragraph | Same status and headers as GET, `Content-Length` and 206/`Content-Range` included, no body. |
| routes-gpu.md §6.11 wiring | spec_gap | applied | §6.11 bullet under the table | Idle view without a stack; a route needing it is 503; only a partly wired engine answers so, since the live one builds the stack before serving. |
| routes-gpu.md guard/decisions: validation and the settings event | spec_gap | applied | §6.11 `guard/decisions` row | Other `app` is 400 (`details` `field`, `known`); a `settings` event is published (`routes/gpu.py:141-152`). |
| routes-gpu.md incident reveal | spec_gap | applied | §6.11 `reveal` row | 409 `conflict` with no folder on disk. |
| routes-gpu.md guard/check | spec_gap | applied | §6.11 `guard/check` row | A guard that fails is logged; still 202. |
| arbiter-lane.md §10.5.5 before there are measurements | spec_change | partly | §6.12 `wait.min_s`, `wait.max_s` row | `source` `measured`, `bounds` or `none`; owner-review marker. §10.5.5 text is cross-section. |
| arbiter-lane.md §10.5.5 wait kinds | spec_gap | partly | §6.12 `wait.kind` row | Order of precedence switch, compile, load, queue, none (`arbiter.py:1408-1430`); owner-review marker. §10.5.5 text is cross-section. |
| arbiter-lane.md §10.5.5 pauses | spec_gap | partly | §6.12 `wait.pauses` row | Arbiter entries `{kind, host, chapter_id, requests}` (`requests` a count; `background` entries too), route adds `project_id`; owner-review marker. §10.5.5 text is cross-section. No M1 route design added. |
| views.md §6.16 GpuStatus vs §10.5.6 | spec_change | partly | §6.16 paragraph under the GpuStatus table | Mapping folded into §6.16 (my file); the §10.5.6 sentence is cross-section. Code follow-up: the routes pass only `fake` per host and a fixed NQ object (`routes/gpu.py:76-81`), so a host's `env_key` and `bound_s`, the device `name`, `nq.judge_id` are always null and `nq.host_state` always `absent` in M0. |
| host-pool.md status: the hosts shape | spec_change | partly | §6.16 GpuStatus mapping paragraph | Same mapping (`hosts[].host` → `host_key`, `env_key`/`fake`/`bound_s` from elsewhere). The §10.5.6 sentence is cross-section. |
| views.md lease.state values | spec_gap | applied | §6.16 GpuStatus `lease` row | `ours`, `other`, `waiting`, `free` (`views.py:389-409`). |
| views.md model loaded_at in hosts[].models[] | spec_change | applied | §6.16 GpuStatus `hosts` row | A model's `loaded_at` is its host process's start. |
| views.md WorkItemView priority | spec_gap | applied | §6.16 WorkItemView `priority` row | recovery and interactive → interactive, production → normal, background → background. |
| views.md WorkItemView wait, progress and eta_s | spec_gap | applied | §6.16 WorkItemView `progress`, `wait` rows | Also states that M0's view calls pass none of the live values (every `work_item_view` call site passes only the row: `routes/booth.py:281`, `:356`, `:365`, `wiring.py:413`), so `progress`, `eta_s`, `wait.holder`, `wait.eta_s` are null in M0 views. |
| views.md SegmentView engine_key, model_key, voice | spec_gap | applied | §6.16 SegmentView rows | Newest non-cancelled generate item, else newest take's recipe; `last_error` from a failed or quarantined newest generate item. |
| views.md voice object (6.9) | spec_gap | applied | §6.16 new "The voice object" paragraph | `{"preset": key}` (recipe's `provider_voice_id`, else `voice_engines`, else `default`), `{"voice_id": id}`, null when the recipe names none. |
| views.md TakeView audio_state and mock | spec_gap | applied | §6.16 TakeView `audio_state`, `fake`/`mock` rows | `missing` for `missing`, `corrupt`, `purged`. Code follow-up: `purging` reads `present` (`views.py:279`) while the audio route answers 404 for it (`routes/booth.py:208`). |
| views.md TakeView nq.check_state | spec_gap | applied | §6.16 TakeView `nq` row | Mapping from the newest `check` item's status (`views.py:52-54`). |
| views.md WorkSummary attention | spec_change | applied | §6.16 WorkSummary | `quarantined` and `check_before_resend`; M4b adds confirmations; hung/wedged lanes show in LaneView. |
| incident-notes.md AlertView's `kind` and `tray` | spec_change | applied | §6.16 AlertView; §7.7 Who shows it | Owner-review marker. Code follow-ups: `views.alert_view` (`views.py:43`, `:497-502`) drops `kind` and `tray`, so `GET /api/v1/admin/status` (`routes/admin.py:153`) never serves them; the launcher decides by its own poll's `ui_clients` and ignores `tray` (`VoxPop.cs:4798-4831`); the UI never raises a Chrome notification (`ui/src/lib/notify.ts` `notifyDesktop` has no caller). |
| e2e-slice-status.md 1d (a take's voice is null) | code_followup | code follow-up | §6.16 voice object | No spec change beyond the general rule (null when the recipe names no voice). Follow-up: record the preset in the recipe (`scheduler.py:878-887` passes no `provider_voice_id`) so an M0 Booth take shows `{"preset": "default"}`; §12.5.2's source for `provider_voice_id` ("the voice's per-engine record") has no row for the M0 preset (cross-section). |
| events-stream.md §7.2/§7.3 routing of segments.delta and take | spec_gap | applied | §7.2 new bullet | Class topic from the publisher, `segment:<id>` derived by the bus, chosen per stream at flush; `take` to `booth` or `segment:<take.segment_id>` (`events.py:201-206`, `:294-326`; `wiring.py:149-157`). |
| events-stream.md §7.2 the 65th topic | spec_gap | applied | §7.2 topics bullet; §7.8 test 4 | De-duplicated first; > 64 is 400 with `details` `{"field": "topics", "limit": 64}`, before the pattern and existence checks (`routes/events.py:62-79`). |
| events-stream.md §7.1 what ui_clients counts | spec_change | applied | §7.1; §6.6 AdminStatus `ui_clients` | Streams not opened with the launcher header: cookie sessions, and all streams under `--dev-no-auth` (`routes/events.py:52-59`, `:96-97`). |
| events-stream.md §7.4 the notice count | spec_gap | applied | §7.4 Notice row; §7.8 test 8 | First `count` 1 (or the publisher's), held one the latest repeat with the number of repeats (`events.py:262-292`). |
| events-coalesce.md §7.8 injected clock | spec_gap | applied | §7.8 intro | `EventBus(clock=…, call_later=…)` (`events.py:97-125`). |
| ui-api-state.md 2 (§7.2 first hello) | spec_change | applied | §7.2 Client rules | First hello PUTs only when `stream.topics` differ; later hellos always; PUT before re-read (`live.ts:177-193`). |
| ui-api-state.md 4 (unknown line in a delta) | spec_gap | applied | §7.6 new bullet | Fetched once with `GET /api/v1/segments/{segment_id}` (`booth.ts:226-238`, `:257`). |
| ui-api-state.md 7 (work_item.progress after finish) | spec_gap | applied | §7.6 new bullet | Ignore for an unknown item or one with `finished_at` (`booth.ts:134-138`). |
| engine-wiring.md 1 (no lease event: work_item.progress carries it) | spec_gap | partly | §7.3 bullet under the payload table; §6.9 Events bullet | Payloads as built (`wiring.py:447-480`), owner-review marker. §9.10 step 2 is cross-section. Note: a held "acquired" progress is dropped when the item's `done` comes within 250 ms (§7.4's progress rule), so a fast take may never show it. |
| engine-wiring.md 15 (no events before serving) | spec_gap | applied | §7.4 Volume | Owner-review marker. Code follow-up and cross-section: notices raised before `VP_READY` reach no client either, which §13.5.2 step 7's recovery notice (published at start-up step 12, `recovery.py:354-361`, `__main__.py:484-486`) and the start-up `gpu_paused` notices (`wiring.py:308-311`; these do stay in the alert list) need; the spec text was left saying only that state reaches each stream's `hello`. |
| incident-notes.md gpu_wedged always shows | spec_change | applied | §7.7 Who shows it; the *Decided here* bullet | Existing marker kept and extended as the fold says; owner-review marker added. |
| incident-notes.md incident:<id> only for device incidents | spec_change | applied | §7.7 table `incident` row and the marker bullet under it | `evidence.py:1776-1781`, `:1861-1869`. |
| incident-notes.md §7.7 once per key | spec_gap | applied | §7.7 Alerts bullet | No second alert or alert notice for 24 h; memory only (`evidence.py:1414-1459`). Corrected the fold's "ignored, alert and notice alike": the callers fall back to a plain notice (`wiring.py:503-523` keeps the `alert_key` on it; `notify`, `evidence.py:1386-1395`; the lease log, `:1169-1174`); only the incident notes publish nothing more. |
| incident-notes.md waits that reach the tray after 15 minutes | spec_gap | applied | §7.7 table rows and bullet | Code follow-up: nothing raises a `card_shared:<req id>` alert in M0 (the key exists, `evidence.py:1338`; the arbiter's episode notice carries the `req_id` for "the notifier", `arbiter.py:819-823`, but no notifier escalates it). `lease_wait_long:<req id>` is raised by the lease log (`evidence.py:1169-1172`). |
| evidence-trail.md §10.10.4 long waits | spec_gap | partly | §7.7 table rows and bullet | The §7.7 rows and the once-per-request rule; the §10.10.4 bullet is cross-section. |
| incident-notes.md gpu_paused reasons | spec_change | applied | §7.7 table `gpu_paused` row | Union of reasons; every `gpu_paused` notice (`evidence.py:1386-1395`). |
| incident-notes.md NoticeBoard.notify | spec_gap | partly | §7.7 bullet | Keyed by the second; a same-second repeat is a plain notice; level from §10.10.7. The §10.10.7 part is cross-section. |
| incident-notes.md §7.7 texts | spec_gap | applied | §7.7 title/text bullet | Default titles (`evidence.py:163-171`), the incident text and its notice's error sentence, `count` 1. |
| events-stream.md §7.1 bye when shutdown is requested | already_in_spec | code follow-up | §6.2 Shutting down; §6.17 test 6; §7.1; §7.3 `bye` row; §7.8 test 7 | Resolved with engine-shutdown 1 (the classifier's own call there): §4.6 step 1 keeps SSE working until step 5, so §6.2, §7.1 and §7.3's "shutdown begins" now say step 5 explicitly instead of contradicting §4.6. The code (`app.py:439` closes the bus in `request_shutdown`) and `tests/test_events_stream.py:250-265` should follow; `serve` already closes it at step 5 (`__main__.py:840`). Owner may prefer the as-built reading. |
| engine-shutdown.md 1 (SSE keeps working until step 5) | code_followup | code follow-up | §6.2, §6.17 test 6, §7.1, §7.3, §7.8 test 7 (clarified only) | Spec stays with §4.6 step 1; I clarified my sections' wording to match it (see the row above). |
| events-stream.md §7.2 "applies from the next flush" | already_in_spec | rejected | §7.2, §7.4 | Already: "A change of topics applies from the next flush"; Delta row flushes every 250 ms (`events.py:294-326`). |
| events-stream.md §7.2 Lab topics are 404 before M4 | already_in_spec | rejected | §7.2 | Already covered by the 404 for a missing record (`routes/events.py:74-75`). |
| events-stream.md §7.3 the gpu cadence | already_in_spec | rejected | §7.3 `gpu` row | 10 s per stream (`routes/events.py:25`, `:104`) and 2 s while busy (`wiring.py:62`, `:535-547`) match the row. |
| events-stream.md §7.1 frame safety | already_in_spec | rejected | §7.1 | Already: no NaN, all text through 5.4.4 (`routes/events.py:36-49`). |
| skel-ui-state.md §6.7 client.ts has no getState | already_in_spec | rejected | §6.7, §6.10 | How the UI splits its client is not a SPEC contract. |
| skel-ui-state.md §7.3 hello carries the whole StateView | already_in_spec | rejected | §7.3, §7.6 | Already; the hooks are UI-internal. |
| events-coalesce.md §7.8 test 9 is split | already_in_spec | rejected | §7.8 | A test-file split, not a contract change. |
| events-coalesce.md §7.8 test 2's bounds | already_in_spec | rejected | §7.8 | "At most 41" already; the lower bound is the test's own check. |
| host-pool.md Tier 2 (§10.6.2) is refused | already_in_spec | rejected | §6.7, §6.17 test 9 | Already: `keep_models_loaded: true` is 409 before a probe has passed. |
| slice-t0.md Run 2 test-side fixes | spec_change | rejected | — | Nothing in §6/§7: §7.3 rightly has no lease event (see engine-wiring 1). The §9.10 step 2 rewrite is cross-section. |
| chip-engine.md 6 (Tooltip) | already_in_spec | rejected | §6.6 `tooltip` | Already: at most 63 characters, in the chip's words. |
| ui-api-state.md 3 (resync on overflow) | already_in_spec | rejected | §7.6 | Already: "every `hello` with `resync`". |
| ui-api-state.md 5 (ordering by updated_at) | already_in_spec | rejected | §7.2, §1.3 | Already: newer by `updated_at`; §1.3's fixed format makes string order time order. |
| ui-api-state.md 6 (reply bodies) | already_in_spec | rejected | §7.2, §6.11 | Already: `{"stream": {"id", "topics"}}`, `{"ok", "path_win"}`. |
| ui-chip.md 2 (§18.8.5 action routes) | spec_gap | rejected | — | Every route it names is already in §6.4/§6.9/§6.11; the Route column is §18.8.5's (cross-section). Note: `stop_hung` from the quit chain hits the 503 problem recorded under app-core shutting down. |
| openapi.md 2 (success and error bodies on a sample) | code_followup | code follow-up | §6.17 test 1 | Spec stays ("every"); `test_openapi.py:45-66` samples 7 GET routes and 4 errors. |
| launcher-window.md 4.9 status fields vs 6.6 | spec_change | rejected | — | §6.6 already has the names the launcher reads; the §4.9 rewrite is cross-section. |
| launcher-window.md 4.9 notifications "in id order" vs 7.7 "once per key" | spec_change | rejected | §7.7 | §7.7 already says once per key per launcher run; the §4.9 rewrite is cross-section. Conflict to note: the launcher's rule "marked seen without a balloon while a UI is connected" (`VoxPop.cs:4798-4831`) is its own poll's split, not the engine's `tray` (code follow-up under incident-notes `kind`/`tray`). |
| launcher-window.md nonce route /admin/nonce vs /admin/nonces | spec_change | rejected | — | §6.4/§6.6 already `/api/v1/admin/nonces`; §4.9 is cross-section. |
| launcher-window.md hung-choice route `{"decision"}` | spec_change | rejected | §6.11 | §6.11 already has the route and `{"decision"}`; §4.9/§4.10 are cross-section. See the 503-during-shutdown follow-up. |
| suite-green.md 2 (quit chain's `{"mode"}` body) | spec_change | rejected | §6.6 | §6.6 already `{"mode": …}`; §4.10/§4.9 cross-section. |
| launcher-selftest.md §4.10 step 3 body | spec_change | rejected | §6.6 | As above. |
| ui-mock.md 7 (take audio as audio/wav in the mock) | spec_gap | rejected | §6.10 | The engine's route stays `audio/flac`; the mock row is §9.13's (cross-section). |
| fault-hung-host.md 2 (lane hung; notice has no host or actions) | spec_change | rejected | §7.3 | §7.3's `notice` payload already has no host or actions; §9.11/§18.8.5 cross-section. |
| skel-ui-e2e-mock.md 3 (QcFlag/QcReport declared locally) | code_followup | code follow-up | — | Delete the dead LyreBird `qc()` and its types from `ui/mock/audio.ts`. |
| fault-engine-killed.md field name work.paused_reason | already_in_spec | rejected | §6.16 WorkSummary | Already `paused_reason` in `{"work": WorkSummary}`. |
| e2e-slice-status.md 4 (§9.10 step 2 state words) | already_in_spec | rejected | §6.16 | `state` is §12's word; `kind` separates generate from check. |
| e2e-slice-status.md 6 (§9.10 step 6 reads the take's `nq`) | spec_gap | rejected | — | §6.16's `nq` already has `check_id`, `judge_id`, `verdict`; §9.10 is cross-section. |
| admission.md §10.7.3 headroom settings keys | spec_gap | rejected | §6.7 | §6.7 lists neither key, which matches M0 (`settings.py` registers neither); the §10.7.3 text is cross-section; registering them is a code follow-up (with db-settings' raise-only rule). |
| engine-wiring.md 2 (take and work_item payloads) | already_in_spec | rejected | §7.3, §7.4 | Already §7.3's payloads; interactive only. |
| engine-wiring.md 3 (publishers read the database per change) | code_followup | code follow-up | §7.4 Volume | Spec stays (owner review flagged): views are built from SQL per change (`wiring.py:405-440`, `:535-547`); an in-memory path is due before M1b's chapter renders publish. |
| engine-wiring.md 4 (§7.3 gpu cadence) | already_in_spec | rejected | §7.3, §7.4 | Matches "every 2 s while busy, every 10 s otherwise". |
| engine-wiring.md 14 (last_user_action isn't recorded) | code_followup | code follow-up | — | §10.9.4 stays; record the last state-changing UI request and pass it to `wire_gpu` (`wiring.py:707-717`). |
| engine-wiring.md 17 (test_slice.py's step changes) | superseded | rejected | — | Applied by slice-t0; each matches §6.9/§6.16 as written. |
| recovery.md §13.5.2 step 7: start paused | already_in_spec | rejected | §6.9 | Already; §6.9 now also lists the reasons (fault-engine-killed). See engine-wiring 15 for the lost start-up notice. |
| skel-ui-lib.md §18.2/§6.5 the api object | superseded | rejected | — | Later units added the routes. |
| skel-ui-lib.md §7.3 event names | already_in_spec | rejected | §7.3 | The `chip` event it mentions is now in §7.3 (e2e-slice-status 1b). |
| fault-fork-cpu-isolation.md §5.6 test 10 | code_followup | code follow-up | — | `paid_mode_*: live` is still accepted (`settings.py:122`); §5.5.2 and §6.13's 409 stay. |
| routes-gpu.md lane/resume 409 | already_in_spec | rejected | §6.11 | Already 409 for not paused or wedged. |
| routes-gpu.md guard/decisions: the `unknown` key | code_followup | code follow-up | §6.11 | Spec stays (`app` from §10's table); the route accepts `unknown` (`routes/gpu.py:143`), which §10.8.6 never remembers, and no route reaches `arbiter.proceed_once` (owner review flagged). |
| routes-gpu.md host decision | already_in_spec | rejected | §6.11 | "else 409 `conflict`" covers an unknown host. |
| db-settings.md §12.8 raise-only keys | code_followup | code follow-up | — | No raise-only key exists in M0; add the mechanism with the headroom keys. |
| db-settings.md keep_models_loaded: true 409 | already_in_spec | rejected | §6.7 | The PATCH never passes a probe result, so M0 always refuses, as §6.7 says. |
| incidents-settle.md §10.9.8 where sleep and resume live | already_in_spec | rejected | §6.6 power row | Already; `SleepWatch` is implementation. Owner review is §10.9.8's. |
| incident-notes.md §4's launcher wording vs `alerts` | spec_change | rejected | — | §6.6/§7.7 already use `alerts`; the §4.9 rewrite is cross-section. |
| engine-startup.md 2 (`health_token` vs `launch_token`) | code_followup | code follow-up | §6.5 | §6.5 stays (`launch_token` only); drop `health_token` from `VP_READY` (cross-section §4.7, §4.9). |
| app-core.md Engine | already_in_spec | rejected | §6.5 | `state` `ready`/`stopping` already; class layout is §19's. |
| app-core.md routes/ | already_in_spec | rejected | §6.15, §19 | Registration order is implementation. |
| app-core.md Not done here | superseded | rejected | — | Built by later units (`routes/admin.py:228`, `tools/export_openapi.py`). |
| routes-admin.md close_behaviour has no in-memory source | already_in_spec | rejected | §6.6 | The memory-only rule already covers it; the cache is implementation. |
| routes-admin.md work.paused_reason reads the private field | superseded | rejected | — | `Scheduler.pause_reason` exists now (`scheduler.py:450-452`). |
| routes-admin.md tooltip from memory-only ChipInputs | code_followup | code follow-up | §6.6 `tooltip` | Spec stays; `chip_view` and the admin tooltip feed only some of §18.8.3's inputs (`routes/admin.py:146-156`, `routes/state.py:45-78`), so hung, wedged, incident, breaker and the rest never show (owner review flagged). |
| routes-admin.md /admin/power without a sleep_watch part | superseded | rejected | — | The engine always wires `sleep_watch` (`wiring.py:243`). |
| routes-admin.md /admin/shutdown | already_in_spec | rejected | §6.6 | Already; the row was reworded under launcher-window. |
| routes-admin.md /admin/queue without a scheduler part | superseded | rejected | — | The engine always has `scheduler`. |
| routes-admin.md /admin/unload | already_in_spec | rejected | §6.6 | Already. |
| routes-state.md §6.8 POST …/check | already_in_spec | rejected | §6.8 | Already 202 with `running`, background check, `engine` event. |
| routes-state.md §6.7 GpuStatus in state | superseded | rejected | — | `gpu_status` is always wired. |
| routes-state.md No app.py change needed | already_in_spec | rejected | — | Not a mismatch. |
| e2e-harness.md §9.9.1 routes and admin status | already_in_spec | rejected | §6.4, §6.6 | Already. |
| auth-requests.md headers: uvicorn flags | code_followup | code follow-up | §6.2 Transport | Spec stays (`ws="none"`, no `Server` header); `__main__.py:813-814` sets neither `ws="none"` nor `server_header=False`. |
| routes-booth.md §6.9 params honesty | already_in_spec | rejected | §6.9 `params` | Matches §6.9 and §0 rule 12. |
| routes-booth.md §6.9 segments.delta | already_in_spec | rejected | §6.9, §7 | Already. |
| fault-cuda-incident.md 3 ("owner attended" in a live engine) | code_followup | code follow-up | — | Same as engine-wiring 14 (owner review flagged). |
| launcher-start.md §4.8 step 7: the health token | spec_change | rejected | §6.5 | §6.5 already serves only `launch_token`; §4.7/§4.8/§4.9/§4.12 are cross-section. |
| launcher-start.md §6.6 vs §4.9 routes (D19) | spec_change | rejected | §6.6 | §6.6 already right; §4.9/§4.10 cross-section. |
| arbiter-lane.md §10.8.6 where remembered choices live | spec_change | rejected | §6.7 | §6.7's `gpu_guard_decisions` already matches the code; §10.8.6/§10.10.6 cross-section. |
| chatterbox-patches.md §15.12 a text over 350 | spec_change | rejected | §6.9 | §6.9 covered by pipeline-flow; §15.8 cross-section (already folded in 15.md by its worker). |
| launcher-quit.md §4.10 step 3 vs §4.9 table: the hung-choice route | spec_change | rejected | §6.11 | §6.11 already right; §4.9 cross-section. |
| launcher-quit.md §4.10 step 3 body | superseded | rejected | — | Superseded by launcher-selftest. |
| ui-settings.md 18.9.3 Paths, About, Weights (what M0 shows) | spec_change | rejected | §6.7, §6.8 | §6.7/§6.8 carry none of those fields, which is M0 as built; §18.9.3 cross-section. |
| ui-settings.md the engine should report them | code_followup | code follow-up | §6.7, §6.8 | Paths, `schema_version`, weights and the lease directory (M1; no M1 design added). |
| ui-settings.md Paths "Open" button | spec_change | rejected | §6.11 | §6.11 has only the incident reveal; §18.9.3 cross-section. |
| ui-settings.md General reduce_motion | code_followup | code follow-up | §6.7 | Register `reduce_motion` (§18.9.3 defines it; §6.7 lets §18 add keys). |
| ui-settings.md Role "Checker (NQ)" | spec_gap | rejected | §6.8 | EngineView has no role field (true as built); §18.9.3 cross-section. |
| ui-booth.md §18.6.6 a Select of the voices | spec_change | rejected | §6.8, §6.9 | §6.8/§6.9 now say what the UI reads. Cross-section warning: the fold's "limit is the default model's `max_chars`, 350 if absent" would codify a bug: `max_chars` is 1,000 (`envs.py:227`), so the Booth counter (`BoothPreview.tsx:183`) allows lines the engine refuses over 350. Code follow-up: expose the safe call length to the UI (`capabilities` is null in M0). |
| ui-booth.md "take (unmastered)" in the PlayButton label | spec_gap | rejected | §6.10 | §6.10's note already names it; the label is §18.6.6's (cross-section). |

## Seen while folding, not in any item

Discrepancies between §6/§7 and the code that no erratum records. I didn't change the spec for
them; each needs the owner's call (spec or code).

| Where | Spec says | As built |
|---|---|---|
| §6.3 `param_not_supported` | `details` `{"engine_key", "param"}` | `{"field": "params", "param"}` (`routes/booth.py:114-116`, `scheduler.py:770-777`) |
| §6.3 `engine_unavailable` | `details` `{"engine_key", "health": {…}}` | `{"engine_key"}` only (`routes/booth.py:255-257`) |
| §6.3 `too_many_streams` | `details` `{"limit": 16}` | no details, so `{}` (`routes/events.py:98-100`) |
| §6.7 StateView `work` | WorkSummary (6.16), with the queue's pause | `views.work_summary(engine.db)` with no pause or GPU lane (`routes/state.py:86`), so `GET /api/v1/state` and every `hello` say `paused: false` while the queue is paused; `GET /api/v1/queue` and `work.summary` use `routes/admin.py:191-199` and are right |
| §7.3 `work_item` "changed state" | published when the item's state changes | published on every change the work store reports, e.g. `cancel_requested_at` set on a dispatched item (`wiring.py:405-413`, `scheduler.py:290-301`) |
| §7.2 `lab:<id>` class topic (M4) | a Lab line's deltas go under `lab:<id>` | `wiring.segment_delta` uses `chapter:<id>` for any non-Booth line (`wiring.py:149-157`); harmless until M4 |

## Check

Independent check of the fold above (2026-12-22). For every row marked applied or partly, I read
the erratum, re-derived the as-built rule from the cited code (and the code around it), and read the
new text in 06.md and 07.md against it and against the pre-fold split (`git show HEAD:` of both
files). For every rejected and code follow-up row I checked the reason against the code. I also read
both files whole for contradictions the fold introduced. Edits are in 06.md and 07.md only.

### Verified as folded

These hold: true to the code, complete for §6/§7, consistent with the rest of the two files.

| Rows | Checked against |
|---|---|
| openapi 3; ui-api-state 1 | `tools/export_openapi.py:20-79` (temp fake engine, `render`, `newline="\n"`); `ui/tests/client.test.ts:155-163`, `:241-245` |
| app-core query parameters, request bodies, 405 | `app.py:222-312` (413 declared then counted, 415 only when a body is present, 400), `:322-345`, `:533-542`; every M0 body route has a required body model (`routes/*.py`), and a missing one is FastAPI's validation error, mapped to 400 (`app.py:162-164`) |
| app-core shutting down (the static and unknown paths, after auth) | `app.py:246-249` inside `AuthMiddleware` (`app.py:508-510`); the hung-choice exemption is §4.6 step 1's (04.md:194-197), see below |
| launcher-window session end; engine-wiring 11; engine-shutdown 3 | `VoxPop.cs:4441-4459`, `:3306-3313`; `routes/admin.py:277-287`; `__main__.py:646-652`, `:830-832` |
| engine-shutdown 4; routes-admin memory only | `__main__.py:597-614`, `:807-809`; `routes/admin.py:37-90`, `:135-160`, `:203-216` |
| e2e-slice-status 1b | `routes/state.py:45-88`; `wiring.py:535-560`; `events.py:217-218` (an unlisted type is a state change) |
| routes-state PATCH, catalogue, health; e2e-slice-status 1c | `routes/state.py:104-117`; `envs.py:96-147`, `:179-197`, `:220-231` |
| engine-wiring 16; host-pool range; db-settings `llm_stages`, `library_root_win`; the three `nq_placement` rows | `wiring.py:255-271`, `:721-723`; `host_pool.py:484-489`; `settings.py:24`, `:71-74`, `:101-130` |
| routes-booth voice, fault, when, confirm, error order, paging, missing file, HEAD; pipeline-flow voices, 350 limit, event order | `routes/booth.py:70-117`, `:119-139`, `:195-242`, `:250-316`; `scheduler.py:733-816`, `:859-875`, `:924-926`, `:981-983`; `scheduler.py:626-645` (the generate's `done` event comes after `apply`, which announces the check first) |
| scheduler-items pause and cancel; fault-engine-killed pause reason; engine-wiring 10 | `scheduler.py:285-311`, `:458-502`; `__main__.py:385-404`, `:494-502`; `incidents.py:1524-1541` |
| routes-gpu wiring, guard/decisions, reveal, guard/check | `routes/gpu.py:41-47`, `:98-152`, `:207-214`; `app.py:422-426` |
| arbiter-lane (3 rows) | `arbiter.py:150-158`, `:856-890`, `:1395-1466` |
| views (9 rows); host-pool hosts shape | `views.py:43-58`, `:154-206`, `:229-333`, `:349-466` |
| incident-notes (8 rows); evidence-trail long waits | `evidence.py:155-172`, `:1147-1180`, `:1325-1459`, `:1776-1781`, `:1857-1869`, `:1932-1935`; `wiring.py:503-523` (the fold's correction of "alert and notice alike" is right: every caller but the incident notes falls back to a plain notice) |
| events-stream routing, 65th topic, `ui_clients`, notice count; events-coalesce clock | `events.py:97-133`, `:181-218`, `:262-326`; `routes/events.py:52-79`, `:92-111` |
| ui-api-state 2, 4, 7 | `ui/src/state/live.ts:171-193`; `ui/src/state/booth.ts:100-104`, `:134-138`, `:224-257` |
| engine-wiring 1, 15 | `wiring.py:396-422`, `:447-480`; `__main__.py:784-826` (`gpu.start()` and the trail run before `VP_READY`) |

All 20 "Decided in the M0 build" markers sit with an owner-review row, and the 7 existing
*Decided here* markers and the M1+ reservations are kept.

### Corrected

1. **§6.1.** "names each operation, and its response schema's title, after its own method
   (`<name>_<method>`)" put both under one pattern; the title's last word becomes the capitalised
   method (`export_openapi.py:52-57`). Reworded.
2. **§6.2 Lists; §6.17 test 5.** "A cursor the route didn't issue is 400" over-claimed: a cursor of
   the right shape is accepted whoever made it. Only one that doesn't decode (`app.py:388-396`) or has
   the wrong shape (`routes/booth.py:126-128`, `routes/gpu.py:182-185`) is 400. Now "a malformed
   cursor".
3. **§6.2 Shutting down.** The row follows §4.6 step 1 (rightly) but cited `app.py:246-249`, the code
   that breaks it. The citation is now an explicit as-built note (the hung-choice route is refused;
   `request_shutdown` closes the bus at once, `app.py:439`), as 15.md and 16.md mark their follow-ups.
4. **§6.2 Transport.** As-built note for the auth-requests follow-up (`__main__.py:813-814`).
5. **§6.6 example.** `"bound_s": 42.0` contradicts the new `drain` row: with a command in flight its
   host is live, so `bound_s` is at least the teardown timeout (60 s or more in real mode,
   `host_pool.py:129-138`) plus the 120 s settle. Now 237.0 (57 s left, 60 s, 120 s).
6. **§6.9 queue pause.** "items enqueued while paused wait the same way" also caught the items a
   result's transaction queues (a new take's check): those are inserted `queued`
   (`states.py:217-227`) and stay so, and nothing is dispatched while paused (`scheduler.py:565-566`).
   Now as 12.md:1173 has it.
7. **§6.9 cancel marker.** `cancel="step"` is `registry.py:312`, not `:311`.
8. **§6.16 TakeView `audio_state`.** The fold made `purging` read `present`, while the same fold's
   §6.10 answers 404 `file_missing` for it. The routes-booth erratum decides "any `file_state` other
   than `present`" explicitly; the views erratum doesn't consider `purging`. The contract is now
   `present` only for `present`, with an as-built note (`views.py:279`; the fold's follow-up).
9. **§6.16 GpuStatus mapping.** "null when unknown" isn't true of `kernel_log` (`unavailable`,
   `views.py:425`, `:466`) or a host's `fake` (false, `:414`). Added, with an as-built note naming the
   fields M0 leaves empty (`routes/gpu.py:76-81`; the fold's follow-up).
10. **§6.16 AlertView.** As-built note: the admin status drops `kind` and `tray` (`views.py:497-502`).
11. **§6.16 WorkSummary.** "(M4b adds those waiting for a confirmation)" named a milestone with no
    source (confirmations are 5.5.4's, M2; `check_before_resend` exists only for a paid item,
    12.md:749). Reworded without one. Added the as-built rule the fold left out: `paused` and
    `paused_reason` are the queue's, else the GPU lane's while it is `paused` (`views.py:376-379`).
12. **§6.11 guard/decisions; §6.17 test 1.** As-built notes for the fold's follow-ups (`unknown`
    accepted, no route to `arbiter.proceed_once`; the test's sample).
13. **§7.2 client rules.** "after the first, only when …" now reads "after the first, it sends them
    only when …"; lines rewrapped.
14. **§7.4 start-up bullet.** "Changes made during start-up … publish no events" read as if notices
    were meant to be lost too, against §13.5.2 step 7 (13.md:260 keeps the recovery notice). Now
    "State changes", with an as-built note: the recovery notice (step 12, before any event loop, so
    `EventBus.publish` drops it, `events.py:147-154`) and the start-up `gpu_paused` notices
    (`wiring.py:308-311`, before any stream) reach no client.
15. **§7.4 Volume.** As-built note for engine-wiring 3 (views read from the database per change).
16. **§7.7 `lease_wait_long`.** An interactive request's notice comes once, after 60 s, and its count
    never passes 1, so it never becomes the 15-minute alert (`evidence.py:1153-1157`, `:1169-1172`),
    which matches §10.10.4 ("a production request … more than 15 minutes"). The row and the waits
    bullet now say so.
17. **§7.7 waits bullet.** As-built note: nothing raises `card_shared:<req id>` (the fold's
    follow-up), and `check_wait` runs only on the lease wait's `waiting` and `holder` events
    (`wiring.py:457-462`), which the wait publishes at its start and when the holder changes
    (`lease.py:1480-1499`). Behind one holder no long-wait notice or alert ever comes. New follow-up.
18. **§7.7 Who shows it.** As-built note: the route drops `tray`, the launcher decides by its own
    poll (`VoxPop.cs:4798-4831`), and nothing calls `notifyDesktop` (the fold's follow-ups).

### Rejected and code follow-up rows

Every call holds. Two notes:
- **Streams and the hung-choice route at shutdown** (events-stream `bye`, engine-shutdown 1,
  app-core). §4.6 step 1 is explicit, and the events-stream reason for closing at once (uvicorn
  waiting on open streams) no longer applies: `serve` closes the bus at step 5 before it stops
  uvicorn (`__main__.py:839-842`). The launcher's quit chain sends "Stop it" to the hung-choice route
  after the shutdown request (`VoxPop.cs:3176-3190`, `:3253-3258`), so the 503 breaks a feature.
  Code follow-up, as the fold says; the owner may still prefer the as-built reading.
- **ui-booth §18.6.6.** Right not to fold "max_chars, 350 if absent": `max_chars` is 1,000.

The "Seen while folding" table is accurate row by row.

### More seen while checking (no erratum; not changed in the spec)

| Where | Spec says | As built |
|---|---|---|
| §7.3 `incident` event (M0) | published when an incident opens or changes | no publisher anywhere in `engine/voxpop_engine/`; the UI only lists the name (`ui/src/api/client.ts:297`) |
| §6.6 AdminStatus `work.eta_s` | the example shows 4.2 | always null: nothing supplies the `admin_eta` part (`routes/admin.py:142`; `wiring.py:239-247`) |
| §7.3 `notice` payload | `{"level", "code", "message", "ref", "alert_key", "count", "at"}`, every field present (§1.4.2) | the daily-backup notice (`__main__.py:552-554`) and recovery's (`recovery.py:70-86`) skip the notice board: no `ref`, `alert_key` or `at`; recovery's adds `adopted`, `requeued`, `held` |
| §6.16 GpuStatus `lane` | a LaneView of the GPU lane | `queued` always 0 and `eta_s` null (`routes/gpu.py:77-81` passes neither), while WorkSummary's GPU lane counts them |
| §18.8.3 chip, from §6.7/§7.3 | the queue's pause shows | `paused_restart` only for reason `restart` (`routes/state.py:75-76`, `routes/admin.py:150-151`): `restart_recovery` and `lease_dir_failed` show no paused row |
| §6.8 `presets` with §6.9 `voice` | M0's voice is `{"preset": "default"}` | a real engine lists no preset (`envs.py:229`) and the Booth offers only listed presets (`BoothPreview.tsx:92-94`, `:258` "No voices yet"), so the real-mode Booth can't perform a line |
| §6.16 GpuStatus `nq.placement` | §16's placement | the stored setting, `cpu` or `gpu`, shown at once after a PATCH though the judge changes at the next start (`routes/gpu.py:78`) |
| §10.8.6 via §7.3 | the `card_shared` notice offers its buttons | `wiring.notice` republishes it through `NoticeBoard.notice`, dropping `apps` and `req_id` (`wiring.py:503-523`) |

### Left open

- The as-built notes I added follow 15.md and 16.md. The assembly step may move them to a list of
  follow-ups instead; the contract text doesn't depend on them.
- The fold's three owner decisions (streams and the hung-choice route at shutdown; AlertView `kind`
  and `tray`) and the §6.3 `details` mismatches in the fold's table are still the owner's.
- No field in EngineView carries the safe call length while `capabilities` is null (§6.8), so no
  client can learn the 350 limit from the API; §18.6.6's "per-call limit as §6 reports it" can only
  read `max_chars` (1,000). Spec or code: the owner's call.
- Whether M0's real-mode Booth should offer the built-in voice (the presets row above), and whether
  the `incident` event stays M0.

Resume note: the check is complete (2026-12-22).
