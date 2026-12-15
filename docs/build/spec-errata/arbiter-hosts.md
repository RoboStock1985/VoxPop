# Spec errata: arbiter-hosts

Decisions taken while wiring the arbiter (§10.5), the host pool (§8.13, §10.6) and the incident
procedure (§10.9) together: `engine/voxpop_engine/host_pool.py` (`wire_gpu`, `GpuStack`), with
small additions to `arbiter.py` and `incidents.py`, tested end to end with fake hosts in
`engine/tests/scenarios/test_arbiter_hosts.py`. The owner was away and asked for sensible
defaults; each can be changed later.

## Where the wiring lives (§19's module map)
- **The problem.** No module owns "the GPU side wired together". The app's start-up (another
  unit) needs one call that builds the pool, the arbiter, the procedure, the canary port, the
  sleep watch and the engine's lease port, with every hook between them.
- **Decided:** `host_pool.wire_gpu(paths, lease=, guard=, admit=, settle=, items=, notes=,
  fake=, ...)` returns a `GpuStack` (`pool`, `arbiter`, `procedure`, `canary`, `sleep`,
  `lease`, `hung`). `stack.start()` starts the dispatch loop and the sleep backstop;
  `stack.close()` is the quit order (sleep watch, procedure task, arbiter, pool, engine OFD) and
  returns `VP_EXIT`'s `left_running`; `stack.gpu_status()` adds the pool's `hosts`/`tier` and
  the procedure's `incidents`. The guard's `busy` should be `stack.arbiter.busy`.

## §10.9.2 steps 2-3: whose lease covers the stop
- **Decided:** the failing section's lease covers steps 1-6. The arbiter's incident hook runs with
  its section still held; the procedure stops and reaps through the pool's `send_stop`/`reap`,
  which never take the lease. The arbiter releases the section when the hook returns, which is
  step 7's "released during the back-off".
- **An idle host's death and the sleep resume** (no section held): the procedure takes the lease
  through `incidents.EngineLease`, the engine's own OFD, opened on first use and never passed to a
  host, purpose `teardown`. A foreign holder delays it (§10.9.2 step 2). It is released after the
  settle, or kept when the GPU is wedged (§10.9.6).

## §10.9.7: the canary's section
- **The problem.** "Class `recovery`, its own section (`canary`)": the canary's model may need a
  `load` first in its fresh host.
- **Decided:** the canary request's own command is a section with lease purpose `canary`
  (`arbiter.CANARY_PURPOSE`, the same text as `incidents.CANARY_SECTION`). A lifecycle `load`
  before it keeps purpose `load`. The fresh host comes from `pool.ensure_fresh(host, since)`,
  which tears down any live host started before the event as a teardown section.

## §10.4.2 in the lane: hung hosts stop all dispatch
- **The problem.** The arbiter's own timeout sets the lane `hung`, but a host can also go hung
  where the arbiter doesn't see it: a teardown past its timeout, a start that ignored its drain
  request, or the client's own bound.
- **Decided:** the pool's `on_hung` events drive `arbiter.set_host_hung(host, message)`. While any
  host is hung the lane shows `hung` and nothing is dispatched to any host (Tier 1 holds one slot
  anyway); a request not yet sent keeps its place. The episode's end clears it.
- **A dispatch whose `ensure_ready` fails because the lane stopped meanwhile** (wedged by a
  teardown that didn't settle, a hung host, a pause, shutdown) keeps its place instead of failing
  with `host_unavailable`. Other `ensure_ready` failures still fail the request.

## §10.4.2's `hung` record
- **Decided:** the wiring opens one `hung` record per episode at the pool's `hung` event (pid,
  command, req_id, whether the stacks were dumped, the stderr tail). Keep waiting adds an
  `owner_action` step. The episode's end finishes it:
  - a late answer: `recovered_by_itself`;
  - the host exited by itself: `recovered_by_itself` (its death has its own `host_died` record);
  - the owner's Stop it: `released_by_owner` (the stop is its own `stopped_by_owner` device
    incident);
  - Stop it found it stuck in the driver: `wedged`.
- The note's `host-stderr.txt` is replaced at the end with the host's stderr as it is then, so the
  stacks that SIGUSR1 asked for are in it.

## §10.10.6: the 500 stderr lines
- **The problem.** The client keeps 20 stderr lines (§8.11); the note wants the last 500.
- **Decided:** the pool keeps the last 500 stderr lines of each host process (`STDERR_KEEP`),
  cleared at each spawn; `host_info()["stderr"]` and `HostGone.stderr` give them.

## §10.8.1's handover test and VoxPop's own lease writes
- **The problem.** The pool's teardown sections and the procedure's `EngineLease` write the lease
  directory outside the arbiter's sections; the handover test would read the changed mtime as
  another app's turn.
