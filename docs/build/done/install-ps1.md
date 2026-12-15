# install-ps1 (done)
setup/install.ps1 (skel-install's adaptation) already implemented SPEC 4.13 steps 1-5 and all switches: all prerequisites listed before any change, Node 22.12 check, no env builds/GPU/settings. No edits were needed.

Test: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:/repos/VoxPop/setup/install.ps1 -SkipShortcut` run twice: exit 0 both, UI built, icon up to date, launcher built, self-test passed.
Note: the first attempt failed on an unused import in ui/mock/shoot.ts (ui-mock unit's file, TS6133); it was fixed by another unit before the passing runs. I did not touch it.

Decisions: see spec-errata/install-ps1.md (always rebuild UI dist and launcher).
Follow-ups: dependency follow-ups (skel-install: run-engine.sh/setup-engine.sh belong to others) are satisfied, both exist. None left. The -Fake shortcut path was not exercised (tests use -SkipShortcut, to avoid touching the Desktop).
