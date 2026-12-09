# Errata: faults
- §9.5.1/§9.5.3: the catalogue gives no validation rules for values. Decided: `int` values (garble, repeat, insert, mishear) must be whole and >= 1; fractions (truncate, cuda, crash) in (0, 1]; `hot` peak > 1.0; other seconds/factors > 0; a value on a no-value fault (silent, clip, ...) is refused. All are `bad_request`.
- §9.5.1: an `@at` not allowed for the fault (e.g. `garble@load`, `oom@prepare`) is refused as a malformed token; allowed ats are the catalogue's "generate, or load or prepare" lists.
- §9.5.1: token removal removes exactly the token (no whitespace collapsing); the normaliser handles spacing.
- §9.5.1: any `{{fault:` left after the grammar matched is "malformed" and refused.
- §9.5.2: faults are returned with `at` always filled in; `value` filled from the catalogue default and left out when the catalogue has none (silent, hang, asr_hang...). `at: asr` faults go on `tts.generate`.
- §9.6.6: `#n` must be a whole number >= 1; `register_crash_point` lets sections add points. The start-up caller must catch FaultError from `CrashPoints.from_env` and emit VP_ERROR `startup`.
