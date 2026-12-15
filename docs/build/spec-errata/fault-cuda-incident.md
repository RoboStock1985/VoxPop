# Errata: fault-cuda-incident (§9.11 #2, §10.11.2 #2)

1. **§9.11 #2 "the fake NQ worker in GPU placement resident", "every other GPU process is stopped
   with `shutdown` (exit 0)".** M0 runs Tier 1 only (`HostPool.enable_tier2` refuses; §10.6.2), so
   there is never a second resident GPU host. And with `nq_placement` `gpu` every check is a host
   switch held for the minimum residency (600 s x scale = 60 s at scale 0.1), which makes the
   scenario minutes long. Decision: the NQ worker runs in CPU placement here; the incident's
   `host_reaped` set is asserted to be exactly the one live GPU host (exit 2, no signal). The
   "other process stopped with exit 0" half is covered by test_arbiter_hosts and test_host_pool
   (teardown) and returns with Tier 2 (M4).
2. **"Two more `{{fault:cuda}}` lines within the window trip the breaker".** The fake fault is
   deterministic, so A itself fails again on its re-dispatch (`<item>:2`): that is incident 2 and
   quarantines A (§10.9.3; B3 is spared, §10.9.4). One more fault line (D) is incident 3 and trips
   B1. Decision: the test queues one more fault line, not two, and asserts `burst == 3`.
3. **"Owner attended" in a live engine.** No route records `last_user_action_at`; `wiring.build`
   passes no `last_user_action` to `wire_gpu`, so a live `--fake` engine is always unattended and
   B2 (2 incidents in 60 min) trips at incident 2. Decision: the test is in-process (real
   `wiring.build`, flow, scheduler, pool, procedure, canary, real fake hosts) and injects
   `last_user_action=now` through `wire_gpu`. Follow-up for the SPEC/route owner: record the last
   state-changing UI request (§6) and pass it in.
4. **Requeue order.** A is requeued "in its old place", yet B was dispatched before A's second run
   (the canary, then B, then A:2). The test doesn't pin B-before-A; it pins canary-first.
5. **Request ids.** The second dispatch of A is `<item>:2` (the id follows the infrastructure
   count) while `attempt` stays 1; asserted that way.
