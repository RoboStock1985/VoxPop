# ui-settings errata

- 18.9.3 Paths, About (schema, Engine API), Engines (Weights), GPU lease directory: SPEC says "as §6 reports them", but `GET /state` (6.7) carries none of them, and 6.8's EngineView has no weights field. Decision: the drawer reads optional extra fields tolerantly (`state.paths.{library_win,library_source,home_win,models_win,logs_win,lease_dir}`, `state.schema_version`, `engine.weights_missing`) and shows a row only when present (18.9.1 "only what's built"); the Paths section is absent until the engine reports them. API version comes from `state.api_version`; revision from the default model's `model_rev` (8 chars).
- 18.9.3 Paths "Open" button: no open-folder route exists for paths (only incident reveal). Omitted; Copy only.
- 18.9.3 General `reduce_motion`: the engine's settings (6.7 table, settings.py) has no `reduce_motion` key yet, so PATCH would 400. Decision: use the setting when the engine reports it as a boolean, else the local `useUi.reduceMotion` store.
- 18.9.3 About "Third-party notices": no THIRD_PARTY_NOTICES file exists in the repo; row omitted until it does.
- 18.9.3 GPU: "Apps you allowed" shows no date (guard apps carry none); "Forget" posts decision `wait`. "Always kept free" and "Error breaker" are constants (3 GB / 4 GB RAM; 3 errors in 10 min).
- Settings `idle_unload_s` shown read-only in GPU; "Closing the window" etc. not shown (not M0).
- Role "Checker (NQ)" is derived from the key containing "whisper"; 18.9.3 gives no role field.
