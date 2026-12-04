<!-- Research note: Evaluating TTS models locally: metrics, tools and protocols -->

> Research note, 2026-12-04, produced by the `voxpop-plan-research` workflow (Claude Code subagents) while VoxPop was being planned. Web claims were then fact-checked by an independent skeptical agent; the verdicts are at the end. Treat anything marked refuted or partially correct as corrected by the fact-check.

# VoxPop local TTS testing lab: research brief (4 Dec 2026)

Sources are official repos, model cards, standards and papers. Anything that is my own inference is labelled as such. Nothing was downloaded or run.

## 1. Key findings

1. **Automatic naturalness scores are only good for triage.**
   - TTSDS2 (Edinburgh, ICLR 2026) compared 16 open metrics against more than 11,000 human ratings of 20 TTS systems.
   - On clean LibriTTS audiobook speech, the system-level Spearman ρ against MOS was:

     | Metric | ρ |
     |---|---|
     | TTSDS2 | 0.75 |
     | SQUIM-MOS | 0.68 |
     | Audiobox-Aesthetics CE | 0.60 |
     | UTMOS | 0.51 |
     | DNSMOS | 0.41 |
     | UTMOSv2 | 0.39 |
     | NISQA | 0.05 |

   - On in-the-wild speech, UTMOS fell to −0.12, UTMOSv2 to 0.16 and NISQA to −0.32.
   - Use these predictors as regression alarms and make decisions by ear.
2. **Long-form text is where models break.** *Taming Long-form TTS* (arXiv preprint, 15 Sep 2026) reports Qwen3-TTS-0.6B's worst-of-10-seeds WER:
   - 5.4% on prompts under 500 words;
   - 35.2% on prompts over 1,500 words.

   It says VoxCPM2 also degrades on long inputs. Test whole chapters, use several seeds, and report the worst case.
3. **Sentence scores don't carry over to paragraphs.** Clark et al. (2019) found that ratings of single sentences, whole paragraphs and speech heard in context "do not necessarily correlate". Listen at paragraph and chapter scale.
4. **Objective and human rankings diverge for your candidate models.** Baroudi et al. (arXiv preprint, 16 Oct 2026) compared Qwen3-TTS, Chatterbox, XTTS-v2 and F5-TTS:
   - Objective metrics ranked the systems differently from human listeners.
   - Qwen3 led on intelligibility but lagged on prosody.
   - Qwen3's in-context cloning degrades sharply when the reference transcript is wrong.
5. **Licence traps.**
   - Several of the strongest evaluators are non-commercial (NC):
     - SQUIM-MOS (CC BY-NC 4.0)
     - NISQA weights (CC BY-NC-SA 4.0)
     - SpeechJudge-GRM (CC BY-NC 4.0)
     - torchaudio's MMS_FA aligner (CC BY-NC 4.0)
   - The WavLM speaker-verification checkpoint behind the de-facto similarity ("SIM") standard is CC BY-SA 3.0. Its repo was archived on 26 Oct 2026.
   - Finished audiobooks are commercial. Keep production QA checks to permissively licensed tools, and mark NC tools "lab only". Whether NC tools are acceptable for pure evaluation is your call.
6. **Hardware.**
   - Your notes say a second CUDA process during generation crashes both processes. So run the lab as sequential stages, and only put several models on the GPU together inside a single process, sized from measured peak memory.
   - On WSL2, nvidia-smi (NVML) can't list running processes, so per-process VRAM isn't visible there. Measure memory inside the process.

## 2. Lab pipeline

1. **Manifest:** passage text, model and revision hash, precision, sampling parameters, seed list, reference clip with a verified transcript, and segmentation.
2. **Generate:** one model loaded; save the raw WAV, timings and peak memory.
3. **Unload** the model.
4. **Score:** run scorer workers one at a time, each in its own virtual environment where dependency pins conflict.
5. **Listening copies:** loudness-matched, with blind IDs.
6. **Review:** in-app A/B, ABX and MUSHRA-lite tests.
7. **Report:** per category; mean, worst-of-N and failure rate; Bradley–Terry ranking.

## 3. Objective metrics

**Recommended default stack (all permissively licensed):**
- **Intelligibility:** Whisper large-v3 with EnglishTextNormalizer and jiwer, cross-checked with Parakeet.
- **Voice match:** ECAPA similarity plus windowed similarity (wSIM).
- **Pauses:** Silero VAD plus gaps from forced alignment.
- **Loudness:** pyloudnorm or ffmpeg.
- **Naturalness triage:** UTMOS (via SpeechMOS) and Audiobox Aesthetics.
- **Per-system score:** TTSDS2.
- **NC tools** (SQUIM, NISQA, SpeechJudge) only in a flagged lab mode.

