# dbcheck: SPEC errata and decisions

- **§12.10.1, "each take's NQ columns equal its deciding check".** The deciding check is not defined. Decided: it is the check named by `takes.nq_check_id`; it must exist, be `kind='take'` for that take, and its `state` and `score` must equal `nq_state` and `nq_score`. A take with no `nq_check_id` must be `not_run` with a NULL score.
- **"each recipe's columns equal its JSON".** Checked: engine_key, model_key, model_rev, env_lock_sha256, device, precision, voice_id, fake. Also checked: `recipe_json` is canonical, and the id is derived from it. Judges and Lab systems get the same id/canonical test (Lab systems also engine_key/model_key); reported under check name `recipe`.
- **"every time and id follows §1.3 and §1.2.1".** Decided generically from `PRAGMA table_info`: every TEXT column named `*_at` (instant), `*_date` (date), `id` or `*_id` (id grammar), over all tables. `req_id` and `provider_voice_id` are excluded (provider text, not record ids). INTEGER-keyed log tables are skipped.
- **Paths.** Columns `path`, `mirror_path`, `words_path`, `report_path` must parse with `library.parse_stored`; `folder` columns must pass `library.check_rel`.
- **Block "newest revision".** Newest = highest `manuscript_revisions.n` among the block's `block_texts`; a block with no `block_texts` must have empty text and no revision.
- **Search.** `fts_query` copied from LyreBird. `search_segments` excludes `state='removed'` segments unless asked; the SPEC says only "removal", and rows are never deleted, so the test covers both a raw DELETE (index trigger) and the removed state.
- `states.state_mismatches` uses `db.write()`; the check uses `segment_state` on the read-only connection instead, as the SPEC requires.
