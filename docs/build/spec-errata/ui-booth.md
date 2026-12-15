# ui-booth errata
- §18.6.6 "a Select of the voices §6 lists": there is no voices route in the M0 client. Decision: an Engine select plus a Voice select built from installed engines' `presets` in `/state` (engine `models[default].max_chars`, else 350, is the limit). Perform sends `voice: {preset}`.
- §12 work-item state words are not enumerated in what I read. Decision: queued/waiting/pending -> Waiting; running/rendering/performing -> Performing; checking; cancelled/canceled; failed/error; done/succeeded/finished/complete -> no text. Unknown states show the raw state.
- Take numbering: "Take {n}" is the row's position counting oldest first across all Booth lines (takes plus take-less work items).
- "take (unmastered)" is carried in the PlayButton label ("Play take 2 (unmastered)").
