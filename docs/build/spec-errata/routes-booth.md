# Errata: routes-booth

- **§6.9 `fault` field.** `Flow.perform_line` has no fault parameter; faults travel as `{{fault:...}}`
  tokens in the typed text. Decision: the route normalises the body's `fault` (a list, or one
  object, of §9.5.2 fault dicts) and appends the equivalent tokens to the text passed to the flow.
  The stored manuscript text therefore carries the tokens (like a typed token); the spoken text
  never does. Refused 400 `bad_request` (`details.field` = `fault`) when the engine isn't `--fake`.
- **§6.9 `when` / `switch_needed`.** M0 has one host, so no switch is ever needed. The route
  validates `when` (`now`, `after_chapter`, `queue`; else 400) and never answers 409 `switch_needed`.
- **§6.9 `confirm`.** No paid engine exists in M0. A non-null `confirm` is 400 `bad_request`
  (`details.field` = `confirm`), not 409 `confirmation_required`/`estimate_invalid` (M4b).
- **§6.9 `voice`.** The route checks the shape (exactly one of `preset` / `voice_id`, a string);
  `Flow.perform_line` then accepts only `{"preset": "default"}` in M0 (`voice_id` is M1a). The
  engine view has `presets: []`, so the preset can't be checked against it yet.
- **§6.9 `params` honesty.** "Shown by its capability manifest to have a measurable effect" is
  `registry.manifest(...)["offered_params"]`. With no `capabilities/<engine>.json` (none exists in
  the repo yet) every ParamSpec param is `param_not_supported` and only `seed` is offered; an
  unknown key stays `param_not_supported` too (from the flow). `engine.parts["capabilities_dir"]`
  overrides the directory (tests).
- **§6.9 error order.** `fault`, then engine (`bad_request`, `engine_unavailable`), `voice`,
  `when`, `confirm`, `text` blank, `params` honesty, then the flow's own checks (text, model,
  `text_too_long`, `seed`). `text_too_long` comes from the flow (it counts after stripping tokens).
- **§6.9 paging.** Cursors are `[sort key, rowid]` pairs (base64url JSON); a cursor of any other
  shape is 400. The Booth list orders by segment rowid (creation order), takes by `created_at, rowid`.
- **§6.9 `segments.delta`.** Published by the route when a line is made (topic `booth`). Later
  deltas (take, verdict) are the events unit's job (it sees `take`/`work_item` events).
- **§6.10 missing file.** Any `file_state` other than `present`, or a file that can't be stat'ed,
  is 404 `file_missing`; a `present` row is set to `missing` (§13's reconcile). 304 is checked
  before Range; the 304 repeats ETag, Cache-Control and Content-Disposition.
- **§6.10 HEAD.** Answers the headers and `Content-Length` of what GET would send (206 for a range).
