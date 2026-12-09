# Errata: redact-logging
- SPEC 5.4.4 / 1.8.8: "<instant> in UTC (1.3)" has no exact format. Decided: ISO `YYYY-MM-DDTHH:MM:SS.mmmZ`.
- SPEC 5.4.2: "Removed ANTHROPIC_API_KEY, HF_TOKEN ..." order unspecified. Decided: sorted names.
- SPEC 5.4.1: state check order. Decided: missing, then file mode/owner, then directory mode/owner (insecure), then JSON/schema (unreadable).
- Unit file list excludes `__main__.py`, so `configure_logging` there is NOT yet wired to the redactor/credential scrub (see done file follow-ups).
