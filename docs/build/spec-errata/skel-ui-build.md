# Errata: skel-ui-build

- SPEC 18.2 / 9.13: `npm run mock`, `shots` and `e2e` are kept as scripts, but `ui/mock/` and `ui/e2e/` don't exist yet. Their tsconfigs would fail with TS18003 (no inputs) for `e2e`. Decision: `tsconfig.e2e.json` includes `["e2e", "tests/setup.ts"]` so typecheck passes now; `tsconfig.node.json` already has `vite.config.ts`. Later units may drop the extra entry.
- SPEC 1.7: LyreBird's `preview` script and `preview` server block removed (erratum 6).
- `index.css` is a minimal stub (Tailwind import, dark colour-scheme, full-height) rather than LyreBird's pixel skin; `ui-shell` owns tokens (SPEC 18.3). It uses literal hex in CSS only, not in .ts/.tsx.
