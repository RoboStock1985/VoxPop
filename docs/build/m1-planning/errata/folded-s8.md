# Errata folded into SPEC §8 (spec-work/08.md)

Status: DONE (2026-12-22). All 264 items of this section's list have a row: 131 applied, 35
partly, 0 rejected, 18 code follow-ups, 80 no change. 08.md was edited in place; nothing else in
spec-work/ was touched.

One row per item: errata file and item | kind | outcome | where (§n.m) | note. Outcomes:
- **applied**: §8 now states the as-built rule (or already did, and its wording was made exact).
- **partly**: the part that falls in §8 is applied; the rest belongs to another section and is
  reported as cross-section.
- **code follow-up**: the code is wrong or unfinished, so §8 stays; the fix is listed.
- **no change**: already in §8 as built (checked against the code), superseded, or a secondary
  item with no part in §8 (its own section is named as cross-section).
- **rejected**: none.

Owner-review items carry an inline marker in 08.md: "*Decided in the M0 build (<unit>), owner to
review:* …" (36 markers; related decisions at one place share a marker). §8's ten "*Decided
here:*" markers and §8.16's M1+ reservations are unchanged. Step, rule and item numbers that other
sections cite (§8.3 steps 1-9, §8.8 rules 1-5, §8.10 items 1-7, §8.11.2 hung items 1-5, §8.14
steps 1-6) are kept; new material was added inside them or appended (§8.10 item 8).

