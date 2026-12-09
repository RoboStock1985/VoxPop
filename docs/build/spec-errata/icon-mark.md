# icon-mark errata

- **§18.5.2 `--check` and CRLF.** `.gitattributes` has `* text=auto`, so an SVG may be checked out with CRLF on Windows. Decision: `--check` and the T0 test compare after turning CRLF into LF. Follow-up: add `*.svg text eol=lf` to `.gitattributes`, which this unit did not own.
- **§18.5.1 "inner edge of white at 6%".** Drawn as a 2-unit band just inside the tile edge (rounded rect inset by 2, radius 54), white at 6%, over the tile gradient.
- **§18.5.1 mesh spacing.** "10 units apart" is read as the perpendicular distance between parallel lines, anchored on the filter centre.
- **§18.5.1 gradient sampling.** Gradient colour is taken at the pixel centre, and coverage is supersampled 4x4.
- **§18.5.3 "both entries".** The UI has one entry (`ui/index.html`), so only it was changed.
- **§18.5.2 stdout.** With `--frames`, `voxpop-256.png` is reported twice (default PNG and frame PNG are the same file and bytes).
- **§18.5.2 validation, tier C amber.** An amber pixel is an opaque pixel within 24 per channel of `#F2A93B`.
