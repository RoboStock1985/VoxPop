# Errata: kit-choices-overlays

- SPEC 18.7.1 Slider: "Page Up and Down ten" steps. A native range input jumps a tenth of the range, not ten steps, so Slider handles PageUp/PageDown itself (value +/- 10 x step, clamped).
- SPEC 18.7.1 Slider "Reset to {default}" IconButton: no reset icon exists in icons.ts; used `close`. Swap when an icon is added.
- SPEC 18.7.1 Modal: widths 400/560/720 are the `width` prop (default 560). Modal's close button runs the same path as Esc (so `dirty` asks "Discard changes?").
- SPEC 18.7.1 Popover: SPEC names `PopoverButton` and `Popover`; `Popover` is exported as an alias of `PopoverButton` (no separate bare panel).
- SPEC 18.9.1 Drawer: Esc is handled by the global key handler (lib/keyboard.ts, rule 7), so Drawer registers no keydown listener; it takes `onClose`. Top offset uses `--vp-topbar-h` (fallback 48px), to be set by the shell unit.
