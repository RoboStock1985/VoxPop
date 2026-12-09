# Errata: incidents-procedure (SPEC §10.9.1–§10.9.4, §10.9.7)

Decisions made while building `engine/voxpop_engine/incidents.py`. Claude made them while the owner was away ("make sensible decisions without asking - we can always fix later"). The owner should review them.

## §10.9.1 Records

- **`host_died` inside a section.** §10.9.1 says `host_died` is a device incident only when the host had initialised CUDA. §8.12.2 says an `exited` host inside a section is treated as a device incident, as `cuda` is.
  - **Decision:** it is a device incident when the host had initialised CUDA *or* it died inside a lease section (`is_device_incident`). A GPU command may have made the context before the engine heard of it, so the section is the safe side.
- **A `host_died` that isn't a device incident** (no CUDA context, outside a section) gets its record (id, note, row) and ends at once as `recovered_by_itself`. No procedure runs: no GPU memory is involved, and no command was in flight, since commands are only sent inside sections.
- **Other fatal errors.** §8.12.1 has fatal codes besides `cuda` (`lease_error`, and `internal` before `ready`). §10.9.1 names only `cuda` for `cuda_error`.
  - **Decision:** any other fatal error is recorded as `host_died`, because the host exits after it (`classify`).
- **The `incidents` row.** §10.10.6 says the row holds `id, kind, device_incident, detected_at, ended_at, outcome, host, model_key` and the note directory's path. §12.4.6's table (the one migration 1 built) has other columns. The incident-notes unit left this to this unit.
  - **Decision:** follow §12's table, which exists (`incident_row`, `DbIncidentRows`):
    - `opened_at` = `detected_at`, `closed_at` = `ended_at`, `state` = the note's `outcome`, `host_key` = `host`;
    - `summary` is a one-line sentence per kind;
    - there is no path column: the directory is found from the id (§12.4.6 says so);
    - `kernel_log` is `captured` (the note's `available`), `unavailable`, or `fake` when fake workers raised it;
    - `work_items_json` holds the items in flight at detection, and `quarantined_json` those quarantined;
    - `proceed_unproven_json` is the union of the apps with a remembered choice in force and the apps a section ran beside (the card's `proceed_while_loaded` keys and `used_unproven`);
    - the owner's `notes` column is never overwritten.
  - **`device_incident` has no column.** It follows from `kind`, except for `host_died`, where the note's `incident.json` has it.
- **Every record gets a row** (§10.9.1: "Every record gets … a row"), not only device incidents (§12.4.6 says "one row per device incident"). `hung`, `stuck_host`, `settle_failed` and `canary_failed` records get rows too, so the incidents list shows them.

## §10.9.2 Procedure

- **Where steps 1–6 run.** They run inside the arbiter's incident hook, with the failing section still holding the lease. The hook then returns, and the arbiter's release of that section *is* step 7's release ("the lease is released during the back-off"). Steps 7–8 run in a task (`vp-incident`).
  - When no section was running (an idle host died, `Detected.in_section` false), the procedure takes the lease itself through the `LeasePort` and releases it at step 7, or at a breaker trip.
- **The note's steps.** Each step is written as it happens:
  - `admission_stopped`, with the lease's handling (`kept`, or `taking`);
  - `host_stop_sent` for each live host when its teardown starts, and `host_reaped` when it is gone;
  - `settle`;
  - `requeued` or `quarantined` for each item;
  - `breaker`, always: its detail gives the breaker that tripped (or null), `k`, the burst count, whether VoxPop was unattended and B3's command count;
  - `backoff`;
  - `canary`, then `resumed`.

  There is no step for the lease, so taking it shows in `admission_stopped` and in the note's `lease` field.
- **A host that can't be confirmed gone.** A reap that reports `stuck`, or raises, ends the procedure as `stuck_host`, which wedges the lane (§10.9.6), because settle can't be trusted while a process may still hold the card.
- **A settle that fails to run** (an exception, not a result) counts as `not_measurable`, which is §10.9.5 step 6's treatment of memory that can't be read. The procedure goes on.
- **A settle failure or a stuck host** opens its own record (`settle_failed` or `stuck_host`, not a device incident) and finalises it and the open device incidents as `wedged`.
  - The lane is wedged and the lease stays held: the arbiter keeps a wedged section's lease, and a lease the procedure took is never released.
  - It raises the `gpu_wedged` notice with §10.9.6's words.
  - `incidents-settle` owns the rest of §10.9.5–§10.9.6 (the settle itself, `gpu.wedged_at`, the next start).
- **Incidents that overlap.** A new device incident during an earlier one's back-off or canary wait replaces that recovery. Both stay open and reach the same end state: one canary pass finalises both as `recovered`. The procedure keeps a list of open incidents.
- **The canary hits a GPU error.** A device incident while the canary runs is the canary's failure. The earlier incidents get `canary: fail` ("The test line hit a GPU error (i_…)"). The new incident's own procedure then ends at B3, since the canary was command 1, so the lane pauses (`breaker`).
  - No separate `canary_failed` record is made in that case: the device incident's record covers it.
- **Lane messages.** `recovering` says "Recovering from a GPU error", then "Recovering from a GPU error: a test line runs in 30 s", then "A test line runs before the next GPU work", then "Running a test line after a GPU error".
- **After the back-off with no GPU work queued,** the lane stays `recovering` with `canary_pending`, until a request arrives and its canary passes. Nothing runs before the canary.
- **Fake time.** `scale` (the fake time scale, §9.6.5) scales the back-off, the breaker windows and "unattended", like the evidence trail's windows.

## §10.9.3 Infrastructure attempts and quarantine

- **`infra_incidents` against `infra_attempts`.** §10.9.3 and §10.11.2 name the work-item column `infra_incidents`; §12's table has `infra_attempts`, plus `incident_ids_json`.
  - **Decision:** they are the same count. `WorkItems.requeue` and `quarantine` raise it by one and add the incident id in one transaction (§12.6.2's `dispatched → queued` and `dispatched → quarantined`). The note's `in_flight` keeps §10.10.6's name.
- **In flight** means the item's *own* command was sent (`detected_from`). A crash during one of the arbiter's lifecycle steps for it (its model's load) doesn't count against the text, because the load didn't involve the text. B3 still catches a model whose load keeps crashing.
- **The quarantine reason.** `error_code` is `suspected_crash_trigger`. `error_message` is SPEC's sentence ("Suspected crash trigger: in flight at two GPU incidents (i_…, i_…)"), then "Engine: <key>." and "Text: “<first 80 characters>”".
  - The excerpt is NFC, cut at 80 code points (§1.4.1), with each run of white space shown as one space.
- **"The owner can retry it; one more incident quarantines it again at once."** §12.6.2 makes `quarantined` final ("trying again after a final state makes a new item").
  - **Decision:** the retry is a new item (with `parent_item_id`) that carries the count and the incident ids. Then "count ≥ 2 → quarantine" quarantines it at its next incident. `MemoryWorkItems.retry` models this, and the scheduler's database version should do the same.

## §10.9.4 Breakers

- **Windows** are by `detected_at` (wall clock) and include both ends: an incident exactly 10 minutes before counts for B1.
- **Order.** When more than one breaker trips, the note records the first of B1, B2, B3. The note has one `tripped` value.
- **B3 against quarantine (a conflict).** The requeued item goes back "in its old place", so after the canary it is the next request: command 2. Its second crash is then always within B3's first 5 commands, so B3 would pause the lane every time an item is quarantined. That contradicts §10.9.3 ("the item is quarantined … and the queue carries on") and §10.11.2 test 4 ("the next item runs").
  - **Decision:** an incident that quarantines its item in flight doesn't trip B3. Two failures on identical inputs are the evidence that the item caused it (§10.9.3's own reasoning), not "a fault the restart didn't clear".
  - B1 and B2 still apply. Overnight (unattended), B2 still pauses at the second incident in an hour, quarantine or not, as §10.9.4 intends.
  - The next canary starts a new B3 watch, so a card that is really faulty still trips B3 on the next item, or B1 on a burst.
  - The `breaker` step's detail records `item_quarantined`.
- **B2 "while unattended"** is judged at the incident that would trip it: ≥ 2 device incidents in the last 60 minutes, and no state-changing UI request in the last 15 minutes. The first incident may have been attended.
  - "No request in the last 15 minutes" means `now − last_user_action_at ≥ 900 s`. No action since start counts as unattended.
- **B3's restarts** are the ones that run a canary:
  - incident recovery;
  - a resume from sleep;
  - the owner resuming after a breaker, a failed canary or the engine start's reasons (§10.9.9).

  B3 counts from the canary (command 1) and watches the GPU commands until 5 have ended. An owner resuming a plain pause (no canary owed) isn't a restart, because that would make B3 trip on a single incident with no back-off.
- **What counts as a GPU command:** a section that sent one of the requests' own commands (the arbiter's `on_section` with an outcome of `done`, `error`, `cancelled` or `exit`). The arbiter's lifecycle steps (a model's load, an unload) don't count, so the canary's load and its `tts.generate` together are command 1.
- **While paused after a breaker or a failed canary,** the lane's `canary_pending` is false, because the arbiter ties the flag to `recovering`. The procedure keeps `canary_owed`, and `resume()` runs the canary first.

## §10.9.7 Canary

- **The trigger** is the first ordinary request in §10.5.3's order that names a model (`ArbiterCanary`). The arbiter has no arrival hook, so it is polled every 0.25 s.
  - The TTS canary takes the trigger's `model_key`, `voice_key` and `language`, with `params: {}` and seed 1.
  - A `load` or `unload` trigger gets the canary of its model's task, from the registry.
- **A fresh host.** `CanaryPort.run(request, fresh_since=…)` must use a host started after the event. The procedure stopped every host at step 3. For an owner resume or a sleep resume, the port's `fresh` hook (the pool's) tears down a host started before then.
- **The TTS pass** applies SPEC's checks in order: it decodes; its samples are finite; it lasts ≥ 0.5 s; its RMS is ≥ −50 dBFS (§1.4.1, no sine correction, over every channel).
  - The audio is kept as `canary.flac` (24-bit) in each open incident's note directory, and in the `canary_failed` record's. The host's `canary.wav` is then deleted, so it is never a take.
  - Audio that doesn't decode, or has samples that aren't finite, can't be written as FLAC, so the note keeps only the reason.
