# VoxPop UI

React 19 + Vite + TypeScript (strict) + Tailwind v4, state in zustand. No other runtime UI libraries
and no font packages (docs/SPEC.md §18.2). The build goes to `ui/dist`, which the engine serves.

## Scripts

| Command | What it does |
|---|---|
| `npm ci` | install the locked dependencies (`package-lock.json`) |
| `npm run dev` | Vite on http://127.0.0.1:8695 (strictPort), proxying `/api` to `VOXPOP_ENGINE_URL` (default `http://127.0.0.1:8690`) |
| `npm run typecheck` | `tsc --noEmit` for the app, `vite.config.ts` + `mock/`, `tests/` and `e2e/` |
| `npm run build` | typecheck, then `vite build` into `dist/` (target chrome129) |
| `npm test` | unit tests with Node's built-in runner |
| `npm run mock` | the mock engine on 8696 (later unit) |
| `npm run shots` | screenshots through the mock (later unit) |
| `npm run e2e` | Playwright suites against a fake engine on 8694 (later unit) |

There is no `vite preview`.