**Where to run:**
- **CPU is enough:** DNSMOS, NISQA, Distill-MOS, SpeechMOS, ECAPA, WeSpeaker, Resemblyzer, Silero, pyloudnorm, PENN.
- **GPU preferred:** Whisper, Parakeet, UTMOSv2, Audiobox, WavLM-SV, TTSDS2.
- **GPU only:** SpeechJudge-GRM (11B parameters; about 22 GB in BF16 by my estimate). It can't share the card with a TTS model.

### 3.1 Intelligibility

| Tool | Licence | Notes |
|---|---|---|
| Whisper large-v3 | Apache-2.0 (HF card); code MIT | 1.55B parameters. It is the ASR engine of Seed-TTS-eval, the usual zero-shot benchmark, so results are comparable with papers. Its card warns of hallucinated or repeated text and of accuracy varying by accent. |
| Whisper large-v3-turbo | MIT | 809M parameters; decoder cut from 32 to 4 layers; "way faster" with "minor quality degradation". Suited to routine QA. |
| NVIDIA Parakeet-TDT-0.6B-v2 | CC BY 4.0, commercial use allowed | English only; word timestamps; up to 24 min per pass; Blackwell listed as supported; needs NeMo. A second opinion (the Sept 2026 study used it). |
| Whisper `EnglishTextNormalizer` | MIT | Maps British spellings to American, expands Mr/Dr/St, normalises numbers and £. It has no pence or shilling rules. |
| jiwer | Apache-2.0 | WER/CER plus `process_words`, which aligns the texts and lists substitutions, deletions and insertions. |

**Weaknesses:**
- WER barely tracks perceived quality among modern systems: |ρ| ≤ 0.45 in every TTSDS2 domain and rating type.
- SP-MCQA (Oct 2025) found that low WER doesn't guarantee key information is correct, and that leading models remain weak at text normalisation.
- *Inference, not sourced:* Whisper's language model may "repair" a mispronounced name. Add CER, a Parakeet cross-check and exact-match checks on names and numbers.

### 3.2 Predicted naturalness (MOS)

| Predictor | Licence (code / weights) | Status | TTSDS2 clean ρ | Notes |
|---|---|---|---|---|
| UTMOSv2 | MIT / MIT | Active; Python 3.9–3.13 | 0.39 | VoiceMOS 2024 Track 1: first on 7 of 16 metrics; 16 kHz |
| SpeechMOS (UTMOS22-strong) | MIT | Low activity | 0.51 (UTMOS) | Pure-PyTorch `torch.hub` version; avoids the original UTMOS22's fairseq checkpoints |
| DNSMOS P.835/P.808 | Code MIT; repo content CC BY 4.0 (ONNX models not separately licensed) | Static | 0.41 | ONNX, so CPU is fine; 16 kHz, 9.01 s windows; built to judge noise suppressors |
| NISQA / NISQA-TTS | MIT / **CC BY-NC-SA 4.0** | Static | 0.05 | Has a "discontinuity" score; negative ρ on noisy, in-the-wild and children's speech |
| Distill-MOS (ICASSP 2025) | MIT | Released Oct 2024 | Not tested | Card: trained "for speech enhancement or degradation"; "may not generalize" |
| Audiobox Aesthetics (Meta, 2025) | CC BY 4.0 | Maintained | 0.60 (CE) | Four scores (PQ/PC/CE/CU); torch ≥2.2. Best *permissively licensed* predictor |
| SQUIM-MOS (torchaudio) | **CC BY-NC 4.0** weights | torchaudio in maintenance mode | 0.68 | Needs a human reference recording of different content |
| SHEET / MOS-Bench | MIT | Active (expanded Sep 2025) | Not tested | Several MOS checkpoints via `torch.hub` |
| TTSDS2 (`pip install ttsds`) | MIT | v2.1.3 supports torchaudio 2.10+ and transformers 5 | 0.75 | Scores *whole systems*, not single clips; needs a set of real speech as reference |
| SpeechJudge-GRM (ICLR 2026) | **CC BY-NC 4.0** | 2025–26 | Not tested | 11B, based on Qwen2.5-Omni-7B; judges pairs; 77.2% agreement with humans, versus under 70% for Gemini-2.5-Flash |
| VERSA (ESPnet) | MIT (per README) | Active (May 2026) | n/a | Wraps 90+ metrics; some need separate environments (e.g. transformers <4.53) |

**Considered and rejected:**
- TTS-PRISM (Xiaomi, Apr 2026) is Mandarin-only.
- UrgentMOS (Jan 2026) targets speech enhancement.
- AudioMOS 2025 entries are research code.

