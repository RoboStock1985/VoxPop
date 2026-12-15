# Errata: events-coalesce

- **§7.8 (fake clock, §9).** The bus read `time.monotonic()` and the loop's `call_later`
  directly, so no fake clock could drive it. Decided: `EventBus(clock=..., call_later=...)`
  inject both (defaults are the real ones). `Stream.last_gpu` is now stamped by the bus.
- **§7.8 test 9** is split: the HTTP frame check stays in `test_events_stream.py`; here the
  `NoticeBoard` notices and alerts (message, title, text) are checked for a planted key.
- **§7.8 test 2** asserts `1 <= deltas <= 41` (2,000 changes in 10 s at 5 ms steps).
- Full-suite failure in test_hygiene is from other units' comments; their owners must reword them.
