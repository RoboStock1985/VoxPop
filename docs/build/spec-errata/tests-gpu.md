# Spec errata: tests-gpu

- **§9.7.3 "not_run".** pytest has no `not_run` outcome. Decision: a skip whose reason starts
  `not_run: <code>: <why>`, plus a "T2 not_run" section in the terminal summary.
- **§9.7.3 item 4, "no other engine".** The app home's engine lock (as `tools/gpu_window.py`'s
  `EngineGate`) is the check, taken on the real app home (`VOXPOP_HOME` or the default), not on the
  fresh `/tmp/vp-gpu-*` home, which no engine uses. Decision: the real machine is built with the real
  app home and the fresh home's `library/`.
- **§9.7.3 guard idle with no baseline.** The gate reuses `gpu_window.start_checks`, so D11's
  no-baseline test applies when no window recorded a baseline (the gate passes `baseline=lambda: None`).
- **Smoke tests.** §17 puts the real-model smoke in window steps. Decision: T2's two smoke tests
  run `envcheck` (no model, no CUDA context) for the `chatterbox` and `nq` environments.
