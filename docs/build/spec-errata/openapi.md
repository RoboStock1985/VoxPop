# openapi errata

- SPEC 6.1 / 6.17 test 1: the generated document was not deterministic. Routes registered for GET and HEAD
  keep their methods in a set, so FastAPI named both operations (operationId, response title) after
  whichever method iterated first, which varies with the hash seed (test failed ~1 run in 2).
  Decision: `tools/export_openapi.py` post-processes the document (`normalise`) and names each operation
  after its own method. FastAPI's "Duplicate Operation ID" UserWarnings remain (harmless, from the app).
- 6.17 test 1 second sentence ("every success body is a JSON object; every error has error and message and
  Cache-Control: no-store"): checked over a representative sample (7 GET routes, 4 error cases), not every route.
- Serialisation: sorted keys, indent 2, LF, trailing newline.
