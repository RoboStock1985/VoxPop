# Errata: chip-engine

- **§18.8.8 fixtures shape.** The spec says `{"schema": 1, "chips": [...]}` with "one example chip
  per row" and `preview: true` for later rows, but not the entry shape. Decision: each entry is
  `{"row": n, "key": str, "preview": bool, "chip": {...}}`; rows with two wordings (1, 10, 14, 15,
  17, 18) get extra entries. Preview rows: 9, 19 and the run variants of 17/18 (M1b). The UI-only
  `connecting` and `offline` states are not in the file (the chip enum is closed; the UI makes them).
- **§18.8.4 vectors kinds.** Only `about` is named. Decision: kinds `count`, `gb`, `duration`
  (X), `about`, `eta`, `for`, `app` (24-character name cut). The UI test reads the same file.
- **§18.8.3 inputs.** The spec doesn't say how the other modules hand state to the chip. Decision:
  `compose(ChipInputs)` takes plain data (dicts/`Work`); the status-snapshot unit fills it. Each
  condition may carry its own `since_at`; else `now_at` is used.
- **`gpu_text`** is null when device used/total aren't both given; `{gb}` in the foreign-app and
  memory texts uses the §18.8.4 memory format including " GB" (the table's "{gb} GB" is the same text).
- **`detail` for alert/waiting** is never null (§18.8.2); every such row has a table detail, and a
  fallback of `text` guards future rows. Rows 1, 15-20 have null detail.
- **Tooltip.** `tooltip(text)` gives `VoxPop — <text>` cut to 63 characters (62 plus "…"), and
  `admin_tooltip(chip)` gives the chip's `text` cut the same way for AdminStatus.tooltip (§6).
- **Hygiene.** Example app names in fixtures are "Narrator Pro" and "Image Studio", since
  §18.8.2's example names the sister app and the copy-hygiene test forbids that outside docs/.
- **Duration vectors** follow the rule: 3,900 s is "1 h 10 min" (65 min, 5 rounds half up to 10).
