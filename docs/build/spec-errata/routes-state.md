# Spec errata: routes-state

- **§6.8 catalogue contents.** The registry has only TTS engine `chatterbox` and the ASR models of
  the NQ judge. Decided: the catalogue lists engines that have a `tts` model (M0: `chatterbox`);
  the judge shows in `gpu.nq`. No cloud engines before M4b. Labels and `pilot` (`baseline` for
  Chatterbox) live in `envs.py` because the registry has no label field.
- **§6.8 `health.state` for an environment that isn't installed.** §14.7's `stamp` check says
  "fail"; but an uninstalled engine is not a fault. Decided: not installed (no stamp) is
  `installed: false`, state `not_run`, reason carries the setup command; a stale lock
  (`env_stale`), a missing interpreter or drifted packages are `fail`.
- **§14.7 quick check without a subprocess.** The quick check here covers stamp, interpreter
  presence (`pyvenv.cfg`, `bin/python`) and distributions by dist-info names vs the lock. The
  `python` version/home comparison and `weights` need the python lock and model tree; left to the
  standard check (envcheck).
- **§6.8 `POST .../check`.** Answers 202 with the view marked `running: true`, then a background
  task runs `health_check` (a thread, files only) and publishes an `engine` event.
- **§6.7 GpuStatus in `state`.** The GPU routes unit isn't built; `state_view` uses
  `engine.parts["gpu_status"]` (a callable) when present, else an idle empty GpuStatus.
- **§6.7 PATCH body.** An empty patch `{}` is 400 (nothing to change); `settings` event is
  published only when the settings changed.
- **No `app.py` change needed:** `state` was already in `routes.MODULES`.
