# Target TTS models: verification against official sources

> Research note, 2026-12-04. Made by a Claude Code subagent from official sources only: GitHub API,
> raw READMEs and docs, Hugging Face API metadata and file lists, PyPI JSON, arXiv and vendor blogs.
> No weights were downloaded and nothing was run (chatterbox-tts wheels, code only, were downloaded
> to search their contents). The four names come from the owner's narration brief
> (`ChapterStream_Local_Narration_Implementation.pdf`, 29 Nov 2026), which warned they were a
> shortlist, not a verified manifest.

**Bottom line:** all four models exist. Two names need care:
- **VoxCPM2** lives in the `OpenBMB/VoxCPM` repo, not a repo of its own.
- **"Chatterbox Multilingual V3"** is a checkpoint file inside `ResembleAI/chatterbox`. It only works
  from the GitHub source; no PyPI release includes it.

---

## 1. ZONOS3-Mini (Zyphra): exists as named

- **Evidence:** repo github.com/Zyphra/ZONOS3-Mini, created 2026-10-29 (the README's clone line
  `git@github.com:Zyphra/ZONOS3.git` is the repo's old name; the GitHub API redirects it). Weights
  huggingface.co/Zyphra/ZONOS3-Mini, created 2026-11-09, last modified 2026-11-17. Blog
  zyphra.com/our-work/zonos3-mini, dated Nov 9, 2026. Paper arXiv 2611.16525, Nov 12, 2026.
- **Latest:** no tags or releases. Last commit 2026-12-04.
- **HF IDs:** `Zyphra/ZONOS3-Mini` holds the LM (`lm/zonos3_mini`), codec, speaker encoder, `gguf/`
  and `web/`. Optional: `Zyphra/fusealign` (aligner for speech editing) and `Qwen/Qwen3-ASR-1.7B`.
- **Licence:** code MIT. Weights Apache-2.0 ("Model weights are released under Apache 2.0").
  Commercial use allowed. No watermark, consent or misuse terms anywhere. Open issue #9 asks where
  the 27 preset voices come from and whether the speakers consented; no reply. The default
  `serve.sh` turns on the opt-in `phonemize` group, which pulls in GPL-3.0 espeak-ng.
- **Size and specs:** 800M total, about 100M active (mixture-of-experts, 64 experts, top-2); the
  arXiv paper says 886M. 44.1 kHz output, 43 languages. The CUDA server needs "about 9 GB" of
  weights (LM 1.77 GB + codec 7.96 GB + decoder head 0.52 GB). The whole HF repo is 30.9 GB.
- **British accent:** yes, three ways: British preset voices (Imogen, female; Rupert, male); an
  `accents_en.british` steering control (the docs' "BBC newsreader" preset); a British reference
  clip. The `"en_gb"` language code exists, but only changes text normalisation, not the accent.
- **Features:**
  - Cloning from a raw clip (up to 60 s, no transcript needed, with speaker CFG) or from a 192-d
    speaker embedding.
  - Voice design uses sliders and steering (age, gender, accent, texture, pitch). No free-text
    description.
  - Emotion and style from numeric steering controls (mood axes, emotions, styles), which can apply
    to word spans.
  - Pace: a speaking-rate setting (30 buckets) plus tempo steering.
  - No paralinguistic tags: `<laugh/>` is read as text. Pause markers exist.
  - `seed` parameter, echoed back in an `X-Seed` header. Streaming supported.
  - Up to 10 minutes of audio per generation (32,768-token context).
  - LACI, an alignment guard, rolls back skipped or stalled text. Requires the `fa` attention backend.
- **The brief's claims hold:**
  - **NVIDIA runtime and HTTP server:** the CUDA server is built on Mini-SGLang, for "Linux x86_64
    with an NVIDIA GPU (tested on H100)". It listens on 127.0.0.1:1919 with a native
    `/v2/generate` and an OpenAI-compatible `/v1/audio/speech`. Alternatives: a C++/ggml server
    (CPU, CUDA, Vulkan), MLX, WebGPU, and `sgl-omni serve --model-path Zyphra/ZONOS3-Mini --port 8000`.
  - **Persistent speaker embeddings:** export float32 [192] `.npy` embeddings
    (`GET /v2/speakers/{id}/embedding`, `embed_speaker_file`, or ggml's `--save-speaker-embedding`).
    Reuse with `speaker_embedding_base64` or by placing `.npy`/`.npz` files in
    `--tts-default-voices-dir`, which survive restarts. `POST /v2/speakers` is only a per-session
    cache keyed by `X-TTS-Session-ID`.
- **Runtime:** uv with Python 3.12 pinned; `constraints.txt` pins `torch==2.9.1+cu128`. Needs the
  CUDA 12.8 toolkit at `/usr/local/cuda-12.8`. "The first CUDA start JIT-compiles kernels, which
  takes several minutes." Kernel packages: sgl_kernel, flashinfer 0.5.3 (cu128), tilelang 0.1.14,
  fla-core, sonic-moe, quack-kernels and cutlass-dsl. The CUDA server is Linux-only.
- **Blackwell (sm_120):** no issues filed; only tested on H100.
  - `env.sh` treats any GPU with compute capability ≥ 9 as Hopper, so an RTX 5090 (12.0) would get
    the two kernels the docs call "Hopper-only": SonicMoE's quack grouped GEMM and FLA's TileLang
    kernels. The documented override is `FLA_TILELANG=0 ZONOS3_USE_TRAINING_SONIC_EXPERTS=0`.
  - The default `fa` attention backend is sgl-kernel FA3. The docs only describe sm_80 and Hopper
    builds, and SGLang's own docs list only triton or flashinfer for SM120. `--attn fi`
    (FlashInfer) exists, but LACI needs `fa`.
  - Treat this server as unproven on a 5090.
- **Published speed:** one H100: median time to first audio 80 ms with 8 concurrent requests; peak
  throughput 457 s of audio per second. Browser: under 570 ms on a Pixel 9, under 150 ms on an M3
  MacBook Air. No VRAM figure; `serve.sh` gives the KV cache half the GPU (`--memory-ratio 0.5`).
- **Install and run:** `git clone --recurse-submodules …` → `uv sync --locked --all-packages` →
  `servers/sgl/scripts/serve.sh`.

## 2. VoxCPM2 (OpenBMB): exists as named

- **Evidence:** github.com/OpenBMB/VoxCPM; huggingface.co/openbmb/VoxCPM2 (created 2026-04-03,
  updated 2026-11-09); arXiv 2606.06928.
- **Latest:** GitHub release and PyPI `voxcpm` 2.0.3 (2026-05-11). 2.0.0 "VoxCPM 2 Released" was
  2026-04-06. Last commit 2026-11-09 (docs).
- **Checkpoint:** `openbmb/VoxCPM2` = `model.safetensors` (4.58 GB) + `audiovae.pth` (0.38 GB),
  4.96 GB in all; 2.29B parameters in BF16, marketed as "2B". Older: `openbmb/VoxCPM1.5`,
  `openbmb/VoxCPM-0.5B`.
- **Licence:** Apache-2.0 for code and weights, "free for commercial use". No watermark. The README
  says it is "strictly forbidden to use VoxCPM for impersonation, fraud, or disinformation" and
  recommends labelling AI-generated content.
- **Specs:** 48 kHz output from a 16 kHz reference. 30 languages plus 9 Chinese dialects, no
  language tag needed.
- **British accent:** no locale code; use a British reference clip. A design prompt could ask for a
  British accent, but there is no official accent example.
- **Features:**
  - Voice design from text: `"(description)Text"`.
  - Controllable cloning: a clip with no transcript, plus style text such as
    "(slightly faster, cheerful tone)".
  - "Ultimate" cloning: a clip plus its transcript; this mode ignores style instructions.
  - Reference length: "5 to 30 seconds is a practical range".
  - `seed` argument; streaming through `generate_streaming()`.
  - Maximum sequence 8192 tokens at 6.25 Hz.
- **Long-form stability:** split long text into segments (long inputs risk running out of memory or
  never stopping); `retry_badcase` retries bad takes. The model card warns of "occasional
  instability … with very long or highly expressive inputs". Design and style results may need 1–3
  tries.
- **Runtime:** Python ≥3.10 and <3.13, PyTorch ≥2.5.0, CUDA ≥12.0. torch isn't pinned, so a cu128
  build can be installed first. Optional faster engines: Nano-vLLM (`pip install
  nano-vllm-voxcpm`), vLLM-Omni (`vllm serve openbmb/VoxCPM2 --omni`), llama.cpp-omni for GGUF.
- **Blackwell:** works after installing cu128 torch (#11). Open #258: on Windows, `optimize=True`
  (torch.compile + CUDA graphs) breaks after a few generations inside Gradio. #282: an RTX PRO 6000
  Blackwell ran slower than a 4090 on the stock code; closed with advice to use vLLM-Omni or
  Nano-vLLM. #326 (closed): Nano-vLLM with LoRA degraded quality on sm_120.
- **Published:** about 8 GB VRAM; RTF about 0.30 on an RTX 4090 with plain PyTorch, about 0.13 with
  Nano-vLLM.
- **Run:** `pip install voxcpm`, then `VoxCPM.from_pretrained("openbmb/VoxCPM2", load_denoiser=False)`,
  or `voxcpm design --text "…" --output out.wav`.

## 3. Qwen3-TTS 1.7B (Qwen): exists as named, 12Hz checkpoints

- **Evidence:** github.com/QwenLM/Qwen3-TTS; HF collection Qwen/qwen3-tts; arXiv 2601.15621.
- **Dates:** released 2026-01-22. No tags. Last commit 2026-03-17. PyPI `qwen-tts` 0.1.1
  (2026-02-06).
- **HF IDs** (all Apache-2.0, all created 2026-01-21):
  - `Qwen/Qwen3-TTS-12Hz-1.7B-Base`: 1.93B parameters (BF16), 4.54 GB. Cloning and fine-tuning; no
    instruction control.
  - `Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice`: 1.92B, 4.52 GB. Nine preset speakers plus instructions.
  - `Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign`: 1.92B, 4.52 GB. Voice from a text description.
  - Also released: `Qwen/Qwen3-TTS-12Hz-0.6B-Base`, `…-0.6B-CustomVoice` and
    `Qwen/Qwen3-TTS-Tokenizer-12Hz`. Not released: a 0.6B VoiceDesign, and the paper's 25Hz models.
- **Licence:** Apache-2.0 for code and weights; commercial use allowed. No consent, misuse or
  watermark terms.
- **Specs:** 24 kHz output (the tokenizer's `output_sample_rate` is 24000). 10 languages (zh, en,
  ja, ko, de, fr, ru, pt, es, it) plus Beijing and Sichuan dialect presets.
- **British accent:** the language label is just "English", and the English presets are Ryan and
  Aiden ("Sunny American male"). Use a British clip with Base. Putting the accent in a VoiceDesign
  description isn't documented.
- **Features:** "3-second" cloning with `ref_audio` + `ref_text`; `x_vector_only_mode` skips the
  transcript at lower quality; reusable clone prompts via `create_voice_clone_prompt`; instructions
  (tone, speaking rate, emotion) on CustomVoice and VoiceDesign only; no seed argument and no
  paralinguistic tags; default `max_new_tokens=2048`, about 164 s of audio per call.
- **Streaming caveat:** the 97 ms latency claim is about the architecture. The package docstring
  says `non_streaming_mode=False` "only simulates streaming text input… rather than enabling true
  streaming input or streaming generation."
- **Long text:** with default clone settings the speaking rate drifts faster over long text (#239,
  closed as not planned; PR #362 open). Pass `non_streaming_mode=True`.
- **Runtime:** the README suggests Python 3.12; pins `transformers==4.57.3` and
  `accelerate==1.12.0`; torch unpinned. flash-attn optional, fp16/bf16 only. vLLM-Omni: "Now only
  offline inference is supported." A DashScope cloud API is also offered.
- **Blackwell:** no sm_120 incompatibility, since torch isn't pinned. #89 "Very slow inference on
  5090" (closed as not planned): the stock package ran about 10× slower than real time on Windows;
  one user got about 3× faster after moving to Linux; a community fork reached RTF below 0.25 on a
  5090 using torch.compile and CUDA graphs. One user found flash-attn about 15% slower on 50-series
  cards.
- **Published (paper Table 2):** Qwen's internal vLLM engine on an unnamed GPU. 12Hz-1.7B: first
  packet 101 ms and RTF 0.313 with one request; 0.463 with six. No VRAM figure.
- **Run:** `pip install -U qwen-tts`, then
  `Qwen3TTSModel.from_pretrained("Qwen/Qwen3-TTS-12Hz-1.7B-Base", device_map="cuda:0", dtype=torch.bfloat16)`,
  or `qwen-tts-demo <model-id> --ip 0.0.0.0 --port 8000`.

## 4. Chatterbox Multilingual V3 (Resemble AI): exists, as a checkpoint only

- **Evidence:** the README's "Latest Release: Chatterbox Multilingual V3";
  `src/chatterbox/mtl_tts.py` maps `"v3"` to `t3_mtl23ls_v3.safetensors` in HF `ResembleAI/chatterbox`.
- **Every official release** (pip versions confirmed by searching the wheels):

| Release | Date | HF | chatterbox-tts |
|---|---|---|---|
| Original English, 0.5B | 2025-05-28 (HF repo created 2025-04-24) | ResembleAI/chatterbox (`t3_cfg`) | 0.1.0–0.1.2 |
| Multilingual v1, 23 languages | 2025-09-04 | same repo (`t3_23lang`) | 0.1.3, 0.1.4 |
| Multilingual V2 | GitHub 2025-09-25 | same repo (`t3_mtl23ls_v2`) | 0.1.5 (2025-12-12) |
| Turbo, 350M, English, paralinguistic tags | 2025-12-15 | ResembleAI/chatterbox-turbo | 0.1.6; 0.1.7 (2026-03-26) only changed dependencies |
| **Multilingual V3**, 0.5B, plus 6 Single Language Packs | opt-in 2026-05-01; release 2026-06-10 | `t3_mtl23ls_v3` in ResembleAI/chatterbox; packs are ResembleAI/Chatterbox-Multilingual-{zh-cmn, es-mx-latam, pt-br, es-es, pt-pt, hi} | **None.** GitHub master only, still versioned 0.1.7 |
| Nano, 110M, English | HF 2026-04-14, updated 2026-07-21 | ResembleAI/chatterbox-nano | None |

- **Newest:** V3 is the newest multilingual model, and Nano has the most recent weights. After that
  the README says: "As of August 2026, Chatterbox is retired research and is no longer maintained."
  The only git tag is v0.1.2.
- **Licence:** MIT for code and weights; commercial use allowed. Every `generate()` call applies the
  Perth watermark unconditionally. The only usage term is "Don't use this model to do bad things."
  The licence of the demo reference voices is unclear (#574, open).
- **Specs:** 500M parameters, 24 kHz, 23 languages. The V3 download is about 3.2 GB.
- **British accent:** `language_id="en"` only. The accent follows the reference clip; outputs "may
  inherit the accent of the reference clip's language".
- **Features:** zero-shot cloning (the model uses the first 6 s of the clip and the decoder the
  first 10 s; Turbo and Nano require clips longer than 5 s); no voice design; `exaggeration`
  controls emotion intensity and `cfg_weight` affects pace; paralinguistic tags only on Turbo and
  Nano; no seed argument and no official streaming; capped at 1000 speech tokens, about 40 s per
  call (#76).
- **Runtime:** tested on Python 3.11 and Debian 11. Pins `torch==2.6.0` (below Python 3.14),
  `transformers==5.2.0` and `gradio==6.8.0`.
- **Blackwell blocker:** torch 2.6.0 has no sm_120 kernels, so generation fails with "no kernel
  image" (#64, #221 and #344, all open). Open PR #565 documents the fix: install torch cu128 first,
  install chatterbox with `--no-deps`, and save audio with soundfile because `torchaudio.save` fails
  on 2.9.
- **V3 problems:** PyPI 0.1.7 has no `t3_model` argument, so the README's call raises TypeError
  (#530/#578). Leaving out `t3_model` still loads V2. The language packs won't load with the stock
  code (#578; fix in open PR #583). V3 regresses Swedish, Danish and Finnish (#551, #584).
- **Published speed:** none for GPUs. Nano is "3x faster than realtime on 8 CPU cores".
- **Run:** `git clone https://github.com/resemble-ai/chatterbox.git && pip install -e .`, then
  `ChatterboxMultilingualTTS.from_pretrained(device="cuda", t3_model="v3")`.

---

## Summary

| Model | Status | HF ID(s) | Weights licence | SR | Cloning | Voice design | Blackwell notes |
|---|---|---|---|---|---|---|---|
| ZONOS3-Mini | Exists | Zyphra/ZONOS3-Mini | Apache-2.0 | 44.1 kHz | Yes: clip up to 60 s, or saved embedding | Sliders only, no text | torch cu128 pinned, but sm_120 gets the "Hopper-only" kernels and FA3 is unverified; only H100 tested |
| VoxCPM2 | Exists (repo OpenBMB/VoxCPM) | openbmb/VoxCPM2 | Apache-2.0 | 48 kHz | Yes: 5–30 s, transcript optional | Yes, from text | Works with cu128 torch; torch.compile unstable on Windows |
| Qwen3-TTS 1.7B | Exists | Qwen/Qwen3-TTS-12Hz-1.7B-{Base, CustomVoice, VoiceDesign} + Tokenizer-12Hz | Apache-2.0 | 24 kHz | Yes (Base): 3 s + transcript | Yes (VoiceDesign) | Runs; stock package slow on a 5090 without compile tuning |
| Chatterbox Multilingual V3 | Exists as a checkpoint; GitHub only | ResembleAI/chatterbox (`t3_mtl23ls_v3`) | MIT, watermark always on | 24 kHz | Yes: 6–10 s used | No | Every PyPI release pins torch 2.6.0, so it fails on sm_120 |

## Red flags and blockers
1. **Chatterbox:** retired in August 2026 with no maintenance; V3 not on PyPI; the torch 2.6.0 pin
   breaks sm_120; language packs can't be loaded; V3 regresses Nordic languages; outputs always
   watermarked; calls capped at about 40 s.
2. **ZONOS3-Mini:** the CUDA server is unproven on sm_120 (Hopper detection and the FA3 backend are
   the risks; LACI needs `fa`; only H100 tested) — plan a test, or fall back to the ggml-CUDA
   server or SGLang-Omni. The CUDA server is Linux-only and JIT-compiles for several minutes on
   first start. Preset-voice consent is unanswered (#9), and the default serve script pulls in
   GPL-3.0 espeak-ng. The README clone line uses the old repo name over SSH.
3. **Qwen3-TTS:** no real streaming in the official package; stock inference is slow; long cloned
   text drifts faster unless `non_streaming_mode=True`; no British preset voice; repo quiet since
   March 2026.
4. **VoxCPM2:** requires Python below 3.13; long text must be chunked; design or style output can
   need retries. The cleanest option for licensing and Blackwell support.
5. **WSL2:** no vendor mentions it. All four are Linux-first. ZONOS3 also needs the CUDA 12.8
   toolkit inside WSL (already present on this machine at `/usr/local/cuda-12.8`).
