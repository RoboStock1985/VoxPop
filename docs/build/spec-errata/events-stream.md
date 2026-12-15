# Errata: events-stream

- **§7.2 / §7.3 routing of `segments.delta` and `take`.** The SPEC doesn't say how the bus knows which
  topics cover a line. Decision: the publisher's `topic` is the line's class topic (`booth`, later
  `chapter:<id>`, `lab:<id>`); the bus adds `segment:<line id>` itself. At each flush a stream gets a
  change under `segment:<id>` if subscribed to it, else under the class topic if subscribed. A `take`
  goes to streams subscribed to `booth` or `segment:<take.segment_id>`; in M0 every line is a Booth
  line, so a take is not checked for being a Booth take (M1b: chapter takes need a check).
- **§7.2 "applies from the next flush".** Deltas are merged once, globally, and fanned out at each
  250 ms flush using each stream's topics at that moment. So a `PUT` takes effect at the next flush
  with no per-stream bookkeeping. Cost: a delta first appears up to 250 ms after publish.
- **§7.2 Lab topics.** No Lab run exists before M4, so any well-formed `lab:` topic is 404.
- **§7.2 65th topic.** Decided as 400 `bad_request` (details `field: topics`), checked before existence.
  Topics are de-duplicated before counting.
- **§7.1 `bye`.** SPEC says "shutdown begins". Decided: `Engine.request_shutdown` calls
  `events.close()`, which queues `bye` and ends every stream after it (also needed so uvicorn's
  graceful shutdown doesn't wait on open streams). `close()` is idempotent; `stop_services` still calls it.
- **§7.3 `gpu` cadence.** The route builds a `gpu` event per stream when none was delivered for 10 s
  (`GPU_TICK_S`). The "every 2 s while a host is alive or the GPU lane is busy" part is for the GPU
  publishers (routes-gpu / arbiter), not done here.
- **§7.1 `ui_clients`.** Counts streams not opened by the launcher header (cookie sessions, and the
  `dev` owner when auth is disabled).
- **§7.1 frame safety.** Every string in a frame passes `redact_text`, and NaN/Infinity become `null`,
  as a second defence behind the publishers.
- **§7.4 notice `count`.** The first notice carries `count: 1` (unless the publisher set one); the
  held one carries the number of repeats (5 identical: 1 at once, then `count: 4`).
