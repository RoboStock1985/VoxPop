# Cloud TTS lineups and local speech enhancement

> Research note, 2026-12-04. Made by a Claude Code subagent from official docs, official repos,
> Hugging Face model cards, PyPI metadata, GitHub API and the projects' own papers. Nothing was
> downloaded or run. "My estimate" / "my judgement" marks the agent's own inferences.

**Policy warning:** ACX's requirements page says audiobooks must be narrated by a human unless
otherwise authorised. A narrator Voice Replica beta exists. Check this before delivering TTS output
to ACX. (See also the distribution-policy note.)

---

## A) Cloud TTS

### ElevenLabs

| Topic | Current state |
|---|---|
| TTS model IDs | `eleven_v4` is the flagship: 90+ languages, 100k chars per request since 2026-11-23. `eleven_v4_turbo` is real-time (~100 ms). `eleven_v3` (5k chars) is now "previous gen", as is `eleven_v3_conversational`. `eleven_multilingual_v2` (10k chars, 29 languages) is the API default. `eleven_flash_v2_5` takes 40k chars (~100 ms); `eleven_flash_v2` takes 30k chars, English only. `eleven_turbo_v2` / `eleven_turbo_v2_5` are deprecated in favour of Flash. |
| Long-form narration | The docs say "Use `eleven_v4` or `eleven_multilingual_v2`" for audiobooks. v4 is "Perfect for long-form narration"; Multilingual v2 is "Most stable on long-form generations". v4 limits: no SSML, no Style or Speed controls. |
| Audio tags | Tags such as `[whispers]`, `[laughs]`, `[sighs]` and `[pause]` work on v4, v4 Turbo and v3. The help centre says "We recommend Eleven v4" and admits tag-following isn't perfect yet. |
| Voice design | `POST /v1/text-to-voice/design` uses `eleven_multilingual_ttv_v2` (default) or `eleven_ttv_v3`; only ttv_v3 accepts reference audio. Save a preview with `POST /v1/text-to-voice`. |
| Cloning | Instant: `POST /v1/voices/add` (multipart samples; optional `remove_background_noise`). Professional: `POST /v1/voices/pvc`, add samples and verify, then `POST /v1/voices/pvc/{id}/train`. On v4, professional clones get a `clone_strength` setting. |
| Dialogue | `POST /v1/text-to-dialogue` takes `inputs[{text, voice_id}]`. Default model is `eleven_v3` (v4 also works). Up to 10 unique voices; keep total text at or under 2,000 chars per request. Timestamp and streaming variants exist. |
| Output formats | MP3 from 22.05 to 44.1 kHz (32–192 kbps), Opus at 48 kHz, `pcm_8000`…`pcm_48000`, `wav_8000`…`wav_48000`, and μ-law/A-law at 8 kHz. PCM/WAV at both 44.1 and 48 kHz. 44.1 kHz PCM/WAV needs the Pro tier or above; 192 kbps MP3 needs Creator or above. The docs say nothing about a tier for 48 kHz. |
| Request stitching | `previous_text` / `next_text`, plus `previous_request_ids` / `next_request_ids` (at most 3, no older than 2 hours, and the earlier audio must be fully read). **Not available on `eleven_v3`.** The stitching guide's examples use `eleven_v4`. Disabled in zero-retention mode. |
| Timing | `POST /v1/text-to-speech/{voice_id}/with-timestamps` returns character-level `alignment` and `normalized_alignment`. `POST /v1/forced-alignment` takes your own audio plus text and returns character and word times (files under 1 GB). |
| Price (API list) | $0.08 per 1k chars for v4, v3 and Multilingual v2; $0.04 per 1k for v4 Turbo, v3 Conversational and Flash. Same price on every plan. About $4.40 per finished hour, assuming ~55k chars per hour (my estimate). The pricing page still shows a 10k-char maximum for v4, which is out of date. |

### Google Cloud Text-to-Speech

