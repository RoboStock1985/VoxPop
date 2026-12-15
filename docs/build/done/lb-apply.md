# lb-apply: done
Applied patches/lyrebird-gpu-lease-v1.diff to c:\repos\MusicPrompter, uncommitted (11 files). Details: docs/build/lyrebird-patch/applied.md.
Tests: apply-real exit 0; test-real 1056 passed on the second full run (first had 1 flaky timing failure, see errata); git status lists only the patch's 11 files.
Follow-ups: owner reviews the patch in LyreBird; the `*.diff text eol=lf` .gitattributes item (skel-repo/owner); the flaky LyreBird test_an_unacknowledged_cancel_kills_the_worker under full-suite load. Left from lb-patch-diff for others: the hygiene rewording (skel-launcher), the open owner items.
