# Done: kit-choices-overlays

Built: ui/src/kit/Segmented.tsx (radiogroup, roving tabindex, arrows wrap, Home/End, skips disabled), Slider.tsx (native range in a Field, readout aside, default tick, reset button, aria-valuetext, PageUp/Down = 10 steps), Switch.tsx, Checkbox.tsx (native, indeterminate), Overlay.tsx (Modal with dirty-Esc discard question and focus return, imperative confirm() with safe-first focus for danger, PopoverButton/Popover with anchor positioning), Drawer.tsx (non-modal aside, focuses heading, restores focus). CSS appended to ui/src/index.css (`.vp-check`, `.vp-slider`, `.vp-dialog*`, `.vp-popover*`, `.vp-drawer`).

Tests: `cd ui && npm test && npm run build`: 64/64 pass, typecheck and build ok. Keyboard behaviour for these is for keyboard.test.ts and e2e units (not run here).

Dependency follow-ups: used Spinner/Button/Field/useFieldIds as suggested; visual check left for the shots unit.

Decisions: see spec-errata/kit-choices-overlays.md.

Follow-ups: shell unit sets `--vp-topbar-h`; wire Esc for Drawer in the keyboard handler; add a reset icon; e2e coverage of Modal/confirm/Drawer.
