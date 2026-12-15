# Spec errata: lb-patch-diff (LyreBird patch, part 3)

Decided by Claude while the owner was away ("make sensible decisions without asking"). Each entry
gives the SPEC section, the problem and the decision. Part 3 was built and tested only in throwaway
clones; LyreBird itself (`c:\repos\MusicPrompter`) was never written to.

## §11.2, `docs/SPEC.md` row: size and placement of LyreBird's SPEC text
- **Problem:** the row says "Lease v1 for LyreBird; ground rule 2; notes in its §7 and §12" and
  estimates about 40 lines. Stating lease v1 as it applies to LyreBird takes more than that, and the
  row doesn't say where the main text goes.
- **Decision:** a new **§7.1 "GPU lease v1 (shared with VoxPop)"** right after the worker protocol.
  It names VoxPop's SPEC §10.2–§10.3 (with §10.9.5, §10.12 and §11.3) as the shared contract, and
  says that a change to it is lease v2. It then covers the files, isolation, sections, waits,
  teardown and crashes, settle, worker rules, errors, and what is unchanged.
- Short notes go elsewhere:
  - ground rule 2 (the lease directory, and what LyreBird writes there);
  - ground rule 7 (take turns through the lease);
  - §2 (where the lease lives);
  - §4 (the `LYREBIRD_GPU_LEASE_DIR` refusal);
  - §7 (the worker's fd; the lease around commands; synchronise before answers);
  - §8 (a `gpu_lease.py` entry, and the new `WorkerClient` members);
  - §12 (the `lease` failure and the waiting phase);
  - §19 (the lease tests).
- The result is +118 −4 lines.
- **Not changed:**
  - **Ground rule 1** ("no runtime dependency on any other project"). §7.1 states that LyreBird
    never imports or calls VoxPop, and works the same without it.
  - **Ground rule 2's `c:\repos\LyreBird`.** The repository is still at `c:\repos\MusicPrompter`,
    but that name is LyreBird's own, and the owner plans the rename.

## §11.3: how `tools/lease_conformance.py` runs the two implementations
- **The SPEC:** "loads the patched `gpu_lease.py` from the throwaway clone in a separate process,
  against VoxPop's lease client, on a temporary directory".
- **Decision: agent processes.** Each implementation runs in an *agent* process: the script
  started again as `agent --impl voxpop|lyrebird`. They talk JSON lines over stdin and stdout.
  - The LyreBird agent loads only the clone's `gpu_lease.py`, by path. It imports nothing of
    VoxPop's, and runs under the clone's throwaway environment's Python (`--lb-python` overrides
    this).
  - Times are `time.monotonic()`, one clock for every process on the machine.
- **C3** says "also inside one process", so C3 runs twice:
  - once in an agent that loads both implementations;
  - once across two agents.
  - Each time, each side's raw `LOCK_EX|LOCK_NB` and its own `acquire` (cancelled after 0.3 s,
    waiter note gone) are refused while the other side holds the lease. Each side reads the other's
    holder note, and gets the lease once the other releases.
