# Errata: sweep (SPEC 10.4.8, 4.5 step 7, 10.11.2 tests 10-11)

1. **§10.4.8 table vs §4.4: how hosts and servers match.**
   - §10.4.8 matches hosts by `TMPDIR` = this home's `tmp/`. §4.4 explicitly decides on `VOXPOP_OWNER_HOME` instead, because §13 may move `TMPDIR`.
   - §10.4.8 puts servers under `<home>/envs/`; §4.4 says `<install home>/envs/`.
   - **Decision:** follow §4.4, which is `lifecycle.find_processes`. `TMPDIR` is never used.
2. **How "lease-involved" is detected at step 7.** §10.3.8 defines holders against the lease identity, but the lease checks only run at step 13.
   - **Decision:** a process holds the lease if one of its fds is on a file named `nvidia0.lock` (a deleted one included) and that fd's fdinfo lists a held exclusive `flock`.
   - This is a superset of §10.3.8's holders. It needs no lease directory, and it covers the real lease, the fake lease, and a replaced or deleted lock file.
   - It errs toward never killing a holder.
3. **New state `waiting` (extends §10.4.8 step 2).**
   - **The conflict:** §10.4.6 says a draining host whose engine is gone waits for the lease, "so it never tears down a context during another app's section". Read literally, §10.4.8 would SIGKILL that host after 10 s as lease-free, which tears its CUDA context down inside the other app's section.
   - **Decision:** a child is also lease-involved (`waiting`) when it or a descendant has the lease file open while another process holds the lease, or when that can't be told. Such a child gets SIGTERM only and is left to finish.
   - Step 1 (engines) keeps the SPEC's holder-only rule, so a `waiting` engine is still killed after 90 s. Engines have no CUDA context, and step 2 then protects their orphaned hosts.
4. **Helpers.**
   - **The conflict:** §10.4.8 lists only engines, hosts and servers. But §3.3 (`helpers.py`) says an abandoned helper is removed by "the next start's sweep … as a lease-free orphan".
   - **Decision:** every orphaned child role (gpu_host, nq_worker, model_server, helper) gets step 2's treatment.
5. **Descendants and ancestors.**
   - Descendants are found through ppid over all of this user's processes, unmarked ones included.
   - An ancestor's lease doesn't count. A lease-free child of a holder host is killed after 10 s, as the SPEC says literally.
   - **Open for M4:** a model server with a CUDA context but no lease fd would count as `free`.
6. **A lease-free engine that survives SIGKILL (state D).**
   - The sweep doesn't fail the start for this. The stuck engine still holds `engine.lock`, so step 8 fails with `stale_engine`.
   - The engine is logged at ERROR and kept in the leftovers, where the D rule applies.
7. **Several stale engines.** Lease-free ones are killed first. Then `StaleEngine` is raised, naming the first engine that still holds the lease.
8. **The D rule ("still in state D 60 s after SIGTERM").**
   - Checked at every poll from 60 s after SIGTERM on: during the 90 s engine wait, and later through `Leftovers.poll()`.
   - It latches: the lane stays wedged even after the process exits.
9. **Timing details.**
   - A progress line goes out at the start of the engine wait, then every 15 s. The SPEC asks for at least every 30 s.
   - The 10 s child grace is also polled every second.
   - After SIGKILL, the sweep waits 2 s, as LyreBird's `KILL_WAIT_S` did.
10. **Tier 1 and the GPU status.** `Leftovers.finishing` is the lease-involved leftovers still running, not counting killed ones.
    - They occupy the Tier 1 slot and give the GPU status text.
    - A killed process stuck in D is not "finishing". It wedges the lane at 60 s instead.
11. **Copy hygiene.**
    - The sister-app fixture (`fixtures/sweep/sister.json`) uses `{SISTER}`, `{SISTER_REPO}` and `{SB_}` placeholders, and the test builds the real names from fragments.
    - The alternative was an exception in `tests/test_hygiene.py`, which isn't this unit's file.
