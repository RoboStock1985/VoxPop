# ui-tokens errata
- SPEC 18.3.4 rule 4 says App.tsx mirrors data-motion on <html> (LyreBird App.tsx:24-30); VoxPop's current ui/src/App.tsx does not set it yet (grep finds no data-motion). Decision: CSS and the `reduced:` variant are ready; wiring is left to the unit owning App.tsx / shell.
- SPEC 18.3.4 rule 5 lists the reduced-motion CSS but also `scroll-behavior: auto`; implemented with !important in the same rule.
- LyreBird's `--font-*`/`--text-*` reset pattern reused (`--color-*: initial` etc.); also reset `--ease-*` so only the three SPEC easings exist.
- Pairs in SPEC's contrast table were recomputed by the test; all pass. Rows for onair-ink/onair were tested at 4.5 and onair/surface at 3.
