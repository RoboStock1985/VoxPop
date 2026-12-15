# Errata: views

- **§6.16 GpuStatus vs §10.5.6's status object.** The two differ in shape (`lease.state`/`waiters`,
  `guard.state`, `lane` as a LaneView, `hosts[].host_key`/`fake`/`env_key`/`bound_s`, `device.name`/
  `sampled_at`, `incidents.last_id`, `tier` as a string, `kernel_log`). Decision: `gpu_status_view`
  maps the arbiter's §10.5.6 dict into §6.16's shape; what the arbiter doesn't carry (device name,
  host `env_key`/`fake`/`bound_s`, NQ placement, last incident id, kernel log) is passed in and is
  null when not given. Guard apps' `vram_mb` is null (the arbiter's guard status has none);
  `decision` is `proceed_unproven` when the app is remembered, else null.
- **`lease.state` values** aren't listed in §6.16/§10. Decision: `free`, `ours`, `other`, `waiting`.
- **Model `loaded_at`** in `hosts[].models[]`: the pool gives `last_used_at` per model and
  `loaded_at` per host. Decision: the host's `loaded_at` is used for each model.
- **WorkItemView `priority`** has three names, §10.5.2 four classes. Decision: `recovery` and
  `interactive` -> `interactive`, `production` -> `normal`, `background` -> `background`.
- **WorkItemView `wait`** has no stored `holder`, `since` or `eta_s`. Decision: `reason` is the
  row's `wait_reason`, `since` its `updated_at`, `holder`/`eta_s` come from optional arguments, else
  null. `progress`/`eta_s` aren't stored, so they are arguments (null by default).
- **SegmentView `engine_key`/`model_key`/`voice`** ("the line's current recipe"): segments store no
  recipe. Decision: the newest non-cancelled `generate` item's engine/model (voice: its `voice_id`,
  else the M0 preset `{"preset":"default"}`), else the newest take's recipe; null with no history.
  `last_error` is the newest generate item's error when it is failed or quarantined.
- **Voice object (6.9)**: `{"preset": key}` for a preset voice (recipe's `provider_voice_id`),
  `{"voice_id": id}` otherwise; null when the recipe has none.
- **TakeView `audio_state`**: `missing` for file_state missing/corrupt/purged, else `present`.
  `mock` is read from the recipe or QC JSON (no column exists), false when absent.
- **TakeView `nq.check_state`** is from the newest `check` work item of the take (waiting ->
  `queued`, dispatched -> `running`, quarantined -> `failed`, cancelled -> null).
- **WorkSummary `attention`** counts quarantined and `check_before_resend` items; hung/wedged lanes
  show in the lane view, not in the count.
