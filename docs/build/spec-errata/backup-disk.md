# backup-disk errata
- §13.8.2 / db-core: db-core's `_backup_premigrate` used the name `voxpop-premigrate-v<N>-<stamp>.db` and no sidecar; §13.8.1 says `voxpop-<stamp>-premigrate-v<N>.db` with a sidecar. Decision: db.py now calls `backup.premigrate_backup`; three assertions in tests/test_db.py updated to the new name.
- §13.8.2 step 1: the temp copy goes in `<app home>/db/` (the database's own folder), so `tmp_dir` defaults to `db.path.parent`.
- §13.3.5: `db_uuid` is "32 hex" but a premigrate backup of an old database may have no `properties` table; the sidecar then holds `db_uuid: null`. It is read from the copy, not the live connection.
- §13.8.1 pruning: files with a missing/unreadable sidecar are never deleted but still count toward the kept number (the SPEC doesn't say).
- §13.10: "GB" taken as GiB (1024^3). Unknown readings (e.g. no /mnt/c) are skipped, not treated as zero. At the same-second a second backup of the same reason/version raises FileExistsError ("refuse if the name exists"); `daily_backup` treats that as "already done".
- §13.10 estimates and Settings -> Storage help are not built (M1b); only `would_cross_stop(estimate_bytes)`.