**Weaknesses:**
- These predictors were trained on sentence-length clips (Blizzard and Voice Conversion Challenge data, or speech-enhancement data). Accuracy drops outside that domain.
- TTSDS2 notes that modern systems now score near or above real speech, so the scales saturate.
- *Inference:* expressive narration may be scored as "degradation".

**How to use them:**
- Score each sentence (2–15 s).
- Aggregate with the mean and the 5th percentile.
- Never compare scores across different predictors.

### 3.3 Speaker similarity

| Model | Licence | Status | Notes |
|---|---|---|---|
| WavLM-large SV (UniSpeech; Seed-TTS-eval SIM) | CC BY-SA 3.0 | **Archived 26 Oct 2026**; needs a pinned s3prl | Lowest error rate (EER 0.431% on VoxCeleb1-O); use only for comparability with papers |
| SpeechBrain ECAPA (`spkrec-ecapa-voxceleb`) | Apache-2.0 | SpeechBrain v1.1.2 requires torch/torchaudio ≥2.7.1 | EER 0.80%; 16 kHz. **Default** |
| WeSpeaker (ResNet, CAM++, ECAPA) | Code Apache-2.0; VoxCeleb models CC BY 4.0 | Active (Sep 2026) | Built-in `compute_similarity`; second opinion |
| Resemblyzer (GE2E, 256-d) | Apache-2.0 | Last release Oct 2023 | Quick drift plots only |

**Using the scores:**
- Calibrate thresholds on your own recordings. The WavLM-SV card's 0.86 cutoff is "dataset-dependent".
- The similarity between two of your own takes is the human ceiling. A clone that scores above it is suspicious.
- When the two models disagree, call it a tie.

### 3.4 Prosody and pauses

- **Pitch:** track it with PENN (MIT) or librosa pYIN (ISC). Avoid Parselmouth (GPL-3.0) if VoxPop might ever be distributed.
- **What to report:** median pitch, its spread in semitones, the 5–95% range, words per minute and articulation rate.
- **Pauses:**
  - Use Silero VAD (MIT; 8/16 kHz; under 1 ms per chunk on CPU) plus word gaps from forced alignment, grouped by comma, full stop and paragraph break.
  - ffmpeg `silencedetect` defaults to −60 dB and 2 s; set the duration to about 0.25 s.
- **Baseline:** compare everything with a human British reading of the same text.

### 3.5 Long-form consistency

- **Voice drift (wSIM):** similarity to the reference in 8 s windows with a 4 s step, as in the Sept 2026 study. Report the minimum, the 5th percentile and the slope across the chapter.
- **Loudness drift:** integrated loudness (LUFS) and loudness range per paragraph, using pyloudnorm (MIT; BS.1770-4) or ffmpeg `ebur128`. Report the spread and the slope.
- **Other drift:** pace, median pitch and spectral centroid (a stand-in for timbre).

### 3.6 Artefacts

| Defect | Detector |
|---|---|
| Skipped or invented words | Runs in the jiwer alignment. The Sept 2026 study counts 10+ consecutive deletions as a skip, 20+ substitutions/insertions as a hallucination, and WER above 30% as catastrophic. For audiobooks, flag any deleted content word. |
| Repeats | An inserted word identical to its neighbour |
| Invented audio | Speech found by VAD with no aligned word; speech after the last aligned word |
| Truncated ending | Final reference words missing; last word ends within about 50 ms of the file end; high level in the final 20 ms |
| Clipping | Runs of samples at or above −0.1 dBFS; ffmpeg `astats` Peak_count/Flat_factor; true peak |
| Clicks and glitches | Spikes in high-frequency energy against the local median (a heuristic). No maintained TTS-specific detector exists. |
| Stalls or rushing | Duration against character count, z-scored per model |

WhisperX (BSD-2) can't align digits or currency, so align against the text written out as spoken.

### 3.7 Speed (RTF) and VRAM

- **Timing:**
  - Do a warm-up run first.
  - GPU work runs asynchronously, so time with `torch.cuda.synchronize()` or CUDA events.
  - Report the median and 90th-percentile real-time factor (RTF), plus time to first audio for streaming models.
