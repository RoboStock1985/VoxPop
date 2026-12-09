# ui-gallery: done

Built the gallery page, sections 01-12 (colour with live contrast, type, space, motion, app icon, icon set, buttons, fields, choices, slider, badges, progress/meters).

Files: ui/gallery.html, ui/src/gallery/main.tsx, Gallery.tsx, fixtures.ts; edited ui/vite.config.ts (second Vite entry `gallery`).
`?motion=reduce` sets `data-motion="reduce"` on <html>. `data-gallery-ready="true"` is set after the six font faces load, `document.fonts.ready`, and one animation frame. Hover/focus/pressed demos carry `data-demo-state`.

Tests: `cd /c/repos/VoxPop/ui && npm test && npm run build`: 75/75 pass, typecheck clean, `dist/gallery.html` emitted. Also checked in installed Chrome against dist: 12 sections, `data-gallery-ready` set, no console errors, contrast computed (ink on bg 15.95:1).

Dependency follow-ups: used Spinner, Button, Field, Meter etc. as suggested; none else were for this unit.
Decisions: see spec-errata/ui-gallery.md.
Follow-ups: sections 13-20 (later units) append to Gallery.tsx and add `chip-fixtures.json`; the shots unit forces `data-demo-state` pseudo-classes and checks visuals; engine must serve /gallery.html statically (§6); Settings > About link; Meter needs a spend/unit format.
