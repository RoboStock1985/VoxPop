# main-cli errata

- §4.1 / §5.3.5: `--dev-no-auth` with no `--port` uses the default 8680, which is outside 8690-8694, so it is refused; dev engines must name their port. `--ports` with `--dev-no-auth` is likewise refused.
- §4.5 step 2: "remove credential variables from the environment" lists no variable names (owned by §5). Not implemented here; core-dump disabling also left to engine-startup.
- §4.5 step 5 / §4.7: with a launcher run, `VP_STARTING listen` is the only STARTING line this unit prints; the other steps belong to engine-startup.
- §4.7 `lease_dir` is a string; when `Paths.lease_dir` is None (unresolved) the stub prints "".
- Oversize lines (>64 KiB) raise ValueError from `format_line`; `emit` callers must keep payloads small (not caught, as a programming error).
