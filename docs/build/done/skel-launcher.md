# skel-launcher: done
Built launcher/VoxPop.cs, launcher/build.ps1, setup/make_icon.py as renamed copies of LyreBird's (sed rename: VoxPop/voxpop/VOXPOP, VP_* tags, X-VP-Launcher, port 8680, /tmp/vp-selftest-, VoxPop.voxpop.ico, library <Music>\VoxPop).
Tests (all pass): make_icon via py.sh (writes assets/generated/voxpop.ico + voxpop-256.png); powershell build.ps1 (built VoxPop.exe, 0 warnings); pytest tests/test_hygiene.py (3 passed). No LyreBird/MusicPrompter name remains in the three files.
Decisions: see spec-errata/skel-launcher.md.
Follow-ups: icon-mark replaces art and frame list; engine must emit VP_READY/VP_ERROR/VP_EXIT, accept X-VP-Launcher, run `voxpop_engine`; launcher version constant vs config.VERSION T0 test not checked here.
