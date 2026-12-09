# VoxPop

A private, single-user desktop text-to-speech studio for professional audiobooks and for testing
TTS models, running on a local NVIDIA GPU (built for an RTX 5090) under Windows 11 + WSL2.

## How it fits together

```
Desktop icon -> VoxPop.exe (C# tray launcher)
                 -> wsl.exe -> engine/run-engine.sh -> python -m voxpop_engine   (FastAPI, port 8680)
                                                        -> GPU workers (one at a time, each in its own env)
                 -> Chrome --app window (React UI served by the engine)
```

* **Engine** (`engine/`): Python in WSL, in the torch-free `control` environment. Only GPU workers
  import torch, each in its own environment.
* **UI** (`ui/`): React + Vite + TypeScript, built into `ui/dist`.
* **Launcher** (`launcher/`): C# tray app that starts the engine hidden and opens the window.

The contract is [docs/SPEC.md](docs/SPEC.md); scope and roadmap are in [docs/PLAN.md](docs/PLAN.md);
the current state is [docs/STATUS.md](docs/STATUS.md).

## Requirements

* Windows 11 with WSL 2 (Ubuntu) and an NVIDIA GPU.
* Google Chrome; Node.js 20+ to build the UI.

## Install

```bash
# In WSL: build the engine environments
bash setup/setup-engine.sh control
```

## Development

Tests and development use fake workers only; nothing loads a real model.

```bash
# Engine tests (from Git Bash on Windows)
MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
```

## Licence

Private. All rights reserved; see [LICENSE](LICENSE).
