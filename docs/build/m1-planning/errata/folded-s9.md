# Errata folded into SPEC §9 (spec-work/09.md)

Status: DONE. Started 2026-12-22; the run was cut off after §9.7.1 and resumed on 2026-12-23,
which folded §9.7.2 to §9.13 and completed one earlier row (§9.10 step 3). 187 items: 105 applied,
32 partly, 36 no change, 14 code follow-ups, none rejected; 3 extra rows (no erratum) record
consistency fixes. Summaries of the code follow-ups and the cross-section parts are at the end.

One row per item: errata file and item | kind | outcome | where (§n.m) | note. Outcomes:
- **applied**: §9 now states the as-built rule (or already did, and its wording was made exact).
- **partly**: the part that falls in §9 is applied; the rest belongs to another section and is
  reported as cross-section.
- **code follow-up**: the code is wrong or unfinished, so §9 stays; the fix is listed.
- **no change**: already in §9 as built (checked against the code), superseded, or a secondary
  item with no part in §9 (its own section is named as cross-section).
- **rejected**: the fold was not made (reason given).

| Errata file and item | Kind | Outcome | Where | Note |
|---|---|---|---|---|
| lease-files.md §10.2.1 fake refusal | spec_gap, secondary | partly | §9.2 table, lease row; the paragraph under the table | lease.py:157-168 (`is_real_lease_dir`: normpath/realpath inside, same directory inode, same lock-file inode; `stat`/`lstat` only), config.py:257-262. §10.2.1's Fake row: cross-section. |
| lease-files.md C10 mechanism | spec_gap | applied | §9.2 **Elsewhere**, new bullet | lease.py:240-280 (audit hook, `RealLeaseDirTouched` not an `OSError`, hits recorded); armed before argument parsing in gpu_worker.py:1055-1056 and nq_worker.py:1009-1010, and per test module (test_lease_files, test_lease_locking, test_arbiter*, test_incidents*, test_gpu_window*, test_gpu_worker_fake, test_protocol_loop, test_server_shim). |
| fault-fork-cpu-isolation.md §9.11 #9 / §9.2 `VOXPOP_GPU_LEASE_DIR` unset | spec_change | applied | §9.2 table, lease row; §9.11 test 9 | config.py:257-262 (fallback `<app home>/tmp/fake-gpu-lease`); test_fault_isolation_guards.py:84-96 asserts the fallback and nothing at the real path. |
| fault-fork-cpu-isolation.md §9.11 #9 library | spec_change | applied | §9.2 intro and library row; §9.11 test 9 | config.py:209-212 raises `ConfigError("library")`; test 9 now expects `library` (the test accepts either). |
| engine-startup.md 9 (§9.2 library refusal) | spec_change | applied | §9.2 intro and library row | config.py:203-212. The fold said "after `realpath`"; the code normalises (`os.path.normpath`, after `win_to_wsl`), so the row says "normalised path". The regex is `^/mnt/[a-z]/users/[^/]+/music(/|$)`, case-insensitive. |
| config-roots.md §9.2's library subsumed by §4.3's Music-folder rule | spec_change | applied | §9.2 library row | Same fold as engine-startup 9. |
| config-roots.md §3.6 `Paths.models_dir` | spec_change | applied | §9.2 table, model cache and lease rows | config.py:168-169, 244-262: unset `VOXPOP_MODELS` gives `<app home>/models`, unset lease gives the fallback; both refused only when they reach the real ones. The app home row was widened the same way ("equals or lies inside"), as config.py:247 checks (`_inside`). |
| config-roots.md §4.3 vs §9.2: real paths from `$HOME` | spec_gap, secondary | partly | §9.2 paragraph under the table | config.py:92-108 (`real_home`: `$HOME`, else the password database). §9.2 now says the real lease directory is always the password database's and the real-mode lease client refuses any other (lease.py:138-142, 918-922). The as-built consequence the fold wanted written (a real engine whose `$HOME` differs fails to start) is the lease-files code follow-up below, so it isn't stated as a rule. §4.3 part: cross-section. |
| config-roots.md §4.3 real mode: the `VOXPOP_FAKE_*` refusal | already_in_spec | no change | §9.2 **Elsewhere** | config.py:265-266, code `startup`; §9.2 already says so. |
| lease-files.md §10.2.1 vs config-roots: the password database | code_followup, secondary | code follow-up | §9.2 (contract stated) | config.real_roots builds the real lease from `$HOME` (config.py:92-108); the real-mode `LeaseClient` refuses anything but `real_lease_dir()` (lease.py:918-922), so a `$HOME` unlike `pw_dir` fails start-up; `lease.resolve_lease_dir` (lease.py:171-200) has no caller. Fix: take the real lease root from the password database at start-up. |
| slice-t0.md Run 2, Device: cuda, not fake (§9.10 step 3 vs §9.3.1) | spec_change | applied | §9.3.1; §9.10 step 3 | takes.py:91-98 (`_device`: a result's `fake` becomes the ready's device), :319 (recipe `fake`); gpu_worker.py:58 (`DEVICE = "cuda"`), 276 (`FakeAdapter.device = "fake"`); test_slice.py asserts `('cuda', 'fake')`. The §9.10 step 3 edit was missing after the cut-off run and was made on resuming (device `cuda`, precision `fake`; slice.e2e.ts:206-207 asserts the same). |
| e2e-slice-status.md 3 (§9.10 step 3 device is cuda) | spec_change | partly | §9.3.1; §9.10 step 3 | Same fold as slice-t0's. §12.5.2's `device` row already says so (folded there): no cross-section left. §9.10 step 3 completed on resuming (see the row above). |
| e2e-slice-status.md 1c (fake mode lists one preset, `default`) | spec_gap | applied | §9.3.1, new paragraph | envs.py:229; views.py:57-58. Matches §6.8's folded `presets` row. |
| fake-tts-audio.md §9.3.2 Voice band | spec_change | applied | §9.3.2 table, Voice band | fake_tts.py:35-36, 59-66. Also made exact: `cps` uniform, `f0` log-uniform, from the digest's first two 4-byte words. |
| fake-tts-audio.md §9.3.2 Pauses | spec_gap | applied | §9.3.2 table, Pauses | fake_tts.py:81-89 (`_gap_pause`), 111-124 and 228-250 (lead-in and tail × pace). |
| fake-tts-audio.md §9.3.2 Sentence position p | spec_gap | applied | §9.3.2 table, Word pitch | fake_tts.py:92-108. |
| fake-tts-audio.md §9.3.2 Randomness | spec_gap | applied | §9.3.2 table, Randomness | fake_tts.py:131-140 (`_seed_bytes`), 179-225 (word draws, then fault choices); the seed is read big-endian (fake_tts.py:185). The fold's "a fault never changes the unfaulted words' draws" was dropped: `fault` is in the seed material, so any fault re-seeds every draw; the row states the draw order and the re-seeding instead. |
| fake-tts-audio.md §9.3.2 Format | spec_change | applied | §9.3.2 table, Format | fake_tts.py:321-332 (`wav_bytes`); gpu_worker.py:222-236 (`float_wav_bytes`, byte-identical for mono). |
| gpu-worker-host.md The WAV: written by the host | spec_change, secondary | partly | §9.3.2 table, Format | gpu_worker.py:639-646 (generate, `ctx.gpu_done()`, `checked_audio`, `publish_file`); the fake is called with `out_path=None` (gpu_worker.py:355). §8.9.1/§8.10 part: cross-section. |
| fake-tts-audio.md §9.3.4 `said` `punct`; `asr.mishear`; canonical JSON | spec_change | applied | §9.3.4 example and bullets | fake_tts.py:241 (`punct`: the gap's non-space characters, :98), 278-283 (`mishear` indices), 352-365 (`write_sidecar`: canonical JSON + newline). Also corrected the `said` bullet's "the probability the fake ASR will report": the fake ASR ignores it and computes its own (fake_asr.py:185-189). |
| fake-tts-audio.md §9.3.4 `speech`: bursts less than 0.5 s apart merge | spec_gap | applied | §9.3.4 `speech` bullet | fake_tts.py:274, 297-305. |
| fake-asr.md §9.4 step 2 / §9.3.4: word text and punctuation | spec_change | applied | §9.3.4 `said` bullet; §9.4 step 2 | fake_asr.py:180-189 (`heard_as` or `word`, + `punct`, stripped; empty skipped; probability 0.30 when heard differently, else the hash's 0.90-0.99). |
| fake-asr.md §9.4 step 3: the segment when nothing is heard | spec_gap | applied | §9.4 step 3 | fake_asr.py:32-33, 85-108 (also `temperature` 0.0 on every segment; a sentence ends at a word ending in `.!?…`). |
| fake-asr.md §9.5: command-level ASR faults | spec_gap | applied | §9.4 step 5 | fake_asr.py:64-81, 166-180. |
| fake-asr.md §9.4 step 1: unreadable audio | spec_gap | applied | §9.4 step 1 | fake_asr.py:156-163. |
| fake-asr.md §9.4 step 6: cancel during the timed wait | spec_gap | applied | §9.4 step 6 | fake_asr.py:30, 202-208 (`_spend`); `asr_hang` uses the sleeper only (:169). |
| nq-gate.md 1 (§16.3 against §8.9.2 and §9.4 step 7: the judge's field names) | spec_change, secondary | partly | §9.4 step 7, owner-review marker | fake_asr.py:39-43 (the ten names); nq.py:84-85, 177-202 (`judge_from_report`), 154-160 (`fake_judge`). §8.9.2 was folded by §8's editor (same mapping); §16.3's sentence: cross-section. |
| gpu-worker-host.md Voice cache: FakeTts.voices is the union of every model's cache | spec_gap | applied | §9.3.3, last bullet | gpu_worker.py:313-326, 339-346. |
| gpu-worker-host.md Fake `warmup_s` is 0.0 | spec_gap | applied | §9.3.3, first bullet | gpu_worker.py:304-307. |
| fake-tts-audio.md §9.3.3 load and prepare times not scaled | spec_gap | applied | §9.3.3, first bullet | fake_tts.py:33-34, 499, 525; fake_tts reads no time scale. |
| fake-tts-audio.md §9.3.3 `voice_unknown` fires only for a voice never prepared | superseded | no change | §9.5.3 | Superseded by gpu-worker-host's "once, as after a restart" (folded in §9.5.3): the host forgets the voice and answers `voice_unknown` before the fake runs (gpu_worker.py:518-523, 622-630). |
| fake-tts-audio.md §9.3.3 `nan` raises `bad_output` in the fake | already_in_spec | no change | §9.5.3 `nan` row | fake_tts.py:593-594; the fake runs inside the host, so "from the host" holds. |
| protocol-messages.md Commands: `fault` in real and fake mode | spec_gap, secondary | partly | §9.5.2 first paragraph | protocol.py:719-743. §9.5.2 now says a real host refuses any non-null `fault`, an empty list included; the fake parser's shape check is §8.7's (already folded there, 08.md:391). |
| protocol-messages.md Commands: text rules (fault token, NFC, control characters) | spec_gap, secondary | partly | §9.5.1 refusal bullet | protocol.py:939-958: a host refuses `{{fault:` in its `text` in both modes. NFC and control characters are §8.7.4's (folded there, 08.md:528). |
| pipeline-flow.md §0 rule 5 vs §9.5.1: fault tokens | spec_gap | applied | §9.5.1, new bullet | scheduler.py:737-797 (`manuscript_text` as typed, `spoken_text` stripped), 804-826 (`build_request` re-derives the faults at every dispatch). |
| faults.md §9.5.1 an `@at` not allowed for the fault | spec_gap | applied | §9.5.1 refusal bullet | faults.py:101-102. |
| faults.md §9.5.1 token removal removes exactly the token | spec_gap | applied | §9.5.1 removal bullet | faults.py:117-135 (`TOKEN_RE.sub("", text)`). |
| faults.md §9.5.1 a leftover `{{fault:` is malformed | spec_gap | applied | §9.5.1 grammar bullet | faults.py:133-134. |
| faults.md §9.5.2 faults come back with `at` and `value` filled in | spec_gap | applied | §9.5.2 first paragraph | faults.py:97-108, 138-152. |
| faults.md §9.5.1/§9.5.3 value validation | spec_gap | applied | §9.5.3, "Values" paragraph; §9.5.1 refusal bullet | faults.py:45-70 (kinds), 76-96 (`_check_value`). |
| gpu-worker-host.md Faults: the host parser normalises faults; a bad fault is `bad_request` | spec_gap | applied | §9.5.2, new paragraph | gpu_worker.py:137-158; nq_worker.py:131-152 inherits it. |
| routes-booth.md §6.9 fault field | spec_gap, secondary | partly | §9.5.2 last paragraph | routes/booth.py:70-90, 253, 274 (tokens `{{fault:<name>@<at>[=<value>]}}` appended to the text). §6.9's row: cross-section. |
| gpu-worker-host.md `voice_unknown` fault: "once, as after a restart" | spec_gap | applied | §9.5.3 `voice_unknown` row | gpu_worker.py:518-523, 622-630. Added that `voice_key` null is unaffected (`_voice_unknown_due` requires a voice key), so M0's preset voice never trips it. |
| worker-orphans.md 1 (a fake hang outlives a dead engine) | spec_change | applied | §9.5.3 `hang` and `asr_hang` rows | protocol.py:1442-1469 (`ORPHAN_POLL_S` 0.25, `sleep_unless_orphaned`); gpu_worker.py:286-289 and nq_worker.py:773 give the fakes that sleeper; the host's `watch_engine` thread starts the drain (exit 4). |
| worker-orphans.md 2 (a hang never restores SIGTERM) | spec_gap | applied | §9.5.3 `hang` row | gpu_worker.py:348-361 (`FakeAdapter.generate` restores the previous handler). |
| gpu-worker-faults.md §9.5.3 `hang` doesn't ignore stdin | spec_change | applied | §9.5.3 `hang` row | fake_tts.py:469-477; protocol.py:104 (`READER_COMMANDS`); test_gpu_worker_faults.py's hang test. |
| fake-tts-audio.md §9.5.3 fault details decided | spec_gap | applied | §9.5.3, "Details" paragraph | fake_tts.py:196-292, 461-477, 572-582. The fold said `fork` and `crash` use callables the host injects; through a host none is injected (gpu_worker.py:286-289 passes only the sleeper), so the fake forks the host itself (`_os_fork`: the child sleeps, then `os._exit(2)`) and `crash` SIGKILLs itself. The `clip` detail was already in the table. |
| fake-tts-faults.md §9.5.3 `cuda` at generate/load/prepare | already_in_spec | no change (wording made exact) | §9.5.3 "Details" | fake_tts.py:417-432 fires a pending fail after the loop; the Details paragraph now says so. |
| nq-worker-fake.md 7 (§9.5.3 faults on the CPU placement) | spec_gap | applied | §9.5.3, owner-review marker under the table | nq_worker.py:131-152 (CPU refuses `cuda@load`), 395-412 (`oom`, `cuda`, `load_fail` at `load`). |
| pipeline-flow.md §9.5.2 `at: load` faults | code_followup | code follow-up | §9.5.2 (unchanged) | scheduler.py:810-814 puts load faults on `tts.generate` (`place_faults(model_loaded=True)`), and the fake TTS's `generate` fires only `at: generate` faults (fake_tts.py:570, 590), so `cuda@load` and `oom@load` never fire through the engine. `build_request` also drops `at: prepare` faults (it keeps only the load and generate stages; M0 sends no `voice.prepare`). Open in followups-open.md §2. |
| fake-tts-faults.md §9.5.3 `oom`: `at` is respected | code_followup | code follow-up | §9.5.2 (unchanged) | Same follow-up as above (fake_tts.py:497-503, 570). |
| fake-tts-faults.md hang and fork | code_followup | code follow-up | §9.5.3 | `fake_tts._hang` still sets SIGTERM to `SIG_IGN` and never restores it (fake_tts.py:469-477). The host-side fix (worker-orphans 2, gpu_worker.py:348-361) covers every host, so §9.5.3 states the restored handler; the fake itself restoring it (followups-open.md §2) remains open. |
| worker-orphans.md 6 (a bare `{{fault:asr_hang}}` doesn't hang through the engine) | code_followup | code follow-up | §9.5.3 `asr_hang` row (unchanged: "for ever") | fake_tts.py:291 writes `hang_s` null for a bare token and fake_asr.py:65-66 reads `hang` as `hang_s is not None`. The sidecar needs a hang flag (or the fake ASR should treat a recorded bare `asr_hang` as for ever). Tests use `asr_hang=3600`. |
| fake-device.md §9.6.1: a malformed device.json | spec_gap | applied | §9.6.1 opening paragraph | fake_device.py:60-98 (`write_device` refuses unknown fields; `read_device` falls back per field). |
| guard.md §10.11.1 and §9.6.1: the fake ProcessScan | spec_gap | applied | §9.6.1 `foreign_procs` row and the paragraph after the table, owner-review marker | guard.py:388-482 (`_record_to_proc`, `FakeProcessScan`, `scan_for`). §10.11.1's part: cross-section. |
| evidence-trail.md §10.10.1 the fake kernel log | spec_gap, secondary | applied | §9.6.1 `kmsg` row and the paragraph after the table, owner-review marker | evidence.py:72-73, 413-457 (`ScriptedKernelLog`); the fold's target was §9.6.1 itself. §10.11.1 needs nothing more. |
| fake-device.md §9.6.2: when a fake process counts as exited; freed files deleted | spec_gap | applied | §9.6.2 | fake_device.py:132-180 (`_exited` per querying object; the file unlinked once freed). Also stated that `settle_s` is scaled (fake_device.py:165), as built; the §9.6.1 `settle_s` row says so too. |
| nq-worker-fake.md 9 (no lease section without GPU work) | spec_gap, secondary | partly | §9.6.2 (owner-review marker); §9.6.4 first bullet | nq_worker.py:330-442 (GPU placement registers budgets and writes sections; CPU none, `vram_method` `none`), 680-684, 723-732. §8.10 item 1's sentence: cross-section (§9.6.4 points to it). |
| fake-device.md §9.6.1: `windows_used_mb` null, and no compute apps | spec_gap | applied | §9.6.3 Windows `nvidia-smi.exe` row | fake_device.py:248-264 (`FakeWindowsGpu.sample` falls back to the WSL figure; `compute_apps` returns `[]`). The null fallback was already in §9.6.1. |
| gpu-readings.md 3 (version seams) | spec_gap, secondary | partly | §9.6.3, version row | fake_device.py:192-197, 266-270 (both `versions()` return `fake`, fail under `smi_fail`); evidence.py:1212-1228. §10.11.1's cells: cross-section. |
| admission.md §9.6.1 no fake RAM: `/proc/meminfo` stays real | spec_gap, secondary | partly | §9.6.3, new RAM row | admission.py:215-231; evidence-trail's §10.10.2 note made the same call. §10.11.1's sentence: cross-section. |
| engine-wiring.md 5 (§10.8.3 the idle baseline in fake mode) | spec_gap, secondary | partly | §9.6.3, new baseline row and owner-review marker | wiring.py:131-136, 667-674. §10.8.3's sentence: cross-section. The guard's scaled sample spacing (wiring.py:688) is in §9.6.5's list. |
| fake-device.md §9.6.4: replaying the ledger, crashed processes | spec_gap | applied | §9.6.4 replay paragraph | fake_device.py:362-397. |
| gpu-worker-host.md The section ledger: leased unload and evict, and teardown sections | spec_gap | applied | §9.6.4 first bullet | gpu_worker.py:72, 309-311, 456-461; nq-worker-fake 8 (the GPU NQ drain tears down in a `teardown` section). |
| fake-tts-faults.md §9.6.4: no exit line after a fatal cuda | spec_change | applied | §9.6.4 opening sentence and second bullet | fake_tts.py:438-458; nq_worker.py:370-385 does the same. |
| fake-tts-faults.md §9.6.2 / §9.6.4: ledger only with a req_id; VRAM registration | already_in_spec | no change | §9.6.2, §9.6.4 | fake_tts.py:434-447: through a host every command has a `req_id`. |
| suite-green.md 3 (test_concurrent_processes_append_whole_lines relied on timing) | already_in_spec | no change | §9.6.4 | test_fake_device.py:271-280: a test-side barrier; the ledger rules are unchanged. |
| fault-foreign-holder.md §9.11 #1 the ledger | already_in_spec | no change | §9.11 test 1, §9.6.4 | test_fault_foreign_holder.py:150-185 replays the whole ledger, which is what SPEC asks. |
| fake-device.md §9.6.5: invalid fake time values | spec_gap | applied | §9.6.5 last paragraph | fake_device.py:402-428; gpu_worker.py:692-704 and nq_worker.py:771 (`bad_environment`). The engine itself falls back to 1.0 (wiring.py:603-607, host_pool.py:438-442, worker_client.py:133-139): not written as a rule; see the code follow-ups at the end. |
| fake-device.md gpu.py's fake readings; the fake clock is the real clock | spec_change, secondary | partly | §9.6.5, clock paragraph | gpu.py:732-746 (`fake_readings` over `SystemClock`, `readings_for`). §10.11.1's `Clock` row: cross-section. |
| gpu-readings.md 2 (Clock has sleep) | spec_gap, secondary | no change | — | gpu.py:195-208. Only §10.11.1's `Clock` row changes: cross-section. §9.6.5 now says the fake engine runs on the real clock and unit tests inject controllable ones, which is consistent. |
| host-pool.md Stop it: the wait after SIGKILL | spec_gap | applied | §9.6.5 table row and "Never scaled" paragraph | host_pool.py:77, 1452-1454. |
| arbiter-core.md Timeouts: the scale covers floors, caps and default `expected_s` | spec_change | applied | §9.6.5 list, first bullet | arbiter.py:179-187, 204-260. |
| fault-hung-host.md 1 (`hang=<s>` is unscaled; the variant needs scale ≤ 0.05) | spec_gap | applied | §9.6.5 "Never scaled" paragraph; §9.11 intro | fake_tts.py:469-477; fake_asr.py:169; test_fault_hung_host.py:175-182. On resuming, the §9.11 intro was made consistent: its "at 0.05 or less" wasn't what the tests use. Every fault test runs at 0.1 (each test_fault_*.py's `SCALE`), and only test 5's `hang=2` variant at 0.05 (test_fault_hung_host.py:181); test_fault_vram_never_settles.py:28 notes that 0.05 breaks it. |
| admission.md §9.6.5 the 10 s re-check is a scaled timer | spec_gap | applied | §9.6.5 list, first bullet | arbiter.py:91-95, 204-230; host_pool.py:1836. |
| evidence-trail.md §10.10.2 fake time | spec_gap | applied | §9.6.5 list, last bullet; owner-review marker | evidence.py:1910-1946; fake_device.py:211 (the fake stream). |
| incidents-procedure.md §10.9.2 fake time | spec_gap | applied | §9.6.5 list, third bullet; owner-review marker | incidents.py:220-225, 421-442, 480-491, 1179-1182. |
| incident-notes.md §10.10.6 the 60-minute window is scaled | spec_gap | applied | §9.6.5 list, last bullet; owner-review marker | evidence.py:1943-1945. |
| incidents-settle.md §10.9.5 fake time | already_in_spec | applied (wording made exact) | §9.6.5 list, third bullet; shares the owner-review marker | incidents.py:871-873. The settle's interval and minimum are now named, since the row's old list named only the deadline. |
| incidents-settle.md §10.9.8 the backstop's 30 s jump isn't scaled | spec_change | applied | §9.6.5 table row, owner-review marker, "Never scaled" | incidents.py:2311-2312, 2390, 2411, 2445. |
| worker-client.md §8.11.2 the fake time scale for the client's own bounds | spec_gap | applied | §9.6.5 table row; owner-review marker | worker_client.py:76-79, 133-139, 377, 503, 695, 904, 966. |
| worker-client.md §8.11.2 `start_s` gets a floor in fake mode | spec_change, secondary | partly | §9.6.5, worker-client owner-review marker | worker_client.py:77, 953-959. §8.5's check table: cross-section. |
| faults.md §9.6.6 crash-point counts and added points | spec_gap | applied | §9.6.6 first and last paragraphs | faults.py:177-197; the start-up failure is __main__.py:879-884's generic handler (`startup`). |
| take-writer.md §9.6.6 `take.part_written` | spec_change | applied | §9.6.6 table and the paragraph under it | takes.py:153-195. |
| test-isolation.md `PaidCallBlocked` vs `PaidCallRefused` | spec_change | applied | §9.7.1 paid guard and socket guard bullets | paid/guard.py:18-27 (`PaidCallRefused`, `refused_in_mode`); netguard.py:19 (`NetworkBlocked(OSError)`). |
| test-isolation.md §5.5.2 the guard replaces each GUARDED constructor | spec_gap, secondary | partly | §9.7.1 paid guard bullet | The stub-module sentence (a test matter) is in §9.7.1; patching `__init__` and restoring it is §5.5.2's: cross-section. That the engine never installs the guard in fake or dev mode is a code follow-up (end of file). |
| test-isolation.md §9.7.1 the path check | spec_gap | applied | §9.7.1, the path-check paragraph | tests/helpers/roots.py:12-23, 49-54; conftest.py:241-249. As built the path check runs in the `paths` fixture, not as an autouse guard, so the bullet moved out of the autouse list. |
| test-isolation.md `own_addresses` fixture | spec_gap | applied | §9.7.1 socket guard bullet | conftest.py:205-225; netguard.py:62-67. |
| test-isolation.md Name lookups | spec_gap | applied | §9.7.1 socket guard bullet | netguard.py:16, 27-58. |
| suite-green.md 5 (`LiveEngine.start()` takes a cross-process lock per port) | spec_change | applied | §9.7.1 live-engine bullet | tests/helpers/live_engine.py:28, 39-62, 116-131; test_live_engine_ports.py. |
| worker-orphans.md 8 (a dev engine outlives a killed test process) | spec_gap | applied | §9.7.1, new bullet after the live-engine one | tests/helpers/live_engine.py:29-36, 117. |
| gpu-worker-host.md The §9.7.1 split: host basics and host faults in two test files | spec_change | applied | §9.7.1 inventory, two rows | test_gpu_worker_fake.py (22 tests) and test_gpu_worker_faults.py:146-654 (20 tests). |
| gpu-worker-faults.md test technique for engine SIGKILL and PDEATHSIG; the sibling test file | spec_gap | applied | §9.7.1 inventory, `test_gpu_worker_faults.py` row | test_gpu_worker_faults.py:1-20, 583-588. Merged with the gpu-worker-host split. |
| worker-orphans.md 4 ("promptly" has no number) | spec_gap, secondary | partly | §9.7.1 inventory, new `test_worker_orphans.py` row | test_worker_orphans.py:47, 156-233. The "within 10 s" pass rule belongs to §10.11.2 test 10: cross-section. |
| skel-repo.md conftest: dropped presets fixture, vp-test- prefix, lazy imports | already_in_spec | no change | §9.7.1, §9.8.1 | engine/tests/conftest.py; test code detail. |
| gpu-readings.md 9 (T0 ran the real WSL nvidia-smi) | already_in_spec | no change | §9.7.1 | test_gpu.py:4-7, 38-46 (autouse guard); §9.1 rule 1 already forbids it. |
| gpu-worker-host.md Testing the real-lease refusal with a stand-in real lease directory | already_in_spec | no change | §9.2, §9.11 test 9 | test_gpu_worker_fake.py:638-656 and test_fault_isolation_guards.py's `WRAP`: test method. |
| worker-client.md Test technique (stand-in host, fake section lock, who signals hosts) | already_in_spec | no change | §9.7.1 | test_worker_client.py:59, 259, 1075-1092; §3.3 and §9.1 rule 6 cover it. Owner-review flag noted; nothing in SPEC changes, so no marker. |
| auth-requests.md Inherited `test_auth.py` imported `test_api` | superseded | no change | — | test_auth_sessions.py and test_auth_requests.py cover §5.6 tests 2-5. |
| skel-engine-media-partial-notes.md PARTIAL (test_auth collection error) | superseded | no change | — | Resolved by later units; the suites pass. |
| skel-engine-media.md SPEC §9/§19 (`test_auth`) copied faithfully | superseded | no change | — | test_auth.py now holds AuthManager unit tests only (test_auth.py:34-69). |
| skel-engine-media.md Acceptance "copied tests pass" | superseded | no change | — | test_audio, test_events and test_auth pass. |
| dev-scripts.md 1 (§9.7.2 the summary line's shape) | spec_gap | applied | §9.7.2 `selfcheck.sh` paragraph | engine/selfcheck.sh:28-70 (steps `fake`, `real`, `no_torch`; the summary printf :67-69). Also stated: a worker that prints no line gets a failing line of its own (`fake_loop`, `real_imports`, :44, :62), and a step passes only on exit 0 with `result` `pass` (:45, :63). |
| dev-scripts.md 2 (§9.7.2 item 3: control's torch check) | spec_gap | applied | §9.7.2 item 3 | engine/selfcheck.sh:47-55 (`torch_absent`, host and env `control`, mode `fake`). |
| dev-scripts.md 3 (a missing environment fails, it isn't skipped) | spec_gap | applied | §9.7.2 `selfcheck.sh` paragraph | engine/selfcheck.sh:32-35. |
| dev-scripts.md 4 (selfcheck.sh's exit codes) | spec_change | applied | §9.7.2 `selfcheck.sh` paragraph | engine/selfcheck.sh:15-17 (exit 2 before anything runs), :70-72. Also stated the interpreter path (`${VOXPOP_HOME:-…}/envs/<env>/bin/python`, :9, :29) and that every worker runs with `CUDA_VISIBLE_DEVICES` empty and a throwaway `VOXPOP_GPU_LEASE_DIR` (:41, :59). |
| gpu-worker-host.md `--selfcheck` in fake mode: the checks | spec_gap | applied | §9.7.2 item 1 (the check list) | gpu_worker.py:755-815 (AST scan, `MODULE_LEVEL_ALLOWED`), 857-951 (round trip), 970-1024 (`run_selfcheck`). Merged with nq-worker-fake 10's fake checks (`cpu_placement`; the fake take in `<home>/tmp`). |
| gpu-worker-host.md `--selfcheck` in real mode: the checks | spec_gap | applied | §9.7.2 item 2 | gpu_worker.py:995-1007 (adapter's `selfcheck(host)`, a failing `backend` row when it is missing or raises), 954-968 (`env_lock`: `envcheck.run(env, "standard", <install home>)`, fails for an unstamped interpreter or one outside `envs/`). |
| gpu-worker-host.md `--selfcheck`: only pass counts; the report goes to the claimed stdout | spec_gap | applied | §9.7.2, the report paragraph | gpu_worker.py:1022, 1027-1041 (one compact JSON line on the claimed stdout; a raising self-check reports one `selfcheck` fail row; exit 0 or 5); nq_worker.py:981-1000 the same. |
| gpu-worker-host.md `--selfcheck` with `--lease-fd` or `--oom-score-adj` is refused | spec_gap, secondary | partly | §9.7.2 opening paragraph | gpu_worker.py:120-122; nq_worker.py:122-124. §8.2's `--selfcheck` row already says so (folded there, 08.md:50): no cross-section left. |
| gpu-worker-host.md The contract: TtsAdapter and what the host owns | spec_gap, secondary | partly | §9.7.2 item 2 (the adapter module's `selfcheck(host)`) | §9's part is the real-mode self-check calling the module's `selfcheck(host)` (gpu_worker.py:996-1006). The contract itself is §8.15's, already folded there (08.md:1284-1285): no cross-section left. |
| backend-chatterbox.md 5 (§9.7.2 item 2: the parity backend's `selfcheck(host)`) | spec_gap | applied | §9.7.2 item 2, owner-review marker | backends/chatterbox.py:575-589 (`compiled_arches`: `get_arch_list()`, then `_cuda_getArchFlags()`), 600-679 (`run_checks(install=False)`: `imports`, `chatterbox_version`, `perth_watermarker`, `patch_targets`, `sm_120`, `cuda_not_initialized`); gpu_worker.py:995-1017 adds `env_lock` and `no_cuda_context`. Consistent with §15.12's folded note (15.md:421-428), which keeps §14.7's standard check off `get_arch_list()`. |
| backend-chatterbox.md 3 (§15.12 T1: the self-test's module, output and checks) | spec_change, secondary | partly | §9.7.2 last sentence (a pointer) | backends/chatterbox.py:682-711. The self-test's module, output and checks are §15.12's, already folded there with its owner-review marker (15.md:405-414); §9.7.2 now says it is the parity environment's other T1 script and that `selfcheck.sh` doesn't run it (env-parity ran it by hand, done/env-parity.md:9). No marker repeated in §9. |
| nq-worker-fake.md 10 (§9.7.2 the NQ self-check) | spec_gap | applied | §9.7.2 items 1 and 2, owner-review marker | nq_worker.py:101-127 (either `--device`; `--device cuda --selfcheck` needs no lease fd), 832-926 (round trip on a fake take in `<home>/tmp`), 928-984 (`cpu_placement`, the adapter's `selfcheck(HOST, device=…)`, `env_lock`, `no_cuda_context`); backends/faster_whisper.py:597-657 (the judge's rows, written out since §16 doesn't list them); engine/selfcheck.sh:37-41. |
| env-parity.md 1 (§14.7 / §9.7.2 `no_cuda_context`: libcuda mapped with no context) | spec_change, secondary | partly | §9.7.2 item 2, owner-review marker | gpu_worker.py:1008-1017 (a torch host with `is_initialized()` false passes, the mapping noted); nq_worker.py:973-976 keeps the strict test. §14.7's `no_cuda_context` row and its "If an import maps…" bullet (14.md:328, 338): cross-section. |
| w1-nq-probe.md 1b (no T1 check decodes a real FLAC through the judge's decode path) | code_followup, secondary | code follow-up | §9.7.2 (unchanged) | Still open: nothing in envcheck.py or engine/tests calls `judge_audio` (only backends/faster_whisper.py). Fix: a T1 row in the `nq` self-check that decodes one real FLAC through `judge_audio`; §9.7.2 gains the row once it is built. |
| m0-fake-exit.md 2 (PLAN §15 "Done when": what counts as the fake part) | already_in_spec, secondary | no change | §9.10, §9.11, §9.7.2 | Checked: §9.10 (slice), §9.11 (fault tests), §9.7.2 (T1 without a CUDA context) and §17.4/§17.5's preflights are each in place; which unit ran which is a build-plan choice. Owner-review flag noted; no rule in §9 changes, so no marker. |
| tests-gpu.md §9.7.3 "not_run" | spec_gap | applied | §9.7.3 second bullet | engine/tests_gpu/conftest.py:127-135 (`pytest.skip(f"not_run: {reason}")`), 154-158 ("T2 not_run" section). |
| tests-gpu.md §9.7.3 item 4 "no other engine" | spec_change | applied | §9.7.3 item 4; the gate paragraph | tests_gpu/conftest.py:64-66 (`real_app_home`), 76-89 (`evaluate`: the lock released, then re-taken by `start_checks`), 118-124 (released at the session's end); tools/gpu_window.py:611-631 (`EngineGate`), 1568-1574 (`engine_running`). |
| tests-gpu.md §9.7.3 the guard's idle check with no baseline | spec_change | applied | §9.7.3 item 3 | tests_gpu/conftest.py:84 (`baseline=lambda: None`); tools/gpu_window.py:759-792 (`check_card`), 150 (4,096 MiB), 1576-1604 (the guard run while the start check holds the lease, purpose `gpu_window:gpu-tests:start_check`; `lease_busy`, `card_busy`). |
| tests-gpu.md Smoke tests | spec_gap | applied | §9.7.3 last bullet | engine/tests_gpu/test_smoke.py:1-10, 56-81 (`envcheck --env <name>`, standard mode, in each environment's interpreter; not installed: `not_run`); the gate's own tests are `no_gate` (:35-51). |
| window-runner.md 1 (what the go-ahead flag holds, E11) | spec_change, secondary | partly | §9.7.3 item 1 | tools/gpu_window.py:1473-1494 (`no_go_ahead`, `bad_go_ahead`, `stale_go_ahead`); the T2 gate reuses it (tests_gpu/conftest.py:77). §9.7.3 already said the flag holds the UTC date; the refusal codes are now named. §17.1's "names this window's id" and `wrong_window` (:1496-1513): cross-section. |
| window-runner.md 5 ("refuses if the preflight fails": start checks and the gate) | spec_gap, secondary | partly | §9.7.3 items 2-4 and the gate paragraph | tools/gpu_window.py:1568-1610 (`start_checks`: engine lock, lease within 60 s, guard while holding), whose docstring names §9.7.3 items 2-4. §17.1's run-level start checks and the `preflight` gate (`gate_not_passed`, :1862-1870): cross-section. |
| window-runner.md 6 (the guard before there is a baseline, D11) | spec_gap, secondary | partly | §9.7.3 item 3 | tools/gpu_window.py:752-792. The T2 gate always runs this test (no baseline is passed). §17.1's sentence: cross-section. |
| window-runner.md 14 (fake mode and the test lease) | spec_gap, secondary | partly | §9.7.3 item 2 | tools/gpu_window.py:1475-1482 (any `VOXPOP_FAKE_*`: `fake_mode`; `VOXPOP_GPU_LEASE_DIR` set at all: `test_lease_dir`); the T2 gate refuses both (tests_gpu/test_smoke.py:47-51). §17.1's wording: cross-section. |
| w1-nq-probe.md 2 (same-day limit: GPU steps only on the window's UTC day) | spec_gap, secondary | partly | §9.7.3 item 1 (a pointer to §17.1) | tools/gpu_window.py:1496-1513 (`check_steps_day`), 19-30 (D10). The rule is §17.1's, with its owner-review marker there; §9.7.3 now says the window tool reads the same flag and that §17.1 says which steps may run on a later day. The flag itself must still be that day's date (`stale_go_ahead`), so §9.7.3's "*Decided here:*" holds. The §17.1 fold: cross-section. |
| w1-preflight-baseline.md 5 (D10's UTC day against later test commands) | spec_gap, secondary | partly | §9.7.3 item 1 (the same pointer) | tools/gpu_window.py:18-29, 1485-1491. Continuation windows (`<YYYYMMDD>-w<n>b`, `last-w<n>`) and `later_ok` steps are §17.1's: cross-section, with its owner-review marker. |
| w1-parity-smoke.md 6 (the T2 smoke test's command reports `not_run`) | code_followup | code follow-up | §9.7.3 (states the intent: the real app home, `VOXPOP_HOME` or the default) | Still open: tests_gpu/conftest.py:64-66 returns `Path(VOXPOP_HOME or "~/.local/share/voxpop")` with no `.expanduser()` (config.py:70), so without `VOXPOP_HOME` the smoke tests are `not_run` and the engine lock is looked for under a literal `~`. Fix: `.expanduser()` in `real_app_home()`. |
| gpu-readings.md 10 (fixtures written, not recorded) | code_followup, secondary | code follow-up | — | Still open: engine/tests/fixtures/gpu/*.json say "not a recording" in `source` (M0-PLAN.md:675 asked for recordings). Fix: add real `nvidia-smi` recordings as fixture cases from a GPU window (T2). No spec text changes. |
| dev-scripts.md 6 (§9.8.3 procs.py) | spec_gap | applied | §9.8.3 second bullet | engine/tests/helpers/procs.py:69-90 (`find`: skips `os.getpid()` and states `Z`/`X`), 91-102 (`kill_fake`), 105-118 (`assert_none_left(grace_s=2.0)`, then `kill_fake`, then fail). |
| worker-orphans.md 5 (§9.8.3's leftover rule not enforced suite-wide) | spec_gap | applied | §9.8.3, new fourth bullet | engine/tests/conftest.py:52-64 (`LEFTOVER_GRACE_S` 5.0, `make_root` wrapped), 81-114 (`leftover_processes`: `--home` inside a root, or `VOXPOP_OWNER_HOME` inside one for a process with no `--home`), 117-155 (per test, 5 s, then the fake ones SIGKILLed; a test that already failed only gets the clean-up), 158-167 (session end, 2 s, exit status 1), 170-174 (the "leftover test processes" section). |
| launcher-selftest.md Check 14 (wsl-procs.sh in list mode, retried for 10 s) | spec_gap, secondary | partly | §9.8.3 first bullet | launcher/VoxPop.cs:5384-5412 (`CheckLeftovers`: list mode only, up to 10 tries 1 s apart, passes on exit 0 with no output). §4.12 row 14 already says so (folded there, 04.md:667): no cross-section left. |
| e2e-harness.md the lease and models dirs in the root; the library under %TEMP% | spec_change | applied | §9.8.1 table (e2e row) and the library bullet | ui/e2e/harness.ts:192-206 (`/tmp/vp-e2e-<id>/{home,lease,models}`; `mkdtemp(<tmpdir>/vp-e2e-<id>-)` for `library/`), 395-398 (both removal guards: `/tmp/vp-e2e-<8 hex>`, `vp-e2e-<8 hex>-<6 alphanumerics>` under the temp folder). The old "(§20)" pointed at nothing in §20 and was dropped. |
| e2e-harness.md `wsl-procs.sh` | already_in_spec | applied (wording made exact) | §9.8.3 first bullet | ui/e2e/wsl-procs.sh:13-33 (`/proc` only; `--home=<home>` too; zombies and its own pid skipped; one line per match). |
| skel-ui-e2e-mock.md 5 (wsl-procs.sh lacks the `VOXPOP_OWNER_HOME` match) | superseded | no change | §9.8.3 | Done by e2e-harness: ui/e2e/wsl-procs.sh:25. |
| m0-fake-exit.md 4 (ports: the self-test and the e2e suite share 8694) | already_in_spec, secondary | no change | §9.8.2 | launcher/VoxPop.cs:221; ui/e2e/harness.ts:31-37. §9.8.2 already says the e2e suites never run while the self-test runs. |
| fault-foreign-holder.md Flake: `Sampler.scan` IndexError | code_followup | code follow-up | §9.8.3 (unchanged) | Still open: engine/tests/test_host_pool.py:144 (`args[args.index("--home") + 1]`, and :147 for `--host`) with no bounds check, so a half-exec'd process whose argv ends in `--home` raises. Fix: check `index + 1 < len(args)` (followups-open.md:57). |
| lease-files.md C10 "no test": how far the guard reaches | code_followup, secondary | code follow-up | §9.2 (states what is built: fake hosts and the lease-handling test modules arm it) | Still open: neither engine/tests/conftest.py nor the engine (`__main__.py`, `app.py`, `wiring.py`) arms `lease.forbid_real_lease_dir()`. Fix: conftest arms it for every test, and the engine arms it first thing in fake mode; §9.2's bullet and §11.3 then say so. |
| (no erratum: consistency) launcher roots' names | extra | applied | §9.8.1 table | §9.8.1 said `/tmp/vp-launcher-selftest-<8 hex>/` and `/tmp/vp-fake-<8 hex>/`; the launcher makes `/tmp/vp-selftest-<8 hex>/` and `/tmp/vp-launcher-fake-<8 hex>/` (launcher/VoxPop.cs:1123-1150, 4103, 5217), as §4.8 and §4.12 already say (launcher-start erratum, folded-s4.md:76). §9.9.3 fixed the same way. |
| (no erratum: consistency) pytest roots' names | extra | applied | §9.8.1 table, pytest row | tests/helpers/roots.py:26-30 (`vp-<purpose>-<8 hex>`); a live engine given no root makes `vp-live-` (tests/helpers/live_engine.py:83). Needed because §9.8.3 now says conftest records every root `make_root` makes. |
| e2e-harness.md `engine.device(patch)` merges patches | spec_gap | applied | §9.9.1 second bullet | ui/e2e/harness.ts:295-306 (fields merge over the last write; staged under the Windows root, then `cp` and `mv` inside WSL). |
| e2e-harness.md §9.9.1 / API: routes, nonces, launcher header and admin status | already_in_spec | no change | §9.9.1 (`engine.api()`), §6.4, §6.6 | ui/e2e/auth.e2e.ts and harness.ts:330-345 follow §6.4's `/api/v1/` routes, `X-VP-Launcher` (§5.3.4) and §6.6's `AdminStatus`. |
| e2e-harness.md `Rooms`, not `Screens`; no "Live link" element | already_in_spec | no change | §9.9.2, §18.6.1 | §18.6.1 names the tablist "Rooms"; how the suite waits (`ui_clients === 1`) is harness detail. |
| e2e-harness.md §9.9.1 e2e ports | already_in_spec | no change | §9.9.1 Variables bullet | ui/e2e/harness.ts:31-37: default 8694, else only 8691–8693, as §9.9.1 says. |
| skel-ui-e2e-mock.md 1 (harness copy rename-only; §9.9.1 features missing) | superseded | no change | §9.9.1 | Done by e2e-harness (docs/build/done/e2e-harness.md): ui/e2e/harness.ts:116-126, 192-226, 296-321 match §9.9.1. |
| skel-ui-e2e-mock.md 2 (harness.ts header cited SPEC §19) | already_in_spec | no change | §9.9.1 | ui/e2e/harness.ts:2 now cites §9.9; a code comment. |
| skel-ui-e2e-mock.md 6 (shoot.ts spawns mock/server.ts, which wasn't copied) | superseded | no change | §9.13 | ui/mock/server.ts exists (unit ui-mock); package.json:16-18. The mock's row is now in §9.13 (ui-mock 1). |
| e2e-slice-status.md 8 (§9.9.2 status suite: holder shown while a line waits; pid in the popover) | spec_change | applied | §9.9.2 `status.e2e.ts` row | ui/e2e/status.e2e.ts:86-127 (the line performed during the hold; chip text "Waiting for the GPU: otherapp is using it", `data-chip-reason` `lease`; popover `otherapp` and `pid <n>`; then the take, an idle chip and a ledger with at most one open section). |
| e2e-slice-status.md 9 (untracked-files check filters source extensions) | code_followup, secondary | code follow-up | — | Still open: ui/e2e/slice.e2e.ts:148 and status.e2e.ts:81 drop `.ts`, `.tsx`, `.py`, `.json`, `.sh`, `.md` and `.tsbuildinfo` from the comparison, while auth.e2e.ts compares exactly as §2.6 says; a runtime `.json` written into the repo would be missed. Fix: compare exactly (allowing only `.tsbuildinfo` if needed). §2.6 and §9 stay. |
| (no erratum: consistency) §9.9.3 the self-test's root and token | extra | applied | §9.9.3 | Root `/tmp/vp-selftest-<8 hex>/` (as §9.8.1, above); "this launch's health token" became `launch_token`, as §4.12 checks 4 and 5 and §5.3.2 now say (the auth-sessions and launcher-start folds, folded-s4.md:67-72). |
| slice-t0.md Run 2, test-side fixes (step 2's events) | spec_change | applied | §9.10 steps 1 and 2 | engine/tests/scenarios/test_slice.py:120-142 (resume with `{}`; `work_item` states from `queued` to `done`; at least two `take` events, the first after the first `work_item`; one enter/exit pair under the item's request id; replay clean); ui/e2e/slice.e2e.ts:182-196 (the `generate` item; first `queued` or `waiting`, `dispatched`, last `done`). The load's pair is under `arb:load:<n>` (arbiter.py:1659-1666). Reconciled with engine-wiring 1 (next row). |
| engine-wiring.md 1 (no "lease acquired" event: `work_item.progress` carries it) | spec_gap, secondary | partly | §9.10 step 2, owner-review marker | wiring.py:447-480 (`lease_event`: `acquired` gives `work_item.progress` with `wait` null and `progress` 0.0 for an interactive item's own command). §7.3 already says this and that it is §9.10 step 2's "lease acquired" (folded there, 07.md:109-116), so §9.10 now names the event while stating, as built, that both slice forms check the acquisition through the ledger (neither reads `work_item.progress`). No cross-section left. |
| e2e-slice-status.md 5 (§9.10 step 4 in the e2e: STREAMINFO, not the sidecar key) | spec_gap | applied | §9.10 step 4 | ui/e2e/slice.e2e.ts:86-92, 213-217. The fold's "the audio-key check is T0's" isn't so as built: test_slice.py:150-160 decodes the FLAC (rate, length) but never computes the key. Both forms prove the key through the fake ASR, which finds the sidecar only by it (fake_asr.py:156-163), so step 6's `pass` proves it; step 4 says that instead. Also: `frames` became `duration_s` (only that is compared) and the FLAC is the only one under `<home>/work/takes/`. |
| e2e-slice-status.md 6 (§9.10 step 6 in the e2e: the take's `nq` object) | spec_gap | applied | §9.10 step 6 | ui/e2e/slice.e2e.ts:226-228; test_slice.py:167-175 reads `nq_checks` joined with `judges` (`asr` `fake`). |
| e2e-slice-status.md 7 (§9.10 step 9 in the e2e: lease probed before stop) | spec_gap | applied | §9.10 step 9 | ui/e2e/slice.e2e.ts:142-146 (`stdin_eof`, graceful, no leftovers), 272-277 (the probe while idle, `flock -n -x`, or no file); test_slice.py:196-208 (SIGTERM, `VP_EXIT` last, the probe after the exit). |
| e2e-slice-status.md 1a (the page wasn't assembled: App, TopBar) | already_in_spec, secondary | no change | §9.10, §18.6.6 | ui/src/App.tsx mounts the Booth preview; §18.6.6 and §18.8 already place them. |
| e2e-slice-status.md 4 (§9.10 step 2 state words) | already_in_spec, secondary | applied (wording made exact) | §9.10 step 2 | The step now names `work_item` states (§12.6.2's words) and the e2e's `generate` item, as built. |
| slice-t0.md Run 1 (nothing wires the flow into the live engine) | superseded | no change | §9.10 | Wired by engine-wiring (wiring.py:702-726); test_slice.py runs without xfail. |
| engine-wiring.md 17 (test_slice.py's step changes) | superseded | no change | §9.10 | Applied by slice-t0's Run 2 (rows above); each matches SPEC except the device, now folded. |
| dev-scripts.md 7 (§9.11 lease_holder) | spec_gap | applied | §9.11, the `lease_holder` paragraph | engine/tests/helpers/lease_holder.py:26-90 (`<dir>/nvidia0.lock`, `O_NOFOLLOW`; `LOCK_EX\|LOCK_NB` with `stop.wait(0.05)`; note `app`/`host` `otherapp`, purpose "otherapp work"; ledger host `otherapp`, req id `hold-<n>`; `emit()` lines `{"ev", "pid", …}`; SIGTERM/SIGINT set the stop event, release, exit 0; the real lease directory: exit 1; defaults 1.0, 0.2, 1). |
| fault-foreign-holder.md §9.11 #1 Tier 2 forced on, with both hosts resident | spec_change | applied | §9.11 test 1 | engine/tests/scenarios/test_fault_foreign_holder.py:1-12, 74-178 (Rig over the real arbiter and host pool; 8 TTS, an NQ load and an NQ transcription; `lane.state == waiting_lease`, `lease_status()` and the `lease` events name the helper; the ledger replayed whole, helper included, VoxPop's sections inside its holds); host_pool.py:750-758 (`enable_tier2` refuses). |
| fault-foreign-holder.md §9.11 #1 cancelling a line whose command is waiting | spec_gap | applied | §9.11 test 1 | test_fault_foreign_holder.py:113-127, 185-194 (the NQ host already resident; `cancelled` at `lease_wait` within 1.1 s; waiter note gone; never `acquired`); arbiter.py:1601-1606 (a switch shows `switching`). |
| fault-cuda-incident.md 1 (§9.11 #2: the NQ worker in GPU placement, and the other GPU processes) | spec_change | applied | §9.11 test 2 | test_fault_cuda_incident.py:1-10, 140-147 (CPU placement; `host_reaped` is exactly `chatterbox`, returncode 2, signal None). |
| fault-cuda-incident.md 2 ("two more `{{fault:cuda}}` lines within the window trip the breaker") | spec_change | applied | §9.11 test 2 | test_fault_cuda_incident.py:174-207 (A quarantined by incident 2, B3 spared; D is incident 3, B1 with `burst` 3; lane `paused`, reason `breaker`; `gpu_paused` notice). The set-up now also says the studio is attended (§10.9.4), as the test arranges (:84-90), because otherwise B2 trips at incident 2 (the erratum's item 3, not folded here). |
| fault-hung-host.md 2 (the lane is hung, not paused; the notice's payload) | spec_change | applied | §9.11 test 5 | host_pool.py:274-290 (`hung_notice`: level `error`, `alert_key` `host_hung:<host>:<YYYYMMDD-HHMMSSZ>`); test_fault_hung_host.py:142-147 (`arbiter.lane.state == "hung"`, the notice). "Keep waiting" is called on the pool (the route's body, routes/gpu.py:160-161), as the erratum says, so "(§10, through §6)" became that. §18.8.5's `keep_waiting` row already says "the hung lane" (18.md:767): no cross-section left. |
| fault-hung-host.md 4 ("its log shows no handled signal but SIGUSR1": how it is checked) | spec_change | applied | §9.11 test 5 | test_fault_hung_host.py:166-169; tests/test_host_pool.py:90-119 (`SignalSpy` over `os.kill`, `os.killpg`, `signal.pidfd_send_signal`). |
| fault-engine-killed.md E3 (adoption, not quarantine) | spec_change | applied | §9.11 test 6 | test_fault_engine_killed.py:160-200; takes.py:153-195; recovery.py:157-180 (`adopted = 'crash'`). "Nothing in `work/_quarantine/`" follows from the test's FLAC count over all of `<home>/work/` (`flacs`, :78-79) equalling the row count. |
| fault-engine-killed.md E4 (A's take is circled by NQ, not through §6) | spec_change | applied | §9.11 test 6 set-up | scheduler.py:897-920 (`_circle_best`); test_fault_engine_killed.py:107-113. Cited §16.5's best-take rule and §12.7 (items 4 and 5 in M0). |
| fault-engine-killed.md hosts' logs can't end with the drain line | spec_change | applied | §9.11 test 6 | test_fault_engine_killed.py:125-145 (`HostWatch`; code -9; every pid gone within 30 s; `assert_none_left(clean_up=False)`). |
| fault-engine-killed.md the queue's pause reason after a restart | spec_gap, secondary | partly | §9.11 test 6 | test_fault_engine_killed.py:167-169 (`work.paused_reason`: `restart` at `take.committed`, else `restart_recovery`). §13.5.2 step 7 already says so (folded there, 13.md:260): no cross-section left. |
| fault-fork-cpu-isolation.md §9.11 #7 `fork=3` | spec_change | applied | §9.11 test 7 | test_fault_forked_child.py:31 (`FORK_S = 90`), 58-70 (session walk), 178-186 (the clean-up SIGKILL of the test's own child). Also made exact: the order is read from the incident note's steps (`host_reaped` before `settle`, :196-201), not the engine log. |
| nq-worker-fake.md 2 (when `--device cuda` without `--lease-fd` is refused) | spec_gap, secondary | partly | §9.11 test 8, owner-review marker | protocol.py:2525-2531 (`cpu_lease_fd` before `cuda_visible`); test_fault_cpu_nq_no_cuda.py:130-156 (exit 1, the flag or variable named, no `ready`). §8.2's row and §8.11.3's code 1 row already say the rest (folded there, 08.md:46, 949): no cross-section left. |
| worker-orphans.md 7 (poison-pill request ids) | already_in_spec | no change | §9.11 test 4 | scheduler.py:87-89 (`<id>:<dispatch_n>`); test_fault_poison_pill.py:98-102 expects `[<p>:1, <p>:2]`. |
| fault-vram-poison.md §9.11 #4 / §10.11.2 #4 (request ids of the two dispatches) | superseded | no change | §9.11 test 4 | Withdrawn by worker-orphans 7: SPEC's `<item>:1` and `<item>:2` stands. |
| worker-orphans.md 9 (where SPEC deliberately keeps a worker alive) | already_in_spec, secondary | no change | §9.1 rule 6, §9.11 tests 5 and 7 | The tests end their own fakes (test 7's row now says how); conftest's leftover check (§9.8.3) catches anything left. |
| fault-vram-poison.md §9.11 #3 "settle: false" alone does not wedge on the fake | code_followup, secondary | code follow-up | §9.11 test 3 (unchanged) | Still open: wiring.py:699 runs the settle's guard with `voxpop_mb=0`, so the reaped host's leaked memory reads as foreign, and incidents.py:836-837, 918 end a `shared` verdict as `settled` with `vram_unexplained`; test_fault_vram_never_settles.py:77-82 works round it with a 6000 MiB fake baseline. Fix: discount the reaped host's `host_mb` in that guard run, or don't let a `shared` verdict whose only app is `unknown` explain the memory (§10.9.5 step 4, §10.9.6). Owner to review; §9.11 test 3 then needs no special baseline. |
| fault-vram-poison.md §9.11 #3 "an engine restarted on the same root" | already_in_spec | no change | §9.11 test 3 | test_fault_vram_never_settles.py:159-162 (a second `wiring.build` on the same root, `settle: true`; lane `paused`, `wedged_previous_run`). |
| skel-repo.md §2.4: .gitignore keeps the fixture databases | spec_change, secondary | partly | §9.12 first row | .gitignore:15, 21 (`*.db`, then `!engine/tests/fixtures/db/*.db`); `engine/tests/fixtures/db/m0-exit.db` and `.json` are tracked. §2.4's `.gitignore` list (02.md:122-124): cross-section. |
| dev-scripts.md 5 (§9.13 dev-engine.sh) | spec_gap | applied | §9.13 `engine/dev-engine.sh` row | engine/dev-engine.sh:9-29 (`find -user … -name 'vp-dev-*' -mmin +1440 -type d`, the `vp-dev-<8 hex>` case guard; `lease/` chmod 700; `echo "dev root: $ROOT"`; `exec py.sh … "$@"`). A later `--port` wins because the engine's `--port` is an argparse store (`__main__.py:143`). |
| ui-mock.md 1 (§9.13 the mock's routes) | spec_gap | applied | §9.13, new `ui/mock/server.ts` row | ui/mock/server.ts:384-532 (health, `__mock/expire`, session, state, settings, engines, booth, segments, takes and audio, queue, work items, GPU, guard, host decisions, incidents, events and topics), 559-575 (`ui/dist` for non-`/api` paths; errors `{error, message}`), 741-759 (`--port`, `VP_MOCK_READY`); package.json:17. |
| ui-mock.md 3 (`--auth` sign-in: any nonce, cookie `vp_mock_session`) | spec_gap | applied | §9.13 mock row | ui/mock/server.ts:43, 399-407 (empty or missing nonce: 401 `unauthorized`), 408-409 (no cookie under `--auth`: 401). §18.11.3 step 5 already points here (18.md:1086-1088). |
| ui-mock.md 4 (the mock's `--selfcheck`) | spec_gap | applied | §9.13 mock row | ui/mock/server.ts:600-738 (port 0; each route; an `--auth` instance: sign-in, state, expiry, 401 after), 733-737 (the two report lines and exit codes). |
| ui-mock.md 7 (take audio as `audio/wav` in the mock) | spec_gap | applied | §9.13 mock row | ui/mock/server.ts:441-455 (WAV with `Accept-Ranges`, 206 and 416); the engine's route stays `audio/flac` (§6.10). |
| ui-mock.md 2 (§18.11.3 step 5: the mock's expiry route) | spec_gap, secondary | partly | §9.13 mock row | ui/mock/server.ts:393-398. §18.11.3 step 5 already names the route as built (folded there, 18.md:1089-1091): no cross-section left. |
| ui-mock.md 6 (`#fail` token; a cancelled line's segment state) | code_followup, secondary | code follow-up | §9.13 mock row (`#fail` only) | Still open: ui/mock/server.ts:189-192 and 470-478 set a cancelled line's segment `failed` with `last_error.code` `cancelled`, while the engine leaves it `pending` with `last_error` null (§12.6.1; states.py:61-64, views.py:323-325). Fix: the mock follows §12.6.1. The mock row states only `#fail` → `fake_fault` (server.ts:193-196). |
| ui-mock.md 5 (shoot.ts auth mock on 8697) | superseded, secondary | no change | §9.8.2 | Fixed by ui-shooter: shoot.ts restarts the one mock on 8696 with `--auth` (shoot.ts:24, 92-94, 389-391); §9.8.2's ports hold. |
| skel-ui-e2e-mock.md 4 (shoot.ts auth mock on 8697) | superseded, secondary | no change | §9.8.2 | As above. |
| skel-ui-e2e-mock.md 3 (mock/audio.ts `QcFlag`/`QcReport` declared locally) | code_followup, secondary | code follow-up | — | Still open: ui/mock/audio.ts:7-16 and `qc()` (:175) are LyreBird leftovers nothing calls. Fix: delete them. No spec change. |
| skel-ui-build.md (mock, shots and e2e scripts without their folders) | superseded, secondary | no change | §9.13 | ui/mock/ and ui/e2e/ exist; package.json:16-18. tsconfig.e2e.json:22 still includes `tests/setup.ts`, a harmless leftover. |
| evidence-trail.md §10.10.5 fake mode versions are `fake` | already_in_spec | no change | §9.6.3 version row | evidence.py:1212-1228; §9.6.3 says the fixed string `fake`. |

## Code follow-ups (§9 states the intended contract; the code or a test is to change)

1. **The real lease root from `$HOME`** (lease-files; config-roots): `config.real_roots` builds the
   real lease from `$HOME` (config.py:92-108), while the real-mode `LeaseClient` accepts only
   `lease.real_lease_dir()`, the password database's (lease.py:138-142, 918-922), so a `$HOME`
   unlike `pw_dir` fails start-up. Take the real lease root from the password database.
2. **`at: load` (and `at: prepare`) token faults never fire through the engine** (pipeline-flow;
   fake-tts-faults `oom`): `build_request` puts load faults on `tts.generate`
   (scheduler.py:810-814) and drops prepare faults, while the fake TTS's `generate` fires only
   `at: generate` faults (fake_tts.py:570, 590). followups-open.md §2.
3. **`fake_tts._hang` never restores SIGTERM itself** (fake-tts-faults): the host restores it
   (gpu_worker.py:348-361), which §9.5.3 states; the fake's own restore is still open.
4. **A bare `{{fault:asr_hang}}` doesn't hang through the engine** (worker-orphans 6): the sidecar
   records `hang_s` null and fake_asr.py:65-66 reads that as no hang. Add a hang flag, or treat a
   recorded bare `asr_hang` as for ever (§9.5.3).
5. **An invalid fake time value in the engine** (fake-device, §9.6.5): fake hosts refuse it
   (`bad_environment`), but the engine and the worker client fall back to 1.0 (wiring.py:603-607,
   host_pool.py:438-442, worker_client.py:133-139). Possibly refuse there too; §9.6.5 states only
   the host's refusal.
6. **The engine never installs the paid guard in fake or dev mode** (test-isolation;
   followups-open.md:47), though §5.5.2 says it is installed before the first request.
7. **No T1 check decodes a real FLAC through the judge's decode path** (w1-nq-probe 1b): add an
   `nq` self-check row that runs `judge_audio` on one real FLAC; §9.7.2 gains the row then.
8. **`tests_gpu/conftest.py`'s `real_app_home()` lacks `.expanduser()`** (w1-parity-smoke 6), so
   without `VOXPOP_HOME` the T2 smoke tests are `not_run`. Owner to review.
9. **The `nvidia-smi` fixtures are written, not recorded** (gpu-readings 10): add real recordings
   from a GPU window (T2).
10. **`Sampler.scan` can raise `IndexError`** on an argv ending in `--home`
    (tests/test_host_pool.py:144, 147; fault-foreign-holder). Check the index.
11. **The C10 guard isn't armed suite-wide or by the engine** (lease-files): conftest should arm
    `lease.forbid_real_lease_dir()` for every test, and the engine first thing in fake mode; then
    §9.2 and §11.3 say so.
12. **The slice and status e2e suites filter source extensions from the untracked-files check**
    (e2e-slice-status 9; slice.e2e.ts:148, status.e2e.ts:81): compare exactly, as §2.6 and
    auth.e2e.ts do.
13. **A leaked context doesn't wedge on the fake** (fault-vram-poison §9.11 #3): the settle's guard
    runs with `voxpop_mb=0` (wiring.py:699) and a `shared` verdict ends `settled` with
    `vram_unexplained` (incidents.py:836-837, 918); test 3 works round it with a 6000 MiB fake
    baseline. Discount the reaped host's memory, or don't let an `unknown`-only `shared` verdict
    explain it. Owner to review.
14. **The mock marks a cancelled line `failed`** (ui-mock 6; ui/mock/server.ts:189-192, 470-478);
    §12.6.1 leaves it `pending` with `last_error` null, as the engine does.
15. **Dead LyreBird `qc()` and its local types in ui/mock/audio.ts** (skel-ui-e2e-mock 3): delete.

Observed while folding, no erratum (not changed): §9.8.3 says "A failing pytest keeps its root and
prints the path". The `vp_root` fixture keeps the root of a failed test but prints nothing
(engine/tests/conftest.py:229-237). Either print it or drop "and prints the path".

## Cross-section parts (not edited here)

Still missing in their sections' files:
- **§14.7** (14.md:328, 338), env-parity 1: in a torch environment, `torch.cuda.is_initialized()`
  false with a mapped `libcuda.so` or an open `/dev/dxg` is a note, not a failure; the strict test
  stays for environments without torch loaded (`envcheck.check_no_cuda_context`,
  envcheck.py:293-323). §9.7.2 now says the same for the hosts' self-check. Owner to review.
- **§17.1** (17.md:14-15, 31-32), window-runner 1, 5, 6 and 14, w1-nq-probe 2 and
  w1-preflight-baseline 5: the go-ahead flag holds today's UTC date (`no_go_ahead`,
  `bad_go_ahead`, `stale_go_ahead`), and the window id's date must equal it (`wrong_window`)
  except for CPU-only `later_ok` steps under the recorded go-ahead; `fake_mode` and
  `test_lease_dir`; the start checks (engine lock for the whole run, the lease within 60 s with
  purpose `gpu_window:<window id>:start_check`, the guard while holding it) and the `preflight`
  gate (`gate_not_passed`); D11's no-baseline idle test; continuation windows `<YYYYMMDD>-w<n>b`
  (then `c`, …) with their own preflight, and `last-w<n>`. Owner to review (D10).
- **§2.4** (02.md:122-124), skel-repo: the `.gitignore` list gains `!engine/tests/fixtures/db/*.db`
  after `*.db`. §9.12 now says the fixture databases are kept that way.

Already stated in their sections (checked in the section files, so nothing is left to do there):
§4.3 (`~` from `$HOME`, else the password database), §4.12 rows 4, 5 and 14, §5.5.2 (`__init__`
patched and restored), §6.9 (`fault` → tokens), §7.3 (`work_item.progress` as the lease's
acquisition), §8.2 and §8.11.3 (`--selfcheck` refusals; the start-up reasons), §8.5 (the fake start
floor), §8.9.1 and §8.10 (the host writes the WAV; no section without GPU work), §8.15 (the
adapter contract), §10.2.1 (the fake refusal), §10.8.3 (the fake baseline), §10.11.1 (the fake
`ProcessScan`, the `Clock`, `versions()`, `/proc/meminfo`), §10.11.2 test 10 (10 s), §12.5.2
(`device`), §13.5.2 step 7 (the pause reason), §15.12 (the self-test and the backend rows), §16.3
(the judge mapping), §18.8.5 (the hung lane) and §18.11.3 step 5 (the mock's expiry route).

## Check (independent, 2026-12-23)

Status: DONE. All 190 rows checked (108 applied, 3 of them the extra rows; 32 partly; 36 no
change; 14 code follow-up). For every applied or partly applied row the as-built contract was
re-derived from its erratum and the code, then the new text in spec-work/09.md was read against it;
every no-change and code follow-up call was re-checked in the code. 16 corrections were made in
09.md (below); the rest of the fold is true to the code, complete and consistent. Two code
follow-ups were corrected or extended and two added; nothing the fold did was rejected.

### What was verified

- **§9.2:** `config.default_paths` (config.py:92-285: `_inside(realpath)` for the home, model
  cache and lease, the lock file's inode, the Music-folder regex on the normalised path, the
  `<app home>/tmp/fake-gpu-lease` and `<app home>/models` fallbacks, codes `startup` and
  `library`, passed through at __main__.py:420-424 and 859-884); `lease.is_real_lease_dir` and
  the real-mode `LeaseClient` refusal (lease.py:138-200, 908-922); the C10 audit hook and who
  arms it (lease.py:203-280; gpu_worker.py:1055-1056, nq_worker.py:1009-1010; the 12 test
  modules); §9.11 test 9 against test_fault_isolation_guards.py.
- **§9.3:** fake_tts.py throughout (voice band, tokeniser, pauses and pace, seed material and draw
  order, every fault's choices, `wav_bytes`, the sidecar and its canonical JSON), the host side in
  gpu_worker.py:137-158, 222-262 (`float_wav_bytes`, `publish_file`), 265-366 (`FakeAdapter`:
  `warmup_s` 0.0, the voice owners, the SIGTERM restore), 486-657 (`voice_unknown`, `teardown`);
  takes.py:91-98, 319; envs.py:229.
- **§9.4:** fake_asr.py:29-208 (unreadable audio, word text and probabilities, segments and the
  empty one, fault order and merging, 20 ms cancel steps); the judge in nq.py:70-202.
- **§9.5:** faults.py (grammar, leftover marker, `@at` and value rules, defaults, placement,
  crash points); protocol.py:719-743, 939-958; booth.py:70-90; scheduler.py:737-826, 870-887;
  nq_worker.py:131-152, 330-420; protocol.py:1417-1485 (the orphan-aware sleep and engine watch).
- **§9.6:** fake_device.py throughout; guard.py:388-482; evidence.py:292-301, 413-457, 1205-1225,
  1910-1946; wiring.py:131-136, 595-726; arbiter.py:175-260; host_pool.py:77, 129-137, 438-495,
  1151, 1452-1454, 1491, 1595; incidents.py:220-225, 421-491, 842-918, 2311-2445;
  worker_client.py:70-139, 377, 503, 695, 895-966; takes.py:153-225; recovery.py:157-188.
- **§9.7:** engine/tests/conftest.py, helpers (roots, procs, live_engine, lease_holder), the two
  host test files' names and headers, test_worker_orphans.py; gpu_worker.py:740-1041 and
  nq_worker.py:820-1000 (both self-checks); backends/chatterbox.py:560-711,
  backends/faster_whisper.py:597-657; engine/selfcheck.sh; engine/tests_gpu/conftest.py and
  test_smoke.py; tools/gpu_window.py:139-150, 398-410, 600-792, 1465-1610.
- **§9.8-§9.10:** ui/e2e/harness.ts, wsl-procs.sh, slice.e2e.ts, status.e2e.ts, auth.e2e.ts;
  launcher/VoxPop.cs:1121-1160, 5384-5413; test_slice.py; 04.md's §4.5 steps 8 and 14 and §4.12
  checks 4, 5 and 14.
- **§9.11:** the nine scenario files (each `SCALE`, set-up and assertion) and
  test_arbiter_hosts.py's rig; host_pool.py:274-290 (`hung_notice`); wiring.py:447-490
  (`lease_event`).
- **§9.12-§9.13:** .gitignore:15, 21 and the tracked fixtures; tools/make_fixture_db.py;
  engine/dev-engine.sh, py.sh; ui/mock/server.ts (routes, `#fail`, WAV audio, `--auth`, the
  expiry route, `--selfcheck`, `VP_MOCK_READY`); package.json.
- **Cross-file consistency:** 07.md §7.3 and §7.7, 08.md §8.2, §8.7 and §8.7.4, 12.md §12.5.2,
  13.md §13.3.2, §13.4.5 and §13.5.2, 15.md §15.12 and 04.md agree with the new §9 text, except
  the cross-section items reported below.
- **Rows with no erratum:** the three extra rows hold. The fold also changed one bullet with no
  row of its own: §9.5.1's "a fake take records the faults it was made with" now says `qc_json`'s
  `fault`, not `params_resolved.fault`. That is true to the code (takes.py:321-332 sets
  `qc["fault"]`, scheduler.py:878-887 derives it from the stored text) and matches §12.5.2 ("never
  … a fault" in `params`) and §13.3.2/§13.4.5; kept, with its cites made exact (correction 3).

### Corrections made in 09.md

1. **§9.3.3, first bullet:** "which scales only §10's timers and the fake `limits` (§9.6.5)"
   contradicted §9.6.5, which also scales the worker client's bounds and the fake device's
   `settle_s`. Now "which scales only the timers §9.6.5 lists".
2. **§9.3.2, Pauses:** the tail is 0.35 s "whatever follows it": the last word gets `TAIL_S`, not
   its gap's pause (fake_tts.py:101-102), so a final `.` doesn't make it 0.55 s.
3. **§9.5.1, the `qc_json` bullet:** cites §13.3.2 and §13.4.5, where `qc_json`'s `fault` key is
   defined, instead of §13.3.
4. **§9.6.1:** "Tests write it atomically (`.part` and rename)" became "a temporary file in the
   same folder, then a rename": the e2e harness writes `device.json.tmp` and `mv`s it
   (harness.ts:296-306), `fake_device.write_device` uses `.part`.
5. **§9.6.3, the baseline marker:** the fake baseline also carries `measured_at`, the time the
   engine builds its GPU side (wiring.py:131-136, 667).
6. **§9.6.5, the scaled timers:** the host pool's 30 s idle re-check and 1 s leftover poll are
   scaled too (host_pool.py:1151, 1595), with cites.
7. **§9.6.5, invalid values:** an empty value means the default; "not a number" became "not a
   finite number" (fake_device.py:402-412 refuses NaN and infinities); the NQ worker's refusal is
   cited (nq_worker.py:766-771); and the engine reads only `VOXPOP_FAKE_TIME_SCALE`. As built, a
   fake engine given an invalid `VOXPOP_FAKE_TIME_SCALE` doesn't start: `wiring.build` falls back
   to 1.0 (wiring.py:603-607), but `evidence_for` then reads the scale unguarded
   (evidence.py:1925), the `ValueError` reaches __main__'s generic handler (__main__.py:879-884),
   and the engine exits `VP_ERROR` `startup` ("The engine failed to start (ValueError) …"). §9.6.5
   now says so (see follow-up 5 below).
8. **§9.7.1, the `test_gpu_worker_faults.py` row:** "through a launcher whose library swallows the
   stop" became "through a stand-in library" (the test's `SWALLOW_LAUNCHER` is a `python -c`
   wrapper, test_gpu_worker_faults.py:218, not VoxPop's launcher); `cuda` is tested at generate,
   load and prepare with the lease held and the section left open; and "`hang` → `hung`, with
   stacks and no signal but SIGUSR1" was wrong for this file: the test sends SIGTERM and a cancel
   to prove they take no effect until the hang ends, when the cancel wins
   (test_gpu_worker_faults.py:352-381). `hung` and the SIGUSR1-only spy are §9.11 test 5's.
9. **§9.7.2:** the interpreter is
   `${VOXPOP_HOME:-$HOME/.local/share/voxpop}/envs/<env>/bin/python`, as selfcheck.sh:9 and
   §9.13's `py.sh` row write it (was `~`).
10. **§9.7.3, item 1:** an empty `VOXPOP_GPU_WINDOW` is `no_go_ahead` too
    (gpu_window.py:1483-1486).
11. **§9.7.3, the smoke tests:** a smoke test whose environment isn't installed skips itself with
    `not_run: environment <env> isn't installed at <path>`: no code, and not listed in the "T2
    not_run" section (test_smoke.py:56-60), unlike the gate's `not_run: <code>: <why>`.
12. **§9.8.1, the pytest row:** roots are `/tmp/vp-<purpose>-<8 hex>/` (roots.py:26-30):
    `vp-test-` for `vp_root`, `vp-live-` for a live engine given no root (and `vp-refuse-`,
    `vp-devs-` in two test files).
13. **§9.8.3, the conftest bullet:** the session-end check SIGKILLs the fake leftovers too, and
    sets the exit status to 1 only when it was 0 (conftest.py:158-167).
14. **§9.9.2, the `status.e2e.ts` row:** its second suite was missing: an engine at time scale 0.1
    performs a `{{fault:cuda}}` line, and the `incident:<id>` alert (level `error`) appears in
    `GET /api/v1/admin/status` and its toast in the open window (status.e2e.ts:137-183). §7.8
    test 10 relies on it.
15. **§9.10, step 2:** the `work_item.progress` lease marker holds for an `interactive` item only
    (wiring.py:455, 467); "a Booth line is `interactive`" added.
16. **§9.10, step 4:** "the e2e form, which can't read the engine's disk" was wrong: it lists the
    FLACs under `work/takes` through `runWsl` (slice.e2e.ts:220-221). Both forms fetch the FLAC
    through the audio route; T0 decodes it (test_slice.py:152-160), the e2e form reads its
    STREAMINFO (slice.e2e.ts:86-92, 213-217). The step now says that.

### Code follow-ups: checked, corrected and added

- Follow-ups 1-4 and 7-15 above are still open, each re-checked at the cited lines.
- **5, corrected:** the engine doesn't fall back to 1.0 on an invalid `VOXPOP_FAKE_TIME_SCALE`; it
  fails to start through the evidence trail's unguarded read (correction 7). The other readers'
  fallbacks (wiring.py:603-607, host_pool.py:438-442, worker_client.py:133-139) never matter, since
  the engine is down by then. Follow-up: refuse the value explicitly at start-up with a message
  that names the variable, and drop the dead fallbacks.
- **6, extended:** the engine also never calls `netguard.install_from_env()`; only
  `protocol.start_host` and the hosts' self-checks do (protocol.py:2512-2513,
  gpu_worker.py:1029-1030, nq_worker.py:988-989), though §9.7.1 says the engine honours
  `VOXPOP_NETGUARD=1` first thing. followups-open.md:47 lists both. §9.7.1 stays.
- **16, new (it was the "Observed" note):** the `vp_root` fixture keeps a failed test's root but
  prints nothing (conftest.py:228-237). §9.8.3 stays ("prints the path"): print it, for example in
  a terminal-summary section as the leftover check does.
- **17, new:** `LiveEngine` never removes its own `/tmp/vp-live-<8 hex>/` root
  (live_engine.py:83, 231-232), and only test_startup.py:35 and test_fault_isolation_guards.py:49
  remove theirs, so test_slice.py, test_worker_orphans.py, test_fault_engine_killed.py and the
  rest leave roots in `/tmp`. §9.8.3 ("Temporary roots are removed after a run") stays: remove a
  live engine's root when its test passes, as `vp_root` does.

### The no-change and code follow-up calls

All 36 no-change rows hold: each superseded item is done as the row says (checked in the code and,
for ui-mock 5, skel-ui-e2e-mock 1, 4, 5 and 6, in done/ui-shooter.md and done/e2e-harness.md), and
each already-in-spec item is in §9 as built. All 14 code follow-up rows hold. None was rejected.

### Left open

- The owner-review markers in §9 (backend-chatterbox, nq-worker-fake ×4, env-parity, guard,
  evidence-trail, engine-wiring ×2, nq-gate, worker-client, the four incident and evidence units)
  stay for the owner; nothing in this check changes what they decide.
- §9.11 test 9's "the fake engine's paid-call guard refuses every provider" is tested in the test
  process only (`guard.check` after `guard.install`, test_fault_isolation_guards.py:188-206); the
  engine never installs the guard (follow-up 6). §9.11 stays.
- A small fake bug, seen while checking: `FakeTts._load` raises `oom` when any fault on the
  command is at `load`, not only the `oom` fault (fake_tts.py:497), so `oom` at generate with
  `load_fail` at load on one `load` command answers `oom`. Only protocol tests can send that (the
  engine puts no fault on a `load`, follow-up 2). §9.5.3 stays.

### Cross-section (not edited here)

Still missing in their sections' files, as the fold reported: §14.7 (env-parity 1; 14.md:328,
338), §17.1 (window-runner 1, 5, 6 and 14, w1-nq-probe 2, w1-preflight-baseline 5; 17.md:31-32;
§9.7.3 items 1 and 3 now point there for later-day steps and the no-baseline test) and §2.4
(skel-repo; 02.md:124). One more, a wording nit: §7.3 (07.md:116-117) calls the item's
`work_item.progress` with `wait` null "§9.10 step 2's "lease acquired"", but §9.10 step 2 no
longer uses those words; it says the lease's acquisition is published that way and checked through
the section ledger.
