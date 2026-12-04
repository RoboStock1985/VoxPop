<!-- Research note: Professional audiobook production: technical and craft standards -->

> Research note, 2026-12-04, produced by the `voxpop-plan-research` workflow (Claude Code subagents) while VoxPop was being planned. Web claims were then fact-checked by an independent skeptical agent; the verdicts are at the end. Treat anything marked refuted or partially correct as corrected by the fact-check.

# Audiobook production standards VoxPop should enforce (research as of 2026-12-04)

**How this was sourced.** I used official sources first. ACX's live help centre needs JavaScript and would not load, and archive copies were blocked. ACX facts therefore come from ACX's own dated blog posts, plus help-page text visible in the search index (marked "ACX help, indexed"). Secondary sources carry their dates. "Convention" means a craft norm, not a platform rule.

## 1. What matters most for the plan
- **Whether AI narration may be distributed is the binding limit, not the audio specs.**
  - ACX/Audible takes human narration only, unless it authorises otherwise.
  - Voices by INaudio reportedly takes non-human narration only from Google Play Books or ElevenLabs.
  - Spotify accepts named digital-voice providers.
  - Kobo accepts AI narration labelled "Synthesized Voice".
  - Apple requires explicit disclosure.
  - Books made with local models (Chatterbox, Qwen3-TTS, VoxCPM2) have their clearest routes through Kobo, direct sales (M4B) and any aggregator that accepts them.
- **Make ACX's numbers the default "retail-safe" profile.** Most aggregators copy them.
- **Keep one lossless master per chapter (mono, 44.1 kHz).** Derive every deliverable from it: the ACX MP3 set, the Apple single track with chapter XML, the Google zip, M4B, EPUB 3 Media Overlays and WebVTT.
- **Copy Audible Studios' two-pass QC.** Use Whisper alignment as the proof-listener and patch whole sentences.
- **Record provenance per segment** (model, voice, AI share) so that credits and AI labels can be generated automatically.