| Family (stage) | en-GB voices | SSML | Pace, pitch and pauses | Price per 1M chars (monthly free tier) |
|---|---|---|---|---|
| Chirp 3: HD (GA) | 30 (`en-GB-Chirp3-HD-*`) | A subset only (Preview), and not in streaming | `speaking_rate` 0.25–2.0; no pitch; `[pause short]`, `[pause]`, `[pause long]` in the `markup` field; custom IPA/X-SAMPA pronunciations | $30 (1M free) |
| Gemini-TTS: `gemini-2.5-flash-tts` and `gemini-2.5-pro-tts` (GA); `gemini-2.5-flash-lite-preview-tts` and `gemini-3.1-flash-tts-preview` (Preview) | en-GB is Preview; 30 shared voices, accent set by prompt | Not documented | Natural-language style prompt plus tags (`[short pause]`, `[whispering]`); multi-speaker; text ≤4,000 bytes plus prompt ≤4,000 bytes; output capped at ~655 s | Billed per token. 2.5 Flash: $0.50 in / $10 out per 1M tokens. Pro and 3.1 Flash: $1 / $20. Audio is 25 tokens/s, so roughly $0.90/h (Flash) or $1.80/h (Pro) |
| Chirp HD | D, F, O | Not stated | Not stated | Not on the pricing page |
| Studio (legacy) | B (male), C (female) | Yes, except `<mark>`, `<emphasis>`, `<prosody pitch>` and `<lang>` | No pitch via SSML | $160 (1M free) |
| Neural2 (legacy) | A, B, C, D, F, N, O | Full | `speakingRate` 0.25–2.0, `pitch` ±20 semitones, `<break>` | $16 (1M free) |
| WaveNet and Standard (legacy) | A, B, C, D, F, N, O | Full | Same as Neural2 | $4 (4M free) |

- **Request limit:** 5,000 bytes per request.
- **Long Audio Synthesis:** still v1beta1 Preview. Runs asynchronously on up to about 1 MB of input
  and writes a LINEAR16 WAV to Cloud Storage. The examples use Standard voices; which other
  families it supports isn't stated.
- **Encodings:** LINEAR16 (with WAV header), raw PCM, MP3 (32 kbps only), OGG_OPUS, MULAW, ALAW and M4A.
- **Sample rate:** setting `sampleRateHertz` only resamples from the voice's natural rate, which
  Google says "might result in worse audio quality". Gemini outputs 24 kHz. Request LINEAR16 at the
  voice's native rate and resample locally.
- **Instant Custom Voice:** $60 per 1M chars.
- **Gemini 3.8 Flash and Flash-Lite TTS:** GA on Google's Agent Platform API but not available
  through Cloud TTS.

---

## B) Local speech enhancement

**What matters for Blackwell:**
- **sm_120 support:** any PyTorch 2.7+ wheel built with CUDA 12.8 or newer includes it. Current
  stable is v2.15.0 (2026-10-28), whose default PyPI wheel uses CUDA 13.2. Under WSL2, CUDA 13.x
  needs an R580 or newer Windows driver (this machine: 610.62).
- **torchaudio is the bigger problem.** It has been in maintenance mode since 2.8, and in 2.9 its
  audio decoding/encoding moved to TorchCodec and older APIs were removed. Older repos that use
  `torchaudio.load`, `info` or `backend` need `pip install torchcodec` or a pin to 2.8.

