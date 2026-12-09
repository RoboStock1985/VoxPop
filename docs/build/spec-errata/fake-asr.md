# fake-asr errata

- **§9.4 step 2 / §9.3.4 (word text).** The sidecar's `said[].word` holds the bare word and a separate
  `punct` field (fake_tts), while §8.9.2 says reported words keep the punctuation. Decision: the ASR
  reports `word + punct` (a `heard_as` word gets `punct` appended too).
- **§9.4 step 3 (empty transcript segment).** Not specified what a deaf/silent take reports for segments.
  Decision: one empty-text segment spanning 0..duration, `no_speech_prob` 0.95, `avg_logprob` -1.0,
  `compression_ratio` 0.0.
- **§9.5 (command-level ASR faults).** `mishear` on the command (not the sidecar) picks words by hash of
  key and index, avoiding already-misheard ones; `asr_slow` factors multiply; `deaf` beats `mishear`.
  Order: `asr_fail` raises first, then `asr_hang` sleeps, then the timed wait. Non-ASR faults on the
  command are ignored.
- **§9.4 step 1 (unreadable audio).** A missing or undecodable file is also `bad_request`.
- **§9.4 step 6.** Cancel is checked in 20 ms steps during the timed wait; `asr_hang` ignores cancel.
