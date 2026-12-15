# ui-api-state: spec errata and decisions

- **§6.4/OpenAPI vs §6.16 (response typing).** The OpenAPI file types every reply as an open object, so it cannot
  check view shapes. Decision: view interfaces live in `ui/src/api/types.ts` from §6.16/§6.7/§6.8; `client.test.ts`
  checks that every call's method and path exists in `docs/api/openapi-v1.json`, and that wrapper keys are read.
- **§7.2 first hello.** The spec says to re-send topics "after every hello". Decision: the first hello needs a PUT only
  when its `stream.topics` differ from the wanted set (topics were already on the URL); every later hello always PUTs,
  and the PUT finishes before the resync re-reads (subscribe before read).
- **§7.6 resync.** `hello` with `resync: "overflow"` on the same stream triggers resync listeners too, not only a later hello.
- **§7.3 unknown line in a delta.** A `segments.delta` for a line the Booth never loaded is not in the spec. Decision:
  read it once with GET /segments/{id} and add it.
- **§7.2 ordering by `updated_at`.** Compared as ISO strings (same-format instants, §1.4); a delta older than the held line is ignored.
- **§6.9 reply bodies.** `PUT .../topics` is read as `{"stream": {"topics"}}`; `reveal` as `{"path_win"}`.
- **`work_item.progress` after finish.** Ignored when the held item has `finished_at` (events are per-item ordered, but a trailing progress must not undo a final state).
