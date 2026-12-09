# skel-install errata
- SPEC 4.13 step order lists self-test last; header says Fake changes shortcut only. Implemented as specified (shortcut before self-test).
- SPEC 4.13 does not say how the CR check behaves if engine/run-engine.sh is absent. Decision: report it as a missing prerequisite (the file is owned by another unit; present in the final tree).
- The WSL-side checks (uv, control env, ffmpeg/ffprobe) are skipped-by-construction when the distro probe fails; the CR check runs regardless.