| Tool | Status (latest) | Licence: code / weights | What it fixes; sample rates | GPU, Blackwell and CPU | Known artefacts | Install |
|---|---|---|---|---|---|---|
| **DeepFilterNet3** | Dormant. Last release v0.5.6 (2023-08-31); last code commit 2024-10; licence README edit 2026-11 | MIT or Apache-2.0 / same | Noise suppression at 48 kHz. The Python CLI resamples in and out; the Rust binary accepts 48 kHz WAV only | The PyPI package breaks on torchaudio 2.9+ (issue #662, closed "not planned"). Pin torch/torchaudio 2.8 (cu128 builds exist), or use the Rust `deep-filter` binary or LADSPA plugin, which run real-time on CPU with no torch | Can over-suppress at full strength; `--pf` "slightly over-attenuates". `--atten-lim` mixes the original noisy signal back in | `pip install deepfilternet`, or release binary `deep-filter-0.5.6-x86_64-unknown-linux-musl` |
| **ClearerVoice-Studio** (MossFormer2_SE_48K / SR_48K) | Slowing. `clearvoice` 0.1.2 (2025-07); last commit 2025-08 | Apache-2.0 / Apache-2.0 | SE: denoise at 48 kHz. SR: bandwidth extension from ≥16 kHz-effective input to 48 kHz; needs clean input, so run SE first | torch ≥2.0.1, unpinned. File reading uses pydub/ffmpeg; torchaudio only for Kaldi filterbank features, so likely works on cu128+ (untested). Needs numpy<2. VRAM grows with file length (#131, #154), so chunk long files | Distortion when `decode_window` is changed (#101); NumPy-path bug on clips over 20 s (#169); open-source results worse than the hosted demo (#57) | `pip install clearvoice` |
| **SGMSE+** (48 kHz EARS checkpoints) | Academic but maintained; last commit 2026-05 | MIT / checkpoints trained on EARS data, which is CC-NC 4.0, so treat the weights as non-commercial | Denoise (EARS-WHAM) and de-reverb (EARS-Reverb) at 48 kHz | torch unpinned; numpy<2; calls `torchaudio.load`, so add torchcodec. Diffusion sampler, 30 steps by default, so needs a GPU (CPU likely impractical, my estimate) | The authors say diffusion SE "may produce vocalizing and breathing artifacts in adverse conditions" | `pip install -r requirements.txt`, then `python enhancement.py --test_dir … --enhanced_dir … --ckpt …` |
| **Demucs v4.1** (htdemucs; now at adefossez/demucs, as the Meta repo is archived) | 4.1.0 released 2026-07-11. Maintainer warns "slow replies, no new feature" | MIT / weights licence "not clear" (MusDB research-only data) | Separates vocals from music or sound effects; 44.1 kHz stereo output | torch ≥2.1; audio I/O via `sphn`, no torchaudio, so fine on cu128+. Needs ≥3 GB VRAM (~7 GB at defaults). CPU takes about 1.5× the track length | Trained on music; not a denoiser or de-reverb tool | `pip install -U demucs`, then `demucs --two-stems=vocals` |
| **python-audio-separator** (UVR / RoFormer model collection) | Very active: v0.49.1 (2026-12-01) | MIT / model licences not stated (credit UVR) | Vocal isolation, de-reverb/de-echo, denoise, and "aspiration" (breath) models; 44.1 kHz output | PyTorch ≥2.3. RoFormer `.ckpt` models run in torch, so fine on cu128+. ONNX MDX models need an onnxruntime-gpu build that supports Blackwell (the README still lists CUDA 11.8/12.2). CPU install available | Aggressive models strip breaths and room tone; `less_aggressive` variants are provided | `pip install "audio-separator[gpu]"` |
| **Sidon v0.1** (new, 2025) | Active; last commit 2026-11-24 | MIT / MIT | Generative restoration covering noise, reverb, band limiting, clipping, codec damage and packet loss. Input resampled to 16 kHz; output 48 kHz | Tested with torch ≥2.8; TorchScript CUDA checkpoints; up to 500× faster than real time on GPU. No documented single-speaker CLI: copy the HF Space's `app.py`, which processes in 96-s chunks | Re-synthesises the speech, so it can change words or timbre (WER slightly worse than text-conditioned Miipher). Authors call the code "only partially smoke-checked" | `git clone https://github.com/sarulab-speech/Sidon && uv sync` |
| **UniPASE** (new, 2026, IEEE TASLP) | Last commit 2026-08. Basis of the 1st-place objective-evaluation entry in the URGENT 2026 challenge | MIT / Apache-2.0 | General-purpose enhancement including packet-loss concealment. A 16 kHz vocoder feeds a PostNet that upsamples to 48 kHz; output resampled to the input rate or `--sr_out` | `requirements.txt` pins `torch==2.6.0+cu118`, which has no sm_120 support; install a cu128+ build over it. `-D cpu` works | Top band regenerated, so timbre may shift. Designed for low hallucination but still generative | `pip install -r requirements.txt`, then `python -m inference.inference_long -I in -O out` |
| **Resemble Enhance** | Dormant; last commit 2024-12. PyPI 0.0.1 dates from 2023 | MIT / MIT | Denoiser plus generative enhancer (restoration and bandwidth extension); 44.1 kHz | Both PyPI builds pin torch 2.1.1 and deepspeed 0.12.4, so no sm_120. Git main relaxes these to minimums but still pulls in deepspeed. Uses `torchaudio.load`/`save`, so needs torchcodec. `--device cpu` possible but likely slow | Users report "Enhancing changes words" (#43), and output differs from Resemble's hosted UI (#64). Mitigate with `--denoise_only` or lower `--lambd` / `--tau` | `pip install resemble-enhance --upgrade` (pinned), or install from git main |
| **VoiceFixer** | Dormant; last commit 2025-02. PyPI 0.1.3 dates from 2023-11 | MIT / not stated | One model for noise, reverb, low bandwidth (2–44.1 kHz) and clipping; 44.1 kHz vocoder | torch ≥1.7, so torch itself is fine, but old librosa/NumPy APIs break (#48) and need pins or patches. Runs on CPU | Vocoder re-synthesis, so timbre may change (my inference); an issue reports no effect on treble (#57) | `pip install voicefixer` |

**Also checked:**
- **Meta Denoiser:** archived 2023-10-31, CC-BY-NC 4.0, 16 kHz. Skip it.
- **LavaSR:** Apache-2.0, accepted to Interspeech 2026. A fast bandwidth-extension option: 8–48 kHz
  in, 48 kHz out, ~500 MB VRAM, 50–60× real-time on CPU. Its README admits a "metallic" sound, and
  it was trained only on VCTK.
- **SAM-Audio (Meta):** prompt-driven sound separation with gated weights under the SAM License.
  Overkill for narration.

### Recommended default chain for ACX audiobooks
Process in 48 kHz mono float and always keep the raw take. Run each pass only when measurement shows
it is needed; none should be always-on.
1. **Analyse (DSP):** `astats` / `ebur128` for RMS, peaks, room-tone noise floor and clipping.
2. **Rumble (DSP):** `highpass=f=80`. ffmpeg's `highpass` defaults to **3000 Hz**, so always set `f`.
   Notch out hum only if present.
3. **Clips and clicks (DSP):** `adeclip` only if samples are clipped; gentle `adeclick` for impulsive
   clicks. No maintained open neural de-clicker was found, so mouth clicks stay manual edits.
4. **Bleed (neural, only if needed):** Demucs `--two-stems=vocals` or a RoFormer vocal model.
5. **Denoise (neural, the default pass):** DeepFilterNet3 with `--atten-lim` around 12–20 dB (my
   starting point) to keep natural room tone. For steady hiss only, `afftdn` with a noise profile
   sampled from room tone (`sn`) at a modest `nr` may be enough. For heavy, changing noise,
   MossFormer2_SE_48K.
6. **De-reverb (neural, only for roomy takes):** a less-aggressive RoFormer de-reverb model, or
   SGMSE+ EARS-Reverb (non-commercial weights).
7. **Bandwidth extension (only for band-limited sources such as phone, Zoom or low-bitrate files):**
   MossFormer2_SR_48K after denoising, or LavaSR.
8. **Rescue only:** Sidon, UniPASE or Resemble Enhance for badly damaged takes. Because they can
   change words, check each output with an ASR word-diff against the script.
9. **De-ess (DSP):** `deesser`.
10. **Level (DSP):** two-pass `loudnorm` (measure with `print_format=json`, then apply with
    `linear=true` and the `measured_*` values), aiming at about −20 LUFS and −3.5 dBTP (my starting
    point). Then check the ACX limits with `astats`, because LUFS is not RMS: RMS −23 to −18 dB,
    peaks ≤ −3 dB, noise floor ≤ −60 dB RMS. Set the output rate explicitly, because dynamic-mode
    `loudnorm` upsamples to 192 kHz.
11. **Gate (last resort):** if the noise floor fails, prefer stronger denoising. At most a gentle
    `agate` with partial range. ACX QA blogs warn that "improper use of noise reduction" gives
    "overly processed" audio. Keep real room tone at the start and end.
12. **Deliver:** `aresample=44100:resampler=soxr`, then `libmp3lame -b:a 192k` CBR (ACX wants
    ≥192 kbps CBR at 44.1 kHz).

**Classic DSP vs neural:** use ffmpeg for everything deterministic and measurable (highpass and hum,
clip and click repair, de-essing, loudness and peak control, gating, resampling, encoding, steady
hiss). Use neural models only for changing noise, reverb, music/effects bleed and bandwidth
extension. `arnndn` is a lightweight RNNoise fallback that needs a model file; DeepFilterNet3 is
generally better (my judgement). `dynaudnorm` / `speechnorm` lift pauses and breaths frame by frame:
fine for podcasts, risky for ACX noise floor and consistency; cap `maxgain` if used.

**App design notes:** separate environments per tool (their pins conflict: DeepFilterNet3,
ClearerVoice and SGMSE need numpy<2; UniPASE pins numpy 2.5.1; the DeepFilterNet3 Python package
needs torch 2.8). Queue GPU passes in the same single GPU worker discipline as TTS; CPU-only passes
(the DeepFilterNet3 Rust binary, ffmpeg) can run alongside. Offer wet/dry mix and A/B listening per
pass.

### Sources
- ElevenLabs: https://elevenlabs.io/docs/overview/models ;
  https://elevenlabs.io/docs/overview/capabilities/text-to-speech/eleven-v4 ;
  https://elevenlabs.io/docs/api-reference/text-to-speech/convert ;
  https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps ;
  https://elevenlabs.io/docs/api-reference/text-to-dialogue/convert ;
  https://elevenlabs.io/docs/eleven-api/guides/how-to/text-to-speech/request-stitching ;
  https://elevenlabs.io/docs/help-center/product/core-capabilities/text-to-speech/how-do-audio-tags-work-with-eleven-v3-and-v4 ;
  https://elevenlabs.io/docs/api-reference/text-to-voice/design ;
  https://elevenlabs.io/docs/api-reference/voices/ivc/create ;
  https://elevenlabs.io/docs/api-reference/voices/pvc/create ;
  https://elevenlabs.io/docs/api-reference/voices/pvc/train ;
  https://elevenlabs.io/docs/api-reference/forced-alignment/create ;
  https://elevenlabs.io/docs/changelog ; https://elevenlabs.io/pricing/api
- Google Cloud TTS: https://docs.cloud.google.com/text-to-speech/docs/list-voices-and-types ;
  https://docs.cloud.google.com/text-to-speech/docs/chirp3-hd ;
  https://docs.cloud.google.com/text-to-speech/docs/gemini-tts ;
  https://docs.cloud.google.com/text-to-speech/docs/create-audio-text-long-audio-synthesis ;
  https://docs.cloud.google.com/text-to-speech/quotas ;
  https://docs.cloud.google.com/text-to-speech/docs/reference/rest/v1/AudioConfig ;
  https://docs.cloud.google.com/text-to-speech/docs/reference/rpc/google.cloud.texttospeech.v1 ;
  https://docs.cloud.google.com/text-to-speech/docs/release-notes ;
  https://cloud.google.com/text-to-speech/pricing
- Enhancement: https://github.com/Rikorose/DeepFilterNet (issue #662) ;
  https://github.com/modelscope/ClearerVoice-Studio ;
  https://huggingface.co/alibabasglab/MossFormer2_SE_48K ;
  https://huggingface.co/alibabasglab/MossFormer2_SR_48K ; https://github.com/sp-uhh/sgmse ;
  https://arxiv.org/abs/2212.11851 ; https://github.com/facebookresearch/ears_dataset ;
  https://github.com/adefossez/demucs ; https://pypi.org/project/demucs/ ;
  https://github.com/nomadkaraoke/python-audio-separator ;
  https://github.com/sarulab-speech/Sidon ; https://huggingface.co/sarulab-speech/sidon-v0.1 ;
  https://arxiv.org/abs/2509.17052 ; https://github.com/xiaobin-rong/unipase ;
  https://huggingface.co/Xiaobin-Rong/unipase ; https://arxiv.org/abs/2604.14606 ;
  https://github.com/resemble-ai/resemble-enhance (issue #43) ;
  https://pypi.org/project/resemble-enhance/ ; https://github.com/haoheliu/voicefixer ;
  https://github.com/ysharma3501/LavaSR ; https://github.com/facebookresearch/denoiser ;
  https://github.com/facebookresearch/sam-audio
- PyTorch: https://pytorch.org/blog/pytorch-2-7/ ; https://github.com/pytorch/pytorch/releases ;
  https://github.com/pytorch/audio/issues/3902
- ffmpeg and ACX: https://ffmpeg.org/ffmpeg-filters.html ;
  https://www.acx.com/help/article/what-are-the-acx-audio-submission-requirements (loads via
  JavaScript; the agent used the search index's copy) ;
  https://www.acx.com/mp/blog/why-did-my-title-fail-qa-part-4 ;
  https://www.acx.com/mp/blog/now-in-beta-narrator-voice-replicas-on-acx