- **Memory:**
  - Call `reset_peak_memory_stats()`.
  - Log `max_memory_allocated()` (tensors) and `max_memory_reserved()` (PyTorch's cache, which nvidia-smi counts as used).
  - Poll `mem_get_info()` to catch memory used by ONNX Runtime or CTranslate2.
- **Audiobook measures:**
  - **Effective RTF**, which counts regenerations triggered by QA.
  - **First-pass yield**, the share of segments that pass first time.

## 4. Blackwell and PyTorch 2.7+ notes

- **PyTorch 2.7 (2025)** added Blackwell support and CUDA 12.8 wheels.
- **TorchAudio** has been in maintenance mode since 2.9:
  - Functions deprecated in 2.8 were removed.
  - `load`/`save` now go through TorchCodec.
  - `forced_align` and `lfilter` were kept.
  - 2.10 (Jan 2026) completed the migration.
- **fairseq's** last release is 0.12.2 (June 2022), with wheels only for Python 3.6–3.8. Isolate or avoid it.
- **CTranslate2** 4.9.1 (22 Nov 2026) adds Blackwell targets to its CUDA 12 builds. Treat it as the minimum for faster-whisper or WhisperX.
- **DNSMOS:** run it on CPU with onnxruntime.

## 5. Listening tests for one expert listener

**Match loudness first:**
- Set every clip to the same integrated loudness, e.g. −20 LUFS ±0.5 LU, with true peak at or below −3 dBTP.
- Give every clip the same silence before and after.
- Use one pair of headphones at a fixed volume.

Louder versions tend to sound "better" (a well-established bias, not separately sourced here), so level differences distort judgements. ITU-R BS.1534-3 likewise requires clips to be loudness-adjusted so one fixed gain suits every item in a trial.

- **Blind A/B with a comparison score (CMOS):**
  - Same text; random sides and order; model names hidden.
  - Rate on the ITU-T P.800 comparison scale (−3 to +3) and also make a forced choice.
  - Repeat about 10% of pairs with the sides swapped to check your own consistency.
  - Keep sessions to 20–30 minutes. BS.1534-3 requires random ordering and warns against overloading listeners.
- **ABX:** answers "can I hear any difference at all?", for example bf16 against fp32, or with and without a cleanup pass. With 16 trials you need at least 12 correct for p < 0.05.
- **MUSHRA-lite:**
  - The open reference is a human reading of the same text, ideally your own recording, otherwise LibriVox.
  - Add a hidden copy of the reference and a 3.5 kHz low-pass "anchor", with at most 12 clips per trial. Score 0–100.
  - Discard a session if you scored the hidden reference below 90 in more than 15% of trials. This is BS.1534-3's listener-screening rule applied to yourself.
- **MOS with anchors:** rate 1–5, with a human recording and a deliberately degraded clip in every block. Rate whole paragraphs as well as sentences.
- **Ranking:**
  - Fit a Bradley–Terry model (the choix library, MIT) and bootstrap over passages.
  - Rank by the lower bound, as TTS Arena V2 does ("single Bradley–Terry fit… ranked by a conservative lower bound").
  - LMSYS dropped online Elo because results depended on game order and its confidence intervals were poorly calibrated.
  - Compare closely ranked pairs more often.
- **Unblinding risk:** an expert learns each model's fingerprints, such as bandwidth and noise floor. For naturalness-only rounds, optionally cut every clip to the lowest shared bandwidth.

**Tools:**
- webMUSHRA: Fraunhofer licence with no patent grant; Chrome only; needs a server.
- BeaqleJS: GPL-3.0; ABX and MUSHRA.
- A small panel inside the app is probably simpler.

## 6. Benchmark passages (British-English fiction)

Use authors who died in 1955 or earlier (UK copyright lasts 70 years after the author's death), plus passages you write yourself.

| Category | Items | What it tests | Source |
|---|---|---|---|
| Dialogue with attribution | 6 | British single quotes with apostrophes inside; split attributions; unattributed exchanges | Austen *Pride and Prejudice* ch. 1; Conan Doyle |
| Emotional transitions | 5 | Calm to grief or anger within one paragraph; whispering and shouting | Dickens, Hardy, your own |
| Names and foreign words | 6 | Cholmondeley, Featherstonehaugh, Marylebone, Leicester, Worcestershire, Magdalen, Menzies, St John; Llanelli; fiancée, sotto voce | Your own; Jerome |
| Numbers, dates, currency, abbreviations | 6 | £3 4s 6d, £2,450, £5m; 4/12/1887 (day first); 9.30 p.m.; St as Saint or Street; No. 10; BBC vs NATO; Henry VIII; 12st 6lb; 1890s | Your own |
| Heavy punctuation | 5 | Dashes, semicolons, brackets, ellipses, sentence fragments | *Bleak House* ch. 1 |
| Quiet introspection | 5 | Low energy, with no emotion added | Woolf *Mrs Dalloway*; Eliot |
| Long paragraphs | 4 | 250–400 words without a break | Dickens, Eliot |
| Chapter headings | 4 | "CHAPTER XIV", "Chapter the Fourth: In Which…", epigraphs, "* * *" | Grahame |
| Heteronyms and British pronunciation | 4 | read/lead/tear/wind; schedule, lieutenant, aluminium, "zed" | Your own |
| Accent coverage | 1 | Wells' lexical sets | "Comma Gets a Cure" (free to use if its copyright notice goes with it, per IDEA) |
| Long-form stress test | 1–2 | A complete chapter of 4,000–8,000 words | A Holmes story; *The Wind in the Willows* |

LibriVox recordings make good human references. LibriVox says they are public domain "definitely in the USA", so check their status elsewhere. Hold back about 20% of the items for final comparisons.

## 7. Fairness rules

- **Text:** byte-identical for every model. Run it twice: as written (testing each model's own text normalisation) and pre-converted to spoken form.
- **Voice:**
  - The same reference clip for every model (10–15 s, clean, loudness-normalised), with a checked transcript.
  - Never use the benchmark text itself as the reference.
  - Log the reference length.
  - Cloud preset voices get no similarity score.
- **Seeds:**
  - A fixed seed list: 3 per item and 10 for the long-form stress test.
  - Report the mean, the worst result and the failure rate.
  - Listen to the take chosen in advance, not the best one.
  - PyTorch doesn't guarantee identical results across versions or platforms, so log versions.
- **Segmentation:** one text splitter, with the same boundaries and joining rules for every model. Test native long-form generation and chunked generation as separate conditions.
- **Processing:**
  - Score the raw output, resampled once with a single resampler.
  - Listen to loudness-matched copies.
  - Log precision, attention backend, sampling parameters and model revisions.
- **Statistics:** pair results by passage (Wilcoxon test or bootstrap). Treat overlapping confidence intervals as ties.

## 8. Gaps

- The DNSMOS ONNX models have no licence of their own.
- The EmergentTTS-Eval prompts have no stated licence. Its code is Apache-2.0, but its default judge is Gemini, a cloud service.
- **Outside this brief:** ACX's requirements page wouldn't load for me. The search engine's copy says narration must be human "unless otherwise authorized", with RMS between −23 and −18 dB, peaks at −3 dB and a noise floor of −60 dB. Check this before relying on it.

---

## Key claims and fact-check verdicts

| ID | Impact | Claim | Verdict | Correction / note | Evidence |
|---|---|---|---|---|---|
| c1 | high | In TTSDS2 (ICLR 2026; 20 TTS systems, over 11,000 human ratings), the system-level Spearman correlation with MOS on clean LibriTTS audiobook speech was: TTSDS2 0.75, SQUIM-MOS 0.68, Audiobox-Aesthetics CE 0.60, UTMOS 0.51, DNSMOS 0.41, UTMOSv2 0.39, NISQA 0.05. On in-the-wild speech UTMOS fell to -0.12, UTMOSv2 to 0.16 and NISQA to -0.32. MOS predictors cannot be the deciding metric. | confirmed | All numbers match Table 3 of arXiv 2506.19441v2, and the correlations are system-level averages over 20 systems (11,846 ratings collected, 11,282 released). ICLR 2026 acceptance is confirmed by the ICLR site (oral, https://iclr.cc/virtual/2026/oral/10006909); the arXiv page itself does not show the venue. 'Clean' is the LibriTTS test split. TTSDS2's 'Noisy' set is also audiobook speech (2025 LibriVox recordings). On that set SQUIM falls to 0.48, while AE-CU (0.60), AE-CE (0.58) and DNSMOS (0.57) do better; TTSDS2 scores 0.59. | https://arxiv.org/html/2506.19441v2 |
| c2 | high | Taming Long-form TTS (arXiv preprint, 15 Sep 2026): Qwen3-TTS-0.6B's worst-of-10-seeds WER rises from 5.4% on prompts under 500 words to 35.2% on prompts over 1,500 words, and VoxCPM2 also degrades on long prompts. The paper defines a skip as 10+ consecutive deleted words, a hallucination as 20+ consecutive substituted or inserted words, a catastrophic output as WER above 30%, and wSIM as similarity in 8 s windows with a 4 s step. WER was measured with Parakeet-TDT-0.6B-v2. | confirmed | Table 2 gives Qwen3-TTS-0.6B worst-of-N WER (N=10 seeds) as 5.4% for under 500 words and 35.2% for ≥1500 words. The table bucket is '≥1500' while the text says 'longer than 1500'. VoxCPM2 uses different buckets (Table 3): its worst-of-N WER reaches 35.0% (mean 18.1%) at ≥1300 words. The skip, hallucination, >30% catastrophic and wSIM (8 s window, 4 s stride) definitions and the Parakeet-TDT-0.6B-v2 ASR are all as stated. | https://arxiv.org/html/2609.16989v1 |
| c3 | high | Baroudi et al. (arXiv preprint, 16 Oct 2026) compared Qwen3-TTS, Chatterbox, XTTS-v2 and F5-TTS. Objective metrics ranked the systems differently from human listeners. Qwen3-TTS led on intelligibility but lagged on prosody, and its in-context cloning degrades sharply when the reference transcript is wrong. | confirmed | The title is 'Beyond the Benchmark: Conditioning, Domains and Failure Modes of Qwen3-TTS' (Baroudi, Labrak, Motlicek, Bredin, Marxer; 16 Oct 2026). The abstract says in-context cloning degrades sharply when a *short* reference transcript is wrong. It also finds that domain explains about four times more variance than the choice of system. | https://arxiv.org/abs/2610.23678 |
| c4 | high | Clark et al. (SSW10, 2019): ratings of isolated sentences, whole paragraphs and speech heard in context differ and do not necessarily correlate, so long-form TTS needs evaluation at several scales. | confirmed | The abstract says outcomes 'differ per setting' and 'do not necessarily correlate with each other', and that 'multiple evaluations are required'. The paper was accepted at SSW10 and submitted in September 2019. | https://arxiv.org/abs/1909.03965 |
| c5 | high | ITU-R BS.1534-3 (MUSHRA): at most 12 clips per trial; a 3.5 kHz low-pass anchor (7 kHz mid-quality anchor); exclude a listener who rates the hidden reference below 90 on more than 15% of items; clips loudness-adjusted so one fixed gain suits all items in a trial; random presentation order within and between sessions. | confirmed | Each point was checked in the official text (Word version of BS.1534-3, 10/2015). §5.3 recommends no more than 12 signals per trial, counting the hidden reference and both anchors. §5.1 sets the anchors at 3.5 kHz (low) and 7 kHz (mid). §4.1.2 has the hidden reference below 90 on more than 15% of items rule. §7.1 asks for subjective loudness adjustment by skilled assessors so that one fixed gain suits all items in a trial. §3 requires random order 'both within and between sessions'. The claim omits a second post-screening rule in §4.1.2: also exclude an assessor who rates the mid anchor above 90 on more than 15% of items, unless more than 25% of assessors do so for that item. | https://www.itu.int/dms_pubrec/itu-r/rec/bs/R-REC-BS.1534-3-201510-I!!MSW-E.docx |
| c6 | high | PyTorch 2.7 introduced NVIDIA Blackwell support (labelled prototype) with pre-built CUDA 12.8 wheels and Triton 3.3, so every PyTorch-based evaluator needs torch 2.7 or later with CUDA 12.8 or later. | confirmed | The blog lists Blackwell support as Prototype, with CUDA 12.8 wheels and Triton 3.3. PyTorch's previous-versions page lists cu128 wheels for 2.7.0 under 'Linux and Windows'; later releases add cu129 (2.8) and cu130 (2.9). The 'torch 2.7+ with CUDA 12.8+' requirement is an inference, valid for GPU execution. It refers to the CUDA build of the wheel, so install from a cu128-or-later index. | https://pytorch.org/blog/pytorch-2-7/ |
| c7 | high | TorchAudio is in maintenance mode. Functions deprecated in 2.8 were removed in 2.9, load/save moved to TorchCodec, forced_align, lfilter, RNNTLoss, CUCTC and overdrive were kept, and 2.10 (Jan 2026) completed the migration. Older evaluators that use removed torchaudio audio I/O will break. | confirmed | The 2.9 release notes say 'Most APIs marked as [drop] are now removed'. They also say 'torchaudio.load() and torchaudio.save() still exist, but their underlying implementation now relies on TorchCodec', so these calls still work but need torchcodec installed. The 21 Jan 2026 update in issue #3902 says 2.10 'marks the completion of the migration' and that forced_align, lfilter, RNNT loss, CUCTC and overdrive are staying. | https://github.com/pytorch/audio/issues/3902 |
| c8 | high | On WSL2, NVML (nvidia-smi) does not support all queries: GPU utilisation and active compute process queries are unsupported, and pinned memory is limited. Per-process VRAM therefore has to be measured inside the process (torch.cuda memory stats or mem_get_info). | partially | The NVIDIA WSL guide confirms that NVML does not support GPU-utilisation and active-compute-process queries, and that pinned memory is limited. The proposed workaround is partly wrong. torch.cuda.mem_get_info returns 'the global free and total GPU memory for a given device using cudaMemGetInfo', which is device-wide, not per-process. For per-process figures, use torch.cuda.memory_reserved, max_memory_reserved or memory_allocated inside each process. These cover the PyTorch caching allocator only, not the CUDA context or other libraries. mem_get_info works only as a before/after delta while a single process is using the GPU. The NVIDIA guide covers WSL2 only. | https://docs.pytorch.org/docs/2.15/generated/torch.cuda.memory.mem_get_info.html |
| c9 | high | ACX requires human narration unless otherwise authorised, with RMS between -23 and -18 dB, peaks at or below -3 dB and a noise floor at or below -60 dB. This comes from the search engine's copy of the page; the page itself would not load, so verify it. | unverifiable | The numbers are confirmed. ACX's own blog lists 'between -23dB and -18dB RMS', '-3dB peak values' and 'a maximum -60dB noise floor', and the search engine's copy of the live requirements page gives the same figures. The live help page renders only with JavaScript and returned just 'ACX' here, and the archive copies were unreachable. The 'narrated by a human unless otherwise authorized' clause was therefore not verified on any official page. Only third-party 2026 blogs support it; they say the rule was restated on 15 Apr 2026, mention a narrator voice-replica beta, and say Audible plans to accept third-party TTS later. Check this clause by hand before planning ACX distribution of TTS-narrated books. | https://www.acx.com/mp/blog/mastering-audiobooks-with-alex-the-audio-scientist |
| c10 | medium | Whisper's EnglishTextNormalizer applies British-to-American spelling mappings, expands titles (Mr to mister, St to saint) and normalises numbers and currency words to symbols. It has no pence or shilling handling, so pre-decimal money needs targeted checks. | confirmed | The British-American spelling map comes from english.json. Title expansions include mr→mister and st→saint. Spelled-out numbers become digits, and pound(s), euro(s), dollar(s) and cent(s) become £ € $ ¢. There is no pence, penny, shilling, guinea or farthing handling. Note that 'pounds' becomes £ even when it means weight. | https://github.com/openai/whisper/blob/main/whisper/normalizers/english.py |
| c11 | medium | Seed-TTS-eval, the usual zero-shot TTS benchmark, uses Whisper-large-v3 for English WER and a WavLM-large model fine-tuned for speaker verification for similarity (SIM). Use the same setup when comparing results with published papers. | confirmed | The README uses Whisper-large-v3 for English and Paraformer-zh for Mandarin, and 'WavLM-large fine-tuned on the speaker verification task' for SIM. It links the checkpoint on Google Drive and ships a thirdparty/UniSpeech folder, but does not name UniSpeech in the text. | https://github.com/BytedanceSpeech/seed-tts-eval |
| c12 | medium | microsoft/UniSpeech, the source of the WavLM-large speaker-verification checkpoints behind the SIM metric, was archived (read-only) on 26 Oct 2026. Its repository licence file is CC BY-SA 3.0. | confirmed | The banner reads 'archived by the owner on Oct 26, 2026. It is now read-only.' The LICENSE file is Creative Commons Attribution-ShareAlike 3.0 Unported, and the README notes that portions are based on FAIRSEQ. | https://github.com/microsoft/UniSpeech |
| c13 | medium | NISQA's code is MIT, but its model weights, including NISQA-TTS, are CC BY-NC-SA 4.0 (non-commercial). | confirmed | The code is MIT. The nisqa.tar, nisqa_mos_only.tar and nisqa_tts.tar weights are CC BY-NC-SA 4.0. The corpus follows the terms of its source material. | https://github.com/gabrielmittag/NISQA |
| c14 | medium | torchaudio's SQUIM_SUBJECTIVE weights are licensed CC BY-NC 4.0. SQUIM-MOS, the best MOS predictor in TTSDS2, is therefore non-commercial, and it needs a human reference recording of different content. | partially | Correct: the weights are 'Creative Commons Attribution Non Commercial 4.0 International', so SQUIM-MOS is non-commercial. Two parts are imprecise. First, the model needs a clean speech reference that does not have to match the clip ('doesn't need to be the reference for the waveform'); any clean recording works, and different content is allowed, not required. Second, SQUIM is the best MOS predictor in TTSDS2 on Clean (0.68), Wild (0.62) and Kids (0.57), but not on Noisy LibriVox audiobook audio. There it scores 0.48, behind AE-CU (0.60), AE-CE (0.58) and DNSMOS (0.57). | https://docs.pytorch.org/audio/stable/generated/torchaudio.pipelines.SQUIM_SUBJECTIVE.html |
| c15 | medium | SpeechJudge-GRM (based on Qwen2.5-Omni-7B, 11B parameters, English and Chinese) judges pairs of clips for naturalness and is licensed CC BY-NC 4.0. | confirmed | The model card shows cc-by-nc-4.0, a fine-tune of Qwen/Qwen2.5-Omni-7B, '11B params', and English and Chinese tags. It compares two TTS outputs and gives each a score with chain-of-thought reasoning. | https://huggingface.co/RMSnow/SpeechJudge-GRM |
| c16 | medium | The Audiobox Aesthetics model (scores PQ, PC, CE and CU) is licensed CC BY 4.0. It is the best permissively licensed MOS-style predictor in TTSDS2 on clean speech (CE 0.60). | confirmed | The metadata licence is cc-by-4.0. The card says the majority of the project is CC-BY 4.0 and the microsoft/unilm code portions are MIT. It scores PQ, PC, CE and CU. In TTSDS2, AE-CE's 0.60 on clean speech beats UTMOS (0.51), DNSMOS (0.41), UTMOSv2 (0.39) and NISQA (0.05). It collapses to 0.19 on Wild and -0.02 on Kids. | https://huggingface.co/facebook/audiobox-aesthetics |
| c17 | medium | TTSDS (pip install ttsds) is MIT-licensed and scores whole sets of audio against a real-speech reference set rather than single clips. v2.1.3 restores compatibility with transformers 5.x and torchaudio 2.10+. | confirmed | PyPI shows 2.1.3 (5 Jun 2026) under the MIT licence. The README notes 'restores compatibility with transformers>=5.0, torchaudio>=2.10, and huggingface_hub>=1.4'. The score is distributional, and the reference files need not share content. ttsds is tested only on Python 3.10-3.12. An optional fairseq fork (MiniXC/fairseq-noconf) is offered for dependency conflicts. | https://pypi.org/project/ttsds/ |
| c18 | medium | NVIDIA Parakeet-TDT-0.6B-v2 is licensed CC BY 4.0 and described as ready for commercial and non-commercial use. It is English-only, gives word timestamps, handles up to 24 minutes per pass, lists Blackwell as supported, and requires NeMo. It makes a permissively licensed second ASR alongside Whisper. | confirmed | The model card gives CC-BY-4.0 and 'ready for commercial/non-commercial use'. It is English only, supports word-level timestamps, handles up to 24 minutes in a single pass, and lists Ampere, Blackwell, Hopper and Volta. It runs on NeMo 2.2 (pip install nemo_toolkit[asr]). A multilingual Parakeet TDT 0.6B v3 (25 European languages) also exists. | https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2 |
| c19 | medium | TTS Arena V2 ranks models with a single Bradley-Terry fit over all recorded matchups, ordered by a conservative lower bound, and hides model identities until after the vote. | confirmed | The About page says: 'a single Bradley–Terry fit over every recorded matchup', 'ranked by a conservative lower bound', and 'Hiding identities until after the vote'. | https://tts-agi-tts-arena-v2.hf.space/about |
| c20 | medium | fairseq's last release is 0.12.2 (27 Jun 2022), with wheels only for Python 3.6-3.8. Evaluators that depend on fairseq (the original UTMOS22 checkpoints, some UniSpeech speaker-verification paths) are a compatibility risk on modern PyTorch and Blackwell setups. | confirmed | Version 0.12.2 (27 Jun 2022) is the latest. Its wheels are cp36, cp37 and cp38 for Linux x86-64 and macOS x86-64 only. There are no Windows wheels at all, only an sdist. | https://pypi.org/project/fairseq/#files |

**Fact-checker's summary:** 17 of the 20 claims hold up as stated. c8 and c14 are only partly right, and c9 could not be fully verified. The correction most likely to change a product decision is c8: torch.cuda.mem_get_info reports device-wide free and total memory, not per-process usage. A scheduler that runs several models at once therefore needs torch.cuda.memory_reserved or max_memory_reserved inside each process (PyTorch allocator only, without the CUDA context), or mem_get_info deltas taken while only one process uses the GPU. For c9, ACX's -23 to -18 dB RMS, -3 dB peak and -60 dB noise-floor limits are confirmed by ACX's own pages, but the live requirements page only renders with JavaScript, so the 'human narration unless authorised' clause still needs checking by hand; it decides whether TTS-narrated books can go to Audible through ACX, and only third-party 2026 blogs mention an April 2026 restatement and a voice-replica beta. For c14, SQUIM-MOS needs any clean speech reference (different content is allowed, not required), and it is not the best predictor on TTSDS2's noisy LibriVox audiobook set; the licence picture is confirmed (SQUIM, NISQA weights and SpeechJudge-GRM non-commercial; Audiobox Aesthetics CC BY 4.0, TTSDS MIT, Parakeet CC BY 4.0, UniSpeech CC BY-SA 3.0 and archived), as are smaller details: torchaudio.load/save still exist in 2.9+ but need TorchCodec, fairseq 0.12.2 has no Windows wheels, and BS.1534-3 adds a second post-screening rule for the mid anchor. The shared web-search budget ran out partway, so later checks used direct fetches of official pages, and BS.1534-3 was read from the official ITU Word file.
