# Errata: incident-notes (SPEC §10.10.6, §10.10.7, §7.7)

Claude made these decisions while the owner was away ("make sensible decisions without asking"). The owner should review them.

## §10.10.6 Incident notes

- **"Every line since start-up containing …" means since the current WSL kernel boot.**
  - The boot is found from the kernel log itself. One boot's `seq`s keep rising, so walking back
    from the newest line, the boot starts after the first `seq` that doesn't fall.
  - This covers at least as much as "since the engine started". Keyword lines that a crashed
    earlier engine run wrote in the same boot stay in.
  - Lines from an earlier boot appear only inside the 60-minute window.
- **The keyword match** is a substring match on the message, ignoring case, so `NVIDIA …` counts
  too.
- **"The last 60 minutes" of the rolling record and the lease log** use the same window as
  `kernel.log`: from 60 minutes before detection to when the note is written.
  - `gpu-record.jsonl` merges what the note already holds with the record's memory. Lines from
    before detection that memory has since dropped stay in the note.
  - `lease.jsonl` is re-read from the daily lease files.
- **When the note is written:**
  - **At `open`, step 1:** `incident.json`, `kernel.log`, `gpu-record.jsonl` and `lease.jsonl`
    (and `host-stderr.txt`, when given) are written at once, because WSL may go down next.
  - **At each step:** `incident.json` is rewritten whole, atomically and fsynced.
  - **At `finalise`:** the evidence is rewritten up to that moment, and `windows-events.json` is
    collected. Until then `windows_events` is `not_run`, and `collect_events=False` leaves it so.
  - **Again later:** finalising a second time is allowed, for an owner action after `wedged`
    (→ `released_by_owner`). It sets `ended_at` again and refreshes the evidence.
- **The kernel log is read once more each time the note is written**, so the incident's own
  kernel lines (an Xid, say) are included.
- **An unavailable kernel log:**
  - `kernel.log`'s first line is `unavailable: <reason>`, followed by any lines already on disk,
    because the reader may have stopped partway through the run.
  - A reader that was never started, or isn't wired, also counts as `unavailable: <reason>`.
- **Everything in a note is redacted** (§5.4.3 lists "Incident notes: redacted"), not only
  `error` and `host-stderr.txt`. That covers:
  - every string in `incident.json`;
  - every kernel, record and lease line;
  - the Windows events' messages and failure reason. `collect_windows_events` now always
    redacts, since its file exists only in notes.

  Text is redacted first and cut afterwards, so a cut never leaves part of a key behind.
- **`host-stderr.txt`, "including any `faulthandler` dump":**
  - It holds the last 500 lines. If the last dump started before them, it reaches back to the
    dump's first line, up to 1,000 lines in all.
  - `stacks_dumped` comes from the text (a `faulthandler` header) unless the caller sets it.
- **Values not known yet:**
  - `error`, `lease` and `settle` are null.
  - `canary` is `{"result": "not_run", …}` and `breaker` is `{"tripped": null, "backoff_s": null}`.
  - `device` has null figures and `memory_pressure` false, and `card` is empty.
  - `versions` is `{}`, and `steps` and `in_flight` are `[]`.

  Object fields keep exactly §10.10.6's sub-fields (extra keys are dropped), and enum values are
  checked. `text_excerpt` is cut to 80 characters (§10.9.3).
- **`device_incident` follows §10.9.1:**
  - `host_died` needs the caller's flag (did CUDA initialise?).
  - A flag that contradicts the kind is refused.
- **`versions`** is passed in: the stored `gpu.versions` record. It isn't queried afresh, because
  a fresh `nvidia-smi.exe` call could hang on a wedged card.
- **Fake mode:** the 60-minute window is scaled by `VOXPOP_FAKE_TIME_SCALE`, like the record's
  memory.
- **Not decided here:** the `incidents` row. §10.10.6 names `detected_at`, `ended_at`, `outcome`
  and the note's path. §12's table instead has `opened_at`, `closed_at` and `state`, has no path
  column, and has `kernel_log` in `captured|unavailable|fake`. This unit writes no database row,
  so the incident-procedure and database units must settle it.

## §10.10.7 and §7.7 Notices and alerts

- **One surface each.** The engine decides once, when the alert is raised. AlertView gets two
  extra fields (adding fields is a minor change):
  - `kind`;
  - `tray`: true when no app window was open (`ui_clients` 0), so the launcher shows it; false
    when one was, so only the UI does.

  Otherwise the launcher's poll and the UI's connection can race and give two notifications or
  none: an alert raised just before a window opens would reach neither. If `ui_clients` can't be
  read, `tray` is true.
- **`gpu_wedged` always shows:** its `tray` is always true. With a window open, both the tray and
  the UI show it. This is the one exception to one surface, as SPEC §4 has it.
- **`incident:<id>` is raised only for device incidents**, at the moment the note opens. §10.10.7
  says "a device incident is detected", while §7.7 says "an incident opened". The other kinds have
  their own alerts (`host_hung`, `gpu_wedged`, `gpu_paused`), so one event never gives two alerts.
- **Once per key:** a key already raised in the last 24 h is ignored, both the alert and its
  notice. Alerts live in memory only, since §6.6 builds AdminStatus from memory.
- **The waits that reach the tray "after 15 minutes of waiting"** (`card_shared`,
  `lease_wait_long`) have no §7.7 key.
  - Added the keys `card_shared:<req id>` and `lease_wait_long:<req id>`.
  - Each waiting request gets one alert, once its wait reaches 15 minutes (scaled in fake mode).
    Later 15-minute reminders stay in-app notices.
  - The lease log raises it when built with `alerts=` (`evidence_for(..., notices=)` does this).
- **`gpu_paused` reasons:** §7.7 lists a breaker or a resume from sleep, and §10.10.7 lists
  breaker, canary_failed, oom, versions_changed and lease_problem. Took the union: every
  `gpu_paused` notice becomes the alert `gpu_paused:<YYYYMMDD-HHMMSSZ>`.
- **`NoticeBoard.notify(kind, level, message)`:**
  - It uses §10.10.7's level for the kinds that table lists.
  - It turns `gpu_paused` and `gpu_wedged` into alerts keyed by the moment.
  - A second one in the same second becomes a plain notice, so its message isn't lost.
  - `incident` and `host_hung` need an id or a host key, so they go through `alert`.
- **Texts:**
  - Each kind has a default title of at most 63 characters (e.g. "GPU error: VoxPop is
    recovering").
  - The incident alert's text is "<what happened> VoxPop has stopped GPU work and is
    recovering.", and its notice adds the error message.
  - The notice `count` is always 1; collapsing repeats is §7.4's event stream's job.
- **§4's launcher wording** (`notifications` with `id`, `kind` and `message`, and the highest `id`
  shown) conflicts with §6.6/§7.7's `alerts` (AlertView, keys). Followed §6.6/§7.7. The launcher
  already reads `alerts` and falls back to `notifications`.
