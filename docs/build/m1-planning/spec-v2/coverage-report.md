# SPEC v2 requirement coverage

Requirements: 729. Met: 727. Deferred with a reason: 2. Unclaimed: 0. Claimed more than once: 0. Unknown ids: 0.

## Unclaimed


## Claimed more than once


## Unknown ids


## Deferred

| Requirement | Author | Why |
|---|---|---|
| B-211 | A6 | Not adopted: PLAN §5.3 ('Masters are never purged automatically') wins (QB-15). §13.9.1 keeps every superseded working master's file and marks the 1-hour deletion as the recommendation for the owner to decide; meanwhile they are deleted only by hand (§13.9.5). |
| X-208 | A10 | M1 adds no model: gate v1 uses librosa's pYIN and faster-whisper's bundled VAD (§22), calibration's candidate judges are the two Whisper models already installed (§31), and the nine models stay on WSL's ext4 disk (STATUS.md, 2026-12-17), so nothing in M1 loads a model from E:. A model cache under /m |
