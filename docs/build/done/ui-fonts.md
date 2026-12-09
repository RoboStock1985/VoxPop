# ui-fonts: done

Built: vendored Inter 4.1 (variable + italic) and JetBrains Mono 2.304 (Regular, Medium) WOFF2,
unmodified from the official release zips, OFL texts verbatim, `fonts.lock.json` (archive + file sha256/bytes),
four local `@font-face` rules (font-display: block) in `ui/src/index.css`, `ui/tests/fonts.test.ts`.

Files: ui/src/assets/fonts/{fonts.lock.json, inter/*, jetbrains-mono/*}, ui/tests/fonts.test.ts, ui/src/index.css.
Tests: `cd ui && npm test && npm run build`: 37 pass / 0 fail; build OK, four woff2 emitted in dist/assets.
Decisions: see spec-errata/ui-fonts.md.
Follow-ups: e2e check of document.fonts (SPEC 18.4) belongs to the e2e unit; THIRD_PARTY_NOTICES generator must read fonts.lock.json.
