# skel-install: done
Built setup/install.ps1 (CRLF, ASCII) from LyreBird's, renamed to VoxPop, per SPEC 4.13: prerequisites (WSL, uv, control env via run-engine.sh --version, ffmpeg/ffprobe, CR check on run-engine.sh, Chrome, Node 22.12+, csc), UI build, launcher build, shortcut VoxPop.lnk (-Fake => --fake and description suffix), self-test (VoxPop.exe --selftest), params -SkipUi -SkipShortcut -SkipSelfTest -Fake -Force. Dot-sourcing only defines functions.
Tests: dot-source command exit 0; test_hygiene.py 3 passed. The script itself was not run (it would build things).
Decisions: see spec-errata/skel-install.md.
Follow-up: engine/run-engine.sh and setup-engine.sh belong to other units; a full install run needs them.