- **The GPU `nq` canary with no take that passed NQ yet.** §10.9.7 doesn't say what happens then. **Decision:** it transcribes a generated quiet 220 Hz tone and passes when the command completes, whatever the transcript, and the reason says so. Without this, a fresh install could never get past its first canary.
- **A canary that fails** opens a `canary_failed` record (its note gets the canary object and audio) and finalises the open incidents as `paused_canary`. The lane gets `end_recovery()` and then `pause("canary_failed")`, and a `gpu_paused` notice is raised. There is no automatic retry: `resume()` runs it again first.
- **A canary that is cancelled** (the engine shutting down) is neither a pass nor a fail: it stays owed, and the lane stays `recovering`. The owner's `resume()` starts it again.
- **`resume()` and `require_canary()` while a recovery is running** start no second canary. The running recovery's canary comes first. A sleep resume during a recovery only moves `fresh_since` later, so the canary's host must have started after the resume.
- **A canary after the owner resumes** (with nothing open) adds `owner_action`, `canary` and `resumed` steps to the notes that ended paused. It doesn't overwrite their `canary` object or `canary.flac`, so the failed canary's evidence is kept.
- **"Its own section (`canary`)".** The lease purpose `canary` for the canary's section belongs to the arbiter. That is a follow-up for `arbiter-hosts`, and `CANARY_SECTION` names it.
