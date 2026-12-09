# Errata: kit-buttons-fields
- SPEC 18.7.1 (Field): lists only hint and aside, but the field family says the error shows "under the field". Decision: Field takes an optional `error` (linked by aria-describedby, marks controls invalid through context); controls also accept their own `error` prop.
- SPEC 18.7.1 (Spinner): lives in kit/Progress.tsx (another unit), but Button's busy state needs one now. Decision: a `.vp-spinner` CSS class in index.css and a tiny local `Spinner` in Button.tsx; the Progress unit may reuse the class.
- SPEC 18.7.1 (TextArea "grows to 8 rows"): implemented as rows = clamp(line count, 3..8), then scroll.
