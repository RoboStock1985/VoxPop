# Spec errata: fault-vram-poison

## §9.11 #4 / §10.11.2 #4: request ids of the two dispatches
SPEC says P is dispatched as `<item>:1` and `<item>:2`. The request id is `<item>:<content attempt>`,
and an infrastructure requeue leaves the attempt unchanged (§10.9.2, and test 2 asserts `:2` never
appears). Decision: both dispatches are `<item>:1`; the test pins exactly two section entries for P
and `infra_attempts == 2`. SPEC owner: change "`<item>:1` and `<item>:2`" to "twice, `<item>:1`".

## §9.11 #3: "settle: false" alone does not wedge on the fake
The settle ends as `settled` with `vram_unexplained` when memory is flat but not back and the guard
says `shared` (§10.9.5 step 4). The guard counts the dead host's leaked VRAM as foreign memory over
the fake's empty idle baseline, so `settle: false` gives `shared`, not `settle_failed`. Decision:
the test sets the fake idle baseline's `used_mb` to 6000 (the card as it stands with the fake
host's reservation), so the guard says `clear` and the settle runs to its deadline. SPEC owner:
§9.11 #3 should name this set-up, or the fake guard should discount a dead host's reservation.

## §9.11 #3: "an engine restarted on the same root"
Done in-process (a second `wiring.build` on the same database, `settle: true`), as test 2 does;
it comes back with lane `paused`, reason `wedged_previous_run`.
