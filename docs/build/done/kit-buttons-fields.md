# kit-buttons-fields: done
Built: Button, IconButton (Button.tsx; all variants/sizes/busy/pressed/note/shortcut/disabled title, `disabledReason` on IconButton), PlayButton, Field (+ `useFieldIds` context), TextInput, TextArea (8 rows, code-point count), Select, NumberField (commit on blur/Enter, valid only), SearchField. `.vp-spinner` + keyframes added to ui/src/index.css.
Files: ui/src/kit/{Button,PlayButton,Field,fields}.tsx, ui/src/index.css.
Tests: `cd /c/repos/VoxPop/ui && npm test && npm run build`: 64 pass; typecheck and vite build pass. (No component render tests: no DOM test env in this skeleton; e2e/shots belong to later units.)
Decisions: see docs/build/spec-errata/kit-buttons-fields.md. Button default variant is `secondary`, IconButton default `quiet`.
Follow-ups from dependencies: none were meant for this unit.
Follow-ups: Progress unit can reuse `.vp-spinner`; Segmented/Slider/etc. can use `useFieldIds` and `buttonClasses`/`titleWith` exported from Button.tsx; visual check in the shots unit.
