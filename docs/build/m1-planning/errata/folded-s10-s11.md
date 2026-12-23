# Errata folded into SPEC §10 and §11 (spec-work/10.md, spec-work/11.md)

Status: DONE (started 2026-12-22, finished 2026-12-23 after a resume). Rows are grouped by section in
the order §10.2-§10.12, §11; items are grouped by their first §10/§11 target, and a few secondary
items were taken with an earlier section, as their notes say. Rows marked "(carried)" record the
second half of an item already listed. 471 items in all were given to this fold.

One row per item: errata file and item | kind | outcome | where (§n.m) | note. Outcomes:
- **applied**: §10/§11 now state the as-built rule.
- **partly**: the part in §10/§11 is applied; the rest belongs to another section (cross-section).
- **code follow-up**: the code is wrong or unfinished, so the spec stays; the fix is listed.
- **no change**: already in §10/§11 as built (checked), superseded, or a secondary item with no part
  in §10/§11 (its own section is named as cross-section).
- **rejected**: the fold was wrong and isn't made (the reason is given).

Owner-review items carry an inline marker: "*Decided in the M0 build (<unit>), owner to review:* …".

| Errata file and item | Kind | Outcome | Where | Note |
|---|---|---|---|---|
| **§10.2 and §10.3 (lease v1)** | | | | |
| lease-files.md §10.2.1 fake refusal | spec_gap | applied | §10.2.1 table, Fake row | `lease.py:157-168` (`is_real_lease_dir`: inside, same inode, hard-linked lock file; `stat`/`lstat` only). |
| lease-files.md §10.2.1 vs config-roots: the password database | code_followup | code follow-up | §10.2.1 (unchanged) | Still open: `config.py:90-108` builds `Paths.lease_dir` from `$HOME`; `LeaseClient` (`lease.py:918-922`) refuses anything but `real_lease_dir()`, so a real engine whose `$HOME` differs from `pw_dir` fails start-up. Fix: take the lease root from the password database (`lease.resolve_lease_dir`, no caller yet). |
| lease-files.md §10.2.2 check order | spec_gap | applied | §10.2.2 opening paragraph; check 1 | `lease.py:948-985` (filesystem first, then `_makedirs_private`, then checks 2-3; longest mountinfo point, unreadable mountinfo fails). |
| lease-files.md §10.2.2 notices | spec_gap | applied | §10.2.2 bullets after the list | `lease.py:971-1027` texts ("… so GPU work is paused."), `LeaseProblem(check, message, notice)` (`lease.py:116-124`). Also noted the same run's stale-`.part` and own-waiter clean-up (`lease.py:967-968`). |
| lease-files.md §10.2.2 re-running checks | spec_gap | applied | §10.2.2 check 4 and last bullet | `lease.py:948-966`, `1029-1047`. Written as built: re-runnable, but only `wiring.py:616` calls `run_checks()`, at start; nothing re-runs it on resume, so a failure lasts until restart (the fold's "the checks run again when the owner resumes" isn't built). See "Seen while folding". |
| lease-files.md §10.2.3 reader rules | spec_gap | applied | §10.2.3 new reader bullet | `lease.py:430-456` (`parse_note`), waiter app vs file name `lease.py:548-560`. |
| lease-files.md §10.2.3 bytes | spec_gap | applied | §10.2.3 writer bullet | `lease.py:380-406` (field order, default separators, no newline). Merged with lb-patch-lease's note-bytes item. |
| lease-files.md §10.2.3 liveness (c) | spec_gap | applied | §10.2.3 liveness bullet | `lease.py:844-850` (`pid_holds_lease` for a note pid outside the confirmed list). |
| lease-files.md §10.2.4 stale own waiter at start-up | spec_gap | applied | §10.2.4 second bullet | `lease.py:1228-1237`. |
| lease-locking.md concurrent waits on one client | spec_gap | applied | §10.2.4 first bullet | `lease.py:1419-1420`. |
| lb-patch-lease.md §10.2.3 and §11.3 C2: note bytes | spec_gap | applied | §10.2.3 writer bullet | VoxPop `lease.py:406` (default separators); LyreBird `patches/lyrebird-gpu-lease-v1.diff:655-661` (compact). |
| lb-patch-worker.md names: host gpu-worker-<backend>; LyreBird's purposes | spec_change (owner review) | applied | §10.2.3 `host` and `purpose` rows; §10.3.8 status example | diff:1462-1464 (`lease_host`), cover diff:195-199. No marker added: the names are LyreBird's own, recorded as data. Note `engine/tests/fixtures/lease/sister_holder.json` still says host `audiocraft` (part of lease-files' C2 fixture follow-up). |
| window-runner.md 3 (purpose cut to 40) | spec_gap, secondary | partly | §10.2.3 `purpose` row | `tools/gpu_window.py:398-400`. §17.1's sentence is cross-section. |
| fault-fork-cpu-isolation.md (VOXPOP_GPU_LEASE_DIR unset) | spec_change, secondary | no change | §10.2.1 | §10.2.1 already gives the fallback `<app home>/tmp/fake-gpu-lease/` (`config.py:257-262`). §9.2 and §9.11 test 9: cross-section. |
| config-roots.md §4.3 vs §9.2: real paths from $HOME | spec_gap, secondary | no change | §10.2.1 | §10.2.1's rule stands (lease-files follow-up above). §4.3 and §9.2: cross-section. |
| lease-files.md §10.3.8 (1)-(2): /proc/locks and a dead taker | spec_change | applied | §10.3.8 items 1-2 | `lease.py:713-728` (`find_holders`), `825-866` (`lease_state`). |
| lease-files.md §10.3.8 (3)-(4) classification | spec_gap | applied | §10.3.8 items 3-4 | `lease.py:769-805` (`classify_process`), `851-863`. Item 3 now says the sweep's *module parsing* (`lifecycle.python_module`), since the app home isn't compared. |
| lease-files.md §10.3.6 release | spec_gap | applied | §10.3.6 bullets under the steps | `lease.py:1089-1099`, `1061-1063`, `1074-1075`, `1098`. |
| lease-locking.md §10.3.2 closing the fd | already_in_spec | applied | §10.3.6 first bullet | Classifier right; `close_ofd` refusing the holding fd (`lease.py:1108-1116`) named for exactness. |
| lease-locking.md §8.10/§10.3.2 who waits (follow-up) | superseded, secondary | no change | — | Settled by protocol-loop (rows below). |
| lease-locking.md §8.10/§10.3.4 timeouts and lease_timeout | spec_change | applied | §10.3.4 timeout bullet | `lease.py:1138-1185`, `1405-1425`; `tools/gpu_window.py:1302-1305`, `1582`; the host's own `lease_wait_s: 0` behaviour from protocol-loop's "Other" (`protocol.py:1661-1712`). |
| lease-locking.md §10.3.7 when the 2.0 s window starts | spec_gap | applied | §10.3.7 second bullet | `lease.py:1100-1106`, `1430-1452`. |
| lease-locking.md §10.3.7 which notes count | spec_gap | applied | §10.3.7 third bullet | `lease.py:1124-1136`. |
| lease-locking.md §10.3.7 sections shorter than the 0.1 s check | spec_gap (owner review) | applied | §10.3.7 *Limit* bullet with marker | `lease.py:1430-1463`. The open question for both apps belongs in §20 (cross-section). |
| lease-locking.md first holder identification in a new process | code_followup | code follow-up | — | `lease.py:769-773` still imports `lifecycle` lazily (about 150 ms on first use); docs/build/followups-open.md §2. No spec text differs. |
| lease-locking.md §10.3.4 re-identifying the holder | spec_gap | applied | §10.3.4 third bullet | `lease.py:1465-1500`. |
| lease-locking.md §10.3.4 the sleep | spec_gap | applied | §10.3.4 second bullet | `lease.py:1414-1423`. |
| lease-locking.md §10.3.4 "unless another wait follows at once" | spec_gap | applied | §10.3.4 "A wait ends" bullet | `lease.py:1207-1218`, `1276-1291`, `1520-1532`. |
| lease-locking.md C6, within 1.1 s | spec_gap | applied | §10.3.4 cancel bullet | `lease.py:1410-1412`, `1475-1476`; `arbiter.py:1752-1755`. §8.11.1 and §11.3 need nothing more. |
| lease-locking.md §10.3.2 arbiter_overlap | already_in_spec | no change | §10.3.2 | `lease.py:1455-1462`. |
| lease-locking.md §10.3.6 release step 4 | already_in_spec | no change | §10.3.6, §10.10.4 | `lease.py:1089-1106`, `1307-1326`. |
| lease-locking.md §10.3.4 the vp-lease thread | already_in_spec | applied | §10.3.4 first bullet | Classifier right; the event-loop refusal (`lease.py:1258-1270`) named for exactness. |
| lease-locking.md listeners | spec_gap | applied | §10.3.4 last bullet before "On success" | `lease.py:1538-1545`. |
| lease-locking.md C5 test set-up | already_in_spec | no change | §11.3 | `tools/lease_conformance.py` exists. |
| protocol-loop.md the host's lease wait runs on the main thread | spec_change | applied | §10.3.4 first bullet | `protocol.py:2244-2281`. |
| protocol-loop.md lease in a section: the engine holds it; the host's LOCK_EX check | spec_change, secondary | partly | §10.3.2 second and third bullets | `protocol.py:1600-1712`, `2244-2281`; `arbiter.py:1690-1750`. §8.10 items 4-5: cross-section. |
| protocol-loop.md start-up: lease_fd_invalid isn't an error code | spec_change | applied | §10.3.3 step 1 | `protocol.py:1355`, `2487-2499`. §8.12.1's `internal` row (the reasons list): cross-section. |
| protocol-loop.md start-up: a GPU process without --lease-fd | already_in_spec | applied | §10.3.3 step 1 | Classifier right; made explicit (`protocol.py:1494-1496`, `2524-2525`). |
| protocol-loop.md start-up: the lease fd check | already_in_spec, secondary | applied | §10.3.3 step 1 | "by `readlink` and `fstat` only" (`protocol.py:1486-1514`). |
| worker-client.md §8.11.3 a start-up error before ready | spec_change, secondary (owner review) | partly | §10.3.3 step 1 | The §10.3.3 wording (fatal `internal`, `details.reason`, exit 1). The client's handling (§8.12.2) and its marker: cross-section. |
| arbiter-core.md the arbiter doesn't use a command's lease_wait_s | spec_change, secondary | partly | §10.3.4 timeout bullet | `arbiter.py:1660-1662`. §8.7 and §8.12.1: cross-section. |
| host-pool.md commands for a process that has gone: one client per spawn | spec_change, secondary | partly | §10.3.2 first bullet ("a fresh one at each spawn") | `host_pool.py:8-14`. §8.13: cross-section. |
| window-runner.md 4 (one lease section per GPU step on one shared OFD) | spec_change, secondary | partly | §10.3.2 last bullet | `tools/gpu_window.py:548-600`. §17.1: cross-section. |
| lb-patch-worker.md §10.3.5 "taken at once" after an unexpected exit: yield_turn=False | spec_gap (owner review) | applied | §10.3.7 last bullet, marker | diff:968-998, 2413-2422. Scoped to LyreBird: VoxPop's `EngineLease.take` (`incidents.py:1077-1105`) uses the ordinary acquire, which may yield (no `yield_turn` in `lease.py`). |
| server-shim.md 8 (the lease fd check, no --fake) | spec_gap, secondary | no change | §10.3.3 | §8.14 step 4: cross-section. |
| **§10.4 (timeouts, hung hosts, no-kill rules, sweep)** | | | | |
| host-pool.md the teardown timeout (§10.4.1 vs §8.11.2) | spec_change | applied | §10.4.1 table (teardown row's `expected_s`); bullets under it | `host_pool.py:76`, `129-140`, `962-969`, `1255-1270`. §8.11.2's `shutdown` On-expiry cell: cross-section. |
| host-pool.md the spawn bound | spec_change | applied | §10.4.1 table (spawn row); bullet under it | `worker_client.py:953-970` (`start_s`, fake floor 5 s, SIGTERM, `START_GRACE_S` 10 s scaled). |
| host-pool.md its start-timeout SIGTERM (§10.4.4) | spec_change | applied | §10.4.4 table, new second row | `worker_client.py:964-966`. |
| arbiter-core.md timeouts: VOXPOP_FAKE_TIME_SCALE scales floors, caps and default expected_s | spec_change, secondary | partly | §10.4.1 bullet under the table | `arbiter.py:179-260`. §9.6.5's row: cross-section. |
| arbiter-core.md timeouts: asr.transcribe with no expected_s gets the cap | spec_gap | applied | §10.4.1 table (`asr.transcribe` default) and bullet | `arbiter.py:182-183`, `252-258`. |
| arbiter-core.md timeouts: gpu_call_too_long is checked at submission | spec_gap | applied | §10.4.1 last bullet before the table | `arbiter.py:349-355`. |
| host-pool.md hung hosts: two clocks | spec_gap | applied | §10.4.2 step 3 | `host_pool.py:637-652`, `1365-1374`. |
| host-pool.md hung hosts: nothing else is sent | already_in_spec | no change | §10.4.2 | `host_pool.py:1365-1380`; `worker_client.py:81`. |
| host-pool.md hung hosts: Keep waiting | spec_gap | applied | §10.4.2 step 5 | `host_pool.py:662-675`. |
| host-pool.md hung hosts: the notice | spec_change (owner review) | applied | §10.4.2 step 4, marker | `host_pool.py:104-112`, `274-290`. §18.8.5's action rows are §18's (cross-section). |
| host-pool.md hung hosts: the minutes | spec_gap | applied | §10.4.2 step 4 | `host_pool.py:280-281`. |
| host-pool.md Stop it: the pool's only kill | already_in_spec | no change | §10.4.2 step 7, §10.4.4 | `host_pool.py:676-720`. |
| host-pool.md Stop it: the lease | spec_gap | applied | §10.4.2 step 7 | `host_pool.py:696-711` (takes on the host's OFD, or logs and goes on). |
| host-pool.md Stop it: the wait after SIGKILL | spec_gap, secondary | partly | §10.4.2 step 7 ("never scaled in fake mode") | `host_pool.py:77`, `1454`. §9.6.5's row: cross-section. |
| host-pool.md Stop it: which route raises the stopped_by_owner incident | spec_gap | applied | §10.4.2 step 7 ("exactly one") | `host_pool.py:676-737`; wiring `host_pool.py:1924-1930`. |
| host-pool.md no pidfd in the engine's Python | spec_gap | applied | §10.4.2 step 7 | `host_pool.py:1435-1469` (`_owner_sigkill`). The client's half is §8.2's (cross-section, already folded there). |
| arbiter-hosts.md Stop it's hold (§10.4.2 step 7) | spec_gap | applied | §10.4.2 step 7 | `host_pool.py:723-737` (released after the incident hook returns; kept when wedged). |
| arbiter-hosts.md §10.4.2's hung record | spec_gap (owner review) | applied | §10.4.2 paragraph after step 7, marker | `host_pool.py:1876-1904`, `1722-1727`. |
| arbiter-hosts.md §10.4.2 in the lane: hung hosts stop all dispatch | already_in_spec (owner review) | no change | §10.4.2 step 1 | `host_pool.py:1876-1884`; `arbiter.py:1277-1288`. Already says nothing is dispatched to any host; no marker for an already-stated rule. |
| arbiter-core.md hung hosts: lane hung, lease held, no-limit wait, late answer, Stop it | already_in_spec | no change | §10.4.2 | `arbiter.py:2046-2066`. |
| worker-orphans.md 9 (SPEC deliberately keeps a worker alive) | already_in_spec | no change | §10.4.2, §10.4.6 | Tests end their own fakes; §9.1 rule 6. |
| fault-hung-host.md 2 (lane hung, not paused; notice payload) | spec_change, secondary | no change | §10.4.2 | §10.4.2 already makes the lane `hung`; §9.11 test 5 and §18.8.5: cross-section. |
| worker-client.md §8.11.2 hung: "it sends nothing else" | spec_change, secondary (owner review) | no change | §10.4.2 | §8.11.2 and §8.12.2: cross-section. |
| worker-client.md §8.11.2 SIGUSR1 once per hung episode | spec_change, secondary (owner review) | no change | §10.4.2 step 3 | Consistent with step 3's "once"; §8.11.2 items 2 and 4: cross-section. |
| worker-client.md §8.11.2 on_late also hears of an exit | spec_gap, secondary (owner review) | no change | — | §8.11.2: cross-section. |
| worker-client.md §8.13 wait_exit(timeout) added | spec_gap, secondary (owner review) | no change | — | §8.13: cross-section. |
| arbiter-core.md requests: how each kind of cancel ends | spec_gap | applied | §10.4.3 paragraph under the table | `arbiter.py:1159-1180`, `1759`, `1862-1878`, `1913-1924`. |
| protocol-loop.md start-up: signal handlers | spec_gap | applied | §10.4.5 third bullet | `protocol.py:1553-1590`, `1357` (`IDLE_POLL_S` 0.05). |
| host-pool.md shutdown and the host's LOCK_EX (§10.4.6 vs §8.7.8) | spec_change | applied | §10.4.6 opening paragraph; step 3 | `protocol.py:2405-2426` (no lock on `shutdown`); `host_pool.py:1244`. |
| protocol-loop.md drain: exit code | spec_change | applied | §10.4.6 opening paragraph; step 5 | `protocol.py:2428-2470` (`EXIT_DRAINED`). |
| protocol-loop.md drain: when it takes LOCK_EX | spec_change, secondary | partly | §10.4.6 step 3 and the paragraph after step 5 | `protocol.py:2439-2470`. §8.11.4 step 4: cross-section. |
| protocol-loop.md drain: "the engine is gone" | spec_gap | applied | §10.4.6 step 3 | `protocol.py:2449` (`_eof`, `writer.broken`, `parent_is_gone`). |
| protocol-loop.md lease in a section: the host writes no notes | spec_gap, secondary | partly | §10.4.6 step 3 ("without a waiter note") | `protocol.py:1661-1745`. §8.10's new item: cross-section. |
| protocol-loop.md lease in a section: no LOCK_UN, no `released`, the section order | spec_change, secondary | no change | §10.3.2, §10.3.5, §10.3.6 | Recovered on resume. §10.3.2 (a host never calls `LOCK_UN`), §10.3.5 (a section ends at the terminal event) and §10.3.6 (the engine releases after it and publishes `released`) already agree (`protocol.py:1600-1614`, `2376-2384`; `arbiter.py:1789-1799`). §8.10 items 2-3 and §8.9.1: cross-section. |
| lb-patch-worker.md §10.4.6 in LyreBird | spec_gap (owner review) | partly | §10.4.6 step 3 ("without a waiter note"); §11.1 item 4 (see §11 rows) | VoxPop's own drain polls without a waiter note (`protocol.py:1602-1615`, `1716-1730`). |
| worker-orphans.md 3 (the engine is gone is a drain trigger) | spec_change, secondary | partly | §10.4.6 opening paragraph (the watcher thread named) | `protocol.py:1472-1484`, `2548`. §8.11.4 and §8.2: cross-section. |
| worker-orphans.md 1 (a fake hang outlives a dead engine) | spec_change, secondary | no change | §10.4.4 | §9.5.3: cross-section. |
| engine-shutdown.md 4 (§10.4.7 drain_s) | spec_change | applied | §10.4.7 second bullet | `__main__.py:595-616`, `807-809`; `routes/admin.py:115`. §4.6 step 1 and §6.6's `drain` row: cross-section. |
| engine-shutdown.md 2 (stdin EOF always ends the waits) | code_followup, secondary | code follow-up | §10.4.7 timer 2 (unchanged) | Broken as built: `app.py:436-454` `request_shutdown` never sets `Engine.stdin_eof`, so stdin EOF never shortens a drain. Fix: set the event in `request_shutdown("stdin_eof")`; add a test through the real lifeline. |
| launcher-quit.md §4.10 step 4: Keep waiting sends nothing | code_followup, secondary | code follow-up | — | `launcher/VoxPop.cs:3182-3190` posts only `stop`; the engine route takes `keep_waiting` (`routes/gpu.py:160-161`). Fix in the launcher. |
| sweep.md 1 (§10.4.8's table against §4.4) | spec_change | applied | §10.4.8 role table (Host and Server rows, new Helper row) and paragraph under it | `lifecycle.py:228-270`. |
| sweep.md 2 (how "lease-involved" is detected at step 7) | spec_change | applied | §10.4.8 "holds the lease" paragraph | `lifecycle.py:389-447`. |
| sweep.md 3 (a new state, waiting) | spec_change | applied | §10.4.8 lease-involved definition; steps 1 and 2 | `lifecycle.py:433-447`, `586-626`. |
| sweep.md 4 (helpers are swept like the other children) | spec_change | applied | §10.4.8 step 2; Helper row | `lifecycle.py:51`, `557-559`. |
| sweep.md 5 (descendants and ancestors; M4 servers) | spec_gap | applied | §10.4.8 lease-involved paragraph; §10.3.9 last bullet | `lifecycle.py:355-386`. |
| sweep.md 6 (an engine that survives SIGKILL) | spec_gap | applied | §10.4.8 step 1 | `lifecycle.py:674-688`. Code is `engine_running` (engine-startup's change), not `stale_engine`. |
| sweep.md 7 (several stale engines) | spec_gap | applied | §10.4.8 step 1 | `lifecycle.py:586-599`. |
| sweep.md 8 (the D rule's timing, and it latches) | spec_gap | applied | §10.4.8 step 3 | `lifecycle.py:469-505`, `655-672`; `wiring.py:567-575`. |
| sweep.md 9 (timing details) | spec_gap | applied | §10.4.8 Timings bullet | `lifecycle.py:311-316`, `655-672`. |
| sweep.md 10 (what "finishing" means) | spec_gap | applied | §10.4.8 step 2 | `lifecycle.py:480-524`; `wiring.py:565`, `717`. |
| host-pool.md an earlier run's hosts (§10.4.8) | spec_gap | applied | §10.4.8 step 2 ("checked every second") | `host_pool.py:78`, `1145-1152` (scaled in fake mode). |
| engine-startup.md 1 (stale_engine or engine_running) | spec_change, secondary | partly | §10.4.8 step 1 | `__main__.py:444-455`. §4.5's table: cross-section. |
| lifecycle-identity.md §4.4: the matcher returns every match | spec_gap, secondary | partly | §10.4.8 paragraph under the role table | `lifecycle.py:272-296`. §4.4's Orphan bullet: cross-section. |
| server-shim.md 10 (Python servers aren't "an executable under envs/<key>/") | code_followup, secondary | code follow-up | §10.4.8 Server row (unchanged) | `lifecycle.py:260-266` labels a uv-venv Python server `helper`; the sweep treats both alike, so nothing is mis-swept. Fix: classify by `VOXPOP_OWNER_HOST` plus argv[0] under `<install home>/envs/<key>/`. |
| w2-build-zonos3-ggml.md 5 (where the binary lives) | spec_gap, secondary | no change | §10.4.8 | The Server row's `<install home>/envs/` (sweep 1) covers it. §17.5 and §14.1: cross-section. |
| **§10.5 and §10.6 (the arbiter, residency)** | | | | |
| arbiter-core.md requests: the command is the §8 command without req_id | spec_gap | applied | §10.5.1 `host`, `command` row | `arbiter.py:264-272`, `1662`. |
| arbiter-core.md requests: ids unique for the engine's life; a given enqueued_at is kept | spec_gap | applied | §10.5.1 `id` and `enqueued_at` rows | `arbiter.py:1140-1151`; `arb:` refusal `arbiter.py:165`, `317-318`. |
| arbiter-core.md order and fairness: a request that needs a switch with switch: null | spec_gap | applied | §10.5.1 `switch` row | `arbiter.py:411-421`. |
| arbiter-hosts.md §8.7.3 voice_unknown: who prepares the voice | spec_gap, secondary (owner review) | partly | §10.5.1 new `prepare` row and marker; §10.5.4 voice bullet | `arbiter.py:269-283`, `340-347`, `1896-1913`. No M0 caller sets `prepare` (voices are M1a). §8.7.3's last bullet: cross-section. |
| scheduler-items.md §12.6.2 priority | spec_gap | applied | §10.5.2 paragraph under the table | `scheduler.py:53-58`. |
| views.md WorkItemView priority: three names for four classes | spec_gap, secondary | no change | §10.5.2 | §6.16's WorkItemView row: cross-section. |
| arbiter-core.md order and fairness: what switch: queue means | spec_gap (owner review) | applied | §10.5.3 new `switch: queue` bullet, marker | `arbiter.py:404-422`. |
| arbiter-core.md order and fairness: switch rules apply only while a switch is still needed | spec_gap | applied | §10.5.3 bullet | `arbiter.py:374-376`, `411`. |
| arbiter-core.md order and fairness: after_chapter with a null chapter_id, only queued work holds | spec_gap | applied | §10.5.3 `after_chapter` bullet | `arbiter.py:416-421`. The scheduler side ("keep a chapter's remaining GPU work queued in the arbiter") is listed in docs/build/done/arbiter-core.md:104 (scheduler follow-up). |
| arbiter-core.md order and fairness: long_call waits only for interactive requests that aren't long calls | spec_change | applied | §10.5.3 `long_call` bullet | `arbiter.py:409-410`. |
| arbiter-core.md order and fairness: what counts as warm | spec_gap | applied | §10.5.3 item 2 | `arbiter.py:378-383`. |
| arbiter-core.md order and fairness: residency of a host that has never loaded | spec_gap | applied | §10.5.3 residency bullet | `arbiter.py:413-415`. |
| arbiter-core.md order and fairness: the warm preference's bound and ties | spec_gap | applied | §10.5.3 item 3 | `arbiter.py:396-401`. |
| arbiter-core.md the dispatch loop: a cold request's model is loaded first, in its own section | spec_change (owner review) | applied | §10.5.4 loop and first bullet, marker | `arbiter.py:1651-1666`, `1913-1918`; `host_pool.py:503-508`. §8.7.1's second bullet ("load before every generation"): cross-section. |
| arbiter-core.md the "turn-taking check" line needs no extra step | already_in_spec | applied | §10.5.4 loop's last line | Classifier right; the line now says the next acquire yields first (`arbiter.py:18-19`). |
| arbiter-core.md withdrawal of a lease wait | spec_gap | applied | §10.5.4 withdrawal bullet | `arbiter.py:1585-1588`, `1751-1757`, `1801-1806`. |
| arbiter-core.md "re-check in 30 s / 10 s" | spec_gap | applied | §10.5.4 re-check bullet | `arbiter.py:1505-1511`, `1244-1248`, `1498`, `1090`, `1850-1851`. |
| arbiter-hosts.md a dispatch whose ensure_ready fails because the lane stopped | spec_gap | applied | §10.5.4 last bullet | `arbiter.py:1609-1624`. |
| arbiter-core.md the arbiter passes §8.10's lease events on through on_lease_event | spec_change, secondary | no change | — | §8.10 item 3: cross-section. |
| arbiter-core.md who waits for the lease: the engine, never the host | spec_change, secondary | no change | §10.3.2, §10.5.4 | §10.3.2 already engine-held (protocol-loop row); §8.10 items 2 and 4: cross-section. |
| arbiter-lane.md §10.5.5 before there are measurements | spec_change (owner review) | applied | §10.5.5 first bullet; marker at the end of §10.5.5 | `arbiter.py:150-152`, `856-890`, `978-983`. §6.12's `wait.min_s`/`max_s` row: cross-section. |
| arbiter-lane.md §10.5.5 settle has no host bound | spec_gap (owner review) | applied | §10.5.5 first bullet; shared marker | `arbiter.py:144`, `149`, `912`, `924-925`. |
| arbiter-lane.md §10.5.5 the range | spec_gap (owner review) | applied | §10.5.5 first bullet; shared marker | `arbiter.py:872-890`; `guard.py:150-156`. |
| arbiter-lane.md §10.5.5 ZONOS3's first-start compile | spec_gap (owner review) | applied | §10.5.5 first bullet; shared marker | `arbiter.py:146`, `893-900`, `936-956`. |
| arbiter-lane.md §10.5.5 wait kinds | spec_gap (owner review) | applied | §10.5.5 new third bullet; shared marker | `arbiter.py:153-158`, `973-976`, `1411-1430`. §6.12's `kind` enum is §6's (cross-section, to check it lists the same five). |
| arbiter-lane.md §10.5.5 the estimate | spec_change (owner review) | applied | §10.5.5 fourth bullet; shared marker | `arbiter.py:1389-1451`. |
| arbiter-lane.md §10.5.5 pauses | spec_gap (owner review) | applied | §10.5.5 second bullet; shared marker | `arbiter.py:1453-1466`. `project_id` is the route's (§6.12, cross-section). |
| arbiter-lane.md §10.5.6 how the shown state is chosen | already_in_spec (owner review) | no change | §10.5.6 order | `arbiter.py:108-109`, `667-674`, `2157-2191`. |
| arbiter-lane.md §10.5.6 pause_reason | spec_gap (owner review) | applied | §10.5.6 bullets after the order; shared marker | `arbiter.py:2191`, `1187-1203`. |
| arbiter-lane.md §10.5.6 since | spec_gap (owner review) | applied | §10.5.6 bullet; shared marker | `arbiter.py:2193-2202`. |
| arbiter-lane.md §10.5.6 running | spec_change (owner review) | applied | §10.5.6 table `running` row; `in_flight` bullet; shared marker | `arbiter.py:1745`, `2037-2042`, `2181`. |
| arbiter-lane.md §10.5.6 queued work held by a §10.5.3 rule | spec_gap (owner review) | applied | §10.5.6 hold bullet; shared marker | `arbiter.py:1513-1519`, `1553-1567`. |
| arbiter-core.md lane states: queued work held by a §10.5.3 rule | spec_gap | applied | §10.5.6 hold bullet | Same text as arbiter-lane's row above (one bullet). |
| arbiter-core.md lane states: during the guard and admission the lane keeps its previous state | superseded | no change | — | Superseded by arbiter-lane's `running` (row above). |
| arbiter-lane.md §10.5.6 switching | spec_gap (owner review) | applied | §10.5.6 switching bullet; shared marker | `arbiter.py:1601-1606`, `1645-1649`, `2173-2180`. |
| arbiter-lane.md §10.5.6 recovering | spec_gap (owner review) | applied | §10.5.6 table `recovering` row; recovering bullet; shared marker | `arbiter.py:1221-1238`, `1539-1543`, `2082-2101`. `canary_pending` is set from the procedure's step 1 (`incidents.py:1700` calls `begin_recovery` with the default `canary_pending=True`), not step 8 as the fold said. |
| incidents-procedure.md §10.9.4 paused after a breaker or failed canary | spec_gap (owner review) | applied | §10.5.6 recovering bullet (canary owed while paused) | `arbiter.py:1221-1237`; `incidents.py:1710`, `1769-1770`, `1984-1987`, `1531-1542`. The arbiter-lane marker covers it. |
| arbiter-lane.md §10.5.6 wedged | already_in_spec (owner review) | no change | §10.5.6, §10.9.6 | `arbiter.py:1209-1219`, `1196-1203`, `1829-1832`; `routes/gpu.py:116-129`. |
| arbiter-lane.md §10.5.6 messages | spec_gap (owner review) | applied | §10.5.6 `lane.message` bullet; shared marker | `arbiter.py:113-125`, `763-814`, `2050`. §18.8.3's chip words are unchanged (cross-section: nothing to do). |
| arbiter-lane.md §10.5.6 what fills the GPU status | spec_gap (owner review) | applied | §10.5.6 "GPU status" paragraph | `arbiter.py:1369-1385`; `host_pool.py:1760-1766`; `wiring.py:342-347`; `routes/gpu.py:66-80`. |
| arbiter-lane.md §10.5.6 defaults when nothing is passed | spec_gap (owner review) | applied | §10.5.6 bullet after the example; marker there | `arbiter.py:1380-1385`; `routes/gpu.py:44-46`. |
| arbiter-lane.md §10.5.6 the lease object | code_followup | code follow-up | §10.5.6 (unchanged), §10.3.8 | Still open: `wiring.py:342-347` and `routes/gpu.py:76` call `stack.gpu_status(device=…)` with no `lease_state`, so the served status never reads `/proc`; only the rolling record does (`wiring.py:635-638`). Fix: pass `LeaseClient.read_state()`, run in a thread. |
| arbiter-lane.md §10.5.6 the guard object | spec_gap (owner review) | applied | §10.5.6 `guard.reason` bullet; marker | `arbiter.py:1361-1367`, `1944-1945`; `guard.py:695-706`. |
| guard.md §10.5.6: the GPU status's guard object gains reason | spec_change (owner review) | applied | §10.5.6 example (`"reason": null`) and bullet; marker | `guard.py:695-706`. |
| host-pool.md status: the hosts shape | spec_change | applied | §10.5.6 "GPU status" paragraph and mapping bullet | `views.py:412-430`. §6.16 itself: cross-section (no change needed there). |
| views.md §6.16 GpuStatus vs §10.5.6's status object | spec_change, secondary | applied | §10.5.6 mapping bullet | The fold's text is §10.5.6's, so it is applied here (`views.py:386-468`). |
| host-pool.md status: host states | already_in_spec | no change | §10.5.6 | `host_pool.py:104`. |
| fault-hung-host.md 3 (arbiter.lane is replaced on each change) | already_in_spec | no change | §10.5.6 | Internal detail (`arbiter.py:635-636`, `1073`, `2202`). |
| engine-wiring.md 10 (the queue's resume also resumes a lane paused for owner or restart) | spec_gap, secondary (owner review) | no change | §10.5.6 | §6.9: cross-section. |
| routes-gpu.md lane/resume 409 | already_in_spec, secondary | no change | §10.5.6 | `routes/gpu.py:119-129`; §6.11. |
| host-pool.md idle unload: the span | spec_gap | applied | §10.6.1 Idle unload bullet | `host_pool.py:363`, `557`, `584`, `1563`, `480-490`. |
| host-pool.md idle unload: when it waits | spec_gap | applied | §10.6.1 Idle unload bullet | `host_pool.py:1630-1652`, `1845-1846`. |
| host-pool.md idle unload: the look-again gap | spec_gap | applied | §10.6.1 Idle unload bullet; §10.12 row (see §10.12 rows) | `host_pool.py:75`, `1607-1612`. |
| host-pool.md idle unload: withdrawal | spec_gap | applied | §10.6.1 Idle unload bullet | `host_pool.py:558`, `1200-1204`, `1246-1250`, `1665-1666`. |
| host-pool.md Tier 2 (§10.6.2) is refused | already_in_spec | no change | §10.6.2 | `host_pool.py:745-757`; §6.17 test 9. |
| host-pool.md leases around start and stop (§8.13 vs §10.3.5) | spec_change, secondary | no change | §10.3.5 | §10.3.5's table already has spawn → `ready` unleased and teardown leased. §8.13's sentence: cross-section. |
| host-pool.md quit (§10.4.7) | already_in_spec | no change | §10.4.7 | `host_pool.py:870-900`. |
| host-pool.md §10's cap | already_in_spec, secondary | no change | §10.4.1 | `host_pool.py:1491`. |
| fault-foreign-holder.md §9.11 #1 Tier 2 forced on | spec_change, secondary | no change | §10.6.2 | §9.11 test 1: cross-section. |
| routes-booth.md §6.9 when / switch_needed | spec_gap, secondary | no change | §10.6.1 | §6.9: cross-section. |
| **§10.7 (budgets and admission)** | | | | |
| admission.md §10.7.1 a failed RAM reading refuses too | spec_gap | applied | §10.7.1 second bullet | `admission.py:427-444`, `480-501`, `222-231`. |
| admission.md §10.7.2 rounding the 1.10 margin | spec_gap | applied | §10.7.2 `need_mb` bullet | `admission.py:107`, `144-153`. |
| window1-steps.md 36 (the settle's host_mb is the last reported reservation, not the peak) | spec_change (owner review) | applied | §10.7.2 first bullet, marker; §10.9.5 inputs (see §10.9 rows) | `host_pool.py:524-536`, `1569-1572`; `tools/gpu_window.py:904-948`. |
| admission.md §10.7.3 "explained by VoxPop's own usage" | spec_gap | applied | §10.7.3 second bullet after the table | `admission.py:492-501`; `guard.py:78`; `wiring.py:386-391`. |
| admission.md §10.7.3 "first unload the least recently used idle models" | spec_gap | applied | §10.7.3 Refused bullet | `admission.py:411-424`, `492-495`. |
| admission.md §10.7.3 the guard at most once per waiting_memory episode | spec_gap | applied | §10.7.3 second bullet | `admission.py:658`, `672-673`. |
| admission.md §10.7.3 the notice and the messages | spec_gap (owner review) | partly | §10.7.3 notice bullet, marker | `admission.py:305-308`, `457-477`, `674-675`. §18.8.3's `detail` table and row 14: cross-section. |
| admission.md §10.7.3 headroom settings keys | spec_gap | applied | §10.7.3 headroom bullet | `admission.py:70-71`, `316-337`, `587-594`. Registering the keys (and building `Admission` from them) is a code follow-up, with db-settings' raise-only follow-up below. |
| admission.md §10.7.3 the launcher report's age and field | already_in_spec | no change | §10.7.3 | `admission.py:283-294`, `447-454`. |
| arbiter-core.md admission: the order of steps after a refusal | spec_change | applied | §10.7.3 Refused bullet; §10.5.4 loop | `arbiter.py:1992-2025`. The old "If the shortfall isn't explained…" sentence is folded into the new bullets. |
| arbiter-lane.md §10.8.6 both memory and card waits can apply | spec_gap (owner review) | applied | §10.7.3 second bullet, marker | `arbiter.py:1973-2005`, `2175-2178`. |
| engine-wiring.md 12 (M0's admission budgets) | spec_gap (owner review) | applied | §10.7.3 last-but-one bullet, marker | `wiring.py:378-393`. Measured peaks and manifest weights: follow-up for the perf-store unit. |
| admission.md §10.7.4 rounding of RAM figures | spec_gap | applied | §10.7.4 default bullet and new rounding bullet | `admission.py:167-172`, `231`, `241-252`. |
| admission.md §10.7.4 against §12.4.6: RAM keyed by model or by engine | spec_gap (owner review) | partly | §10.7.4 first bullet, marker | `admission.py:606-611`; `wiring.py:391`. The §20 open question: cross-section. |
| admission.md §10.7.4 the OOM killer's order: raise only; choom 0-1000 | already_in_spec | no change | §10.7.4 table | `admission.py:859-884` (no caller); `protocol.py:1534-1551`. |
| worker-client.md §10 --oom-score-adj 500 for the CPU NQ worker only | already_in_spec, secondary (owner review) | no change | §10.7.4 table | `worker_client.py:75`, `851-852`. |
| arbiter-core.md oom: the retry unloads every idle model of the host | spec_change | applied | §10.7.5 step 2 | `arbiter.py:2103-2122`. |
| admission.md §10.7.5 retry once, then a second oom | spec_gap | applied | §10.7.5 steps 2-4 | `admission.py:705-786`. The erratum's "fewest that cover need + 3,072 − free" path exists (`oom_eviction`) but the arbiter calls it without figures, so every idle model is unloaded (as written). |
| arbiter-core.md oom: the second oom's message and guard | spec_gap | applied | §10.7.5 step 3 | `arbiter.py:2111-2129`. |
| arbiter-core.md oom: three in a row pause the lane | already_in_spec | applied | §10.7.5 step 4 | Classifier right; the notice's text added (`admission.py:766-773`). |
| arbiter-core.md oom: an oom from a lifecycle load isn't retried | spec_gap | applied | §10.7.5 paragraph after the steps | `arbiter.py:1889-1895`, `1919-1924`. |
| arbiter-hosts.md a lifecycle load that hits oom | spec_gap (owner review) | applied | §10.7.5 paragraph after the steps, marker | `arbiter.py:1890-1895`, `1920-1924`. |
| arbiter-hosts.md §10.7.5's oom retry re-sends the same req_id | code_followup | code follow-up | §10.7.5 step 2 (unchanged) | Still open: `arbiter.py:2114-2122` sets `entry.queued` without `entry.retry_id`, so the retry reuses `r.id`, which a host refuses (`worker_client.py:651-653`, `674`). Fix: `entry.retry_id = self._retry_id(r.id)` in `_oom_step`, and update `tests/test_arbiter.py:1066`. docs/build/followups-open.md:169 wrongly lists it as closed. |
| admission.md §10.7.6 possible spill: 20 earlier generations, strictly above 2× | spec_gap | applied | §10.7.6 first bullet | `admission.py:791-829`. Nothing calls `possible_spill` or `SpillWatch` yet (grep), so M0 flags no spill: wiring follow-up (see "Seen while folding"). |
| admission.md §10.7.6 memory pressure: strictly above 90% | spec_gap | applied | §10.7.6 second bullet | `admission.py:832-840`; `wiring.py:361`. |
| admission.md §9.6.5 the 10 s re-check is a scaled timer | spec_gap, secondary | no change | §10.7.3 | `arbiter.py:91-95`, `204-230`. §9.6.5's list: cross-section. |
| admission.md gpu.vram_check superseded by admission | code_followup | code follow-up | — | `gpu.py:696-731` has no caller in `voxpop_engine`; only `tests/test_gpu.py:428-432`. Fix: delete it and its test. |
| window2-steps.md 9 (ZONOS3's memory ratio across two starts) | spec_gap, secondary (owner review) | no change | §10.7.2 | §17.5: cross-section. |
| w2-env-qwen3tts.md 7 (spike VRAM) | spec_gap, secondary | no change | §10.7.2 | §17.5: cross-section. |
| **Recovered on resume: §10.2-§10.7 items the first run left without a row** | | | | |
| host-pool.md Deaths: closing a dead host's OFD | already_in_spec | no change | §10.3.6 | `host_pool.py:809-821` (`close_released_fds`); §10.3.6 already closes the host's fd after the release. |
| gpu-worker-faults.md §8.10 item 3 waiting holder with no holder note | already_in_spec, secondary | no change | §10.3.8 item 4 | Holder from `/proc` with a null purpose (`engine/tests/test_gpu_worker_faults.py:384-393`); §10.3.8 item 4 already says so. |
| engine-wiring.md 11 shutdown_mode session_ending | spec_gap, secondary (owner review) | partly | §10.4.7 last bullet, marker | `__main__.py:645-652`; `routes/admin.py:186`, `279-286`; launcher `VoxPop.cs:3119`. §4.6 and §6.6: cross-section. |
| window2-steps.md 12 the bound before a spike process is hung | spec_gap, secondary (owner review) | no change | §10.4.1 | Spike processes are §17.5's (`tools/gpu_window.py:4622`, 120 s): cross-section. |
| protocol-loop.md follow-up for arbiter-core and worker-client: a host that had to wait | code_followup, secondary | code follow-up | §10.3.6 (unchanged) | Only the logging half is built (`worker_client.py:1261-1271`); the arbiter releases only its own sections (`arbiter.py:1789-1799`), so a lease a host took by itself stays held until that OFD's next engine section or the host's exit. Reached only by tests that play the engine. Fix: treat the host's `acquired` as a section on that OFD and release after the terminal event. |
| window-runner.md 8c stop rules: a hung host | spec_gap, secondary | no change | §10.4.2 | §17.1's stop rule (`tools/gpu_window.py:1322-1327`): cross-section; §10.4.2's no-kill rule covers the engine. |
| scheduler-items.md §6.9 cancel of a running item | spec_gap, secondary (owner review) | no change | §10.4.3 | §10.4.3 is the arbiter's mechanism and holds; M0's scheduler sends no host cancel for a running item (`scheduler.py:491-502`; `mid_call_cancel_kinds` empty): §6.9, cross-section. |
| worker-client.md §8.13 LeaseHandle is not defined | spec_gap, secondary (owner review) | no change | §10.3.2 | §10.3.2 already has a fresh OFD per spawn, closed after reap and release; the Protocol is §8.13's: cross-section. |
| worker-client.md §8.11.2 leased commands' clock | spec_gap, secondary (owner review) | no change | §10.3.2 | Consistent with §10.3.2 (the engine takes the lease before every leased send); §8.11.2: cross-section. |
| worker-client.md §8.10 `released` is never sent by VoxPop hosts | spec_change, secondary (owner review) | no change | §10.3.2, §10.3.6 | §10.3.6 step 4 has the engine publish `released`, and §10.3.2 says a host never calls `LOCK_UN`. §8.10 and §8.9.1: cross-section. |
| worker-client.md §5.4.5 `VOXPOP_LEASE_FD` removed for a process with no lease | spec_change, secondary (owner review) | partly | §10.3.2 CPU-processes bullet, marker | `worker_client.py:874-875`; `hostenv.py:115`. §5.4.5's table: cross-section. |
| engine-startup.md 5 §4.5 step 13: GPU checks | superseded, secondary | no change | §10.2.2, §10.9.9 | Superseded by engine-wiring (`__main__.py:501-502`, `wiring.py:280-318`). The queue's `lease_dir_failed` reason is §4.5/§6's. |
| lb-patch-lease.md §10.3.4 and §10.3.7 in gpu_lease.py: same rules as VoxPop's lease.py | already_in_spec (owner review) | no change | §10.3.4, §10.3.7 | `patches/lyrebird-gpu-lease-v1.diff:448-1232`; §10's preamble and §11.1 make these LyreBird's contract. The short-section refinement stays open (§10.3.7 *Limit*, §20). |
| **§10.8 (the foreign-GPU guard)** | | | | |
| w1-nq-probe.md 4 G1 idle check with RoboStock allowed while idle | already_in_spec, secondary | no change | §10.8.3 | M0-PLAN's G1 (docs/build/M0-PLAN.md:82-86), not SPEC; re-measuring the baseline on a truly idle card is operational (STATUS.md:175-185). |
| guard.md §10.8.5: the ComfyUI row misses the owner's ComfyUI | spec_change (owner review) | applied | §10.8.5 `comfyui` row, inheritance bullet, marker; §10.8.2 PowerShell query | `foreign_apps.py:143-155`, `208-227`; `guard.py:223-237`. |
| guard.md §10.8.5: Python names and case rules | spec_gap (owner review) | applied | §10.8.5 names bullet, marker | `foreign_apps.py:52`, `117-133`. |
| guard.md §10.8.2: the Windows scan's listener query, encoding and empty list | spec_gap (owner review) | applied | §10.8.2 Windows bullet, marker | `guard.py:227-283`, also PowerShell 5.1's bare-object and null forms. |
| guard.md §10.8.2: unreadable /proc/net/tcp only loses corroboration | spec_gap (owner review) | applied | §10.8.2 WSL listeners bullet, marker | `guard.py:339-352`, `934-937`. |
| guard.md §10.8.2: the order of a run and the guarded reading | spec_gap (owner review) | applied | §10.8.2 "One run" bullet, marker | `guard.py:885-956`, the version query first (`:890-902`). Running the scan beside the samples is an optional follow-up (docs/build/followups-open.md:21). |
| guard.md §10.8.2-§10.8.3: no valid baseline, no samples | spec_gap (owner review) | applied | §10.8.3 no-baseline bullet, marker | `guard.py:904-918`, `632-634`. |
| guard.md §10.8.2: a failed sample stops the sampling | spec_gap (owner review) | applied | §10.8.2 last bullets, marker | `guard.py:912-916`; a failed compute-app listing or scan counts the same (`guard.py:920-930`). |
| guard.md §10.8.3: where gpu.idle_baseline lives, and when it is stale | spec_gap (owner review) | applied | §10.8.3 second to fourth bullets, marker | `guard.py:119-147`, `890-902`; `wiring.py:139-146`, `672-674`. Nothing writes `"stale": true` (the version record isn't stored, engine-wiring 7), so as built only the driver comparison makes it stale. Registering the `gpu.*` keys: code follow-up (engine-wiring 7, §10.10 rows). |
| guard.md §10.8.3: computing the baseline (median, nearest-rank p95, at least 60 samples) | spec_change (owner review) | applied | §10.8.3 first bullet, marker | `guard.py:150-178`. |
| guard.md §10.8.4: foreign_mb rounded before the comparison | spec_gap (owner review) | applied | §10.8.4 first bullet, marker | `guard.py:637`, `652`. |
| guard.md §10.8.4: activity is the unrounded mean strictly above p95 + 10 | already_in_spec | applied | §10.8.4 `activity` bullet | Classifier right; "the unrounded mean, strictly above" added for exactness (`guard.py:641`). |
| guard.md §10.8.4: `unknown` for activity alone | spec_change (owner review) | applied | §10.8.4 `shared` row, marker | `guard.py:654-656`. |
| guard.md §10.8.4: a compute-app listing as evidence; unmatched compute apps | spec_gap (owner review) | applied | §10.8.4 `apps` bullet; §10.8.5 `memory` bullet; markers | `guard.py:583-591`, `651`, `718-721`. |
| guard.md §10.8.5: a listener alone never names an app | spec_gap (owner review) | applied | §10.8.5 listeners bullet, marker | `guard.py:592-595`. |
| guard.md §10.8.4: "while no VoxPop command runs" (the busy predicate) | spec_gap (owner review) | applied | §10.8.4 `activity` bullet; reasons paragraph; marker | `guard.py:638-643`, `911-918`, `958-965`; `wiring.py:685`. |
| guard.md §10.8.4: not_measurable lists apps plus unknown, with reason and reasons | spec_gap (owner review) | applied | §10.8.4 `not_measurable` row; reasons paragraph; marker | `guard.py:85-90`, `646-649`. |
| guard.md §10.8.1: reuse also covers a shared verdict whose only app is the sister app | spec_change (owner review) | applied | §10.8.1 reuse bullet, marker | First run (`guard.py:842-883`). |
| guard.md §10.8.1: the guard's triggers | spec_gap (owner review) | applied | §10.8.1 trigger bullet, marker | First run (`guard.py:74-82`, `829-830`, `861-863`). |
| guard.md §10.8.1: handover_is_foreign with an unknown mtime | spec_gap (owner review) | applied | §10.8.1 second bullet, marker | First run's text; its marker added on resume (`guard.py:726-741`). |
| guard.md §10.8.7: a sister engine with neither a GPU worker nor a lease fd | spec_change (owner review) | applied | §10.8.7 `not_running` row, marker | `guard.py:489-522`. |
| guard.md §10.8.7: the precedence of lyrebird_sharing values | spec_gap (owner review) | applied | §10.8.7 precedence bullet, marker | `guard.py:489-522`; an unreadable WSL list is `not_measurable` (`:498-499`). |
| guard.md §10.8.7: what counts as a sister process and a lease fd | spec_gap (owner review) | applied | §10.8.7 first paragraph, marker | `foreign_apps.py:105-114`; `guard.py:302-307`, `367-385`. |
| guard.md §10.8.7: fd failures affect only lyrebird_sharing | spec_gap (owner review) | applied | §10.8.7 `not_measurable` row, marker | `guard.py:504-517`. |
| guard.md §10.8.7 and §10.10.7: the sharing notices | spec_change (owner review) | applied | §10.8.7 `no_patch` and `mismatch` rows, notices bullet, marker; §10.10.7 (§10.10 rows) | `guard.py:797-814`; `foreign_apps.py:41-47`; `wiring.py:686`. `evidence.py:156-162` still lists the unused `lyrebird_not_sharing` kind (a harmless leftover). |
| guard.md §10.8.7: a mismatch doesn't pause the lane | code_followup | code follow-up | §10.8.7 `mismatch` row (unchanged) | Nothing pauses on `mismatch`: `arbiter.py:1637` and `wiring.py:296`, `308-309` pause `lease_problem` only on a `LeaseError` or the start-up checks, though the notice says work is paused. Fix (arbiter owner): pause the lane `lease_problem` on each change into `mismatch`. |
| guard.md the `unknown` row | spec_gap (owner review) | applied | §10.8.5 new `unknown` row, marker | `foreign_apps.py:192-195`. |
| window1-steps.md 7 (preflight: no VoxPop host running) | spec_gap, secondary (owner review) | no change | §10.8.2 | §17.4's preflight row: cross-section. |
| window1-steps.md 9 (preflight: the card) | spec_change, secondary (owner review) | no change | §10.8.3 | The engine rule stands; the window's D11 test is §17.4's: cross-section. |
| window1-steps.md 12 (idle_baseline holds the lease while it samples) | spec_gap, secondary (owner review) | no change | §10.8.3 | §17.4's row: cross-section. |
| window1-steps.md 13 (idle_baseline: 120 samples, not 60) | spec_change (owner review) | partly | §10.8.3 first bullet, marker; §10.12 row (§10.12 rows) | `guard.py:69`, `150-178`; `tools/gpu_window.py:3986-4008`. §17.4's row (the `-lms` stream, the 4,096 MiB median check): cross-section. |
| window1-steps.md 14 (D12: gpu.idle_baseline as its own settings row) | spec_gap, secondary (owner review) | partly | §10.8.3 second bullet | `tools/gpu_window.py:3276-3300`, `4013-4018`; `wiring.py:139-146`. §12.8's internal-rows sentence: cross-section. |
| w1-golden.md 7 (checking that RoboStock stays idle) | code_followup (owner review) | code follow-up | §10.8.2 (unchanged) | A proposal: no code reads Windows' `\GPU Engine(pid_*)` or `\GPU Process Memory(pid_*)` counters; the guard samples `nvidia-smi.exe` only. For the guard's owner to design first. |
| w1-golden.md 8 (G1's utilisation limit once the baseline exists) | already_in_spec (owner review) | no change | §10.8.4 | `guard.py:64` (p95 + 10). |
| gpu-readings.md 4 (timeout for nvidia-smi.exe) | spec_gap | applied | §10.8.2 first bullet | `gpu.py:49`, `55`, `387-440`. |
| gpu-readings.md 11 (§10.8.2 compute apps parsing) | spec_gap | applied | §10.8.2 first bullet | `gpu.py:304-327`. |
| gpu-readings.md 12 (validity of a Windows sample) | spec_gap | applied | §10.8.2 first bullet | `gpu.py:287-301`; placed with the sample rather than in the last bullet. |
| w2-spike-zonos3-cuda.md 8 (the guard and a foreign compute process) | code_followup, secondary (owner review) | code follow-up | §10.8.3 (unchanged) | `tools/gpu_window.py:759-795` (the D11 fallback ignores unlisted compute apps), `356-360`, `530-543` (a same-day baseline is skipped). Fix (window-runner owner): compare `(date, n, part)`; refuse the fallback when `--query-compute-apps` lists a non-VoxPop process. |
| arbiter-core.md the guard: detecting a handover, and previous_holder | spec_gap | applied | §10.8.1 sub-bullets | First run (`arbiter.py:655-660`, `1702-1757`, `1796`, `1806`). |
| arbiter-core.md the guard: which trigger runs, an owed re-check, a guard that fails | spec_gap | applied | §10.8.1 trigger bullet | First run (`arbiter.py:1847-1858`, `1935-1973`). |
| arbiter-core.md the guard: covers(result) hook | superseded | no change | §10.8.6 | Superseded by arbiter-lane (`arbiter.py:717-760`). |
| arbiter-core.md the guard: cost of re-running the context guard | already_in_spec (owner review) | no change | §10.8.1 | "Context creation always runs the full guard" (`arbiter.py:1847-1849`). The owner's question, reusing a clear context verdict for 30 s or less, belongs in §20: cross-section. |
| w2-spike-chatterbox-v3.md 1 (idle baseline of a same-day window) | code_followup, secondary (owner review) | code follow-up | §10.8.3 (unchanged) | `tools/gpu_window.py:356-360`, `530-543`; `Machine.baseline` (`:653`) unwired. Fix (window-runner owner): compare `(date, n, part)`, or read `gpu.idle_baseline`. |
| engine-wiring.md 5 (§10.8.3 the idle baseline in fake mode) | spec_gap (owner review) | applied | §10.8.3 fake bullet, marker | `wiring.py:131-136`, `667-674`, `690` (interval scaled). |
| engine-wiring.md 6 (the guard's lock and the event loop) | already_in_spec | no change | §10.8.7 | `wiring.py:99-128` (`GuardPort` keeps the last `lyrebird_sharing`). |
| window-runner.md 6 (the guard before there is a baseline, D11) | spec_gap, secondary | no change | §10.8.4 | §17.1: cross-section. |
| window-runner.md 7 (where the guard's baseline comes from) | spec_gap, secondary | partly | §10.8.3 second bullet | `tools/gpu_window.py:4013-4018`. §17.1's sentence: cross-section. |
| w1-parity-smoke.md 7 (G1 under the owner's 2026-12-16 decision) | superseded (owner review) | no change | — | A record of M0-PLAN's G1, not SPEC text. |
| routes-gpu.md guard/decisions: the `unknown` key | code_followup (owner review) | code follow-up | §10.8.6 (unchanged) | `routes/gpu.py:143` accepts and stores `unknown` (harmless: `arbiter.py:684`, `734` ignore it). Also: no route reaches `arbiter.proceed_once` (`arbiter.py:1250`), and `wiring.notice` (`wiring.py:503-521`) drops the card notice's `apps` buttons and `req_id`, so "Proceed once" can't be sent in M0. Fix: refuse `unknown` in the route; add a proceed-once route; publish the buttons. |
| w1-preflight-baseline.md 1 (G1 against the window tool's idle test) | code_followup (owner review) | code follow-up | §10.8.4 (unchanged) | `guard.py:551`, `601` keep `unmatched_compute`, which `judge` ignores; `tools/gpu_window.py:759-792`. Counting an unlisted compute-only context as `unknown` (at least before a baseline exists) needs a §10.8.4 rule: the owner's call. |
| w1-preflight-baseline.md 2 (no compute app but the desktop's, on WDDM) | spec_gap (owner review) | applied | §10.8.2 first bullet, marker | `gpu.py:101`, `112`, `235-236`; `guard.py:563-601`. |
| w1-preflight-baseline.md 3 (utilisation at most 10 %) | already_in_spec (owner review) | no change | §10.8.4 | A build-plan check; the guard's mean-of-5 rule absorbs desktop noise. |
| w1-preflight-baseline.md 7 (a GPU-capable app that holds no context) | code_followup (owner review) | code follow-up | §10.8.5 (unchanged) | `foreign_apps.py:176-179`. Matching ChapterStream's `uvicorn main:app` needs its working folder or the port-8000 listener: a §10.8.5 change for the owner. |
| w1-preflight-baseline.md 8 (the owner's decision against G1) | already_in_spec (owner review) | no change | §10.8.6 | A one-off M0 decision (STATUS.md:175-185); `unknown` is proceed-once only. |
| w1-preflight-baseline.md 9 (the baseline with another app's context) | code_followup (owner review) | code follow-up | §10.8.3 (unchanged) | Operational: measure it again on a truly idle card (`run --only idle_baseline` in a window whose preflight passed; STATUS.md:184-185). |
| tests-gpu.md §9.7.3 the guard's idle check with no baseline | spec_change, secondary | no change | §10.8.3 | §9.7.3: cross-section. |
| w1-decide.md 10 (re-running wrap_up) | spec_gap, secondary (owner review) | no change | §10.8.3 | §17.1: cross-section. |
| w2-wrapup.md 1 (wrap_up: memory back within 256 MiB) | code_followup, secondary (owner review) | code follow-up | — | The same `window_key` bug (`tools/gpu_window.py:356-360`, `530-545`). |
| arbiter-lane.md §10.8.6 where remembered choices live | spec_change (owner review) | applied | §10.8.6 proceed bullet, marker; §10.10.6 `card` row (§10.10 rows) | `settings.py:21`, `80-84`, `117`, `211-223`; `arbiter.py:677-695`. |
| arbiter-lane.md §10.8.6 unknown is never remembered | already_in_spec (owner review) | applied | §10.8.6 `unknown` bullet | Classifier right; "a stored choice is ignored … `remembered: false`" added (`arbiter.py:684`, `734`; `guard.py:704-705`). |
| arbiter-lane.md §10.8.6 proceed once (unproven) | spec_gap (owner review) | applied | §10.8.6 `unknown` sub-bullets, marker | `arbiter.py:829-832`, `1015-1024`, `1250-1259`, `1942-1947`. No route calls it (routes-gpu row above). |
| arbiter-lane.md §10.8.6 activity | already_in_spec (owner review) | applied | §10.8.6 activity row | Classifier right; "the notice offers no proceed" added (`arbiter.py:829-830`). |
| arbiter-lane.md §10.8.6 not_measurable | spec_gap (owner review) | applied | §10.8.6 `not_measurable` row, marker | `arbiter.py:728-731`, `779`, `1938-1957`. |
| arbiter-lane.md §10.8.6 covers | code_followup | code follow-up | §10.8.6 (unchanged) | `arbiter.py:1048`, `1065`, `1948-1950`, `1967`; `host_pool.py:1788`, `1936`; `wiring.py` never passes it. Fix: remove the hook or keep it test-only (a pass it allows isn't logged as `proceeded_unproven`). |
| arbiter-lane.md §10.8.6 one notice per episode | spec_gap (owner review) | applied | §10.8.6 Episodes bullet, marker | `arbiter.py:817-841`, `1015-1024`, `1500`, `1981-1988`. |
| arbiter-lane.md §10.8.6 the waiting_card words | spec_gap (owner review) | applied | §10.8.6 last bullet, marker | `arbiter.py:744-790`. |
| arbiter-hosts.md §10.8.1 the handover test and VoxPop's own lease writes | already_in_spec | applied | §10.8.1 sub-bullet | First run named `arbiter.own_lease_write` (`arbiter.py:1271-1275`). |
| ui-settings.md 18.9.3 GPU: apps you allowed, Forget, always kept free, error breaker | spec_change, secondary (owner review) | partly | §10.8.6 proceed bullet ("Forget" sets `wait`, no instant) | `ui/src/shell/SettingsDrawer.tsx:195-208`. §18.9.3's rows: cross-section. |
| **§10.9 (device incidents)** | | | | |
| w1-nq-probe.md 5b (a fatal CUDA error before any context counted as a device incident) | code_followup (owner review) | code follow-up | §10.9.1 (unchanged) | `tools/gpu_window.py:952-964` makes any `cuda` error a device incident, as §10.9.1 says. Treating a configuration fault ("no CUDA-capable device is detected") as a start-up failure is the owner's call; §10.9.1 and the window runner would change together. |
| window1-steps.md 33 (the canary) | spec_gap, secondary (owner review) | no change | §10.9.7 | The window uses §10.9.7's TTS pass (`tools/gpu_window.py:280-289`, `1200-1206`); §17.1's sentence: cross-section. |
| window1-steps.md 36 (the settle's host_mb is the last reported reservation) | spec_change (owner review) | applied | §10.9.5 inputs, marker; §10.7.2 (first run) | `host_pool.py:524-536`, `1569-1572`; `tools/gpu_window.py:904-948`. |
| host-pool.md Deaths: gpu_hosts() lists a dead host until reaped | already_in_spec | applied | §10.9.2 step 3 | Classifier right; "the pool lists a dead host until it has been reaped" added (`host_pool.py:590-592`). |
| host-pool.md Deaths: one report per exit | spec_gap | applied | §10.9.1 one-record bullet | `host_pool.py:1056-1084`; merged with arbiter-hosts' row below. |
| host-pool.md the canary's fresh host | already_in_spec | applied | §10.9.7 first bullet | Classifier right; `HostPool.ensure_fresh` named (`host_pool.py:823-836`). |
| w2-spike-zonos3-cuda.md 5 ('no kernel image' as a fatal CUDA error) | already_in_spec, secondary (owner review) | no change | §10.9.1 | `protocol.py:162-166`; kept as written. The owner's question (should a non-sticky CUDA error be a load failure?) belongs in §20: cross-section. |
| arbiter-core.md incidents: the hook runs with the lease held; a failed send counts as exit | spec_gap | partly | §10.9.2 first bullet after the steps | `arbiter.py:2069-2101`. §8.12.2's `exited` row: cross-section. |
| fault-vram-poison.md §9.11 #3 "settle: false" alone does not wedge on the fake | code_followup (owner review) | code follow-up | §10.9.5 step 4 (unchanged) | The settle's guard runs with `voxpop_mb=0` (`wiring.py:699`), so a reaped host's leaked VRAM reads as foreign and a `shared` verdict (app `unknown`) settles it as `vram_unexplained` instead of wedging (`incidents.py:836-837`, `918`); the test lifts the fake baseline to 6,000 MiB (`test_fault_vram_never_settles.py:77-82`). Fix: discount the stopped hosts' `host_mb` in that run, or don't let an `unknown`-only `shared` explain the memory. |
| fault-vram-poison.md §9.11 #3 "an engine restarted on the same root" | already_in_spec, secondary | no change | §10.9.9 | The in-process restart is the test's method. |
| engine-wiring.md 14 last_user_action isn't recorded | code_followup (owner review) | code follow-up | §10.9.4 (unchanged) | `wiring.py:707-717` passes no `last_user_action` (`host_pool.py:1795`, `1953` take one) and `incidents.py:480-491` reads None as unattended, so B2 trips at a live engine's second incident within an hour. Fix: record `last_user_action_at` for state-changing app routes (§6) and pass it in. |
| engine-wiring.md 18 a failing start decision never fails the start | spec_gap, secondary (owner review) | partly | §10.9.9 bullet, marker | `wiring.py:300-307`. §4.5: cross-section. |
| window2-steps.md 11 (device incidents from processes that aren't hosts) | spec_gap, secondary (owner review) | no change | §10.9.1 | §17.5: cross-section. |
| window2-steps.md 13 (the settle with processes that aren't hosts) | spec_gap, secondary (owner review) | no change | §10.9.5 | §17.5: cross-section. |
| window2-steps.md 21 (window 2's canary) | spec_gap, secondary (owner review) | no change | §10.9.7 | §17.1 and §17.5: cross-section. |
| incidents-procedure.md §10.9.1 host_died inside a section | spec_change (owner review) | applied | §10.9.1 `host_died` row; `cuda_initialized` bullet; marker | `incidents.py:120-130`, `187-208`. |
| incidents-procedure.md §10.9.1 host_died that isn't a device incident | spec_gap (owner review) | applied | §10.9.1 bullet, marker | `incidents.py:1481-1491`. |
| incidents-procedure.md §10.9.1 other fatal errors | spec_gap (owner review) | applied | §10.9.1 `host_died` trigger, marker | `incidents.py:133-143`. |
| incidents-procedure.md §10.9.1 every record gets a row | spec_change, secondary (owner review) | partly | §10.9.1 opening sentence, marker | `incidents.py:2106-2136`, `2174-2180`. §12.4.6's note: cross-section. |
| incidents-procedure.md §10.9.2 where steps 1-6 run | spec_gap (owner review) | applied | §10.9.2 step 2 and first bullet, marker | `incidents.py:1043-1065`, `1693-1790`, `2095`. Also as built: a lease that can't be taken is logged and the procedure goes on (`incidents.py:1715-1719`). |
| incidents-procedure.md §10.9.2 a host that can't be confirmed gone | spec_gap (owner review) | applied | §10.9.2 step 3; §10.9.1 `stuck_host` row; marker | `incidents.py:1730-1735`, `2003-2017`. |
| incidents-procedure.md §10.9.2 a settle that fails to run | spec_gap (owner review) | applied | §10.9.5 step 6, marker | `incidents.py:727-729`, `1623-1627`, `1741-1745`. |
| incidents-procedure.md §10.9.2 a settle failure or a stuck host | spec_gap (owner review) | applied | §10.9.6 first and third bullets, marker | `incidents.py:1829-1869`. |
| incidents-procedure.md §10.9.2 incidents that overlap | spec_gap (owner review) | applied | §10.9.2 bullet, marker | `incidents.py:1696`, `1709`, `1953-1959`, `2097-2104`. |
| incidents-procedure.md §10.9.2 the canary hits a GPU error | spec_gap (owner review) | applied | §10.9.7 bullet, marker | `incidents.py:473-475`, `1695`, `1703-1708`, `1912`. |
| incidents-procedure.md §10.9.2 lane messages | spec_gap (owner review) | applied | §10.9.2 messages bullet, marker | `incidents.py:1362-1371`, `2485`. |
| incidents-procedure.md §10.9.2 after the back-off with no GPU work | already_in_spec (owner review) | applied | §10.9.2 messages bullet | Classifier right; said with the step-8 message (`incidents.py:1873-1887`). |
| incidents-procedure.md §10.9.2 fake time | spec_gap, secondary (owner review) | partly | §10.9.4 windows bullet | `incidents.py:225`, `439-442`, `480-491`. §9.6.5's list: cross-section. |
| incidents-procedure.md §10.9.3 infra_incidents against infra_attempts | spec_change (owner review) | applied | §10.9.3 second bullet, marker; §10.11.2 tests 2 and 4 (§10.11 rows) | `scheduler.py:352-365`; `incidents.py:288-297`, `1823-1824`. |
| incidents-procedure.md §10.9.3 in flight | spec_gap (owner review) | applied | §10.9.3 first bullet, marker | `incidents.py:187-208`. |
| incidents-procedure.md §10.9.3 the quarantine reason | spec_gap (owner review) | applied | §10.9.3 "At 2" bullet, marker | `incidents.py:235`, `249-285`; `scheduler.py:361-365`. |
| incidents-procedure.md §10.9.3 the owner's retry | spec_gap (owner review) | applied | §10.9.3 retry bullet, marker | `scheduler.py:382-400`; `incidents.py:366-376`. No M0 route offers the retry yet. |
| incidents-procedure.md §10.9.4 windows | spec_gap (owner review) | applied | §10.9.4 windows bullet, marker | `incidents.py:439-442`. |
| incidents-procedure.md §10.9.4 order | spec_gap (owner review) | applied | §10.9.4 order bullet, marker | `incidents.py:468-475`. |
| incidents-procedure.md §10.9.4 B3 against quarantine | spec_change (owner review) | applied | §10.9.4 B3 row, marker | `incidents.py:410-414`, `460-477`, `1763-1764`. |
| incidents-procedure.md §10.9.4 B2 while unattended | spec_gap (owner review) | applied | §10.9.4 Unattended bullet | `incidents.py:480-491`. A live engine never records `last_user_action_at` (engine-wiring 14 above). |
| incidents-procedure.md §10.9.4 B3's restarts | spec_change (owner review) | applied | §10.9.4 B3 row and B3 bullet, marker | `incidents.py:1524-1544`, `1912`. |
| incidents-procedure.md §10.9.4 what counts as a GPU command | spec_gap (owner review) | applied | §10.9.4 B3 bullet, marker | `incidents.py:448-454`, `1515-1522`. The breaker notice's texts added too (`incidents.py:391-395`, `1374-1376`). |
| incidents-procedure.md §10.9.7 the trigger | spec_gap (owner review) | applied | §10.9.7 trigger and TTS bullets, marker | `incidents.py:605-685`, `1017-1035`. |
| incidents-procedure.md §10.9.7 a fresh host | already_in_spec (owner review) | applied | §10.9.7 first bullet | Classifier right; "a live host started before then is torn down first" added (`incidents.py:1037-1040`). |
| incidents-procedure.md §10.9.7 the TTS pass and canary.flac | spec_gap (owner review) | applied | §10.9.7 TTS sub-bullets, marker | `incidents.py:543-571`, `1940-1948`, `1990-1999`. |
| incidents-procedure.md §10.9.7 the nq canary with no passed take | spec_gap (owner review) | applied | §10.9.7 `nq` bullet, marker | `incidents.py:574-579`, `620-628`, `1895-1899`. |
| incidents-procedure.md §10.9.7 a canary that fails | spec_gap (owner review) | applied | §10.9.7 Fail bullet, marker | `incidents.py:1379-1382`, `1970-1988`; the notice's text added. |
| incidents-procedure.md §10.9.7 a canary that is cancelled | spec_gap (owner review) | applied | §10.9.7 bullet, marker | `incidents.py:1922-1926`. |
| incidents-procedure.md §10.9.7 resume during a recovery | spec_gap (owner review) | applied | §10.9.7 bullet | `incidents.py:1531-1532`, `1546-1565`; §10.9.8's marker covers it too. |
| incidents-procedure.md §10.9.7 its own section (canary) | already_in_spec | no change | §10.9.7 | `arbiter.py:168`, `1705`. |
| window-runner.md 8a (stop rules: a device incident) | spec_gap, secondary | no change | §10.9.1 | §17.1: cross-section. |
| window-runner.md 8b (stop rules: a wedge) | spec_gap, secondary | no change | §10.9.6 | §17.1: cross-section. |
| window-runner.md 9 (every GPU step settles) | spec_gap, secondary | no change | §10.9.5 | §17.1: cross-section. |
| scheduler-items.md §12.6.2 / §10.9.3 column name | spec_change | applied | §10.9.3; §10.11.2 (§10.11 rows) | As incidents-procedure's row (`scheduler.py:59-63`). |
| scheduler-items.md §12.6.2 owner retry of a quarantined item | spec_gap | applied | §10.9.3 retry bullet | `scheduler.py:382-400`. |
| incidents-settle.md §10.9.5 "at least 2 s after the reap" | spec_change (owner review) | applied | §10.9.5 step 2, marker | `incidents.py:699`, `739-742`, `910-911`. |
| incidents-settle.md §10.9.5 flat but not back, and the guard doesn't name another app | spec_change (owner review) | applied | §10.9.5 steps 4-5, marker | `incidents.py:912-921`. |
| incidents-settle.md §10.9.5 before_mb | spec_gap (owner review) | applied | §10.9.5 inputs bullet, marker | `incidents.py:765-811`, `862-865`; `wiring.py:623-627`. |
| incidents-settle.md §10.9.5 host_mb for an incident | spec_change (owner review) | applied | §10.9.5 inputs; §10.9.2 step 3; marker | `incidents.py:1282-1283`, `1728`, `2026-2039`. |
| incidents-settle.md §10.9.5 unknown before_mb or host_mb | spec_gap (owner review) | applied | §10.9.5 step 3, marker | `incidents.py:745-753`, `882`. |
| incidents-settle.md §10.9.5 failed readings | spec_gap (owner review) | applied | §10.9.5 step 6, marker | `incidents.py:896-910`. |
| incidents-settle.md §10.9.5 the guard during settle | spec_gap (owner review) | applied | §10.9.5 step 4, marker | `wiring.py:698-700`; `guard.py:79`; `incidents.py:731-736`, `938-947`, `1748-1750`. |
| incidents-settle.md §10.9.5 fake time | already_in_spec, secondary (owner review) | applied | §10.9.5 fake-mode bullet | Classifier right about §9.6.5; the unscaled band and share are added here (`incidents.py:871-873`). |
| incidents-settle.md §10.9.5 the lease log records every settle | code_followup (owner review) | code follow-up | §10.9.5 (unchanged) | Only the pool's teardown sections log their settle (`host_pool.py:1288-1289`, `wiring.py:192`); the procedure (`incidents.py:1742-1747`) and `tear_down_hosts` (`:1620-1624`) settle with no `on_result` (`wiring.py:698-700`). Fix: wire `VramSettle(on_result=…)` to the lease log. |
| incidents-settle.md §10.9.5 planned stops | already_in_spec (owner review) | no change | §10.9.5 | The `PlannedStop` port is implementation (`incidents.py:814-867`). |
| incidents-settle.md §10.9.6 gpu.wedged_at isn't in the settings registry | code_followup, secondary (owner review) | code follow-up | §10.9.6 | `incidents.py:1223-1253`; `settings.py:114-132`, `157-160` log "unknown key". Same follow-up as engine-wiring 7 (§10.10 rows). |
| incidents-settle.md §10.9.6 when gpu.wedged_at is cleared | spec_gap (owner review) | applied | §10.9.6 `gpu.wedged_at` sub-bullets, marker | `incidents.py:1196-1197`, `1238-1241`, `1862-1864`, `1965`. |
| incidents-settle.md §10.9.6 wedging from outside an incident | spec_gap (owner review) | applied | §10.9.6 second bullet; §10.9.1 `stuck_host` row; marker | `incidents.py:1567-1584`; "no GPU host starts again" from `host_pool.py:815-821`. |
| incidents-settle.md §10.9.6 a planned teardown that finds a stuck host or a failed settle | already_in_spec (owner review) | no change | §10.9.6, §10.3.6 | `incidents.py:1609-1642`. |
| incidents-settle.md §10.9.8 where sleep and resume live | already_in_spec (owner review) | applied | §10.9.8 first bullet | Classifier right; the endpoint `POST /api/v1/admin/power` named. |
| incidents-settle.md §10.9.8 the resume's teardown is under the lease | spec_gap (owner review) | applied | §10.9.8 Resume bullet and sub-bullet, marker | `incidents.py:1586-1645`. |
| incidents-settle.md §10.9.8 "waits for the in-flight command (bounded by its timeout)" | spec_gap (owner review) | applied | §10.9.8 Resume bullet and sub-bullet, marker | `incidents.py:2461-2469`, `2500-2519`. |
| incidents-settle.md §10.9.8 a lane already paused for another reason | spec_change (owner review) | applied | §10.9.8 Resume sub-bullet, marker | `incidents.py:2367-2378`, `2477-2487`, `2521-2525`. |
| incidents-settle.md §10.9.8 duplicate and lost events | spec_gap (owner review) | applied | §10.9.8 bullet, marker | `incidents.py:2313`, `2388-2399`, `2460`. |
| incidents-settle.md §10.9.8 asleep again before the resume ended | spec_gap (owner review) | applied | §10.9.8 bullet, marker | `incidents.py:2367-2387`, `2473-2476`. |
| incidents-settle.md §10.9.8 the backstop's 30 s jump isn't scaled | spec_change, secondary (owner review) | partly | §10.9.8 fake-mode bullet, marker | `incidents.py:2311-2312`, `2411`, `2445`. §9.6.5's exception: cross-section. |
| incidents-settle.md §10.9.8 a resume during an incident's recovery | spec_gap (owner review) | applied | §10.9.8 bullet | `incidents.py:1546-1565`, `1592`. |
| incidents-settle.md §10.9.9 several pause reasons | spec_gap (owner review) | applied | §10.9.9 first bullet, marker | `incidents.py:2227-2228`, `2283-2285`, `2302`. |
| incidents-settle.md §10.9.9 the canary owed with nothing pausing the lane | spec_gap (owner review) | applied | §10.9.9 second bullet, marker | `incidents.py:1659-1664`. |
| incidents-settle.md §10.9.9 incidents the last run left open are adopted | spec_gap (owner review) | applied | §10.9.9 bullet, marker | `incidents.py:1179-1185`, `1655-1658`, `2041-`. |
| incidents-settle.md §10.9.9 the breakers' history at start | spec_gap (owner review) | applied | §10.9.9 bullet, marker | `incidents.py:1653-1654`, `2252-2299`. |
| incidents-settle.md §10.9.9 the canary's reasons | already_in_spec (owner review) | applied | §10.9.9 second bullet | Classifier right; "`restart` and `lease_problem` alone owe none" added (`incidents.py:2230`, `2300-2301`). |
| incident-notes.md §10.10.6 device_incident follows §10.9.1 | already_in_spec (owner review) | no change | §10.9.1 | `incidents.py:120-131`. |
| routes-admin.md /admin/power without a sleep_watch part | superseded, secondary | no change | §10.9.8 | The engine always wires `SleepWatch` (`wiring.py:243`). |
| fault-cuda-incident.md 2 (two more fault lines trip the breaker) | spec_change, secondary | no change | §10.9.3, §10.9.4 | §10.11.2 test 2 already says a third incident trips B1; §9.11 test 2: cross-section. |
| fault-cuda-incident.md 3 ("owner attended" in a live engine) | code_followup (owner review) | code follow-up | §10.9.4 (unchanged) | Same as engine-wiring 14 above; the test patches it (`test_fault_cuda_incident.py:88`). |
| fault-cuda-incident.md 4 (requeue order) | code_followup | code follow-up | §10.9.3 (unchanged) | `scheduler.py:356-359` keeps the item's `seq`, but the arbiter orders by `enqueued_at`, and a resubmitted request without one gets the current time (`arbiter.py:395-399`, `1148-1150`), so A lost its place to B. Fix: resubmit with the original `enqueued_at` (§10.5.1 keeps a given one). |
| arbiter-hosts.md §10.9.2 steps 2-3: whose lease covers the stop | already_in_spec | no change | §10.9.2 | `arbiter.py:1826-1832`, `2082-2101`. |
| arbiter-hosts.md §10.9.2 an idle host's death and the sleep resume | spec_gap | applied | §10.9.2 step 2; §10.3.2 (first run) | `incidents.py:1043-1073`, `1598-1606`, `1711-1719`. |
| arbiter-hosts.md §10.9.7 the canary's section | spec_gap | applied | §10.9.7 first bullet | `arbiter.py:168`, `1704-1706`; `host_pool.py:823-836`. |
| arbiter-hosts.md §10.9.1 the incident hook's detail | spec_gap | applied | §10.9.1 `host_died` row and `cuda_initialized` bullet | `host_pool.py:793`, `1492`, `1567`, `1921-1933`. |
| arbiter-hosts.md §10.9.1 an idle host's death goes to the procedure once | spec_gap | applied | §10.9.1 one-record bullet | `host_pool.py:1074-1085`, `1860-1868`. |
| arbiter-hosts.md §10.9.7 vs §8.7.4: where the canary writes | spec_gap (owner review) | applied | §10.9.7 TTS and `nq` bullets, marker | `host_pool.py:1945-1948`; `incidents.py:504-505`, `1890-1903`, `1945`. |
| **§10.10 (the evidence trail)** | | | | |
| window1-steps.md 8 (preflight: the kernel log is readable) | spec_gap, secondary (owner review) | no change | §10.10.1 | §17.4's preflight row: cross-section. |
| window1-steps.md 10 (preflight: the §17.2 re-run) | spec_gap, secondary (owner review) | no change | §10.10.5 | §17.4: cross-section. |
| window-baseline-kit.md 8 (the CUDA sysmem fallback policy) | spec_gap, secondary (owner review) | partly | §10.10.5 first bullet (the values) | `tools/gpu_window.py:1957`, `2286-2315`. §17.2's row: cross-section. The engine doesn't read the value yet (evidence-trail follow-up below). |
| gpu-readings.md 5 (detecting a rejected clocks_event_reasons.active) | spec_gap | applied | §10.10.2 first sub-bullet | `gpu.py:519-570`. |
| gpu-readings.md 6 (ending the stream) | spec_change | applied | §10.10.2 third sub-bullet | `gpu.py:487`, `571-610`. §10.4.4 needs nothing (the stream is never signalled). |
| gpu-readings.md 7 (the stream's record) | spec_gap | applied | §10.10.2 `win` bullet | `gpu.py:110-122`, `346-370`. |
| engine-wiring.md 7 (gpu.* aren't settings keys: the version record isn't stored) | code_followup (owner review) | code follow-up | §10.10.5, §10.8.3, §10.9.6 (unchanged) | Nothing writes `gpu.versions` (`wiring.py:658-662` compares a stored one when present), so `versions_changed` never fires and §10.10.5's pause (PLAN §6 Rule 6) and the baseline's stale mark are inactive as built; `get_settings` logs "unknown key" for `gpu.wedged_at` (`settings.py:157-159`). Fix: register `gpu.versions`, `gpu.idle_baseline` and `gpu.wedged_at` as internal read-only keys (or keep them in `properties`, §12.8), and store the record at start. |
| evidence-trail.md §10.10.1 the rate cap counts kernel seconds | spec_gap (owner review) | applied | §10.10.1 cap bullet, marker | `evidence.py:69`, `520-552`. |
| evidence-trail.md §10.10.1 when and how suppression is reported | spec_change (owner review) | applied | §10.10.1 cap bullet, marker | `evidence.py:311-314`, `526-535`, `564-570`. |
| evidence-trail.md §10.10.1 <priority> is kmsg's syslog priority | spec_gap (owner review) | applied | §10.10.1 second bullet, marker | `evidence.py:279-308`. |
| evidence-trail.md §10.10.1 kernel.state | spec_gap (owner review) | applied | §10.10.1 third bullet, marker | `evidence.py:219-225`, `497-508`, `536-548`, `605-612`. |
| evidence-trail.md §10.10.1 records overwritten before they were read | spec_gap (owner review) | applied | §10.10.1 EPIPE bullet, marker | `evidence.py:350`, `378-383`. |
| evidence-trail.md §10.10.2 cadence and a missing sample | spec_gap (owner review) | applied | §10.10.2 sample bullet, marker | `evidence.py:819-832`. |
| evidence-trail.md §10.10.2 'records which one': event_field | spec_gap (owner review) | applied | §10.10.2 first sub-bullet and example, marker | `evidence.py:790-791`, `825-826`. |
| evidence-trail.md §10.10.2 the stream's back-off | spec_gap (owner review) | applied | §10.10.2 second sub-bullet, marker | `evidence.py:776-812`. |
| evidence-trail.md §10.10.2 the wsl block | spec_gap (owner review) | applied | §10.10.2 sample and `wsl` bullets, marker | `evidence.py:637-659`, `833-840`. |
| evidence-trail.md §10.10.2 lease and voxpop providers | spec_gap (owner review) | applied | §10.10.2 `wsl` bullet, marker | `evidence.py:852-870`; `wiring.py:630-654`. |
| evidence-trail.md §10.10.2 the last hour reloaded at start | spec_gap (owner review) | applied | §10.10.2 Kept bullet, marker | `evidence.py:719-725`, `910-930`. |
| evidence-trail.md §10.10.2 fake time | spec_gap, secondary (owner review) | partly | §10.10.2 fake bullet; §10.10.1 cap bullet; §10.10.4 long-wait sub-bullet | `evidence.py:1910-1946`. §9.6.5's list: cross-section. |
| evidence-trail.md §10.10.3 windows-events.json format | spec_gap (owner review) | applied | §10.10.3 paragraph, marker | `evidence.py:1004-1014`, `1041-1047`. |
| evidence-trail.md §10.10.3 which 500 are kept | spec_gap (owner review) | applied | §10.10.3 paragraph, marker | `evidence.py:939-960`, `1046-1047`. |
| evidence-trail.md §10.10.3 messages cut at 4,000 characters | spec_gap (owner review) | applied | §10.10.3 bullet, marker | `evidence.py:98`, `1004-1012`. §5.4.3 needs nothing more. |
| evidence-trail.md §10.10.3 the provider match runs twice | spec_gap (owner review) | applied | §10.10.3 bullet, marker | `evidence.py:953-954`, `993-1001`, `1037-1040`. |
| evidence-trail.md §10.10.3 'no events found' is empty | spec_gap (owner review) | applied | §10.10.3 paragraph, marker | `evidence.py:950-952`. |
| evidence-trail.md §10.10.3 a 60 s timeout | spec_gap (owner review) | applied | §10.10.3 bullet, marker; §10.12 row (§10.12 rows) | `evidence.py:97`, `972-990`. |
| evidence-trail.md §10.10.3 the incident record's windows_events value | already_in_spec | no change | §10.10.6 | `evidence.py:141`, `1017-1053`. |
| evidence-trail.md §10.10.4 foreign sections through observe_holder | spec_gap (owner review) | applied | §10.10.4 foreign bullet, marker | `evidence.py:848-851`, `1121-1145`. |
| evidence-trail.md §10.10.4 work_item_id passed by the caller | already_in_spec | no change | §10.10.4 | Internal (`evidence.py:1083-1105`). |
| evidence-trail.md §10.10.4 long waits | spec_gap (owner review) | partly | §10.10.4 long-wait sub-bullet, marker | `evidence.py:1147-1180`, `1324-1340`. §7.7's rows: cross-section (already folded there). As built the check runs only on `waiting`/`holder` lease events (`wiring.py:447-464`), so a long wait behind one unchanged holder raises nothing: code follow-up (see "Seen while folding"). |
| evidence-trail.md §10.10.5 the version record's shape | spec_gap (owner review) | applied | §10.10.5 shape bullet, marker | `evidence.py:1201-1226`. |
| evidence-trail.md §10.10.5 envs and sysmem_fallback aren't passed in | code_followup (owner review) | code follow-up | §10.10.5 (unchanged) | `wiring.py:658` calls `trail.versions()` with neither (`evidence.py:1904-1907`), so M0's record has `envs` `{}` and `sysmem_fallback` null, and an environment's torch or CUDA change can't be seen. Fix: pass each environment's versions from its self-check record (§14.5-§14.7) and the baseline's sysmem reading (§17.2). |
| evidence-trail.md §10.10.5 fake mode versions are `fake` | already_in_spec, secondary | applied | §10.10.5 shape bullet | Classifier right about §9.6.3; one clause added here (`evidence.py:1219-1223`). |
| evidence-trail.md §10.10.5 what pauses the lane | spec_gap (owner review) | applied | §10.10.5 change bullet, marker | `evidence.py:1229-1265`. |
| evidence-trail.md §10.10.5 the notice's sentences | spec_gap (owner review) | applied | §10.10.5 change bullet, marker | `evidence.py:1268-1282`; `wiring.py:310-311`. |
| evidence-trail.md §10.10.5 gpu.versions isn't stored | code_followup (owner review) | code follow-up | §10.10.5 (unchanged) | Same as engine-wiring 7 above. |
| incidents-procedure.md §10.9.1 the incidents row | spec_change (owner review) | applied | §10.10.6 `incidents` row bullet, marker | `incidents.py:108-117`, `1136-1166`, `1291-1337`. §12.4.6 already has these columns. |
| incidents-procedure.md §10.9.2 the note's steps | spec_gap (owner review) | applied | §10.10.6 `steps` row, marker | `incidents.py:410-414`, `1711-1713`, `1737`, `1748-1750`, `1766`, `1783`, `1827`, `1953-1958`, `2011-2012`. |
| incidents-procedure.md §10.9.7 a canary after the owner resumes | spec_gap (owner review) | applied | §10.10.6 bullet after the table, marker | `incidents.py:1534-1536`, `1956-1958`. |
| protocol-loop.md other: lease_hold_s in done | spec_gap, secondary | partly | §10.10.4 `wait_s` bullet | `arbiter.py:1789-1799`; `protocol.py:1887-1891`. §8.9.3's row: cross-section. |
| incident-notes.md §10.10.6 "every line since start-up" means since the current WSL kernel boot | spec_change (owner review) | applied | §10.10.6 `kernel.log` row, marker | `evidence.py:1476-1500`. |
| incident-notes.md §10.10.6 the keyword match | spec_gap (owner review) | applied | §10.10.6 `kernel.log` row, marker | `evidence.py:123-125`, `1470-1473`. |
| incident-notes.md §10.10.6 "the last 60 minutes" of the rolling record and the lease log | spec_change (owner review) | applied | §10.10.6 `gpu-record.jsonl` and `lease.jsonl` rows, marker | `evidence.py:119`, `1185`. |
| incident-notes.md §10.10.6 when the note is written | spec_gap (owner review) | applied | §10.10.6 "When it is written" bullet, marker | `evidence.py:228-236`, `1618-1625`. Put in §10.10.6, not §10.9.2's closing line. |
| incident-notes.md §10.10.6 the kernel log is read again at each write | spec_gap (owner review) | applied | §10.10.6 `kernel.log` row, marker | `evidence.py:613-`. |
| incident-notes.md §10.10.6 an unavailable kernel log | spec_change (owner review) | applied | §10.10.6 `kernel.log` row, marker | `evidence.py:1798-1803`. |
| incident-notes.md §10.10.6 everything in a note is redacted | spec_gap (owner review) | applied | §10.10.6 redaction bullet, marker; §10.10.3 last bullet | `evidence.py:1017-`, `1313-1322`. §5.4.3 already lists notes. |
| incident-notes.md §10.10.6 host-stderr.txt "including any faulthandler dump" | spec_change (owner review) | applied | §10.10.6 `host-stderr.txt` and `stacks_dumped` rows, marker | `evidence.py:120-121`, `1659-1678`. |
| incident-notes.md §10.10.6 values not known yet | spec_gap (owner review) | applied | §10.10.6 bullet after the table, marker | `evidence.py:122`, `1573-1608`, `1845`. |
| incident-notes.md §10.10.6 versions is passed in | spec_gap (owner review) | applied | §10.10.6 `versions` row, marker | `wiring.py:711`. As built the stored record is never written (engine-wiring 7), so the note carries the record computed at start (`w.versions_record`). |
| incident-notes.md §10.10.6 fake mode scales the 60-minute window | spec_gap, secondary (owner review) | partly | §10.10.6 fake bullet | `evidence.py:1925`, `1943-1945`. §9.6.5's list: cross-section. |
| incident-notes.md §10.10.6 the incidents row (not decided here) | spec_change (owner review) | applied | §10.10.6 `incidents` row bullet | Settled by incidents-procedure's row above (`incidents.py:1291-1336`). |
| incident-notes.md §10.10.7, §7.7 incident:<id> only for device incidents | spec_change, secondary (owner review) | partly | §10.10.7 `incident` row, marker | `evidence.py:1776-1781`. §7.7's row: cross-section (already folded there). |
| incident-notes.md §10.10.7 waits that reach the tray after 15 minutes have no §7.7 key | spec_gap, secondary (owner review) | partly | §10.10.7 `card_shared` and `lease_wait_long` rows and bullet, marker | `evidence.py:155`, `163-171`, `1324-1349`. §7.7's rows: cross-section. Nothing raises `card_shared:<req id>` (only `alert_key` knows it): code follow-up (see "Seen while folding"). |
| incident-notes.md §7.7 and §10.10.7 gpu_paused reasons | spec_change, secondary (owner review) | partly | §10.10.7 `gpu_paused` row, marker | `evidence.py:1386-1395`. §7.7's row: cross-section. The oom pause's notice goes out as a plain notice, not an alert: code follow-up (see "Seen while folding"). |
| incident-notes.md §10.10.7 NoticeBoard.notify(kind, level, message) | spec_gap (owner review) | applied | §10.10.7 first bullet, marker | `evidence.py:1386-1395`. |
| take-writer.md §12.5.2 runtime | code_followup, secondary | code follow-up | §10.10.5 (unchanged) | `takes.py:301-306`; the scheduler passes no `runtime` (`scheduler.py:878-887`), so a take's recipe has null `cuda`, `cudnn`, `driver`, `gpu`. Fix: pass §10.10.5's version record to the take writer. |
| arbiter-lane.md §10.8.6 the lease log | spec_gap (owner review) | applied | §10.10.4 `guard` bullet; §10.10.6 `card` row; marker | `arbiter.py:1316-1330`, `1816-1824`, `1958-1967`; `wiring.py:171-192`. |
| arbiter-hosts.md §10.4.2 hung note's host-stderr.txt at the end | spec_gap | applied | §10.10.6 `host-stderr.txt` row | `host_pool.py:1902-1904`. |
| arbiter-hosts.md §10.10.6 the 500 stderr lines | spec_gap | applied | §10.10.6 `host-stderr.txt` row | `host_pool.py:80`, `385`, `787-795`. |
| (carried) guard.md §10.8.7 and §10.10.7 the sharing notices | — | applied | §10.10.7 `lease_no_patch` and `lease_mismatch` rows | The §10.10.7 half of the §10.8 row. |
| (carried) arbiter-lane.md §10.8.6 where remembered choices live | — | applied | §10.10.6 `card` row | The §10.10.6 half of the §10.8 row. |
| **§10.11 and §10.12 (fakes, fault tests, constants)** | | | | |
| guard.md §10.11.1 and §9.6.1: the fake ProcessScan | spec_gap, secondary (owner review) | partly | §10.11.1 `ProcessScan` row, marker | `guard.py:388-482`. §9.6.1's `foreign_procs` row: cross-section. |
| fake-device.md gpu.py's fake readings; the fake clock is the real clock | spec_change | applied | §10.11.1 `Clock` row; `readings_for` bullet | `gpu.py:732-746`. |
| gpu-readings.md 1 (shape of a failed reading) | spec_gap | applied | §10.11.1 bullet | `gpu.py:125-133`, `470-520`. |
| gpu-readings.md 2 (Clock has sleep) | spec_gap | applied | §10.11.1 `Clock` row | `gpu.py:195-208`. |
| gpu-readings.md 3 (version seams) | spec_gap | applied | §10.11.1 `DeviceMemory` and `WindowsGpu` rows | `gpu.py:147`, `185`, `330-337`, `477-479`, `515-517`. |
| gpu-readings.md 9 (T0 ran the real WSL nvidia-smi) | already_in_spec, secondary | no change | §10.11.1 | `engine/tests/test_gpu.py:4-7`, `38-46` (autouse guard). |
| gpu-readings.md 10 (fixtures written, not recorded) | code_followup | code follow-up | §10.11.1 (unchanged) | `engine/tests/fixtures/gpu/*.json` still say "not a recording" (docs/build/M0-PLAN.md:675 asks for recordings). Fix: add real recordings from a GPU window (T2). |
| worker-orphans.md 4 ("promptly" has no number) | spec_gap | applied | §10.11.2 test 10 | `engine/tests/test_worker_orphans.py:47`, `146` (`DRAIN_DEADLINE_S` 10 s). |
| worker-orphans.md 7 (poison-pill request ids) | already_in_spec, secondary | no change | §10.11.2 | `scheduler.py:87-89`; `test_fault_poison_pill.py:98-102`. |
| fault-vram-poison.md §9.11 #4 / §10.11.2 #4 request ids of the two dispatches | superseded, secondary | no change | §10.11.2 | Withdrawn by worker-orphans 7. |
| fault-hung-host.md 4 (how "no handled signal but SIGUSR1" is checked) | spec_change, secondary | partly | §10.11.2 test 5 | `tests/scenarios/test_fault_hung_host.py:168-171`; `tests/test_host_pool.py:90-119`. §9.11 test 5: cross-section. |
| admission.md §9.6.1 no fake RAM: /proc/meminfo stays real | spec_gap | applied | §10.11.1 fake-mode bullet | `admission.py:215-231`; the evidence trail's `wsl` block the same (`evidence.py:637-659`). |
| evidence-trail.md §10.10.1 the fake kernel log | spec_gap (owner review) | applied | §10.11.1 `KernelLog` row, marker | `evidence.py:72-73`, `413-457`. §9.6.1's `kmsg` row: cross-section. |
| fault-cuda-incident.md 1 (§9.11 #2: the NQ worker in GPU placement) | spec_change, secondary | no change | §10.11.2 test 2 | "every fake host is torn down" holds with Tier 1's one host; §9.11 test 2: cross-section. |
| host-pool.md idle unload: the setting's range | spec_change (owner review) | applied | §10.12 `Idle unload` row; marker under the table | `settings.py:116`; §6.7 already says 60–86,400 s. |
| db-settings.md §12.8 raise-only keys | code_followup | code follow-up | §10.12 headroom row (unchanged) | No headroom key in `settings.py:113-130`, so M0 has no "raise only" setting and admission always uses the minimums (§10.7.3). Fix (M1, db-settings owner): register `vram_headroom_mb` and `ram_headroom_mb` with a raise-only check and build `Admission` from them. |
| (carried) host-pool.md Stop it: the wait after SIGKILL | — | applied | §10.12 `After SIGKILL` row ("never scaled") | The §10.12 half of the §10.4 row. |
| (carried) window1-steps.md 13 (120 samples) | — | applied | §10.12 `Idle baseline` row | The §10.12 half of the §10.8 row. |
| (carried) host-pool.md idle unload: the look-again gap | — | applied | §10.12 new `Idle unload re-check` row | The §10.12 half of the §10.6 row. |
| (carried) evidence-trail.md §10.10.3 a 60 s timeout | — | applied | §10.12 new Windows-events row | Also the 10 min window, the newest 500 and the 4,000 characters. |
| (carried) evidence-trail.md §10.10.1 the rate cap counts kernel seconds | — | applied | §10.12 `Kernel log rate cap` row | |
| (carried) gpu-readings.md 4 (timeout for nvidia-smi.exe) | — | applied | §10.12 new query-timeout row | |
| (carried) incidents-settle.md §10.9.8 the backstop's 30 s jump isn't scaled; duplicate events | — | applied | §10.12 `Resume backstop` row | Also the 60 s duplicate window. A bullet under the table says which timers fake mode doesn't scale (the lease's are never scaled: `lease.py` has no scale). |
| (carried) evidence-trail.md §10.10.2 the stream's back-off | — | applied | §10.12 new stream-restart row | |
| **§11 (the LyreBird lease patch)** | | | | |
| gpu-worker-host.md C10 comes first: a fake process arms the real-lease guard before §8.3 step 1 | spec_change, secondary | partly | §11.3 C10 row | `gpu_worker.py:1053-1056`; `lease.py:269-274`. §8.3's first line: cross-section. |
| lb-apply.md STATUS 2026-12-08 / test-real: a timing-sensitive LyreBird test failed once | already_in_spec (owner review) | no change | §11.4 | LyreBird's own scheduler test (`cancel_ack_s=0.5`); widening its timeout is the owner's change in LyreBird. |
| lb-patch-worker.md §11.2 worker_client sections and part 1's same-OFD shortcut | spec_gap (owner review) | applied | §11.2 `worker_client.py` row, marker | diff:1816, 1848, 2204-2267. |
| lb-patch-worker.md §11.1 item 3, §10.3.5: a worker that never had a section | spec_change (owner review) | applied | §11.1 items 3 and 4, marker | diff:215, 1365-1375, 1819, 1981. |
| lb-patch-worker.md §11.1 item 3, §10.9.5: settle's inputs in LyreBird | spec_gap (owner review) | applied | §11.1 item 3, marker | diff:1195-1231, 1769-1773, 1858, 2063. §10.9.5's unknown-share rule is in §10.9.5 step 3 (§10.9 rows). |
| lb-patch-worker.md §11.1 item 4: synchronise before which answers | spec_gap (owner review) | applied | §11.1 item 4, marker | diff:1322-1327, 1384-1405. |
| lb-patch-worker.md §10.3.3 step 1 in LyreBird | spec_gap (owner review) | applied | §11.1 item 4, marker | diff:1278, 1467-1500. |
| lb-patch-worker.md §10.4.6 in LyreBird | spec_gap (owner review) | applied | §11.1 item 4, marker; §10.4.6 step 3 (first run) | diff:729-736, 1355-1384, 1536-1558 (`hold_for_teardown`: one try, polling, no waiter note; the `teardown` note only when the engine is gone). |
| lb-patch-worker.md how a LeaseError reaches the job: WorkerError code `lease` | spec_gap (owner review) | applied | §11.1 new item 9, marker | diff:230-231, 268, 281-282, 1701, 2033, 2279, 2303. |
| lb-patch-worker.md §11.1 item 5: ending waits, and the phase | spec_gap (owner review) | applied | §11.1 item 5, marker | diff:270, 1788, 1803, 1851, 1912-1923, 2226. |
| lb-patch-worker.md threads: lb-lease-<pid> and lb-lease-settle-<pid> | spec_gap (owner review) | applied | §11.2 opening paragraph, marker | diff:2293-2295, 2403, 2430. |
| lb-patch-worker.md stop(), kill() and spawning wait for the hold | spec_gap (owner review) | applied | §11.1 item 3, marker | diff:1852, 1991, 2000, 2010. |
| lb-patch-worker.md LyreBird's kill paths: untouched, but a settle hold follows | spec_gap (owner review) | applied | §11.1 "Not in the patch" kill-paths bullet, marker | diff:81-85, 234, 1981-2000. |
| lb-patch-worker.md risk for the owner: LyreBird's launcher timeouts | spec_gap (owner review) | applied | §11.4 residual risks, marker | diff:81-91, 238. |
| lb-patch-worker.md test files beyond §11.2's table | spec_change (owner review) | applied | §11.2 new `test_scheduler.py` row; `test_worker_fake.py` row; closing sentence (`test_main.py` unchanged); marker | diff:13-25. |
| lb-patch-worker.md §11.2 sizes against the estimates | spec_change (owner review) | applied | §11.2 size column and total, marker | The diff's own header (diff:13-25): 11 files, +3,196 −94. Merged with lb-patch-lease's sizes row. |
| lease-locking.md C5 test set-up | already_in_spec | no change | §11.3 | `tools/lease_conformance.py` exists. |
| lease-files.md C2's sister-app fixture | code_followup | code follow-up | §11.3 C2 (unchanged in substance) | `engine/tests/fixtures/lease/sister_*.json` are still hand-written from SPEC (compact separators, host `audiocraft`); docs/build/followups-open.md §2. Fix: replace them with bytes written by the patched `gpu_lease.py` (host `gpu-worker-audiocraft`). |
| lease-files.md C10 mechanism | spec_gap, secondary | partly | §11.3 C10 row | `lease.py:240-280`; armed in `gpu_worker.py:1056`, `nq_worker.py:1010`. §9.2's Elsewhere: cross-section. |
| lease-files.md C10 "no test": how far the guard reaches | code_followup | code follow-up | §11.3 C10 (unchanged) | `engine/tests/conftest.py` doesn't arm `forbid_real_lease_dir()` suite-wide, nor does the engine in fake mode (only the fake hosts and some test modules do). Fix: arm it in conftest for every test and first thing in a fake engine. |
| lb-patch-diff.md §11.2 docs/SPEC.md row: size and placement of LyreBird's SPEC text | spec_change | applied | §11.2 `docs/SPEC.md` row; §11.1 item 8 | diff:170-174. |
| lb-patch-diff.md §11.3 lease_conformance.py runs each implementation in an agent process | spec_gap | applied | §11.3 paragraph and C3, C5, C10 bullets | `tools/lease_conformance.py:1-37`, `76`, `136`, `382`, `957-979`. |
| lb-patch-diff.md §11.3 C7 runs at the lease level, in both directions | spec_gap | applied | §11.3 C7 bullet | `tools/lease_conformance.py:22-37`, `78`, `811`, `889-895`. |
| lb-patch-diff.md §11.3 --clone fallback to /var/tmp, and the conformance record | spec_change | applied | §11.3 paragraph and last bullet; §11.4 How it is made | `tools/lease_conformance.py:68`, `71`; `tools/lyrebird_patch.sh:6-14`, `59-63`. |
| lb-patch-diff.md §11.4 make-diff and its cover text | spec_gap | applied | §11.4 What the owner gets, sub-bullets | `tools/lyrebird_patch.sh:446-499`; diff:1. |
| lb-patch-diff.md §11.4 check-diff | spec_gap | applied | §11.4 check-diff sub-bullet | `tools/lyrebird_patch.sh:501-558`. |
| lb-patch-diff.md §11.4 and D15: apply-real and test-real for lb-apply | spec_change (owner review) | applied | §11 opening paragraph, marker; §11.4 Applying bullet | `tools/lyrebird_patch.sh:562-654`; docs/build/M0-PLAN.md:108 (D15). §0 rule 1 needs nothing (the patch stays the only change to another app). |
| lb-patch-diff.md §11.4 test now also guards the tree | spec_gap | applied | §11.4 test sub-bullet | `tools/lyrebird_patch.sh:242-243`, `257-258`, `276`, `468`. |
| lb-patch-diff.md a CRLF copy of the diff doesn't apply (.gitattributes) | code_followup, secondary (owner review) | code follow-up | §11.4 (unchanged) | `.gitattributes` has no `*.diff` rule (`* text=auto`), so a Windows checkout may give the diff CRLF endings that `git apply` refuses; `check-diff` refuses CRs and `apply-real` applies an LF copy (`tools/lyrebird_patch.sh:111`, `511`, `604`). Fix: add `*.diff text eol=lf`; then §1.8.8 lists `.diff` as LF (cross-section). |
| lb-patch-lease.md §11.4 where the throwaway clone lives | spec_change | applied | §11.4 How it is made | `tools/lyrebird_patch.sh:8-13`, `56-58`, `228-230`, `675-681`. |
| lb-patch-lease.md §11.4 the throwaway environment (contents) | spec_gap | applied | §11.4 environment sub-bullet | `tools/lyrebird_patch.sh:68`, `115-150`. |
| lb-patch-lease.md §11.4 the throwaway environment (its cache in ~/.cache) | code_followup | code follow-up | §11.4 (unchanged) | `tools/lyrebird_patch.sh:60` (`ENV_ROOT` under `~/.cache`), and uv runs without §1.8.3's cache variables, against §0 rule 2. Fix: move `ENV_ROOT` and uv's cache under VoxPop's own places (the app home's cache, or `/var/tmp` beside the clone). |
| lb-patch-lease.md §11.4 test | spec_gap | applied | §11.4 test sub-bullet | `tools/lyrebird_patch.sh:233-285`. |
| lb-patch-lease.md §11.4 save-part <n> and the parts | spec_gap | applied | §11.4 parts sub-bullet | `tools/lyrebird_patch.sh:20`, `110-113`, `152-157`, `300-330`, `465`. |
| lb-patch-lease.md §11.2 config.py: Paths.gpu_lease_dir | spec_gap | applied | §11.2 `config.py` row | diff:396-444. |
| lb-patch-lease.md §11.1 item 7: where LYREBIRD_GPU_LEASE_DIR is refused | spec_gap | applied | §11.1 item 7 | diff:303-447. |
| lb-patch-lease.md §11.2 conftest.py: a check that the real one is never opened | spec_gap | applied | §11.2 `conftest.py` row | diff:2553-2654. |
| lb-patch-lease.md §11.1 item 3 and §10.9.5: settle() lives in gpu_lease.py | already_in_spec | no change | §11.1 item 3 | diff:1181-1227. |
| lb-patch-lease.md §10.2.2 in LyreBird: start-up checks | spec_gap | applied | §11.1 item 1 | diff:529-531, 868, 2027-2033. |
| lb-patch-lease.md §11.2 sizes | spec_change | applied | §11.2 table | Used the diff header's exact figures (as lb-patch-worker's row) rather than rounded ones. |
| (carried) lb-patch-worker.md §10.3.5 "taken at once" after an unexpected exit: yield_turn=False | — | applied | §11.1 item 3 ("without the turn-taking yield, §10.3.7") | The §11 half of the §10.3 row. |
| (carried) lease-files.md §10.2.3 bytes; lb-patch-lease.md note bytes | — | applied | §11.3 C2 row (readers never compare bytes) | The §11.3 half of the §10.2 rows. |
| (carried) lease-locking.md §10.3.7 sections shorter than the 0.1 s check | — | no change | §11 | The open question is §20's: cross-section. |

## Seen while folding

Gaps between the built code and the contract that no item names directly, found while checking the
code; each is a code follow-up and the spec text stays the contract.

- **Lease checks aren't re-run on resume** (lease-files row, §10.2.2): `LeaseClient.run_checks()` is
  called only at start (`wiring.py:616`), so a failed check pauses the lane until the engine
  restarts. Fix: re-run the checks on the owner's resume of a `lease_problem` pause.
- **No spill detection** (admission row, §10.7.6): `admission.possible_spill` is called only inside
  `SpillWatch` (`admission.py:819`), which nothing builds, although `perf_stats` records `rtf`, so
  M0 raises no `possible_vram_spill`. Fix: wire `SpillWatch` to each generation's RTF.
- **Long-wait notices behind one holder** (§10.10.4): `wiring.lease_event` checks a wait only on the
  `waiting` and `holder` events (`wiring.py:447-464`), and `holder` comes only when the holder
  changes (`lease.py:1479-1500`), so a wait behind one unchanged holder never raises
  `lease_wait_long` or its alert. §7.7's fold notes the same. Fix: check waiting requests on a timer
  (the rolling record's 3 s tick).
- **The oom pause isn't an alert** (§10.10.7): the arbiter publishes OomTracker's `gpu_paused` notice
  through `wiring.notice` without an `alert_key` (`arbiter.py:2126-2127`, `wiring.py:503-521`), so
  it reaches neither the tray nor the alert list, unlike the other `gpu_paused` notices
  (`NoticeBoard.notify`). Fix: raise it through `board.notify("gpu_paused", …)`.
- **`card_shared`'s 15-minute alert isn't raised** (§10.8.6, §10.10.7): only `evidence.alert_key`
  knows `card_shared:<req id>`; no code raises it once a `waiting_card` episode reaches 15 minutes.
  Fix: raise it from the arbiter's episode at the tray threshold, as the lease log does for
  `lease_wait_long`.
- **The card notice's buttons never reach the UI** (§10.8.6): `wiring.notice` publishes §7.3's
  fields only and drops the notice's `apps` (the buttons) and `req_id` (`wiring.py:503-521`), and
  no route calls `arbiter.proceed_once` (routes-gpu row). Fix: carry the buttons in the notice (or
  the GPU status's guard object) and add a proceed-once route.

## Check

Status: DONE (2026-12-23). An independent check of the fold above, made after it; this editor is
now the only one editing 10.md and 11.md.

**What was checked.** Every row marked applied (305 items, plus 12 carried halves) or partly
applied (40) was re-derived from its erratum's item and the code, then read against 10.md and
11.md: true to the code, complete (tables, constants, examples), consistent with the rest of §10
and §11, and in SPEC's style. Code read: `lease.py`, `protocol.py` (`HostLease`, `start_host`,
the drain), `worker_client.py` (argv, environment, hung), `host_pool.py`, `arbiter.py`,
`admission.py`, `guard.py`, `foreign_apps.py`, `gpu.py`, `evidence.py`, `incidents.py`,
`lifecycle.py`, `wiring.py`, `config.py`, `scheduler.py`, `views.py`, `settings.py`, `app.py`,
`__main__.py` (`Drain`, `drain_seconds`), `routes/gpu.py`, `registry.py`; `tools/lease_conformance.py`,
`tools/lyrebird_patch.sh`, `patches/lyrebird-gpu-lease-v1.diff` (cover text, `gpu_lease.py`,
`worker_client.py`, `gpu_worker.py` parts) and `launcher/VoxPop.cs:3170-3190`. Every code
follow-up was re-judged, and the no-change rows were spot-checked. Mechanical checks: every §n.m
reference in both files resolves to a heading; every table has a consistent column count; the 33 +
2 "*Decided here:*" markers are all still there (counted with wrapped lines joined: a plain `grep`
misses wrapped ones); the M4+ reservations are kept; there are 46 + 4 owner-review markers, and
the check added none. A sentence-level comparison with the frozen §10 and §11 found no original
rule dropped except the one restored below (#29).

**Verified as folded.** Apart from the corrections below, the applied and partly applied rows are
true to the code, including the hard ones: lease v1's checks, notes, waits, turn-taking and holder
identification (`lease.py:157-200`, `380-600`, `700-866`, `948-1545`); the host's no-op `LOCK_EX`,
fallback wait and drain (`protocol.py:1600-1757`, `2405-2470`); the sweep (`lifecycle.py:228-716`);
hung hosts and Stop it (`host_pool.py:274-290`, `611-737`, `1326-1469`); the arbiter's order,
loop, lane and estimates (`arbiter.py:270-470`, `640-1000`, `1470-2207`); admission and `oom`
(`admission.py:130-800`); the guard (`guard.py:115-974`, `foreign_apps.py`); the incident
procedure, settle, canary, sleep and start (`incidents.py:90-2543`); the evidence trail
(`evidence.py:100-1948`); and §11's patch, conformance script and patch tool.

**Corrected in 10.md and 11.md** (33):

| # | Where | What was wrong | Now |
|---|---|---|---|
| 1 | §10.2.2 notices bullet | "end 'so GPU work is paused.'": a failed system call gives its own error ("Cannot read the GPU lease directory …: …", `lease.py:951-1027`), and the bullet didn't say how the notice goes out | "most of them"; the system-call form; at start-up as `gpu_paused` (`wiring.py:308-309`); a failed creation of `L` fails check 2 (`lease.py:954-958`) |
| 2 | §10.3.2 first bullet; §10.3.3 step 1 | a host "reads `VOXPOP_LEASE_FD`": hosts take the fd from `--lease-fd <n>` (`worker_client.py:849-850`; `gpu_worker.py:107`, `1063`; `protocol.py:2501-2525`), as §8.3 step 6 says; only the shim uses the variable | `--lease-fd <n>` with `VOXPOP_LEASE_FD` beside it; step 1 also names the fake host's refusal of the real lease file (`protocol.py:1512-1513`) |
| 3 | §10.3.2 host `flock` bullet | "once at the start of each leased section": a fallback wait makes many tries (`protocol.py:1661-1712`); §8.10 item 5 was corrected the same way | one try, or the tries of its fallback wait |
| 4 | §10.3.8 item 2 | "the sweep (§10.4.8) and every other check use this test" contradicted §10.4.8, whose sweep has no lease identity and its own fdinfo test (`lifecycle.py:389-447`) | no check takes the lease for free on `/proc/locks` alone; the sweep uses its own test |
| 5 | §10.3.8 item 3 | "this engine's when … its parent is the engine" read as any process | "a VoxPop process whose parent …" (`lease.py:789-794`); rewrapped |
| 6 | §10.4.1 bullet | "The table is `arbiter.STEP_LIMITS`": only the `load`…`unload` rows are (`arbiter.py:179-187`) | named rows |
| 7 | §10.4.2 step 3 | "sends it once: not again … so a host may still get one from each clock" read as a contradiction | the pool sends one per episode, none when the client's bound did; at most one per clock (`host_pool.py:1362-1376`, `worker_client.py:771-773`) |
| 8 | §10.4.3 table | "The wait is withdrawn": §10.3.4 now reserves "withdrawn" for the keep-the-note path; a cancel cancels the wait and deletes the note (`arbiter.py:1721-1725`) | cancelled; in the guard or admission the section ends with nothing sent |
| 9 | §10.4.6 triggers | §8.11.4's `lease_error` trigger was missing (`protocol.py:2260-2262`, `2371-2373`, `2448`) | added, with no lease call at step 3 after it |
| 10 | §10.5.6 `canary_pending` | "false otherwise": a wedge during a recovery never calls `end_recovery` (`incidents.py:1829-1869`), so it stays true under `wedged` | stated; a failed canary also ends it |
| 11 | §10.5.6 `lane.message` | the holder list missed another lease app's own id and named "another app (<name>)" loosely (`arbiter.py:793-811`) | full list, `arbiter.holder_label`; minutes with one decimal |
| 12 | §10.5.6 mapping bullet | implied GpuStatus keeps `guard.reason`, `foreign_mb`, `activity`, `baseline_at`; `views.py:441-446` keeps `state`, `checked_at`, `apps` | stated |
| 13 | §10.6.1 idle unload | "withdrawn" for an idle teardown called off: its wait is cancelled (`host_pool.py:1200-1204`), the lease log says `withdrawn` (`wiring.py:69-73`) | "called off", with both facts |
| 14 | §10.7.2 | "`context_mb` is measured once per environment": nothing measures it; `admission.host_vram_mb` is always called without a context figure (`host_pool.py:524-536`) | as-built note (new code follow-up 4) |
| 15 | §10.7.3 Refused bullet | "the fewest … that cover it, least recently used first": `plan_eviction` takes the LRU prefix that covers it, which needn't be the fewest (`admission.py:411-424`) | "least recently used first, as many as it takes" |
| 16 | §10.7.3 M0 bullet | incomplete: the `gen_increment_mb` and context stand-ins weren't named, and the stand-in `evictable_mb` counts idle models the arbiter's `load` never names in `evict` (`wiring.py:387-392`; `arbiter.py:1651-1660`; `gpu_worker.py:536`) | completed, with the gap (new code follow-up 3) |
| 17 | §10.7.3 Windows bullet | "shown in the GPU status": only the lease log line records it (`admission.py:378-391`) | as-built note (new code follow-up 5) |
| 18 | §10.8.1 last bullet | the guard is said to run under purpose `guard_check`: the arbiter never writes it (`arbiter.py:1705-1707`, `1844-1858`), and `POST /api/v1/gpu/guard/check` runs the guard outside the lease with `voxpop_mb` 0 and outside the arbiter (`routes/gpu.py:132-139`) | as-built note (new code follow-ups 6-7) |
| 19 | §10.9.2 step 1 | "waits are withdrawn": the procedure's `recovering` stop cancels them; the requests keep their place (`arbiter.py:1583-1584`, `1721-1725`) | cancelled, requests keep their place |
| 20 | §10.9.2 step 3 | silent on a host that outlives its teardown timeout without state `D`: `reap` marks it hung and waits with no limit (`host_pool.py:611-634`, `1326-1360`) | added |
| 21 | §10.9.2 first bullet | "Steps 1-6 run in the arbiter's incident hook" missed an idle host's death (the pool's report, `host_pool.py:1860-1868`) and Stop it's own hold (`host_pool.py:676-737`) | all three places |
| 22 | §10.9.4 B3 bullet | silent on a `voice.prepare` step and a generation sent again after `voice_unknown` (`incidents.py:1515-1522`; `arbiter.py:1896-1913`) | lifecycle `voice.prepare` doesn't count; the resend counts again |
| 23 | §10.9.7 first and TTS bullets | the canary's `voice.prepare` "precedes" the generation: the canary carries it as `prepare`, sent only when the fresh host answers `voice_unknown` (`incidents.py:660-685`; `arbiter.py:1660-1661`, `1896-1913`) | stated so |
| 24 | §10.10.1 first bullet | "every incident note says 'kernel log unavailable: <reason>'" contradicted §10.10.6 (the first line is `unavailable: <reason>`); the notice's kind and text weren't given (`evidence.py:582-586`) | aligned, kind and text named; a reader failure later is the same |
| 25 | §10.10.2 example and bullet | the example's `lease` (`waiters`, no `ours`, `since`, `source`) and `voxpop.section` (no `timeout_at`) didn't match the bullet's "the lease status object" or the providers (`wiring.py:630-654`; `arbiter.py:1332-1359`, `629-632`) | the example is the lease status object and `InFlight`; the bullet says what each part is |
| 26 | §10.10.4 long waits | "a production request": every request that isn't `interactive` uses that rule, an arbiter step's included (`wiring.py:447-464`) | "any other request" |
| 27 | §10.10.6 `kernel.log` row | "read again each time the note is written": only at step 1 and when finalised (`evidence.py:1708`, `1724-1760`, `1855`; `step()` rewrites only `incident.json`) | stated |
| 28 | §10.10.6 `versions` row | "The stored version record": the note carries the record taken at this start (`wiring.py:658`, `711`), and nothing stores one | "taken at this engine's start" |
| 29 | §10.11.1 `ProcessScan` row | dropped the original "fixture process tables, LyreBird and ChapterStream included", which `FakeProcessScan` still serves (`guard.py:401-421`) | restored beside `foreign_procs` |
| 30 | §10.12 | "Settings marked 'yes' are editable in Settings → Advanced": §18.9.3 makes the M0 panel read-only, and only `idle_unload_s` is a key (`settings.py:113-133`); residency and the warm bound are fixed (`arbiter.py:91-92`) | as-built bullet |
| 31 | §10.2.2 check 4 and re-run bullet; §10.4.7 timer 2; §10.5.6 GPU status; §10.7.5 step 2; §10.7.6; §10.8.6; §10.8.7 `mismatch`; §10.9.3 at 1; §10.9.4 unattended; §10.9.5 step 4 and lease log; §10.10.4; §10.10.5; §10.10.7 | the fold left these contracts with no word that M0 doesn't meet them, while it noted others (§10.2.2's start-up-only checks, §10.7.3's keys, §10.7.4's RAM) | one "As built, …: a code follow-up" sentence each, naming the gap and its code follow-up (the fold's, or one of the new ones below) |
| 32 | §11.1 item 1 | the failed check's error is item 9's (`WorkerError("lease")`, diff:2027-2033), not said | cross-referenced |
| 33 | §11.4 environment | the throwaway environment's `~/.cache` location (the fold's own code follow-up) had no as-built word | as-built note |

**Calls re-judged.**
- The 36 code follow-ups hold; each was checked again in the code: `config.py:91-108` with
  `lease.py:918-922`; `lease.py:769-773`; `app.py:436-454` (nothing sets `stdin_eof`);
  `VoxPop.cs:3186-3189` (posts `stop` only); `lifecycle.py:260-266`; `wiring.py:342-347`,
  `routes/gpu.py:76`; `arbiter.py:2114-2122` with `worker_client.py:651-653`; `gpu.py:696-731`;
  `arbiter.py:1789-1799`; `guard.py`/`arbiter.py` (nothing pauses on `mismatch`);
  `tools/gpu_window.py:356-360`, `530-545`; `routes/gpu.py:143`; `arbiter.py:1948-1950`;
  `wiring.py:698-700` (`voxpop_mb=0`, no `on_result`); `wiring.py:707-717` (no
  `last_user_action`); nothing writes `gpu.versions` (grep); `wiring.py:658`;
  `scheduler.py` (no `enqueued_at` on resubmit); `scheduler.py:878-887`;
  `tests/fixtures/gpu/*.json`; `settings.py:113-133`; `fixtures/lease/sister_*.json`;
  `tests/conftest.py`; `.gitattributes`; `tools/lyrebird_patch.sh:60`. The owner's calls
  (w1-golden 7, w1-nq-probe 5b, w1-preflight-baseline 1, 7 and 9) stay the owner's.
- The six "Seen while folding" gaps hold (`wiring.py:616`; no caller of `SpillWatch`;
  `wiring.py:447-464`; `arbiter.py:2126-2127` into `wiring.notice`; nothing raises
  `card_shared:<req id>`; `wiring.py:503-521` with no `proceed_once` route).
- The no-change rows spot-checked hold. There are no rejected rows.

**New code follow-ups found by the check.**
1. Check 4 at spawn doesn't pause the lane: `HostPool._spawn` calls `open_ofd()`
   (`host_pool.py:1005`), and the arbiter catches its `LeaseProblem` as a failed `ensure_ready`,
   so the request ends `host_unavailable` (`arbiter.py:1609-1624`) with no `lease_problem` pause
   and no replaced-file notice. Fix: let a `LeaseProblem` from the pool reach `_dispatch`'s
   `LeaseError` branch, and publish its notice.
2. After a failed start-up lease check and the owner's resume, every spawn fails `host_unavailable`
   because no lease identity was fixed (`lease.py:940-945`, `1029`); part of "re-run the checks on
   resume" (Seen while folding).
3. The arbiter's lifecycle `load` names no `evict` (`arbiter.py:1651-1660`) while admission counts
   the host's idle models as `evictable_mb` (`wiring.py:387-392`), so a load admitted only by
   counting them gets no room made. Fix: send the counted models in the load's `evict`, or count
   none.
4. `context_mb` is never measured: `admission.host_vram_mb` is always called without it
   (`host_pool.py:524-536`), so every context counts 600 MiB.
5. A Windows check that is `not_measurable` reaches only the lease log line
   (`admission.py:378-391`), not the GPU status §10.7.3 names.
6. The holder note never says `guard_check` while the guard runs (`arbiter.py:1705-1707`,
   `1844-1858`), though `lease.VOXPOP_PURPOSES` and the guard's docstring have it. Fix:
   `set_purpose("guard_check")` around the guard, back to the step's after.
7. `POST /api/v1/gpu/guard/check` runs the guard without the lease, with `voxpop_mb` 0, and
   outside the arbiter, so its verdict never reaches the `guard` status the answer carries
   (`routes/gpu.py:132-139`; `wiring.py:107-112`; `arbiter.py:1361-1367`). Fix: run it through the
   arbiter (a `requested` check inside a section).
8. The incident note's `lease` also comes from `arbiter.lease_status()` without a `/proc` reading
   (`host_pool.py:1953`, `lease_status=arbiter.lease_status`): one fix with the
   arbiter-lane lease-object follow-up.

**Left open.**
- §10.9.6's "Release the GPU lease anyway" (§6) names an action §6 doesn't have and M0 doesn't
  build (`routes/gpu.py` has no such route); pre-existing text, left for the owner (cross-section).
- §6.7's `idle_unload_s` note still says "where §10.12 says 5–60 min"; §10.12 now says 60–86,400 s
  (cross-section).
- The four owner questions the fold sent to §20 are not there yet (20.md is unchanged).
- The 46 + 4 owner-review markers stand for the owner.