## 2. ACX / Audible requirements
| Area | Requirement | Source |
|---|---|---|
| Encoding | MP3, constant bit rate, at least 192 kbps (256 and 320 kbps accepted), 44.1 kHz. No VBR or joint stereo. All files mono or all stereo; ACX "strongly recommends" mono | [ACX blog 2014-07-17](https://www.acx.com/mp/blog/how-to-succeed-at-audiobook-production-part-4); ACX help, indexed |
| Structure | One chapter or section per file, starting with its header read aloud. At most 120 min per file; 2013 and 2017 posts also cap files at 170 MB. Split long chapters at a natural break ("Chapter X, continued"). Opening credits, closing credits and the retail sample are separate files | [2013-01-14](https://www.acx.com/mp/blog/why-did-my-title-fail-qa-part-1), [2017-09-22](https://www.acx.com/mp/blog/check-your-production-before-you-wreck-your-production) |
| Levels | −23 to −18 dB RMS per file; peaks no higher than −3 dB; noise floor no higher than −60 dB RMS | [2015-10-22](https://www.acx.com/mp/blog/mastering-audiobooks-with-alex-the-audio-scientist) |
| Head and tail | No more than 5 s of room tone at each end, checked automatically since December 2021. The live page (indexed) recommends 1–5 s. The older rule was 0.5–1 s at the head and 1–5 s at the tail | [2021-12-03](https://www.acx.com/mp/blog/turn-up-the-feedback-acx-audio-analysis-now-checks-spacing), [2015-09-17](https://www.acx.com/mp/blog/editing-and-spacing-with-alex-the-audio-scientist) |
| Credits | Opening must state the title, author(s) and narrator(s). Closing must "indicate finality"; older wording required at least "The End" | [ACX help, indexed](https://help.acx.com/s/article/acx-audio-submission-requirements) |
| Retail sample | 1–5 min. Starts with narration, not credits or music. No explicit or mature content. Take it from early in the book to avoid spoilers | ACX help, indexed; 2014 blog |
| Narrator | Human only unless ACX authorises otherwise. A secondary source reports this was made explicit on 15 April 2026 ([Inkfluence, 2026-08-28](https://www.inkfluenceai.com/blog/ai-narration-audible-acx-policy-2026)). The sanctioned AI routes are KDP Virtual Voice ([invite-only beta, US only](https://kdp.amazon.com/en_US/help/topic/GJSXT4GZLP4PL62B)) and ACX's Voice Replica beta | |

Size limit worked out from the numbers above: if the 170 MB cap still applies, a 120-minute file fits only at 192 kbps. At 320 kbps the limit is about 71 min. Check file size as well as duration.

## 3. How ACX-style checks measure
- **What ACX automates.** Audio Lab ([2020-07-21](https://www.acx.com/mp/blog/sound-check-audio-lab-launches-on-acx)) checks "seven metrics". It names five: RMS, peak, bit rate, bit-rate method and sample rate. A forum copy of the FAQ adds mixed channels and duplicate files. Spacing checks were added in 2021. ACX's [FAQ](https://help.acx.com/s/article/acx-audio-analysis-tool-faq-s) says the tool cannot detect editing, extraneous-noise or dynamics problems. Noise floor is judged by human QA.
- **ACX Check, the usual home test** ([Audacity plugin docs](https://plugins.audacityteam.org/analyzers/loudness-compliance-checks)):
  - Peak is the highest sample in the selection.
  - RMS is "the RMS level of the selected audio". No weighting or gating is described, so pauses pull it down.
  - Noise floor is "the RMS level of the quietest 500 milliseconds".
  - The minimum selection is 0.5 s.
  - A stretch quieter than the rest, such as spliced digital silence, gives a false reading.
- **Open questions.**
  - ACX publishes its limits but not how it calculates them.
  - Audacity uses plain mathematical RMS, so a full-scale sine reads −3.01 dB. AES17-style meters read about 3 dB higher ([Audacity forum](https://forum.audacityteam.org/t/why-the-rms-is-negative-in-audacity/111213)).
  - Users report Audio Lab and ACX Check disagreeing by several dB. A 2021 forum post claims ACX strips long silences before measuring RMS; this is unverified.
  - ACX does not say whether peak means sample peak or true peak.
- **How VoxPop should check (my recommendation).**
  - Measure the decoded final MP3, not the WAV.
  - Pass only when both whole-file RMS and speech-only RMS (pauses removed) fall between −22 and −19 dB. Aim for −20.
  - Set the limiter ceiling to −3.5 dBFS.
  - This matches Audacity's official chain: low-roll-off EQ, normalise to −20 dB RMS, soft limiter at −3.5 dB, then ACX Check. Audacity warns that heavy noise reduction fails human QC as "over-processing" ([Audacity](https://support.audacityteam.org/au3/audio-editing/audiobook-mastering)).
  - Never gate background noise down to absolute zero. ACX failed books whose room tone switched on and off or whose word endings were clipped ([2013-01-18](https://www.acx.com/mp/blog/why-did-my-title-fail-qa-part-5)).
  - Report LUFS as well. For podcasts, Apple asks for −16 LKFS ±1 dB with true peak no higher than −1 dBFS ([Apple](https://podcasters.apple.com/support/audio-requirements)).

## 4. Where other platforms differ
| Platform | Structure | Audio | Notes |
|---|---|---|---|
| Apple Books ([Spec 5.3.5, Dec 2024](https://help.apple.com/itc/audiobooksspec/en.lproj/static.html)) | A single track if the book is under 23 h. Chapters go in the metadata as start time (HH:MM:SS.sss) plus title (255 bytes max). Chapters may not span tracks. Up to 25 tracks, each at least 60 min | WAV, CAF, M4A (AAC or ALAC) and FLAC are preferred over MP3. At least 22.05 kHz and 16-bit. Bit rate constant within a track. MP3s converted to WAV are rejected | Cover RGB, at least 3000×3000. The preview starts 90 s in by default. No loudness rule |
| Google Play ([file guidelines](https://support.google.com/books/partner/answer/3424254?hl=en)) | `ID_1of1`, `ID_XofY` or `ID.zip`; `.lpf` accepted. 5 min to 100 h | MP3 at least 128 kbps mono or 256 stereo. AAC above 128 mono or at least 256 stereo. FLAC/WAV 16-bit, at least 44.1 kHz. Lossless preferred. Start and end with silence where possible ([policy](https://support.google.com/books/partner/answer/7626222?hl=en)) | Cover 1024–7200 px |
| Kobo (help pages block fetching; details from the search index) | Chapter files plus one sample file. Direct delivery uses a JSON manifest with a table of contents. At most 1500 files | MP3, at least 192 kbps recommended. Kobo re-encodes anything at 96 kbps or more down to 64 kbps | |
| Spotify for Authors ([help](https://support.spotify.com/ng/authors/article/uploading-audiobooks/)) | Chapter files with clear titles, plus a sample | MP3, WAV or FLAC | Cover 3000×3000 recommended |
| Voices by INaudio (formerly Findaway Voices; [Spotify help](https://support.spotify.com/us/authors/article/spotify-for-authors-voices-by-inaudio/)) | Distributes to other retailers, including Audible and Apple | Its spec page needs JavaScript and would not load. [Reedsy (2025-09-10)](https://reedsy.com/blog/voices-by-inaudio-review/) reports 0.5–1 s head, 1–5 s tail and chapters of at most 120 min | |
| Authors Republic ([spec, 2025-11-25](https://www.authorsrepublic.com/learn/blog/57/understanding-audio-requirements)) | Credit tracks at most 2 min each. Sample 1–5 min. At most 119 min per track | ACX levels and encoding. Asks for 1–5 s of silence, not room tone, at each end | |

A 192 kbps stereo MP3 passes ACX but fails Google's 256 kbps stereo minimum. Mono masters avoid the problem.

## 5. AI narration: who accepts it and how to label it
| Channel | Accepts local or third-party TTS? | Disclosure required |
|---|---|---|
| ACX/Audible | No, unless authorised | Audible labels Virtual Voice titles |
| Voices by INaudio | Only if made with Google Play Books or ElevenLabs (Reedsy, 2025) | |
| Spotify for Authors | Accepts "providers like Google Play Books, ElevenLabs, and more". The ElevenLabs route is to upload ElevenLabs' own file package ([newsroom, 2025-02-20](https://newsroom.spotify.com/2025-02-20/spotify-opens-up-support-for-elevenlabs-audiobook-content/)). Not shared with referral partners ([help](https://support.spotify.com/authors/article/digital-voice-narration/)) | Tick the digital-voice box. The description then starts "This audiobook is narrated by a digital voice." |
| Kobo | "gladly accept" AI narration | List the narrator as "Synthesized Voice", "Female Synthesized Voice" or "Male Synthesized Voice" ([FAQ](https://kobowritinglife.zendesk.com/hc/en-us/articles/360058976312-FAQ-Audiobooks)) |
| Apple Books | Allowed with disclosure ([Formatting Guidelines 1.3.2](https://help.apple.com/itc/audiobooksstyleguide/en.lproj/static.html)) | Say so in the title or narrator field and in the description. Use the "AI Generated by" role for AI-generated content |
| Google Play | Runs its own auto-narration beta. Its published policies do not mention third-party TTS | |
| Industry naming guidelines ([APA and the UK Audio Publishers Group, Dec 2024](https://www.audiopub.org/naming-guidelines-for-ai-narrated-audiobooks)) | | Use "AI Voice" for a generic synthetic voice and "Authorized Voice Replica" for a licensed copy of a specific person's voice. Example credit: "Narrated by: Amir (AI Voice)". Label when more than 10% of the voice is AI |

## 6. M4B packaging
- **What M4B is.** An MPEG-4/QuickTime file holding AAC audio. The Library of Congress describes .m4b as "bookmarkable" AAC for audiobooks ([LoC](https://loc.gov/preservation/digital/formats/fdd/fdd000110.shtml)). It is a format for listeners and direct sales; no retailer above asks for it.
- **Codec (convention).** AAC-LC, 44.1 kHz, mono, 64–96 kbps. Use 128 kbps stereo for dramas with music.
  - Apple's spoken-word podcast guidance is 64–128 kbps mono.
  - Kobo itself streams at 64 kbps.
  - Avoid HE-AAC (convention).
  - Use faststart, which puts the file index at the front for streaming.
- **Chapters.**
  - QuickTime chapters are a text track with one sample per chapter, linked by a `'chap'` reference ([Apple](https://developer.apple.com/documentation/quicktime-file-format/chapter_lists.md)).
  - Nero chapters live in `moov/udta/chpl`.
  - ffmpeg writes both by default ([docs](https://ffmpeg.org/ffmpeg-formats.html)).
  - Apple players read only the QuickTime chapters ([ATL.NET wiki, 2025-01-25](https://github.com/Zeugma440/atldotnet/wiki/Focus-on-Chapter-metadata), secondary). The Python tagging library mutagen reads only the Nero ones ([docs](https://mutagen.readthedocs.io/en/latest/api/mp4.html)).
  - Write and verify both.
- **Tags.**
  - Title: `©nam` and `©alb`. Author: `©ART` and `aART`.
  - Narrator: `©wrt` (the composer field), by community convention; [Audiobookshelf](https://www.audiobookshelf.org/docs/documentation/libraries/book-library/directory-structure) reads it that way. Audible's own files use `©nrt`.
  - Also `desc`, `cprt` (copyright), `stik`=2 for "audiobook" ([libmp4v2](https://www.github.com/sergiomb2/libmp4v2/wiki/iTunesMetadata)), and `covr` for the cover (JPEG or PNG).
- **Cover master.** 3000×3000 RGB satisfies Apple (at least 3000), ACX (at least 2400, at most 8 MB), Spotify and Google.
- **One file or many.** ACX, INaudio, Authors Republic, Spotify and Kobo take one file per chapter. Apple takes a single track plus chapter XML. Google takes either. M4B is one file with chapters built in.

## 7. Credits, sample, structure, room tone
- **Credits (convention beyond the ACX minimum).**
  - Opening: "[Publisher] presents [Title], written by [Author], narrated by [Narrator]."
  - Closing: "This has been [Title], written by…, narrated by…. Copyright [year] [holder]; production copyright [year] [producer]. The End."
  - The [Arizona Talking Book Library script](https://lbphwiki.aadl.org/_media/az1a_narrator_manual.pdf) (2018) uses the same pattern.
  - For AI narration, speak the same label that goes in the metadata.
- **Front and back matter (convention; [ScribeCount, 2026-07-03](https://scribecount.com/author-resource/audiobook-creation-guide/audiobook-formatting-guide)).** Skip the title page, table of contents and copyright page. Read the dedication, epigraphs and author's note.
- **Headers.** Read every section header aloud. Apple says chapter titles must not simply repeat track numbers.
- **Room tone defaults.** A 1.0 s head and a 2–3 s tail satisfy every rule above; 5 s is the hard maximum. Use room tone for ACX and silence for Authors Republic.
- **Sample.** Export 1–5 min of early narration. Apple builds its own preview.

## 8. Pacing and pauses (conventions)
- ACX estimates about 9,300 words per finished hour, roughly 155 words per minute ([help, indexed](https://help.acx.com/s/article/how-long-will-my-narrated-audiobook-be)). Use this for runtime estimates. Flag chapters far outside it, say below 140 or above 175 words per minute (heuristic).
- The Library of Congress talking-book service (NLS) advises narrators to treat punctuation marks as "clues. Not orders." The advice is from Ray Hagen (1997), reproduced in the Arizona manual. Pausing at every mark sounds mechanical, so do not map every comma to a fixed pause.
- Starting defaults (heuristics; no platform sets these):
  - comma or clause: 0.15–0.35 s, only where the phrasing needs it
  - sentence: 0.5–0.8 s
  - paragraph: 0.9–1.4 s
  - scene break: 2–3 s (ScribeCount)
  - after a chapter heading: 1.2–2 s
- For reference, Google Play's auto-narration lets you set pauses of 0.5–2.0 s ([Google](https://support.google.com/books/partner/answer/14182859?hl=en)). Azure's SSML pause strengths run from 250 to 1250 ms ([Microsoft](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/speech-synthesis-markup-structure)).

## 9. Consistency and common rejection reasons
- **Consistency.** ACX wants files "consistent in overall sound and formatting", with chapters mastered to matching levels.
  - Suggested gates (convention): chapter RMS within 1 dB of each other; the same processing chain, voice settings and format throughout; a constant noise bed.
  - Mixing TTS digital silence with recorded pickups produces the same on-off effect as bad gating.
- **ACX rejection reasons** (QA series 2013, "Top Five" 2017):
  - wrong file grouping (the "number one" cause)
  - outtakes
  - hum or distortion, and one-off noises
  - over-processing
  - gating artefacts
  - mouth noise, and clicks at file edges
  - long silences mid-file
  - encoding errors
  - levels out of range
  - wrong spacing
  - missing headers, or chapters out of order
- **Apple rejection reasons:** static, distortion, skipping and incomplete audio.

## 10. Proof-listening and pickups
- **The Audible Studios method** ([2013-07-30](https://www.acx.com/mp/blog/how-to-review-your-final-audio-the-audible-studios-way)) uses two full listens against the manuscript.
  - Edit pass: noises, breaths, plosives, pacing, and consistency between sessions.
  - QC pass: word accuracy, pronunciation, and consistent names and accents.
  - Errors go on a QC sheet.
  - Pickups re-record the sentence before and after each error as well, so the patch is seamless. Gaps are filled with room tone.
  - Time budgets: editing 3× the finished runtime, QC 1.2×.
- **What ACX QA covers.** It checks the requirements but does not listen end to end. Rights holders review a first 15-minute checkpoint ([2023-07-07](https://www.acx.com/mp/blog/all-ears-a-comprehensive-guide-to-reviewing-your-audio)).
- **Note-taking.** LibriVox's guide asks for notes as mm:ss plus a snippet of text, and says to fix errors from last to first so the timecodes stay valid ([LibriVox](https://wiki.librivox.org/index.php/Guide_for_Proof-listeners)).
- **How this maps to VoxPop.**
  1. Whisper alignment generates the pickup list.
  2. Regenerate the whole sentence span for each pickup.
  3. Crossfade at sentence boundaries.
  4. Patch in reverse order, or use an edit list.
  5. Re-run QC on the patched audio.
  6. Keep a pronunciation lexicon for each book.

## 11. Text–audio sync
- **EPUB 3.3 Media Overlays** ([W3C, dated 13 Jan 2026](https://www.w3.org/TR/epub-33/)):
  - Built on a subset of SMIL 3.0: each `<par>` pairs a text fragment with an audio clip (`clipBegin`/`clipEnd`).
  - Each content document's manifest entry needs a `media-overlay` attribute.
  - `media:duration` is required for each overlay and for the whole book, and the two should agree within ±1 s. `media:active-class` is also needed.
  - Sync is only as fine as the markup, so wrap each sentence in a span.
  - Core audio formats are MP3, AAC-LC in MP4, and Opus in Ogg. Apple's read-aloud audio is AAC at 256 kbps, stereo.
- **W3C Audiobooks** ([2020](https://www.w3.org/TR/audiobooks/)) uses a JSON-LD manifest with a reading order, durations and `#t=` chapter fragments. It is packaged as LPF, which Google accepts. The JSON Synchronized Narration format is still a draft.
- **Subtitles and transcripts.**
  - WebVTT is a W3C Candidate Recommendation Draft (May 2026). Files start with "WEBVTT" and use hh:mm:ss.ttt timestamps.
  - SRT is a de facto standard with no formal spec.
  - Apple Podcasts ingests VTT or SRT transcripts ([Apple](https://podcasters.apple.com/support/5316-transcripts-on-apple-podcasts)).
- **Audible's Whispersync for Voice** required a 97% match between audio and text ([ACX 2013](https://www.acx.com/mp/blog/why-did-my-title-fail-qa-part-3)).
- **For VoxPop:** generate the SMIL overlays and VTT files from the same alignment data.

## 12. Gaps
- I saw ACX's current help wording (spacing, the AI clause) only through the search index. Check it on acx.com before relying on exact wording.
- I could not read INaudio's current spec or AI rules first-hand.
- Kobo's help pages returned 403 errors.
- ACX does not publish its RMS method.
- The pause values in section 8 are heuristics, to be tuned by ear.

---

## Key claims and fact-check verdicts

| ID | Impact | Claim | Verdict | Correction / note | Evidence |
|---|---|---|---|---|---|
| C1 | high | ACX per-file levels: each file must measure between -23 dB and -18 dB RMS, peaks no higher than -3 dB, and noise floor at most -60 dB; all chapters mastered to consistent levels. | confirmed | The ACX blog gives each file as -23 to -18 dB RMS, -3 dB peak values ('peaks to be under -3dB') and a maximum -60 dB noise floor. Mastering brings all chapters to matching levels, and the book must be 'consistent in overall sound and formatting'. Secondary pages that cite the ACX requirements page (revised 15 Apr 2026) show no change to these numbers. | https://www.acx.com/mp/blog/mastering-audiobooks-with-alex-the-audio-scientist |
| C2 | high | ACX encoding and file rules: MP3 at 192 kbps or higher, constant bit rate (no VBR or joint stereo), 44.1 kHz; all files mono or all stereo (ACX strongly recommends mono); one chapter per file; each file no longer than 120 minutes. | confirmed | The page says: at least 192 kbps, no VBR, no joint stereo, 44.1 kHz, all mono or all stereo ('strongly recommend mono'), a single chapter per file, no longer than 120 minutes. The words 'constant bit rate' come from ACX's requirements page and its CBR check message, not from this blog post. | https://www.acx.com/mp/blog/how-to-succeed-at-audiobook-production-part-4 |
| C3 | high | Since December 2021 ACX's automated audio analysis checks spacing: files must have no more than 5 seconds of room tone at their beginning and end (older rule: 0.5-1 s head, 1-5 s tail). | confirmed | ACX blog, 3 Dec 2021: Audio Lab and Audio Analysis both now check spacing, and files must have no more than 5 s of room tone at each end. The older 0.5-1 s head / 1-5 s tail rule appears in ACX's archived May 2021 requirements (seen via search index). The current help page reportedly recommends 1-5 s at both ends, and the automated check reportedly flags a head under 0.5 s or a tail under 1 s. Target about 1 s at the head and 1-5 s at the tail. | https://www.acx.com/mp/blog/turn-up-the-feedback-acx-audio-analysis-now-checks-spacing |
| C4 | high | ACX Check (the standard home compliance check) reports the noise floor as the RMS level of the quietest 500 ms of the selection, RMS as the level of the whole selection, and peak as the maximum; minimum selection is 0.5 s and a quieter region (e.g. digital silence) gives a false value. | confirmed | The doc defines noise floor as the RMS of the quietest 500 ms, RMS as the level of the whole selection, and peak as the maximum, with a minimum selection of 1/2 s. It says 'If one part of the selection is quieter than the rest, you will get a false value'. The 'digital silence' example is the agent's own illustration and is not in the doc. The doc also says ACX has extra quality standards that this tool does not measure. | https://plugins.audacityteam.org/analyzers/loudness-compliance-checks |
| C5 | medium | ACX's automated audio analysis cannot detect editing, extraneous-noise or dynamics problems; these (and noise floor) are judged later by the human QA team, so producers must self-check them. | confirmed | The ACX FAQ (seen via search index; the page is rendered by JavaScript) says editing, extraneous noise and dynamics cannot be detected by the tool and may be found by the QA team. The ACX blog of 20 Feb 2020 says QA looks for 'spacing, noise floor, and other issues that can't be detected by the tool'; the automated check has covered spacing since Dec 2021. A secondary checker quotes the tool as not detecting noise floor or editing errors. | https://www.acx.com/mp/blog/feedback-without-distortion-audio-analysis-is-here |
| C6 | high | ACX opening credits must state the audiobook's title, author(s) and narrator(s); closing credits must indicate finality (older wording: at minimum 'The End'); credits are separate files (live page seen via search index). | confirmed | Checked only through search-index snippets: the page redirects to a JavaScript-rendered www.acx.com/help page that could not be read. Two independent snippets agree that opening credits name the title, author(s) and narrator(s), that closing credits must show the book has ended (older wording: at minimum 'The End'), and that the credits are separate files. | https://help.acx.com/s/article/acx-audio-submission-requirements |
| C7 | high | ACX requires human narration unless otherwise authorized and prohibits unauthorized TTS/AI recordings; reportedly made explicit in an update of 15 April 2026 (secondary vendor source dated 2026-08-28). Sanctioned AI routes are KDP Virtual Voice and the ACX Voice Replica beta. | partially | The substance is right: human narration unless otherwise authorized, and unauthorized TTS/AI is prohibited. The rule is not a 2026 change, though. ACX's archived May 2021 requirements (seen via search index) already said 'must be narrated by a human. Text-to-speech recordings are not allowed.' 15 Apr 2026 is simply the page's last-revised date as reported by vendors, and what changed that day is unverified. The routes are also wider than stated, though all are run by Amazon. KDP Virtual Voice is a KDP program, not ACX. Voice Replica is an invite-only narrator beta. Audible also makes AI-narrated titles with select publishers using its own voices (TechCrunch, 13 May 2025). None of these accepts audio from third-party or local TTS. | https://webcf.waybackmachine.org/web/20210510175948/https://www.acx.com/help/acx-audio-submission-requirements/201456300 |
| C8 | medium | ACX QA rejects improper noise gating (room tone switching on and off, clipped word endings); room tone should stay steady and never fall to absolute zero. | confirmed | ACX blog, 18 Jan 2013: badly used gates make room tone 'cut in and out' and cut words off. 'your room tone should not change at all' and 'Your audio should never drop to absolute zero.' The post is old but consistent with current QA guidance. | https://www.acx.com/mp/blog/why-did-my-title-fail-qa-part-5 |
| C9 | high | Apple Books Audiobooks Spec 5.3.5 (Dec 2024): books under 23 h are delivered as a single track, with chapters defined in metadata by chapter_start_time (HH:MM:SS.sss) and chapter_title (max 255 bytes); WAV/CAF/M4A/FLAC are preferred over MP3; at least 22.05 kHz/16-bit; constant bit rate per track; cover RGB at least 3000x3000. | confirmed | Spec 5.3.5, Dec 2024: books under 23 h must be a single track; <chapter_start_time> uses HH:MM:SS.sss and <chapter_title> has a strict 255-byte limit; 'All other source formats listed are preferable to MP3'; 22.05 kHz/16-bit or greater; 'same bit rate throughout'; cover RGB, square, at least 3000x3000. Also: multi-track books allow at most 25 tracks, each at least 60 minutes. | https://help.apple.com/itc/audiobooksspec/en.lproj/static.html |
| C10 | high | Apple Books Audiobooks Formatting Guidelines 1.3.2: audiobooks narrated by AI must state this in the title or narrator field and in the product description; AI-generated content uses the 'AI Generated by' role; static, distortion, skipping and incomplete audio are common rejection reasons. | confirmed | Guidelines 1.3.2, rules 1.15/3.9/5.14: 'Audiobooks narrated by artificial intelligence must explicitly state this in either the title or narrator field', and it must also be referenced in the product description. 'AI Generated by' is the artist role for AI-generated content (the text), not for narration. Rules 2.2 and 2.3 cover incomplete audio and static, distortion and skipping. | https://help.apple.com/itc/audiobooksstyleguide/en.lproj/static.html |
| C11 | medium | Google Play Books audio: MP3 (CBR preferred) at least 128 kbps mono or 256 kbps stereo; M4A/AAC above 128 kbps mono or at least 256 kbps stereo; FLAC/WAV 16-bit at 44.1 kHz or higher; 5 min to 100 h; ID_1of1 / ID_XofY / ID.zip naming; .lpf accepted. | confirmed | Matches the page: MP3 (CBR preferred) >=128 kbps mono or >=256 kbps stereo; M4A/AAC >128 kbps mono or >=256 kbps stereo; FLAC/WAV 16-bit at >=44.1 kHz; 5 min to 100 h; ID_1of1 / ID_XofY / ID.zip (other names add a 24 h delay); .lpf accepted. | https://support.google.com/books/partner/answer/3424254?hl=en |
| C12 | high | Kobo Writing Life accepts AI-narrated audiobooks if the narrator contributor is listed as 'Synthesized Voice', 'Female Synthesized Voice' or 'Male Synthesized Voice' (page blocks automated fetch; seen via search index). | partially | The KWL FAQ (seen via search index; it returns 403 to direct fetch) does list 'Synthesized Voice', 'Female Synthesized Voice' and 'Male Synthesized Voice'. Kobo's content-operations AI policy (also seen via search index) adds a requirement to clearly state the use of an AI narrator in the synopsis/description. It also lists more label options: male, female, unspecified, or based on a real voice actor. A disclosure in the description is therefore needed as well as the narrator label. | https://kobocontentoperations.zendesk.com/hc/en-us/articles/25703334158619-Artificial-Intelligence |
| C13 | high | Spotify for Authors accepts digital voice narration 'from providers like Google Play Books, ElevenLabs, and more'; authors must tick the digital-voice option, a disclosure sentence is added to the description, and such titles are not shared with referral partners. | confirmed | The live page says: 'from providers like Google Play Books, ElevenLabs, and more'. Authors select 'This audiobook uses digital voice narration', Spotify adds a short sentence to the description, and these titles are not shared with referral partners. | https://support.spotify.com/authors/article/digital-voice-narration/ |
| C14 | high | Voices by INaudio (formerly Findaway Voices) reportedly requires non-human narration to have been produced with Google Play Books or ElevenLabs, and specifies 0.5-1 s head / 1-5 s tail silence and chapters of at most 120 min (secondary: Reedsy, 2025-09-10). | partially | INaudio's official Digital Voice Narration (DVN) FAQ accepts only unmodified LPF packages, generated by Google Play Books, ElevenLabs or Spoken Press. Spoken Press is missing from the claim, and so is the 'unmodified LPF' condition. Google Play Books LPFs made on or before 11 Nov 2023 are not accepted. Any cloned voice, including one's own, counts as DVN. DVN titles get limited distribution, and INaudio adds a disclosure to the description automatically. Audio generated locally or post-processed cannot use this route. The 0.5-1 s head / 1-5 s tail and 120-minute figures could not be checked: the official technical-requirements page is rendered by JavaScript and its linked PDF (my.findawayvoices.com) returns 404. Only Reedsy supports them. | https://voicessupport.inaudio.com/en/articles/3219456 |
| C15 | medium | APA and UK Audio Publishers Group naming guidelines (Dec 2024): label synthetic narration 'AI Voice' and licensed voice clones 'Authorized Voice Replica', display it as e.g. 'Narrated by: Amir (AI Voice)', signal it in ONIX metadata, and consider labelling when more than 10% of a voice is AI-created. | confirmed | Issued by the APA and the Audio Publishers Group (part of the UK Publishers Association). The document is dated October 2024 and was announced 19 Dec 2024 (Publishing Perspectives). It recommends 'AI Voice' and 'Authorized Voice Replica', the latter also written 'Authorized Replica Voice' on the same page. The display example is 'Narrated by: Amir (AI Voice)'. In ONIX, AI Voice uses List 19 codes 05-07 and AVR code 08. Labelling is suggested when more than 10% of a voice is AI-created. | https://www.audiopub.org/naming-guidelines-for-ai-narrated-audiobooks |
| C16 | medium | ffmpeg's MP4/M4B muxer normally writes both Nero chapters (chpl atom) and a QuickTime chapter track; the disable_chpl movflag keeps only the QuickTime chapter track (Apple players read QuickTime chapters). | confirmed | The ffmpeg docs say: 'Normally, both Nero chapters and a QuickTime chapter track are written... With this option set, only the QuickTime chapter track will be written.' The docs give the reason as Nero chpl breaking some tagging tools, such as mp3Tag 2.61a and iTunes 11.3. They do not say that Apple players read QuickTime chapters; that part is outside knowledge and not supported by this source. | https://ffmpeg.org/ffmpeg-formats.html |
| C17 | high | The Audible Studios QC method uses two full listens against the manuscript (an edit pass for technical problems, a QC pass for text accuracy and consistency) and logs errors on a QC sheet; pickups re-record the surrounding sentences so they splice seamlessly; time budgets are edit 3:1 and QC 1.2:1. | confirmed | ACX blog, 30 Jul 2013: an edit pass (technical problems, following the manuscript) and a QC pass (accuracy, pronunciation, consistency), with errors logged on a QC Sheet. For pickups, the sentences before and after the error are re-recorded so they splice seamlessly. Budgets are edit 3:1 and QC 1.2:1. | https://www.acx.com/mp/blog/how-to-review-your-final-audio-the-audible-studios-way |
| C18 | medium | ACX estimates audiobook length at about 9,300 words per finished hour (about 155 words per minute), usable as the pacing and runtime benchmark (page seen via search index). | unverifiable | The URL redirects to www.acx.com/help/article/producing-and-recording-your-audiobook, which is rendered by JavaScript and returned no text. No ACX source for 9,300 words per finished hour could be read in this session. The figure is widely quoted, but treat it as a rough estimate of runtime, not a verified pacing target. 155 wpm is just 9,300 divided by 60. | https://help.acx.com/s/article/how-long-will-my-narrated-audiobook-be |
| C19 | medium | EPUB 3.3 Media Overlays use a subset of SMIL 3.0 (par/text/audio with clipBegin/clipEnd), require media:duration per overlay and in total (summing to within one second), and require a media-overlay attribute on the content document's manifest item; core audio types are MP3, AAC-LC in MP4 and Opus in Ogg. | partially | A subset of SMIL 3.0, par/text/audio with clipBegin/clipEnd, and the core audio types (MP3, AAC-LC in MP4, Opus in Ogg) are all confirmed. A duration for each overlay and for the whole publication is required (MUST), as is the media-overlay attribute on the content document's manifest item (MUST). However, the rule that the durations add up to the total within plus or minus one second is a SHOULD, not a requirement. | https://www.w3.org/TR/epub-33/ |
| C20 | medium | Audacity's official audiobook mastering chain is a low roll-off EQ, then normalize to -20 dB RMS, then a soft limiter at -3.5 dB, then ACX Check; heavy noise reduction risks failing ACX human QC as over-processing. | confirmed | The page is the Audacity 3 manual and is undated. Its chain is: Filter Curve EQ 'Low roll-off for speech', then Loudness Normalization 'Normalize RMS to -20dB', then Limiter 'Soft Limit ... -3.50dB', then Analyze > ACX Check. It warns that noise reduction as heavy as 12/6/6 can make the voice 'wine-glassy or honky' and fail ACX's human QC, which 'does not like heavy processing'. | https://support.audacityteam.org/au3/audio-editing/audiobook-mastering |

**Fact-checker's summary:** Of the 20 claims, 14 were confirmed, 5 are partly right and 1 (C18) could not be verified. The correction most likely to change a product decision is C14: INaudio accepts AI-narrated (DVN) titles only as unmodified LPF packages from Google Play Books, ElevenLabs or Spoken Press. Output from a local TTS model, or ElevenLabs output edited after export, cannot go out through INaudio, and any cloned voice counts as DVN. C7 means ACX/Audible are closed to third-party or local TTS too. Its human-narration rule dates to at least 2021, not 15 Apr 2026, and every AI route there is run by Amazon: Virtual Voice, Voice Replica, and Audible's own deals with publishers. So ACX specs serve as a quality bar and for human-narrated work, not as an upload target for TTS. For metadata export (C12), Kobo also wants AI narration stated in the description, not only the 'Synthesized Voice' narrator label. Smaller points: aim for about 1 s of room tone at the head (C3); treat 9,300 words per hour only as an estimate (C18); and the EPUB rule that overlay durations add up to the total within 1 s is a SHOULD (C19). Three limits on this check: the ACX help-centre and INaudio spec pages could not be read (rendered by JavaScript, or the PDF link is dead), some evidence came only from search snippets, and the web-search budget ran out partway through.
