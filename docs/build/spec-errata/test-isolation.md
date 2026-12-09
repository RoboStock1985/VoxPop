# test-isolation errata
- §9.7.1 says `PaidCallBlocked`; §5.5.2 and §5.6 say `PaidCallRefused` (code `refused_in_mode`). Decision: one class, `PaidCallRefused`. Also `NetworkBlocked` subclasses OSError.
- §5.5.2 says the guard replaces "the constructor of every class in GUARDED for each importable package". `control` has neither `anthropic` nor `openai` installed today, so the T0 tests inject stub modules in `sys.modules`; the guard patches `cls.__init__` (restored on uninstall).
- §9.7.1 says the path check applies to every path the test's `Paths` resolves. Decision: the `paths` fixture calls `helpers.roots.assert_paths_not_real`; it raises `RealRootError` (an AssertionError). Real roots come from the password database, not $HOME, so tests that fake HOME cannot hide them. The `paths` fixture now also sets `models_root` and `lease_dir` under the root.
- `own_addresses` fixture: callable; with no args discovers interface addresses via `ip -o addr`; with args allows only those. Allowances reset after each test.
- Name lookups: only loopback IPs, `localhost`, empty, `0.0.0.0`, `::` and allowed addresses pass; any other name or IP lookup raises.
