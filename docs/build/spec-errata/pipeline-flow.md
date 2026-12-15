# pipeline-flow: spec errata and decisions

- **§6.9 table vs §15.8 (the 350-character limit).** §6.9 says `400 text_too_long`; §15.8 says
  `bad_request` with `details` `{"field": "text", "limit_chars": 350}`. *Decided:* code
  `text_too_long` (§6.9's table is the route's contract) with §15.8's details. The limit is
  `registry.capability_facts(model)["safe_chars"]` (350), counted on the NFC text without its
  fault tokens, so the registry's host limit (`max_chars` 1000) is not what the API enforces.
- **§0 rule 5 vs §9.5.1 (fault tokens).** The text is stored exactly as typed
  (`segment_texts.manuscript_text` keeps the tokens); `spoken_text`, the take's `spoken_text` and
  every command carry the text with the tokens removed. `build_request` re-derives the faults
  from the stored manuscript text, so a requeued item (§10.9.3) is dispatched with the same
  faults. No extra column was needed.
- **§9.5.2 (`at: load` faults).** A `GpuRequest` carries one command; the `load` the arbiter sends
  has no fault field. *Decided:* load-stage faults are placed on the `tts.generate` command, as
  `place_faults(model_loaded=True)` does. A `cuda@load` on a cold host therefore fires at the
  generate. Left for the arbiter owner (follow-up).
- **§6.9 (event order).** "The `take` event before the `work_item` event that marks the item
  done" is kept for both items: the take event (verdict) comes before the check item's `done`
  event. §6.9's list reads "check item's `work_item` events, and a second `take` event"; the
  take-before-done rule was applied to both, and the check item's first event comes when the take
  brings it (after the first `take`, before the generate's `done`).
- **§16.1 (`nq_placement`).** `TakeWriter` queues the check at lane `cpu` (it isn't mine to
  change). With placement `gpu`, `Flow.apply` moves the new check to lane `gpu` right after the
  take commits; in that mode the flow registers no `cpu` runner, so nothing can dispatch the check
  in between. A GPU check that fails (error outcome) fails its item (`Scheduler._run_gpu`) rather
  than recording a `not_run` check; the CPU placement records `not_run` (§16.5). Follow-up.
- **§12.7 item 4 (best take).** nq-gate does not circle. M0's rule, in `Flow._circle_best`: a take
  of the line's current text is circled when the line has none, or when it ranks strictly better
  (verdict `pass` < `listen` < `retry` < `not_run`, then the check's `wer`); the owner's circle is
  never taken. `circled_by` is `nq`; `circled_reason` names the gate and verdict. A `not_run` take
  is circled when it is the only one, so `segments.state` ends `listen`, never `pass`.
- **Judge for a failed check.** A check that didn't run takes `nq.fake_judge` in fake mode;
  otherwise the judge from the NQ worker's last `ready` (`ready.judges`), else
  `nq.no_judge(model, placement)`.
- **The judge model** is `faster-whisper-large-v3` (`Flow(judge_model=...)`); no setting names it
  in M0.
- **Voices.** M0 accepts only `{"preset": "default"}` (the built-in voice, `voice_key` null);
  `voice_id` is refused with `bad_request` until M1a.
