# Errata: fault-hung-host (SPEC §9.11 #5 with §10.11.2 #5)

1. **`hang=2` and the time scale.** The fault's seconds are real seconds (not scaled by `VOXPOP_FAKE_TIME_SCALE`), while the
   hung bound is `30 s floor x scale`. At 0.1 the bound is 3 s, so `hang=2` would never hang. Decision: the variant runs at
   scale 0.05 (bound 1.5 s) so that 2 s outlasts it. SPEC could say that `hang=<s>` is unscaled and the variant needs scale <= 0.05.
2. **"The GPU lane pauses with a notice".** In the code the lane's state is `hung` (not `paused`), and the `notice` event's payload
   is `{level, code, message, ref, alert_key, count, at}`: it has no `host` or `actions` fields. Decision: the test asserts
   state `hung`, code `host_hung`, level `error`, `alert_key` starting `host_hung:chatterbox:`, and the message. The Keep waiting / Stop it
   actions are `host_pool.hung_notice`'s; the test calls `pool.keep_waiting` (the route's body) rather than the HTTP route.
3. **`arbiter.lane` is replaced on each change**, so a test must re-read `arbiter.lane.state` rather than hold the object.
4. **"Its log shows no handled signal but SIGUSR1".** Checked as: a signal spy on every route (`os.kill`, `killpg`, pidfd) sees only SIGUSR1
   to the pid, and the host's stderr evidence contains no SIGTERM/SIGKILL line.