- **C5:** 5 sections of 0.3 s per app (lease-locking's minimum for its short-section limit). The
  checks are strict alternation, no overlap, and every handover under 2.0 s.
- **C7 runs at the lease level, in both directions.**
  - **The stand-in worker** gets the holder's OFD through `pass_fds`, as both apps' workers do. It
    drains as they do: `LOCK_EX` on that fd at `shutdown`, never `LOCK_UN`.
  - **The holder** runs its implementation's own teardown sequence: `acquire("teardown")`, then
    `shutdown`, the reap, `set_purpose("settle")`, its own settle, and `release`. The settles are
    LyreBird's `gpu_lease.settle` and VoxPop's `incidents.VramSettle`, run over a simulated card at
    the SPEC's timings (0.5 s and 2 s).
  - **The checks:**
    - the lease was held before `shutdown` (the stand-in's own fresh OFD can't take it at that
      moment);
    - `/proc/locks`, read every 2 ms, never shows it free from the acquire to the release;
    - the settle ran between the reap and the release, for at least 2 s;
    - the waiter got the lease only after the release, having read the holder's `teardown` and
      `settle` notes through its own implementation.
  - **Not driven here:** the full engines, LyreBird's `WorkerClient` and VoxPop's `HostPool`. Each
    app's own suite covers its engine's C7: LyreBird's in `test_worker_fake.py` (part 2), and
    VoxPop's in its host-pool tests. What is cross-implementation is the lease, and that is what
    the SPEC's sentence describes.
- **C10:**
  - every agent arms an audit hook that refuses the real lease directory;
  - the script arms VoxPop's own guard;
  - the real directory's fingerprint must not change.
- **`--clone /tmp/vp-lyrebird-patch-current`:** the unit's test command names the `/tmp` alias.
  `/tmp` is emptied when the distro stops (lb-patch-lease's erratum), so when that alias is
  missing, the script uses `/var/tmp/vp-lyrebird-patch-current`.
- **A full pass** writes the SHA-256 of the tested `gpu_lease.py` to the clone's
  `.git/vp-conformance` (VoxPop's own metadata in its throwaway clone). make-diff's cover text
  quotes it only for that exact file.

## §11.4: `make-diff` and its cover text
- **"A `git diff b9f631f` of the clone":** the diff is b9f631f against the tree of b9f631f plus
  every saved part, built in a scratch index. The same parts always give the same file.
  - `make-diff` refuses when the current clone doesn't hold exactly the saved parts, or has changes
    that no part holds.
  - It uses `--binary --no-renames`, with `a/` and `b/` prefixes.
  - It checks that the file, cover text included, applies to b9f631f in a scratch index and gives
    the same tree.
- **The cover text:**
  - Every line starts with `#`, so `git apply` skips them all, and none can be taken for a patch
    header. make-diff and check-diff both check this.
  - It has no date, so it is reproducible.
  - Test results appear only from records for the exact tree: `test` writes `tested=<tree>
    <summary>` into the clone's state, and the conformance pass is recorded as above. Otherwise the
    cover says the test hasn't been run.
- **The cover text's content:**
  - what the patch does;
  - its base and files;
  - its scope (§11.1 items 1–8, and what is not in it);
  - how to apply, test and revert it;
  - how it was tested;
  - the residual risks: §11.4's, plus lb-patch-worker's launcher-timeout risk and the lease v2 rule.
- **Paths in it:** the commands use `c:/repos/MusicPrompter`, where LyreBird is now. LyreBird's
  §19 writes `c:\repos\LyreBird`, which the cover points out. `lyrebird_patch.sh` uses
  `/mnt/c/repos/LyreBird` if the owner renames the folder (`VP_LB_SOURCE` still overrides it).

## §11.4: `check-diff`
- **Decision:** it checks the file as the owner gets it:
  - no CRs, and a cover text of comment lines only;
  - in a fresh `--no-hardlinks` clone at b9f631f, it passes `git apply --check`, applies, and
    gives exactly the parts' tree;
  - `apply -R --check` passes;
  - LyreBird's whole fake suite passes on that clone (`--no-test` skips this).
- It then reports, **read-only**, whether lb-apply's checks would pass on LyreBird itself: its
  HEAD, `git --no-optional-locks status`, and `git apply --check`. These commands only read, and
  D15 keeps every write to LyreBird in lb-apply.
- The check clone is removed afterwards (`--keep` keeps it).

## §11.4 and D15: `apply-real` and `test-real` for lb-apply
- **`apply-real`** checks, in order:
  1. HEAD must be b9f631f.
  2. A patch that `apply -R --check` finds already applied is accepted if `git status` lists only
     its files. Nothing changes (the re-run of D15).
  3. LyreBird must not be running. That means no WSL process with `lyrebird_engine` in its command
     line (VoxPop's throwaway clones' tests aside), and no `LyreBird.exe` in Windows' `tasklist`.
     Both are read-only; the script warns when WSL interop is missing.
  4. The tree must be clean, by `git --no-optional-locks status --porcelain
     --untracked-files=all`, which never writes the index.
  5. `apply --check` must pass.
- It then applies an LF copy of the diff, uncommitted, and checks that `apply -R --check` passes and
  that `git status` lists exactly the patch's files.
- A failed check exits **3, "BLOCKED"**, with nothing changed. Any other error exits 1.
- **`test-real`** runs on the patched tree with the throwaway environment, as `test` runs it. It
  then fails if the run wrote into the tree, or if `git status` lists other files than the
  patch's.
- **`VP_LB_TARGET`** points both commands at a `/var/tmp/vp-lyrebird-patch-*` clone, to test
  them. Nothing else but LyreBird's own folder is accepted.
- In this unit both commands ran only on such a throwaway clone. They covered the blocked cases
  (HEAD moved, a dirty tree, a fake `lyrebird_engine` process), the apply, the re-run, the suite, a
  stray write being caught, and the revert.

## §11.4: `test` now also guards the tree
- **Writes into the tree:** the run directory gets a stamp first. Afterwards, any file in the tree
  newer than the stamp fails the run (`.git` and `node_modules` aside). This proves for the clone
  what `test-real` needs on the real tree: the suite writes nothing into it.
- **The tested record:** a whole-suite pass (no pytest arguments) records the tree and the pytest
  summary for make-diff.

## A CRLF copy of the diff doesn't apply (`.gitattributes`)
- **Finding:** VoxPop's `.gitattributes` gives `*.diff` `text=auto`. A later Windows checkout of
  VoxPop (`core.autocrlf=true`) would give the diff CRLF line endings, and `git apply` then
  refuses it: this was checked with a CRLF copy. LyreBird's `*.py` files are `eol=lf`.
- `.gitattributes` isn't this unit's file. Until it changes:
  - `check-diff` refuses a CRLF diff with that reason;
  - `apply-real` always applies an LF copy;
  - the cover text tells the owner to apply an LF copy (`sed 's/\r$//'`) if `apply --check` fails
    at b9f631f.
- The working copy written here is LF.
- **Follow-up:** add `*.diff text eol=lf` (or `-text`) to `.gitattributes`.
- **Also checked:** Windows git 2.54 (`autocrlf=true`, with LyreBird's `docs/SPEC.md` checked out
  CRLF) applies and reverts the LF diff in a Windows-side throwaway clone. Git normalises the
  working tree before it patches.

## Copy hygiene
- **New exceptions** in `engine/tests/test_hygiene.py`, each with its reason:
  - `tools/lease_conformance.py`, which names the sister app's app id and package path;
  - `patches/lyrebird-gpu-lease-v1.diff`, which is that app's code. Its key is built from the file's
    name fragments, so the test still passes its own scan.
- **Hits already there:** `setup/make_icon.py:311` and `ui/src/kit/fields.tsx:130`. They belong to
  other units and were left alone, as part 1's follow-ups say. They should be reworded, not
  excepted.
