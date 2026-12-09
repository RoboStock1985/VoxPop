# ui-keyboard errata
- §18.10.3: the table lists Review keys "as PLAN §4.3 lists them" without saying which does what, and the Lab keys are "M4a's choice". Decision: Review map is Space/P play, J/K next/prev, Enter accept, X reject, R redo, E edit, C comment, A audition (guesses, M1c may rename; the no-clash test guards it). Lab has no bindings yet.
- §18.10.1 rule 6 says `dialog:modal`; implemented as querySelector('dialog:modal'), not LyreBird's `dialog[open]`.
- "?" matches on `key` only, so Shift is not checked (layout-dependent).
- Ctrl+K and Meta: Meta counts as Ctrl for chords.
