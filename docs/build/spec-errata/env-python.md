# env-python errata
- SPEC 14.4 says env_tools.py runs "in `tools`". For `setup-engine.sh python` the `tools` env does not exist yet (it needs this interpreter), so env_tools.py is stdlib-only and runs under the freshly installed interpreter with `-I`. Decision: keep it stdlib-only.
- SPEC 14.4 lists only `env_tools.py manifest`; I added a `python-lock check|write` subcommand to maintain python.lock.json (never replaces a differing entry).
- uv also creates the minor-version link `python/cpython-3.12-linux-x86_64-gnu` next to the exact dir. The manifest covers only the exact dir; the link is not used (per 14.2).
- python.lock.json is written with sorted keys (alphabetical), not the SPEC's illustrative key order.
