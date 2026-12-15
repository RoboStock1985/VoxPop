# lb-apply errata
- STATUS 2026-12-08 / test-real: the first full fake run had one failure in a timing-sensitive scheduler
  test (cancel_ack_s=0.5); it passed in isolation twice and in a full rerun. Decision: treat as a flake, not a patch defect; owner may widen that test's timeout.
