# Errata: launcher-quit

- **SPEC §4.10 step 3 vs §4.7 table / §6 hung-choice route.** The route's body is `{"choice": ...}` in the
  launcher's route table but `POST /api/v1/hosts/{host_key}/decision` with `{"decision": ...}` in §6. Decision:
  the launcher uses §6's route and body (`decision`: `keep_waiting` | `stop`). Only `stop` is sent; "Keep waiting"
  sends nothing (the engine's wait simply continues; §4.6 step 3 says Keep waiting adds one timeout period, which
  the engine must do on its own or the route must accept `keep_waiting`: see follow-ups).
- **§4.10 step 3 body.** The old launcher sent `{"mode":"graceful"}`; now `{"reason":"quit"|"restart"}` per §4.10.
- **§4.10 step 8 pattern.** `FakeRoot.Safe` was a generic `/tmp/vp-<words>-<8hex>`; narrowed to the SPEC's
  `^/tmp/vp-(launcher-fake|selftest)-[0-9a-f]{8}$`. Removal now follows the balloon (step 7 then 8, as ordered).
- **§3.3 / start-failure cleanup.** A failed start used to escalate stdin EOF -> 10 s -> Job Object -> kill. It now
  closes stdin and runs the same deadline-driven drain with no UI: with no VP_STOPPING line it waits 60 s, then
  (nobody to ask) closes the Job Object (wsl.exe only), as the backstop's second button does.
- **TerminateProcess in the spawn-failure path.** The old code terminated a still-suspended wsl.exe if
  `Assign`/`ResumeThread` failed. Removed (no kill calls at all): a failed Assign leaves a never-run, suspended
  wsl.exe that has started nothing in WSL; a failed Resume is ended by the job's disposal.
- **Hung dialog host label.** VP_STOPPING `hung` carries only the host key, so the dialog says the key
  (e.g. "chatterbox") where §4.10 says "<host label>".
- **Receipt text.** The balloon title is "VoxPop closed"; the body begins "Released X.X GB VRAM." (the spec's one
  sentence split across title and body).
