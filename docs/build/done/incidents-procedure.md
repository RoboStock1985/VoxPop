# Done: incidents-procedure

**Built.** SPEC §10.9.1–§10.9.4 and §10.9.7 (device incidents: records, the ordered procedure, quarantine, breakers B1–B3 and the canary) in `engine/voxpop_engine/incidents.py`. It is a state machine that reaches the engine only through ports, so `arbiter-hosts` wires the real pool and arbiter.

## What the module has
- **Records (§10.9.1).**
  - `KINDS`, `is_device_incident`, `classify(outcome)`, `summary`.
  - `Detected`: what is known at detection.
  - `detected_from(flight, outcome, request=…)`: builds a `Detected` for the arbiter's `on_incident` hook.
  - `IncidentProcedure.record(kind, …)` and `finish(…)`: records of the other kinds (`hung` and so on).
  - Every record gets an id, its note (`evidence.IncidentNotes`) and a row: `incident_row`, then `DbIncidentRows` (an upsert into §12's `incidents`) or `MemoryIncidentRows`.
- **The procedure (§10.9.2):** `IncidentProcedure.handle(detected)` runs steps 1–6 inside the arbiter's hook, with the failing section's lease held:
  1. `begin_recovery`, and the note opened;
  2. the lease kept; for an idle host that died, it is taken through `LeasePort.take`, and a foreign holder delays the rest;
  3. every GPU host stopped and reaped, one at a time;
  4. settle, through a port. A failure, or a host that won't die, opens a `settle_failed` or `stuck_host` record and wedges the lane. The lease stays held, and a `gpu_wedged` notice is raised with §10.9.6's words;
  5. each item in flight requeued or quarantined;
  6. the breakers. A trip calls `end_recovery()`, then `pause("breaker")`, releases the lease and raises a `gpu_paused` notice.

  The hook then returns, and the arbiter's release is step 7's. Steps 7–8 run in a `vp-incident` task:
  - 7: back off 30 s × 2^(k−1), at most 900 s (`backoff_s`);
  - 8: the canary is pending until the next GPU request.

  `phase` shows where the procedure is. Incidents that overlap share one end state: one canary pass finalises them all as `recovered`.
- **Quarantine (§10.9.3).**
  - `in_flight_action`: count 1 requeues; 2 or more quarantines.
  - `Quarantine`: SPEC's reason, with the engine and an 80-character excerpt in the message.
  - `WorkItems` is a port. `MemoryWorkItems` has `retry`, which carries the count so the next incident quarantines the item again at once.
- **Breakers (§10.9.4).** `Breakers` keeps the device incidents' `detected_at`; its windows include both ends.
  - B1: 3 within 10 minutes.
  - B2: 2 within 60 minutes while unattended (`is_unattended`: 15 minutes with no UI action).
  - B3: an incident within the first 5 GPU commands after a canary-bearing restart, the canary being command 1. Commands are counted by `on_section`, which skips the arbiter's lifecycle steps.
- **Canary (§10.9.7).**
  - `canary_request`: the trigger's model, voice and language, with `CANARY_TEXT`, seed 1 and `params: {}`, as class `recovery`.
  - `check_tts_canary`: decodes, finite, ≥ 0.5 s, RMS ≥ −50 dBFS. It returns the FLAC for `canary.flac`, and the host's WAV is deleted afterwards.
  - `check_asr_canary` and `transcript_of`; when no take has passed NQ, it transcribes a generated quiet tone (`write_probe`).
  - A pass ends the recovery. A failure opens a `canary_failed` record, pauses the lane (`canary_failed`) and notifies.
  - `resume()` (the owner) and `require_canary()` (a sleep resume) run an owed canary first.
  - `ArbiterCanary` is the `CanaryPort` over a `GpuArbiter`.
- **GPU status:** `status()` gives §10.5.6's `incidents` object.

## Files
- `engine/voxpop_engine/incidents.py` (new)
- `engine/tests/test_incidents.py` (new, 24 tests)
- `docs/build/spec-errata/incidents-procedure.md`

## Acceptance: met
- **§10.9.2's steps in order:** `test_a_cuda_error_walks_the_steps_in_order`. One trace across every port checks:
  - recovering;
  - the dead host reaped, then the live one stopped and reaped;
  - settle;
  - the item requeued (`infra_incidents` 1);
  - the back-off at 30 s;
  - canary pending, then the canary run;
  - `end_recovery`.

  It also checks the note's steps, all fields, `canary.flac` and the row. The lease is never taken or released by the procedure, because the section holds it.
- **Quarantine at the second incident:** the same item, at a second incident, is `quarantined` with both incident ids, its engine and its excerpt, and the queue carries on. A retried item is quarantined again at its next incident.
- **Each breaker at its threshold.** As functions and through the procedure:
  - B1 trips at the third incident within 10 minutes, not with 601 s between the first and third.
  - B2 trips at the second within the hour only while unattended.
  - B3 trips on a GPU error during the canary and on the 5th command after a restart, but not on the 6th.
- **Also tested:**
  - idle host death: the lease is taken before anything else and released for the back-off;
  - settle failure and a stuck host: wedged, lease kept;
  - canary fail, error and cancel, then the owner's resume;
  - a `host_died` without CUDA: recorded only;
  - rows in the real `incidents` table.
- **With the real `GpuArbiter`:** stub hosts, a real lease client on the test's directory and `ArbiterCanary`. The hook runs with the lease held, the lease is released during the back-off, the canary goes before the queued request, and no send happens outside its section.

## Tests (2026-12-09)
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_incidents.py`: **24 passed** (about 5 s), stable over 5 runs in a row.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: **1886 passed, 1 failed**.
  - The failure is `tests/test_hygiene.py`. It flags two untracked files from other units, which this unit may not edit: `setup/make_icon.py:311` (icon-mark) and `ui/src/kit/fields.tsx:130` (kit-buttons-fields). My files pass it.
  - One earlier `-x` run also failed `tests/test_fake_device.py::test_concurrent_processes_append_whole_lines`, which asserts that racing processes overlap and is timing-dependent. It passed in both full runs afterwards.
- pyflakes and mypy (`--platform linux --check-untyped-defs`) are clean on both files. mypy also checks that `GpuArbiter` satisfies `LanePort`.
- Nothing touched the GPU, the real lease directory, a model or a paid API.

## Decisions
They are all in `docs/build/spec-errata/incidents-procedure.md`. The main ones:
- **B3 against quarantine.** An incident that quarantines its item doesn't trip B3. Otherwise a requeued item's second crash, always command 2 after the canary, would pause the lane every time, against §10.9.3's "the queue carries on". B1 and B2 still apply.
- **`host_died`** is a device incident when CUDA was initialised or the host died inside a section (§8.12.2). Other fatal errors count as `host_died`.
- **The row** follows §12's table: `opened_at`, `closed_at`, `state`, `host_key`, and `kernel_log` as `captured`, `unavailable` or `fake`. Every record gets one.
- **`infra_incidents`** is §12's `infra_attempts` plus `incident_ids_json`. Only an item whose own command was sent is "in flight".
- **The quarantine `error_code`** is `suspected_crash_trigger`. A retry is a new item that carries the count.
- **B2** is judged at the second incident. **B3** counts from canary-bearing restarts only.
- **A canary that crashes** trips B3 and needs no separate `canary_failed` record. The NQ canary has a fallback probe. A cancelled canary stays owed.
- **A settle that raises** counts as `not_measurable`. **A reap that raises** counts as stuck, and wedges.

## Follow-ups
**Dependencies' follow-ups for this unit**
- From `arbiter-lane`:
  - **Done:** `begin_recovery`, the canary as a `recovery` request, `end_recovery` on a pass, and `end_recovery` then `pause("breaker")` on a trip.
  - **Done:** a settle failure wedges, and the procedure raises `gpu_wedged`.
  - **Done:** `require_canary(message)` exists for the sleep resume. **Left for `incidents-settle`:** calling it with "Checking the GPU after sleep".
  - **Left for `arbiter-hosts`:** wiring the note's `card` as `card=arbiter.card_record`.
- From `incident-notes`:
  - **Done:** `notes.open` at step 1, `step`/`update` at each step, `finalise(outcome, canary_audio=…)`.
  - **Done:** the `incidents` row, reconciled with §12.
  - **Done:** the `gpu_paused` and `gpu_wedged` notices.
  - **Left for `arbiter-hosts`:** `versions` and `device` (with `admission.memory_pressure`). They are context providers here.
  - **Left:** the `host_hung` alert for the hang path, and the host supervisor's 500 stderr lines for `Detected.host_stderr` (`host-pool`/`arbiter-hosts`).

**For `arbiter-hosts`**
- **The hook:** `on_incident=lambda f, o: proc.handle(inc.detected_from(f, o, request=<the request by f.request_id>, cuda_initialized=…, stopped_by_owner=…, pid=…, host_stderr=…))`. Chain `proc.on_section(record)` into the arbiter's `on_section`, which also feeds the lease log.
- **The procedure's arguments:**
  - `lease=`: a `LeasePort` over the `LeaseClient` with an engine OFD, for the idle-host path (`take` waits on a `vp-lease` thread).
  - `hosts=`: the pool (`gpu_hosts`, `send_stop`, `reap`), never taking the lease under the incident's hold.
  - `canary=ArbiterCanary(arbiter, fresh=<pool: tear down a host started before since>)`.
  - `rows=DbIncidentRows(db)`.
  - `card=arbiter.card_record`, `lease_status`, `device`, `versions`, `last_user_action` (§6), `nq_audio`, `wsl_apps` and `quarantined_items`.
  - In fake mode, `scale=fake_device.time_scale(env)` and `fake=True`.
- **An idle host's death** (outside a section): `proc.handle(Detected(kind="host_died", in_section=False, cuda_initialized=…))`. Deduplicate it against the arbiter's own hook.
- **The TTS canary in a fresh host needs its voice prepared.** `CanaryPort.run` should send a `recovery` `voice.prepare` first when the voice isn't cached.
- **The canary section's lease purpose** is `canary` (`CANARY_SECTION`).

**For `incidents-settle`**
- Implement the settle port, `async (incident) -> SettleResult`. Before readings come from the time before detection.
- Extend `_wedge` with `gpu.wedged_at` and the next start's `wedged_previous_run`.
- §10.9.8: tear down the hosts, then call `proc.require_canary("Checking the GPU after sleep")`.
- §10.9.9: set `proc.canary_owed = True` at start when needed, and seed `Breakers(history=…)` from the last hour's device-incident rows. For `host_died`, read `incident.json`'s `device_incident`.

**For `scheduler-items`**
- `WorkItems` over the database: `requeue` (`dispatched → queued`, keeping `seq` and `attempt`, `infra_attempts` + 1, the id appended) and `quarantine` (with `error_code`/`error_message` from `Quarantine`, `finished_at`).
- A retry carries `infra_attempts` and `incident_ids_json`.
- A `GpuResult` whose outcome is an incident is the procedure's: don't fail the item. Resubmit a requeued item with its original `enqueued_at`.

**For `routes-gpu`**
- `lane/resume` calls `proc.resume()`, with 409 when the lane is wedged or not paused.
- The GPU status's `incidents` is `proc.status()`.

**For other units:** `icon-mark` and `kit-buttons-fields` should reword the comments `test_hygiene` flags.

**Owner, to confirm**
- B3 doesn't trip when the incident quarantines its item.
- The NQ canary's probe fallback.
- Every record kind gets an `incidents` row.
