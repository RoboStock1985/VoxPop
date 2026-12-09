# kit-status errata
- §18.7.1 Timecode / §18.8.4: no timecode vectors are listed in the SPEC (format_vectors.json does not exist yet). Decision: fmtTimecode(seconds, tenths) truncates (never rounds up), clamps negatives to 0, non-finite gives an em dash; own vectors added to ui/tests/format.test.ts.
- §18.7.1 Meter: part colours/budget variants (§18.8.6) unspecified here. Decision: Meter takes generic parts {name, amount (MiB), tone}, free space is computed as the remainder; aria-label lists every part in GB.
- §18.7.3: Pilot and Fake-mode badges are exported as PilotBadge and FakeModeBadge.
- ProgressBar indeterminate valuetext "Working" (SPEC silent).
