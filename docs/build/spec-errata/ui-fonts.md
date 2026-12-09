# ui-fonts errata

- SPEC 18.4 ("a build check finds no http:// or https:// URL in ui/dist's CSS"): Tailwind's built CSS
  starts with a licence comment containing `https://tailwindcss.com`. It is not a font URL. Decision:
  the unit's test checks `index.css`/`index.html` for remote `url()`/`@import`/Google Fonts hosts; any
  future dist check must ignore comments or only look inside `url(...)`.
- Versions confirmed on the release pages: Inter 4.1, JetBrains Mono 2.304 (as the SPEC guessed).
