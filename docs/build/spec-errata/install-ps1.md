# install-ps1 errata
- SPEC 4.13 step 2/3: "second run changes nothing" is read as no change in installed state (packages, icon, shortcut, settings). UI dist and launcher exe are rebuilt on every run (mtimes change, content equivalent); skipping rebuilds was not specified. Decision: keep always-rebuild (cheap, avoids stale output).
