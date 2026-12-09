# Done: incident-notes

Built SPEC §10.10.6 (incident notes) and §10.10.7/§7.7 (notices and alerts) into
`engine/voxpop_engine/evidence.py`, on top of the evidence trail.

## Incident notes (§10.10.6)
`IncidentNotes(log_dir, kernel=, record=, lease_log=, windows_events=, notices=, clock=, before_s=)`.
Building it creates nothing.
- **`open(kind, …)`** is §10.9.2 step 1. It:
  - creates `<app home>/logs/incidents/<i_…>/`;
  - writes `incident.json` with every §10.10.6 field, in SPEC order (`INCIDENT_FIELDS`), with
    `outcome` `open` and `ended_at` null;
  - writes `kernel.log`, `gpu-record.jsonl` and `lease.jsonl` at once, plus `host-stderr.txt`
    when given;
  - raises a device incident's alert, once.
- **`IncidentNote`:**
  - `step(step, detail)` and `update(**fields)` (with `host_stderr=` and `canary_audio=`);
  - `add_in_flight(...)`;
  - `finalise(outcome, canary_audio=, collect_events=)`, which brings the evidence up to that
    moment and collects `windows-events.json` (§10.10.3).
- **`incident.json`** is rewritten whole, atomically and fsynced, at every change.
- **The kinds, outcomes, steps and the settle, canary and breaker values** come from §10.9.1 and
  §10.10.6, and are checked.
- **The `kernel.log` filter:** `note_kernel_lines` gives every line from 60 minutes before
  detection to finalisation. Before those come the current boot's earlier lines that contain a
  `KERNEL_KEYWORDS` keyword (`kernel_keyword_line`, any case). If the log is unavailable, the file
  starts with `unavailable: <reason>`.
- **Redaction:** everything in the note is redacted: `incident.json`'s strings, every evidence
  line, the Windows events' messages and failure reason, and the host's stderr. The host's stderr
  is the last 500 lines, reaching back to a `faulthandler` dump; `stacks_dumped` is detected from
  it.

## Notices and alerts (§10.10.7, §7.7)
`NoticeBoard(publish=, ui_clients=, clock=)`:
- **`notify(kind, level, message)`** is a `Notify` and publishes §7.3's `notice` payload.
  - It uses §10.10.7's level for the kinds that table lists.
  - `gpu_paused` and `gpu_wedged` become alerts keyed by the moment.
- **`alert(key, text, title=, message=, ref=)`:**
  - Each key fires once in 24 h.
  - The board keeps the newest 20 of the last 24 h.
  - Each alert is published as a notice carrying its `alert_key`.
  - Titles are at most 63 characters and texts at most 255, redacted first.
- **`alerts()`** returns the AdminStatus list, newest first. It has AlertView's fields plus
  `kind` and `tray`.
- **One surface each:** `tray` is fixed when the alert is raised. It is true while no window is
  open (`ui_clients` is 0) and false otherwise. `gpu_wedged` is always `tray: true` ("always
  shows").
- **`alert_key(...)`** builds §7.7's stable keys: `incident:<id>`, `gpu_paused:<moment>`,
  `gpu_wedged:<moment>`, `host_hung:<host>:<moment>`, `run_finished:<chapter>:<moment>` and
  `overnight:<YYYYMMDD>`. It also builds the added keys `card_shared:<req id>` and
  `lease_wait_long:<req id>`.

## Changes to existing code in `evidence.py`
- `LeaseLog(alerts=, tray_after_s=)`: a production wait that reaches 15 minutes raises its one
  `lease_wait_long:<req id>` alert. Later reminders stay plain notices.
- `collect_windows_events` now always redacts its messages and failure reason, because the file
  exists only in notes.
- `evidence_for(..., notices=)` wires the board into notify, the lease log and `trail.notes`. In
  fake mode the notes' window is scaled by `VOXPOP_FAKE_TIME_SCALE`.
- `EvidenceTrail` gained `notices` and `notes`. All 35 `test_evidence.py` tests still pass,
  unchanged.

## Files
- `engine/voxpop_engine/evidence.py`
- `engine/tests/test_incident_notes.py` (14 tests)

## Tests
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests/test_incident_notes.py`: **14 passed**.
- `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q`: **1528 passed**.
  - Two earlier full runs each had one failure in files other units were writing at the same
    time. `fake_tts.py` failed the hygiene check and was then fixed by its unit. One run each
    failed a different `test_arbiter.py` test (the arbiter unit had no done file yet); both pass
    on their own, the latter 3 times out of 3.
  - Neither of those files imports this module.

**The acceptance test**,
`test_a_note_from_scripted_evidence_has_every_field_no_planted_key_and_one_alert`, scripts a
`cuda_error` on the fake device with a manual clock. The fake kernel log, rolling record, lease
log, Windows events and host stderr each carry planted keys (`sk-ant-…`, `hf_…`, `sk-proj-…`).
It checks that:
- the note has every field and file;
- the evidence covers the right window;
- no planted key, nor any 12-character piece of one, appears in any note file, any published
  notice or any alert;
- the `incident:<id>` alert appears exactly once, through re-raising and re-finalising.

An autouse guard refuses `/dev/kmsg`, the boot id and any process start. Nothing touched the GPU,
the lease, a model or a paid API.

## Decisions
See `docs/build/spec-errata/incident-notes.md`. The main ones:
- "Since start-up" means since the current WSL boot, found from the log's `seq`s.
- The evidence window runs from 60 minutes before detection to finalisation. The note is written
  at detection, so a crash keeps the evidence.
- Everything in a note is redacted.
- The surface (`tray`) is decided by the engine when the alert is raised.
- `incident:<id>` is raised for device incidents only.
- Keys were added for the waits that reach the tray after 15 minutes.

## Follow-ups
- **engine-startup:**
  - `board = NoticeBoard(publish=bus.publish, ui_clients=lambda: bus.ui_clients)`.
  - Pass `evidence_for(..., notices=board)`.
  - AdminStatus `alerts` = `board.alerts()`.
- **The incident procedure (§10.9.2):**
  - `trail.notes.open(...)` at step 1, `note.step`/`update` at each step, and
    `finalise(outcome, canary_audio=…)`.
  - Pass `versions` from the stored `gpu.versions` setting, and `device` using
    `admission.memory_pressure`.
  - Write the `incidents` row, after reconciling §10.10.6's row with §12's table (see the
    errata).
- **The host supervisor:** keep at least the last 500 stderr lines per host for `host_stderr`.
  `protocol.STDERR_TAIL_LINES` is 20 today.
- **The hang, wedge and pause paths:**
  - `board.alert(alert_key("host_hung", at=…, subject=host_key), text)`.
  - `board.notify("gpu_wedged", "error", §10.9.6's text)`.
  - `board.notify("gpu_paused", "warn", text)`, versions_changed included.
- **guard/arbiter:** `card_shared` after 15 minutes of waiting:
  `board.alert(alert_key("card_shared", subject=req_id), text)`.
- **Launcher (`VoxPop.cs` `ShowAlerts`):** when an alert has `tray`, show it exactly when `tray`
  is true, instead of checking `ui_clients` at poll time. Keep the current rule for engines that
  don't send `tray`.
- **UI:** an in-app toast for every alert notice it receives live. A `gpu_wedged` alert also shows
  from the tray.
- **§13:** a retention rule for `logs/incidents/`, which no section sets.
- **M1b:** `run_finished` and `overnight` alerts through `alert_key` and `board.alert`.
