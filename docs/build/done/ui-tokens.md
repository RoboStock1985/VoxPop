# ui-tokens: done
Built: ui/src/index.css (@theme static with all SPEC 18.3.1-18.3.4 tokens, `reduced:` variant, base styles, selection, focus ring, tabular-nums, reduced-motion rule), ui/src/lib/tokens.ts (cssVar(), MOTION_MS; no hex), ui/tests/tokens.test.ts (token list exact, contrast pairs incl. washes blended over surface/raised, no stray --color-*, type/motion/z tokens, no hex in any ui .ts/.tsx).
lib/motion.ts unchanged (already matches).
Tests: `cd ui && npm test && npm run build`: 31 pass, build OK.
Decisions/errata: docs/build/spec-errata/ui-tokens.md.
Follow-ups: App.tsx must set <html data-motion> from useReducedMotion; fonts (18.4) and vp- component layer come from later units.
