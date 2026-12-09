# Done: launcher-look

Built: `Tokens` (replaces Palette), no PixelFont, `SplashArt` painter + new `SplashForm` (480x200 logical, DPI float scale, GDI+ Segoe UI/Consolas, amber sweep, still 40% track when animations are off, rounded corners via DWM, FAKE badge "Fake workers"), `--render-splash DIR` (four PNGs, exit 0, starts nothing), restyled `AskCloseForm` and `ChoiceForm` (hung / not-reporting dialogs, amber default, red label on risky button), launcher version 0.0.1 (const + assembly 0.0.1.0). build.ps1 only had a comment tweak.

Files: launcher/VoxPop.cs, launcher/build.ps1, engine/tests/test_palette.py, engine/tests/test_launcher_version.py. Errata in docs/build/spec-errata/launcher-look.md.

Tests: build.ps1 OK (0 warnings; icon regenerated with -RegenerateIcon since the old bird ico was stale); palette+version+launcher_source 22 passed; full suite 1733 passed, 1 failed: test_hygiene::test_no_sister_app_names_outside_docs, from my test name (fixed by rename) plus two other units' files (see follow-ups). PNGs viewed and look right at 100% and 150%.

Follow-ups done: icon-mark's art/frames used (regenerated ico). Left: launcher-quit's "keep_waiting" check (engine unit); ui-shell SVGs, .gitattributes svg eol (icon-mark, owner); fonts/data-motion (ui units).
Follow-ups for others: setup/make_icon.py:311 and ui/src/kit/fields.tsx:130 mention "LyreBird" in comments and fail test_hygiene; owners (icon-mark, kit-buttons-fields) should reword. Owner sign-off of the splash PNGs (18.11.4).
