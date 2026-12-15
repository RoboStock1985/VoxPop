# Errata: launcher-selftest

- SPEC 4.10 step 3 says `POST /api/v1/admin/shutdown {"reason":"quit"}`; the SPEC 5 route table (line ~2540) and the engine
  (`routes/admin.py ShutdownIn`) require `{"mode": "graceful" | "session_ending"}` and reject extra fields (HTTP 400).
  Decision: the launcher now sends `mode` ("graceful", or "session_ending" when the reason is session_ending). SPEC 4.10 should be reworded.
- SPEC 4.12 check 12 says "neither log"; taken as launcher-DATE.log and engine-DATE.log in the logs folder. Scanned after the engine
  stopped, reported before the quit chain (table order).
- Check 14 runs `ui/e2e/wsl-procs.sh <home>` (list mode only), retrying up to 10 s for the engine to disappear.