| Errata file and item | Kind | Outcome | Where | Note |
|---|---|---|---|---|
| window2-steps.md 2 (§17.5 who starts the servers) | spec_gap, secondary | partly | §8.1 table row and item 5 | Supervisor row now names M0 window 2's `tools/gpu_window.py`; owner-review marker. §17.5 part: cross-section. |
| gpu-worker-host.md --home must be absolute and an existing folder | spec_change | applied | §8.2 options table | gpu_worker.py:117-119, nq_worker.py:118-120. |
| gpu-worker-host.md --selfcheck with --lease-fd or --oom-score-adj | spec_gap | applied | §8.2 options table | gpu_worker.py:120-122, nq_worker.py:121-123. |
| nq-worker-fake.md 2 (--device cuda without --lease-fd) | spec_gap | applied | §8.2 options table; §8.3 step 6; §8.11.3 row 1 | nq_worker.py:124-127; protocol.py:2525-2531. Owner-review marker in §8.2. |
| worker-client.md §8.13/§3.2 how the host is spawned | spec_gap | applied | §8.2 Spawn list | worker_client.py:895-898, 1030-1075. Reconciled with host-pool's "no pidfd" (pidfd where present, else waiter thread and `Popen.send_signal`). Owner-review marker. |
| worker-client.md §8.2 the environment name (fake: control) | spec_gap, secondary | partly | §8.2 Spawn list | worker_client.py:74, 376. Owner-review marker. §5.4.5 part: cross-section. |
| worker-client.md §8.2/§5.4.5 how the environment is built | already_in_spec, secondary | applied | §8.2 variable table | Classifier mostly right; folded the missing `VOXPOP_LEASE_FD` row (worker_client.py:874-879: GPU processes only, removed otherwise) so §8.2's table is complete. |
| worker-client.md §8.2 real mode only: host_env, no VOXPOP_FAKE_* | already_in_spec | no change | §8.2 | §8.2's table already limits `VOXPOP_FAKE_*` to fake mode; the lock's `host_env` now named in the Spawn list. |
| worker-client.md §10 --oom-score-adj 500 for the CPU NQ worker only | already_in_spec | no change | §8.2 | worker_client.py:75, 851-852 match §8.2's row. |
| host-pool.md No pidfd in the engine's Python | spec_gap, secondary | partly | §8.2 Spawn list | The client's half (waiter thread, `Popen.send_signal`) is in §8.2. Stop it's SIGKILL wording is §10.4.2 step 7: cross-section. |
| server-shim.md 3 (a server's VOXPOP_PARENT_PID) | spec_change | applied | §8.2 variable table; §8.14 step 3 | server_shim.py:301-303. §3.4 note: cross-section. |
| worker-orphans.md 3 (the engine is gone is a drain trigger) | spec_change | applied | §8.2 Identity; §8.11.4 triggers | protocol.py:1472-1484, 2548. |
| gpu-worker-host.md C10 comes first | spec_change | applied | §8.3 opening paragraph | gpu_worker.py:1053-1056, nq_worker.py:1009-1010. |
| gpu-worker-host.md arguments parsed before start-up (bad_arguments) | spec_gap | applied | §8.3 opening paragraph; §8.2 note under the table | gpu_worker.py:95-124, 1048-1059. |
| gpu-worker-host.md missing adapter: backend_missing / backend | spec_gap | applied | §8.3 step 8 | gpu_worker.py:708-715; nq_worker.py:778-781. |
| gpu-worker-host.md step 8 failures: backend_missing, backend, bad_environment | spec_gap | applied | §8.3 step 8; §8.11.3 row 1 | gpu_worker.py:698-715. |
| nq-worker-fake.md 3 (when nice 10 is applied) | spec_gap, secondary | partly | §8.3 step 7 | Put in step 7 rather than a "7a" so §8.3's step numbers (cited across SPEC) stay. nq_worker.py:168-183, 1016-1027. Owner-review marker. §16.4 part: cross-section. |
| backend-chatterbox.md 15 (what the parity adapter imports at start-up) | spec_gap, secondary | partly | §8.3 step 8 | Pointer to §15.2; the rule itself is §15.2's: cross-section. |
| protocol-loop.md Start-up: the lease fd check | already_in_spec | applied | §8.3 step 6 | §8.3 step 6 now names `nvidia0.lock`, `/proc/self/fd/<n>` and `fstat`, which §8.14 step 4 cites (protocol.py:1486-1514). |
| protocol-loop.md Start-up: a GPU process without --lease-fd | already_in_spec | no change | §8.3 step 6 | "a missing or refused fd exits 1" (protocol.py:1494-1496). |
| protocol-messages.md Framing: strict JSON in both directions | spec_gap | applied | §8.4 first bullet | protocol.py:352-440. |
| protocol-messages.md Framing: the 1 MiB limit, measured exactly | spec_gap | applied | §8.4 second bullet | protocol.py:65, 309-349, 428-440, 664-666; worker_client.py:557-560, 1174-1178. |
| protocol-messages.md Framing: blank lines are skipped | spec_change | applied | §8.4 third bullet | protocol.py:387-392, 667-668; worker_client.py:1181-1182. |
| arbiter-hosts.md §10.10.6 the 500 stderr lines | spec_gap, secondary | partly | §8.4 stderr bullet | host_pool.py:80, 385. §10.10.6 part: cross-section. |
| arbiter-hosts.md §8.7.3 the retry's req_id | spec_gap, secondary | partly | §8.4 req_id bullet; §8.7.3 | arbiter.py:166, 1668-1678. Owner-review marker. §1.2.3 part: cross-section. |
| protocol-messages.md Framing: naming the command in a refusal; order of checks | spec_gap | applied | §8.4, new bullet after the bad_request list | protocol.py:656-717. |
| gpu-worker-host.md ready: env and env_lock_sha256 from the stamp; unstamped | spec_gap | applied | §8.5 table, `env` row | gpu_worker.py:61, 662-686 (nq_worker reuses `env_identity`). |
| protocol-messages.md code_sha256: what "concatenated in path order" means | spec_change | applied | §8.5 table, `code_sha256` row | protocol.py:1263-1285. |
| registry.md §8.2 registry_sha256: what the hash covers | spec_change | applied | §8.5 table, `registry_sha256` row | registry.py:384-404, 251. |
| nq-worker-fake.md 4 (the judge's fields at ready: `judges`) | spec_gap | applied | §8.5 table, new `judges` row | nq_worker.py:807. Owner-review marker. §16.1's wording: cross-section. |
| worker-client.md §8.5 a ready that fails a check | spec_gap | applied | §8.5, paragraph before the check table | worker_client.py:979-994. Owner-review marker. |
| host-pool.md Leases around start and stop (§8.13 vs §10.3.5) | spec_change | applied | §8.5 (start holds no lease); §8.13 bullet | Also removed §8.5's "the caller holds the host's lease throughout start", which said the same as §8.13's old bullet. host_pool.py:15-20, 551-590. |
| worker-client.md §8.11.2 start_s gets a floor in fake mode | spec_change | applied | §8.5 check table, first row; §8.11.2 | worker_client.py:77, 957-959. Owner-review marker. |
| protocol-messages.md check_ready: a malformed protocol-1 ready is protocol_mismatch | spec_gap | applied | §8.5 check table, `protocol` row | protocol.py:1288-1301. |
| worker-client.md §8.5 the expected environment lock in real mode | spec_gap | applied | §8.5 check table, `env_mismatch` row | worker_client.py:114-130; protocol.py:1310-1311. Owner-review marker. |
| protocol-messages.md check_ready: env_lock_sha256 null or no expected lock in real mode | already_in_spec | applied | §8.5 check table | The `env_mismatch` row now says "null" and "that file is missing" explicitly, as it was reworded for the worker-client item. |
| protocol-messages.md check_ready: table order, first failure wins | spec_gap | applied | §8.5, after the check table | protocol.py:1288-1315. |
| protocol-messages.md Events: app_version from config.VERSION by a lazy import | already_in_spec | no change | §8.5 | §8.5's `app_version` row and §8.15's module-level rule already cover it (protocol.py:1119-1123). |
| worker-client.md §8.11.2/§8.5 start timeout | already_in_spec | no change | §8.5, §8.11.2 | worker_client.py:960-971 matches §8.11.2's `start` row; the scaled grace is folded with the fake-time-scale item. |
| registry.md D6: the capability manifest's format and what it offers | spec_gap | applied | §8.6, new paragraph, example and bullets after the intro | registry.py:438-472; format as written by w1-decide (engine/voxpop_engine/capabilities/chatterbox.json). Combined with w1-decide 1b under one owner-review marker. |
| w1-decide.md 1b (capability manifest: location and format) | spec_gap | applied | §8.6, same paragraph | Path per M0-PLAN D6. The registry still reads `<repo>/capabilities/` (registry.py:411): that is the code follow-up of registry D6 and w1-decide 1a. §19's module map entry: cross-section. Owner-review marker. |
| backend-chatterbox.md 6b (installed means every needed snapshot file) | spec_change | applied | §8.6 ModelInfo `installed` row | backends/chatterbox.py:301-303 (every SNAPSHOT_FILES entry); the NQ judge keeps the default folder check (nq_worker.py:240-242, backends/__init__.py:188-191; faster_whisper.py has no override), as backend-faster-whisper 12 says, so the row states both. Owner-review marker. |
| registry.md Unspecified ModelInfo values chosen | spec_gap, secondary | partly | §8.6 `max_chars` row | registry.py:315-321 (`max_chars` 0 for whisper). The rest (§15.8, §16.2 ModelInfo values): cross-section. |
| gpu-worker-host.md Progress: ModelInfo.progress names calls, not commands | spec_change | applied | §8.6 `progress` row; §8.7 `progress` bullet; §8.8 rule 2 | gpu_worker.py:64-65, 128-158; registry.py:313, 320. Folded as built (calls mapped to commands) rather than keeping SPEC's command names, since the host maps both. |
| protocol-messages.md Found elsewhere: registry progress holds call names, not command names | code_followup | code follow-up | §8.6 | followups-open.md:65 ("registry owner + SPEC"). SPEC now states the as-built meaning (gpu-worker-host's spec_change), and "a command name stands for itself" keeps a later switch to command names valid; the registry change is optional. |
| registry.md §8.6 float, int and bool values | spec_gap | applied | §8.6 validation rule 3 | registry.py:116-136. |
| registry.md §8.6 text "in NFC": refuse, never normalise | already_in_spec | applied | §8.6 validation rule 3 | Made "refused, never normalised" explicit while rule 3 was edited (registry.py:150-151). |
| protocol-messages.md Commands: seed only in the command's seed field | spec_gap | applied | §8.6 rules 1 and 4; §8.7.4 `seed` bullet | protocol.py:843-852, 977-990. |
| routes-booth.md §6.9 params honesty | already_in_spec, secondary | no change | §8.6 | §8.6's "only parameters whose capability test showed a measurable effect" matches routes/booth.py:100-117 with registry.py:470-471. |
| gpu-worker-host.md which commands take a lease section (needs_lease) | spec_change | applied | §8.7 table and the paragraph under it; §8.10 item 1 | gpu_worker.py:412-434. |
| gpu-worker-host.md an already-loaded model with evict | spec_change | applied | §8.7 table `load` row; §8.7.1 second bullet | gpu_worker.py:414-416, 531-546. |
| nq-worker-fake.md 9 (no lease section without GPU work) | spec_gap | partly | §8.7 table `asr.transcribe` row and the paragraph under it; §8.10 item 1 | nq_worker.py:723-732, 680-684. Owner-review marker. The fake NQ worker's VRAM and ledger rules are §9.6.2's: cross-section. |
| protocol-loop.md Cancel: every command while queued or waiting for the lease | spec_change | applied | §8.7 table (`unload`, `shutdown` Cancellable cells); §8.7.6 | protocol.py:107, 2162-2170, 2083-2089. |
| protocol-loop.md Cancel: shutdown can't be cancelled | spec_gap | applied | §8.7 table; §8.7.6 | protocol.py:2165-2166, 2403-2426. |
| protocol-messages.md Commands: absent and null mean the same | spec_gap | applied | §8.7, before "Fields every command may carry" | protocol.py:585-593, 692-695, 799, 839-840. |
| protocol-messages.md Commands: lease_wait_s only on the five leased commands | spec_gap | applied | §8.7 `lease_wait_s` bullet | protocol.py:105-106, 579-582, 696-701. |
| protocol-loop.md Other: lease_wait_s: 0 | spec_gap | applied | §8.7 `lease_wait_s` bullet | protocol.py:1661-1712, 2265-2271. |
| arbiter-core.md The arbiter doesn't use a command's lease_wait_s | spec_change | applied | §8.7 `lease_wait_s` bullet; §8.12.1 `lease_timeout` row | arbiter.py:1660-1662 (no lease_wait_s sent). |
| protocol-messages.md Commands: fault in real and fake mode | spec_gap | applied | §8.7 `fault` bullet | protocol.py:719-743. |
| gpu-worker-host.md Faults: the host parser normalises faults; a bad fault is bad_request | spec_gap, secondary | partly | §8.7 `fault` bullet; §8.12.1 `bad_request` row | gpu_worker.py:137-158 (NqCommandParser inherits it). §9.5.2's sentence: cross-section. |
| protocol-messages.md Commands: evict and unload.model_keys | spec_gap | applied | §8.7.1 first bullet; §8.7.2 | protocol.py:761-807. |
| arbiter-core.md The dispatch loop: a cold request's model is loaded first, in its own section | spec_change, secondary | partly | §8.7.1 second bullet; §8.4 req_id bullet | Replaced "The engine sends `load` before every generation (lesson G6)" with the loaded-set rule (arbiter.py:1651-1666; host_pool.py:503-508). Owner-review markers. §10.5.4 and §1.2.3 parts: cross-section. Note for the owner: there is no `not_loaded` recovery, so a stale loaded set fails the request. |
| backend-chatterbox.md 6a (§15.2 the load: from_local only, files stat'ed first, conds.pt required) | spec_gap, secondary | partly | §8.7.1 weights bullet | The generic rule (stat-only check before any import, the error naming the fix) is in §8.7.1; the parity adapter's file list and from_local are §15.2's: cross-section. Owner-review marker. |
| backend-faster-whisper.md 12 (§14.9/§8.7.1 the missing-file error) | spec_gap, secondary | partly | §8.7.1 weights bullet | faster_whisper.py:295-317; backends/chatterbox.py:121-150 share the shape (`details.missing`, `details.fix`). Its "installed keeps §8.6's meaning" is reflected in §8.6's `installed` row. The message texts are §14.9's: cross-section. Owner-review marker. |
| backend-faster-whisper.md 7 (§8.7.1/§8.9.3 GPU memory figures) | spec_change | applied | §8.7.1 `done` bullet; §8.9.3 `vram_peak_mb` and `vram_reserved_mb` rows | faster_whisper.py:461-533, 574. Owner-review markers. |
| backend-chatterbox.md 17 (load notes reach only the log) | spec_gap | partly | §8.7.1, new bullet after `done` | backends/chatterbox.py:376-380; gpu_worker.py:565-569. Owner-review marker. §15.3's sentence: cross-section. |
| gpu-worker-host.md rss_peak_mb: VmHWM after clear_refs; already_loaded reports null | spec_gap | applied | §8.7.1 (RSS bullet, `done`); §8.9.3 rss row | gpu_worker.py:168-174, 541-547, 637. |
| gpu-worker-host.md Voice cache: what "least recently used" means | spec_gap | applied | §8.7.3 first bullet | gpu_worker.py:590, 599-602, 631. |
| gpu-worker-host.md voice.prepare on a model that isn't loaded fails with not_loaded | spec_change | applied | §8.7.3; §8.12.1 `not_loaded` row | gpu_worker.py:583-588. |
| chatterbox-patches.md §15.3 P7 and §8.7.3: two caches | spec_change, secondary | partly | §8.7.3, new bullet | chatterbox_patches.py:623-742; backends/chatterbox.py:433-440. Owner-review marker (shared with backend-chatterbox 10). P7's row and the exaggeration 0.5: §15.3, cross-section. |
| backend-chatterbox.md 10 (P7: forget_voice works per model) | spec_gap, secondary | partly | §8.7.3 (P7 bullet; `cache_mb`) | backends/chatterbox.py:433-440, 426. §15.3 P7 row: cross-section. |
| protocol-messages.md Commands: voice.prepare's fields | spec_gap | applied | §8.7.3 `voice_key` and inputs bullets | protocol.py:73, 809-827, 893-936. |
| backend-chatterbox.md 9 (§8.7.3 and §15.6: the reference) | spec_change, secondary | partly | §8.7.3 inputs bullet | Generic `voice_invalid` wording widened ("undecodable or empty, more files than the engine takes", `details.field`) with a pointer to §15.6, where the parity rules (one soundfile-decodable file, no duration limit, exaggeration 0.5) belong: cross-section. |
| gpu-worker-host.md Voice cache: cache_mb | spec_gap | applied | §8.7.3 `done` bullet | gpu_worker.py:607-611, 326. |
| arbiter-hosts.md §8.7.3 voice_unknown: who prepares the voice | spec_gap | applied | §8.7.3 last bullet | arbiter.py:269-283, 340-347, 1651-1666, 1896-1913. Owner-review marker. §10.5.1's `prepare` row: cross-section. |
| worker-client.md §8.7.3 voice_unknown's prepare-and-retry belongs to the dispatcher | already_in_spec | no change | §8.7.3 | The client only raises the host's error (worker_client.py:1353-1361); the dispatcher is the arbiter, as arbiter-hosts' fold now says. |
| gpu-worker-host.md Voice cache: unload drops the model's voices | already_in_spec | no change | §8.7.2 | "The host drops the models and their voice caches" (gpu_worker.py:505-516). |
| protocol-messages.md Commands: text rules (fault token, NFC, control characters) | spec_gap | applied | §8.7.4 `text` bullet | protocol.py:79, 939-958. §9.5.1's side: no change needed there. |
| protocol-messages.md Commands: the language grammars | spec_gap | applied | §8.7.4 and §8.7.5 `language` bullets | protocol.py:76-77, 961-974. |
| backend-chatterbox.md 12 (§15.5: the seed travels only in the command's seed) | spec_gap, secondary | partly | §8.7.4 `seed` bullet | The parser's half (protocol.py:843-852, 977-990) is in §8.7.4 through protocol-messages' item; the adapter's own check and the patches' check_seed are §15.5's: cross-section. |
| chatterbox-patches.md §15.5, S2: a null seed is refused at the host | already_in_spec, secondary | no change | §8.7.4 | §8.7.4 now says `seed` is required for both Chatterbox models (protocol.py:983-984). |
| seeds-nq-text.md Seed schedule: a null seed range gives the full range | spec_gap, secondary | no change | — | §17.7's rule. §8.7.4 states what the parser does: a seed is refused for a model whose `seed` is null (protocol.py:978-981); no M0 TTS model has a null range, so the two don't meet in M0. Cross-section. |
| protocol-messages.md Commands: output and input paths | spec_gap | applied | §8.7.4 `out_wav`; §8.7.5 `audio`, `out_json`; §8.7.3 inputs | protocol.py:778-793, 883-890. |
| nq-worker-fake.md 5 (the result file and the done summary) | spec_gap | applied | §8.7.5 `done` bullet; §8.9.2 opening paragraph | nq_worker.py:722-750; protocol.py:146-149. Owner-review markers. |
| backend-faster-whisper.md 9 (§16.2 language) | spec_gap, secondary | no change | — | The parser already limits the NQ models to `en` (§8.7.5); the judge's second guard is §16.2's: cross-section. |
| protocol-loop.md Cancel: a queued target | spec_gap | applied | §8.7.6 | protocol.py:2156-2178. |
| protocol-loop.md ping: rss_mb and the cached values | spec_change | applied | §8.7.7 first paragraph | protocol.py:1798-1805, 2201-2206. |
| protocol-loop.md ping: state of an unleased running command | spec_gap | applied | §8.7.7 | protocol.py:1774-1775, 2194-2195. |
| protocol-loop.md ping: running.last_progress_s | spec_gap | applied | §8.7.7 | protocol.py:1851-1859, 2196-2200. |
| gpu-worker-host.md vram_reserved_mb is null before the first load | spec_gap | applied | §8.7.7 | gpu_worker.py:489-494; nq_worker.py:642-647. |
| protocol-loop.md lease_held in ping | spec_gap | applied | §8.7.7 | protocol.py:1645, 2202-2206, 2378-2379. |
| protocol-loop.md ping: during shutdown and a drain | already_in_spec | no change | §8.4, §8.7.7, §8.12.1 | protocol.py:2125-2150, 2186-2192. |
| protocol-loop.md Drain: triggers during shutdown | spec_gap | applied | §8.7.8 last bullet | protocol.py:2061-2067, 2083-2089, 2111-2113. |
| protocol-messages.md Events: every documented done field is required | spec_gap | applied | §8.8 rule 1 | protocol.py:134-153, 1078-1103. Added inside rule 1, so §8.8's rule numbers (cited across SPEC) stay. |
| protocol-messages.md Events: the writer's guards | spec_gap | applied | §8.8 rule 1 (sub-list); §8.3 step 9 | protocol.py:466-536, 2549-2552. |
| protocol-messages.md Events: progress limiting | spec_gap | applied | §8.8 rule 2 | protocol.py:1192-1247. |
| protocol-messages.md Events: the message text | spec_gap | applied | §8.8 rule 3 | protocol.py:210-227, 243. |
| gpu-worker-host.md models events: one event per change | spec_gap | applied | §8.8 rule 5 | gpu_worker.py:463-471, 500-503, 540, 563, 573-578. |
| gpu-worker-host.md A non-fatal failed load always sends models before its error | spec_change | applied | §8.8 rule 5; §8.12.1 `oom` and `load` rows | gpu_worker.py:548-560; nq_worker.py:688-697. |
| gpu-worker-host.md A fatal cuda error exits 2 at once, with no models event | already_in_spec | applied | §8.8 rule 5; §8.12.1, §8.12.3 | "a fatal `cuda` error sends none" added to rule 5 for completeness, beside the failed-load rule it qualifies; §8.12.1 and §8.12.3 already said the rest. |
| gpu-worker-host.md Changes to the voice cache send no models event | spec_gap | applied | §8.8 rule 5 | gpu_worker.py:496-498, 583-605. |
| protocol-loop.md Drain: the models event | already_in_spec | applied | §8.8 rule 5 | `shutdown` reason with `loaded: []`, a drain's `req_id` null (protocol.py:2397-2401, 2420-2421, 2457-2458), written into rule 5's list of changes. |
| gpu-worker-host.md The WAV: written by the host after the GPU work, hand-written 32-bit float | spec_change | applied | §8.9.1 first, second and fourth bullets | gpu_worker.py:222-262, 639-646; protocol.py:1881-1885. |
| fake-tts-audio.md §9.3.2 Format: mono 32-bit float, hand-written | spec_change, secondary | partly | §8.9.1 first bullet | The host now writes every WAV with fake_tts's bytes for mono (gpu_worker.py:222-235). §9.3.2's row: cross-section. |
| gpu-worker-host.md The WAV: samples that aren't floating point are bad_output | spec_change | applied | §8.9.1 third bullet | gpu_worker.py:202-219. |
| fake-tts-audio.md §9.3.3 the nan fault raises bad_output in the fake | already_in_spec, secondary | no change | §8.9.1 | The host's own check (gpu_worker.py:217-218) is §8.9.1's NaN rule. |
| take-writer.md §13.5.1 step 2: the host's output after a failure | spec_change, secondary | partly | §8.9.1 last bullet | "deletes the WAV" now says a failed check keeps it in `tmp/` as evidence, pointing to §13.5.1 (takes.py:144-200, 240-249). The table edits: cross-section. |
| protocol-loop.md Cancel: no output file after a cancel or a failure | already_in_spec | no change | §8.9.1, §8.11.1 | protocol.py:2292-2367. |
| nq-gate.md 1 (the judge's field names) | spec_change | applied | §8.9.2 `judge` bullet | nq.py:70-85, 177-202; fake_asr.py:41-43. Owner-review marker. §16.3's matching sentence: cross-section. |
| nq-worker-fake.md 6 (§8.9.2 word validation details) | spec_gap | applied | §8.9.2 `words` bullet and the last bullet | nq_worker.py:476-535. Owner-review marker. |
| backend-faster-whisper.md 8 (§8.9.2 vad and segments) | spec_change | applied | §8.9.2 example, `segments` and `vad` bullets | faster_whisper.py:328-348. The example's `intervals` is now null, as the real judge writes it. Owner-review marker. |
| nq-gate.md 10 (§8.9.2 against §16.2 and §16.10: leading spaces) | spec_change, secondary | applied | §8.9.2 `words` bullet | §8.9.2 already trims; added that the host trims the adapter's raw rows (leading spaces included). §16.2, §16.5 and §16.10 edits: cross-section. |
| w1-decide.md 5a (NQ fixtures: words have no leading spaces) | spec_change, secondary | no change | §8.9.2 | §8.9.2 already says the stored rows are trimmed; §16.10's text and example: cross-section. |
| fake-asr.md §9.4 step 2 / §9.3.4: word text and punctuation | spec_change, secondary | no change | §8.9.2 | §8.9.2's "keeps the punctuation the model attached" already matches the fake's word + punct (fake_asr.py:185). §9.3.4 and §9.4: cross-section. |
| nq-gate.md 11 (§13.3.6 rows "validated before they are written") | spec_gap, secondary | no change | — | The gate's re-check is §13.3.6's: cross-section. |
| w1-golden.md 6 (VmHWM is reset before every call) | spec_gap | applied | §8.9.3 `rss_mb`, `rss_peak_mb` row; §8.7.1 RSS bullet | gpu_worker.py:168-174, 547, 637; nq_worker.py:687, 733. Owner-review marker (shared with w1-parity-smoke 4). |
| w1-parity-smoke.md 4 (§17.4 VmHWM after load and VmRSS at rest) | spec_gap | partly | §8.9.3 rss row | Same rule as w1-golden 6. §17.4's reading ("VmHWM after load" is the load reply's `rss_peak_mb`): cross-section. |
| protocol-loop.md Other: lease_hold_s in done | spec_gap | applied | §8.9.3 `lease_wait_s`, `lease_hold_s` row | protocol.py:1887-1891, 2322-2325; arbiter.py:1789-1799. |
| backend-faster-whisper.md 6 (§8.9.3 the telemetry names) | already_in_spec | no change | §8.9.3 | `cuda:0`/`cpu`, `int8`/`fp16`, `device_delta`/`none` are all in §8.9.3 (faster_whisper.py:116-123). |
| backend-chatterbox.md 1a (§15.4 step 6: the engine block's carrier, log line and notes) | spec_gap, secondary | partly | §8.9.3 `notes` row | Points to §15.4 for the parity adapter's notes; the engine block, its log line and the notes list are §15.4's: cross-section. |
| chatterbox-patches.md Extras added (patch_version, call_notes, fp32_tf32) | spec_gap, secondary | no change | §8.9.3 | `fp32_tf32` is already in §8.9.3's precision enum and the notes row cites §15.4. The engine block's `patch_version` row: §15.4, cross-section. |
| backend-chatterbox.md 13 (§15.4 step 5: who synchronises, and the peak reading) | already_in_spec, secondary | no change | §8.9.3, §8.10 item 2 | backends/chatterbox.py:484-512; gpu_worker.py:641. |
| arbiter-core.md Who waits for the lease: the engine, never the host | spec_change | applied | §8.10 items 2, 4 and 5 | arbiter.py:1683-1745; protocol.py:1600-1615, 2244-2279. |
| protocol-loop.md Lease in a section: the engine holds it; the host's LOCK_EX check | spec_change | partly | §8.10 items 4 and 5 | protocol.py:1600-1712, 2244-2281. §10.3.2's two sentences: cross-section. |
| protocol-loop.md Lease in a section: no LOCK_UN, no `released`, the section order | spec_change | applied | §8.10 items 2 and 3; §8.9.1 | protocol.py:1600-1614, 1881-1885, 2376-2384. |
| worker-client.md §8.10 `released` is never sent by VoxPop hosts | spec_change | applied | §8.10 items 2 and 3; §8.9.1 | worker_client.py:1284-1285. Owner-review: the decision is protocol-loop's, which carries no owner flag; worker-client's own part (a received `released` only marks the command out of its section) is stated in item 3. |
| arbiter-core.md The arbiter passes §8.10's lease events on through on_lease_event | spec_change | applied | §8.10 item 3 | arbiter.py:1747-1798. |
| protocol-loop.md Lease in a section: the host writes no notes | spec_gap | applied | §8.10, new item 8 | protocol.py:1661-1745. Appended as item 8 so items 1-7 keep their numbers. |
| lease-locking.md §8.10/§8.6 vs §10.3.2/§10.3.4: who waits (follow-up) | superseded | no change | §8.10 | Settled by protocol-loop and arbiter-core, both folded above. |
| lease-locking.md §10.3.4 re-identifying the holder | spec_gap, secondary | partly | §8.10 item 3 | "when the holder object changes (in any field)", looked at once a second (lease.py:72, protocol.py:1688-1700). The engine wait's rules are §10.3.4's: cross-section. |
| gpu-worker-faults.md §8.10 item 3 waiting holder with no holder note | already_in_spec | no change | §8.10 item 3 | "or null when the holder can't be read" already covers it. |
| protocol-loop.md Other: the host's lease wait runs on the main thread | spec_change, secondary | no change | §8.10 item 4 | §8.10 item 4 already says "its main thread"; §10.3.4's thread rule: cross-section. |
| protocol-loop.md Cancel: "cancel wins" | spec_gap | applied | §8.11.1, paragraph after the table | protocol.py:2348-2359. |
| gpu-worker-host.md Voice cache: a voice.prepare cancelled after its call | spec_gap | applied | §8.11.1, new paragraph | gpu_worker.py:463-477. Also covers a `load` cancelled after its call (§8.8 rule 5). |
| protocol-loop.md Cancel: the `call` model and the write | already_in_spec | no change | §8.11.1 table | protocol.py:1881-1885, 2306-2346 match the `call` and `writing` rows. |
| gpu-worker-faults.md §8.11.1 after_call unreachable with today's models | already_in_spec | no change | §8.11.1 | "cancel wins" covers it; now also stated for errors. |
| worker-client.md §8.11.2 unleased command: "clock starts at send" | spec_change | applied | §8.11.2 phase table, unleased row; §8.4 client bullet | worker_client.py:671-679, 731-735, 1308-1310. Owner-review marker (the paragraph above the table). |
| worker-client.md §8.11.2 leased commands' clock | spec_gap | applied | §8.11.2 paragraph above the table; phase table rows; §8.10 item 3 | worker_client.py:600-602, 678-679, 1261-1287. Owner-review marker. |
| worker-client.md §8.11.2 where the bounds come from | spec_gap | applied | §8.11.2 paragraph above the table | worker_client.py:167-175, 711-729, 902-905, 999-1008. Owner-review marker. |
| worker-client.md §8.11.2 the fake time scale for the client's own bounds | spec_gap, secondary | partly | §8.11.2 paragraph above the table | worker_client.py:133-139, 377, 503, 695, 904, 966. §9.6.5's row: cross-section. |
| host-pool.md The teardown timeout (§10.4.1 vs §8.11.2) | spec_change, secondary | partly | §8.11.2 phase table, `shutdown` row | host_pool.py:76, 129-140, 962-969, 1255-1270, 1365-1374. §10.4.1's edits: cross-section. |
| host-pool.md The spawn bound | spec_change, secondary | no change | §8.11.2 | §8.11.2's `start` row is what runs (worker_client.py:953-970); §10.4.1's row: cross-section. |
| host-pool.md Its start-timeout SIGTERM (§10.4.4) | spec_change, secondary | no change | §8.11.2, §8.11.5 | Both already list it; §10.4.4's table: cross-section. |
| host-pool.md §10's cap | already_in_spec | applied | §8.11.2 | The pool passing §10.4.1's maximum hold as the client's `max_hold_s` (host_pool.py:1491) is now named in the leased-clock sentence. |
| protocol-loop.md Other: max_hold_s and audio_duration_s | already_in_spec | no change | §8.11.2 | protocol.py:1923-1935; nq_worker.py:597. |
| worker-client.md §8.11.2 hung: "it sends nothing else" | spec_change | applied | §8.11.2 hung item 3; §8.12.2 `hung` row | worker_client.py:473-569, 646-647, 761-766, 781-784, 800-801. Owner-review marker. |
| worker-client.md §8.11.2 "SIGUSR1 once" means once per hung episode | spec_change | applied | §8.11.2 hung items 2 and 4 | worker_client.py:771-773, 1312-1324. |
| worker-client.md §8.11.2 on_late also hears of an exit | spec_gap | applied | §8.11.2 hung item 4 | worker_client.py:1146-1156. |
| worker-client.md §8.11.4 a host that is still exiting | spec_gap | applied | §8.11.2 phase table, new last row; §8.13 opening paragraph | worker_client.py:802-804. |
| host-pool.md Hung hosts: two clocks | spec_gap, secondary | partly | §8.11.5 signal table, SIGUSR1 row | The SIGUSR1 row now names both senders: the client on its own hung, the pool through `dump_stacks()` when the arbiter's timeout comes first (host_pool.py:1362-1374). §10.4.2 step 3's wording: cross-section. |
| host-pool.md Hung hosts: nothing else is sent | already_in_spec, secondary | no change | §8.11.2 item 3 | Item 3 now lists what still goes to a hung host (worker-client's item); nothing else is sent (worker_client.py:81). |
| protocol-loop.md Start-up: lease_fd_invalid isn't an error code | spec_change, secondary | partly | §8.11.3 row 1; §8.3 steps 6-9; §8.12.1 `internal` row | protocol.py:159, 1355, 2487-2531: a fatal `internal` with `details.reason`. §10.3.3 step 1's wording: cross-section. |
| worker-orphans.md 4 ("promptly" has no number) | spec_gap, secondary | no change | — | §10.11.2 test 10's number: cross-section. |
| protocol-loop.md Drain: when it takes LOCK_EX | spec_change | applied | §8.11.4 steps 4 and 6, last bullet | protocol.py:1714-1745, 2439-2470. |
| protocol-loop.md Drain: exit code | spec_change, secondary | no change | §8.11.3, §8.11.4, §8.7.8 | §8 already has drain 4 and `shutdown` 0; §10.4.6's text: cross-section. |
| protocol-loop.md Drain: "the engine is gone" | spec_gap, secondary | partly | §8.11.4 step 4 | The `teardown` note is written "when the engine is gone", pointing to §10.4.6, where the definition goes: cross-section. |
| protocol-loop.md Drain: lease_error | already_in_spec | applied | §8.11.4 triggers and step 4 | `lease_error` is now in the trigger list, and "no further lease call" in step 4 (protocol.py:2257-2261, 2447-2453). |
| protocol-loop.md Drain: the running command and queued commands | already_in_spec | no change | §8.11.4 steps 1-2; §8.12.1 | protocol.py:2071-2073, 2134-2150, 2436-2438. |
| nq-worker-fake.md 8 (§8.11.4 the CPU worker's drain) | already_in_spec | no change | §8.11.4 | "skips steps 3-5 and exits 4 at once" (nq_worker.py:642-647, 685-686). |
| gpu-worker-faults.md §8.11.4 the lease after a drained host exits | already_in_spec | no change | §8.11.4 step 6 | — |
| protocol-loop.md Drain: a drain signal before ready | spec_gap | applied | §8.11.5, last paragraph | protocol.py:2013-2018. |
| worker-orphans.md 2 (a hang never restores SIGTERM) | spec_gap, secondary | no change | — | gpu_worker.py:348-361 restores it; §9.5.3's `hang` row: cross-section. |
| fake-tts-faults.md hang and fork | code_followup, secondary | code follow-up | — | The SIGTERM half is fixed at the adapter (gpu_worker.py:348-361, worker-orphans 2), so a host drains on SIGTERM after a finite hang; `fake_tts._hang` itself still leaves SIG_IGN (fake_tts.py:469-477; followups-open.md:52). No spec change. |
| gpu-worker-faults.md §9.5.3 hang doesn't ignore stdin | spec_change, secondary | no change | — | §8.4's reader thread already answers `cancel` and `ping`; §9.5.3's row: cross-section. |
| protocol-loop.md Start-up: signal handlers | spec_gap, secondary | no change | — | §10.4.5's wording: cross-section. |
| protocol-messages.md Commands: an unknown model or one of the wrong task | spec_gap | applied | §8.12.1 `bad_request` row | protocol.py:747-759. |
| incidents-procedure.md §10.9.1 other fatal errors | spec_gap, secondary | no change | — | §10.9.1's `host_died` trigger: cross-section. |
| worker-client.md §8.11.3 a start-up error before ready | spec_change | partly | §8.12.2, paragraph under the table; §8.12.1 `internal` row | worker_client.py:972-978, 1143-1145; protocol.py:1355. Owner-review marker. §10.3.3 item 1's wording: cross-section. |
| worker-client.md §8.12.2 env_not_allowed | spec_gap | applied | §8.12.2 table, new row | worker_client.py:869-870; hostenv.py:25-32. |
| worker-client.md §8.12.2 a failure to spawn | spec_gap | applied | §8.12.2 table, new `internal` row | worker_client.py:833-835, 871-873, 888-901, 926-928. |
| worker-client.md §8.12.2 exited details | spec_change | applied | §8.12.2 `exited` row | worker_client.py:1023-1026, 1157-1161. |
| arbiter-core.md Incidents: the hook runs with the lease held; a failed send counts as exit | spec_gap, secondary | partly | §8.12.2 `exited` row | arbiter.py:2069-2080. §10.9.2 step 2's sentence: cross-section. |
| incidents-procedure.md §10.9.1 host_died inside a section | spec_change, secondary | no change | §8.12.2 | The `exited` row already says an exit inside a section is a device incident; §10.9.1's row: cross-section. |
| backend-chatterbox.md 16 (§8.12.3 the parity adapter's out-of-memory markers) | spec_gap | applied | §8.12.3 first bullet, sub-list | backends/chatterbox.py:82-84, 230. Owner-review marker. |
| protocol-messages.md Errors: OutOfMemoryError and AcceleratorError matched by class name | spec_gap | applied | §8.12.3 first bullet, sub-list | protocol.py:262-263, 289-295. |
| protocol-messages.md Errors: CTranslate2's out-of-memory text holds a fatal marker | spec_change | applied | §8.12.3 first bullet, sub-list | protocol.py:266-302; faster_whisper.py:88-92 (broader than the erratum's one string, as the code check says). |
| backend-faster-whisper.md 11 (§8.12.3 CTranslate2's errors) | spec_gap | applied | §8.12.3 first and third bullets | faster_whisper.py:88-92, 435-440; protocol.py:289-298. Owner-review markers. |
| protocol-messages.md Errors: CUDA markers only on RuntimeError | already_in_spec | no change | §8.12.3 second bullet | — |
| protocol-messages.md Errors: HostError holds only strings and plain data | already_in_spec | no change | §8.12.3 first bullet | — |
| w2-spike-zonos3-cuda.md 5 ('no kernel image' counted as a fatal CUDA error) | already_in_spec | applied | §8.12.3 second bullet | The rule stands as written (protocol.py:162-166); added the owner-review marker so the open question (should non-sticky errors be `load` failures?) is visible at the rule. |
| backend-chatterbox.md 8 (a failed or cancelled load keeps nothing) | code_followup | code follow-up | §8.12.3 | gpu_worker.py:549-559 re-raises `from None` and keeps `__context__`; the adapter clears its own frames (backends/chatterbox.py:314-327). followups-open.md:44. §8.12.3 already requires dropping the exception and its traceback, so SPEC stays. |
| host-pool.md Commands for a process that has gone: one client per spawn | spec_change | applied | §8.13 opening paragraph | host_pool.py:10-14, 325-345; worker_client.py:830-836. |
| host-pool.md Commands for a process that has gone: the outcome | spec_gap | applied | §8.13 bullet | host_pool.py:1518-1528. |
| host-pool.md The CPU NQ worker (§16) | already_in_spec | no change | §8.13 | host_pool.py:838-850. |
| worker-client.md §8.13 LeaseHandle is not defined | spec_gap | applied | §8.13 code block and bullet | worker_client.py:182-197, 358-369, 830-836. Owner-review marker. |
| worker-client.md §8.13 stop() returns int or None | spec_change | applied | §8.13 code block and `stop()` bullet | worker_client.py:518-541. |
| worker-client.md §8.13 ping() returns None | spec_change | applied | §8.13 code block (`ping`, `missed_pings`) | worker_client.py:423-427, 494-516, 762. |
| worker-client.md §8.13 cancel() returns True | already_in_spec | no change | §8.13, §8.11.1 | worker_client.py:473-492; the turnstile is an implementation detail. |
| worker-client.md §8.13 a caller that gives up | spec_gap | applied | §8.13 bullet; §8.4 client bullet | worker_client.py:656-664, 691-697, 1300-1301. Owner-review marker. |
| worker-client.md §8.13 options added (req_id, max_hold_s, audio_s) | spec_change | applied | §8.13 `opts` comment | worker_client.py:83-84, 578-637, 651-653. |
| worker-client.md §8.13 bad options are refused before anything is sent | spec_gap | applied | §8.13 bullet | worker_client.py:575-605. |
| worker-client.md §8.13 request(command) | spec_gap | applied | §8.13 code block | worker_client.py:465-471. |
| worker-client.md §8.13 wait_exit(timeout) added | spec_gap | applied | §8.13 code block | worker_client.py:543-553. |
| worker-client.md §8.13 states: stopping covers a fatal error | spec_gap | applied | §8.13 `state` bullet | worker_client.py:389-400. |
| worker-client.md §8.13 models events replace loaded whole | spec_gap | applied | §8.13 code block (`loaded` comment) | worker_client.py:907, 1108-1110, 1252-1259. |
| worker-client.md §8.5 code_sha256 "computed once at start" | code_followup | code follow-up | §8.5 | worker_client.py:94-101 caches at first use; no caller at engine start (followups-open.md:63). §8.5's "*Decided here:*" stays. |
| arbiter-hosts.md §19 where the wiring lives | spec_gap | partly | §8.13 last bullet | host_pool.py:1741-1963; wiring.py:702-707. §19's module map: cross-section. |
| arbiter-hosts.md §10.4.2 in the lane: hung hosts stop all dispatch | already_in_spec, secondary | no change | §8.11.2 | §10.4.2 step 1 already says it; owner confirmation is listed at followups-open.md:146. |
| server-shim.md 11 (the shim's command line) | spec_gap | applied | §8.14, paragraph after the command line | server_shim.py:92-126. |
| window2-steps.md 3 (every spike process goes through the shim) | spec_gap, secondary | partly | §8.14, paragraph after the command line | tools/gpu_window.py:5067-5110, 1075-1080. Owner-review marker. §17.5's sentence: cross-section. |
| server-shim.md 7 (setsid() when the shim already leads its group) | spec_gap | applied | §8.14 step 1 | server_shim.py:133-142. |
| server-shim.md 5 (inherited signal state is reset before arming) | spec_gap | applied | §8.14 step 2 | server_shim.py:63-66, 145-150. |
| server-shim.md 6 (a PDEATHSIG that can't be armed) | spec_gap | applied | §8.14 step 2 | server_shim.py:153-168. |
| server-shim.md 4 (the race before PDEATHSIG is armed) | spec_gap | applied | §8.14 step 2 | server_shim.py:179-200, 290-299. |
| server-shim.md 8 (the lease fd check, no --fake flag) | spec_gap | applied | §8.14 step 4 | server_shim.py:207-215. |
| server-shim.md 1 (§8.14 step 5: where the server's environment values come from) | spec_gap | applied | §8.14 step 5 | server_shim.py:223-261. |
| server-shim.md 2 (credentials the supervisor passes) | spec_gap | applied | §8.14 step 5 | server_shim.py:264-266, 305-311. |
| server-shim.md 9 (the server's cwd and program) | spec_gap | applied | §8.14 step 6 | server_shim.py:273-285, 315-317. |
| server-shim.md 1 (gap: --home but no VOXPOP_HOME gives servers the wrong PATH) | code_followup | code follow-up | §8.14 step 5 | server_shim.py:223-230 falls back to the app home; followups-open.md:64 (export the engine's install home to every host). SPEC states the as-built fallback. |
| server-shim.md 10 (Python servers aren't "an executable under envs/<key>/") | code_followup, secondary | code follow-up | §8.14 step 3 | lifecycle.py:260-266 labels them `helper`; the sweep treats both roles alike. SPEC stays. |
| w2-env-zonos3.md 10 (the shim's --cwd) | already_in_spec | no change | §8.14 | No `--cwd` was added; step 6 now says the server runs in its private `HOME`. |
| window2-steps.md 15 (env overrides and the shim's environment) | spec_gap, secondary | no change | §8.14 step 5 | Step 5's "the inherited values of the names in the lock's `host_env`" is the mechanism; the tool's override rule is §17.5's: cross-section. |
| w2-env-zonos3.md 8 (settings that depend on the job) | spec_gap, secondary | no change | — | The `/usr/bin/env NAME=value …` head of the server's argv is §17.5's: cross-section. §8.14 step 6 passes `argv[0]` as given, which this relies on. |
| w2-env-zonos3.md 9 (how the CUDA server is started) | spec_gap, secondary | no change | — | §17.5's: cross-section. |
| protocol-messages.md code_sha256: the files covered | spec_change | applied | §8.15 table and the sentence under it | protocol.py:186-190, 1263-1270. The module-level rule now also says "and one another", which the T1 scan allows (relative imports). server_shim's own imports (hostenv, config, credentials) stay uncovered: followups-open.md:64, noted as a code follow-up. |
| gpu-worker-host.md The backend for --host: how a real host picks and builds its adapter | spec_gap | applied | §8.15 "Real TTS adapters" | backends/__init__.py:48-94; gpu_worker.py:694-717. |
| gpu-worker-host.md The contract: TtsAdapter and what the host owns | spec_gap | applied | §8.15 "The TTS adapter contract" | backends/__init__.py:113-231; gpu_worker.py:996-1006. |
| nq-worker-fake.md 11 (§8.3 step 8 and §19: the real NQ adapter contract) | spec_gap | applied | §8.15 "The NQ adapter" | nq_worker.py:214-304, 778-781; faster_whisper.py:585-600. Owner-review marker. §16.2 and §19: cross-section. |
| backend-faster-whisper.md 14 (python -m voxpop_engine.nq_worker imports itself twice) | code_followup | code follow-up | §8.15 | Still the shim at faster_whisper.py:61-73; fix in nq_worker.py or move `AsrAdapter` to backends/__init__.py, then add a real-mode subprocess test (followups-open.md:41). No spec change. |
| chatterbox-patches.md §15.3, §15.12: where the module lives | spec_change, secondary | partly | §8.15 `backends/*.py` row | §8.15 now names `chatterbox_patches.py`; §15.3's path: cross-section. |
| nq-worker-fake.md 1 (§16.1 --placement or §8.2 --device) | spec_change, secondary | partly | §8.2 options table, `--device` row | §8.2's command line is the one built (nq_worker.py:63, 100-128); the row now maps `cpu` to `cpu_int8` and `cuda` to `gpu_fp16`. §16.1, §16.4 and the `nq_placement` values: cross-section. |
| gpu-worker-host.md --host must be a registry.HOSTS key whose models are all tts | already_in_spec | no change | §8.2 | "a §1.1.4 key served by this module; otherwise exit 1" (gpu_worker.py:75-78, 113-116). |
| protocol-loop.md Start-up: PDEATHSIG | already_in_spec | no change | §8.3 step 4 | protocol.py:1400-1413. |
| protocol-loop.md Start-up: start_host and serve | already_in_spec | no change | §8.3, §8.15 | protocol.py:2501-2558. |
| worker-client.md §8.12.2 not_installed | already_in_spec | no change | §8.12.2 | worker_client.py:104-111, 819-828. |
| fault-cuda-incident.md 5 (request ids) | already_in_spec, secondary | no change | §8.4 | `<work item id>:<n>` per dispatch, as §8.4 says. |
| admission.md §10.7.4 the OOM killer's order | already_in_spec, secondary | no change | §8.2 | §8.2's `--oom-score-adj` row (0-1000; GPU processes never get it) matches protocol.py:1534-1551 and worker_client.py:75, 851-852. |
| env-parity.md 1 (no_cuda_context: libcuda mapped, /dev/dxg open, no context) | spec_change, secondary | no change | §8.5 | §8.5's `cuda_initialized` row already uses `torch.cuda.is_initialized()` for torch hosts. §14.7 and §9.7.2: cross-section. |
| host-pool.md shutdown and the host's LOCK_EX (§10.4.6 vs §8.7.8) | spec_change, secondary | no change | §8.7.8 | §8.7.8 already has `shutdown` make no lock call (protocol.py:2403-2426); §10.4.6's text: cross-section. |
| arbiter-core.md Requests: how each kind of cancel ends | spec_gap, secondary | no change | — | §10.4.3's text: cross-section. |
| gpu-worker-host.md voice_unknown fault: "once, as after a restart" | spec_gap, secondary | no change | — | §9.5.3's row: cross-section. |
| gpu-worker-host.md Fake warmup_s is 0.0 | spec_gap, secondary | no change | — | §9.3.3's bullet: cross-section. |
| fault-engine-killed.md hosts' logs can't end with the drain line | spec_change, secondary | no change | — | §9.11 test 6: cross-section. |
| fake-asr.md §9.4 step 6: cancel during the timed wait | spec_gap, secondary | no change | — | §9.4: cross-section. |
| backend-chatterbox.md 2a (§12.5.2: how the take writer builds host_version) | spec_gap, secondary | no change | — | `ready` has no `host_version` field (§8.5), which the take writer's composition relies on; §12.5.2's row: cross-section. |
| take-writer.md §12.5.2 host_version | spec_change, secondary | no change | — | §12.5.2's row: cross-section. |
| take-writer.md §12.5.2 device | spec_change, secondary | no change | §8.9.3 | §8.9.3's `device` row (`cuda:0`, `cpu`, `fake`) is what the writer maps; §12.5.2's row: cross-section. |
| backend-chatterbox.md 7 (a model that renders at another rate fails its load) | spec_gap, secondary | no change | — | The parity adapter's rule (backends/chatterbox.py:354-357) is §15.2's; §8.7.1 stays generic: cross-section. |
| backend-chatterbox.md 14 (progress and cancel through P5's hook) | spec_gap, secondary | no change | §8.8 rule 2 | §8.8 rule 2 covers the generic rules; P5's hook and V2's lack of progress are §15.3/§15.4's: cross-section. Registry note for its owner: registry.py:306-313 still declares `progress` (`synthesize`) and `cancel` `step` for `chatterbox-mtl-v2`, which reports no progress and cancels only between calls (code follow-up). |
| registry.md §8.6 / §15.7 seed: a range and a param | spec_gap, secondary | no change | §8.6 rule 1 | §8.6 rule 1 now says a `seed` ParamSpec is never given in `params`; the ParamSpec's row is §15.7's: cross-section. |
| seeds-nq-text.md §17.7 / §15.5 / §8: inputs to the seed schedule | spec_gap, secondary | no change | — | §17.7: cross-section. |
| seeds-nq-text.md Seed schedule: seed_for accepts the registry's {"min", "max"} as it is | spec_change, secondary | no change | §8.6 | §8.6's ModelInfo `seed` row already has that shape; §17.7: cross-section. |
| backend-faster-whisper.md 3 (§16.2 vs §8.7.1: the warm-up) | spec_gap, secondary | no change | §8.7.1 | §8.7.1's warm-up rule is what the judge follows; §16.2's description: cross-section. |
| backend-faster-whisper.md 4 (§16.3: where the judge's versions come from) | spec_change, secondary | no change | — | §16.3: cross-section. |
| backend-faster-whisper.md 5 (§16.3: gpu_name "as the driver reports it") | spec_gap, secondary | no change | §8.3 step 8 | `nvidia-smi` runs NVML in a child process, so §8.3 step 8's "nothing in start-up calls a CUDA API" holds, and its failure is §8.3 step 8's `backend`; §16.3: cross-section. |
| backend-faster-whisper.md 10 (cancel and progress, cancel: step) | spec_gap, secondary | no change | §8.6, §8.8 | "`load` reports none" follows from §8.6's `progress` row as folded; §16.2: cross-section. |
| nq-gate.md 6 (§16.5 names the causes of not_run but gives no codes) | spec_gap, secondary | no change | — | §16.5: cross-section. The client's later codes `env_not_allowed` and a spawn `internal` (§8.12.2, folded above) fall to `transcribe_failed` (nq.py:52-61). |
| nq-gate.md 9 (§16.5 `qc`: no list of flags exists) | spec_gap, secondary | no change | — | §16.5: cross-section. |
| lease-locking.md §8.10 / §10.3.4: timeouts and lease_timeout | spec_change, secondary | no change | §8.7 | §8.7's `lease_wait_s` bullet now has "one last try at the deadline"; §10.3.4's sentence: cross-section. |
| lease-locking.md C6, within 1.1 s | spec_gap, secondary | no change | — | §10.3.4: cross-section. |
| window2-steps.md 11 (device incidents from processes that aren't hosts) | spec_gap, secondary | no change | §8.12.3 | Uses §8.12.3's CUDA markers as written; §17.5: cross-section. |
| w2-spike-zonos3-cuda.md 6 (sgl-kernel's FA3 exits from C, so the server hung) | spec_gap, secondary | no change | — | §17.5: cross-section. |
| arbiter-hosts.md §10.9.7 vs §8.7.4: where the canary writes | spec_gap, secondary | no change | §8.7.4 | §8.7.4's tmp rule stands (the canary now writes under `<app home>/tmp/canary/`); §10.9.7: cross-section. |
| backend-chatterbox.md 1b (the engine block doesn't reach tts.generate's done) | code_followup | code follow-up | §8.9.3 | gpu_worker.py:615-655 drops `out.engine`; protocol.py:142-145 `DONE_FIELDS` has no `engine` (followups-open.md:43, 45). When it lands, §8.9.3 gains a `tts.generate` field `engine` (object or null: §15.4's block). |
| window1-steps.md 16 (parity_smoke: patch telemetry, hit_token_cap, speech_tokens) | code_followup, secondary | code follow-up | §8.9.3 | Same follow-up as backend-chatterbox 1b. |
| w1-golden.md 4 (hit_token_cap and speech_tokens null in renders.json) | code_followup, secondary | code follow-up | §8.9.3 | Same follow-up as backend-chatterbox 1b. |
| w1-parity-smoke.md 2 (§17.4 the patch telemetry) | code_followup, secondary | code follow-up | §8.9.3 | Same follow-up as backend-chatterbox 1b. |
| w1-parity-smoke.md 1 (§17.4 device memory after the context) | code_followup, secondary | code follow-up | §8.7.1 | `load` creates the context and loads the weights in one call; the optional reading after the context is the gpu_worker owner's (followups-open.md:43). No spec change. |
| backend-chatterbox.md 2b (ready doesn't carry patch_set and adapter_version) | code_followup | code follow-up | §8.5 | backends/chatterbox.py:263-278 returns them; gpu_worker.py:719-737 `build_ready` drops them, so real takes record `patch_set` null (followups-open.md:43, 45). When fixed, §8.5's table gains `patch_set` (string or null) and `adapter_version` (string). |
| protocol-loop.md Follow-up for arbiter-core and worker-client: a host that had to wait | code_followup | code follow-up | §8.10 | worker_client.py:1261-1271 logs it; the arbiter releases only its own sections (arbiter.py:1789-1799), so a host-acquired lease stays held until that OFD's next engine section or the host's exit. Reached only by tests playing the engine. No spec change (§8.10 item 4 describes the host side). |
| registry.md D6: where capabilities/<engine>.json is read from | code_followup | code follow-up | §8.6 | registry.py:411 reads `<repo>/capabilities/`, which doesn't exist; §8.6 states D6's `engine/voxpop_engine/capabilities/` (the code is wrong). Set `DEFAULT_CAPABILITIES_DIR = Path(__file__).resolve().parent / "capabilities"` and ship the JSON with the package. |
| w1-decide.md 1a (capability manifest: the registry reads a folder that doesn't exist) | code_followup | code follow-up | §8.6 | Same as registry D6: until fixed the engine serves §15.8's provisional facts (call 120 s, load 180 s, determinism `not_run`). |
| nq-gate.md 16 (rtf) | code_followup, secondary | code follow-up | §8.9.3 | scheduler.py:945-979 never passes the worker's `rtf` (§8.9.3: `transcribe_s / duration`), so nq.py:613-615 stores wall time over duration, model load and queueing included. Pass `done["rtf"]`. |
| db-schema.md §12.9.1 migrations.app_version | code_followup, secondary | code follow-up | §8.5 | db.py:26 `APP_VERSION = "0.0.0"`; `ready.app_version` is `config.VERSION` ("0.0.1", §8.5). Record `config.VERSION`. |

## Found while folding, not in this section's item list

| What | Outcome | Where | Note |
|---|---|---|---|
| hostenv.md (classified for §5.4.5/§14.8): `PYTORCH_*` settings go to every host but `nq` | applied | §8.2 variable table, `PYTORCH_NVML_BASED_CUDA_CHECK` row | §8.2 said "every host"; hostenv.py:22, 76-77 (`NON_TORCH_HOSTS`) sets it for torch hosts only. The other folds won't reach §8.2's table, so it is corrected here to match. |
| Hosts are run as `<python> -s -m voxpop_engine.<module>` (worker_client.py:841; server_shim.py's docstring too) | not folded | §8.2 command lines | §8.2's command lines show no `-s`; no erratum records it. Left for the owner (harmless: `PYTHONNOUSERSITE=1` has the same effect). |
| `server_shim.py` imports `hostenv`, `config` and `credentials`, which `code_sha256` doesn't cover | not folded (code follow-up) | §8.15 | followups-open.md:64. Either add them to `WORKER_MODULES` and §8.15, or leave the shim's environment code out of the hash on purpose. |

## Check

Status: DONE (2026-12-22). An independent check of the fold above, made after it; this editor is
now the only one editing 08.md.

**What was checked.** Every row marked applied or partly applied (131 + 35) was re-derived from its
erratum and the code, then read against 08.md: true to the code, complete (tables, constants,
examples), consistent with the rest of §8, and in SPEC's style. The code read: `protocol.py`,
`gpu_worker.py`, `nq_worker.py`, `worker_client.py`, `server_shim.py`, `hostenv.py`,
`host_pool.py`, `arbiter.py`, `registry.py`, `faults.py`, `fake_asr.py`, `lease.py` and
`backends/*.py`. The errata read in full: protocol-messages, gpu-worker-host, protocol-loop,
worker-client, host-pool, arbiter-core, arbiter-hosts, server-shim and nq-worker-fake; the others
through their items' code checks, re-run against the code. Every code follow-up was re-judged and
the no-change rows were spot-checked. Mechanical checks: every §n.m reference in 08.md resolves to
a heading; every table has a consistent column count; the ten "*Decided here:*" markers are
unchanged; there are 38 owner-review markers (the folder's 36 was a line count that missed two
split across lines; this check added none).

**Verified as folded.** Apart from the corrections below, the applied and partly applied rows are
true to the code, including the hard ones: the lease model of §8.10 (protocol.py:1602-1757,
2244-2281, 2376-2384; arbiter.py:1683-1798), the writer's guards and progress limiting
(protocol.py:466-536, 1192-1247), the check order of the parser and of `check_ready`
(protocol.py:656-717, 1288-1315), `needs_lease` (gpu_worker.py:412-434, nq_worker.py:573-584), the
client's clocks and hung rules (worker_client.py:631-785, 953-994, 1261-1324), the shim's six
steps (server_shim.py:130-317) and the adapter contracts (backends/__init__.py:48-231,
nq_worker.py:190-304).

**Corrected in 08.md** (23):

| # | Where | What was wrong | Now |
|---|---|---|---|
| 1 | §8.2 command lines; §8.14 command line | no `-s` (the folder's "not folded" row), though every host runs as `<python> -s -m …` (worker_client.py:841), §3.2 shows it, and window 2 runs the shim so (tools/gpu_window.py:5104) | `-s` added, and one sentence on what it does |
| 2 | §8.3 step 9 | a `ready` that can't be built fails with `details.reason` `backend` (gpu_worker.py:1065-1072, nq_worker.py:1020-1027); only the writer's refusal is `ready` | both stated |
| 3 | §8.4, one command at a time | `stop()`'s `shutdown` bypasses the turn too (worker_client.py:13-14, 518-541) | added; a host may also queue a `shutdown` behind a running command, which it then cancels |
| 4 | §8.4 `req_id` bullet | the `<req_id>.r<k>` rule holds only for the voice retry; the `oom` retry sends the same `req_id` again (arbiter.py:1663, 2114-2122), which the client refuses with `bad_request` (worker_client.py:651-653) | an as-built note and a code follow-up (below) |
| 5 | §8.5 check table, `protocol_mismatch` | a first event that isn't `ready` (protocol.py:1293-1294) wasn't listed | added, with a start-up `error` passed through instead (§8.12.2) |
| 6 | §8.6 capability manifest | gave D6's folder without saying the engine doesn't read it (registry.py:411), as §15.8 now does | as-built note |
| 7 | §8.6 `max_chars` | "0: no text limit" would, for a TTS model, refuse every text (protocol.py:955) | an asr model takes no text; its 0 is never checked |
| 8 | §8.7.1 weights | the NQ judge's missing-lock-entry error names no command and has no `fix` (backends/faster_whisper.py:305-308); the parity adapter's always has both (backends/chatterbox.py:138-146) | stated |
| 9 | §8.7.1 `done` | a broken line wrap | rewrapped |
| 10 | §8.7.1 load notes | "a take records the patch set through its recipe": as built it is null, since `build_ready` drops `patch_set` (gpu_worker.py:719-737) | as-built note pointing to §15.3 |
| 11 | §8.7.3 inputs | `details.field` claimed for every `voice_invalid`; the fakes' carry no `details` (gpu_worker.py:336-337, fake_tts.py:529-537) | the parity adapter's only |
| 12 | §8.7.4 example | carried `"lease_wait_s": null`, which the engine never sends (§8.7; worker_client.py:589-593) | dropped |
| 13 | §8.7.5 `done` | listed `model_key` and `model_rev` among the documented fields, which §8.8 rule 1 makes required; `DONE_FIELDS["asr.transcribe"]` (protocol.py:146-149) lacks them and the erratum calls them extra | marked as extra fields the event check doesn't require |
| 14 | §8.9.3 `rss_mb`, `rss_peak_mb` | "the peak since its last command": `unload` doesn't reset `VmHWM` | "since the last of those commands began" |
| 15 | §8.10 item 5 | "once at the start of each leased section": a fallback wait makes many tries (protocol.py:1686-1709) | reworded |
| 16 | §8.11.2, the client's clocks | "the host then answers `lease_timeout` itself" holds only when `lease_wait_s` was given; null waits until cancelled | reworded |
| 17 | §8.12.2 `exited` | "a failure of the engine's own send (such as a broken pipe)": a write to a closed pipe raises nothing (worker_client.py:681-689); only an exception from the send counts (arbiter.py:2069-2075) | reworded |
| 18 | §8.13 intro | "the clock of a leased command starts at `lease acquired`" contradicted §8.11.2's unleased bound before `acquired` | "a leased command's section clock" |
| 19 | §8.13 options | a non-callable callback is `TypeError`; a malformed or reused `req_id` and an over-long line are `bad_request` (worker_client.py:575-611, 635-653) | each case named |
| 20 | §8.14 step 5 | a credential-named `host_env` entry is refused only when the supervisor passes it on (server_shim.py:254-258) | qualified |
| 21 | §8.15 intro | "and one another": `fake_device.py` imports `gpu.py`, and `server_shim.py` imports `hostenv.py`, `config.py` and `credentials.py`, at module level; the T1 scan allows any `voxpop_engine` module (gpu_worker.py:69, 755-786) | "`voxpop_engine`'s own modules" |
| 22 | §8.15 `code_sha256` | the hash covers none of those modules, nor `config.py`, `lifecycle.py` and `envcheck.py`, imported inside functions (protocol.py:1122, lease.py:773, gpu_worker.py:960) | an as-built note and a code follow-up (widens the folder's server_shim row) |
| 23 | §8.15 the NQ adapter | a module without `create_adapter` is `backend_missing` too (nq_worker.py:295-297) | added |

**Calls re-judged.**
- The 18 code follow-ups hold; each was checked again in the code (gpu_worker.py:549-559, 615-655,
  719-737; registry.py:306-321, 411; worker_client.py:94-101 with no caller at start-up;
  server_shim.py:223-230; lifecycle.py:260-266; arbiter.py:1789-1799; scheduler.py, which never
  passes `rtf`; db.py:26; fake_tts.py:469-477). One is re-classed: protocol-messages' "registry
  progress holds call names" is superseded by gpu-worker-host's spec change, which the fold
  applied (§8.6's `progress` row now names calls), so no code change is needed; the premise of
  followups-open.md:65 ("§8.6 says command names") no longer holds once v1.1 is assembled.
- The no-change rows that were spot-checked hold. There are no rejected rows.

**New code follow-ups found by the check.**
- arbiter `_oom_step` (arbiter.py:2114-2122): send the retry as `self._retry_id(r.id)`, as the
  voice retry does (arbiter.py:1907), and update test_arbiter.py:1066, which pins the same id
  twice. arbiter-hosts' erratum records this, but followups-open.md:169 lists "the `oom` retry's
  `_retry_id`" as closed, and it isn't.
- `code_sha256` coverage: `gpu.py`, `lifecycle.py` and `envcheck.py`, besides the folder's
  `hostenv.py`, `config.py` and `credentials.py`.

**Left open.**
- §8.9.3 has no `engine` row, while §15.4 step 6 (folded by another editor) cites §8.9.3 for
  `done`'s `engine`; the row comes with the gpu_worker follow-up (backend-chatterbox 1b).
- `host_unavailable` (§8.13) is the pool's code, and §10 doesn't define the pool's or the
  arbiter's outcome codes yet.
- The 38 owner-review markers stand for the owner.
