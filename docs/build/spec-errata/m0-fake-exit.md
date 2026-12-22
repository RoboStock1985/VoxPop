# Errata and decisions: m0-fake-exit

All decided by Claude while the owner was away ("make sensible decisions without asking - we can
always fix later"). Owner to review.

## 1. PLAN §15 / SPEC §4.13 / D17: which shortcut stays on the Desktop
- **Problem.** §4.13 says `install.ps1 -Fake` points the shortcut at `VoxPop.exe --fake`, and that
  "a later `install.ps1` without `-Fake` restores the real shortcut". It doesn't say when to restore
  it. D17 leaves the double-click to the owner, so the fake shortcut has to stay until then.
- **Decision.** Leave `VoxPop.lnk` pointing at `--fake`. The owner double-clicks it (the pending
  check in `docs/build/m0-fake-exit.md`). Run `setup\install.ps1` without `-Fake` once M1's first
  real render is due (after GPU window 1), not before: until then the real mode has no
  tested real render path. `LyreBird.lnk` is untouched.

## 2. PLAN §15 "Done when": what counts as the fake part
- **Problem.** The "Done when" list mixes fake checks with "each environment matches its lock and
  passes its self-check without creating a CUDA context", which runs the real environments' code
  (no GPU, but not fakes), and with the GPU-window items.
- **Decision.** The fake part is: the desktop icon and the end-to-end line on fakes, the fault
  tests, the isolation guarantee, and "nothing left running". The environment self-checks are
  recorded by `env-control`, `env-parity`, `env-nq` and the `w2-env-*` units, and the window
  preflights re-run `envcheck --mode full`. This unit doesn't re-run them, so it touches no real
  environment beyond `install.ps1`'s read-only checks.

## 3. SPEC §4.13 step 5: the self-test reads the card's memory
- **Observation.** `VoxPop.exe --selftest` reports "VRAM a MB -> b MB" around its quit chain. That is
  a read-only `nvidia-smi` query. It takes no lease and creates no CUDA context (the engine runs the
  fake worker in a throwaway `/tmp/vp-selftest-*` root).
- **Decision.** Allowed under "never touch the real GPU": it's part of the required
  `install.ps1 -Fake` test, and it is a query, not use.

## 4. Ports: the self-test and the e2e suite share 8694
- **Problem.** The launcher's `SelfTestPort` is 8694, and so is `e2ePort()`'s default (SPEC §1.7
  allows 8691–8694). `install.ps1 -Fake` and `npm run e2e` at the same time would clash. The T0
  suite's live engines use 8691–8693 behind a per-port lock, so they don't clash with either.
- **Decision.** Run the three acceptance commands one after another (install, then T0, then e2e).
  No code change; noted for whoever runs them in parallel later.
