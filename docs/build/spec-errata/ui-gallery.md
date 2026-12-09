# ui-gallery spec errata

- **§18.11.1 `chip-fixtures.json`**: belongs to section 15 (a later unit); not created here. `fixtures.ts` holds only what sections 01-12 need.
- **§18.11.2 section 04 (motion)**: no "working dot" or "entrance" classes exist in `index.css`, and I may not edit it. Decision: the gallery defines its own demo keyframes (`g-enter`, `g-dot`, `g-slide`) in a `<style>` in Gallery.tsx, using the motion tokens. The real working dot (status chip) is a later unit's; swap the demo for it then.
- **§18.11.2 section 05**: "on white" uses the CSS keyword `white` (the no-hex-colour test forbids hex in .tsx).
- **§18.11.2 section 12 (spend Meter)**: `Meter` formats its aria-label in GB; a spend meter is money. Decision: shown with Meter (parts of one bar, 100 = budget) with tones teal under 85%, amber from 85%, fail at 100%, a visible "N% of budget" caption; the aria-label wording is wrong for spend. Needs a `unit`/format prop on Meter (kit-status unit) when spend is wired (§18.8.6).
- **§18.11.1 `data-demo-state`**: put directly on the button element (hover, focus, pressed). The pressed demo also sets `aria-pressed`.
