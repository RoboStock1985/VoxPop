# kit-status done
Built: ui/src/kit/Badge.tsx (Badge, VerdictBadge, LicenceBadge, PilotBadge, FakeModeBadge, Kbd), Progress.tsx (ProgressBar, Spinner), Meter.tsx, Timecode.tsx, EmptyState.tsx, OnAirTally.tsx (unwired). Edited ui/src/lib/format.ts (fmtTimecode, fmtCount), ui/tests/format.test.ts (timecode vectors), ui/src/index.css (.vp-progress, .vp-meter, .vp-onair).
Tests: `cd ui && npm test && npm run build` -> 65 pass, 0 fail; build OK.
Dependency follow-ups: reused `.vp-spinner` (from kit-buttons-fields). Others were for other units.
Decisions: see spec-errata/kit-status.md.
Follow-ups: LoadFailed (shell unit); visual check in the shots unit; Meter budget tones per §18.8.6 when wired.
