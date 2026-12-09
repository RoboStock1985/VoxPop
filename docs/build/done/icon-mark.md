# icon-mark: done

Built the pop-filter mark: vector layers, 4x4 supersampled rasteriser, nine frames, ICO and PNG encoders (kept from LyreBird), SVGs for tiers A and C, `--svg-dir`, `--frames`, `--check`, validation.

Files: setup/make_icon.py, ui/public/voxpop.svg, ui/public/voxpop-small.svg, ui/src/lib/appIcon.ts (cached 128 px PNG data URL), ui/index.html (favicon -> voxpop-small.svg), engine/tests/test_make_icon.py.

Tests (all pass):
- make_icon.py --check --svg-dir ../ui/public -> "check ok (9 frames, 2 svgs)"
- pytest tests/test_make_icon.py + test_setup_scripts.py -> 13 passed
- ui: npm test (37 pass) and npm run build OK; dist holds both SVGs.

Acceptance: output is byte-identical across runs (tested), ICO has 9 frames (16,20,24,32,40,48,64,128,256; PNG from 128), --check passes.

Decisions: see spec-errata/icon-mark.md.
Follow-ups: add `*.svg text eol=lf` to .gitattributes; ui-shell should use the SVGs in the top bar and session screens; owner sign-off of the look (§18.11.4).
