# hostenv errata
- §5.4.5/§14.8: "torch hosts" and host keys are not enumerated. Decision: every host except `nq` gets the PYTORCH_* settings (`NON_TORCH_HOSTS`); `host` defaults to the env name.
- §5.4.5: `<env>/bin` is read as `<install home>/envs/<env>/bin` (paths.installs), matching §14.8.
- §3.4/§5.4.5: tools' environment is the engine's plus cache vars; `tool_env()` also refuses credential names (the engine env is already scrubbed).
- §1.8.3: engine/tool env gets only the non-per-env cache variables (no `<env>`).
- Hosts' per-env cache dirs are not created by build() (only HOME, mode 0700); libraries create their own.