- **Decided:** `arbiter.own_lease_write()` adopts the directory's mtime; the wiring calls it after
  every pool section that waited for the lease (and after an idle unload's withdrawn wait, whose
  waiter note it wrote), and after each `EngineLease` release. The scenario test checks that the
  only guard runs across two Tier 1 switches are the three `context` checks of fresh hosts.

## Stop it's hold (§10.4.2 step 7)
- **Decided:** when Stop it took the lease itself (no section held), the hold lasts until the
  incident procedure's hook has returned, so the procedure's settle runs under it; then the pool
  releases it and reaps the host. With the GPU wedged it is kept.

## The incident hook's detail (§10.9.1)
- `arbiter.request(request_id)` gives the live request, so the hook finds the work item and model
  of the step that failed. The hook passes the pool's pid, its start ticks, `cuda_initialized`
  (a GPU command was sent or a load finished), the engine key from the registry, and the 500
  stderr lines; `stopped_by_owner` when the outcome's code is `stopped_by_owner`.
- An idle host's death (`HostGone`, outside a section) goes to `procedure.handle` with
  `in_section=False`; a death the arbiter already got through a send does not (no duplicate).

## §8.7.3's `voice_unknown`: who prepares the voice
- **The problem.** "The dispatcher then sends `voice.prepare` and retries the generation once."
  The pool sends one command at a time and the client never retries, so the policy fell to the
  arbiter; but a `GpuRequest` held only the generation, not the voice's inputs. Every fresh host
  (a switch, an idle unload, an incident's restart, the canary's fresh host) starts with an empty
  voice cache, so without the policy the canary in a voiced request's voice would always fail.
- **Decided:**
  - `GpuRequest.prepare`: the `voice.prepare` command (no `req_id`) for a `tts.generate` that names
    a voice. `check_request` refuses it on any other command, or when its `model_key`/`voice_key`
    differ from the generation's.
  - On `voice_unknown` for the request's own generation (not a lifecycle step) with `prepare`
    given: the request keeps its place, its `voice.prepare` goes next as a lifecycle step (its own
    section, purpose `voice.prepare`, req_id `arb:prepare:<n>`), then the generation is sent again.
    Like a model's `load`, this happens reactively, as §8.7.3 says, not before every generation.
  - A second `voice_unknown` for the same request ends it `error`/`internal` (§8.7.3). A prepare
    that fails (`voice_invalid`) ends the request with that error and `cmd: voice.prepare`.
  - **The retry's `req_id`.** A host process refuses a `req_id` it has already seen (§1.2.3:
    "unique for the life of a host process"), so the retried generation is sent as
    `<request id>.r2` (cut to fit 64 characters; kept out of later requests' ids). The section
    record's `request_id` stays the request's own id; its `req_id` is the retry's.
  - Without `prepare`, `voice_unknown` stands as the request's error (the caller's to handle).
  - The canary copies the trigger's `prepare` (or uses the trigger itself when it is a
    `voice.prepare`), with any `fault` dropped, so the canary in a fresh host prepares its voice.

## A lifecycle `load` that hits `oom` (arbiter-core's open question)
- **Decided:** not retried by the arbiter. The request ends `error`/`oom` with `cmd: load`;
  admission (§10.7.3) is what keeps a load from running short, and the caller may resubmit. The
  work item's §10.7.5 retry applies only to its own command.

## §10.9.7 vs §8.7.4: where the canary writes
- **The problem.** The procedure wrote the canary's `canary.wav`/`canary.json` under
  `<logs>/canary/` by default, but a host refuses any `out_wav`/`out_json` outside
  `<app home>/tmp/` (§8.7.4, §8.9.1), so every canary failed with `bad_request` on real (fake)
  hosts and the lane ended paused (`canary_failed`).
- **Decided:** `wire_gpu` sets the canary's working folder to `<app home>/tmp/canary/`. The
  audio is still kept as `canary.flac` in the incident's directory, and the wav is deleted after
  the check (never a take), as §10.9.7 says.

## §10.7.5's `oom` retry re-sends the same `req_id` (not changed here)
- **The problem.** The arbiter's `oom` retry sends the request's own command again with the same
  `req_id`. A real (or fake) host refuses it (`bad_request`: "req_id ... was already used with this
  host process", §1.2.3), so on real hosts the retry fails instead of running.
- **Not changed here:** `tests/test_arbiter.py` (arbiter-core's) asserts the same `req_id` twice
  (`own == [..., "w0", "w0", ...]`), and this unit may not edit that file. The voice retry uses the
  `.r<n>` scheme above; the `oom` retry should move to it too (`entry.retry_id = self._retry_id(...)`
  in `_oom_step`), with that test updated. Listed as a follow-up.
