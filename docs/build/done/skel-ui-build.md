# skel-ui-build: done

Built ui/package.json (`voxpop-ui`, LyreBird pins, no @fontsource), package-lock.json (generated once, then `npm ci`), vite.config.ts (port 8695 strictPort, proxy to VOXPOP_ENGINE_URL default :8690, target chrome129, no preview), tsconfig*.json, index.html (lang en-GB, dark color-scheme), README.md, src/main.tsx, placeholder src/App.tsx, minimal src/index.css, tests/setup.ts.

Tests: `cd ui && npm ci && npm run typecheck && npm run build` all pass; ui/dist/index.html produced; lock has no font packages. `npm test` not run (no tests yet).

Decisions: see spec-errata/skel-ui-build.md.
Follow-ups: ui-shell replaces App.tsx and index.css; add mock/ and e2e/ dirs; later drop the tests/setup.ts entry in tsconfig.e2e.json; ui/dist and node_modules should be gitignored (check .gitignore).
