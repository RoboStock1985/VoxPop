# db-records errata

- §12.5.1 / §9: "base_seed stored with the project" but `projects` has no column. Decision: stored in `projects.settings_json` as `{"base_seed": n}` (minted with `secrets.randbelow`), read by `records.project_base_seed`.
- §12.1 "one fixture voice": no definition. Decision: a `preset` voice "Fixture voice" bound to engine key `fake`, rights `engine_preset`/`ai_voice`, a `ready` voice_engines row with provider_voice_id `default`; folder `Voices/fixture-voice_<id6>`. Idempotent by (source, bound engine, name).
- §12.5.2/12.5.3: recipe and judge rows are immutable (schema triggers), so `id_collision` is tested by forcing two definitions onto one id (monkeypatching the id function). Recipes must have exactly the 20 fields of the table (all keys present, null allowed); judges need at least model_key, model_rev, compute_type, device (full §16 field list is not enforced here).
- Booth folder is `Projects/booth_<id6>` as §12.5.1 says (not slugify-based).
