# ui-icons (done)
Built: ui/src/kit/icons.ts (26 M0 icons, ICON_PATHS/ICON_NAMES/IconName), ui/src/kit/Icon.tsx (inline SVG, aria-hidden unless title), ui/tests/icons.test.ts (path rule per icon + M0 names present).
Tests: `cd ui && npm test && npm run build` -> 64 pass, build ok.
Decisions: stroke width scales as 1.75*(20/size) so it reads 1.75 at 20 px; dots (warning/info/keyboard) are zero-length-ish strokes 0.1 long; circles are two arcs (A commands) to stay absolute.
Follow-ups from ui-tokens: App.tsx data-motion and fonts/vp- layer are for other units; none for this one.
