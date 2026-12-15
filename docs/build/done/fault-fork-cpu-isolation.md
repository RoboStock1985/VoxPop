# fault-fork-cpu-isolation (done)

Fault tests 7, 8 and 9 (SPEC §9.11), on fakes only.

## Files
- engine/tests/scenarios/test_fault_forked_child.py (1 test): `{{fault:fork=90}}` through `wiring.build`; the child (found by session id) holds no fd with the lease file's dev/inode; a probe sees the lease held from the host's death until the engine releases it, the incident note orders `host_reaped` before `settle` (exit 2, no signal), the probe then takes it with the child alive, and `os.kill` is spied to show the child is never signalled.
- engine/tests/scenarios/test_fault_cpu_nq_no_cuda.py (4 tests): the live CPU NQ worker mid-`asr_slow`: argv has `--device cpu`, no `--lease-fd`; its environ has `CUDA_VISIBLE_DEVICES=""`; `ready` says cpu, "", cuda_initialized false, lease false; no libcuda in maps, no /dev/dxg or /dev/nvidia* fd. By hand (unset, `0`, a lease fd) the worker exits 1 naming the problem.
- engine/tests/scenarios/test_fault_isolation_guards.py (9 tests): refusal cases on a temporary HOME (real lease dir, symlink, hard link, real home, real model cache, real library; nothing written), real mode plus `VOXPOP_FAKE_*`, a fake host given the real lock fd exits 1 before ready, paid SDK constructors and `guard.check` for all four providers.

## Tests
- The three files: 14 passed (about 45 s).
- `tests/scenarios` whole: 58 passed, 1 failed: `test_fault_poison_pill` (another unit's; it expects two `:1` dispatches and saw `:1`, `:2`; other units were editing the engine at the same time).
- The full `pytest -q` did not finish: my first run sat for over 55 min (concurrent pytest runs from other units shared ports; I killed my own run). Not re-run in full.

## Decisions and errata
See docs/build/spec-errata/fault-fork-cpu-isolation.md (unset lease dir falls back to a private dir; `paid_mode=live` not yet refused; `fork=90`; library error code).

## Follow-ups
- Full-suite run once other units are quiet (owner/integration).
- Poison-pill test vs request-id attempt numbering: owner of fault-poison-pill.
- M2 paid-guard unit: refuse `paid_mode_*=live` in fake/dev mode, add adapter constructors to the guard test.
