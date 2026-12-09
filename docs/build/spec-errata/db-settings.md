# Errata: db-settings

- §6.7 `llm_stages` default is "5.5.7's defaults", but no stage names are listed. Decided: default `{}` (router uses its own defaults); value validated as stage -> {provider, model, effort in low..max}.
- §12.8 "raise-only keys": none of the M0 settings is raise-only (the raise-only constants are §10 table rows, not settings). No mechanism built; add with the first such key.
- §12.8 says `db_uuid` is set when the database is created, but db.py (another unit) does not set it. Added `settings.ensure_db_uuid(db)`; the opener must call it.
- `keep_models_loaded: true` 409 needs a probe state that does not exist yet: `update_settings(..., residency_probe_passed=False)` takes it as a parameter.
- `library_root_win` validated as a drive-letter path (`X:\` or `X:/`); UNC refused. Existence/local-drive check is left to the library unit.
