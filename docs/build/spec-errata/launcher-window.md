# launcher-window errata

- SPEC 4.9 table vs 6.6: 4.9 lists status fields `summary`, `queue.paused`, `queue.paused_reason`, `notifications`; 6.6's AdminStatus (reply wrapped in `{"status": ...}`) has `tooltip`, `work.paused`, `work.paused_reason`, `work.left`, `alerts`. Decision: parse 6.6's names, accept 4.9's as fallbacks.
- SPEC 4.9 says notifications are shown "in `id` order, remembering the highest id"; 7.7 says "once per key per launcher run" and AlertView has `key`, not `id`. Decision: dedupe by `key` (falls back to `id` as the key), shown oldest first. While a UI is connected, non-gpu_wedged keys are marked seen without a balloon.
- SPEC 4.9 nonce route `/admin/nonce` vs 6.2/6.6 `/admin/nonces`: kept `/api/v1/admin/nonces` (the canonical route table).
- SPEC 4.9 "Session end" closes stdin, waits 3 s, Job Object; 6.6 says the launcher sends shutdown `session_ending`. Decision: followed 4.9 only (existing StopNow); the `session_ending` POST belongs to the quit-chain unit (4.10).
- The hung-choice route (4.9 table; 6.x is `POST /api/v1/hosts/{host_key}/decision` with `{"decision"}`, not `{"choice"}`) is not used by this unit; the hung dialog is left to a later unit.
- Keep-awake follows `busy` and the quit chain (4.9); a separate `background` flag now drives "quit when work is done".
