# VoxPop — Technical Spec (v1)

v1, draft 1 · 2026-12-08 · written against `docs/PLAN.md` draft v0.3 (2026-12-08) · status: draft
for the owner's review. M0 code starts once it is signed off (PLAN §15).

**How to use this spec.** `PLAN.md` says what VoxPop does and why. This spec is the technical
contract that says exactly how: M0 is built against it, and later milestones extend it. If code and
spec disagree, one of them is fixed deliberately, never left to drift. If the spec and the plan
disagree about what the product should do, the plan wins and the spec is corrected. Read §0 and §1
first, because every other section follows them; then read the sections your work touches.

- **Citations.** "(PLAN §6 Rule 1)" names the plan rule a contract comes from; "§12" inside this
  spec means SPEC §12. LyreBird code is cited by path and line in `c:\repos\MusicPrompter` at commit
  `b9f631f` (LyreBird's own docs call the folder `c:\repos\LyreBird`, which doesn't exist).
  ChapterStream code is cited by path and line in `c:\repos\ChapterStream` as read on 2026-12-08
  (HEAD `a371cc2`, with uncommitted changes in its working tree).
- **Milestone tags.** An untagged rule holds from M0. "M1+" (or M2+, …) marks a contract fixed now
  so that a later milestone only adds to it; M0 doesn't build it. M0 runs on fake workers, and its
  real-GPU steps run only in windows the owner gives (§17).
- **Decisions.** "*Decided here:*" marks a choice the plan left open, with its reason in one line.
  §20 lists every one for the owner's review. Nothing here decides what the plan reserves for the
  owner: real GPU runs, paid calls, and any change to LyreBird beyond the approved lease patch (§11).
- **Testable.** Every rule is written to be checked by a test, a script or a review step. §9 says
  which test tier checks what.

## Contents

| § | Section | Main plan sources |
|---|---|---|
| 0 | Ground rules | PLAN §2, §6, §14 |
| 1 | Conventions (names, ids, times, errors, versions, ports, paths) | PLAN §3, §5.1, §5.3 |
| 2 | Repository layout and ownership | PLAN §5.2 |
| 3 | Processes and runtime layout | PLAN §5.1, §6 |
| 4 | Engine CLI, start-up and the launcher | PLAN §5.1, §5.2, §15 |
| 5 | Auth, secrets and paid calls | PLAN §2 rule 7, §14, §19.5 |
| 6 | HTTP API v1 | PLAN §5.1, §7, §19.7 |
| 7 | Events (SSE) | PLAN §4.2, §5.2 |
| 8 | Worker protocol v1 (TTS hosts and the NQ worker) | PLAN §5.2, §6, §7, §10 |
| 9 | Fake workers, test tiers, the e2e harness and dev commands | PLAN §2 rule 12, §15 |
| 10 | GPU safety (lease v1, arbiter, no-kill rules, foreign-GPU guard, incidents, budgets, evidence trail) | PLAN §6 |
| 11 | The LyreBird lease patch | PLAN §6 Rule 4, §19.6, §19.12 |
| 12 | Database schema v1 and migrations | PLAN §5.2, §5.3, §8 |
| 13 | Storage, provenance, mirrors, backups and retention | PLAN §2 rules 5–6, §5.3 |
| 14 | Environments, locks and the model cache | PLAN §2 rule 8, §3, §7 |
| 15 | The parity engine (Chatterbox) | PLAN §7, §19.15 |
| 16 | NQ in M0 (the nq worker's role, the placement probe and its decision rule) | PLAN §6 Rule 2, §10 |
| 17 | GPU windows: probes and engine spikes | PLAN §5.4, §15, §19.8, §19.11 |
| 18 | Studio shell (design tokens, fonts, icon and splash, primitives, gallery, status chip, Settings drawer) | PLAN §4 |
| 19 | Module map | PLAN §5.2 |
| 20 | Open questions and decisions taken in this spec | PLAN §19 |

---

## 0. Ground rules

These carry over the rules of LyreBird's SPEC §0 that still apply, renamed, and state PLAN §2's
ground rules as contracts. They bind every section. Where a section seems to conflict with one, the
ground rule wins and the section is corrected.

1. **Standalone.** (PLAN §2 rule 1; LyreBird SPEC §0 rule 1)
   - VoxPop copies the code it needs from LyreBird and ChapterStream/Serially into its own repo. At
     run time no import, `sys.path` entry, symlink or subprocess points into `c:\repos\MusicPrompter`
     or `c:\repos\ChapterStream`.
   - It never calls, probes, starts, stops or signals another app's process or service, and never
     connects to another app's port (§1.7). ChapterStream stays untouched: VoxPop never reads its
     database or its voices.
   - It reads another app's files only where this spec names them (§1.8.10): ChapterStream's
     Chatterbox environment, copied once at setup to clone the parity environment (§14, §15);
     local Hugging Face caches (already copied, 2026-12-08); and, from M7, LyreBird's export folder
     as a read-only source of beds and effects.
   - The only runtime artefact VoxPop shares with another app is the GPU lease directory (§1.8.4),
     shared with LyreBird through the approved patch (§11). That patch is the only change VoxPop
     makes to another app; the owner sees the diff first and commits it.
   - ChapterStream may later use VoxPop's engines as an outside client of API v1 (§6), through
     VoxPop's queue and lease. Nothing in ChapterStream changes now.
2. **Write only inside VoxPop's own places.** (LyreBird SPEC §0 rule 2; PLAN §3)
   - VoxPop writes only to the repo `c:\repos\VoxPop`, the app home `~/.local/share/voxpop`, the
     lease directory `~/.local/state/gpu-lease/` (lease files only, §10), `%LOCALAPPDATA%\VoxPop`,
     the library `C:\Users\david\Music\VoxPop` and the desktop shortcut `VoxPop.lnk` (§1.8).
   - Every tool VoxPop runs, setup scripts included, gets the cache and install variables of
     §1.8.3, so nothing lands in `~/.cache`, a tool's default store or another app's environment.
   - VoxPop never changes system state: drivers, system CUDA, `.wslconfig`, Windows settings such as
     the TDR delay, conda environments, other apps' environments or shared caches.
3. **Nothing silent.** (PLAN §2 rule 2; LyreBird SPEC §0 rule 5)
   - No silent fallback of device, precision, model, engine or provider: not to the CPU, not to a
     paid API, not to another model. A fallback is refused with a reason, or it is shown and
     recorded as what actually ran.
   - Every check result has an explicit state. `not_run` and `not_measurable` are states of their
     own, shown as such, and never count as passed (§1.5.4).
   - Every failure is recorded with a human-readable reason (§1.5) and shown in the UI. Nothing is
     silently skipped, substituted or retried for ever.
4. **QC accuracy over speed.** (PLAN §2 rule 3) NQ thresholds are never weakened to let a model
   pass. A threshold changes only with calibration data behind it, recorded per judge with that
   evidence (§16; calibration is M1c).
5. **The manuscript is sacred.** (PLAN §2 rule 4) Manuscript text is stored per revision and never
   altered by normalisation, the lexicon, LLM passes or direction, which all live in the performance
   layer. NQ compares a take with the expected spoken text (performance layer applied, markup
   removed), never with tags. (M1+)
6. **Lossless until delivery.** (PLAN §2 rule 5) Takes and masters are FLAC. Each deliverable is
   encoded exactly once, from its master, and every deliverable check runs on the decoded file.
7. **Provenance for every second of audio.** (PLAN §2 rule 6) From the first take, M0's fake slice
   included, each take records who or what voiced it (engine, model revision and voice, or the
   recording), the environment lock, device, precision, seed, resolved settings, and every
   processing pass with its generative flag (§12, §13). A take is never written without its
   provenance.
8. **Paid calls only on purpose.** (PLAN §2 rule 7, §14)
   - A call to ElevenLabs, Google, Claude or GPT shows its estimated cost first, counts against a
     budget and asks for confirmation as PLAN §2 rule 7 says. Paid retries are capped, and an engine
     classed as deterministic is never auto-retried.
   - During development no real paid call is made without the owner's approval. Tests and dev mode
     refuse every paid call: paid SDK constructors raise (§5, §9).
9. **Official sources, pinned, reviewed.** (PLAN §2 rule 8; LyreBird SPEC §0 rule 4)
   - Models, code and packages come only from official sources, pinned to an exact commit or hash,
     never to a branch.
   - Every environment is built from a hash-checked lock and never changed by a
     dependency-resolving install; the parity environment is never installed into (§14).
   - Install scripts and remote code are read before they run.
   - Weights are verified in VoxPop's own cache (§1.8.5). A quantised build is VoxPop's own,
     recorded with its method and output hash; a community quantisation needs the owner's explicit
     exception.
10. **Torch-free engine, context-free idle hosts.** (PLAN §5.1, §6 Rule 1; LyreBird SPEC §0 rule 3)
    - The engine process (`python -m voxpop_engine`, in the `control` environment) never imports
      torch, a CUDA library or a model library; `import torch` fails in `control`, and a T0 test
      asserts it.
    - Only host processes import them. A library that starts CUDA on import is imported only inside
      a leased `load`, and an idle host holds no CUDA context (§8, §10).
11. **A good GPU citizen.** (PLAN §2 rule 9, §6; LyreBird SPEC §0 rule 7)
    - Every GPU-heavy action runs under lease v1, one at a time across the machine (§10).
    - Models load lazily. Admission checks device-wide VRAM and WSL RAM before every load, and an
      idle model unloads and its process exits, releasing its CUDA context (PLAN §6 Rule 3; §10).
    - VoxPop never kills a process it didn't start, identified by its own module path and app home
      (§4). It never kills a host inside a GPU section, never kills a lease holder and never kills on
      a timeout; the only automatic kills are of lease-free orphans from an earlier run, each logged
      (§10).
    - VoxPop never runs `wsl --shutdown` or restarts WSL. When a restart is needed it says so, and
      the owner runs it.
12. **Honest capabilities.** (PLAN §2 rule 10) The UI offers, and the API accepts, only parameters
    whose capability test showed a measurable effect; the API refuses any other (§6, §8).
13. **Preview == export.** (PLAN §2 rule 11; LyreBird SPEC §0 rule 6) What the UI plays comes from
    the same code and settings as the default delivery preset, and Review plays the master (PLAN
    §4.2). Any other audition, such as a Lab listening copy, is labelled as such.
14. **Tests never load real models.** (PLAN §2 rule 12; LyreBird SPEC §0 rule 8)
    - Tests use fake workers (`--fake`), and never load a real model, not even a small CPU one such
      as Silero VAD. No test can reach the real lease, the real app home, a real model or a paid
      API (§9).
    - Real-GPU checks (smoke tests, probes, spikes) are a separate tier. They run only in a window
      the owner gives, after checking nothing else is using the card, under the real lease (§9, §17).
15. **Agents and developers.** (STATUS.md session rules; LyreBird SPEC §0 rule 8) No real model, GPU
    work or paid call without the owner's go-ahead. Never call, start, stop or change LyreBird or
    ChapterStream; the lease patch is prepared as a diff for the owner (§11).
16. **Secrets stay in one file.** (PLAN §14) API keys live only in the 0600 key file (§1.8.2, §5):
    never in the database, backups, events, logs, error messages, API responses, URLs, environment
    variables or worker environments.

---

## 1. Conventions

Every section follows these. A section may add detail inside a convention, never contradict one.

### 1.1 Names

#### 1.1.1 Identity and prefixes

| Use | VoxPop | LyreBird (renamed from) |
|---|---|---|
| Product name (UI, docs, Windows) | `VoxPop` | `LyreBird` |
| Lowercase name (paths, app id in `/api/health`) | `voxpop` | `lyrebird` |
| Python package | `voxpop_engine` | `lyrebird_engine` |
| Environment variables | `VOXPOP_*`, the only prefix | `LYREBIRD_*` and `LB_*` |
| Machine-readable stdout lines | `VP_*` (`VP_READY`, `VP_ERROR`, `VP_EXIT`, `VP_MOCK_READY`) | `LB_*` |
| HTTP headers VoxPop defines | `X-VP-*` (`X-VP-Launcher`) | `X-LB-*` |
| Cookies | `vp_*` (`vp_session`) | `lb_session` |
| Browser storage keys | `voxpop.*`, with no legacy migration | `lyrebird.*`, `musicprompter.*` |
| Windows named objects | `Local\VoxPop.Launcher`, `Local\VoxPop.Launcher.Open` | `Local\LyreBird.*` |
| Thread and task names, temp-file prefixes | `vp-*` (`vp-lifeline`, `/tmp/vp-test-…`) | `lb-*` |
| UI package | `voxpop-ui` | `lyrebird-ui` |
| Launcher source, exe, shortcut | `launcher\VoxPop.cs`, `VoxPop.exe`, `VoxPop.lnk` | `LyreBird.*` |
| Database file | `voxpop.db` | `lyrebird.db` |
| Generated icons | `voxpop.ico`, `voxpop-256.png` | `lyrebird.ico`, `lyrebird-256.png` |
| Sidecar and manifest `app` field | `VoxPop` | `LyreBird` |

LyreBird variables renamed: `LYREBIRD_HOME` → `VOXPOP_HOME`; `LYREBIRD_LIBRARY` → `VOXPOP_LIBRARY`;
`LB_FAKE_SEC_PER_SEC` → `VOXPOP_FAKE_SEC_PER_SEC`; `LB_PARENT_PID` → `VOXPOP_PARENT_PID`;
`LB_ENGINE_URL` → `VOXPOP_ENGINE_URL`; `LB_E2E_PORT`, `LB_E2E_AUTH_PORT`, `LB_E2E_CHROME`,
`LB_E2E_DISTRO` → `VOXPOP_E2E_PORT`, `VOXPOP_E2E_AUTH_PORT`, `VOXPOP_E2E_CHROME`,
`VOXPOP_E2E_DISTRO`. Dropped: `LB_ACE_ROOT`, `LB_ACE_REF`, `LB_MOSS_REF` (music backends) and
`LB_SOURCE_VENV`, `LB_UV_PYTHON` (LyreBird's setup; §14 defines VoxPop's).

- No `VOXPOP_*` variable ever holds a key or token, so the worker allowlist can pass `VOXPOP_*`
  whole (§5).
- *Decided here:* one environment prefix, `VOXPOP_`, replaces both of LyreBird's, so the review's
  `VP_FAKE_SEC_PER_SEC` is `VOXPOP_FAKE_SEC_PER_SEC`. One prefix makes the worker allowlist exact;
  the short `VP_`, `X-VP-` and `vp_` forms follow the reuse note.
- **Copy hygiene (T0).** A test fails if a tracked file outside `docs/` contains `lyrebird` or
  `musicprompter` in any case, `LB_` at a word boundary, or a path into `repos/ChapterStream` or
  `repos\ChapterStream`. Exceptions are only the files the test lists by path, each with its reason,
  such as the foreign-GPU guard's table of other apps (§10), the lease code that names LyreBird as
  a holder (§10, §11), and the fixtures that prove the sweep never matches LyreBird (§9).

#### 1.1.2 Python package and modules

- One package, `voxpop_engine`, in `engine/voxpop_engine/`. Tests are `engine/tests/test_<module>.py`.
- Entry points, which are also the process identities the start-up sweep matches (§4):
  - `python -m voxpop_engine`: the engine, in `control`;
  - `python -m voxpop_engine.gpu_worker`: a GPU host (TTS, enhancement, Lab), run by its own
    environment's Python;
  - `python -m voxpop_engine.nq_worker`: the NQ worker, in `nq`.
- Modules are lowercase `snake_case`, one concern each. A module's logger is
  `logging.getLogger(__name__)`.
- Where a registry key becomes a module or Python name, `-` becomes `_` (`chatterbox-v3` →
  `chatterbox_v3`).
- Modules that host processes import (worker-side modules) import only the standard library, numpy
  and soundfile at module level; §8 lists them.
- Repo scripts: shell and PowerShell names are kebab-case (`run-engine.sh`, `setup-engine.sh`,
  `install.ps1`); Python scripts are snake_case (`download_models.py`, `make_icon.py`,
  `tools/gpu_residency_probe.py`).

#### 1.1.3 Name grammar

| Kind | Grammar | Examples |
|---|---|---|
| Registry key: environment, host, engine, model, weights entry, delivery profile, preset | kebab-case `^[a-z][a-z0-9]*(-[a-z0-9]+)*$`, at most 40 characters | `chatterbox-v3`, `faster-whisper-large-v3` |
| JSON field, settings key, `ParamSpec` key, query parameter | snake_case `^[a-z][a-z0-9]*(_[a-z0-9]+)*$` | `model_rev`, `vram_peak_mb` |
| Enum value, error code | snake_case, as above | `not_run`, `port_in_use` |
| SSE event type; worker command and event name | dotted snake_case `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$` | `segments.delta`, `tts.generate` |
| HTTP path | lowercase; kebab-case for several words; plural collections | `/api/v1/takes/{id}/copy-file` |
| Environment variable | `^VOXPOP_[A-Z0-9_]+$` | `VOXPOP_MODELS` |
| CLI option | `--kebab-case` | `--dev-no-auth` |
| Database | tables plural snake_case; columns snake_case; `_id` for a reference, `_at` for an instant, `_json` for JSON text | `segments.circled_take_id` |

- **Spelling.** Names and text VoxPop defines use British spelling (`licence`, `colour`,
  `behaviour`, `normalise`, `analyse`, `centre`, `favourite`). A name defined by a library, file
  format or protocol keeps its own (`color` in CSS, `normalize` in Unicode APIs). *Decided here:*
  LyreBird already does this (`licence`, `close_behaviour`), and one spelling avoids two names for
  one field.
- **Language tags** are BCP 47 (`en-GB`).

#### 1.1.4 Canonical keys

Environments and hosts (PLAN §5.1, §15). A local engine's key is its host's key.

| Key | What | First built |
|---|---|---|
| `control` | the engine's torch-free environment | M0 |
| `chatterbox` | the parity host: Chatterbox as in Serially (§15) | M0 |
| `nq` | the NQ worker (§16) | M0 |
| `chatterbox-v3` | Chatterbox Multilingual V3 | M0 window 2 spike (§17); M4 |
| `qwen3tts` | Qwen3-TTS 1.7B | M0 window 2; M4 |
| `voxcpm2` | VoxCPM2 | M0 window 2; M4 |
| `zonos3` | the ZONOS3 server's supervisor | M0 window 2; M4 |
| `enhance` | clean-up and enhancement | M3 |
| `lab` | Lab scorers | M4–M5 |
| `tools` | setup tooling (`setup/download_models.py`) | in use since 2026-12-08 |

- Cloud engines (M4b): `elevenlabs`, `google-tts` (Chirp 3 HD and the legacy families) and
  `gemini-tts`. *Decided here:* one key per row of PLAN §7's engine table.
- *Decided here:* the parity environment is `chatterbox`, as PLAN §5.1 and §15 name it, not the
  review's `chatterbox-parity`.

Model keys in M0. A model that uses exactly one `setup/models.lock.json` entry takes that entry's
`name` as its key. *Decided here:* fixed now, so §8, §9, §15 and §16 name the same models.

| Model key | Engine | Weights (lock entry, revision) | Use |
|---|---|---|---|
| `chatterbox-en` | `chatterbox` | `chatterbox` @ `5bb1f6ee`: English `t3_cfg` | parity narration |
| `chatterbox-mtl-v2` | `chatterbox` | `chatterbox` @ `5bb1f6ee`: `t3_mtl23ls_v2` | experimental and Lab-only; never narrates (PLAN §19.15) |
| `faster-whisper-large-v3` | `nq` | the entry of that name @ `edaa852e` | the NQ judge |
| `faster-whisper-large-v3-turbo` | `nq` | the entry of that name @ `0a363e91` | a candidate, measured in M0 (§16) |

#### 1.1.5 Studio words and code names

(PLAN §4.1) The UI uses the studio's words; code, the API, the database and logs use the code
names. Where a studio word exists, the UI never shows the code name.

| People see | Code name |
|---|---|
| line | segment |
| Perform (an AI voice speaks) | render |
| Record (you speak) | record, recording |
| take | take: every attempt, rendered or recorded |
| circle, the circled take | `circled_take_id`: the chosen take |
| pickup | a take with source `recording` that patches a segment |
| book, script, show | project, told apart by its `kind` |
| episode | a chapter of a show (PLAN §12.1) |
| narrator, character | role (§1.2.2) |
| NQ's Pass, Listen, Retry | `pass`, `listen`, `retry`; plus `not_run`, which is never shown as Pass |
| Review | `review`: the rail step only, never an NQ verdict |
| Script, Cast, Perform, Review, Deliver, Mix | `script`, `cast`, `perform`, `review`, `deliver`, `mix` |

### 1.2 Identifiers

#### 1.2.1 Record ids

- **Syntax:** `<prefix>_<16 lowercase hex digits>`, matching `^[a-z]_[0-9a-f]{16}$`, for example
  `t_3f9a0c2b7d14e865`. The one-letter prefix names the entity type (§1.2.2). (LyreBird
  `db.py:91-102`) *Decided here:* 16 hex digits for every type, not LyreBird's 10 or 12. A
  book-scale studio makes 10⁵–10⁶ takes; at 10⁶, 48-bit random ids have about a 0.2% chance of a
  collision, and 64 bits make it negligible. One length also keeps one pattern.
- **Random ids** take 64 bits from `secrets.token_hex(8)`. Only the engine mints them, before the
  row exists when a file is named after the record (LyreBird `db.new_id`). An insert that hits an
  existing id is retried with a new one.
- **Derived ids** are content-addressed: the prefix plus the first 16 hex digits of the SHA-256 of
  the entity's canonical JSON (§1.4.3). The entity's section lists its defining fields. The row
  keeps the full canonical JSON, and a different definition arriving under an existing id is an
  error (`id_collision`), never a merge. *Decided here:* identical definitions then share one row,
  which is what "recipes stored once" (PLAN §5.2) and "a new judge marks earlier results as not
  comparable" (PLAN §10) need.
- Clients (the UI, the launcher, a future outside client) treat ids as opaque strings and never
  mint them. Workers never mint record ids.
- A path parameter that is malformed, or whose prefix doesn't match its route, answers 404
  `not_found`.
- **Short id:** the first 6 hex digits (`t_3f9a0c…` → `3f9a0c`). It appears only in names people
  read, next to a slug (§1.8.8), and nothing is ever looked up by it (LyreBird `library._id6`).
- **Outside ids** (ElevenLabs voice and request ids, Google voice names, Anthropic message and batch
  ids, Hugging Face revisions) are stored verbatim in fields named for them, such as
  `provider_voice_id`, and never take a VoxPop prefix.

#### 1.2.2 Prefix table

Every entity the plan names has a letter or appears in the second table. A letter is never reused
or reassigned; a new entity takes a free letter through a SPEC change. *Decided here:* a letter
follows the entity's name where it is free (`p`roject, `t`ake, `v`oice), later entities take the
rest, and two letters stay free for growth.

| Prefix | Entity | Id | Plan | Built |
|---|---|---|---|---|
| `a` | asset: a stored file that isn't a take, render or export (reference clip, raw recording, room tone, cover, consent document, derived engine reference, ZONOS3 embedding, imported manuscript file) | random | §8, §9.1, §11 | schema in M0; used M1+ |
| `b` | block: a manuscript unit within a chapter (heading, paragraph, scene break, footnote) | random | §5.2 | schema in M0; M1 |
| `c` | chapter, including credits chapters and podcast episodes | random | §5.2, §9.1, §12.1 | M0 |
| `d` | delivery: one package build for one delivery profile | random | §9.9 | M2 |
| `e` | edit: a performance-layer entry on a line or span (respelling, direction note, adaptation) | random | §9.2 | M1 |
| `f` | flag: a Review flag (from NQ, a chapter-proof difference, or a mark made with X) | random | §9.7 | M1 |
| `g` | free | | | |
| `h` | free | | | |
| `i` | incident: one device incident | random | §6 Rule 5 | M0 |
| `j` | judge: one NQ judge configuration (model and revision, compute type, build, device) | derived | §10 | M0 |
| `k` | role: a castable part (narrator, section narrator or character) | random | §9.3 | M1 (narrator); M6 |
| `l` | lexicon entry: global, per book, or a per-engine override | random | §9.2 | M1 |
| `m` | manuscript revision | random | §9.1 | M1 |
| `n` | NQ check: one judge's verdict on one take, or one chapter proof of a master | random | §9.6, §9.8, §10 | M0 |
| `o` | listening copy: a blind clip served under an opaque id | random | §13.3 | M4 |
| `p` | project: a book, script or show | random | §5.2 | M0 |
| `q` | recipe: a resolved set of settings shared by many takes | derived | §5.2 | M0, if §12 stores recipes as rows |
| `r` | render: an assembled chapter master, or other assembly, with its segment manifest | random | §5.3, §9.8 | M1 |
| `s` | segment (a line) | random | §4.1, §9.4 | M0 |
| `t` | take: one rendered or recorded attempt at a segment, pickups included | random | §4.1, §10 | M0 |
| `u` | Lab run: a shoot-out, screen, benchmark, pilot, canary or probe run, with its manifest | random | §13.1 | M4 |
| `v` | voice | random | §8 | schema in M0; M1 |
| `w` | work item: one unit of queued work (generate, check, master, encode, mirror, …) | random | §5.2, §9.5 | M0 |
| `x` | export: one encoded deliverable file (chapter MP3, M4B, retail sample, sync file) | random | §9.9 | M1 (chapter files); M2 |
| `y` | Lab system: a model, revision, precision, inference stack and settings, as ranked | derived | §13.7 | M4 |
| `z` | recording session: one sitting at the microphone, with its room tone and setup | random | §11 | M3 |

Entities without an id of their own:

| Entity (PLAN section) | Keyed by |
|---|---|
| suggestion in the Suggestions inbox (§9.2) | the edit or lexicon entry it proposes, in state `suggested`. *Decided here:* accepting a suggestion then changes its state instead of copying it. |
| rights record; per-engine voice record (§8) | the voice id; the voice id plus the engine key |
| title record; narration record; production lock (§9.1, §9.5, §9.10) | the project id; break-lock notes by row id |
| listen log, waiver, approval (§9.7) | the chapter or render id, plus a row id |
| region edits of a recording (§11) | the take or asset id, plus a position |
| recording setup and its clean-up chain (§11) | fields of the recording session; the chain per project and setup |
| processing pass, post setting, effect (§11, §12) | the take's or asset's provenance (§13), or the voice's or role's settings |
| lexicon snapshot; normaliser and splitter versions (§9.2, §13.7) | a SHA-256 or a version string (§1.2.3) |
| suite, suite item, holdout, canary set (§13.4, §13.7) | `<suite key>/<item key>@<revision>` strings from the versioned suite files |
| candidate, listening session, trial, scorecard, report, listening pack (§13) | the Lab run id, plus a position or row id |
| LLM call; spend entry (§14; PLAN §2 rule 7) | append-only ledgers with integer row ids |
| budget | its scope: a project id, or the studio month |
| engine, host, environment, model, weights entry, delivery profile, store wording, preset | registry keys (§1.1.3) |
| cue, mix lane, line list (§12; M7) | the project or chapter id, plus a position |
| incident evidence, backups, logs | files (§1.8) |

#### 1.2.3 Other identifiers

- **Worker request ids** (`req_id`, §8): ASCII, at most 64 characters from `[a-z0-9_.:-]`, unique
  for the life of a host process. A work item's dispatch uses `<work item id>:<n>`, where n counts
  that item's dispatches from 1; §8 defines the rest. *Decided here:* this is the reuse note's "work
  item + attempt", so a late result can be matched to the exact dispatch it answers.
- **Secrets and tokens** (the launcher secret, nonces, session cookies, the per-launch health token,
  a future client token): at least 128 random bits, base64url. They are never record ids and never
  logged (§5).
- **Hashes** are SHA-256, lowercase hex, 64 characters, in fields ending `_sha256`
  (`env_lock_sha256`, `audio_sha256`). Upstream revisions are stored as their source gives them, in
  fields ending `_rev`: a Hugging Face or git commit is 40 hex digits. *Decided here:* the review's
  `env_lock_sha` is `env_lock_sha256`, so every hash field names its algorithm.

### 1.3 Time

- **Instants** are UTC ISO-8601 with milliseconds and `Z`, at a fixed width of 24 characters:
  `2026-12-08T18:15:00.000Z`. Fields holding one end in `_at` (LyreBird `db.iso_utc`). An input with
  an explicit offset is accepted and converted to UTC; one without a time zone is refused
  (`bad_request`).
- **Dates** are `YYYY-MM-DD`, for example a store policy's source date.
- **Names that carry a time** use UTC: `YYYYMMDD` for a day and `YYYYMMDD-HHMMSSZ` for a moment
  (`20261208-181500Z`). A daily job runs once per UTC day.
- *Decided here:* nothing depends on WSL's time-zone setting, which needn't match Windows, so
  records from Linux, Windows and the GPU line up in an incident note.
- **Display.** The UI shows local time, which is the browser's and so Windows'. Logs show UTC.
- **Elapsed time and timeouts** use a monotonic clock (`time.monotonic()` in Python, `Stopwatch` in
  C#). Wall-clock time is only recorded.
- **Durations and positions in audio** are seconds (§1.4.1).

### 1.4 Units, numbers and JSON

#### 1.4.1 Units

| Quantity | Unit | Type | Field suffix | Definition |
|---|---|---|---|---|
| Duration, position in audio, latency | second | float | `_s`; LyreBird's `duration` keeps its name | |
| Fades and pauses where the source uses ms | millisecond | int | `_ms` | |
| Position in samples | frame | int | `_frame` | a 0-based frame index |
| Sample rate | Hz | int | `sample_rate`, `_hz` | |
| Frequency (filter corner, F0) | Hz | float | `_hz` | |
| Pitch offset | semitone | float | `_st` | |
| Sample peak, RMS level, noise floor | dBFS | float | `_dbfs` | 20·log10 of the absolute sample value or of the RMS, with full scale = 1.0 and no +3.01 dB sine correction, as ACX Check and ffmpeg `astats` measure |
| Gain, level difference | dB | float | `_db` | |
| Integrated loudness | LUFS | float | `_lufs` | ITU-R BS.1770-4 / EBU R128, as ffmpeg's `ebur128` and `loudnorm` measure |
| Loudness difference, loudness range | LU | float | `_lu` | |
| True peak | dBTP | float | `_dbtp` | BS.1770, 4× oversampled |
| Memory (VRAM, RAM) | MiB (2²⁰ bytes) | int | `_mb` | as `nvidia-smi` reports; the UI shows GB as MiB ÷ 1024, to one decimal place |
| File and disk size | byte | int | `_bytes` | |
| Real-time factor | processing time ÷ audio duration | float | `rtf` | below 1 is faster than real time |
| Text length | Unicode code point, after NFC | int | `_chars` | a provider limit set in bytes is counted in UTF-8 bytes (`_bytes`) |
| Position in text | Unicode code point | int | `_char` | 0-based offsets into the NFC text of a named revision; a span is [start, end) |
| Word index | word | int | `_word` | 0-based |
| Speaking rate | word per minute | float | `_wpm` | |
| Fraction, probability, WER, CER | 0–1 (WER may exceed 1) | float | `_frac`, or the metric's name | percentages appear only in UI text |
| Speed change | ratio, 1.0 = unchanged | float | `_ratio` | |
| Speaker similarity | cosine, −1 to 1 | float | `_sim` | |
| Money (M2+) | US dollar, in millionths | int | `_usd_micro` | the UI shows dollars and cents, or four decimal places below a cent |
| GPU temperature, power, clock | °C, W, MHz | float | `_c`, `_w`, `_mhz` | |

*Decided here:* RMS without the sine correction matches the ACX targets VoxPop checks (PLAN
§9.8), and money in integer millionths keeps budgets exact (PLAN §2 rule 7).

#### 1.4.2 JSON

- UTF-8. Field names follow §1.1.3. Ids are strings, instants are §1.3 strings, and booleans are
  `true` and `false`, never 0 and 1.
- No NaN or Infinity anywhere (`allow_nan=False`). A value that couldn't be computed is `null`,
  and its check carries the state `not_measurable` with a reason (§1.5.4).
- A response carries every documented field, `null` when empty, and clients ignore fields they
  don't know. A request body with an unknown field is refused (`bad_request`; LyreBird `app.py`
  `_Body`, `extra="forbid"`).
- A collection is wrapped in an object (`{"takes": [...], "total": 123}`), never sent as a bare
  top-level array (LyreBird SPEC §10).

#### 1.4.3 Canonical JSON

Used for derived ids (§1.2.1) and content hashes: UTF-8; keys sorted; separators `,` and `:` with
no whitespace; every string NFC-normalised and not ASCII-escaped; floats in shortest round-trip
form; no NaN or Infinity. In Python: NFC-normalise every string, then
`json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)`.

### 1.5 Errors

#### 1.5.1 HTTP error body

```json
{"error": "not_found", "message": "There's no take t_3f9a0c2b7d14e865.", "details": {}}
```

- `error`: a code from §1.5.2 or from the owning section's list. Codes are stable within an API
  major version.
- `message`: plain British English, at most 1,000 characters. It says what failed and, where it
  can, what to do next. It is redacted (§5): never a key, token, URL query string, stack trace or
  raw exception text.
- `details`: an optional object, documented per code (for example
  `{"field": "text", "limit_chars": 350}`).
- Every error response carries `Cache-Control: no-store` (LyreBird `app.py` `error_response`).
- *Decided here:* this keeps LyreBird's `error`/`message` shape, which the copied UI client and tests
  already parse, and adds the optional `details`.

#### 1.5.2 Generic codes

| HTTP | `error` | When |
|---|---|---|
| 400 | `bad_request` | an invalid body, parameter or value |
| 401 | `unauthorized` | no valid session cookie or launcher header |
| 403 | `forbidden` | the `Host` or `Origin` isn't allowed |
| 404 | `not_found` | no such record or route, or a malformed id |
| 404 | `file_missing` | the record exists but its file doesn't |
| 405 | `method_not_allowed` | |
| 409 | `conflict` | valid, but not allowed in the record's current state |
| 413 | `too_large` | an upload or body over its limit |
| 416 | `range_not_satisfiable` | a bad audio `Range` request |
| 500 | `internal` | an unexpected error; the engine log holds the traceback |
| 503 | `unavailable` | the engine is starting or shutting down |

These are LyreBird's (`app.py` `_STATUS_CODES` and handlers) plus `unavailable`. Each section's own
codes name exactly one HTTP status.

#### 1.5.3 Other channels

Every error on every channel carries a snake_case `code` and a human-readable `message`, redacted
in the same way: `VP_ERROR {"code": …, "message": …}` on the engine's stdout (§4), the worker's
`error` event (§8), and SSE notices (§7). (LyreBird SPEC §4, §7)

#### 1.5.4 Check results

Every check (NQ, chapter proof, mastering targets, pre-delivery QA, health checks, environment
self-checks, probes) records an explicit state.

- The common states are `pass`, `fail`, `not_run` (it didn't run; the reason is recorded) and
  `not_measurable` (it ran, but a value couldn't be computed; the reason is recorded).
- A section may add states of its own, such as NQ's `listen` and `retry`.
- `not_run` and `not_measurable` are never shown or counted as passed, and a missing result reads as
  `not_run` (PLAN §2 rule 2).

### 1.6 Versions

- **App.** `config.VERSION` is SemVer `0.<milestone>.<patch>`: M0's builds are `0.0.x`, M1's
  `0.1.x`, and so on; 1.0.0 is the owner's call. It appears in `VP_READY`, `/api/health`, logs and
  sidecars. *Decided here:* the version then says which milestone a build belongs to.
- **Engine API** (§6). Its version is `<major>.<minor>`, starting at `1.0`.
  - Every route except `GET /api/health` lives under `/api/v1/`, sessions and SSE included.
    `/api/health` is unauthenticated and unversioned, and lists the API versions the engine serves
    (§6 gives its shape).
  - A minor version may only add: routes; optional request fields whose defaults keep the old
    behaviour; response fields; event types; error codes; and values of enums documented as open.
    Anything else is a new major version under `/api/v2/`, served beside v1 until every client has
    moved.
  - Clients ignore unknown fields and event types, and treat an unknown value of an open enum as
    "other". §6 keeps the change log of minor versions.
  - *Decided here:* an outside client such as ChapterStream (PLAN §19.7) needs a stable contract
    it can discover, and a version in the path shows in every request and log line.
- **Worker protocol** (§8). The `ready` event carries an integer `protocol`, which is 1 for v1. The
  engine refuses a host whose `protocol` differs (`protocol_mismatch`) and stops it. Within v1,
  changes only add optional fields, commands and events; a host refuses a command it doesn't know
  (`bad_request`).
- **Lease** (§10). Lease v1; its holder note carries `"v": 1`. Changing the lease contract makes
  lease v2, which is made together with a change to LyreBird's patch and needs the owner's approval
  (§11).
- **Database** (§12). `PRAGMA user_version` holds the schema version; schema v1 is 1. Migrations are
  forward-only and numbered, and each runs in one transaction after a backup (PLAN §5.3). An engine
  refuses a database newer than it knows (`VP_ERROR` code `db`), as LyreBird's `db.py` does.
- **JSON documents** written to disk or passed between processes (manifests, sidecars, fixtures,
  capability manifests, `setup/models.lock.json`) carry an integer `schema` at the top level,
  starting at 1. A reader refuses a `schema` higher than it knows and reads every lower one it
  claims to support. Two exceptions: the lease note uses `v` (§10), and `models/MANIFEST.json`,
  written before this spec, has no field and is read as schema 1. *Decided here:* `schema` is the
  field `setup/models.lock.json` already uses.
- **Upstream pins.** A model revision is a 40-hex commit (`model_rev`); an environment lock is the
  SHA-256 of its lock file (`env_lock_sha256`). Both are recorded on every take (§0 rule 7).

### 1.7 Ports

Every VoxPop listener binds 127.0.0.1, never 0.0.0.0. With `--bind-wsl-ip` the engine also binds its
own port on WSL's eth0 address, for the launcher's relay (LyreBird SPEC §5).

#### 1.7.1 VoxPop's block: 8680–8699

| Port | Use | Bind | Since |
|---|---|---|---|
| 8680 | the engine, started by the launcher | the first free port of 8680–8685, in order from the one requested | M0 |
| 8681–8685 | the engine's fallbacks | | M0 |
| 8686 | `zonos3`: Zyphra's CUDA server | exact | M0 window 2 spike; M4 |
| 8687 | `zonos3`: the ggml-CUDA fallback server | exact | M0 window 2 spike; M4 |
| 8688–8689 | later served engines (vLLM-Omni, SGLang-Omni), one port per server config | exact | later |
| 8690 | the dev engine (`--dev-no-auth`) | exact | M0 |
| 8691–8693 | engines started by pytest's live-engine tests (T0) | exact | M0 |
| 8694 | engines started by the Playwright e2e harness and by the launcher's `--selftest` | exact | M0 |
| 8695 | the UI dev server (Vite, `strictPort`) | exact | M0 |
| 8696 | the UI mock engine (`mock/server.ts`, for the gallery and screenshots) | exact | M0 |
| 8697 | fake served-engine servers in tests | exact | M4 |
| 8698–8699 | unassigned | | |

- The engine refuses a `--port` outside 8680–8685 and 8690–8694 at start-up (`VP_ERROR` code
  `startup`). Only 8680–8685 fall back; dev and test ports bind exactly (PLAN §3; LyreBird
  `__main__.py:163-175` falls back from any port, which VoxPop doesn't). *Decided here:* refusing
  every other port stops a mistyped one landing on a model-server, UI or other app's port.
- Model-server ports 8686–8689 are bound only by servers that a real (non-fake) engine supervises.
  A fake or test engine never binds them.
- Ports are checked at every start. The launcher first checks which are free on Windows' 127.0.0.1
  and passes those candidates (§4). An exact port that is busy fails with `port_in_use`; nothing
  moves silently.
- *Decided here:* PLAN §3 fixed 8680–8694. 8695–8699 are added for the UI tooling, because LyreBird's
  dev UI already uses Vite's default port, 5173. On 2026-12-08 Windows had no listener between 8600
  and 8800; WSL wasn't started for the check, so the start-up checks still apply.

#### 1.7.2 Reserved ports

VoxPop never binds, connects to or probes these.

| Ports | Belong to |
|---|---|
| 3000–3002 | ChapterStream's, Serially's and TrashFire's web front ends |
| 5173 | LyreBird's UI dev server |
| 8000 | ChapterStream's backend |
| 8010–8011 | ChapterStream's Qwen LLM service (vLLM on 8010, SGLang on 8011) |
| 8188 | ComfyUI |
| 8642–8669 | LyreBird: engine 8642–8649, dev 8652, mock 8660, tests 8661–8664, e2e 8666–8668 |
| 8765–8799 | ChapterStream's GPU services: Chatterbox 8766 and its pool from 8772, MusicGen 8781, the AudioGen pool from 8790 |

- From PLAN §3. *Decided here:* 3002, 5173 and 8011 are added from ChapterStream's and LyreBird's
  configuration, read on 2026-12-08.
- VoxPop opens no connection to a local port outside its own block. Listing listening sockets
  (`/proc/net/tcp`, `Get-NetTCPConnection`) is allowed; connecting is not.

### 1.8 Paths

#### 1.8.1 Roots

| Root | Windows | WSL | Override |
|---|---|---|---|
| Repo | `c:\repos\VoxPop` | `/mnt/c/repos/VoxPop`; the engine runs from `engine/` here, as LyreBird's does | — |
| App home | — | `~/.local/share/voxpop` (`/home/david/.local/share/voxpop`), on ext4, never `/mnt/c` | `VOXPOP_HOME`, `--home` |
| Model cache | — | `<app home>/models` | `VOXPOP_MODELS` |
| Lease directory | — | `~/.local/state/gpu-lease/`, shared with LyreBird | `VOXPOP_GPU_LEASE_DIR`, for dev and tests only |
| Library | `C:\Users\david\Music\VoxPop` | `/mnt/c/Users/david/Music/VoxPop` | the first-run checklist (PLAN §4.4), `--library`, `VOXPOP_LIBRARY`; precedence: §4 |
| Launcher data | `%LOCALAPPDATA%\VoxPop` (`C:\Users\david\AppData\Local\VoxPop`) | — | — |
| Desktop shortcut | `<Desktop>\VoxPop.lnk`, from `GetFolderPath('Desktop')`; here `C:\Users\david\OneDrive\Desktop\VoxPop.lnk` | — | — |

- Every path comes from one `config.Paths` object (`default_paths()`). No other module builds a root
  path itself, and tests pass temporary roots (LyreBird SPEC §2).
- The WSL distro is `Ubuntu` and the Linux user is `david`. The lease covers that one distro and
  user (PLAN §6 Rule 1).

#### 1.8.2 App home (WSL)

(PLAN §3, §5.3)

```
~/.local/share/voxpop/                 VOXPOP_HOME
  bin/                                 executables VoxPop installs (M2+: `ant`; M3: DeepFilterNet3)
  cache/                               tool caches (§1.8.3)
  db/voxpop.db                         the database, with its -wal and -shm files
  engine.pid                           the running engine's pid file
  envs/<env>/                          one environment per key of §1.1.4: `control`, `chatterbox` and
                                       `nq` in M0, the four spike environments before GPU window 2
                                       (§17); `tools` exists already
  envs/<env>/src/                      that environment's pinned source checkouts (§14)
  logs/                                engine.log (rotating; host stderr goes into it) and setup logs
  logs/incidents/<incident id>/        one incident note with its evidence (§10)
  models/                              the model cache (§1.8.5)
  python/                              VoxPop's own CPython builds, one per pinned version (3.12.13 by default)
  secrets/                             mode 0700; keys.json, mode 0600, is the only key store (§5)
  tmp/                                 host outputs (float32 WAV) and .part files; swept at start-up (§13)
  work/                                the working set: takes as FLAC, NQ word rows, transcripts (§13)
  work/_quarantine/                    unknown files a reconcile found; never deleted (§13)
```

*Decided here:* PLAN §3 lists `{db,envs,python,models,cache,work,logs,tmp}`. `bin/`, `secrets/`,
`engine.pid`, `envs/<env>/src/`, `logs/incidents/` and `work/_quarantine/` are added so that every
file VoxPop writes has a named home.

#### 1.8.3 Tool caches

Every process VoxPop starts in WSL, setup scripts included, gets these variables, so nothing writes
to `~/.cache` or a tool's default store (PLAN §3).

| Variable | Value |
|---|---|
| `HF_HOME` | `<models>/hf` |
| `HF_HUB_CACHE` | `<models>/hf/hub` |
| `HF_XET_CACHE` | `<models>/hf/xet` |
| `UV_CACHE_DIR` | `<app home>/cache/uv` |
| `UV_PYTHON_INSTALL_DIR` | `<app home>/python` |
| `TORCH_HOME` | `<app home>/cache/<env>/torch` |
| `TRITON_CACHE_DIR` | `<app home>/cache/<env>/triton` |
| `TORCHINDUCTOR_CACHE_DIR` | `<app home>/cache/<env>/inductor` |
| `NUMBA_CACHE_DIR` | `<app home>/cache/<env>/numba` |
| `XDG_CACHE_HOME` | `<app home>/cache/<env>/xdg` |

- `<env>` is the environment the process runs in. Hosts also get `HF_HUB_OFFLINE=1` and
  `TRANSFORMERS_OFFLINE=1`. The rest of a host's environment is §5's allowlist and §14's settings.
- *Decided here:* `HF_HOME` inside the model cache also keeps the owner's Hugging Face token out of
  reach: no token file exists at `<models>/hf/token`.

#### 1.8.4 Lease directory

(PLAN §6 Rule 1)
- `~/.local/state/gpu-lease/` is on ext4, never `/mnt/c`. Whichever app needs it first creates it
  with mode 0700. It holds `nvidia0.lock`, the `flock` target, and the holder note, whose name and
  format §10 defines.
- `nvidia0.lock` is created once and is never deleted, renamed, truncated or replaced, because
  `flock` binds to the file's inode.
- `VOXPOP_GPU_LEASE_DIR` moves the directory for dev and tests only. Fake mode refuses the real
  directory, and a test whose lease resolves to it fails (§9, §10).

#### 1.8.5 Model cache

```
<models>/                                  VOXPOP_MODELS = ~/.local/share/voxpop/models
  MANIFEST.json                            the verification record (setup/download_models.py)
  .download.lock                           flock held while a download runs
  hf/hub/models--<org>--<repo>/
      blobs/<hash>                         file contents
      snapshots/<revision>/<path>          what loaders read
      refs/main                            holds the pinned revision
  hf/xet/                                  Hugging Face's xet chunk cache
  files/<name>/                            weights from outside the Hugging Face hub (M3+; §14)
```

- `setup/models.lock.json` (schema 1) is the source of truth. Each entry pins a `repo` to a 40-hex
  `revision`, with optional `include` and `exclude` patterns and `copy_from` caches. `refs/main`
  holds that revision, so an offline load by repo id resolves to the pin (PLAN §3;
  `setup/download_models.py`).
- A weight file's path is `<models>/hf/hub/models--<org>--<repo>/snapshots/<revision>/<path>`.
  Workers load from there, offline.
- On 2026-12-08 the cache held nine entries, 59.8 GB, all verified (STATUS.md).
- *Decided here:* `files/<name>/` for weights that don't come from the Hugging Face hub, so every
  weight lives in this one cache.

#### 1.8.6 Library (Windows)

(PLAN §3, §5.3)

```
C:\Users\david\Music\VoxPop\              the library root (library:)
  Projects\<slug>_<id6>\                  one folder per project
      takes\                              circled, approved and paid takes, mirrored as FLAC named by take id (M1)
      …                                   masters, deliveries and the rest: §13
  Voices\<slug>_<id6>\                    one folder per voice: clips, references, consent files (M1+)
  Recordings\                             raw microphone recordings (M3)
  Lab\                                    Lab runs, reports and listening packs (M0's GPU-window outputs: §17)
  Exports\                                ad hoc exports
  Backups\                                database backups (§13)
  _quarantine\                            unknown files a reconcile found; never deleted (§13)
```

- The root must be on a local drive (`<letter>:\…`), so WSL reaches it at `/mnt/<letter>/…`
  (LyreBird `AppPaths.ToWslPath`). The engine creates the six folders if they are missing.
- A project or voice folder's name is fixed when the record is created and never changes. A later
  change of title doesn't move files. *Decided here:* `<slug>_<id6>`, as LyreBird's batch export
  folders are named, is readable and unique, and fixing it keeps every stored `library:` path valid.

#### 1.8.7 %LOCALAPPDATA%\VoxPop

(PLAN §3; LyreBird SPEC §2, §18)

```
C:\Users\david\AppData\Local\VoxPop\
  logs\launcher-<YYYYMMDD>.log            the launcher's log (14 days kept)
  logs\engine-<YYYYMMDD>.log              the engine's stdout and stderr, as the launcher saw them
  chrome-profile\                         Chrome's --user-data-dir for the app window (Chrome, never Edge)
```

The launcher itself is `c:\repos\VoxPop\launcher\VoxPop.exe`, and finds `engine\run-engine.sh` in
the repo above it (LyreBird `AppPaths.Resolve`).

#### 1.8.8 Stored paths and file names

- **Stored paths.** The database stores a file's path as `<root>:<relative path>`, where the root
  is `work:` (`<app home>/work`) or `library:` (the library root). For example:
  `library:Projects/the-long-quiet_3f9a0c/takes/t_3f9a0c2b7d14e865.flac`. A relative path uses `/`,
  has no empty, `.` or `..` segment, and is NFC. No absolute path is ever stored, so moving the
  library changes only its root.
- **From clients.** The API accepts no file path from a client except the library-root setting;
  files are served by id (LyreBird SPEC §5). A Windows path shown to people is in a field ending
  `_win` (LyreBird's `master_path_win`), made with `config.wsl_to_win`.
- **Names in the library.** A slug is `[a-z0-9-]`, at most 40 characters and never empty
  (`untitled`) (LyreBird `library.slugify`). Every name is legal on Windows: none of
  `< > : " / \ | ? *`, no control character, no trailing dot or space, and no reserved device name
  such as `CON` or `NUL`. A library-relative path is at most 200 characters, so the full Windows
  path stays under 260.
- **Atomic writes.** A file is written to `<name>.<8 hex>.part` in its destination folder, flushed
  and fsynced, then renamed into place. A library file is never overwritten; a clash becomes `-2`,
  `-3`, … (LyreBird `library._place`, `unique_path`). §13 sweeps old `.part` files. *Decided here:*
  the random part, which LyreBird's export code already uses (its library writes plain
  `<name>.part`), keeps two writers of one name apart.
- **Text files** are UTF-8. Repo line endings follow `.gitattributes`: LF for `.sh` and `.py`; CRLF
  for `.ps1`, `.cs`, `.bat` and `.cmd`.
- **Log lines** are UTF-8 text, `<instant> <LEVEL> <logger>: <message>`, with the instant in UTC
  (§1.3), and every handler passes the redaction filter (§5).

#### 1.8.9 Dev and test roots

- Tests and the dev engine never use the real app home, library, lease directory or model cache.
- Each run makes a fresh root, `/tmp/vp-<purpose>-<random>/`, on a Linux filesystem in WSL, with
  `home/`, `library/`, `lease/` and `models/` inside. It passes them with `--home`, `--library`,
  `VOXPOP_GPU_LEASE_DIR` and `VOXPOP_MODELS`.
- A T0 test asserts that every resolved path differs from the real one (PLAN §6 Rule 1; §9).

#### 1.8.10 Paths outside VoxPop's places

VoxPop reads or runs these, and writes to none of them.

| Path | Why | When |
|---|---|---|
| `~/orpheus-tts-setup/chatterbox-env/` | ChapterStream's Chatterbox environment, copied to clone the parity environment (§14, §15) | setup, once |
| `~/.cache/huggingface/hub/`, `%USERPROFILE%\.cache\huggingface\hub\` | sources the model download copied from | done, 2026-12-08 |
| `~/.config/anthropic/` | Claude's `ant auth login` profile, which the owner creates (§5) | M2+ |
| `<Music>\LyreBird\Exports\` | beds, effects and stings to import (PLAN §12) | M7 |
| `/proc`, `/proc/locks`, `/dev/kmsg` | process scan, lease holder, kernel log (§10) | M0 |
| `/usr/lib/wsl/lib/nvidia-smi`; Windows `nvidia-smi.exe` and event logs, through interop | device-wide memory, the foreign-GPU guard, incident evidence (§10) | M0 |
| `~/.local/bin/uv`, `ffmpeg`, `wsl.exe`, `chrome.exe`, `powershell.exe` | tools run, never changed; uv runs with §1.8.3's variables | M0 |

## 2. Repository layout and ownership

VoxPop lives in one repository, `c:\repos\VoxPop` (§1.8.1). It starts as a renamed copy of
LyreBird's skeleton at `c:\repos\MusicPrompter@b9f631f` (PLAN §5.2), beside the model-download
tooling already in `setup/`. This section fixes where each part lives, where it comes from and who
may change it. §19 maps the engine, launcher and UI modules one by one.

### 2.1 The tree

Origin: **E** in the repo before M0 (2026-12-08) · **K** copied from LyreBird, renamed only ·
**A** copied from LyreBird and changed · **R** new, in place of a LyreBird file · **N** new ·
**G** generated, never edited by hand.

```
c:\repos\VoxPop\                         origin  contents (governing section)
├─ .gitattributes                        E       line endings (§1.8.8)
├─ .gitignore                            A       §2.4
├─ README.md                             A       what VoxPop is, install, start
├─ LICENSE                               N       §2.5
├─ THIRD_PARTY_NOTICES.md                G       §2.5 (tools/make_notices.py)
├─ docs/
│  ├─ PLAN.md  SPEC.md  STATUS.md        E/N     plan, this spec, status and resume notes
│  ├─ research/                          E       dated, point-in-time notes
│  └─ engines/<engine key>.md            N       M1+: one per engine (PLAN §16)
├─ setup/
│  ├─ install.ps1                        A       §4.13
│  ├─ make_icon.py                       A       §18.5.2 (run by §4.13's scripts)
│  ├─ setup-engine.sh                    R       builds one environment from its lock (§14)
│  ├─ envs/<env key>/                    N       one environment's lock inputs and lock (§14)
│  ├─ models.lock.json                   E       weight pins (§1.8.5, §14)
│  ├─ download_models.py                 E       §14
│  ├─ download-models.sh                 E       §14
│  ├─ download-models.ps1                E       §14: keeps the PC awake during the download
│  └─ tools.in, tools.lock.txt           E       the `tools` environment (§14)
├─ engine/
│  ├─ run-engine.sh                      A       §4.2
│  ├─ py.sh                              K       dev helper: the control Python with engine/ as cwd (§9)
│  ├─ pytest.ini                         K       §9
│  ├─ voxpop_engine/                     A       the package (§1.1.2, §19)
│  └─ tests/                             A       §9
├─ launcher/
│  ├─ VoxPop.cs                          A       §4.8–§4.12
│  └─ build.ps1                          A       §4.13
├─ ui/                                   A       §18; tests/, e2e/, mock/: §9
│  ├─ package.json, package-lock.json    A/G
│  ├─ vite.config.ts, tsconfig*.json, index.html
│  ├─ public/voxpop.svg, voxpop-small.svg G      committed; written by make_icon.py (§18.5.2)
│  └─ src/, tests/, e2e/, mock/
├─ tools/                                N       owner-run scripts: probes (§16, §17), make_notices.py (§2.5);
│                                                M4: gpu_residency_probe.py (PLAN §6 Rule 2)
└─ assets/generated/                     G       untracked: voxpop.ico, voxpop-256.png (§18.5.2)
```

- *Decided here:* each environment's lock lives in `setup/envs/<env key>/`, one folder per key of
  §1.1.4, so a test can check that every environment built so far has one. The `tools`
  environment keeps `setup/tools.in` and `setup/tools.lock.txt`, which the model download has used
  since 2026-12-08. §14 defines the files inside each folder.
- Nothing in `tools/` is imported by the engine. No test runs a `tools/` script that could reach a
  GPU, a real model or a paid API (§0 rule 14).

### 2.2 Copying from LyreBird

1. The source is LyreBird's commit, never its working tree: `git -C c:\repos\MusicPrompter show
   b9f631f:<path>`. This only reads; LyreBird is never written (§0 rule 1).
2. A file is copied only when this table or §19 gives it a VoxPop place. Dropped code stays in
   LyreBird; nothing is copied "for later".
3. Each copied file is renamed by §2.3's checklist in the same change, and the copy-hygiene test
   (§1.1.1) passes before the owner commits it.
4. No VoxPop file names its LyreBird origin, because the hygiene test would fail. Origins are
   recorded only in this section and in §19.
5. Copied text files take VoxPop's line endings (`.gitattributes`).

| LyreBird at `b9f631f` | VoxPop | Action |
|---|---|---|
| `.gitignore` | `.gitignore` | adapt (§2.4) |
| `.gitattributes` | — | not copied: VoxPop's own already exists (it adds `*.flac`) |
| `README.md`, `ui/README.md` | same paths | adapt |
| `docs/PLAN.md`, `docs/SPEC.md` | — | not copied |
| `engine/run-engine.sh` | same | adapt (§4.2) |
| `engine/py.sh`, `engine/pytest.ini` | same | keep, renamed |
| `engine/lock.txt` | — | dropped: one lock per environment (§14) |
| `engine/presets/*.json`, `lists/*.csv` | — | dropped: music and SFX |
| `engine/lyrebird_engine/*.py` | `engine/voxpop_engine/` | module by module (§19) |
| `engine/tests/*.py` | `engine/tests/` | file by file (§9, §19) |
| `launcher/LyreBird.cs` | `launcher/VoxPop.cs` | adapt (§4.8–§4.12; class by class in §19) |
| `launcher/build.ps1` | same | adapt (§4.13) |
| `setup/install.ps1` | same | adapt (§4.13) |
| `setup/make_icon.py` | same | adapt: the PNG and ICO encoders and the atomic write are kept (`make_icon.py:289-363`); the pixel art is replaced (§18.5.2) |
| `setup/setup-env.sh`, `setup/setup-backends.sh` | `setup/setup-engine.sh` | replace; their patterns are kept (§14) |
| `ui/**` | `ui/**` | file by file (§18; §9 for `tests/`, `e2e/`, `mock/`) |

### 2.3 Rename checklist

§1.1.1 gives the identifier map. These are the places in `b9f631f` that a search for `lyrebird`
alone misses; each is renamed when its file is copied.

| Where in LyreBird | Name there | In VoxPop |
|---|---|---|
| `__main__.py:101-104` | handler marker `_mp_stderr` (left from MusicPrompter) | `_vp_stderr` |
| `lifecycle.py:38-45` | `ENGINE_MODULE`, `WORKER_MODULE`, `DEFAULT_HOME`, `_BACKUP_RE` (`lyrebird-(\d{8})\.db`) | `voxpop_engine`; the two child modules of §4.4; `~/.local/share/voxpop`; `voxpop-(\d{8})\.db` (§13) |
| `config.py:15-21` | `APP_NAME`, `DEFAULT_PORT = 8642`, `PORT_FALLBACKS` | `VoxPop`, 8680, 8681–8685 (§1.7.1) |
| `gpu_worker.py:82, 97` | `LB_FAKE_SEC_PER_SEC`, `LB_PARENT_PID` | `VOXPOP_FAKE_SEC_PER_SEC`, `VOXPOP_PARENT_PID` |
| `app.py:667, 694` | FastAPI title, `"app": "lyrebird"` | `VoxPop engine`, `"voxpop"` |
| asyncio task and thread names | `lb-http`, `lb-shutdown-request`, `lb-lifeline`, `lb-worker-…`, `lb-maintenance` | `vp-…` |
| `run-engine.sh`, `py.sh` | `LYREBIRD_HOME`, `LB_ERROR`, the `venv/` path, `/mnt/c/repos/LyreBird` in comments | §4.2 |
| `LyreBird.cs` | namespace `LyreBird.Launcher`; assembly attributes; `MutexName`, `OpenEventName`; `X-LB-Launcher`; `LB_READY`/`LB_ERROR`/`LB_EXIT` parsing; `IconResource.Name` `LyreBird.lyrebird.ico`; `"lyrebird".Equals(app)` (`1714-1715`); `DefaultPort = 8642`; "8642-8649" in `DescribeError`; data and library folder names; `/tmp/lb-launcher-selftest-`; every user-facing string | §1.1.1's names; `VoxPop.voxpop.ico`; `"voxpop"`; 8680; "8680–8685"; `%LOCALAPPDATA%\VoxPop`; `/tmp/vp-selftest-` (§4.12) |
| `build.ps1`, `install.ps1` | `$IconResourceName`, exe and icon names, `Get-Process -Name 'LyreBird'`, shortcut name and description, the `LYREBIRD_HOME` probe | §4.13 |
| `ui/` | package name; `LB_ENGINE_URL`; storage keys `lyrebird.*`, `musicprompter.*` (no migration); `lb_session`; Vite port 5173 and preview port 4173; notification tag `lyrebird-batch-…`; `LB_E2E_*`; `pgrep -f 'lyrebird_engine'` in `e2e/wsl-procs.sh` | §1.1.1's names; Vite on 8695 (§1.7.1); `vite preview` dropped, since the engine serves `ui/dist`; `VOXPOP_E2E_*` |

### 2.4 Ownership

| What | Who changes it | Rule |
|---|---|---|
| Source, scripts, docs | developers and agents | Only the owner commits (STATUS.md session rules). A change to a contract edits this spec in the same change (PLAN §15). |
| `setup/models.lock.json`, the lock inputs in `setup/envs/*/` | by hand, deliberately | Each revision change is recorded in STATUS.md (§14). |
| Locks in `setup/envs/*/`, `ui/package-lock.json` | `uv pip compile`, npm | Generated, never edited by hand (§14). |
| `THIRD_PARTY_NOTICES.md` | `tools/make_notices.py` | Generated (§2.5). |
| `ui/dist/`, `launcher/VoxPop.exe`, `assets/generated/` | `install.ps1`, `build.ps1` | Untracked build outputs. |
| `ui/public/voxpop.svg`, `ui/public/voxpop-small.svg` | `make_icon.py` | Generated and committed; `make_icon.py --check` keeps them current (§18.5.2). |
| The repo at run time | nobody | The engine and its children never write into the repo. Every Python process VoxPop starts runs with `PYTHONDONTWRITEBYTECODE=1`, and `engine/` and `ui/dist/` are only read. |

`.gitignore` holds LyreBird's entries, renamed: `ui/node_modules/`, `ui/dist/`, `ui/test-results/`,
`launcher/*.exe`, `launcher/*.pdb`, `assets/generated/`, `__pycache__/`, `*.pyc`,
`.pytest_cache/`, `*.db`, `*.db-wal`, `*.db-shm`, `*.log`, `.env`, `.claude/`.

### 2.5 Licences and notices

- **VoxPop's own code is private.** `LICENSE` reads: "Copyright (c) 2026 the owner. All rights
  reserved. VoxPop is private and not licensed for use, copying or distribution." `ui/package.json`
  keeps `"private": true` and `"license": "UNLICENSED"`, as LyreBird's does. *Decided here:* a
  plain all-rights-reserved notice, because VoxPop runs on this machine only (PLAN §3).
- **`THIRD_PARTY_NOTICES.md`** lists every third-party component VoxPop ships or runs. It is
  generated by `tools/make_notices.py` (standard library only) from:
  - `ui/package-lock.json`: the packages `ui/dist` bundles (runtime `dependencies` and theirs;
    build tools aren't shipped), with each package's declared `license`;
  - each environment VoxPop runs (M0: `control`, `chatterbox`, `nq`; and `tools` for setup): the
    installed distributions' metadata, read in WSL by that environment's Python in isolated mode
    (`-I`) through `importlib.metadata`, without importing the packages themselves;
  - vendored assets, such as the fonts (§18), with their licence files;
  - `setup/models.lock.json`: each weights entry's repo, revision and `licence`.

  Each row gives the component, version, declared licence, source and where it is used. Licence
  texts that a licence requires to be reproduced are appended from the packages' own files.
- The notices file's header records the SHA-256 of every input it read: `ui/package-lock.json`,
  each environment's lock or manifest (§14) and `setup/models.lock.json`. A T0 test fails when any
  input's current SHA-256 differs; the fix is to regenerate the file and commit it.

### 2.6 Checks

| Rule | Check | Tier (§9) |
|---|---|---|
| No LyreBird or MusicPrompter name outside `docs/` and the listed exceptions | the copy-hygiene test (§1.1.1) | T0 |
| Every environment built so far, except `tools` (§2.1), has `setup/envs/<key>/` | a file test over §1.1.4's keys | T0 |
| The notices are current | the input-hash test (§2.5) | T0 |
| The launcher's version equals `config.VERSION` | a test that reads both files (§4.13) | T0 |
| Nothing writes into the repo at run time | the e2e harness lists untracked files under `engine/` and `ui/` before and after a run; the lists match | e2e |

---

## 3. Processes and runtime layout

(PLAN §5.1, §6) The launcher and the Chrome window run on Windows. Everything else runs in WSL2, in
the distro `Ubuntu` as the Linux user `david` (§1.8.1).

### 3.1 The process tree

`[W]` runs on Windows, `[L]` in WSL.

```
<Desktop>\VoxPop.lnk
└─ [W] VoxPop.exe                       tray launcher; one per Windows session (§4.8)
   ├─ Job Object, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
   │  └─ [W] wsl.exe -d Ubuntu --exec /bin/bash /mnt/c/repos/VoxPop/engine/run-engine.sh …
   │        │   hidden; its stdin is the lifeline (§4.6)
   │        └─ [L] bash run-engine.sh ──exec (same pid)──► engine: python -s -m voxpop_engine …
   │              ├─ [L] GPU host     python -s -m voxpop_engine.gpu_worker …   0 or 1 alive (Tier 1)
   │              ├─ [L] nq worker    python -s -m voxpop_engine.nq_worker …    0 or 1 alive
   │              ├─ [L] CPU helpers  ffmpeg, ffprobe; M3: DeepFilterNet3
   │              ├─ [W] interop      nvidia-smi.exe, powershell.exe, explorer.exe (through WSL interop)
   │              └─ [L] M4: server shim → model server (own process group)
   ├─ [W] nvidia-smi.exe                for the quit receipt only (§4.10)
   └─ [W] chrome.exe --app=…            the window; outside the Job Object (§4.9)
```

### 3.2 The processes

| Process | Started by | Command line | Lives | Normal end |
|---|---|---|---|---|
| Launcher `VoxPop.exe` | the desktop shortcut or the owner | `launcher\VoxPop.exe [options]` (§4.8) | the Windows session, or until Quit | the quit chain (§4.10) |
| `wsl.exe` | the launcher: created suspended, put into the Job Object, then resumed | `wsl.exe -d Ubuntu --exec /bin/bash <repo WSL path>/engine/run-engine.sh <engine options>` (§4.8) | as long as the engine | the engine exits |
| Engine | `run-engine.sh`, by `exec` | `<install home>/envs/control/bin/python -s -m voxpop_engine <options>` (§4.1, §4.2), cwd `<repo>/engine` | the session; one per app home (§4.5 step 8) | the shutdown sequence (§4.6) |
| GPU host | the engine's event-loop thread, when the arbiter admits a load (§10) | `<python> -s -m voxpop_engine.gpu_worker <options (§8)>`, cwd `<repo>/engine`, in a new session (`start_new_session=True`). `<python>` is `<install home>/envs/<env>/bin/python`, or the engine's own interpreter with `--fake` | until an idle unload (10 min, PLAN §6 Rule 3), a Tier 1 switch, an incident or the engine's shutdown | the protocol's `shutdown` and a drain (§8, §10) |
| nq worker | the engine's event-loop thread, when a check is queued | `<python> -s -m voxpop_engine.nq_worker <options (§8, §16)>`; `<python>` is the `nq` environment's, or the engine's with `--fake` | as a GPU host | as a GPU host |
| CPU helper | the engine's CPU lane | `ffmpeg -nostdin …`, `ffprobe …` (§13); M3: DeepFilterNet3 | one job | exits by itself; stopping: §3.3 |
| Interop tool | the engine, through WSL interop | `nvidia-smi.exe`, `powershell.exe -NoProfile -NonInteractive -EncodedCommand …`, `explorer.exe` (LyreBird `interop.py`) | one call, with a timeout | exits by itself; stopping: §3.3 |
| Model server (M4) | the engine, through the server shim (§8) | under `<install home>/envs/<host key>/`, in its own process group, on a port of 8686–8689 | as a GPU host | PLAN §6 Rule 7; §8, §10 |
| Chrome | the launcher, by ShellExecute of `chrome.exe` | §4.9 | until the owner closes it | window-closed detection (§4.9) |

- **Tier 1** (PLAN §6 Rule 2): at most one GPU host process is alive. The nq worker on the CPU,
  with no CUDA device visible (§16), doesn't count.
- **Nothing starts at engine start-up** except the short-lived checks of §4.5. Hosts and the nq
  worker start on demand.
- **Fake mode.** Every host and the nq worker run on the engine's own interpreter, as LyreBird's
  fake worker does (`worker_client.py:329-337`), so T0 tests and the e2e harness need only
  `control`. T1 runs each environment's own interpreter (§9).
- **Spawned from the loop thread.** Hosts and the nq worker are started only from the engine's
  event-loop thread, because `PR_SET_PDEATHSIG` fires when the *thread* that forked the child
  exits (LyreBird `worker_client.py:21-23`). §8 and §10 define the signal (SIGTERM) and the drain.

### 3.3 Who may stop or signal what

"Stop" means asking a process to end: the protocol's `shutdown`, stdin EOF or SIGTERM. "Kill" means
SIGKILL or Windows' `TerminateProcess`. §0 rule 11 governs kills.

| Actor | May | Never |
|---|---|---|
| Launcher | close its Job Object, which ends `wsl.exe` (a Windows process it started), only in the quit chain's last step (§4.10) or at Windows session end (§4.9) | signal, `kill` or `pkill` any Linux process; run `wsl --terminate` or `wsl --shutdown`; touch another app's process |
| Engine | send protocol commands to its hosts and nq worker; send them SIGUSR1 for a stack dump (§10); send SIGTERM to its own children; SIGKILL only where §10 allows it | signal a process that §4.4 doesn't identify as this app home's; kill on a timeout |
| A host | stop its own children (§8, §10) | anything else |
| Tests and the e2e harness | stop processes of their own throwaway home (§9) | touch the real app home's processes |

- *Decided here:* LyreBird's last-resort `kill -KILL` of the engine inside WSL
  (`LyreBird.cs:1525-1559`) is dropped, even in the lease-free form §10.4.7 item 4 allows. §0 rule
  11 permits automatic kills only of lease-free orphans from an earlier run, and the next start's
  sweep (§4.5 step 7) is where those are found and decided.
- **CPU helpers and interop tools.** On their timeout, or on a cancel, the engine sends SIGTERM and
  waits 10 s. A process still running then is *abandoned*: its result is discarded, its work item
  fails with that reason, the process is logged and left to end by itself, and the next start's
  sweep removes it as a lease-free orphan (§10). A periodic sampler doesn't start a new call while
  its previous call is still running; that sample is `not_measurable` (§1.5.4).
  `subprocess.run(…, timeout=…)` is never used for a child, because it SIGKILLs on timeout.
  *Decided here:* this keeps §0 rule 11's "never kills on a timeout" for CPU work too; a stuck
  ffmpeg holds no lease and no GPU memory, so leaving it costs nothing.
- **The launcher's own helpers** (`nvidia-smi.exe` for the receipt, and the `wsl.exe` calls it makes
  for checks and clean-up) are abandoned the same way when they overrun their timeout, never
  killed; LyreBird's `ProcessUtil.KillQuietly` on a timeout is dropped.

### 3.4 Each process's environment

| Process | Environment |
|---|---|
| Engine | exactly `run-engine.sh`'s allowlist (§4.2), then cleared of credential variables at start-up (§5.4.2), plus §1.8.3's cache variables for `control`, which the engine sets in its own environment before it imports any third-party module |
| GPU hosts, the nq worker, model servers | built from nothing by §5.4.5, which must include this section's identity marks: `VOXPOP_OWNER_HOME=<app home>` and `VOXPOP_PARENT_PID=<engine pid>` (§4.4); also `PYTHONDONTWRITEBYTECODE=1` (§2.4) |
| CPU helpers, interop tools | the engine's own environment plus §1.8.3's cache variables (§5.4.5), plus the identity marks |

- *Decided here:* `VOXPOP_OWNER_HOME`, the mark §10.4.8 already gives model servers, marks every
  child the engine starts. It names the app home the child belongs to; `VOXPOP_HOME` keeps its
  meaning, the install location (§3.6).

### 3.5 Threads in the engine

- One asyncio event loop, on the main thread, runs HTTP (uvicorn with its own signal capture off,
  LyreBird `__main__.py:246-253`), SSE, the scheduler, the arbiter and the host clients. A handler
  that checks and then changes state doesn't await in between (LyreBird `app.py:4-7`).
- Blocking work runs in worker threads (`asyncio.to_thread`): multi-row database transactions, file
  I/O, and waits on helpers and interop tools.
- `vp-lifeline` (a daemon thread) blocks on stdin with unbuffered `os.read`, and requests the
  shutdown at EOF (§4.6).
- Lease waits run on threads of their own (§10).
- Thread and task names start with `vp-` (§1.1.1).

### 3.6 Runtime layout

Paths are §1.8's. The engine uses two homes:
- **Install home:** `VOXPOP_HOME`, else `~/.local/share/voxpop`. It holds what setup installs:
  `envs/`, `python/` and `bin/`. `run-engine.sh` finds `control` here.
- **App home:** `--home`, else the install home. It holds the engine's state: `db/`, `logs/`,
  `tmp/`, `work/`, `cache/`, `secrets/`, `engine.pid` and `engine.lock`, and the default model
  cache `models/` (§1.8.5).
- *Decided here:* a throwaway `--home` (dev, tests, the self-test) still runs the installed
  environments, as LyreBird's `install_home` does (`config.py:89-96`; reuse note S3). In production
  both homes are the same folder, so §1.8.2's tree holds as written.

Who writes what at run time:

| Path | Writer | Rule |
|---|---|---|
| `<app home>/engine.lock` | engine | An exclusive `flock` held for the engine's life, so only one engine runs per app home (§4.5 step 8). The file is never deleted. |
| `<app home>/engine.pid` | engine | `<pid>\n`, written through `.part` and rename once the lock is held; removed at exit only if it still names this pid (LyreBird `lifecycle.py:56-83`). |
| `<app home>/logs/engine.log` | engine | Rotating, 5 MiB with 5 backups. The hosts' stderr is forwarded into it. Lines follow §1.8.8. |
| `<app home>/tmp/` | hosts, engine | float32 WAV outputs and `.part` files; swept at start-up (§13) |
| `<app home>/db/` | the engine only | one connection (§12) |
| `<app home>/work/`, the library | engine | §13 |
| The lease directory | engine, hosts | §10 |
| `%LOCALAPPDATA%\VoxPop\logs\launcher-YYYYMMDD.log` | launcher | §4.8 |
| `%LOCALAPPDATA%\VoxPop\logs\engine-YYYYMMDD.log` | launcher | the engine's stdout and stderr as received; they carry no secret or token (§5.3.2) |
| `%LOCALAPPDATA%\VoxPop\chrome-profile\` | Chrome | the window's profile (§4.9) |

### 3.7 When something ends unexpectedly

| What ends | What follows | Result |
|---|---|---|
| The launcher crashes or is killed | Windows closes the Job handle, which ends `wsl.exe`. The engine reads stdin EOF and shuts down (`stdin_eof`, §4.6): it doesn't wait for GPU commands in flight, whose hosts drain by themselves and keep the lease until they exit (§10.4.6), and it finishes any teardown or settle it has started (§10.4.7). | The engine exits by itself. A host stuck in a call stays until it ends or the owner restarts WSL (PLAN §6 Rule 5). |
| `wsl.exe` ends for any other reason | as above; the engine's `VP_*` writes then fail and are only logged | as above |
| The engine dies (SIGKILL, crash) | Each host gets SIGTERM through PDEATHSIG and drains (§8, §10). The lease stays held by the shared open file description until the last host has exited (§10). `wsl.exe` exits, and the launcher shows "VoxPop's engine stopped" with Restart engine (§4.9). | The next start sweeps the orphans (§4.5 step 7) and comes back paused (step 12). |
| A GPU host or the nq worker dies | the engine sees its pipes close and its exit status | incident handling (§10); the nq worker's checks are requeued (§16) |
| Chrome closes | window-closed detection (§4.9) | `close_behaviour` decides |
| Windows sleeps or resumes | the launcher forwards the event (§4.9) | §10: admission stops at a segment boundary; a canary runs after resume |
| Windows logs off or shuts down | the launcher closes stdin, waits 3 s, then closes the Job Object (§4.9) | the one case that may cut a drain short (PLAN §6 Rule 5) |
| The owner restarts WSL | every WSL process ends at once; `wsl.exe` exits | the launcher shows the engine stopped; the next start comes back paused |

### 3.8 Checks

| Rule | Check | Tier (§9) |
|---|---|---|
| The engine's environment is exactly the allowlist | Start the engine through `run-engine.sh` with `ANTHROPIC_API_KEY`, `HF_TOKEN`, `HTTPS_PROXY`, `BASH_ENV` and `FOO` set; `/proc/<pid>/environ` holds none of them, and holds every `VOXPOP_*` that was set. | T0 |
| Children carry the identity marks | A fake host's and a helper's environ have `VOXPOP_OWNER_HOME` and `VOXPOP_PARENT_PID`. | T0 |
| Engine death makes hosts drain | SIGKILL the engine during a slow fake generation; the host gets SIGTERM, finishes its step, releases the lease and exits. | T0 |
| Stdin EOF shuts the engine down | Close a live engine's stdin; `VP_EXIT {"reason":"stdin_eof"}` follows. | T0 |
| Helpers are never SIGKILLed on a timeout | A fake helper that ignores SIGTERM is abandoned and logged, and its job fails with the reason. | T0 |
| At most one GPU host in Tier 1 | the arbiter tests (§10) | T0 |

---

## 4. Engine CLI, start-up and the launcher

Based on LyreBird's `__main__.py`, `lifecycle.py`, `launcher/LyreBird.cs` and `setup/install.ps1`,
changed where PLAN §5, §6 and §18 require (PLAN §5.1, §5.2, §15).

### 4.1 Command line

`python -m voxpop_engine [options]` (run through `run-engine.sh`, §4.2)

| Option | Value | Meaning |
|---|---|---|
| `--port N` | int | 8680–8685: try N, N+1, …, 8685 in that order. 8690–8694: exactly N. Any other value is refused (`startup`). Default 8680. |
| `--ports A,B,…` | list | The launcher's form: exactly these ports in this order; each in 8680–8685, strictly ascending, at least one. Not with `--port`. |
| `--home PATH` | WSL path | The app home (§3.6). Default: the install home. |
| `--library PATH` | `C:\…`, `C:/…` or a WSL path | The library root, above every other source (§4.3). |
| `--default-library PATH` | same | The root used when nothing else names one. The launcher passes `<Music>\VoxPop` (§4.8). |
| `--fake` | flag | Fake hosts and a fake nq worker (§9); every root must be a throwaway one (§4.3). |
| `--dev-no-auth` | flag | Dev mode (§5.3.5). Needs `--fake` and a port of 8690–8694 (below). |
| `--launcher-stdin` | flag | The first stdin line is the launcher secret; stdin EOF requests the shutdown. |
| `--bind-wsl-ip` | flag | Also listen on eth0's IPv4 address, for the launcher's relay. |
| `--version` | flag | Print `voxpop <version>` and a newline to stdout, exit 0, and touch nothing else. |

Combinations refused with `startup` and exit 1:
- `--port` with `--ports`;
- `--dev-no-auth` with a port outside 8690–8694, with `--launcher-stdin`, or with `--bind-wsl-ip`,
  so an unauthenticated API never takes a desktop port or listens beyond 127.0.0.1 (§5.3.5;
  LyreBird `__main__.py:91-93`);
- neither `--dev-no-auth` nor `--launcher-stdin`, because nobody could sign in (§5.3.5);
- `--dev-no-auth` without `--fake`. *Decided here:* an unauthenticated engine never runs a real
  host. §1.8.9 keeps the dev engine off the real lease, and §10.2.1 refuses a private lease in real
  mode, so a real dev engine could never start anyway;
- an unknown option or a bad value (LyreBird's `_ArgumentParser`).

Ports (§1.7):
- The engine tries its candidates in order. A port busy on 127.0.0.1 (`EADDRINUSE` or `EACCES`) is
  skipped with a log line; when all are busy the start fails with `port_in_use`, naming them.
- With `--bind-wsl-ip`, the engine binds eth0's IPv4 address on the same port. A busy port there
  moves to the next candidate. Any other bind error skips eth0 with a warning, and 127.0.0.1 still
  serves (LyreBird `bind_sockets`).
- eth0 is bound only if its address is in 172.16.0.0/12, WSL's NAT range; otherwise the engine logs
  why and reports `ips: []`. *Decided here:* in WSL's mirrored networking mode eth0 can carry the
  PC's LAN address, and VoxPop never listens where another machine could connect.

### 4.2 `run-engine.sh`

The launcher's entry point inside WSL. It does exactly this:

1. `set -euo pipefail`. The file has LF line endings only (`.gitattributes`).
2. The install home is `VOXPOP_HOME`, else `$HOME/.local/share/voxpop`.
3. If `<install home>/envs/control/bin/python` isn't executable, it prints
   `VP_ERROR {"code":"no_env","message":"VoxPop's control environment is missing. In WSL run: bash /mnt/c/repos/VoxPop/setup/setup-engine.sh control"}`
   and exits 3.
4. If the `control` environment's lock stamp doesn't equal its lock's SHA-256 (§14 names both), it
   prints `VP_ERROR {"code":"env_mismatch",…}` with the same command and exits 3.
5. `cd` to its own folder, `<repo>/engine`.
6. `exec env -i <allowlist> <install home>/envs/control/bin/python -s -m voxpop_engine "$@"`.
   `exec` keeps one pid, so signals and stdin EOF reach Python directly, and the pid in `VP_READY`
   is the process the sweep matches. `-s` keeps user site-packages out, so nothing outside the
   lock is imported.

The allowlist, and nothing else:

| Variable | Value |
|---|---|
| `HOME`, `USER`, `LOGNAME` | inherited, when set |
| `PATH` | `<install home>/bin:/usr/local/bin:/usr/bin:/bin` |
| `LANG` | `C.UTF-8` |
| `PYTHONUNBUFFERED`, `PYTHONDONTWRITEBYTECODE` | `1` |
| `WSL_DISTRO_NAME`, `WSL_INTEROP` | inherited, when set; WSL interop needs them |
| every `VOXPOP_*` variable | inherited (§1.1.1: none ever holds a secret) |

- *Decided here:* `env -i` guarantees that no exported key, token, proxy or `BASH_ENV` reaches the
  engine, whatever the shell or the WSL profile holds (PLAN §14: the engine never sees shell
  exports). Interop tools are run by absolute path when they aren't on `PATH` (LyreBird
  `interop.py:27-30`).

### 4.3 Roots

Resolved in this order, highest first. Every root must be absolute after `~` is expanded; a relative
path is refused, because `run-engine.sh` changes the working directory to `engine/`.

| Root | Sources, highest first | Must |
|---|---|---|
| Install home | `VOXPOP_HOME`; `~/.local/share/voxpop` | not lie under `/mnt/` |
| App home | `--home`; the install home | not lie under `/mnt/`: SQLite WAL needs ext4 (§1.8.1) |
| Model cache | `VOXPOP_MODELS`; `<app home>/models` | be an absolute path. It may lie under `/mnt/`, directly or through a link (owner, 2026-12-16: models live in `E:\AI Models`); loads are slower there |
| Lease directory | real mode: `<pw_dir>/.local/state/gpu-lease`, with `<pw_dir>` from the password database; fake mode: `VOXPOP_GPU_LEASE_DIR`, else `<app home>/tmp/fake-gpu-lease/` (§10.2.1) | §10.2.1 and §10.2.2 |
| Library | `--library`; `VOXPOP_LIBRARY`; the stored `library_root` setting (§12; set by the first-run checklist or Settings, PLAN §4.4); `--default-library`; otherwise none | see below |

A broken rule fails the start: `startup` for the first four roots, `library` for the library.

**Real mode** (no `--fake`):
- `VOXPOP_GPU_LEASE_DIR` set at all fails the start (`startup`, §10.2.1): a real engine always
  shares the real lease with LyreBird.
- The library must be on a Windows drive (`/mnt/<letter>/…`, given as `C:\…` or `C:/…`), and not
  under a `OneDrive` folder (LyreBird SPEC §2).
- With no source at all: `library`, "No library folder is set. Start VoxPop from its desktop icon,
  or pass --library."

**Fake mode** (`--fake`, which `--dev-no-auth` requires, §4.1):
- `--home` is required, and must not equal or lie inside `~/.local/share/voxpop`.
- The lease directory must not resolve to the real one (§10.2.1).
- The model cache must not equal or lie inside `~/.local/share/voxpop/models`.
- `--library` is required; the stored setting and `--default-library` are ignored. It must not lie
  under any `/mnt/<letter>/Users/<name>/Music/` folder. *Decided here:* the real library always
  lives in a Music folder, so no fake library may, and requiring an explicit throwaway path needs
  no guess about which folder is real.
- This is the engine's half of fault test 9 (PLAN §15); the lease module refuses the real path on
  its own as well (§10).

**The library at start-up:**
- The engine creates the root and the six folders of §1.8.6 if they're missing (`mkdir -p`); a
  failure is `library`.
- `library_source` in `VP_READY` says which source won: `cli`, `env`, `setting` or `default`.
- A changed `library_root` setting takes effect at the next engine start. The engine never moves
  files; moving the library is §13's (M1+).

### 4.4 Process identity

This decides which processes are VoxPop's own, of app home H (§0 rule 11, §1.1.2). The start-up
sweep (§4.5 step 7), every signal the engine sends, the e2e harness's leftover check (§9) and the
self-test (§4.12) use it. A process matches only if it is owned by the same uid, isn't the scanning
process, and isn't a zombie (`/proc/<pid>/stat` state `Z` or `X`), and:

| Role | `/proc/<pid>/cmdline` runs the module | and |
|---|---|---|
| engine | `voxpop_engine` | its app home resolves to H: its `--home` (last occurrence, `--home X` or `--home=X`), else `VOXPOP_HOME` from its `/proc/<pid>/environ`, else `~/.local/share/voxpop` with `~` taken from that process's `HOME`; a relative value resolves against its `/proc/<pid>/cwd` (LyreBird `lifecycle.py:154-162`) |
| GPU host | `voxpop_engine.gpu_worker` | its environ has `VOXPOP_OWNER_HOME` = H |
| nq worker | `voxpop_engine.nq_worker` | its environ has `VOXPOP_OWNER_HOME` = H |
| model server (M4) | any | its environ has `VOXPOP_OWNER_HOME` = H, and its executable lies under `<install home>/envs/` (§10.4.8) |
| any other child (helpers) | any | its environ has `VOXPOP_OWNER_HOME` = H |

- **Module.** As LyreBird's `python_module` parses it (`lifecycle.py:99-117`): `argv[0]`'s basename
  starts with `python`; interpreter options are skipped, with `-W`, `-X` and
  `--check-hash-based-pycs` taking a value; `-c`, `-` or a script path means no module runs.
- **Paths** are compared after `realpath`.
- **Orphan.** A child-role process whose `VOXPOP_PARENT_PID` names a process that is gone or isn't
  its parent, or that has no `VOXPOP_PARENT_PID` and whose parent is pid 1 (LyreBird
  `lifecycle.py:183-190`).
- **Pid reuse.** Each match is recorded with its start ticks (`/proc/<pid>/stat` field 22). Before
  every signal the engine reads them again, and skips the process if they differ (LyreBird
  `lifecycle.py:229-235`).
- **Never matched:** LyreBird's engine (`-m lyrebird_engine`) and workers
  (`-m lyrebird_engine.gpu_worker`, with `LB_PARENT_PID`), ChapterStream's servers, and every
  process without VoxPop's module or mark. A T0 test runs the matcher over `/proc` fixtures of each
  and expects no match (§9).
- What the sweep then does to each match, and how long it waits, is §10.4.8's. *Decided here:*
  children are matched by `VOXPOP_OWNER_HOME`, not by `TMPDIR` as LyreBird's workers were
  (`lifecycle.py:181`), because §5.4.5 lets §13 move `TMPDIR` to a subfolder.

### 4.5 Start-up sequence

| # | Step | On failure (§4.7) | Owner |
|---|---|---|---|
| 1 | Parse the command line (§4.1). | `startup` | here |
| 2 | Apply §5.4.2's start-up rules: remove credential variables from the environment, core dumps off. Set §1.8.3's variables for `control`. Resolve every root except the library, and apply §4.3's rules. | `startup` | here, §5 |
| 3 | Create the app home's folders if missing: `db/`, `logs/`, `tmp/`, `work/`, `cache/`, and `secrets/` with mode 0700. | `startup` | here, §1.8.2 |
| 4 | Logging: stderr plus `<app home>/logs/engine.log`, with §5's redaction filter on every handler. First line: version, pid, mode (`real`, `fake` or `dev`), app home and install home. | `startup` | here, §5 |
| 5 | With `--launcher-stdin`: read the secret one byte at a time with `os.read`, up to the first `\n` and at most 4,096 bytes; nothing after the newline is consumed (LyreBird `__main__.py:115-137`). Validate it (§5). EOF before the newline fails. | `startup` | here, §5 |
| 6 | Compute the port candidates (§4.1). | `startup` | here |
| 7 | `VP_STARTING sweep`. Find this app home's processes from an earlier run (§4.4) and deal with them as §10.4.8 says (it waits up to 90 s for a stale engine). While it waits, the engine prints a `VP_STARTING sweep` line with a message at least every 30 s. An engine of this home still alive and lease-involved at the end fails the start. | `stale_engine` | §10 |
| 8 | Take `<app home>/engine.lock` with `flock(LOCK_EX \| LOCK_NB)`, opened `O_CLOEXEC` and held until exit. Then write `engine.pid`. | `stale_engine` | here |
| 9 | `VP_STARTING database`. Open the database: WAL, `synchronous=FULL`, `PRAGMA quick_check`, a newer schema refused. | `db` | §12 |
| 10 | Resolve the library and create its folders (§4.3). | `library` | here, §13 |
| 11 | `VP_STARTING migrate`, only when the schema is older: back up, then migrate. | `db` | §12, §13 |
| 12 | `VP_STARTING recover`. Interrupted work goes back to queued with a note; the GPU lane starts paused for §10.9.9's reasons, queued work among them (PLAN §9.5); `tmp/` and stale `.part` files are swept. M1+: reconcile. M2+: paid items in flight wait in "check before re-sending". | `db` | §10, §12, §13 |
| 13 | `VP_STARTING gpu`. §10's start-up checks: the lease directory and lock file (§10.2.2), including whether LyreBird shares the same lock file (§10.8.7, §11); kernel-log readability and the `/dev/kmsg` stream; the rolling record; the version record (§10.10.5). With `--fake`, §9's fakes of each. No host starts and no CUDA context is created. | none: a failed check pauses the GPU lane with its reason (§10.2.2, §10.9.9) and shows in the status chip | §10 |
| 14 | Build the services: the event bus (§7), the scheduler and arbiter (paused if step 12 says so), the host pool and auth (§5). | `startup` | §7, §8, §10 |
| 15 | `VP_STARTING listen`. Bind the sockets (§4.1). | `port_in_use` | here |
| 16 | Serve: uvicorn without signal capture. Handlers: SIGTERM, SIGINT and SIGHUP request the shutdown (`signal`); SIGUSR1 makes `faulthandler` dump every thread's stack to stderr. With `--launcher-stdin`, start `vp-lifeline`. | `startup` | here |
| 17 | Print `VP_READY` once the server is accepting connections (LyreBird `serve`, `server.started`). | — | here |
| 18 | In the background after ready: maintenance, such as the daily backup when it's due. | a notice (§7) | §13 |

- **Failures.** Any failure after step 8 removes the pidfile and releases the lock before
  `VP_ERROR` (LyreBird `__main__.py:368-379`). An unexpected exception is reported as `startup`,
  "The engine failed to start (<exception class>); the engine log has the details", never with the
  exception's text (§1.5.1, §5).
- **Time.** Steps 1–6 and 8–17 take under 5 s with an M0-size database; a T0 test measures this on
  a fixture database. Steps 7 and 11 show their progress in `VP_STARTING` lines.
- **Why this order.** The sweep runs before the database is opened, so a stale engine never shares
  it. The library comes after the database, because its root can be a stored setting. The GPU
  checks run before the engine listens, so the first status already carries their states.
- **No work at start.** *Decided here:* a start never puts work on the GPU by itself, because the
  queue comes back paused (PLAN §9.5) and the foreign-GPU guard first runs when work is admitted
  (§10).

### 4.6 Shutdown sequence

A shutdown is requested by `POST /api/v1/admin/shutdown` (reason `shutdown`), stdin EOF
(`stdin_eof`), SIGTERM, SIGINT or SIGHUP (`signal`), or the HTTP server stopping by itself
(`error`). The first reason wins; a later request is logged, except stdin EOF, which always ends
the waits of step 3 (LyreBird `app.py:563-579`).

1. **Stop admitting.** Every lane pauses (the GPU lane with `quit`, §10.5.6). Queued work stays
   queued and comes back paused (PLAN §9.5). A request that would start work gets 503
   `unavailable` (§1.5.2). Status, SSE and the hung-choice route (§10.4.2; the route is §6's) keep
   working until step 5. The shutdown response carries `drain_s` (§10.4.7).
2. **Finish the current line** (`VP_STOPPING` phase `draining`). The GPU command in flight runs to
   its end, and its take is saved (§10.4.7: quit finishes the current line rather than cancelling
   it). Its deadline is when its lease was acquired plus its timeout (§10.4.1). CPU work in flight
   finishes if it can within 10 s; otherwise its helper is stopped as §3.3 says, and its `.part`
   files are left for the next start's sweep. M2+: a paid request in flight is awaited until its
   response or its HTTP timeout, so its spend is recorded (§5.5).
3. **Hung** (`VP_STOPPING` phase `hung`). A command past its deadline makes its host `hung`
   (§10.4.2): its stacks are dumped, the lease stays held, and nothing is killed. The engine waits
   for the owner's choice: **Keep waiting** adds one timeout period; **Stop it** is §10.4.2's.
   It stops waiting on stdin EOF: the host is left running, never signalled, keeps the lease
   through its own reference, drains when the engine has exited (PDEATHSIG, §10.4.6), and is listed
   in `VP_EXIT`'s `left_running` (§10.4.7). The engine logs a reminder every 60 s while it waits.
4. **Stop the hosts** (`VP_STOPPING` phase `stopping_hosts`). Each other GPU host and the nq worker,
   one at a time, gets the protocol's `shutdown` (§8). The engine holds each host's lease through
   its teardown until `waitpid` returns and VRAM has settled (§10.3.5, §10.9.5). A teardown that
   overruns its timeout makes its host hung, handled as in step 3; a settle that fails marks the GPU
   `wedged` (§10.9.6). The shutdown goes on either way.
5. **Close** (`VP_STOPPING` phase `closing`). End the SSE streams (§7); stop HTTP, giving open
   connections 5 s (LyreBird `HTTP_GRACE_S`); stop background tasks; close the database, which
   checkpoints the WAL (§12); remove the pidfile; release `engine.lock`.
6. Print `VP_EXIT`. Exit 0, or 1 when the reason is `error`.

- **stdin EOF** as the reason, or arriving during step 2 or 3, means the launcher has gone or wants
  the engine out: the engine stops waiting for commands in flight, lists their hosts in
  `left_running`, and still finishes any teardown or settle it has started, at most 125 s more
  (§10.4.7). *Decided here:* the lifeline then shortens the drain without killing anything.
- The launcher may already be gone: a `VP_*` write that fails (`EPIPE`, `EBADF`) is logged once, and
  the shutdown carries on.

### 4.7 Stdout protocol

Machine-readable lines go to stdout, and the launcher parses them. Everything else on stdout or
stderr is log text, which the launcher copies to its engine log (§4.8). `run-engine.sh` may print
`VP_ERROR` before Python starts.

- **Format.** `<TAG> <JSON object>\n`: UTF-8, compact separators, JSON per §1.4.2 (no NaN), at
  most 64 KiB per line. A line that doesn't parse is a protocol error for the launcher.
- **Order.** `VP_STARTING`* then either `VP_ERROR` (the start failed), or `VP_READY`, then
  `VP_STOPPING`*, then `VP_EXIT`. Exactly one of `VP_READY` and `VP_ERROR` per start.
- **Tags.** `VP_STARTING`, `VP_READY`, `VP_ERROR`, `VP_STOPPING`, `VP_EXIT`. *Decided here:*
  `VP_STARTING` and `VP_STOPPING` are added to LyreBird's three, so the splash can show progress
  and the quit chain can wait on deadlines without depending on HTTP. `--version` prints none of
  them.

```
VP_STARTING {"step":"sweep","message":"Waiting for the previous engine (pid 4121) to finish its GPU step.","at":"2026-12-08T18:15:02.114Z"}
VP_READY {"port":8680,"pid":4187,"version":"0.0.1","api":["1.0"],"fake":false,"dev_no_auth":false,"ips":["172.22.1.5"],"home":"/home/david/.local/share/voxpop","models":"/home/david/.local/share/voxpop/models","lease_dir":"/home/david/.local/state/gpu-lease","library":"/mnt/c/Users/david/Music/VoxPop","library_win":"C:\\Users\\david\\Music\\VoxPop","library_source":"setting","health_token":"<43 characters>"}
VP_ERROR {"code":"engine_running","message":"A previous VoxPop engine (pid 4121) is still finishing GPU work in WSL. Try again when it has stopped. If it's stuck, restart WSL yourself."}
VP_STOPPING {"phase":"draining","deadline_at":"2026-12-08T22:41:30.000Z","sections":[{"host":"chatterbox","command":"tts.generate","label":"Chapter 9, line 312","deadline_at":"2026-12-08T22:41:30.000Z"}],"hung":[]}
VP_EXIT {"reason":"shutdown","wedged":false}
```

`VP_STARTING`:

| Field | Type | Meaning |
|---|---|---|
| `step` | enum | `sweep`, `database`, `migrate`, `recover`, `gpu`, `listen` (§4.5) |
| `message` | string or null | at most 200 characters, for the splash |
| `at` | instant | when the line was printed |

`VP_READY`:

| Field | Type | Meaning |
|---|---|---|
| `port` | int | the port bound |
| `pid` | int | the engine's pid inside WSL |
| `version` | string | `config.VERSION` (§1.6) |
| `api` | list of string | the API versions served (§1.6, §6) |
| `fake`, `dev_no_auth` | bool | the modes in force |
| `ips` | list of string | eth0 IPv4 addresses bound; empty without `--bind-wsl-ip`, or when §4.1 skipped eth0 |
| `home`, `models`, `lease_dir`, `library` | string | the resolved roots (§4.3), as WSL paths |
| `library_win` | string or null | the library as a Windows path (`config.wsl_to_win`), or null when it isn't on a Windows drive |
| `library_source` | enum | `cli`, `env`, `setting`, `default` |
| `health_token` | string | New at each start: 32 random bytes, base64url, 43 characters (§1.2.3). `GET /api/health` returns the same value (§6). The engine never logs it, and the launcher masks it in its copy. |

`VP_STOPPING` is printed at each phase change, and whenever its content changes, at most once a
second:

| Field | Type | Meaning |
|---|---|---|
| `phase` | enum | `draining`, `hung`, `stopping_hosts`, `closing` (§4.6) |
| `deadline_at` | instant or null | when the engine expects the current wait to end; null when nothing is awaited |
| `sections` | list | GPU sections in flight: `host` (host key), `command` (§8 command name), `label` (at most 80 characters, for people), `deadline_at` |
| `hung` | list | hung hosts: `host`, `since` (instant), `bound_s` (the expected-time bound that passed) |

`VP_EXIT`: `reason` is `shutdown`, `stdin_eof`, `signal` or `error`; `wedged` is true when the GPU
was left wedged (§10) and a WSL restart is needed.

`VP_ERROR` codes (each also has a redacted `message`, §1.5.1):

| `code` | Printed by | When | Exit |
|---|---|---|---|
| `no_env` | `run-engine.sh` | the `control` environment is missing | 3 |
| `env_mismatch` | `run-engine.sh` | `control` doesn't match its lock (§14) | 3 |
| `startup` | engine | a bad command line or root, a fake-mode root rule, folders that can't be made, a launcher-secret problem, or an unexpected exception | 1 |
| `engine_running` | engine | another engine of this app home is still alive after the sweep (§10 forbids killing it) | 1 |
| `db` | engine | the database can't be opened, fails its integrity check, has a newer schema, or its backup, migration or recovery fails | 1 |
| `library` | engine | no library root, a root §4.3 refuses, or folders that can't be made | 1 |
| `port_in_use` | engine | every candidate port is busy | 1 |

Exit codes: 0 after a requested shutdown; 1 after a failed start or the `error` reason; 3 from
`run-engine.sh`'s environment checks.

### 4.8 The launcher: options, paths and start

`launcher\VoxPop.exe` is a WinForms tray application. It compiles with the .NET Framework 4.8
`csc.exe` as C# 5, with no `$""`, `?.`, `nameof`, expression bodies or `out var`, and no `await`
inside `catch` or `finally` (LyreBird SPEC §18).

`VoxPop.exe [--port N] [--fake] [--no-browser] [--selftest]`

| Option | Meaning |
|---|---|
| `--port N` | The first candidate port, 8680–8685. Default 8680. |
| `--fake` | Fake hosts with a throwaway root `/tmp/vp-launcher-fake-<8 hex>/` holding `home/`, `library/`, `lease/` and `models/` (§1.8.9). The splash shows a FAKE badge and the tooltip says "(fake)". The root is removed after a graceful quit. |
| `--no-browser` | Engine and tray only, no window. |
| `--selftest` | The headless check of §4.12. It implies fake, and uses port 8694 exactly. |

A usage error shows a message box (or prints, with `--selftest`) and exits 2. Other exit codes: 0
after a normal quit, 1 after a start failure the owner cancelled.

**Paths** (LyreBird `AppPaths`, `LyreBird.cs:282-360`):
- The repo is the parent of the exe's folder, and must contain `engine\run-engine.sh`.
- The data folder is `%LOCALAPPDATA%\VoxPop`, with `logs\` and `chrome-profile\` (§1.8.7).
- `wsl.exe` and `nvidia-smi.exe` come from System32, or Sysnative for a 32-bit process.
- The default library is `GetFolderPath(MyMusic)` + `\VoxPop` (here `C:\Users\david\Music\VoxPop`),
  passed as `--default-library` with forward slashes. The launcher never decides the library; the
  engine reports it in `VP_READY` (§4.3).
- Every path must be on a local drive letter, or the launcher stops with a message.

**Single instance.** The mutex is `Local\VoxPop.Launcher`. A second start calls
`AllowSetForegroundWindow(ASFW_ANY)`, sets the event `Local\VoxPop.Launcher.Open` and exits 0; the
first instance then opens or focuses the window. The mutex is released as soon as the engine is
down, before the receipt (LyreBird `SingleInstance`).

**Logs.** `launcher-YYYYMMDD.log` and `engine-YYYYMMDD.log` in `%LOCALAPPDATA%\VoxPop\logs\`, named
by the UTC date the launcher started, appended, and deleted after 14 days. Lines follow §1.8.8, as
`<instant> <LEVEL> <logger>: <message>`, with the loggers `launcher`, `engine.stdout` and
`engine.stderr`. *Decided here:* UTC replaces LyreBird's local-time format (`LyreBird.cs:380,
434`), as §1.3 requires. The launcher never logs the secret, a nonce, the window URL or the
health token.

**Start sequence:**
1. DPI awareness, visual styles, crash handlers and logs (LyreBird `Program`). Show the splash
   (§4.11).
2. **Port pre-check.** List Windows' TCP listeners (`IPGlobalProperties.GetActiveTcpListeners()`),
   which reads and never connects (§1.7.2). The candidates are the ports from `--port` to 8685 with
   no listener on 127.0.0.1, 0.0.0.0 or `[::]`. With none, the start fails, listing each port's
   listener.
3. **Secret.** 32 bytes from the OS CSPRNG, base64url without padding: 43 characters (§1.2.3).
4. **Start `wsl.exe`:**
   `wsl.exe -d Ubuntu --exec /bin/bash <repo WSL path>/engine/run-engine.sh --ports <candidates> --launcher-stdin --bind-wsl-ip --default-library <Music>/VoxPop`.
   Fake and self-test modes add `--fake --home <root>/home --library <root>/library`, and the
   self-test passes `--port 8694` in place of `--ports` (it skips step 2).
   - Created with `CREATE_SUSPENDED | CREATE_NO_WINDOW`, assigned to a Job Object with
     `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` before it runs, then resumed (LyreBird
     `EngineProcess.Start`).
   - Its pipes are made by the launcher, and only the child's ends are inheritable, so closing
     stdin really delivers EOF (`LyreBird.cs:1226-1242`). The working directory is the repo.
   - Its environment is the launcher's, plus `WSL_UTF8=1` and `WSLENV` set to exactly the
     variables it passes: empty in normal mode, and `VOXPOP_GPU_LEASE_DIR/u:VOXPOP_MODELS/u` in fake
     and self-test modes. *Decided here:* no other Windows variable reaches WSL, whatever the
     owner's `WSLENV` says.
   - The first stdin line is the secret and `\n`; stdin then stays open as the lifeline.
5. **Read its output.** Every stdout and stderr line goes to `engine-YYYYMMDD.log`, with the
   `health_token` value replaced by `***`. The last 60 lines are kept for error dialogs, and
   `VP_*` lines are parsed. The launcher waits for `VP_READY` with an inactivity timeout of 180 s,
   restarted by each `VP_STARTING` line, whose `step` and `message` show on the splash. *Decided
   here:* an inactivity timeout replaces LyreBird's fixed 120 s, so a long sweep or migration that
   reports progress is never cut off.
6. **Check `VP_READY`.** `fake` must equal what was asked; `dev_no_auth` must be false; `api` must
   contain a `1.x` version. In fake and self-test modes, `home`, `library`, `lease_dir` and `models`
   must equal the throwaway ones. A mismatch stops the engine (§4.10) and fails the start.
7. **Windows-side health.** `GET http://127.0.0.1:<port>/api/health` every 250 ms for 5 s, with a
   2 s timeout each. Healthy means 200, `app` is `voxpop`, and `health_token` equals `VP_READY`'s
   (§6). If not, start the TCP relay, `127.0.0.1:<port>` to `<ips[0]>:<port>`, byte for byte (kept
   from LyreBird `TcpRelay`), and probe again for 10 s. If something else answers on
   `127.0.0.1:<port>`, the relay can't bind either, and the start fails with "Another program
   answers on 127.0.0.1:<port>".
8. Open the window (§4.9), unless `--no-browser`.
9. Start polling and subscribe to power and session events (§4.9).

**Start failure.** An engine still running after a failed start (no `VP_READY` in time, a failed
check in step 6 or 7) is stopped by the quit chain first (§4.10). The dialog "VoxPop could not
start" then shows a first sentence chosen by cause, the last 15 engine lines and the logs folder,
with Retry and Cancel (LyreBird `AskRetry`). Retry runs the whole sequence again, port pre-check
included.

| Cause | First sentence |
|---|---|
| `no_env`, `env_mismatch` | "VoxPop's engine environment is missing or out of date. Inside WSL, run: bash /mnt/c/repos/VoxPop/setup/setup-engine.sh control" |
| `engine_running` | "A previous VoxPop engine is still finishing GPU work in WSL. Retry when it has stopped. If it's stuck, restart WSL yourself: VoxPop never does." |
| `port_in_use`, or no free port on Windows | "Every VoxPop port (8680–8685) is in use", with the listeners |
| `db` | "VoxPop's database couldn't be opened." |
| `library` | "VoxPop's library folder can't be used." |
| `startup`, or any other code | "The engine failed to start." |
| no `VP_READY` in time | "The engine stopped reporting progress while starting." |
| health or relay failure | "Windows can't reach the engine at 127.0.0.1:<port>." |

**Launcher timers:**

| Timer | Value |
|---|---|
| `VP_READY` inactivity | 180 s, restarted by each `VP_STARTING` |
| Health probe: direct, then through the relay | every 250 ms for 5 s, then for 10 s; 2 s per probe |
| Admin request | 5 s |
| Status request; status poll | 4 s; every 2 s |
| Host RAM post | every 5 s |
| Window closed | no UI client for 5 s; a new window has 30 s to connect |
| Reopen debounce | 3 s |
| Quit backstop | 30 s past the last `deadline_at`, or 60 s when none came (§4.10) |
| Windows session end | 3 s after stdin EOF, then the Job Object |
| Receipt balloon | 5 s on screen before the icon goes |
| Log retention | 14 days |

### 4.9 The launcher: window, tray, notifications and power

**Admin calls** carry `X-VP-Launcher: <secret>` and the Host header `127.0.0.1:<port>`; they use no
proxy, no redirects and no cookies (LyreBird `EngineApi`). §6 defines each route's full shape. The
launcher uses only these:

| Route (§6) | When | Sends | Reads |
|---|---|---|---|
| `GET /api/health` | after `VP_READY`; relay probes | — | `app`, `health_token`, `api` |
| `POST /api/v1/admin/nonce` | before each window opens | `{"nonce": <16 random bytes, base64url, 22 characters>}` | success |
| `GET /api/v1/admin/status` | every 2 s | — | `ui_clients`, `busy`, `close_behaviour`, `summary`, `queue.paused`, `queue.paused_reason`, `notifications` |
| `POST /api/v1/admin/host` | every 5 s | `{"win_free_ram_mb", "win_total_ram_mb"}` from `GlobalMemoryStatusEx` | success |
| `POST /api/v1/admin/power` | Windows suspend and resume | `{"event": "suspend" \| "resume"}` | success |
| `POST /api/v1/admin/queue` | tray Pause or Resume; `pause_quit` | `{"action": "pause" \| "resume"}` | `queue.paused` |
| `POST /api/v1/admin/unload` | tray Unload models | — | success, or the error's `message` |
| `POST /api/v1/admin/shutdown` | the quit chain | `{"reason": "quit" \| "restart"}` | success |
| the hung-choice route (§6, §10) | the owner answers the hung dialog | `{"choice": "keep_waiting" \| "stop"}` | success |

**The window** (Chrome, never Edge or the default browser; PLAN §3):
- **Find Chrome:** App Paths in HKLM, then HKCU, in the 64-bit then the 32-bit registry view; then
  `Google\Chrome\Application\chrome.exe` under Program Files, Program Files (x86) and LocalAppData.
  A path under `\Microsoft\Edge` never counts (LyreBird `Chrome.Find`). Without Chrome, a message
  gives the download link.
- **Open:** register a new nonce, then start `chrome.exe` by ShellExecute, so it inherits none of
  the launcher's handles, with
  `--app=http://127.0.0.1:<port>/#k=<nonce> --user-data-dir=%LOCALAPPDATA%\VoxPop\chrome-profile --no-first-run --no-default-browser-check --window-size=1440,920`.
  The page exchanges the nonce for its session cookie (§5).
- **Open again** (tray click, a second launcher start): if a UI client is connected and the
  launcher's Chrome process has a main window, restore and focus it; otherwise open a new window.
  Requests within 3 s of the last are ignored.
- **Window closed** means the launcher's Chrome process has exited (or handed the window to a
  running Chrome) and `ui_clients` has been 0 for 5 s, after the page connected once or 30 s after
  launch. Then:
  - not `busy`: quit (§4.10);
  - `busy`, by `close_behaviour` (§6): `keep_running` (the default) enters background mode, with
    the balloon "Finishing in the background: <summary>. VoxPop quits when the work is done; click
    the tray icon to reopen it."; `pause_quit` pauses and quits; `ask` shows Keep running / Pause
    and quit / Reopen window, and closing that dialog keeps running. An unknown value keeps
    running.
  - In background mode, VoxPop quits when `busy` turns false, with the note "All work finished."
    or "Work paused (<paused_reason>); it waits for next time."

**The tray:**
- **Icon:** the embedded icon's frame at `SystemInformation.SmallIconSize`.
- **Tooltip:** `VoxPop — <text>`, cut to 63 characters with an ellipsis. `<text>` is the status's
  `summary` (the status chip's short wording, §18), or the launcher's own state: "starting…",
  "stopping…", "engine stopped" or "engine not responding".
- **Menu:** the status line (disabled) · **Open VoxPop** (bold; also a left click) · Pause work or
  Resume work · Unload models (free VRAM) · Open library folder (disabled when `library_win` is
  null) · Open logs · Restart engine · Quit.
- **Status failing:** the tooltip says "engine not responding", and the failure is logged once per
  episode.
- **Engine lost** (`wsl.exe` exited while running): the balloon "VoxPop's engine stopped", Restart
  engine shown in bold, and a log entry with the exit code, the `VP_EXIT` reason and the last 20
  lines.

**Notifications** (PLAN §4.4, §6 Rule 6):
- The source is the status's `notifications`: entries with `id`, `kind`, `title` and `message`
  (§6; the kinds come from §7 and §10). Each is shown once, in `id` order; the launcher remembers
  the highest `id` shown.
- The launcher shows a balloon only while `ui_clients` is 0; while the window is connected, the UI
  notifies instead (§18). `kind` `gpu_wedged` always shows. *Decided here:* one surface per
  notification, so nothing appears twice.
- When more than two arrive in one poll, one balloon says "<n> notices: open VoxPop to see them".
- The launcher's own balloons: engine stopped, background mode, and the quit receipt (§4.10).
- Titles are at most 63 characters and texts at most 255 (`NotifyIcon` limits).

**Keep-awake.** `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` is set while the last
status says `busy`, and while a quit chain runs; it is cleared otherwise. It is always called from
the UI thread (LyreBird `SetKeepAwake`). The display may still sleep. *Decided here:* keep-awake
follows `busy` rather than LyreBird's background mode only, so an overnight render with the window
open isn't stopped by sleep either.

**Power.** `SystemEvents.PowerModeChanged`:
- Suspend: `POST /api/v1/admin/power {"event":"suspend"}` with a 2 s timeout, best effort, logged.
- Resume: `{"event":"resume"}`, retried every 5 s for up to 60 s until the engine answers, since
  WSL may wake later than Windows.
- The engine's response is §10's: admission stops at a segment boundary, and after resume a canary
  passes in a fresh host before work continues (PLAN §6 Rule 5). Keep-awake doesn't prevent a sleep
  the owner asks for; forwarding the event is what protects that case.

**Windows session end.** On `SystemEvents.SessionEnded` (logoff or shutdown), the launcher closes
stdin, waits 3 s for `wsl.exe`, closes the Job Object and exits, with no prompt. This is the one
case that may cut a drain short (PLAN §6 Rule 5).

### 4.10 The launcher: quit chain

A quit starts from: tray Quit; Restart engine; the window closing (§4.9); background work ending;
Esc on the splash while starting; or Cancel after a failed start. Tray Quit while `busy` asks first:
"VoxPop is still working (<summary>). Quit? Queued work stays queued, paused, until you start
VoxPop again." (Yes / No).

1. `vram_before`: Windows `nvidia-smi.exe --query-gpu=memory.used --format=csv,noheader,nounits`,
   10 s timeout, null if unavailable (LyreBird `Vram.ReadUsedMb`).
2. With `pause_quit`: `POST /api/v1/admin/queue {"action":"pause"}`. A failure is only logged,
   since the queue comes back paused anyway.
3. `POST /api/v1/admin/shutdown {"reason":"quit"}` (or `"restart"`), 5 s. If it fails, close stdin
   now: the lifeline asks the same shutdown.
4. **Watch the drain.** The splash becomes "Stopping VoxPop", and shows the `VP_STOPPING` lines:
   - `draining`: "Finishing the current line: <label> (about m:ss left)";
   - `stopping_hosts`: "Unloading models…";
   - `closing`: "Closing…".

   There is no fixed timeout while the engine reports a `deadline_at` that hasn't passed.
   - `hung` opens the hung dialog for that host: "<host label> hasn't finished its GPU step after
     <bound>. VoxPop never stops a GPU process in the middle of a step, because that can wedge the
     card." The buttons are **Keep waiting** (the default; closing the dialog chooses it) and
     **Stop it (may need a WSL restart, which you run)**. The choice goes to the hung-choice route
     (§6, §10).
   - **Backstop:** if neither a new `VP_STOPPING` line nor the exit arrives within 30 s after the
     last `deadline_at`, or within 60 s of step 3 when none came, the launcher closes stdin (if it
     hasn't already) and asks: "The engine isn't reporting progress." with **Keep waiting** and
     **Close VoxPop and let the engine finish in WSL**. The second closes the Job Object. That ends
     `wsl.exe` only: no Linux process is signalled, the engine carries on with its own drain, and
     the next start's sweep finds it if it's still there (§4.5 step 7).
5. When `wsl.exe` exits, the launcher closes stdin. The method is `graceful` (`VP_EXIT` seen, exit
   code 0), `exited` (no `VP_EXIT`, or another exit code) or `left_running` (the Job Object was
   closed by the owner's choice or at session end).
6. Stop the relay. `vram_after` is a settled reading: read every 0.5 s for up to 3 s until it stops
   falling by more than 16 MiB, and keep the lowest (LyreBird `Vram.ReadSettledMb`).
7. Release the single-instance mutex, then show the receipt balloon for 5 s: "VoxPop closed.
   Released X.X GB VRAM." It adds "(nothing was loaded)" when less than 51 MiB was released; "The
   engine is still finishing in WSL." for `left_running`; and "The GPU needs a WSL restart, which
   you run." when `VP_EXIT` says `wedged`.
8. Fake mode only: after a `graceful` end, remove the throwaway root with
   `wsl.exe -d Ubuntu --exec rm -rf -- <root>`, and only for a path matching
   `^/tmp/vp-(launcher-fake|selftest)-[0-9a-f]{8}$`. Otherwise the root is left and logged.

**Restart engine** is the quit chain with the reason `restart`, followed by the start sequence with
the splash text "Restarting VoxPop's engine".

*Decided here:* this replaces LyreBird's fixed 20 s, 10 s and 5 s escalation and its last-resort
kill (`LyreBird.cs:2488-2568`). The launcher's waits follow the deadlines the engine derives from
each host's expected-time bound, and the launcher never signals a Linux process (PLAN §6 Rule 5).

### 4.11 The launcher's look

The pixel-art parts are replaced; everything else in the launcher is LyreBird's behaviour, renamed.

| LyreBird | VoxPop |
|---|---|
| `Palette` (`LyreBird.cs:2599-2620`) | `Tokens`: the colours of §18's tokens (graphite surface, off-white text, amber accent, red for errors), in one class |
| `PixelFont` (`2623-2681`) | Dropped. Text is drawn by GDI+ in Segoe UI. *Decided here:* GDI+ can't load the UI's vendored WOFF2 fonts, and Segoe UI ships with Windows. |
| `IconResource` (`2683-2701`) | the resource `VoxPop.voxpop.ico` (§4.13) |
| `SplashForm` (`2708-2903`) | A new splash: borderless and centred, 480 × 200 logical pixels scaled by the DPI, anti-aliased. It shows the icon at 96 logical pixels, "VoxPop", the status line, an elapsed `m:ss` timer, an indeterminate progress line, the hint "The first start after a reboot can take a minute", "Esc to cancel", and a FAKE badge in fake mode. The progress line stays still when Windows' animation effects are off. The same form serves start, restart and the quit chain's "Stopping VoxPop". |
| `AskCloseForm` (`2913-2986`) | the same three choices, drawn with `Tokens` |
| — | New: the hung dialog and the "not reporting progress" dialog (§4.10) |
| `AskRetry`, `Dialogs` | kept: a topmost owner window, so a dialog never opens behind other windows |

The tray icon, menu and balloons are standard Windows controls, with no custom drawing.

### 4.12 The launcher's self-test

`VoxPop.exe --selftest` runs headless and needs no GPU. It prints a PASS or FAIL line per check to
the console it was started from (LyreBird `ConsoleOutput`) and to the launcher log, and exits 0
only if every check passes. It uses a throwaway root `/tmp/vp-selftest-<8 hex>/` holding `home/`,
`library/`, `lease/` and `models/`, and port 8694 exactly, which it shares with the e2e harness
(§1.7.1): a busy port fails the engine-start check with `port_in_use`.

| # | Check | Passes when |
|---|---|---|
| 1 | paths | the repo, `run-engine.sh`'s WSL path and the logs folder resolve |
| 2 | `wsl.exe` | present |
| 3 | Chrome | found (it isn't started) |
| 4 | engine start | `VP_READY` arrives within the timeout; `fake` is true; the four roots equal the throwaway ones and differ from the real ones |
| 5 | Windows health | `/api/health` answers directly or through the relay, with the right `health_token` |
| 6 | auth required | `GET /api/v1/admin/status` without the launcher header gets 401 |
| 7 | nonce | a nonce is registered |
| 8 | admin status | the fields the launcher reads (§4.9) parse |
| 9 | host RAM | posted |
| 10 | relay | a relay on a spare port answers `/api/health` with the right token, even when direct access works |
| 11 | power | suspend, then resume, are accepted |
| 12 | no secrets logged | neither log contains the secret, the nonce or the health token |
| 13 | quit chain | `graceful`, exit code 0, `VP_EXIT` seen |
| 14 | no leftovers | no process of the throwaway home remains (§4.4), checked read-only with the e2e harness's process lister in list mode (§9) |
| 15 | cleanup | the throwaway root is removed (§4.10 step 8's pattern) |

### 4.13 `install.ps1`, `build.ps1`, `make_icon.py` and the desktop shortcut

**`setup/install.ps1`** (Windows PowerShell 5.1, CRLF) builds VoxPop's Windows side and checks the
WSL side. It is safe to run again: every step converges on the same result. Parameters:
`-SkipUi`, `-SkipShortcut`, `-SkipSelfTest`, `-Fake`, `-Force`. Exit 0 on success and 1 on
failure, after a summary table. Dot-sourcing it only defines its functions, so each can be tested
on its own (LyreBird).

1. **Prerequisites.** All are checked first, and every one that is missing is listed with its fix;
   nothing is changed if any is missing.
   - WSL with the `Ubuntu` distro (`wsl.exe -d Ubuntu --exec /bin/true`);
   - `uv` at `~/.local/bin/uv` in WSL, which `setup-engine.sh` needs (§14);
   - the `control` environment, matching its lock: `run-engine.sh --version` prints `voxpop
     <version>` and exits 0 (§4.2 runs both environment checks first);
   - `ffmpeg` and `ffprobe` in WSL;
   - `engine/run-engine.sh` contains no CR byte, since a CRLF checkout breaks bash;
   - Google Chrome, found as in §4.9;
   - Node.js 22.12 or newer with npm, unless `-SkipUi`. *Decided here:* this matches
     `ui/package.json`'s `engines`; LyreBird's script asks for 18 (`install.ps1:51`) while its
     package needs 22.12;
   - the .NET Framework 4.8 `csc.exe`.
2. **UI:** `npm ci` (skipped while `node_modules` is newer than the manifest and lock, unless
   `-Force`), then `npm run build`, which must produce `ui\dist\index.html`.
3. **Icon and launcher:** `launcher\build.ps1`, regenerating the icon when it's missing, older than
   `make_icon.py`, or with `-Force`.
4. **Shortcut**, unless `-SkipShortcut`: see below.
5. **Self-test**, unless `-SkipSelfTest`: run `VoxPop.exe --selftest`, wait for it, and pass on
   exit code 0.

`install.ps1` never builds a WSL environment, downloads a model, touches the GPU, changes a Windows
or WSL setting, or runs `wsl --shutdown`. In WSL it runs only the read-only checks above, `uv`'s and
`ffmpeg`'s version queries, `make_icon.py` (through `build.ps1`, writing only
`assets\generated\`), and the self-test's throwaway engine. *Decided here:* building an
environment stays a deliberate step inside WSL (§14), because it is long and uses the network.

**`launcher/build.ps1`:**
- Compiles `launcher\VoxPop.cs` to `launcher\VoxPop.exe` with
  `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`: `/target:winexe /platform:anycpu
  /optimize+ /debug- /warn:4 /codepage:65001`, referencing `System`, `System.Core`,
  `System.Drawing`, `System.Windows.Forms`, `System.Web.Extensions` and `System.Net.Http`
  (LyreBird).
- Embeds `assets\generated\voxpop.ico` twice: as the Win32 icon (`/win32icon`) and as the managed
  resource `VoxPop.voxpop.ico` (`/resource`).
- Generates the icon first when it's missing or with `-RegenerateIcon`, by running
  `setup/make_icon.py` through `engine/py.sh`, which uses the `control` Python.
- Refuses while `VoxPop.exe` from that path is running, and exits 1 on any compiler error, with the
  compiler's output.
- The launcher's version constant and assembly version equal `config.VERSION`; a T0 test reads
  both files.

**`setup/make_icon.py`** uses the standard library only.
`python make_icon.py [OUT_DIR]` writes `voxpop.ico` and `voxpop-256.png` (default
`<repo>/assets/generated`), each atomically through `.part` and rename.
- The `.ico` holds the frames 16, 20, 24, 32, 40, 48, 64, 128 and 256 px: 32-bit DIBs with an AND
  mask below 128 px, and PNG from 128 px (LyreBird's encoders).
- The mark is the round pop filter in front of a microphone capsule (PLAN §4.1); §18 gives its
  shapes and colours. It is drawn from vector shapes at each frame size, with 4 × 4 supersampling
  for anti-aliasing.
- The output is deterministic: the same bytes on every run. A T0 test runs it twice and compares
  the SHA-256 and the frame list.

**The desktop shortcut** is `<Desktop>\VoxPop.lnk`, where Desktop is
`[Environment]::GetFolderPath('Desktop')`, which follows OneDrive (here
`C:\Users\david\OneDrive\Desktop`).

| Property | Value |
|---|---|
| `TargetPath` | `c:\repos\VoxPop\launcher\VoxPop.exe` |
| `Arguments` | empty; `--fake` with `-Fake` |
| `WorkingDirectory` | `c:\repos\VoxPop\launcher` |
| `IconLocation` | `VoxPop.exe,0`, so the icon survives a clean of `assets\generated` |
| `Description` | "VoxPop: audiobooks and voice-model testing on your GPU", plus " (fake engines)" with `-Fake` |
| `WindowStyle` | 1 |

- It is created, or updated in place. Nothing else on the Desktop is touched; `LyreBird.lnk` stays.
- *Decided here:* `install.ps1 -Fake` makes the shortcut start `VoxPop.exe --fake`. M0's exit
  check, "on fakes, the desktop icon starts VoxPop and a line runs end to end" (PLAN §15), runs
  from it, and a later `install.ps1` without `-Fake` restores the real shortcut.

### 4.14 Checks

| Rule | Check | Tier (§9) |
|---|---|---|
| Every option and combination rule | `test_main.py`, extended | T0 |
| Port candidates, fallback, exact dev and test ports, out-of-range refusal | socket tests on 8691–8693 | T0 |
| eth0 bound only in 172.16.0.0/12 | an injected address | T0 |
| `run-engine.sh`: `no_env`, `env_mismatch`, exit 3, the allowlist | run it against a temporary install home | T0 |
| Roots: precedence, absolute paths, `/mnt/` refusals, fake-mode rules, the real-mode lease override refused | unit tests on `config` | T0 |
| Identity: matches, orphans, pid reuse; LyreBird and ChapterStream never matched | `/proc` fixtures | T0 |
| Start-up codes: `engine_running` (a fixture engine holding `engine.lock`), `db` (a newer schema), `library`, `port_in_use` | live engines on 8691–8693 | T0 |
| Start-up under 5 s with the fixture database | timed live engine | T0 |
| `VP_*` lines: format, order and fields; `VP_EXIT` on each shutdown path (admin, stdin EOF, SIGTERM) | live engines | T0 |
| The drain: `VP_STOPPING` deadlines; a slow fake host is never killed; `hung` after its bound; Keep waiting extends the deadline | live engine with fault injection | T0 |
| A closed stdout doesn't stop a shutdown | close the read end, then shut down | T0 |
| `make_icon.py` is deterministic, with the right frames | run twice, compare | T0 |
| The launcher: start, health, relay, auth, power, quit chain, no secrets in logs, no leftovers | `VoxPop.exe --selftest` | owner-run, and at the end of `install.ps1` |
| The window, nonce sign-in and window-closed handling | the e2e harness (§9) | e2e |

## 5. Auth, secrets and paid calls

This section keeps the engine's HTTP surface for the owner alone (5.1–5.3), keeps every credential
in one file and out of everything else (5.4), and gates every call that can cost money (5.5).
LyreBird's `auth.py` carries over almost whole, renamed. VoxPop adds what LyreBird lacks: a dev mode
that keeps its checks, the key file, redaction, allowlisted child environments and the paid-call
guard (PLAN §5.2, §14).

**What M0 builds:** 5.1–5.3 in full; 5.4.2's environment scrub, 5.4.4's redaction and 5.4.5's child
environments; 5.5.2's guard, which makes paid SDKs raise in tests, fake mode and dev mode (PLAN §15).
The key file and its routes, cost estimates, confirmation, budgets and spend arrive with M2 (Claude
and GPT) and M4b (ElevenLabs and Google). They are fixed here so those milestones only add.

### 5.1 Threat model

(PLAN §14)

| Threat | Example | Defence | § |
|---|---|---|---|
| A web page in any browser on this PC | a site makes the browser POST to `127.0.0.1:8680`; DNS rebinding; another local app's page (ChapterStream's front end on `127.0.0.1:3000`) loads `/api/v1/takes/…/audio` | Host, Origin and Fetch Metadata checks; an `HttpOnly`, `SameSite=Strict` cookie; no CORS; `Cross-Origin-Resource-Policy`; framing refused | 5.2, 5.3 |
| A local program that isn't a browser | a script calls the API | every route except the public ones needs the session cookie or the launcher secret (later, a client token) | 5.3 |
| Another machine | something on the LAN reaches the engine | listeners on 127.0.0.1 only (§1.7); the WSL-address listener needs auth and NAT networking | 5.2 |
| Another Linux user | reads the key file | `secrets/` 0700, `keys.json` 0600 | 5.4.1 |
| VoxPop itself | a key in a log line, error, event, backup, URL, worker environment, fixture or screenshot | keys live only in the key file; redaction; allowlisted environments; keys travel only in headers | 5.4 |
| A mistake in development or tests | a test or a dev engine spends money | tests, fake mode and dev mode refuse every paid call; providers start in mock mode; estimates, confirmation and budgets | 5.5 |

Not defended, by design:
- **Any program running as the owner's Windows user.** It can read `keys.json` through
  `\\wsl$\Ubuntu\home\david\.local\share\voxpop\secrets\keys.json` (or `\\wsl.localhost\…`),
  because Windows reaches the distro's files as the distro's default user, so 0600 doesn't stop it.
  It can also read the Chrome profile's cookies and the launcher's memory. Keys are stored in plain
  text. The mitigation is at the provider: spend limits, and keys made for VoxPop alone, revoked
  there if the PC is compromised. Settings says this in one line beside the key form.
- root inside WSL, malware running with the owner's rights, and physical access.

### 5.2 Every request: origin checks and response headers

The `AuthMiddleware` (pure ASGI and outermost, as LyreBird's `auth.py:159-197`) runs these checks on
every HTTP request, static files and public routes included, in this order and in every mode,
`--dev-no-auth` included. The first failure answers at once.

| # | Check | Passes when | Otherwise |
|---|---|---|---|
| 1 | `Host` | it equals `127.0.0.1:<port>` or `localhost:<port>` (ASCII case-insensitive), where `<port>` is the port the engine bound | 403 `forbidden` |
| 2 | `Origin` | absent, or equal to `http://127.0.0.1:<port>` or `http://localhost:<port>`. `Origin: null` fails | 403 `forbidden` |
| 3 | `Sec-Fetch-Site` | absent, `same-origin` or `none` | 403 `forbidden` |
| 4 | Credential | as the route's class requires (5.3.4) | 401 `unauthorized` |

- *Decided here:* check 3 is new. Cookies aren't scoped by port, and `SameSite` counts every port of
  `127.0.0.1` as one site, so without it a page served by another local app could make
  cookie-bearing `GET`s (audio, JSON) that the Origin check never sees.
- A refused request is logged at INFO with its method, its path without the query, the status and
  the check that failed, never a header value. At most one line per (check, path) per 10 s,
  followed by one line with the repeat count (LyreBird logs every refusal, `auth.py:200-203`).
- **Listeners.** The engine listens on `127.0.0.1` only (§1.7). With `--bind-wsl-ip` it also listens
  on WSL's eth0 address for the launcher's relay (§4), but only under NAT networking:
  `wslinfo --networking-mode` prints `nat`, or, where `wslinfo` is missing or fails, eth0's
  address lies in `172.16.0.0/12`. Otherwise it logs a warning and skips that listener.
  *Decided here:* under mirrored networking eth0 carries the LAN address. This PC's `.wslconfig`
  sets no networking mode, so it runs NAT (read 2026-12-08).

Every response (errors, JSON, audio, the event stream and static files) carries:

| Header | Value |
|---|---|
| `X-Content-Type-Options` | `nosniff` |
| `Cross-Origin-Resource-Policy` | `same-origin` |
| `Referrer-Policy` | `no-referrer` |
| `X-Frame-Options` | `DENY` |
| `Content-Security-Policy` | `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self'; connect-src 'self'; worker-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'` |

- No `Access-Control-*` header is ever sent, and no `Server` header (uvicorn's
  `server_header=False`, LyreBird `__main__.py:265-267`).
- *Decided here:* the policy admits only VoxPop's own files. The built `index.html` must hold no
  inline script, so the UI build turns off Vite's module-preload polyfill
  (`build.modulePreload.polyfill = false`; the Chrome 120 target needs none).
- **Dev mode keeps all of 5.2** (LyreBird's `auth.py:171` skips it, PLAN §14). The UI dev server
  (Vite, port 8695) proxies `/api` with `changeOrigin: true` and rewrites `Origin` to the engine's
  own origin, as LyreBird's `ui/vite.config.ts` already does, so the engine's allowlist is the same
  in every mode.

### 5.3 Credentials, sessions and route classes

#### 5.3.1 Tokens

(§1.2.3) Every token is a string over the base64url alphabet `[A-Za-z0-9_-]` holding at least 128
random bits. Lowercase hex, which LyreBird's launcher mints (`Secrets.NewToken`), qualifies. Tokens
are compared in constant time (`hmac.compare_digest`). They are never logged, never put in a URL
query, a command line or an environment variable, and never stored in the database or browser
storage.

| Token | Minted by | Format | Lives | Travels in |
|---|---|---|---|---|
| Launcher secret | the launcher, at each engine start (§4) | 43–128 characters (at least 256 bits) | the engine process | the first stdin line, then the `X-VP-Launcher` header |
| Launch token | the engine, derived from the secret (5.3.2) | 22 characters | the engine process | `GET /api/health` |
| Nonce | the launcher, one per app window | 22–128 characters (at least 128 bits) | 120 s, single use | `POST /api/v1/admin/nonces`; the `#k=` fragment of the window's URL; `POST /api/v1/session` |
| Session token | the engine: `secrets.token_urlsafe(32)`, 43 characters | | until the engine exits | the `vp_session` cookie |
| Client token (later) | the engine, at the owner's request | `vpc_` followed by `secrets.token_urlsafe(32)` | until revoked | `Authorization: Bearer` |

- A URL fragment never reaches the server, and the UI removes `#k=` before its first request
  (5.3.3).
- The launcher secret, live session tokens, pending nonces and the launch token are registered with
  the redactor (5.4.4) the moment they exist.
- The event stream's id (§7.2) is not a credential, and is bound to the session that opened it.

#### 5.3.2 The launcher secret and the launch token

- With `--launcher-stdin` the engine reads the first stdin line byte by byte, as LyreBird does
  (`__main__.py:115-137`), checks it against `^[A-Za-z0-9_-]{43,128}$` and keeps it in memory only.
  A bad line fails start-up with `VP_ERROR` code `startup` (§4). The rest of stdin is the lifeline
  (§4).
- `X-VP-Launcher: <secret>` authenticates the launcher (5.3.4).
- **Launch token.** The first 16 bytes of `HMAC-SHA256(key = the secret's UTF-8 bytes, message =
  the UTF-8 bytes of "voxpop-launch-token-v1")`, encoded base64url without padding: 22 characters.
  Test vector: the secret `0123456789abcdef` repeated 4 times (64 characters) gives
  `k4TgV8sg9kdyIwh6qDSzVA`.
- **The launcher's check (§4).** After `VP_READY`, the launcher calls `GET /api/health` on Windows'
  `127.0.0.1:<port>`, directly or through its relay. It sends `X-VP-Launcher` to that port only if
  `app` is `voxpop` and `launch_token` equals its own computation. On a mismatch it never sends the
  secret there, and reports a start-up failure naming the port.
- *Decided here:* the review asked for a per-launch token in `/api/health` (review §5.1 item 16).
  Deriving it from the secret proves the engine knows the secret without revealing it, needs no new
  stdin field, and keeps every token off stdout, which the launcher logs (§1.8.7).
- With `--dev-no-auth` there is no launcher, and `launch_token` is `null`.
- `VP_READY`, `VP_ERROR` and `VP_EXIT` (§4) carry no secret or token.

#### 5.3.3 Nonce → session cookie

(PLAN §5.2; LyreBird SPEC §5)
1. The launcher registers a nonce: `POST /api/v1/admin/nonces {"nonce": "…"}` with `X-VP-Launcher`
   (§6.6).
2. It opens Chrome at `http://127.0.0.1:<port>/#k=<nonce>` (§4).
3. The UI reads the nonce, removes the fragment with `history.replaceState` before any other request,
   and sends `POST /api/v1/session {"nonce": "…"}`.
4. The engine accepts a registered, unexpired, unused nonce once. It mints a session and answers 200
   `{"ok": true}` with `Set-Cookie: vp_session=<token>; HttpOnly; SameSite=Strict; Path=/`.
   Otherwise it answers 401 `unauthorized`: "This sign-in link has expired or was already used. Open
   VoxPop from its desktop icon or tray."

| Rule | Value | From |
|---|---|---|
| Nonce lifetime | 120 s on the monotonic clock; single use | LyreBird `auth.py:39` |
| Pending nonces | at most 16; registering a 17th drops the oldest | `auth.py:40` |
| Sessions | at most 64, in memory; a 65th forgets the oldest; all end when the engine exits; no idle expiry | `auth.py:41` |
| Cookie | `vp_session`, with `HttpOnly; SameSite=Strict; Path=/`, and no `Domain`, `Secure`, `Expires` or `Max-Age` | `auth.py:154-156` |

- The cookie authenticates `fetch`, `<audio>`, `EventSource` and downloads alike.
- Its name is VoxPop's own because cookies aren't port-scoped (§1.1.1). The app window also runs in
  its own Chrome profile (§1.8.7).
- **UI rules** (LyreBird `ui/src/state/bootstrap.ts`): hold the nonce in memory only, until the engine
  accepts or refuses it; resend it only after a network failure (no answer at all) within its
  lifetime, never after a refusal; on any 401, show the "session ended" screen and close the event
  stream.
- In dev mode `POST /api/v1/session` answers 200 `{"ok": true}` and sets no cookie (LyreBird
  `app.py:698-699`).

#### 5.3.4 Route classes

| Class | Routes | Credential accepted | Otherwise |
|---|---|---|---|
| Public | `GET` and `HEAD /api/health`; `POST /api/v1/session`; the static UI (every path outside `/api/`) | none | — |
| Admin | `/api/v1/admin/*` | `X-VP-Launcher` | 401 `unauthorized` |
| App | every other route under `/api/v1/` | the `vp_session` cookie, or `X-VP-Launcher` | 401 `unauthorized` |
| Client (later) | the routes 5.3.6 allows | a client token | 401 `unauthorized` |

- In API 1.0, a request carrying an `Authorization` header is refused with 401: "Outside-client
  tokens aren't enabled in this version."
- In dev mode the Admin and App credential checks are skipped, so every route is open on 127.0.0.1
  behind 5.2.

#### 5.3.5 Dev mode

`--dev-no-auth` is for development and tests only. It:
- skips 5.3's credential checks and keeps 5.2 in full (PLAN §14);
- is accepted only with a port in 8690–8694 (§1.7), and never with `--launcher-stdin` or
  `--bind-wsl-ip`; otherwise start-up fails with `VP_ERROR` code `startup` (§4). *Decided here:* the
  desktop's ports, 8680–8685, then never run without auth;
- never opens the key file, and refuses every paid call (5.5.2);
- is reported as `"auth": "dev_no_auth"` in the state view and in `hello` (§6.7, §7.3), and logged at
  start-up as "running WITHOUT authentication (dev mode)".

Without `--dev-no-auth`, `--launcher-stdin` is required (`VP_ERROR` code `startup`), because nobody
could sign in to such an engine.

#### 5.3.6 Outside clients (later; contract reserved now)

(PLAN §1, §5.1, §19.7) ChapterStream, or another local program, may later call API v1 as an outside
client. None of this is built until the owner asks (PLAN §15, "Later"). It is fixed now so that
adding it changes nothing for the UI.
- **Credential.** A client token, sent as `Authorization: Bearer vpc_…`. The owner issues it in
  Settings with a name and scopes, and it is shown once. The engine keeps only its SHA-256, in the
  key file's `clients` section (5.4.1), with the name, scopes, `created_at` and `last_used_at`.
- **Scopes:**
  - `engines.read`: the engine catalogue, manifests and ParamSpecs, so a client sees the same honest
    controls as the UI (PLAN §7);
  - `tts.render`: render free text on local engines through VoxPop's queue and lease, at `normal`
    priority, never `interactive` (§10);
  - `takes.read`: the client's own work items, takes and audio.
- **Never:** admin routes, settings, keys, budgets, confirming an estimate, the UI's event streams,
  the owner's work or another client's, or a paid engine (403 `forbidden`; a later minor version may
  add client budgets).
- A request with a client token carries no `Origin` and no cookie (403 `forbidden` otherwise), and
  passes 5.2's Host check.
- Revoking deletes the hash, and the next request is refused with 401.
- *Decided here:* a bearer token kept apart from the cookie flow, so the UI's sign-in never changes
  when a client is added.

### 5.4 Secrets

#### 5.4.1 The key file

| Item | Rule |
|---|---|
| Path | `<app home>/secrets/keys.json` (§1.8.2), the only place a provider key lives (§0 rule 16) |
| Modes | `secrets/` 0700 and `keys.json` 0600, both owned by the engine's user |
| Providers | `anthropic` (Claude), `openai` (GPT), `elevenlabs`, and `google` (Google Cloud TTS: Chirp 3 HD, the legacy families and Gemini-TTS) |
| Values | 8–512 printable ASCII characters, no whitespace |
| Opened | only in real mode (neither `--fake` nor `--dev-no-auth`), at start-up and after each change |
| Held | in memory by `keystore` alone; registered with the redactor; handed to a provider adapter as a constructor argument, never through an environment variable |
| Written | by `keystore` alone: `keys.json.<8 hex>.part` is created with `os.open(…, O_CREAT \| O_EXCL \| O_WRONLY, 0o600)`, written, fsynced and renamed, and the directory is fsynced (§1.8.8) |
| Never copied | to the database, backups, the library, incident notes, exports or fixtures |

```json
{"schema": 1,
 "keys": {
   "anthropic": {"value": "<key>", "set_at": "2026-12-09T10:00:00.000Z"},
   "google": {"value": "<key>", "set_at": "2026-12-09T10:02:13.250Z"}},
 "clients": {}}
```

Its state, shown in Settings with the reason:

| State | When | Keys loaded |
|---|---|---|
| `ok` | the file reads, has schema 1, and its modes and owner are right | yes |
| `missing` | there is no file yet | none set |
| `insecure` | the file or its directory is readable by group or others, or owned by another user | no |
| `unreadable` | not JSON, or a `schema` it doesn't know (§1.6) | no |
| `disabled` | fake mode or dev mode | no |

- Saving a key replaces an `insecure` file with a new 0600 one. An `unreadable` file is first renamed
  `keys.json.unreadable-<YYYYMMDD-HHMMSSZ>` (kept at 0600), then a new file is written. VoxPop never
  loosens a mode.
- *Decided here:* one key per provider, not per engine (ChapterStream's
  `backend/services/llm/keys.py:56` keys by provider too), so one Google key serves Chirp 3 HD, the
  legacy voices and Gemini-TTS.
- The UI sees only whether each key is set (§6.13), never a value or any part of it (PLAN §14).

#### 5.4.2 Credentials from anywhere else

- **Environment.** At start-up, before anything imports a provider SDK, the engine removes from its own
  `os.environ` every variable that 5.4.5 classes as a credential, and logs one WARNING naming them,
  never their values: "Removed ANTHROPIC_API_KEY, HF_TOKEN from the engine's environment; VoxPop reads
  keys only from its key file." VoxPop never reads a key from an environment variable and never sets
  one. The launcher starts the engine from a non-login shell, so shell exports don't arrive (PLAN
  §14), but a developer's shell may still have them.
- **Claude (M2).** Two credentials can exist: the key file's `anthropic` key, and the
  `ant auth login` profile in WSL (`~/.config/anthropic/`, §1.8.10; setup installs `ant` into
  `<app home>/bin/`).
  - Precedence: the key file's key when it is set, otherwise the `ant` profile. *Decided here:* the
    key in Settings is the owner's explicit, visible choice, and PLAN §4.4 calls `ant auth login` the
    alternative.
  - Settings shows the credential in use: "Key from Settings", "ant sign-in (Console)" or "None".
  - With the key, the client is built as `Anthropic(api_key=<key>)`. With the profile, it is built
    with no `api_key` and with no `ANTHROPIC_*` variable in the environment, so the SDK reads the
    profile (PLAN §14). If the pinned SDK can't read the profile, Settings says so, and the key is the
    only route (M2 checks this; §20).
  - The profile counts as found when `~/.config/anthropic/` exists and isn't empty. The engine never
    opens the profile's files itself.
- **Hugging Face.** No token is used at run time: weights load offline from VoxPop's cache (§1.8.3,
  §1.8.5).
- **Core dumps.** The engine sets its soft `RLIMIT_CORE` to 0 at start-up, so a crash can't write its
  memory, keys included, to disk.

#### 5.4.3 Where secrets never appear

| Sink | Rule | Enforced by |
|---|---|---|
| The database (its settings table included) and its backups | no key, token or secret | `keystore` is the only writer of keys; the settings API has no key field (§6.7) |
| Logs: `engine.log`, stderr, the launcher's logs | redacted | 5.4.4; the launcher's own rules (§4) |
| API responses and errors | key status only; messages redacted; no exception text | §6.13; 5.4.4 |
| The event stream | key status only | §7 |
| URLs | no key, token or signature in any URL VoxPop builds or serves; a key reaches the engine only in a JSON body | 5.4.6; §6.13 |
| Command lines | no secret in any argv | §4 |
| Child-process environments | the allowlist | 5.4.5 |
| The browser | no key or token in `localStorage`, `sessionStorage`, IndexedDB or the URL; key inputs are `type="password"` with `autocomplete="off"` and are cleared once saved | the UI (§18) |
| Incident notes, fixtures, screenshots | redacted; Settings never displays a value | 5.4.4; 5.5.8 |

#### 5.4.4 Redaction

`redact.py` holds a registry of live secret values (provider keys, the launcher secret, session
tokens, pending nonces, the launch token, and a client token while it is being issued) and a fixed
list of patterns. Registry values shorter than 8 characters aren't matched. Every match becomes
`[redacted]`:

```python
R = "[redacted]"
PATTERNS = [  # applied in this order, after the registry's exact values
    (r"(?i)\b(authorization|proxy-authorization)([\"']?\s*[:=]\s*[\"']?)"
     r"(?:(?:bearer|basic)\s+)?[^\s,;\"']+", r"\1\2" + R),                     # auth headers, dict reprs too
    (r"(?i)\b(x-api-key|xi-api-key|x-goog-api-key|api-key|x-vp-launcher)"
     r"([\"']?\s*[:=]\s*[\"']?)[^\s,;\"']+", r"\1\2" + R),                      # key headers
    (r"(?i)(https?://[^\s?#\"'<>]+)\?[^\s#\"'<>]*", r"\1?" + R),              # every URL's query string
    (r"(?i)\b(vp_session|api_key|apikey|key|token|access_token|secret|password)"
     r"=([^&\s;,\"'#]+)", r"\1=" + R),                                          # cookie and query values
    (r"#k=[A-Za-z0-9_-]+", "#k=" + R),                                          # the window URL's nonce
    (r"\bsk-ant-[A-Za-z0-9_-]{8,}", R),                                         # Anthropic keys
    (r"\bsk-(?:proj-)?[A-Za-z0-9_-]{16,}", R),                                  # OpenAI keys
    (r"\bsk_[A-Za-z0-9]{20,}", R),                                              # ElevenLabs keys
    (r"\bAIza[0-9A-Za-z_-]{35}\b", R),                                          # Google API keys
    (r"\bhf_[A-Za-z0-9]{20,}", R),                                              # Hugging Face tokens
    (r"\bvpc_[A-Za-z0-9_-]{20,}", R),                                           # VoxPop client tokens
]
```

(Checked on 2026-12-08 against sample lines, including httpx's request line with a Google `?key=`
query.) Where it applies:
1. **Logs.** A formatter on every handler of the root logger redacts the fully formatted line,
   traceback included (§1.8.8). The `httpx`, `httpcore`, `urllib3`, `anthropic` and `openai` loggers
   are set to WARNING, and uvicorn's access log stays off (LyreBird `__main__.py:265-267`).
   *Decided here:* httpx logs each request's full URL at INFO, which LyreBird's root INFO level
   records (`__main__.py:106`), so it is silenced at source as well as redacted.
2. **Messages.** `redact_text()` runs on every human-readable string VoxPop emits: an error's
   `message` and string `details` (§1.5), `VP_ERROR` (§4), worker `error` messages the engine relays
   (§8), notice and alert text (§7), stored error text such as a work item's or line's `last_error`
   (§12), incident notes (§10) and fixtures (5.5.8).
3. **Unexpected errors.** A 500 never carries exception text. Its message is "The engine hit an
   unexpected error (ref <8 hex>). The engine log has the details.", with `details: {"ref": "<8
   hex>"}`, and the logged traceback carries the same ref. This replaces LyreBird's
   `app.py:130-135` and `174-178`, which return `str(exc)`.
4. **4xx messages** come only from VoxPop's own exception types (§6.3), whose text VoxPop writes. An
   exception raised by a library answers 500. A message quotes a submitted value only if it is at
   most 32 characters after redaction, and describes a longer one ("a value of 120 characters").
   Validation messages give the field's path and the rule, never the input (LyreBird
   `app.py:108-113`).

#### 5.4.5 Child-process environments

**Hosts, the NQ worker and model servers** (§8; PLAN §14). `hostenv.build()` builds each environment
from nothing, never as `{**os.environ, …}` (LyreBird's `worker_client.py:325`):

| Variable | Value |
|---|---|
| `PATH` | `<env>/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`, plus any directory §14 adds for that environment |
| `HOME` | `<app home>/cache/<env>/home`, created with mode 0700 |
| `USER`, `LOGNAME` | the engine's |
| `LANG` | `C.UTF-8` |
| `TZ` | `UTC` (§1.3) |
| `PYTHONUTF8`, `PYTHONNOUSERSITE` | `1` |
| `TMPDIR` | `<app home>/tmp` (§13 may name a subfolder) |
| The cache variables, `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE` | as §1.8.3 sets them |
| `VOXPOP_*` | the engine's own `VOXPOP_*` variables, plus those §8–§10 set for that host |
| Per-environment settings | as §10, §14, §15 and §16 set them (for example `PYTORCH_NVML_BASED_CUDA_CHECK`, `KMP_DUPLICATE_LIB_OK`, `CUDA_VISIBLE_DEVICES`) |

Nothing else passes: not `LD_PRELOAD`, `SSH_AUTH_SOCK`, `DISPLAY`, proxy variables, WSL's interop
variables, or anything else from the owner's shell.
- *Decided here:* hosts get a private `HOME` inside the app home, so a library that writes to `~`
  lands in VoxPop's own places (§0 rule 2), and model code can't read `~/.config/anthropic` or the
  owner's own Hugging Face token by path.

**Tools** (ffmpeg, ffprobe, `nvidia-smi`, Windows programs reached through interop) run with the
engine's own environment, which 5.4.2 has already cleared of credentials, plus §1.8.3's cache
variables.

**Credential names.** A variable whose name starts with `VOXPOP_` is never a credential (§1.1.1). Any
other variable is a credential when its name:
- starts with `ANTHROPIC_`, `OPENAI_`, `ELEVENLABS_`, `ELEVEN_`, `XI_`, `GOOGLE_`, `GEMINI_`,
  `GCLOUD_`, `CLOUDSDK_`, `AWS_`, `AZURE_`, `HF_TOKEN` or `HUGGING_FACE_HUB_TOKEN`; or
- ends with `_KEY`, `_TOKEN`, `_SECRET`, `_PASSWORD` or `_CREDENTIALS`.

`hostenv.build()` refuses to return an environment holding a credential name, and the host doesn't
start (`env_not_allowed`, a host start failure, §8).

#### 5.4.6 How keys travel to providers (M2+)

| Provider | Client | The key travels in |
|---|---|---|
| `anthropic` | the official `anthropic` SDK (PLAN §14) | `Anthropic(api_key=…)`, which the SDK sends as `x-api-key`; or the `ant` profile (5.4.2) |
| `openai` | the official `openai` SDK (PLAN §14) | `OpenAI(api_key=…)`, sent as `Authorization: Bearer` |
| `elevenlabs` | VoxPop's REST adapter over httpx | the `xi-api-key` header |
| `google` | VoxPop's REST adapter over httpx | the `X-Goog-Api-Key` header, never `?key=` (ChapterStream's `backend/services/google_tts.py:115-121` puts it in the query) |

- No URL VoxPop builds carries a key, token or signature.
- *Decided here:* REST adapters for ElevenLabs and Google keep the key header under VoxPop's control
  and let mocks replay at the HTTP layer.

### 5.5 Paid calls

(§0 rule 8; PLAN §2 rule 7, §9.5, §14, §19.5)

#### 5.5.1 Terms

| Term | Meaning |
|---|---|
| Paid provider | `anthropic`, `openai`, `elevenlabs` or `google` |
| Paid call | one request to a paid provider's API. *Billable* if it can be charged: a synthesis, a Messages or Responses call, a batch, a voice clone, a probe. *Free* otherwise: listing voices or models, ElevenLabs' history, a batch's status |
| Paid run | one owner action that makes billable calls: a Booth line, a re-take, a chapter or book render on a cloud engine, "Prepare script", a Lab run, a probe, a canary or a cloud clone |
| Run scope | `line`, `chapter`, `book`, `stage` (an LLM stage over a book), `lab_run`, `probe`, `canary` or `voice_upload` |
| Budget scope | the run's project, or `studio`: the monthly studio budget for the Booth and the Lab (PLAN §2 rule 7) |

#### 5.5.2 Modes and the guard (M0)

| Process | Paid SDK constructors and VoxPop's live provider adapters | Key file | Provider modes |
|---|---|---|---|
| T0 tests (§9) | raise `PaidCallRefused` | never opened | `mock` only |
| `--fake` | raise | `disabled` | `mock` only |
| `--dev-no-auth` | raise | `disabled` | `mock` only |
| Real | allowed, through the guard | opened | `mock` (the default) or `live`, per provider |

- `PaidCallRefused` carries the code `refused_in_mode`. M0's fault test 9 checks it (§9; PLAN §15).
- **The guard** (`paid/guard.py`) is installed before the engine serves its first request. In tests,
  fake mode and dev mode it replaces the constructor of every class in `GUARDED` (from M2:
  `anthropic.Anthropic`, `anthropic.AsyncAnthropic`, `openai.OpenAI`, `openai.AsyncOpenAI`) with one
  that raises, for each package that is importable. VoxPop's own adapters call
  `guard.check(provider)` in their constructors. A T0 test fails if a package on the guard's
  `PAID_PACKAGES` list appears in `control`'s lock without its client classes in `GUARDED`.
- **Provider mode** is the setting `paid_mode_<provider>` (§6.7), `mock` by default. Only the owner
  sets `live`, in Settings, once PLAN §19.5 is answered; VoxPop never sets it. Setting it needs real
  mode (else 409 `refused_in_mode`) and a credential for that provider (else 409 `key_missing`).
- **Mock adapters** never construct an SDK client or open a connection, so they run in every mode.
  LLM mocks answer from fixtures (5.5.8); TTS mocks answer with the fake TTS's voiced audio (§9) in
  the provider's response shape. Everything a mock makes is recorded as mock (§12), and can never
  pass a delivery check (§13).

#### 5.5.3 Estimates (M2; the Booth and Lab in M4b)

Every paid run is estimated before it starts, and a single line's estimate shows on its button
(PLAN §2 rule 7, §4.3). One route estimates both waits and costs (§6.12).
- Each cost line is `{"provider", "model", "basis", "units", "price_per_million_usd_micro",
  "free_units", "retries_included", "low_usd_micro", "high_usd_micro"}`. `basis` is `characters`,
  `utf8_bytes`, `input_tokens` or `output_tokens`; prices are integers per million units, so they
  stay exact in millionths of a dollar (§1.4.1).
- `high` includes the run's retry cap (5.5.6) and, for Claude calls with fallbacks on, the fallback
  model's price (5.5.7).
- **Prices** live in `engine/voxpop_engine/paid/prices.json` (schema 1): list prices per provider and
  model, each with its source URL and an `as_of` date, taken from PLAN §7 and §14 and
  `docs/research/2026-12-04-cloud-tts-and-enhancement.md`. The owner's plan rates (PLAN §19.5)
  override them in Settings (`price_overrides`, §6.7). Every estimate names its price source and date.
- **Google's free allowance** is counted per voice family per calendar month from the spend ledger:
  1M characters for Chirp 3 HD, Neural2 and Studio, and 4M for WaveNet and Standard (the research
  note's table). An estimate prices only the units beyond what's left. *Decided here:* months are UTC
  months (§1.3). Google's billing month may turn over at a different hour, so near a month's edge the
  meter may be a few hours out, and it says so.
- A local engine's estimate has `cost: null`.

#### 5.5.4 Confirmation (M2)

A run asks before it starts when any of these reasons holds:

| Reason | Holds when | From |
|---|---|---|
| `threshold_unset` | `paid_confirm_threshold_usd_micro` is null, which is the default | PLAN §2 rule 7, §19.5 |
| `over_threshold` | the run's `high_usd_micro` exceeds the threshold | PLAN §2 rule 7 |
| `chapter_scale`, `book_scale` | the run's scope is a chapter or a book | PLAN §2 rule 7 |
| `probe` | a kit probe on a paid engine | PLAN §7 |
| `canary` | a cloud canary | PLAN §13.7 |
| `voice_upload` | the run sends the owner's voice to a provider | PLAN §8 |

- **Confirming** means sending the same action again with `"confirm": {"estimate_id": "…"}` (§6.12).
  The engine accepts an estimate once. It must exist, be under 10 minutes old and be unused, and its
  `action_sha256` must equal the SHA-256 of the action's canonical JSON (§1.4.3) without the
  `confirm` field. Otherwise 409 `estimate_invalid`.
- If, when the run starts, its high cost exceeds the confirmed estimate's, it asks again: 409
  `confirmation_required`, with a fresh estimate in `details`. During a run, a send that would take
  its spend past the confirmed high stops the run and asks again.
- The same rules apply in mock mode, so the whole flow is exercised before any real call.
- *Decided here:* a confirmation is one-shot and bound to the exact action, so it can't be replayed
  for another or a larger run. While the threshold is unset, this gives the review's one-shot
  approval for every real call (review §5.1 item 19).

#### 5.5.5 Budgets and spend (M2)

- Every paid run counts against one budget: its project's, or the studio's for the Booth and the
  Lab. A scope with no budget refuses paid runs (409 `budget_missing`). *Decided here:* PLAN §19.5
  leaves the caps open, so no budget means no spend.
- A budget is a hard cap, `cap_usd_micro`. The studio budget restarts each UTC month; a project's
  never restarts.
- **At send time** (PLAN §9.5):
  1. Before each billable call, the guard appends a `reserved` spend entry for the call's high cost
     and commits it (§12's database is `synchronous=FULL`). If it doesn't fit what's left of the
     budget, nothing is sent, and the run pauses with `budget_exceeded`.
  2. When the response arrives, a settling entry records the actual units and cost, priced at the
     model that served the call (5.5.7): `charged`; or `failed` at cost 0 when the provider refused
     the request before processing it (HTTP 400, 401, 403, 404, 422 or 429); or `unknown` after a
     timeout, a 5xx or a dropped connection.
  3. An `unknown` call is never re-sent automatically: its item waits in "check before re-sending"
     for the owner. For ElevenLabs the engine first looks for the request in the provider's history
     (a free call), and takes the audio from there when it's found (M4b).
- Re-sends after an infrastructure failure or a restart count exactly like first sends. After a
  crash, every `reserved` entry without a settling entry is settled as `unknown` at start-up.
- The ledger is append-only: a reservation and the entry that settles it, never an update or a
  delete. Each entry records the provider, the requested and serving models, the provider's request
  ids, units, cost, mode, budget scope, run, estimate and time. The table is §12's, in a later
  migration.
- **Mock spend is kept apart.** Each budget totals real and mock spend separately, a check uses the
  total for the current mode, and the meter labels mock spend "mock".
- **The spend meter** (the status chip's popover and Settings, PLAN §4.2) shows month-to-date spend
  per provider and per budget, and Google's free characters left per family: amber at 80% and red at
  100% of the allowance (Serially's meter; §18 draws it). It is read with `GET /api/v1/spend` and
  pushed as `spend` (§7.3).

#### 5.5.6 Retries on paid engines

- Caps (PLAN §9.5): ElevenLabs and Gemini-TTS 1 by default; Google Chirp 3 HD and the legacy families
  0 while the probe classes them deterministic, and 1 for a family it classes non-deterministic. An
  engine whose capability manifest (§8) classes it deterministic is never retried automatically
  (PLAN §10 item 8).
- The guard refuses a send beyond the cap (`retry_cap_reached`), and the line goes to Review (§12).
- Every retry is a send, counted as 5.5.5 says.

#### 5.5.7 LLM calls (M2+)

(PLAN §14; review §5.2, "The LLM layer")
- **Router.** A provider registry, model and effort per stage, and a usage and cost log. Defaults:
  Claude Opus 5.5 (`claude-opus-5-5`) with effort set explicitly for every stage, because Opus 5.5
  defaults to medium; prompt caching for book context; the Batches API for whole-book passes. GPT is
  selectable per stage. Per-stage model and effort are advanced settings (`llm_stages`, §6.7).
- **Server-side fallbacks** (a beta, labelled so in the UI): only on interactive, non-batch Claude
  calls, sending `fallbacks: "default"` with the beta header `server-side-fallback-2026-07-01`;
  never on Batches API requests, which reject it with HTTP 400.
- **Recording.** Every call records the requested model, `response.model`, and any
  `fallback_message` entries in `usage.iterations`. Calls in the following hour can go to the
  fallback model with no fallback block, so a switch is detected by comparing `response.model` with
  the requested model. The stage's output says "served by <model>". GPT calls record their requested
  and serving models the same way.
- **Pricing.** Estimates, the usage and cost log and the spend meter price each call at the serving
  model's rates; for example $5/$25 per million tokens for an Opus 5 or 4.8 fallback, against $4/$20
  for Opus 5.5.
- **Refused batch items** are stored as `refused (<category>)`. The owner can re-run one as a single
  non-batch call with fallbacks, estimated first.
- The text-prep stages the owner ticks run together after one combined estimate, and one run per
  chapter runs at a time (PLAN §14).

#### 5.5.8 Mocks and record/replay fixtures

Fixtures live in `engine/tests/fixtures/paid/<provider>/<case>.json`:

```json
{"schema": 1, "provider": "google", "case": "chirp3hd-short-line",
 "origin": "hand_made", "recorded_at": null, "approval_ref": null,
 "request": {"method": "POST", "path": "/v1/text:synthesize",
             "headers": {"content-type": "application/json"}, "body": {}},
 "response": {"status": 200, "headers": {"content-type": "application/json"},
              "body": {}, "body_file": null},
 "notes": "Shape from Google's REST reference, not a recording."}
```

- `origin` stays `hand_made` until the owner approves a real call and it is recorded (review §5.1
  item 19). A recording has `origin: "recorded"`, `recorded_at`, and `approval_ref`: the spend entry
  that paid for it.
- Recording drops every auth header and runs 5.4.4 over the whole file. A T0 test scans every
  fixture for 5.4.4's patterns and for the header names `authorization`, `x-api-key`, `xi-api-key`
  and `x-goog-api-key`.
- Google's regression passages run against recorded responses unless the owner approves a real call
  (PLAN §15, M4). The LLM stages' coverage and insertion checks run offline, on fixtures (PLAN §14).

### 5.6 Tests for §5

T0 unless marked (§9).
1. **Request checks.** For each route class and for static files, a wrong `Host`, a foreign `Origin`,
   `Origin: null`, and `Sec-Fetch-Site: cross-site` or `same-site` each give 403, in real and in dev
   mode; `same-origin`, `none` and no header pass.
2. **Credentials.** Each class with no credential, a wrong secret, a stale session or an
   `Authorization` header gives 401. The launcher header opens admin and app routes; a session opens
   app routes only.
3. **Nonces and sessions.** Single use; refused after 120 s (fake clock); a 17th nonce drops the
   oldest; a 65th session forgets the oldest; an engine restart ends every session.
4. **Launch token.** The vector of 5.3.2 (the launcher's `--selftest` checks it too, §4); `null` in
   dev mode; never on stdout.
5. **Dev mode.** Refused on ports 8680–8685, with `--launcher-stdin` and with `--bind-wsl-ip`; a
   planted key file stays unopened; paid constructors raise.
6. **Headers.** 5.2's headers on a JSON response, an error, audio, the event stream and `index.html`;
   no `Access-Control-*` header; `ui/dist/index.html` holds no inline script.
7. **Planted key.** With a test key in a temporary key file, cause an unexpected error, a provider
   adapter error with the key in its URL and header, a worker error and a notice. Neither the log,
   the error bodies, the event stream, the database file, its backup nor the incident note contains
   the key or a 5.4.4 match.
8. **Environment.** With `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `HF_TOKEN` and `FOO_SECRET` set, the
   engine's environment loses all four, with one WARNING naming them, and `hostenv.build()` returns
   only allowlisted names. A credential name slipped into §14's settings makes the build refuse.
9. **Key file (M2).** Modes 0700 and 0600 after a save. An `insecure` and an `unreadable` file aren't
   loaded, and are replaced as 5.4.1 says. A save is atomic: a write killed part-way leaves the old
   file or the new one, never a mix.
10. **Paid guard (M0 fault test 9).** In T0, fake mode and dev mode, constructing each `GUARDED`
    class and each VoxPop adapter raises `PaidCallRefused`, and `paid_mode_*` can't be set to `live`.
11. **M2.** Estimate, confirm, run; a used, an expired and a mismatched estimate are refused;
    reservation, settlement, and `unknown` after a simulated crash; real and mock totals kept apart;
    the Google allowance across a month boundary; fallback detection from recorded `response.model`
    values.

## 6. HTTP API v1

The engine's HTTP API serves the UI, the launcher and, later, outside clients such as ChapterStream
(PLAN §1, §5.1, §19.7). It adapts LyreBird's `app.py`. It keeps the error model, `_Body` with
`extra="forbid"`, Range handling, `Engine` and `build_engine`, and the session, admin, settings,
GPU, event and static-file routes; it replaces the job, batch and prompt routes, and reshapes the
take routes (reuse note §2.1). M0 builds every route marked M0 in 6.4. The rest are fixed here as
shapes, so later milestones only add to them (§1.6).

### 6.1 Versions and documentation

- The API is version `1.0` at M0. Every route except `GET /api/health` lives under `/api/v1/`
  (§1.6).
- A minor version only adds (§1.6). Each milestone that adds routes, fields or events bumps the minor
  version and adds a row here:

| Version | Milestone | Date | Change |
|---|---|---|---|
| 1.0 | M0 | 2026-12-08 (draft) | First version: the routes marked M0 in 6.4 and the events marked M0 in §7.3 |

- **Documentation.** This section and §7 are the contract. `tools/export_openapi.py` writes
  `docs/api/openapi-v1.json` (OpenAPI 3.1) from the app, and a T0 test regenerates it and fails on
  any difference, so the file can't drift from the code. FastAPI's own documentation routes stay off
  (LyreBird `app.py:667-668`). *Decided here:* a checked-in OpenAPI file gives an outside client a
  machine-readable contract without serving one more route.

### 6.2 Requests and responses

| Topic | Rule |
|---|---|
| Transport | HTTP/1.1 on 5.2's listeners; no TLS, no compression, no WebSocket (uvicorn `ws="none"`, LyreBird `__main__.py:265-267`) |
| Request bodies | `Content-Type: application/json`, optionally with `charset=utf-8`, else 415 `unsupported_media_type`; at most 1 MiB, else 413 `too_large`; a JSON object; unknown fields refused (§1.4.2). Upload routes (M1a+) state their own type and limit |
| Query parameters | only those documented for the route, else 400 `bad_request`; booleans are `true` or `false`; integers are base 10 |
| Path ids | §1.2.1: a malformed id, or one with the wrong prefix, is 404 `not_found`. Registry keys in paths follow §1.1.3 |
| Success bodies | JSON (`application/json; charset=utf-8`), except audio and the event stream. Every success body is an object that names what it holds: `{"take": {…}}`, `{"work": {…}}`, `{"takes": […], "next_cursor": …, "total": …}`. No 204 responses |
| Status codes | 200 for reads and for changes made at once; 201 for a record created at once (later routes); 202 when the effect is queued or completes in the background |
| Lists | `limit` from 1 to 500 (default 100) and `cursor`, the opaque string from the previous page's `next_cursor`. `next_cursor` is null on the last page. A list never stops silently (LyreBird's `GET /api/jobs` stopped at 1,000 rows; reuse note §3.6). `total` where the route documents it |
| Errors | §1.5, with 6.3's codes |
| Caching | JSON bodies and errors carry `Cache-Control: no-store`; audio as 6.10 says; static files as 6.15 says |
| Times and units | §1.3, §1.4 |
| Shutting down | once shutdown begins, every route except `GET /api/health` and `/api/v1/admin/*` answers 503 `unavailable`, and open event streams get `bye` (§7.3) |
| Handlers | run on the event loop; blocking work (ffmpeg, hashing, interop) runs in threads (LyreBird `app.py:4-7`) |

### 6.3 Error codes of §5–§7

The generic codes are §1.5.2's. These belong to this part of the spec, and each names exactly one
HTTP status.

| HTTP | `error` | When | `details` |
|---|---|---|---|
| 400 | `text_too_long` | a line's text is longer than its model allows | `{"limit_chars": int, "chars": int}` |
| 400 | `param_not_supported` | a setting the engine doesn't honour (§0 rule 12; §8) | `{"engine_key": str, "param": str}` |
| 409 | `engine_unavailable` | the engine isn't installed, or its health check failed (§14) | `{"engine_key": str, "health": {…}}` |
| 409 | `switch_needed` | the line needs a host switch (PLAN §6 Rule 2) and `when` wasn't given | `{"estimate": {…}}` |
| 409 | `refused_in_mode` | fake or dev mode refuses this action (keys, live paid mode) | `{"mode": "fake" or "dev"}` |
| 409 | `key_missing` | M2: a provider set to `live` has no credential | `{"provider": str}` |
| 409 | `key_store_unavailable` | M2: the key file is `insecure`, `unreadable` or `disabled` (5.4.1) | `{"state": str}` |
| 409 | `confirmation_required` | M2: the action needs a confirmed estimate (5.5.4) | `{"estimate": {…}}` |
| 409 | `estimate_invalid` | M2: the estimate is unknown, expired, used, or for a different action | `{}` |
| 409 | `budget_missing` | M2: the run's scope has no budget (5.5.5) | `{"scope": str}` |
| 409 | `budget_exceeded` | M2: the cost doesn't fit what's left of the budget | `{"budget": {…}}` |
| 415 | `unsupported_media_type` | the body's type isn't the one the route takes | `{"expected": str}` |
| 503 | `too_many_streams` | a 17th event stream was opened (§7.1) | `{"limit": 16}` |

- Work-item and host errors (`retry_cap_reached`, `env_not_allowed`, and §8's and §10's codes) reach
  clients inside views, as `work_item.error` or a line's `last_error` (6.16), never as HTTP errors.
- Only VoxPop's own exception types map to these codes; anything else is a 500 (5.4.4).

### 6.4 Route index

Class is 5.3.4's. M is the milestone that builds the route.

| Method | Path | Class | M | Purpose |
|---|---|---|---|---|
| GET, HEAD | `/api/health` | public | M0 | liveness, versions, launch token (6.5) |
| POST | `/api/v1/session` | public | M0 | nonce → session cookie (6.5) |
| POST | `/api/v1/admin/nonces` | admin | M0 | register a window's nonce (6.6) |
| GET | `/api/v1/admin/status` | admin | M0 | tray status, drain bound, alerts |
| POST | `/api/v1/admin/host` | admin | M0 | Windows RAM figures |
| POST | `/api/v1/admin/power` | admin | M0 | Windows suspend and resume |
| POST | `/api/v1/admin/queue` | admin | M0 | pause or resume from the tray |
| POST | `/api/v1/admin/unload` | admin | M0 | unload idle models from the tray |
| POST | `/api/v1/admin/shutdown` | admin | M0 | drain, then exit |
| GET | `/api/v1/state` | app | M0 | everything the UI needs to start (6.7) |
| GET, PATCH | `/api/v1/settings` | app | M0 | settings |
| GET | `/api/v1/engines` | app | M0 | the engine catalogue (6.8) |
| GET | `/api/v1/engines/{engine_key}` | app | M0 | one engine |
| POST | `/api/v1/engines/{engine_key}/check` | app | M0 | run its health check |
| POST | `/api/v1/booth/segments` | app | M0 | perform a line (6.9) |
| GET | `/api/v1/booth/segments` | app | M0 | recent Booth lines |
| GET | `/api/v1/segments/{segment_id}` | app | M0 | one line |
| GET | `/api/v1/segments/{segment_id}/takes` | app | M0 | its takes |
| POST | `/api/v1/segments/{segment_id}/renders` | app | M1a | another take of a line |
| POST | `/api/v1/segments/{segment_id}/circle` | app | M1a | circle a take |
| GET | `/api/v1/takes/{take_id}` | app | M0 | one take with its provenance (6.10) |
| GET, HEAD | `/api/v1/takes/{take_id}/audio` | app | M0 | the take's FLAC, with Range |
| GET, HEAD | `/api/v1/takes/{take_id}/preview` | app | M1a | the take through the default delivery preset |
| GET | `/api/v1/takes/{take_id}/peaks` | app | M1a | waveform peaks |
| GET | `/api/v1/queue` | app | M0 | the work summary (6.9) |
| POST | `/api/v1/queue/pause` | app | M0 | stop admitting work |
| POST | `/api/v1/queue/resume` | app | M0 | admit work again |
| GET | `/api/v1/work-items/{work_item_id}` | app | M0 | one work item |
| POST | `/api/v1/work-items/{work_item_id}/cancel` | app | M0 | cancel at the next boundary |
| GET | `/api/v1/work-items` | app | M1b | list work items |
| POST | `/api/v1/work-items/{work_item_id}/resend-decision` | app | M4b | answer "check before re-sending" |
| GET | `/api/v1/gpu` | app | M0 | GPU status (6.11) |
| POST | `/api/v1/gpu/unload` | app | M0 | unload idle models now |
| POST | `/api/v1/gpu/lane/resume` | app | M0 | resume a paused GPU lane |
| POST | `/api/v1/gpu/guard/check` | app | M0 | run the foreign-GPU guard now |
| POST | `/api/v1/gpu/guard/decisions` | app | M0 | wait for an app, or proceed beside it (unproven) |
| POST | `/api/v1/hosts/{host_key}/decision` | app | M0 | keep waiting for a hung host, or stop it |
| GET | `/api/v1/incidents` | app | M0 | incidents |
| GET | `/api/v1/incidents/{incident_id}` | app | M0 | one incident |
| POST | `/api/v1/incidents/{incident_id}/reveal` | app | M0 | open its folder in Explorer |
| GET | `/api/v1/events` | app | M0 | the event stream (§7) |
| PUT | `/api/v1/events/streams/{stream_id}/topics` | app | M0 | choose a stream's topics (§7.2) |
| POST | `/api/v1/estimates` | app | M1a (waits), M2 (costs) | what an action would wait for and cost (6.12) |
| GET | `/api/v1/settings/keys` | app | M2 | key status (6.13) |
| PUT, DELETE | `/api/v1/settings/keys/{provider}` | app | M2 | set or remove a key |
| GET | `/api/v1/spend` | app | M2 | the spend meter |
| GET | `/api/v1/budgets` | app | M2 | budgets |
| PUT | `/api/v1/budgets/{scope}` | app | M2 | set a budget: `studio` or a project id |

6.14 lists the route families that later milestones add.

### 6.5 Public routes

**`GET /api/health`** (also `HEAD`) needs no credential, makes no database query, does no GPU work
and answers within 100 ms.

```json
{"ok": true, "app": "voxpop", "version": "0.0.1", "state": "ready",
 "api": [{"major": 1, "version": "1.0", "base": "/api/v1"}],
 "launch_token": "k4TgV8sg9kdyIwh6qDSzVA"}
```

- `state` is `ready` or `stopping`, and `ok` is true only when `state` is `ready`. The status is
  always 200, so the launcher can read it while the engine stops.
- `api` lists every major version served, each with its current minor version (§1.6).
- `launch_token` is 5.3.2's, or `null` in dev mode.
- It gains no field without a minor version, and never carries a secret. (LyreBird's is `{"ok",
  "app", "version"}`, `app.py:692-694`.)

**`POST /api/v1/session`** `{"nonce": str}` → 200 `{"ok": true}` with the cookie, or 401
`unauthorized` (5.3.3).

### 6.6 Launcher routes

All of them need `X-VP-Launcher` (5.3.4), and they keep answering while the engine shuts down.

| Route | Body | Answer |
|---|---|---|
| `POST /api/v1/admin/nonces` | `{"nonce": str}`, in 5.3.1's format | 200 `{"ok": true, "expires_in_s": 120}`; 400 for a bad format |
| `GET /api/v1/admin/status` | — | 200 `{"status": AdminStatus}` |
| `POST /api/v1/admin/host` | `{"win_free_ram_mb": int, "win_total_ram_mb": int}`, sent about every 5 s | 200 `{"ok": true}`; §10 may pause admission when Windows runs short |
| `POST /api/v1/admin/power` | `{"event": "suspend"}` or `{"event": "resume"}` | 202 `{"work": WorkSummary}`. Suspend stops admission at the next segment boundary; after resume, a canary must pass in a fresh host before work continues (PLAN §6 Rule 5; §10) |
| `POST /api/v1/admin/queue` | `{"action": "pause"}` or `{"action": "resume"}` | 200 `{"work": WorkSummary}` |
| `POST /api/v1/admin/unload` | `{}` | 202 `{"gpu": GpuStatus}`: idle hosts unload; a busy host is never touched (§10) |
| `POST /api/v1/admin/shutdown` | `{"mode": "graceful"}` or `{"mode": "session_ending"}` | 202 `{"ok": true, "drain": Drain}`, then the engine drains (§10) and exits (§4). The launcher sends `session_ending` when Windows logs off or shuts down, the only case that cuts the drain short (PLAN §6 Rule 5) |

**AdminStatus** is built from in-memory state only, never a database query, because the launcher
polls it every 2 s (reuse note §3.6):

```json
{"ui_clients": 1, "busy": true, "close_behaviour": "keep_running",
 "tooltip": "Performing a line · 1 left",
 "work": {"paused": false, "paused_reason": null, "left": 1, "eta_s": 4.2},
 "gpu": {"lane_state": "running", "voxpop_vram_mb": 4600,
         "device_used_mb": 14540, "device_total_mb": 32607},
 "drain": {"leased_sections": 1, "bound_s": 42.0},
 "alerts": []}
```

| Field | Meaning |
|---|---|
| `ui_clients` | open event streams opened with a session cookie (LyreBird's window-closed signal, `app.py:715-720`) |
| `busy` | any work item queued or running in any lane, or a leased section in flight. With `close_behaviour`, it decides what closing the window does (§4) |
| `tooltip` | at most 63 characters, in the status chip's words (§18) |
| `work.left` | work items queued or running |
| `gpu.lane_state` | the GPU lane's state (§10) |
| `drain` | `leased_sections`: leased GPU sections in flight; `bound_s`: the largest expected-time bound (§8's `ready`) among their hosts, or null. §4's quit chain waits up to it |
| `alerts` | AlertView list, newest first (§7.7) |

### 6.7 State and settings

**`GET /api/v1/state`** → 200 `{"state": StateView}`. The UI reads it at start, and the same object
arrives in every `hello` (§7.3).

| Field | Type | Meaning |
|---|---|---|
| `app` | `"voxpop"` | |
| `version` | string | `config.VERSION` (§1.6) |
| `api_version` | `"1.0"` | |
| `fake` | bool | the engine runs `--fake` |
| `auth` | `"launcher"` or `"dev_no_auth"` | 5.3.5 |
| `settings` | Settings | below |
| `work` | WorkSummary | 6.16 |
| `gpu` | GpuStatus | 6.16 |
| `engines` | list of EngineView | 6.8 |
| `chapters` | list of `chapter.progress` payloads (§7.3) | M1b: chapters with queued or running work; `[]` before |
| `spend` | SpendView or null | M2; null before |

**`GET /api/v1/settings`** → 200 `{"settings": Settings}`. **`PATCH /api/v1/settings`** takes an
object of the settings to change and applies all of it or none (LyreBird `db.update_settings`,
`db.py:692-712`). It answers 200 `{"settings": Settings}` and publishes `settings` (§7.3). An unknown
key, a bad value or a read-only key is 400 `bad_request` with `details.field`. A stored value that no
longer validates is logged and read as its default (LyreBird `db.py:675-690`). Settings hold no
secret, and no key can be set through them (5.4.3). Their table is §12's.

| Key | Type and range | Default | Meaning (owner) | M |
|---|---|---|---|---|
| `close_behaviour` | `keep_running`, `pause_quit` or `ask` | `keep_running` | what closing the window does while work runs (§4; LyreBird `config.py:340`) | M0 |
| `idle_unload_s` | int, 60–86400 | 600 | seconds before an idle model unloads and its host exits (PLAN §6 Rule 3; §10). LyreBird's `idle_unload_min` becomes seconds (§1.4.1); the UI shows minutes | M0 |
| `notify_desktop` | bool | `true` | Chrome notifications for alerts while the window is hidden (§7.7) | M0 |
| `nq_placement` | `cpu` or `gpu` | `cpu` | where the one NQ judge runs, for every engine (PLAN §6 Rule 2; §16). A change is a change of judge (§16) | M0 |
| `gpu_guard_decisions` | object: app key → `wait` or `proceed_unproven` | `{}` | the per-app choice beside another app's models (PLAN §6 Rule 4; §10). Read-only here; changed by `POST /api/v1/gpu/guard/decisions` | M0 |
| `keep_models_loaded` | bool | `false` | Tier 2 (PLAN §6 Rule 2; §10). `true` is refused (409 `conflict`) until a host pair has passed the residency probe | M4a |
| `library_root_win` | a Windows path on a local drive | `C:\Users\david\Music\VoxPop` | the library root, the only path a client may send (§1.8.6, §1.8.8, §13) | M1b |
| `paid_mode_anthropic`, `paid_mode_openai`, `paid_mode_elevenlabs`, `paid_mode_google` | `mock` or `live` | `mock` | 5.5.2 | M2 (Claude, GPT); M4b (ElevenLabs, Google) |
| `paid_confirm_threshold_usd_micro` | int ≥ 0, or null | null | 5.5.4: null means every paid run asks | M2 |
| `price_overrides` | object: provider → model → prices | `{}` | the owner's plan rates (5.5.3) | M2 |
| `llm_stages` | object: stage → `{"provider", "model", "effort"}` | 5.5.7's defaults | per-stage model and effort, under Advanced (PLAN §14) | M2 |

- Other sections may add keys (§18's UI preferences, for example) through a minor version. A key and
  its default never change meaning within v1.

### 6.8 Engines

- **`GET /api/v1/engines`** → 200 `{"engines": [EngineView]}`, in a fixed order: the default
  narrator engine first (PLAN §7), then other local engines, then cloud engines.
- **`GET /api/v1/engines/{engine_key}`** → 200 `{"engine": EngineView}`.
- **`POST /api/v1/engines/{engine_key}/check`** takes `{}` and answers 202 `{"engine": EngineView}`.
  The health check runs in the background and never touches the GPU (§14); its result arrives as an
  `engine` event (§7.3).

**EngineView.** Fields come from the registry, the capability manifest and the health check, as the
last column shows.

| Field | Type | Meaning |
|---|---|---|
| `key`, `label` | key, string | §1.1.4; the name people read |
| `kind` | `local`, `served` or `cloud` | a host engine, a supervised server such as ZONOS3's (§8, §10), or a cloud API |
| `host_key`, `env_key` | keys or null | null for cloud engines (§1.1.4, §14) |
| `licence_class` | `production`, `conditional` or `evaluation_only` | shown as "Commercial use OK", "Conditions apply" or "Testing only" (PLAN §7) |
| `pilot` | `baseline`, `not_yet_piloted` or `piloted` | PLAN §7, §13.5 |
| `fake` | bool | a fake host stands in (§9) |
| `installed` | bool | its environment exists (§14); always true for cloud engines |
| `health` | `{"state", "reason", "checked_at", "running"}` | `state` is `pass`, `fail` or `not_run` (§1.5.4). A cloud engine passes when its key is set, with no paid call (PLAN §7) |
| `models` | list of `{"key", "label", "model_rev", "default", "lab_only", "max_chars", "sample_rate"}` | §1.1.4, §15; `lab_only` models are refused outside the Lab (PLAN §19.15) |
| `presets` | list of `{"key", "label"}` | the engine's preset voices (§8, §15) |
| `params` | list of ParamSpec | ParamSpec v1 (§8) |
| `capabilities` | object or null | the capability manifest (§8, §17), null before any probe; it says which params have a measured effect |
| `install` | `{"size_bytes", "expected_s", "notes"}` or null | M1b: the first-run checklist's "Install · size · time" (PLAN §4.4) |
| `paid` | `{"provider", "mode", "key_set"}` or null | M4b, cloud engines only (5.5.2) |

### 6.9 Performing a line (the M0 slice)

(PLAN §15, M0 "Done when")

```
POST /api/v1/booth/segments
  → one Booth line and one generate work item, in one transaction; 202
  → the arbiter (§10): lease, foreign-GPU guard, admission
  → the TTS host (the fake host in M0; §8, §9) writes a float32 WAV
  → the engine checks it and encodes FLAC (§8, §13)
  → the take row, with its provenance (§12, §13) → event `take`
  → a check work item → the NQ worker (§16) → the verdict on the take → event `take`
  → the UI plays GET /api/v1/takes/{take_id}/audio
```

**`POST /api/v1/booth/segments`** performs a new line in the Booth (PLAN §4.2).

```json
{"text": "You'll miss the last boat, said Ada.",
 "engine_key": "chatterbox", "model_key": "chatterbox-en",
 "voice": {"preset": "default"},
 "params": {}, "seed": null, "when": null, "fault": null, "confirm": null}
```

| Field | Required | Rule | Error |
|---|---|---|---|
| `text` | yes | NFC-normalised and stored exactly as typed (§0 rule 5); at least one non-space character; at most the model's `max_chars` (6.8; parity's is 350, PLAN §9.4), counted as §1.4.1 says | 400 `bad_request`; 400 `text_too_long` |
| `engine_key` | yes | an engine of `GET /api/v1/engines`, installed, and whose health isn't `fail` | 400 `bad_request`; 409 `engine_unavailable` |
| `model_key` | no | one of that engine's models, not `lab_only`; by default its default model | 400 `bad_request` |
| `voice` | yes | an object with exactly one of `preset` (a key from the engine's `presets`) or `voice_id` (a `v_` id, from M1a) | 400 `bad_request` |
| `params` | no | only params the engine honours: in its ParamSpec, and shown by its capability manifest to have a measurable effect (§0 rule 12; §8). Values follow the ParamSpec; missing ones take its defaults | 400 `param_not_supported`; 400 `bad_request` |
| `seed` | no | an integer in the engine's seed range (§8), or null for the seed schedule (§8) | 400 `bad_request` |
| `when` | no | `now`, `after_chapter` or `queue`. Needed only when the line needs a host switch under Tier 1, and then required (PLAN §6 Rule 2, §9.5) | 409 `switch_needed` |
| `fault` | no | §9's fault field; accepted only when the engine runs `--fake` | 400 `bad_request` |
| `confirm` | no | M4b, paid engines: `{"estimate_id": str}` (5.5.4) | 409 `confirmation_required`; 409 `estimate_invalid` |

→ 202 `{"segment": SegmentView, "work_item": WorkItemView}`: the line, and its `generate` work item
at `interactive` priority, because Booth previews jump the queue (PLAN §9.5; §10).
- Events, in this order: `segments.delta` on topic `booth`; `work_item` events as the item moves; the
  `take` event once the take exists, before the `work_item` event that marks the item done; then the
  `check` item's `work_item` events, and a second `take` event carrying the NQ verdict (§7.3, §7.4).
- In M0 a fake host makes the take (§9), and its view says so (`fake: true`, 6.16).

**`GET /api/v1/booth/segments`** (`limit`, `cursor`) → 200 `{"segments": [SegmentView],
"next_cursor": …, "total": int}`, newest first.

**`GET /api/v1/segments/{segment_id}`** → 200 `{"segment": SegmentView}`.

**`GET /api/v1/segments/{segment_id}/takes`** (`limit`, `cursor`) → 200 `{"takes": [TakeView],
"next_cursor": …, "total": int}`, newest first.

**`POST /api/v1/segments/{segment_id}/renders`** (M1a) takes the same body without `text`; omitted
fields take the line's current recipe. → 202 `{"segment", "work_item"}`.

**`POST /api/v1/segments/{segment_id}/circle`** (M1a) `{"take_id": str}` → 200 `{"segment"}`. A
take of another line is 400 `bad_request`.

**`GET /api/v1/queue`** → 200 `{"work": WorkSummary}`. **`POST /api/v1/queue/pause`** and
**`POST /api/v1/queue/resume`** take `{}` and answer 200 `{"work": WorkSummary}`. Pausing stops
admission; running items finish their current section (§10). After a restart the queue comes back
paused, and resuming is the owner's action (PLAN §9.5).

**`GET /api/v1/work-items/{work_item_id}`** → 200 `{"work_item": WorkItemView}`.
**`POST /api/v1/work-items/{work_item_id}/cancel`** takes `{}` and answers 202
`{"work_item": WorkItemView}`. The cancel takes effect at the next segment boundary, or sooner
through an engine's per-step hook, and never kills a host (PLAN §6 Rule 5; §10). An item already
finished is 409 `conflict`.

### 6.10 Takes and audio

**`GET /api/v1/takes/{take_id}`** → 200 `{"take": TakeView}` (6.16).

**`GET /api/v1/takes/{take_id}/audio`** (also `HEAD`) serves the take's stored FLAC byte for byte,
streamed from its file (§13), never from a copy in memory.

| Item | Rule |
|---|---|
| Type | `audio/flac` |
| Headers | `Accept-Ranges: bytes`; `Content-Length`; `ETag: "<the take's audio_sha256>"`; `Cache-Control: private, max-age=31536000, immutable`, because a take's audio never changes; `Content-Disposition: inline; filename="<take id>.flac"` |
| Range | one range, `bytes=a-b`, `bytes=a-` or `bytes=-n`, gives 206 with `Content-Range: bytes a-b/size`. Several ranges, or a header that isn't `bytes=`, are ignored and the whole file is sent (RFC 9110; LyreBird `app.py:495-519`). A range starting past the end, or an empty suffix, gives 416 `range_not_satisfiable` with `Content-Range: bytes */size` |
| `If-Range` | honoured only when it equals the ETag; otherwise the whole file is sent |
| `If-None-Match` | equal to the ETag → 304 |
| Missing file | 404 `file_missing`, and the take's `audio_state` becomes `missing` (§13's reconcile) |

- *Decided here:* the M0 UI plays `/audio` and labels it "take (unmastered)": an audition other than
  the default preset, labelled as such (§0 rule 13). From M1a the Booth plays `/preview`, which runs
  the take through the code and settings of the default delivery preset (§0 rule 13), cached, and
  served with the same Range rules. (LyreBird peak-normalises each preview to its own default export
  preset, `audio.py:206-224`, which would make a narration's level jump from line to line; reuse note
  §3.7.)
- Chapter-length audio (M1b) is served from its file with the same rules, never from memory (reuse
  note §2.1: LyreBird's 96 MB in-memory preview cache can't hold it).

### 6.11 GPU, hosts, the guard and incidents

| Route | Body | Answer |
|---|---|---|
| `GET /api/v1/gpu` | — | 200 `{"gpu": GpuStatus}` |
| `POST /api/v1/gpu/unload` | `{}` | 202 `{"gpu"}`: idle hosts unload now; a busy host is never touched (§10) |
| `POST /api/v1/gpu/lane/resume` | `{}` | 202 `{"gpu"}`: the GPU lane resumes after a breaker trip or a resume from sleep, and a canary runs first (§10). 409 `conflict` when the lane isn't paused, or is wedged |
| `POST /api/v1/gpu/guard/check` | `{}` | 202 `{"gpu"}`: the foreign-GPU guard samples again (§10) |
| `POST /api/v1/gpu/guard/decisions` | `{"app": str, "decision": "wait" or "proceed_unproven"}` | 200 `{"gpu"}`. `app` is a key from §10's table of other apps. The choice is remembered in `gpu_guard_decisions` and written into later incident notes (PLAN §6 Rule 4; §10) |
| `POST /api/v1/hosts/{host_key}/decision` | `{"decision": "keep_waiting" or "stop"}` | 202 `{"gpu"}`, only for a host in the `hung` state, else 409 `conflict`. What `stop` does is §10's; the UI first warns that it may need a WSL restart, which the owner runs (PLAN §6 Rule 5) |
| `GET /api/v1/incidents` | query: `state` (`open` or `closed`), `limit`, `cursor` | 200 `{"incidents": [IncidentView], "next_cursor", "total"}`, newest first |
| `GET /api/v1/incidents/{incident_id}` | — | 200 `{"incident": IncidentView}` |
| `POST /api/v1/incidents/{incident_id}/reveal` | `{}` | 200 `{"ok": true, "path_win": str}`: opens Explorer at the incident's folder (LyreBird's `interop.reveal_in_explorer`) |

### 6.12 Estimates: waits and costs (M1a; costs from M2)

(PLAN §2 rule 7, §4.3, §6 Rule 2) One route answers "what would this action wait for, and what
would it cost?", so the button can say both before it is pressed.

**`POST /api/v1/estimates`** `{"action": {"type": str, "body": {…}}}` → 200
`{"estimate": Estimate}`. `body` is exactly the body of the action's own route.

| `type` | Route | M |
|---|---|---|
| `booth.perform` | `POST /api/v1/booth/segments` | M1a |
| `segment.render` | `POST /api/v1/segments/{id}/renders`; `body` adds `segment_id` | M1a |
| `chapter.render`, `book.render` | M1b's render routes (6.14) | M1b |
| `script.prepare` | M2's "Prepare script" route | M2 |
| `lab.run` | M4's Lab routes | M4 |
| `engine.probe`, `voice.cloud_clone` | M4b's routes | M4b |
| `canary.run` | M5's route | M5 |

```json
{"estimate": {
  "estimate_id": "est_Jx3fQk9W0aT2bLmN4pQr7s",
  "expires_at": "2026-12-08T18:25:00.000Z",
  "action_type": "booth.perform",
  "action_sha256": "<64 hex>",
  "wait": {"kind": "load", "min_s": 62.0, "max_s": 112.0, "source": "measured",
           "pauses": [], "choices": []},
  "cost": null,
  "needs_confirmation": false,
  "confirmation_reasons": [],
  "blocked": null}}
```

| Field | Meaning |
|---|---|
| `estimate_id` | `est_` followed by 22 base64url characters; held in memory for 10 minutes; single use (5.5.4) |
| `action_sha256` | the SHA-256 of the action's canonical JSON (§1.4.3) without `confirm` |
| `wait.kind` | `none` (ready now), `load` (a host or model must load), `switch` (another host stops first, under Tier 1), `compile` (ZONOS3's first start) or `queue` (behind other work) |
| `wait.min_s`, `wait.max_s` | from the measured per-engine load logs (PLAN §6 Rule 6); null, with `source: "none"`, until something has been measured |
| `wait.pauses` | what the action would pause, e.g. `[{"kind": "render", "project_id": …, "chapter_id": …}]` (PLAN §4.3) |
| `wait.choices` | `["now", "after_chapter", "queue"]` when `kind` is `switch`, else `[]` |
| `cost` | null for local engines; otherwise `{"mode", "lines": [5.5.3's cost lines], "low_usd_micro", "high_usd_micro", "budget": BudgetView, "price_source", "price_as_of"}` |
| `needs_confirmation`, `confirmation_reasons` | 5.5.4 |
| `blocked` | null, or `{"error", "message"}` when the action would be refused now (`budget_missing`, `key_missing`, `engine_unavailable` …), so the button can say why it's disabled |

- The engine evaluates again when the action itself arrives. If the action now needs a confirmation
  it didn't need before, it gets 409 `confirmation_required` with a fresh estimate.
- *Decided here:* one route for waits and costs, because PLAN §4.3 puts both on the same button.
  `estimate_id` is a new kind of identifier (§20).

### 6.13 Keys, spend and budgets (M2)

| Route | Body | Answer |
|---|---|---|
| `GET /api/v1/settings/keys` | — | 200 `{"keys": KeyStatus}` |
| `PUT /api/v1/settings/keys/{provider}` | `{"value": str}`, in 5.4.1's format | 200 `{"keys": KeyStatus}`. 409 `refused_in_mode` in fake or dev mode; 404 for an unknown provider; 400 for a bad value, whose message never quotes it |
| `DELETE /api/v1/settings/keys/{provider}` | — | 200 `{"keys": KeyStatus}` |
| `GET /api/v1/spend` | — | 200 `{"spend": SpendView}` |
| `GET /api/v1/budgets` | — | 200 `{"budgets": [BudgetView]}` |
| `PUT /api/v1/budgets/{scope}` | `{"cap_usd_micro": int ≥ 0, or null to remove the budget}` | 200 `{"budget": BudgetView}`; `scope` is `studio` or a project id |

```json
{"keys": {
  "store": {"state": "ok", "reason": null},
  "providers": [
    {"provider": "anthropic", "label": "Claude", "set": true, "set_at": "2026-12-09T10:00:00.000Z",
     "in_use": "key_file", "ant_profile": "found", "mode": "mock"},
    {"provider": "openai", "label": "GPT", "set": false, "set_at": null,
     "in_use": null, "ant_profile": null, "mode": "mock"}]}}
```

- `in_use` is `key_file`, `ant_profile` or null. `ant_profile` is `found`, `not_found` or
  `unsupported`, and null for providers other than `anthropic` (5.4.2).
- KeyStatus never carries a value, a prefix, a suffix or a length (PLAN §14).
- **SpendView:** `{"month": "2026-12", "providers": [{"provider", "real_usd_micro",
  "mock_usd_micro", "free": [{"family", "limit_chars", "used_chars"}]}], "budgets": [BudgetView]}`.
  `free` lists Google's monthly allowances (5.5.3), and is `[]` for other providers.
- **BudgetView:** `{"scope", "cap_usd_micro", "spent_usd_micro", "reserved_usd_micro",
  "mock_spent_usd_micro", "period"}`, where `period` is `month` (the studio budget) or `project`.

### 6.14 Later route families

Shapes only, so later milestones add to v1 without changing it. Each is specified in full when it is
built, with a row in 6.1's change log.

| Family | Planned paths | M | Owner |
|---|---|---|---|
| Projects and chapters | `/api/v1/projects`, `/api/v1/projects/{id}`, `/api/v1/projects/{id}/chapters`, `/api/v1/chapters/{id}`, `/api/v1/chapters/{id}/segments` (paged), `/api/v1/chapters/{id}/renders` | M1b | §12 |
| Manuscript and lexicon | `/api/v1/projects/{id}/manuscripts`, `/api/v1/lexicon`, `/api/v1/suggestions` | M1b, M2 | PLAN §9.1–9.2 |
| Masters and Review | `/api/v1/renders/{id}`, `/api/v1/renders/{id}/audio` (Range, from the file), `/api/v1/chapters/{id}/flags`, `/api/v1/chapters/{id}/listening`, `/api/v1/chapters/{id}/approve` | M1b–M1c | §12, §13 |
| Voices | `/api/v1/voices`, `/api/v1/voices/{id}`, `/api/v1/voices/{id}/clips` (upload), `/api/v1/voices/{id}/rights` | M1a | §12 |
| Exports and deliveries | `/api/v1/takes/{id}/exports`, `/api/v1/exports/{id}/file`, `/api/v1/projects/{id}/deliveries` | M1a, M2 | §13 |
| Recording | `/api/v1/recording-sessions`, `/api/v1/recordings` (upload) | M3 | §12 |
| Lab | `/api/v1/lab/runs`, `/api/v1/lab/trials`, `/api/v1/listening-copies/{id}/audio` | M4 | PLAN §13 |
| Outside clients | `/api/v1/clients`: the owner issues and revokes tokens | later | 5.3.6 |

- **Uploads** (M1a+) take `multipart/form-data` or a raw `audio/*` body, with a per-route size limit
  (413 `too_large` above it), and are written through §1.8.8's `.part` files.
- **Listening copies** (M4; PLAN §13.3) are served under opaque `o_` ids, and every copy's response
  looks alike: the same type, headers and metadata, no file name, and nothing that reveals the engine
  or its native rate.

### 6.15 Static UI

(LyreBird `app.py:1192-1212`; LyreBird SPEC §10)
- Every path outside `/api/` is served from `ui/dist`, with 5.2's checks and headers.
- `/assets/*` (Vite's hashed files) carry `Cache-Control: public, max-age=31536000, immutable`; every
  other file, `index.html` included, carries `no-cache`.
- A path with no file falls back to `index.html`, unless its last segment has an extension: that is
  404 `not_found`. A method other than `GET` or `HEAD` is 405 `method_not_allowed`.
- A path under `/api/` with no route is 404 `not_found`, in JSON.
- If `ui/dist/index.html` is missing, `/` serves a plain page saying "UI not built — run
  `setup\install.ps1`" (LyreBird `app.py:78-83`).

### 6.16 Views

The JSON views that routes and events share. A view groups §12's columns where that reads better and
drops their `_json` suffixes; each field's column is §12's. Every field is present, null when empty
(§1.4.2). Stored paths are never exposed; a Windows path for people to read is a `_win` field
(§1.8.8).

**SegmentView**

| Field | Type | Notes |
|---|---|---|
| `id` | `s_` id | |
| `space` | `booth`, `project`, `lab` or `client` | where the line lives: `booth` in M0, `project` from M1b, `lab` from M4, `client` later. Storage is §12's |
| `project_id`, `chapter_id` | ids or null | as §12 stores them |
| `text` | string | as typed, NFC (§0 rule 5) |
| `text_rev` | int | §12 |
| `state` | enum | §12's segment states |
| `engine_key`, `model_key`, `voice` | keys; the voice object of 6.9 | the line's current recipe |
| `circled_take_id` | `t_` id or null | |
| `take_count`, `attempts` | int | |
| `nq_verdict` | enum | the circled take's verdict, else the newest take's, else `not_run` (§16) |
| `last_error` | `{"code", "message"}` or null | redacted (5.4.4) |
| `created_at`, `updated_at` | instants | |

**TakeView**

| Field | Type | Notes |
|---|---|---|
| `id`, `segment_id`, `work_item_id` | ids | `work_item_id` is null for a recording |
| `source` | `render` or `recording` | `recording` from M3 (§12) |
| `attempt` | int | the line's attempt number, which feeds the seed schedule (§8) |
| `engine_key`, `model_key`, `model_rev` | | §1.6, §12 |
| `voice` | the voice object of 6.9 | |
| `env_key`, `env_lock_sha256` | | §14 |
| `host_version` | string | the host or patch version (§8, §15) |
| `device`, `precision` | strings | §8 |
| `seed` | int or null | the seed used (§8) |
| `params` | object | every honoured setting, resolved (§8) |
| `passes` | list of `{"name", "version", "generative", "settings"}` | §13 |
| `generative` | bool | true when any pass is generative (§0 rule 7) |
| `spoken_text` | string | what the engine was asked to say (§0 rule 5) |
| `audio_format`, `duration_s`, `sample_rate`, `channels`, `audio_bytes`, `audio_sha256` | `"flac"`, float, int, int, int, hex | the stored take file (§13) |
| `audio_state` | `present` or `missing` | §13's reconcile |
| `qc` | `{"gain_db", "clipped_samples", "peak_dbfs"}` | the engine's checks before encoding (§8, §13) |
| `telemetry` | `{"gen_s", "rtf", "vram_peak_mb", "rss_mb"}` | from the host (§8) |
| `nq` | `{"verdict", "score", "check_state", "check_id", "judge_id", "reason"}` | §16. `verdict` is `not_run` until a check finishes, and is never shown as passed (§1.5.4). `check_state` is `queued`, `running`, `done`, `failed` or null |
| `circled`, `stale` | bool | `stale`: the text changed while it rendered (PLAN §9.5) |
| `fake`, `mock` | bool | made by a fake host (§9), or by a mock provider (5.5.2) |
| `created_at` | instant | |

**WorkItemView**

| Field | Type | Notes |
|---|---|---|
| `id` | `w_` id | |
| `kind` | `generate`, `check`, … | §12 |
| `lane` | a lane key | §10 |
| `priority` | `interactive`, `normal` or `background` | §10 |
| `state` | enum | §12's work-item states |
| `segment_id`, `take_id` | ids or null | `take_id`: the take a `generate` item made, or the one a `check` item checks |
| `engine_key`, `model_key` | keys | |
| `attempt`, `infra_attempts` | int | `infra_attempts` is at most 2 (PLAN §6 Rule 5) |
| `progress`, `eta_s` | number or null | `progress` runs from 0 to 1 |
| `wait` | `{"reason", "holder", "since", "eta_s"}` or null | why it isn't running, with §10's reasons; `holder` as in GpuStatus's lease |
| `error` | `{"code", "message"}` or null | §8's and §10's codes; redacted |
| `created_at`, `started_at`, `finished_at` | instants or null | |

**WorkSummary:** `{"paused", "paused_reason", "lanes": [LaneView], "counts": {"queued", "running",
"waiting", "attention"}, "eta_s", "updated_at"}`. `attention` counts items that need the owner: hung,
quarantined, or waiting for a confirmation or for "check before re-sending". **LaneView:**
`{"lane", "state", "reason", "since", "active_item_ids", "queued", "eta_s"}`, with §10's lane keys
and states.

**GpuStatus**

| Field | Type | Notes |
|---|---|---|
| `device` | `{"name", "total_mb", "used_mb", "free_mb", "sampled_at"}` or null | device-wide, read in WSL (PLAN §6 Rule 3; §10); null when it can't be read |
| `lane` | LaneView | the GPU lane |
| `lease` | `{"state", "holder", "waiters", "since"}` | §10. `holder` is `{"app", "pid", "host_key", "purpose", "since"}`, from the advisory note, and only when it matches (§10); `waiters` is `[{"app", "since"}]` |
| `hosts` | list of `{"host_key", "env_key", "state", "pid", "fake", "models": [{"model_key", "vram_mb", "loaded_at"}], "vram_mb", "rss_mb", "idle_unload_at", "bound_s"}` | §8's host states; `bound_s` is the expected-time bound from `ready` (§8) |
| `nq` | `{"placement", "host_state", "judge_id"}` | §16 |
| `guard` | `{"state", "checked_at", "apps": [{"app", "label", "vram_mb", "decision"}]}` | §10 |
| `incidents` | `{"open", "last_id"}` | §10 |
| `tier` | `tier1` or `tier2` | PLAN §6 Rule 2; §10 |
| `kernel_log` | `readable` or `unavailable` | §10 |

GpuStatus feeds the status chip and its popover: VRAM per model, the lease holder and waiters, and
the NQ worker (PLAN §4.2; §18). Spend comes from SpendView (M2).

**IncidentView:** `{"id", "state", "opened_at", "closed_at", "engine_key", "host_key", "summary",
"memory_pressure", "kernel_log", "proceed_unproven_apps", "work_item_ids", "folder_win"}`, with
§10's and §12's meanings. `folder_win` is the `\\wsl.localhost\Ubuntu\…` form of the incident's
folder.

**AlertView:** `{"key", "level", "title", "text", "at", "ref"}` (§7.7). **Drain:**
`{"leased_sections", "bound_s"}` (6.6).

### 6.17 Tests for §6

T0 unless marked (§9).
1. **Contract.** The regenerated OpenAPI document equals `docs/api/openapi-v1.json`. Every success
   body is a JSON object; every error has `error` and `message`, and carries
   `Cache-Control: no-store`.
2. **Requests.** An unknown body field or query parameter is 400; a wrong content type is 415; a body
   over 1 MiB is 413; a malformed id is 404.
3. **The slice** (with §9's e2e harness). `POST /api/v1/booth/segments` → 202; events in 6.9's order;
   every provenance field §12 requires is set on the take; the SHA-256 of `/audio`'s bytes equals
   `audio_sha256`; `Range: bytes=0-99` → 206 with 100 bytes; a range past the end → 416; a matching
   `If-None-Match` → 304.
4. **Honest capabilities.** A ParamSpec param with no measured effect is 400 `param_not_supported`;
   a `lab_only` model is refused in the Booth; `fault` is refused by an engine not started `--fake`.
5. **Lists.** With more rows than `limit`, walking `next_cursor` returns every row exactly once, and
   the last page's `next_cursor` is null.
6. **Shutdown.** After `POST /api/v1/admin/shutdown`, app routes answer 503, `/api/health` says
   `stopping`, and `GET /api/v1/admin/status` still answers.
7. **Health** answers within 100 ms while the database is unavailable (a fake database that raises).
8. **Admin status** answers within 50 ms with 10,000 items queued, and never queries the database
   (reuse note §3.6).
9. **Settings.** A patch with one bad key changes nothing; `gpu_guard_decisions` is read-only;
   `keep_models_loaded: true` is 409 before a probe has passed.

## 7. Events (SSE)

One Server-Sent Events stream per app window carries everything that changes, so the UI never polls
(PLAN §5.2 item 3). LyreBird's `events.py` carries over: bounded per-client buffers, superseded
events dropped first, publishing from any thread, and a progress throttle that never loses the last
value. VoxPop generalises it to keyed coalescing and topics, so a book of 2,000 lines costs about one
small delta per line change instead of LyreBird's full job and queue snapshots (reuse note §3.6).

### 7.1 The stream

- **`GET /api/v1/events`**, optionally `?topics=<topic>,<topic>` (7.2), is an app route (5.3.4). It
  answers 200 with `Content-Type: text/event-stream; charset=utf-8`, `Cache-Control: no-store` and
  `X-Accel-Buffering: no`, plus 5.2's headers.
- The stream starts with the line `retry: 2000`, then the `hello` event.
- Each frame is `event: <type>`, then `data: <JSON>` on one line, then a blank line. The JSON is
  compact and never holds NaN (§1.4.2; LyreBird `app.py:614-629`). Frames carry no `id:` field, and
  `Last-Event-ID` is ignored: a new connection always starts from a fresh `hello`.
- After 15 s with no frame the engine sends the comment `: keepalive` (LyreBird `app.py:68`).
- At most 16 streams are open at once; a 17th gets 503 `too_many_streams` ("Too many event streams
  are open."). `ui_clients` (6.6) counts the open streams opened with a session cookie.
- A stream ends when its client disconnects, or when the engine shuts down, after `bye`.
- No frame carries a key or token (5.4.3), and all text in frames passes 5.4.4.

### 7.2 Topics

Global events go to every stream. Line-level events go only to streams subscribed to a topic that
covers the line.

| Topic | Covers | M |
|---|---|---|
| `booth` | every Booth line, and its takes | M0 |
| `segment:<segment id>` | one line, and its takes | M0 |
| `chapter:<chapter id>` | every line of a chapter (no `take` events) | M1b |
| `lab:<Lab run id>` | a Lab run's lines | M4 |

- A topic matches `^(booth|segment:s_[0-9a-f]{16}|chapter:c_[0-9a-f]{16}|lab:u_[0-9a-f]{16})$`
  (§1.2.2's prefixes).
- Topics are set on connect with `?topics=`, comma-separated, or replaced with
  `PUT /api/v1/events/streams/{stream_id}/topics {"topics": [str]}`, which answers 200
  `{"stream": {"id", "topics"}}`. A stream has at most 64 topics. A malformed topic is 400
  `bad_request`; one naming a record that doesn't exist is 404 `not_found`.
- A stream belongs to the session (or the launcher) that opened it; anyone else gets 404
  `not_found` for it. A change of topics applies from the next flush.
- A stream subscribed to several topics that cover one line gets each change once per flush, in the
  event of its most specific topic: `segment:` before `chapter:`, `lab:` and `booth`.
- *Decided here:* the reuse note proposed `POST /api/events/subscribe`. `PUT` with the whole set is
  idempotent, and topics on the URL as well let the first `hello` cover them.
- **Client rules.** After every `hello`, a client sends its current topics again, because an
  automatic reconnect reopens the original URL. It subscribes before it reads a chapter's or the
  Booth's lines, then applies only deltas newer than what it read (by `updated_at`), as LyreBird's
  `liveMark` guard does.

### 7.3 Event catalogue

| Event | Goes to | When | Delivery (7.4) | M |
|---|---|---|---|---|
| `hello` | the stream | first, and after an overflow (7.5) | — | M0 |
| `bye` | every stream | shutdown begins | state change | M0 |
| `settings` | every stream | settings changed | state change | M0 |
| `work.summary` | every stream | the queue, a lane or the pause changed | snapshot, 500 ms | M0 |
| `gpu` | every stream | the device, lease, hosts, guard, GPU lane or incident counts changed; and at least every 2 s while a host is alive or the GPU lane is busy, every 10 s otherwise | snapshot, 500 ms | M0 |
| `work_item` | every stream | an `interactive` item (§10: Booth lines, Lab previews, single-line re-takes) changed state | state change | M0 |
| `work_item.progress` | every stream | an `interactive` item's progress | per item, 250 ms | M0 |
| `segments.delta` | a topic | lines changed: state, circled take, verdict, attempts, takes or error | per topic, 250 ms | M0 |
| `take` | `booth`, `segment:` | a take was created, or its NQ result, circling or audio state changed | state change | M0 |
| `engine` | every stream | an engine's health or installation changed | state change | M0 |
| `incident` | every stream | an incident opened or changed state | state change | M0 |
| `notice` | every stream | something the owner should read now | collapsed, 10 s | M0 |
| `chapter.progress` | every stream | a chapter's counts changed | per chapter, 500 ms | M1b |
| `render.done` | every stream | a chapter master was built | state change | M1b |
| `spend` | every stream | the spend meter changed | snapshot, 1 s | M2 |

Payloads, each the JSON object in `data:`:

| Event | Payload |
|---|---|
| `hello` | `{"stream": {"id", "topics", "resync"}, "state": StateView}`. `id` is 22 base64url characters, minted per stream; `resync` is null, or `"overflow"` (7.5); StateView is 6.7's |
| `bye` | `{"reason": "shutdown"}` |
| `settings` | `{"settings": Settings}` |
| `work.summary` | `{"work": WorkSummary}` |
| `gpu` | `{"gpu": GpuStatus}` |
| `work_item` | `{"work_item": WorkItemView}` |
| `work_item.progress` | `{"id", "state", "progress", "eta_s", "wait"}` |
| `segments.delta` | `{"topic", "changes": [SegmentDelta]}`. SegmentDelta is `{"id", "state", "circled_take_id", "nq_verdict", "attempts", "take_count", "last_error", "text_rev", "updated_at"}`: always every field, each at its latest value |
| `take` | `{"take": TakeView}` |
| `engine` | `{"engine": EngineView}` |
| `incident` | `{"incident": IncidentView}` |
| `notice` | `{"level", "code", "message", "ref", "alert_key", "count", "at"}`. `level` is `info`, `warn` or `error`; `code` is the publishing section's; `message` is plain English, at most 1,000 characters, redacted; `ref` is `{"type", "id"}` or null; `alert_key` names an alert (7.7) or is null |
| `chapter.progress` (M1b) | `{"chapter_id", "project_id", "counts": {"<segment state>": int}, "eta_s", "updated_at"}` |
| `render.done` (M1b) | `{"render_id", "chapter_id", "project_id"}` |
| `spend` (M2) | `{"spend": SpendView}` |

- Views are 6.16's, and the same objects the routes return.
- Event types follow §1.1.3. Adding one is a minor version, and clients ignore types they don't know
  (§1.6).
- LyreBird's events map as: `hello` → `hello`; `job` and `take` → `work_item`, `take` and
  `segments.delta`; `job.progress` → `work_item.progress`; `queue` → `work.summary`; `gpu` → `gpu`;
  `notice` → `notice`; `batch.done` → `render.done` (LyreBird SPEC §11).

### 7.4 Coalescing, throttling and ordering

Publishers call `publish()` from any thread and never wait (LyreBird `events.py:95-106`). Each stream
has its own buffer, and every rule below applies per stream.

| Kind | Events | Keyed by | Rule |
|---|---|---|---|
| Snapshot | `work.summary`, `gpu` | event type | at most one per 500 ms. An update inside the window is held, and only the newest held value is delivered when the window ends, so the last state is never lost |
| Snapshot | `chapter.progress` | chapter id | the same, per chapter |
| Snapshot | `spend` | event type | the same, per 1 s |
| Progress | `work_item.progress` | work item id | the same, per 250 ms. A `work_item` event for the item discards its held progress update (LyreBird `events.py:137-142`, `168-172`) |
| Delta | `segments.delta` | topic | changes merge per line, the latest value of each field winning, and are flushed every 250 ms when there are any. At most 500 changes per event; more go in further events of the same flush |
| State change | `bye`, `settings`, `work_item`, `take`, `engine`, `incident`, `render.done` | — | delivered in publish order; never merged, and dropped only by 7.5 |
| Notice | `notice` | (`code`, `ref`) | the first is delivered at once. Repeats within the next 10 s are held, and delivered as one notice whose `count` is their number when the 10 s end |

Ordering, per stream:
1. `hello` comes first, and every event published after its snapshot was taken arrives after it
   (LyreBird `events.py:191-202`).
2. A new take's `take` event comes before the `work_item` event that marks its `generate` item done.
3. A `work_item.progress` never follows that item's `work_item` event for a finished state.
4. Within one key, events arrive in the order they were published.

Volume:
- No publisher reads the database to build an event. Summaries and counts come from counters kept in
  memory, rebuilt from the database only at start-up. *Decided here:* LyreBird decodes every runnable
  job for each queue event (reuse note §3.6, finding K7), which grows with the book.
- Only `interactive` items have per-item events. A book render shows through `segments.delta`,
  `chapter.progress` and `work.summary`.

### 7.5 Slow clients

- A stream's buffer holds at most 512 state-change and notice events. Snapshots, progress and deltas
  don't count, because they replace themselves per key and can't grow without bound.
- When a stream would pass 512, its buffer is emptied and a fresh `hello` with `"resync": "overflow"`
  is queued, and the client re-reads what it shows (7.6). The engine logs one WARNING per stream,
  with the number of events dropped (LyreBird `events.py:61-63`, `227-229`).
- *Decided here:* LyreBird drops the oldest events, which deltas can't afford: one lost
  `segments.delta` would leave a line showing an old state. A full resync is always correct.

### 7.6 Client rules

(LyreBird `ui/src/state/live.ts`)
- 45 s with no frame means the stream is dead: close it and reconnect. (`gpu` comes at least every
  10 s.)
- When the browser reports an error, probe an app route: 401 means the session has ended (5.3.3);
  anything else means reconnect, backing off from 1 s, doubling to at most 15 s.
- Every `hello` after the first, and every `hello` with `resync`, means events may have been missed:
  apply the state it carries, send the topics again (7.2), and re-read the lines, chapter page or
  take on screen.
- Ignore event types you don't know. Report a known type whose payload fails its shape check once,
  and ignore it (LyreBird `ui/src/api/client.ts:373-396`).

### 7.7 Alerts and notifications

(PLAN §4.4, §6 Rule 6)
- **Alerts** are the events worth a desktop notification. The engine keeps the newest 20 from the
  last 24 h, each with a stable key:

| Key | Level | When | M |
|---|---|---|---|
| `incident:<incident id>` | `error` | an incident opened (§10) | M0 |
| `gpu_paused:<YYYYMMDD-HHMMSSZ>` | `warn` | the GPU lane paused itself: a breaker tripped, or work waits after a resume from sleep (§10) | M0 |
| `gpu_wedged:<YYYYMMDD-HHMMSSZ>` | `error` | VRAM didn't settle by the deadline, and a WSL restart is needed (§10) | M0 |
| `host_hung:<host key>:<YYYYMMDD-HHMMSSZ>` | `error` | a host stopped answering (§10) | M0 |
| `run_finished:<chapter id>:<YYYYMMDD-HHMMSSZ>` | `info` | a chapter render finished | M1b |
| `overnight:<YYYYMMDD>` | `info` | the overnight summary is ready (PLAN §4.4) | M1b |

- An alert has a title of at most 63 characters and a text of at most 255 (the tray's limits,
  LyreBird `LyreBird.cs:4024`), in plain English and redacted. Each alert is also published as a
  `notice` carrying its `alert_key`.
- **Who shows it.** While an app window is open (`ui_clients` above 0), the UI does: an in-app toast,
  plus a Chrome notification when the window is hidden and `notify_desktop` is on (LyreBird's
  `ui/src/lib/notify.ts`; permission is asked for from a click). While no window is open, the tray
  launcher shows it as a Windows notification (§4), reading `alerts` from
  `GET /api/v1/admin/status`, once per key per launcher run.
- *Decided here:* splitting by `ui_clients` gives one notification per event, never two.

### 7.8 Tests for §7

T0, with a fake clock where timing matters (§9).
1. Ten `gpu` publishes in 100 ms give one event at once and one at 500 ms carrying the tenth value.
2. Three changes to one line within 250 ms give one `segments.delta` change, with the latest value of
   every field. 2,000 line changes in 10 s on one chapter give at most 41 `segments.delta` events to
   a stream subscribed to it.
3. A held `work_item.progress` is discarded by the item's finishing `work_item` event, and never
   delivered after it.
4. Topics: a stream gets deltas only for its topics, from the next flush after a `PUT`; a line
   covered by two of its topics arrives once; a `PUT` from another session is 404; a 65th topic is
   refused.
5. A stream that never reads gets, once it reads, a `hello` with `resync: "overflow"`, and no
   state-change event from before it.
6. Ordering: `hello` first; `take` before the `work_item` event that marks its item done.
7. `: keepalive` after 15 s of silence; `gpu` at least every 10 s while idle; `bye` at shutdown; a
   17th stream gets 503 `too_many_streams`.
8. Five identical notices within 10 s give one notice at once and one with `count: 4` at 10 s.
9. A planted key never appears in any frame (with 5.6 test 7).
10. An incident's alert appears in `GET /api/v1/admin/status`, and §9's e2e harness sees its toast in
    the open window.

## 8. Worker protocol v1 (TTS hosts and the NQ worker)

The engine never imports torch (§0 rule 10). Everything that touches a model runs in a host
process that the engine starts, drives over JSON lines, and replaces when it exits. This section
is the contract between the two sides: a host's command line and start-up, the messages, the lease
inside a host, cancel and timeouts, errors and exit codes, and the engine-side client. It adapts
LyreBird's protocol (LyreBird SPEC §7, `docs/SPEC.md:201-250`; `gpu_worker.py`,
`worker_client.py`), whose messages assume music, to TTS and ASR (PLAN §5.2). M0 builds all of it
on fake hosts (§9). The real parity host and the real NQ worker run only in GPU windows (§15, §16,
§17). Lease v1 itself is §10's; this section says only how a host uses it.

### 8.1 Processes

| Process | Entry point (run by) | Serves | GPU process | Lease fd | Built |
|---|---|---|---|---|---|
| TTS host | `python -m voxpop_engine.gpu_worker --host <key>`, run by environment `<key>`'s Python | `tts` | yes | yes | M0: fake; `chatterbox` real in window 1 (§15) |
| NQ worker, CPU placement | `python -m voxpop_engine.nq_worker --device cpu`, run by `nq`'s Python | `asr` | no: no CUDA device is visible | no | M0 |
| NQ worker, GPU placement | `python -m voxpop_engine.nq_worker --device cuda` | `asr` | yes | yes | M0: fake; real only in window 1's probe (§16) |
| Served-engine supervisor | `gpu_worker --host zonos3`, which starts its server through the shim (§8.14) | `tts` | through its server | yes, shared with the server | M0 window 2 spike tool (§17); M4 |

1. One host process per environment. It may hold several models of its environment at once (PLAN
   §5.2, §6 Rule 2). Which host processes may be alive at the same time is §10's (Tier 1 by
   default).
2. A GPU process is a TTS host, the GPU NQ worker or a supervisor. The CPU NQ worker is not: it
   never receives the lease and never sees a CUDA device (PLAN §6 Rule 2, §10).
3. In fake mode (§9.2) every host runs `control`'s Python with `--fake`, never imports torch or a
   model library, and takes the test lease exactly as a real host takes the real one, so the
   client, arbiter and lease code run unchanged on fakes.
4. Host keys are §1.1.4's. The NQ worker's host key is `nq`.

### 8.2 Command line, environment and identity

```
<env python> -m voxpop_engine.gpu_worker --host <key> --home <app home> [--fake] [--lease-fd <n>] [--oom-score-adj <n>] [--selfcheck]
<nq python>  -m voxpop_engine.nq_worker  --home <app home> --device cpu|cuda [--fake] [--lease-fd <n>] [--oom-score-adj <n>] [--selfcheck]
```

| Option | Meaning | Rules |
|---|---|---|
| `--host <key>` | which host this process is | a §1.1.4 key served by this module; otherwise exit 1 |
| `--home <app home>` | the app home of the engine that started it | absolute path; also the sweep's ownership marker (below) |
| `--device cpu\|cuda` | NQ placement | `cpu` requires `CUDA_VISIBLE_DEVICES` set to the empty string and no `--lease-fd`; `cuda` requires `--lease-fd` |
| `--fake` | fake backends (§9.3, §9.4) | the engine starts fakes only in fake mode (§9.2) |
| `--lease-fd <n>` | the lease open file description the engine passed with `pass_fds` (§10) | GPU processes only; must be a regular file; a fake process refuses the real lease file (§9.2) |
| `--oom-score-adj <n>` | written to `/proc/self/oom_score_adj` before `ready` | 0–1000; the engine passes §10's value for expendable helpers; GPU processes never get it, so they stay at 0 |
| `--selfcheck` | run the T1 self-check (§9.7.2) instead of the command loop | prints one report line, exits 0 or 5 |

**Spawn** (engine side; adapts LyreBird `worker_client.py:318-357`):
- from the event-loop thread, because PDEATHSIG fires when the thread that forked the child exits
  (LyreBird `worker_client.py:21-23`; lesson P3);
- with `start_new_session=True`, so no terminal signal reaches a host;
- with cwd `engine/` in the repo, so `voxpop_engine` is imported from the repo and is never
  installed into an environment;
- stdin, stdout and stderr are pipes; `pass_fds` holds only the lease fd, and only for GPU
  processes;
- the environment is built from nothing: §5's allowlist, §1.8.3's cache variables, §14's
  per-environment settings, and the variables below. Nothing is copied from the engine's own
  environment. This replaces LyreBird's `env = {**os.environ, …}` (`worker_client.py:325`).

| Variable | Value | Set for |
|---|---|---|
| `VOXPOP_PARENT_PID` | the engine's pid | every host (LyreBird `LB_PARENT_PID`) |
| `VOXPOP_MODELS` | the model cache (§1.8.5) | every host |
| `TMPDIR` | `<app home>/tmp` | every host |
| `PYTORCH_NVML_BASED_CUDA_CHECK` | `1` | every host (PLAN §6 Rule 1) |
| `CUDA_VISIBLE_DEVICES` | the empty string | the CPU NQ worker only |
| `PYTHONUNBUFFERED`, `PYTHONDONTWRITEBYTECODE`, `PYTHONNOUSERSITE` | `1` | every host |
| `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE` | `1` | every host (§1.8.3) |
| `VOXPOP_FAKE_SEC_PER_SEC`, `VOXPOP_FAKE_TIME_SCALE` | the engine's values | fake mode only (§9.6.5) |
| `VOXPOP_NETGUARD` | `1` | test runs only (§9.7.1) |

*Decided here:* `PYTHONNOUSERSITE=1`, so a package in `~/.local/lib/python3.12` can never shadow
a pinned one.

**Identity.** A host is its module path in argv plus `--home <app home>`. §4's sweep matches
exactly that (§1.1.2), and §10 says what it may do to a match. Thread and task names: the host's
stdin reader is `vp-host-stdin`; the client's readers are `vp-host-<pid>-stdout` and
`vp-host-<pid>-stderr` (§1.1.1).

### 8.3 Start-up

A host does these steps in this order, and nothing else, before `ready`:

1. If `VOXPOP_NETGUARD=1`, install the socket guard (§9.7.1).
2. Claim stdout. The protocol stream becomes a private, non-inheritable duplicate of fd 1, and fd
   1 is pointed at stderr, so any `print`, native-library output or child output lands in the log
   (LyreBird `_claim_stdout`, `gpu_worker.py:1359-1370`; lesson P5: TTS libraries print a lot).
3. Install signal handlers: SIGTERM and SIGINT start a drain (§8.11.4); SIGUSR1 makes
   `faulthandler` dump every thread's stack to stderr
   (`faulthandler.register(signal.SIGUSR1, all_threads=True)`).
4. Arm `PR_SET_PDEATHSIG` with **SIGTERM**, not LyreBird's SIGKILL (`gpu_worker.py:1373-1386`),
   so a host whose engine dies drains (PLAN §6 Rule 5). If `prctl` fails, log a warning; stdin
   EOF still starts the drain.
5. Exit 3 if the parent is already gone: `getppid()` is 1, or differs from `VOXPOP_PARENT_PID`
   when that is set (LyreBird `_parent_is_gone`, `gpu_worker.py:1402-1417`).
6. GPU processes: check `--lease-fd` (a regular file; fake mode: not the real lease file, §9.2);
   make it non-inheritable; register `os.register_at_fork(after_in_child=…)` to close it in any
   forked child; set the `multiprocessing` start method to `spawn` (PLAN §6 Rule 1; §10). A host
   never opens the lease file itself. The CPU NQ worker exits 1 if it was given `--lease-fd` or
   if `CUDA_VISIBLE_DEVICES` isn't exactly the empty string.
7. Write `--oom-score-adj`, if given.
8. Build the backend. A fake backend never imports torch or a model library. A real backend may
   import torch, with `PYTORCH_NVML_BASED_CUDA_CHECK=1` already set; a library that starts CUDA on
   import is imported only inside the first leased `load`. Nothing in start-up calls a CUDA API.
9. Emit `ready` (§8.5).

**No CUDA before the first leased command.** `ready.cuda_initialized` is false, or the engine
refuses the host (§8.5). A host never locks or unlocks the lease before `ready`.

### 8.4 Framing

- One JSON object per line: UTF-8, ending `\n`, following §1.4.2 (no NaN or Infinity; every
  documented field present, `null` when empty). At most 1 MiB per line in either direction. A
  longer command is discarded up to its newline and answered with `error` `bad_request`,
  `req_id` null (LyreBird `read_lines`, `gpu_worker.py:1106-1137`).
- stdin carries commands; stdout carries events and nothing else; stderr carries log text. The
  client copies each stderr line into the engine log as `[<host> <pid>] <line>`, through §5's
  redaction filter, and keeps the last 20 lines to explain an exit (LyreBird
  `STDERR_TAIL_LINES`).
- A command is `{"cmd": <name>, "req_id": <id>, …}`; an event is `{"ev": <name>, …}`. Names
  follow §1.1.3. Protocol messages are versioned by `ready.protocol` (§1.6), not by a `schema`
  field.
- `req_id` follows §1.2.3: at most 64 characters of `[a-z0-9_.:-]`, unique for the life of the
  host process. The client uses `<work item id>:<n>` for a work item's n-th dispatch, and
  `c:<n>`, a counter per host process, for every other command.
- A host answers `error` `bad_request` to: a line that isn't valid UTF-8 JSON; a value that isn't
  an object with a string `cmd`; an unknown `cmd`; a missing, malformed or already-used
  `req_id`; an unknown field; a field of the wrong type. *Decided here:* unknown fields are
  refused, as HTTP bodies are (§1.4.2). The engine and its hosts always run the same code (§8.5
  `code_sha256`), so an unknown field is a bug.
- The reader thread reads fd 0 with `os.read`, never through a buffered reader (lesson P4). It
  answers `cancel` and `ping` itself, at once (§8.7). Every other command goes to the main
  thread, which runs them one at a time, in order.
- The client sends a host at most one command at a time besides `cancel` and `ping` (LyreBird's
  command lock), so a host never queues more than one.
- Clients ignore event fields they don't know (§1.6).

### 8.5 The `ready` event

Sent once, first, before any other event:

```json
{"ev": "ready", "protocol": 1, "host": "chatterbox", "env": "chatterbox", "pid": 4242, "fake": false,
 "app_version": "0.0.1", "code_sha256": "<64 hex>", "registry_sha256": "<64 hex>",
 "env_lock_sha256": "<64 hex>", "python": "3.12.13",
 "torch": "2.12.1+cu130", "torch_imported": true, "cuda_available": true, "cuda_initialized": false,
 "device": "cuda", "cuda_visible_devices": null, "lease": true, "oom_score_adj": 0,
 "tasks": ["tts"], "limits": {"start_s": 60, "load_s": 600, "...": "§8.11.2"}, "models": ["ModelInfo, §8.6"]}
```

| Field | Type | Meaning |
|---|---|---|
| `protocol` | int | 1 for v1 (§1.6) |
| `host` | key | from `--host`; `nq` for the NQ worker |
| `env` | key | the environment the interpreter belongs to, from its stamp (§14); `control` for fakes in T0 and e2e |
| `pid` | int | |
| `fake` | bool | started with `--fake` |
| `app_version` | string | `config.VERSION` (§1.6) |
| `code_sha256` | 64 hex | SHA-256 over the worker-side modules' source (§8.15), concatenated in path order |
| `registry_sha256` | 64 hex | SHA-256 of the canonical JSON (§1.4.3) of the registry entries this host serves |
| `env_lock_sha256` | 64 hex or null | from the environment's stamp (§14); null only when the interpreter has no stamp, which only fake mode accepts |
| `python` | string | `platform.python_version()` |
| `torch` | string or null | torch's version when imported |
| `torch_imported` | bool | `"torch" in sys.modules` |
| `cuda_available` | bool or null | torch hosts: NVML-based `torch.cuda.is_available()`, which creates no context; otherwise null |
| `cuda_initialized` | bool | torch hosts: `torch.cuda.is_initialized()`; other real backends: `libcuda.so` mapped in `/proc/self/maps`; fakes: false |
| `device` | `cuda` or `cpu` | GPU process or not |
| `cuda_visible_devices` | string or null | the variable's value; null when unset |
| `lease` | bool | holds a lease fd |
| `oom_score_adj` | int | read back from `/proc/self/oom_score_adj` |
| `tasks` | list | `tts`, `asr`; later the names of §8.16 |
| `limits` | object | the host's time bounds (§8.11.2) |
| `models` | list | a ModelInfo per model this host can load (§8.6) |

The client checks `ready`. On any failure it sends `shutdown`, waits for the exit, and raises the
code (LyreBird refused a worker in the wrong mode, `worker_client.py:369-372`). For a GPU process,
the caller holds the host's lease throughout start (§8.10, §10):

| Check | Client error code |
|---|---|
| no `ready` within 60 s (fake: 15 s), the `start_s` of §8.11.2 | `start_timeout` (§8.11.2 says what follows) |
| `protocol` isn't 1 | `protocol_mismatch` (§1.6) |
| `fake` differs from the engine's mode | `wrong_mode` |
| `host`, or `device`, isn't what was asked for | `wrong_mode` |
| `code_sha256` or `registry_sha256` differs from the engine's own | `code_mismatch` ("The code changed since VoxPop started. Restart VoxPop.") |
| real mode: `env_lock_sha256` isn't the lock §14 expects | `env_mismatch` |
| `cuda_initialized` is true | `cuda_at_start` |
| CPU NQ worker: `cuda_visible_devices` isn't `""`, or `lease` is true | `wrong_mode` |

*Decided here:* `code_sha256` and `registry_sha256` make the engine refuse a host started from code
edited after the engine started, which would otherwise disagree with it silently.

### 8.6 Capabilities: `ModelInfo` and `ParamSpec` v1

Each `ready.models` entry describes one model as the host's adapter implements it. The engine's
registry (§19) holds the same data, and `registry_sha256` proves the two agree. The capability
manifest (PLAN §7) is this object plus the kit's measured probe results (§15, §17); §6 serves it
to clients unchanged. The UI offers, and the API accepts, only parameters whose capability test
showed a measurable effect (PLAN §2 rule 10; §0 rule 12). A host doesn't know the manifest: it
accepts every parameter its ParamSpec lists, and the engine sends only the ones the manifest
allows.

**ModelInfo**

| Field | Type | Meaning |
|---|---|---|
| `model_key` | key | §1.1.4 |
| `engine` | key | the engine key; in M0, the host key |
| `task` | `tts` or `asr` | |
| `weights` | key | the `setup/models.lock.json` entry |
| `model_rev` | 40 hex | that entry's revision; fakes report 40 zeros (§9.3.1) |
| `installed` | bool | the pinned snapshot folder exists (§1.8.5); fakes: true. §14's health check does the real verification |
| `licence_class` | `production`, `conditional`, `evaluation_only` | PLAN §7 |
| `lab_only` | bool | true: never narrates (`chatterbox-mtl-v2`, PLAN §19.15); the engine refuses it outside the Lab |
| `sample_rate` | int, Hz | native output rate (tts) |
| `channels` | int | 1 for every M0 model |
| `languages` | list | BCP 47 primary subtags the model accepts, such as `["en"]` |
| `max_chars` | int | the hard per-call limit; longer text is refused. The safe length used for segmenting (PLAN §9.4) is smaller and lives in the manifest |
| `voice` | object or null | tts: `{"inputs": [...], "default_voice": bool, "cache_max": int}`; `inputs` ⊆ `ref_audio`, `ref_text`, `preset`, `embedding` |
| `seed` | `{"min": int, "max": int}` or null | the accepted seed range; null: the model takes no seed |
| `cancel` | `step` or `call` | `step`: a cancel stops the call at its next model step (a token, a decoder step, an ASR segment); `call`: the call runs to its end and its output is discarded |
| `progress` | list | the commands for which the model reports progress |
| `params` | list | ParamSpecs, below |
| `devices` | object or null | asr: compute type per device, such as `{"cpu": "int8", "cuda": "float16"}` (§16) |
| `limits` | object | overrides of the host's `limits` (§8.11.2) |
| `vram_budget_mb` | int | the starting budget, replaced by measurements (§10) |
| `warmup` | bool | `load` ends with one warm-up call on the device (§8.7.1) |

*Decided here:* a seed is an integer in [0, 2³²−1] unless the model declares a smaller range.
Every seeded library here accepts that range, it fits SQLite and JavaScript exactly, and
LyreBird's `MAX_SEED` of 2⁶³−1 (`gpu_worker.py:75`) doesn't fit every engine.

**ParamSpec v1** (adapts LyreBird `config.ParamSpec`, `config.py:154-171`: adds `bool` and
`choice`, `role` and `unit`; drops `list_field`)

| Field | Type | For | Meaning |
|---|---|---|---|
| `key` | snake_case | all | the name in `params` |
| `label` | string | all | what the UI shows |
| `type` | `float`, `int`, `bool`, `choice`, `text` | all | |
| `default` | value or null | all | used when the param is absent or null |
| `optional` | bool | all | null is then a value meaning "let the model decide" |
| `min`, `max` | number | float, int | inclusive range |
| `step` | number or null | float, int | the UI's step |
| `choices` | list of `{"value", "label"}` | choice | each `value` a string or an int |
| `max_len` | int | text | code points after NFC |
| `role` | `voice`, `pace`, `sampling`, `other` | all | `voice` shapes the voice (cfg_weight, exaggeration); `pace` changes the speaking rate; `sampling` varies takes without shaping the voice (temperature, top_p). Retry step 2 changes only `sampling` params (PLAN §9.5) |
| `unit` | string or null | float, int | a §1.4.1 suffix without its underscore: `st`, `ratio`, `s`, `hz` |
| `help` | string | all | |

Validation by the host (LyreBird `validate_options`, `gpu_worker.py:421-440`, made stricter):
1. A key not in the model's `params` is refused with `bad_request`. LyreBird ignored it.
2. Absent or null means `default`. If `default` is null and `optional` is false, the command is
   refused. A stored 0 is a value: never `value or default` (PLAN §8, §18).
3. `float`: a finite JSON number within `[min, max]`. `int`: a JSON integer, never a boolean,
   within range. `bool`: `true` or `false` only. `choice`: one of `choices[].value`. `text`: a
   string of at most `max_len` code points, in NFC.
4. The `done` payload returns `params_resolved`: every param of the model with the value actually
   used, after any guard the adapter applies (such as the parity engine's `cfg_weight=0` guard,
   §15). These are the take's resolved settings (§0 rule 7; §12).

### 8.7 Commands

| Command | Tasks | Leased in a GPU process | Cancellable | Answered by | `done` payload |
|---|---|---|---|---|---|
| `load` | all | yes, unless the model is already loaded | yes | main thread | §8.7.1 |
| `unload` | all | yes, unless nothing is loaded | no | main thread | §8.7.2 |
| `voice.prepare` | tts | yes, on a cache miss | yes | main thread | §8.7.3 |
| `tts.generate` | tts | yes | yes | main thread | §8.9.3 |
| `asr.transcribe` | asr | yes, on the GPU NQ worker only | yes | main thread | §8.7.5 |
| `cancel` | all | no | — | reader thread, at once | §8.7.6 |
| `ping` | all | no | — | reader thread, at once | §8.7.7 |
| `shutdown` | all | no: the engine holds it (§8.10) | — | main thread | §8.7.8 |

Fields every command may carry:
- `fault`: a list of fault objects (§9.5), honoured only by `--fake` processes. A real host refuses
  a command whose `fault` is present and not null (`bad_request`).
- `progress` (default false): ask for `progress` events.
- `lease_wait_s` (leased commands; default null): the most seconds to wait for the lease, null to
  wait until cancelled. On expiry the command fails with `lease_timeout`.

#### 8.7.1 `load`

```json
{"cmd": "load", "req_id": "c:1", "model_key": "chatterbox-en", "evict": ["chatterbox-mtl-v2"], "progress": false}
```

- Unloads the models in `evict`, then loads `model_key`, in one leased section. A key in `evict`
  that the host doesn't serve is refused; one that isn't loaded is ignored; `model_key` itself in
  `evict` is refused. This replaces LyreBird's `exclusive` (`gpu_worker.py:1299-1318`).
- Loading a model that is already loaded takes no lease and answers at once with
  `already_loaded: true`. The engine sends `load` before every generation, even when it believes
  the model resident (lesson G6).
- Weights load offline from
  `<VOXPOP_MODELS>/hf/hub/models--<org>--<repo>/snapshots/<model_rev>/` (§1.8.5). A missing
  snapshot fails with `load` ("not installed").
- Before loading, the host resets its peak RSS (writes `5` to `/proc/self/clear_refs`); after
  loading it reports `VmHWM` as the loading peak (PLAN §6 Rule 3: the loading peak is measured
  apart from steady use).
- When the model's `warmup` is true, `load` ends with one short warm-up call on the device, inside
  the section, so a library that initialises the device lazily fails in `load` rather than on the
  first real call (ChapterStream `narration_quality.py:1743-1744`). A warm-up never changes
  seeded output (§15).
- `done`: `model_key`, `already_loaded`, `evicted` (the keys actually unloaded), `load_s`,
  `warmup_s`, `vram_model_mb`, `vram_reserved_mb`, `vram_method`, `rss_mb`, `rss_peak_mb`,
  `model_rev`, `device`, `precision`. `vram_model_mb` is the reserved memory after the load minus
  before it (torch), or the device-wide delta measured inside the section (CTranslate2, ONNX)
  (PLAN §6 Rule 3).

#### 8.7.2 `unload`

```json
{"cmd": "unload", "req_id": "c:2", "model_keys": ["chatterbox-en"]}
```

`model_keys` absent or null unloads every model. The host drops the models and their voice
caches, then runs `gc.collect()` and `torch.cuda.empty_cache()` and synchronises, inside the
section. The process and its CUDA context stay; only `shutdown` ends them. (An idle model unloads
and its process exits, PLAN §6 Rule 3: the engine does that with `shutdown`.) `done`: `unloaded`,
`vram_reserved_mb`, `rss_mb`.

#### 8.7.3 `voice.prepare`

```json
{"cmd": "voice.prepare", "req_id": "c:3", "model_key": "chatterbox-en",
 "voice_key": "v_3f9a0c2b7d14e865:9c1e44aa07b3d2f1",
 "ref_audio": ["/home/david/.local/share/voxpop/work/voices/v_3f9a0c2b7d14e865/chatterbox/ref.flac"],
 "ref_text": null, "preset": null}
```

- Computes a voice's conditioning once (for Chatterbox, `prepare_conditionals`) and keeps it in a
  per-model LRU cache of at most `voice.cache_max` entries. ChapterStream re-prepared on every
  voice change (`tools/chatterbox_server/server.py:445-454`); the reuse note proposed this cache.
- `voice_key` is opaque to the host. The engine makes it `<voice id>:<16 hex>`, the hex being the
  first 16 digits of the SHA-256 of the canonical JSON of the inputs (model key, reference audio
  hashes, transcript, preset). *Decided here:* a content-derived key means a re-derived reference
  can never reuse stale conditioning.
- Only the inputs in the model's `voice.inputs` may be given: `ref_audio` (absolute paths of
  readable audio files: the engine's derived reference, PLAN §8), `ref_text`, `preset`,
  `embedding` (M4). Unusable input (undecodable, or too short or too long for the engine) fails
  with `voice_invalid`.
- A cache hit takes no lease and answers at once with `cached: true`.
- `done`: `model_key`, `voice_key`, `cached`, `prepare_s`, `cache_mb`, `evicted_voices`,
  `voices_cached`.
- A restarted host's cache is empty. A `tts.generate` naming an unknown `voice_key` fails with
  `voice_unknown`; the dispatcher then sends `voice.prepare` and retries the generation once. A
  second `voice_unknown` for the same dispatch fails that dispatch as `internal`, since the cache
  should hold a voice it has just prepared.

#### 8.7.4 `tts.generate`

```json
{"cmd": "tts.generate", "req_id": "w_3f9a0c2b7d14e865:1", "model_key": "chatterbox-en",
 "voice_key": "v_3f9a0c2b7d14e865:9c1e44aa07b3d2f1", "text": "It was a bright cold day in April.",
 "language": "en-GB", "seed": 1234567, "params": {"exaggeration": 0.5, "cfg_weight": 0.5},
 "out_wav": "/home/david/.local/share/voxpop/tmp/w_3f9a0c2b7d14e865-1.wav",
 "progress": false, "lease_wait_s": null, "fault": null}
```

- `text`: NFC; not empty after trimming; no control character other than `\n` and `\t`; at most
  `max_chars`. It is exactly what the model is asked to say: the performance layer already
  applied (PLAN §9.2). The host never changes it, except through the adapter's documented
  patches, which it records in `notes` (§15).
- `voice_key`: a prepared voice, or null for the model's built-in voice when
  `voice.default_voice` is true.
- `language`: BCP 47; its primary subtag must be in `languages`.
- `seed`: within the model's `seed` range; null only for a model whose `seed` is null. The engine
  computes it from the seed schedule (§15).
- `params`: §8.6.
- `out_wav`: absolute, inside `<app home>/tmp/`, not existing, with an existing parent (§8.9.1).
- The model must be loaded; otherwise `not_loaded`.
- `done`: §8.9.3.

#### 8.7.5 `asr.transcribe`

```json
{"cmd": "asr.transcribe", "req_id": "w_7a2e91c04b6d3f58:1", "model_key": "faster-whisper-large-v3",
 "audio": "/home/david/.local/share/voxpop/work/takes/t_3f9a0c2b7d14e865.flac", "language": "en",
 "out_json": "/home/david/.local/share/voxpop/tmp/w_7a2e91c04b6d3f58-1.json", "progress": false, "fault": null}
```

- The worker applies the judge's fixed decoding settings (§16). *Decided here:* the command has no
  decoding options, no `initial_prompt` and no expected text, so nothing a caller sends can bias
  the judge (PLAN §10: one judge for every engine).
- `audio`: an absolute path to a readable audio file, which the worker decodes itself.
- `language`: an ISO 639-1 code such as `en`; never automatic detection.
- The worker writes the result document (§8.9.2) to `out_json`, inside `<app home>/tmp/`, and
  answers `done` with a summary: `out_json`, `out_json_sha256`, `word_count`, `duration`,
  `transcribe_s`, `rtf`, `vram_peak_mb`, `vram_method`, `rss_mb`, `rss_peak_mb`, `device`,
  `precision`, `judge`. *Decided here:* the result goes to a file, as TTS audio does, because a
  chapter proof's transcript (M1) can pass the 1 MiB line limit.
- An empty transcript is a success with `word_count` 0; what it means is the engine's to decide
  (PLAN §10 item 7; §16). A failure to transcribe is always an `error`, never an empty result,
  and the worker never falls back to another device or model. ChapterStream did both
  (`narration_quality.py:1906-1928`).

#### 8.7.6 `cancel`

```json
{"cmd": "cancel", "req_id": "c:9", "target": "w_3f9a0c2b7d14e865:1"}
```

Answered by the reader thread at once: `done` with `target` and `found`. When `found` is true,
the target later ends with `cancelled` (§8.11.1), or with its own terminal event if it finished
first. `found: false` means the host has no such queued or running command.

#### 8.7.7 `ping`

```json
{"cmd": "ping", "req_id": "c:10"}
```

Answered by the reader thread at once. It never calls CUDA or a model library: it reports values
cached at the last command boundary. `done`:
`state` (`idle`, `waiting_lease`, `in_section`, `writing`, `shutting_down` or `draining`),
`running` (`{"req_id", "cmd", "since_s", "last_progress_s"}` or null), `loaded`,
`vram_reserved_mb`, `rss_mb`, `lease_held`. An answer within 1 s during a long call shows the
interpreter is alive; no answer suggests a thread stuck in native code, which §10 records with a
hung host's evidence. *Decided here:* LyreBird queued `ping` behind the running command; answering
it at once makes it a liveness signal, and a status poll never waits behind a generation.

#### 8.7.8 `shutdown`

```json
{"cmd": "shutdown", "req_id": "c:12"}
```

- The engine sends it only to a host with no outstanding command, and only while it holds that
  host's lease (§8.10; §10).
- The host refuses any later command (`shutting_down`), unloads every model, frees memory and
  synchronises, answers `done` with `unloaded`, flushes stdout and exits 0. It never locks or
  unlocks the lease meanwhile.
- If a command is running anyway, the host first cancels it as §8.11.1 says.
- Stdin EOF after `shutdown` changes nothing.

### 8.8 Events

| Event | Terminal | `req_id` | Shape |
|---|---|---|---|
| `ready` | — | absent | §8.5 |
| `progress` | no | yes | `{"ev": "progress", "req_id", "phase", "frac"}` |
| `lease` | no | yes | §8.10 |
| `models` | no | the command that caused it, or null | `{"ev": "models", "req_id", "reason", "loaded": [{"model_key", "vram_mb", "voices_cached"}], "vram_reserved_mb", "rss_mb"}`; `reason` is `load`, `evict`, `unload`, `load_failed`, `oom` or `shutdown` |
| `done` | yes | yes | `{"ev": "done", "req_id", "cmd", …payload}` |
| `error` | yes, when `req_id` names a command | yes, or null | `{"ev": "error", "req_id", "cmd", "code", "message", "fatal", "details"}` |
| `cancelled` | yes | yes | `{"ev": "cancelled", "req_id", "cmd", "at"}`; `at` is `queued`, `lease_wait`, `section` or `after_call` |

1. Every command gets exactly one terminal event (`done`, `error` or `cancelled`), carrying its
   `req_id` and `cmd`. Nothing with that `req_id` follows it.
2. `progress` is sent only when the command asked for it, and only for the commands in the
   model's `progress`: at most 10 a second; `frac` in [0, 1], never decreasing within a `req_id`,
   0 when the work starts and 1 before `done`. `phase` is `loading`, `preparing`,
   `generating`, `decoding` or `transcribing`. (LyreBird `ProgressTracker`,
   `gpu_worker.py:267-366`, without its audiocraft window maths; lesson G12.)
3. `message` is plain text of at most 1,000 characters, at most the exception's first line
   (LyreBird `_first_line`), redacted as §1.5.3 says. `details` is an object or null.
4. An `error` with `req_id` null answers no command (a framing error); the client logs it.
5. `models` is sent whenever the set of loaded models changes, for whatever reason.

*Decided here:* LyreBird's `loaded`, `unloaded`, `result` and `pong` become `done` and `models`.
One success event that echoes `cmd` makes "exactly one terminal event per command" one rule that a
test can check.

### 8.9 Outputs and telemetry

#### 8.9.1 Audio from TTS hosts

- Float32 WAV (soundfile subtype `FLOAT`), shape (frames, channels), at the model's native rate,
  exactly as the model returned it: no peak normalisation, gain or resampling (PLAN §7 Notes;
  §15).
- Written to `<out_wav>.<8 hex>.part` in the same folder, flushed and fsynced, then renamed into
  place (§1.8.8). On any failure nothing is left behind (LyreBird `publish_outputs`,
  `gpu_worker.py:545-579`).
- Refused before writing, with `bad_output`: no frames, the wrong shape, or any NaN or infinite
  sample. LyreBird refused these as `internal`.
- Written after the lease is released (§8.10), so saving stays off the GPU's critical path (PLAN
  §5.2).
- The engine then checks the WAV, encodes the FLAC take, records any gain or clipping it had to
  apply, and deletes the WAV (§13). A host never writes a take.

#### 8.9.2 The ASR result document

`out_json` holds one JSON document, written as audio is (`.part`, fsync, rename):

```json
{"schema": 1, "kind": "asr_result", "req_id": "w_7a2e91c04b6d3f58:1", "model_key": "faster-whisper-large-v3",
 "judge": {"...": "below"}, "language": "en", "duration": 4.48, "text": "It was a bright cold day in April.",
 "words": [{"word": "It", "start_s": 0.15, "end_s": 0.27, "probability": 0.98}],
 "segments": [{"start_s": 0.0, "end_s": 4.3, "text": "It was a bright cold day in April.",
               "avg_logprob": -0.21, "no_speech_prob": 0.01, "compression_ratio": 1.18, "temperature": 0.0}],
 "vad": {"speech_s": 3.9, "intervals": [[0.15, 1.9], [2.4, 4.3]]}}
```

- `words`: the model's word rows. Each `word` is trimmed of whitespace (PLAN §10 item 7: no
  leading-space joins; lesson: Whisper's leading spaces broke the length check), keeps the
  punctuation the model attached, and is dropped if empty. The rows are validated before writing
  (PLAN §10 item 7): finite times, `0 ≤ start_s ≤ end_s ≤ duration + 0.1`, non-decreasing
  `start_s`, `probability` in [0, 1]. A violation is `bad_output`.
- `text`: the words joined by single spaces.
- `segments`: the segment statistics as faster-whisper reports them.
- `vad`: the speech intervals the judge's VAD found, with the judge's VAD settings; null when the
  model has none. M0 may leave it null; M1's gate needs it (PLAN §10 item 7).
- `judge`: exactly what ran: `model_key`, `model_rev`, `runtime` (`faster-whisper`),
  `runtime_version`, `ctranslate2`, `compute_type`, `device`, `cuda_build`, `cudnn`, `settings`.
  §16 fixes the settings and defines the judge. The engine derives the judge's id (`j_`, §1.2.1)
  from this object; workers mint no ids.

#### 8.9.3 Telemetry on `done`

| Field | Unit | `tts.generate` | `asr.transcribe` | Rule |
|---|---|---|---|---|
| `out_wav`, `out_json` | path | ✓ | ✓ | |
| `sample_rate` | Hz | ✓ | | |
| `channels` | | ✓ | | |
| `frames` | frames | ✓ | | a count |
| `duration` | s | ✓ | ✓ | the audio's length; §1.4.1 keeps LyreBird's name |
| `text_chars` | code points | ✓ | | |
| `gen_s`, `transcribe_s` | s | ✓ | ✓ | inside the section; the lease wait excluded |
| `rtf` | | ✓ | ✓ | `gen_s / duration` or `transcribe_s / duration` (§1.4.1) |
| `vram_peak_mb` | MiB | ✓ | ✓ | torch: `max_memory_reserved()` after `reset_peak_memory_stats()` at section start; CTranslate2 and ONNX: the device-wide delta; null on CPU |
| `vram_reserved_mb` | MiB | ✓ | ✓ | the process total after the call; null on CPU |
| `vram_method` | | ✓ | ✓ | `torch_reserved`, `device_delta`, `fake` or `none` |
| `rss_mb`, `rss_peak_mb` | MiB | ✓ | ✓ | `VmRSS` and `VmHWM` |
| `seed_used` | | ✓ | | the seed the call applied; null when none |
| `model_rev` | 40 hex | ✓ | in `judge` | |
| `device` | | ✓ | ✓ | `cuda:0`, `cpu` or `fake` |
| `precision` | | ✓ | ✓ | an open enum: `fp32`, `fp32_tf32`, `fp16`, `bf16`, `int8`, `int8_fp16`, `fake` |
| `params_resolved` | object | ✓ | | §8.6 |
| `lease_wait_s`, `lease_hold_s` | s | ✓ | ✓ | null when unleased |
| `notes` | list of strings | ✓ | ✓ | adapter facts the take must record, such as "max_new_tokens capped 1000 → 400" (§15) |

The client logs one line per terminal event with these figures (PLAN §6 Rule 6).

### 8.10 The lease inside a host

Lease v1 (its path, polling, holder note, the yield to a waiting app, and the phases the engine
holds) is §10's. Inside a GPU process (the CPU NQ worker has no lease and no sections):

1. `load`, `unload`, a cache-missing `voice.prepare`, `tts.generate`, and the GPU NQ worker's
   `asr.transcribe` each run as one leased section. Nothing else in a host touches the GPU.
2. A section runs: `lease waiting` (only if the first try fails) → `lease acquired` → GPU work →
   end of GPU work → `lease released` → output files written → terminal event. GPU work ends
   when the device has finished, not when the call returns (PLAN §6 Rule 1): torch hosts call
   `torch.cuda.synchronize()`; CTranslate2 and ONNX results are already in host memory when their
   call returns. Only then is the lock released.
3. The lease events:

   ```json
   {"ev": "lease", "req_id": "w_3f9a0c2b7d14e865:1", "state": "waiting", "holder": {"...": "§10"}, "waited_s": 0.0}
   {"ev": "lease", "req_id": "w_3f9a0c2b7d14e865:1", "state": "holder", "holder": {"...": "§10"}, "waited_s": 12.4}
   {"ev": "lease", "req_id": "w_3f9a0c2b7d14e865:1", "state": "acquired", "waited_s": 31.0, "max_hold_s": 235.0}
   {"ev": "lease", "req_id": "w_3f9a0c2b7d14e865:1", "state": "released", "held_s": 6.2}
   ```

   `holder` is §10's holder object, or null when the holder can't be read. A `holder` event is
   sent when the holder changes during a wait, at most once a second. `max_hold_s` is the host's
   bound for this section (§8.11.2). The client's clock for the command starts at `acquired`
   (PLAN §6 Rule 1: timeouts start once the lease is acquired).
4. While waiting, the main thread polls as §10 says, and between tries checks for a cancel, a
   `shutdown` and a drain. A cancelled wait ends with `cancelled`, `at: "lease_wait"`, and the
   lease is never taken. That is how the engine withdraws a dispatched command to re-dispatch
   another (§10).
5. A host never locks or unlocks the lease: before `ready`; while handling `shutdown`, when the
   engine holds it (§10); or while draining, when it may acquire it but never unlocks it
   (§8.11.4). The engine never holds a host's lease while that host has a command outstanding,
   and never sends `shutdown` while it does. (Engine and host share one open file description, so
   a lock taken by either is held by both; these rules keep each side's unlock from ending the
   other's hold.)
6. A host closes its copy of the lease fd in any forked child (§8.3 step 6), and passes it to no
   child process except a supervisor to its server (§8.14).
7. Fake hosts run this same code against the test lease directory, and also write the section
   ledger (§9.6.4).

### 8.11 Cancel, timeouts, hung hosts, drain and exit

#### 8.11.1 Cancel

| Where the target is | Effect | Terminal event |
|---|---|---|
| still in the client, not sent | never sent | the client raises `Cancelled(at="queued")` |
| queued in the host | never started | `cancelled`, `at: "queued"` |
| waiting for the lease | the wait stops; the lease is never taken | `cancelled`, `at: "lease_wait"` |
| in a section, model `cancel: "step"` | stops at the next model step, then the section ends normally (synchronise, release). For Chatterbox the step is T3's per-token hook, installed at `T3HuggingfaceBackend.__init__` (§15; ChapterStream `tools/chatterbox_server/server.py:268-273`); for Whisper, a segment boundary | `cancelled`, `at: "section"` |
| in a section, model `cancel: "call"` | the call runs to its end; its output is discarded | `cancelled`, `at: "after_call"` |
| writing its output | the write completes, then the file is deleted | `cancelled`, `at: "after_call"` |
| finished | nothing | its own terminal event |

A host checks for a cancel again after any library call that may swallow the exception: cancel
wins (LyreBird `gpu_worker.py:1331-1333`; lesson G5). A cancelled `tts.generate` or
`asr.transcribe` leaves no output file. A cancel never signals a host.

#### 8.11.2 Bounds and the client's clock

`ready.limits`, which a model's `limits` may override:

| Key | Bounds | Fake | Real starting value |
|---|---|---|---|
| `start_s` | spawn to `ready` | 15 | 60 |
| `load_s` | one `load`, warm-up included | 10 | 600 |
| `prepare_s` | one `voice.prepare` | 10 | 120 |
| `generate_base_s`, `generate_s_per_char` | one `tts.generate`: base + per char × `text_chars` | 10, 0.05 | 60, 0.5 |
| `transcribe_base_s`, `transcribe_s_per_audio_s` | one `asr.transcribe`: base + per s × `duration` | 10, 0.5 | 30, 2.0 |
| `unload_s` | one `unload` | 10 | 60 |
| `shutdown_s` | `shutdown` to exit | 10 | 120 |

Real values are starting values only: GPU window 1 measures them, and they change only with that
evidence (§15, §16, §17). Fake values are multiplied by `VOXPOP_FAKE_TIME_SCALE` (§9.6.5). For a
leased command the host computes the section's bound and sends it as `max_hold_s`; §10 caps it
with its maximum hold per section. The launcher's quit waits are derived from these bounds (§4).

| Phase | Clock starts at | Bound | On expiry |
|---|---|---|---|
| start | spawn | `start_s` | SIGTERM, a drain request (no CUDA context exists before `ready`); if the process hasn't exited 10 s later, `hung` |
| leased command | `lease acquired` | `max_hold_s`, capped by §10 | `hung` |
| waiting for the lease | send | `lease_wait_s`, or none | the host answers `lease_timeout` |
| unleased command (CPU NQ, a cache hit, a no-op load) | send | its `limits` bound | `hung` |
| `cancel` whose target is outside a section (queued, waiting for the lease, CPU work) | send of the `cancel` | 10 s for the target's terminal event | `hung` |
| `ping` | send | 5 s | logged, and recorded with any later hung state; not a failure by itself |
| `shutdown` | send | `shutdown_s` | `hung` |

`hung` means (PLAN §6 Rule 5; §0 rule 11):
1. The client raises `WorkerError("hung")` to the caller and sets the host's state to `hung`.
2. It sends the host SIGUSR1 once, so its stacks reach the engine log; §10 copies them into the
   evidence.
3. It sends nothing else. A hung host is never killed, and never sent SIGTERM, because of a
   timeout. The lease stays held: by the host, or by the engine through their shared open file
   description (§10).
4. The command stays at the head of the client's FIFO. A late terminal event is matched to it,
   logged and passed to `on_late`, so §10's "Keep waiting" can use it (lesson G6: a command whose
   caller gave up stays in line until answered, so later answers still match).
5. What follows (pausing the GPU lane, the notice, the owner's Keep waiting or Stop) is §10's.

*Decided here:* LyreBird's cancel watchdog (`scheduler.py:1045-1064`), which SIGKILLed a worker 10
s after an unacknowledged cancel, becomes a 10-second bound that marks the host hung, and applies
only outside a section; inside one, the section's `max_hold_s` applies. This supersedes the reuse
note's G5 "kill after 10 s… Verbatim".

#### 8.11.3 Exit codes

| Code | Name | When |
|---|---|---|
| 0 | `EXIT_OK` | after answering `shutdown` |
| 1 | `EXIT_STARTUP_FAILED` | before `ready`: bad arguments, a broken environment, a refused lease fd, a CPU NQ worker with CUDA visible. When stdout works, an `error` with `fatal: true` comes first |
| 2 | `EXIT_FATAL_CUDA` | straight after `error` `cuda` with `fatal: true` (LyreBird SPEC §7) |
| 3 | `EXIT_ORPHANED` | the parent was already gone at start-up (§8.3 step 5) |
| 4 | `EXIT_DRAINED` | a drain ended the process (§8.11.4) |
| 5 | `EXIT_SELFCHECK_FAILED` | `--selfcheck` found a failing check |

A host ends with `os._exit`, never interpreter finalisation: after a CUDA error, finalisation
would run destructors on a broken context, and the reader thread may be blocked in `read`
(LyreBird `_exit_now`, `gpu_worker.py:1420-1431`). A death by signal shows in the client as a
negative return code.

#### 8.11.4 Drain

Draining is how a host stops when the engine can't stop it in order (PLAN §6 Rule 5: if the engine
quits or dies, its hosts drain).

- **Triggers:** SIGTERM (PDEATHSIG when the engine dies, §4's sweep, the client's start-timeout
  request, §10's owner-chosen Stop); SIGINT; stdin EOF without an earlier `shutdown`; a failed
  write to the event pipe. LyreBird exited at once on the last two (`gpu_worker.py:1153-1155`,
  `1178-1180`); VoxPop drains.
- **Steps:**
  1. Take no more commands: a queued one ends with `shutting_down`.
  2. Cancel the running command as §8.11.1 does: it finishes, or stops at its next step.
  3. If it is in a section: end the GPU work (synchronise) and keep holding the lease.
  4. If the process holds a CUDA context and not the lease: acquire the lease, polling as §10
     says, with no time limit, because tearing a context down is GPU-heavy (PLAN §6 Rule 1).
  5. Unload every model, free memory, synchronise.
  6. Exit 4. A draining host never unlocks: the lease is released when the last reference to its
     open file description closes, which is this exit when the engine is gone, or the engine's own
     release once it has reaped the host and VRAM has settled (§10).
- A host that never created a CUDA context skips steps 3–5 and exits 4 at once.
- Events are still written while draining; a failed write is ignored.
- A host stuck in a drain is a hung host. Quit's wait for a draining host is §4's and §10's.

#### 8.11.5 Signals

| Signal | Effect in a host | Sent by |
|---|---|---|
| SIGTERM, SIGINT | drain (§8.11.4) | PDEATHSIG; §4's sweep; the client on a start timeout; §10's owner-chosen Stop |
| SIGUSR1 | a stack dump of every thread to stderr; nothing else | the client, when it marks a host hung |
| SIGKILL | can't be handled | never automatically, except to §10's lease-free orphans from an earlier run, each logged |

A host logs every signal it handles. Before its handlers are installed (§8.3 step 3) SIGTERM still
ends it, which is harmless: a host has no CUDA context before `ready`.

### 8.12 Errors

#### 8.12.1 Codes a host sends

| Code | `fatal` | When | Afterwards |
|---|---|---|---|
| `bad_request` | false | an invalid command (§8.4, §8.6, §8.7); a `fault` on a real host; an unknown model; text over `max_chars` | unchanged |
| `not_loaded` | false | `tts.generate` or `asr.transcribe` for a model that isn't loaded | unchanged |
| `load` | false | a load failed without a CUDA error: missing snapshot, unreadable weights, library error | the model isn't loaded; `models` with `load_failed` |
| `oom` | false | out of GPU memory | memory freed (§8.12.3); loaded models stay; the host stays up |
| `cuda` | true | any other CUDA error | exits 2 at once, holding whatever it holds |
| `voice_unknown` | false | `tts.generate` names a `voice_key` not in that model's cache | unchanged |
| `voice_invalid` | false | `voice.prepare` inputs unusable | unchanged |
| `bad_output` | false | the model's output is unusable (§8.9.1, §8.9.2) | unchanged |
| `lease_timeout` | false | no lease within `lease_wait_s` | unchanged; it never held the lease |
| `lease_error` | true | a lease call failed with anything but `EWOULDBLOCK` | drains (§8.11.4) without further lease calls, exit 4 |
| `shutting_down` | false | a command arrived during `shutdown` or a drain | stopping |
| `internal` | false; true only before `ready` | anything else: a bug, an unexpected exception | up |

#### 8.12.2 Codes the client raises

These never cross the pipe.

| Code | Fatal | When |
|---|---|---|
| `hung` | no: the process lives on | §8.11.2 |
| `exited` | yes | the process exited without a terminal event for an outstanding command (a crash or a signal); `details` gives the exit code or signal and the last stderr line. Inside a section, §10 treats it as a device incident, as it does `cuda`. LyreBird reported this case as `cuda` (`worker_client.py:435-436`) |
| `start_timeout`, `protocol_mismatch`, `wrong_mode`, `code_mismatch`, `env_mismatch`, `cuda_at_start` | yes | §8.5 |
| `not_installed` | yes | the host's environment is missing; the message names its setup command (§14) (LyreBird `worker_client.py:331-334`) |

#### 8.12.3 Out of memory against fatal errors

(LyreBird SPEC §7; lesson G3)
- `torch.cuda.OutOfMemoryError`, and any equivalent an adapter documents, is `oom` and never fatal.
  Inside the same section the host drops every reference to the failed call's tensors, the
  exception and its traceback included, before `gc.collect()` and `torch.cuda.empty_cache()`,
  then synchronises and releases. Out of memory is not an incident: the engine frees memory,
  unloads idle models and retries once (PLAN §6 Rule 5; §10).
- Every other CUDA error is fatal: `torch.cuda.AcceleratorError`; a `RuntimeError` whose text
  holds one of LyreBird's markers (`_CUDA_ERROR_MARKERS`, `gpu_worker.py:778-781`: "CUDA error",
  "CUDA driver error", "CUBLAS_STATUS", "CUDNN_STATUS", "cuDNN error", "device-side assert",
  "illegal memory access", "unspecified launch failure"); and CTranslate2's "CUDA failed with
  error", "cuBLAS failed with status" and "cuDNN failed". The host sends `error` `cuda` with
  `fatal: true`, then calls `os._exit(2)` without unloading, synchronising or unlocking.
- A load that fails with a CUDA error is `cuda`, fatal; any other failed load is `load`.

### 8.13 The engine-side client

`worker_client.WorkerClient` keeps LyreBird's design (`worker_client.py:141-655`): answers matched
to commands through a per-process FIFO, `cancel` bypassing the command lock, sends that never
block, the stderr tail, and a fresh process on the next call after one exits. What changes: no kill
on a timeout or on stop (§8.11.2); the clock of a leased command starts at `lease acquired`; `done`
and `models` replace LyreBird's events; an unexplained exit is `exited`, not `cuda`; the lease
handle is passed at spawn.

```python
class WorkerClient:                       # one per host key; at most one process at a time
    def __init__(self, paths: Paths, *, host: str, fake: bool, device: Literal["cuda", "cpu"],
                 log: Callable[[str], None], lease: LeaseHandle | None) -> None: ...
    state: Literal["stopped", "starting", "idle", "busy", "stopping", "hung"]
    pid: int | None
    ready_info: dict[str, Any] | None
    loaded: dict[str, dict[str, Any]]     # model_key -> {"vram_mb", "voices_cached"}
    async def start(self) -> dict[str, Any]: ...                     # the ready event, or WorkerError
    async def load(self, model_key: str, *, evict: Sequence[str] = (), **opts) -> dict[str, Any]: ...
    async def unload(self, model_keys: Sequence[str] | None = None, **opts) -> dict[str, Any]: ...
    async def prepare_voice(self, cmd: dict[str, Any], **opts) -> dict[str, Any]: ...
    async def generate(self, cmd: dict[str, Any], **opts) -> dict[str, Any]: ...
    async def transcribe(self, cmd: dict[str, Any], **opts) -> dict[str, Any]: ...
    async def cancel(self, req_id: str) -> bool: ...                 # False: not outstanding
    async def ping(self) -> dict[str, Any] | None: ...               # None: no process; never starts one
    async def stop(self) -> int: ...                                 # shutdown; the exit code; never kills
    def request_drain(self) -> None: ...                             # SIGTERM
    def dump_stacks(self) -> None: ...                               # SIGUSR1
# opts: on_progress, on_lease, on_late, lease_wait_s, fault (fake mode only)

class WorkerError(Exception):
    code: str; message: str; fatal: bool; req_id: str | None; details: dict[str, Any]
class Cancelled(Exception):
    req_id: str; at: str
```

- For a GPU process, `start` and `stop` run while the caller holds the host's lease (§10). The
  client never locks or unlocks the lease itself.
- The client has no `kill` method. The only automatic kill is §10's.
- `host_pool.HostPool` replaces LyreBird's `WorkerPool` (`worker_client.py:658-750`): one client
  per host key, the residency tiers and switches of PLAN §6 Rule 2, and the `GpuArbiter`, which
  sends at most one GPU-heavy command at a time across all hosts (§10). The CPU NQ worker sits
  outside the arbiter.

### 8.14 External servers: the shim

(M0 window 2's spike tool; M4.) A served engine (ZONOS3 now; vLLM-Omni or SGLang-Omni later, PLAN
§7 Notes) runs its own server, which can't speak this protocol. Its supervisor starts it through:

```
<env python> -m voxpop_engine.server_shim --home <app home> --host <key> --lease-fd <n> -- <server argv…>
```

The shim does the following, then `exec`s the server:
1. `setsid()`: the server leads its own process group, so it is stopped as a group (PLAN §6 Rule
   7).
2. Arms `PR_SET_PDEATHSIG` with SIGTERM, which survives `exec`: a server whose supervisor dies is
   asked to stop, never killed.
3. Sets the ownership marker in the server's environment: `VOXPOP_OWNER_HOME=<app home>` and
   `VOXPOP_OWNER_HOST=<key>`. §4's sweep matches the marker together with an executable under
   `$VOXPOP_HOME/envs/<key>/`, the install home of §9.8.1 (PLAN §6 Rule 7: the sweep knows the
   server by its environment path); a listener on its port only corroborates (§10).
4. Keeps the lease fd open across `exec`, so the supervisor and the server share the engine's open
   file description (§10).
5. Builds the server's environment from the same allowlist as a host's (§8.2), with no keys or
   tokens (§5).
6. `exec`s `<server argv…>`, or exits 1 if it can't.

The supervisor's lifecycle, its per-request lease and the server's memory budget are §10's and
§17's.

### 8.15 Worker-side modules

These run in every environment's Python, so on the oldest minor in use (3.12), and import only the
standard library, numpy and soundfile at module level (§1.1.2). Every environment contains numpy
and soundfile. §9.7.2 checks both rules.

| Module | Responsibility |
|---|---|
| `protocol.py` | framing, command parsing and validation, events, error and exit codes, the command loop, start-up hardening, drain |
| `gpu_worker.py` | the TTS host entry point; picks the backend for `--host` |
| `nq_worker.py` | the NQ worker entry point |
| `registry.py` | model, host and ParamSpec data (§19) |
| `lease.py` | the lease client (§10) |
| `faults.py` | fault objects and tokens, crash points (§9.5, §9.6.6) |
| `fake_tts.py`, `fake_asr.py`, `fake_device.py` | §9.3, §9.4, §9.6 |
| `server_shim.py` | §8.14 |
| `netguard.py` | the socket guard (§9.7.1) |
| `backends/<engine>.py` | real adapters; they import their libraries only as §8.3 step 8 allows |

`code_sha256` (§8.5) covers exactly these files.

### 8.16 Reserved names (M1+)

Within protocol v1, each defined when it is built: `vad.detect`, `pitch.track` and `spk.embed` (the
NQ worker: VAD, pYIN, ECAPA; M1–M2); `asr.second_opinion` (Parakeet-TDT, batched per chapter;
M2); `enhance.process` (the `enhance` host; M3); `lab.score` (the `lab` host; M4). The matching
`tasks` are `vad`, `pitch`, `spk`, `enhance` and `lab`.

### 8.17 What changes from LyreBird's protocol

| LyreBird (SPEC §7, `b9f631f`) | VoxPop v1 | Because |
|---|---|---|
| PDEATHSIG is SIGKILL | SIGTERM, handled as a drain | PLAN §6 Rule 5 |
| kill on a command timeout, on a stop timeout and from the cancel watchdog | the host is marked hung, never killed | PLAN §6 Rule 5 |
| exit on stdin EOF or a broken event pipe | drain | a host may be inside a GPU section |
| one backend per process; `load.exclusive` | several models per host; `load.evict` | PLAN §5.2 |
| `generate` with a prompt and a duration | `tts.generate`, `asr.transcribe`, `voice.prepare` | TTS and ASR |
| events `loaded`, `unloaded`, `result`, `pong` | `done`, `models` | one terminal event per command |
| `ping` queued behind the running command | answered at once | liveness |
| unknown params and fields ignored | refused | PLAN §2 rule 10 |
| test tokens in the prompt (`#oom`) | the `fault` field; `{{fault:…}}` tokens taken out before normalisation | §9.5 |
| `{**os.environ}` | an environment built from an allowlist | §5 |
| a WAV plus codes | a WAV, or an ASR result document | |
| no lease | lease events; `max_hold_s` | PLAN §6 Rule 1; §10 |

---

## 9. Fake workers, test tiers, the e2e harness and dev commands

Everything is built and tested on fake workers first; real-GPU checks are a separate tier that runs
only in a window the owner gives (PLAN §2 rule 12, §15; §0 rule 14). This section defines the fakes,
fault injection, the three test tiers, isolation, the e2e harness, the M0 slice test, the nine M0
fault tests, milestone exit checks and the dev commands. It adapts LyreBird's fake worker
(`gpu_worker.py` `FakeBackend`), tests (`engine/tests/`), e2e harness (`ui/e2e/harness.ts`) and
launcher self-test (`launcher/LyreBird.cs:4064-4353`).

### 9.1 Principles

1. Below T2, no test loads a real model, opens a model file, creates a CUDA context, takes the real
   lease, writes to the real app home, library or model cache, or makes a paid or network call.
   That includes small CPU models such as Silero VAD (PLAN §2 rules 7 and 12).
2. Every fake is deterministic: the same inputs give byte-identical outputs.
3. A fake gets only what its real counterpart gets. The fake ASR gets only an audio path, so the
   expected text never reaches it.
4. Fakes sit behind the real code: the client, arbiter, lease, take pipeline and database run
   unchanged in fake mode. Fake-only behaviour lives in the `fake_*` modules and `faults.py`;
   other modules reach it only through the seams of §9.6 and the calls this section names (token
   removal, crash points, §9.2's checks).
5. A test that didn't run is reported `not_run` with its reason, never passed (§1.5.4).
6. Test harnesses may SIGKILL fake processes of their own test home while cleaning up. Fakes hold
   no CUDA context, and nothing outside that home is touched. This is test cleanup, not one of
   VoxPop's kills (§0 rule 11).

### 9.2 Fake mode

`python -m voxpop_engine --fake` (§4) runs the whole engine on fakes:
- hosts start with `control`'s Python and `--fake` (§8.1);
- GPU queries, the foreign-GPU guard's samples and scans, the kernel log and Windows' event logs
  come from the fake device (§9.6); the real ones are never opened;
- paid adapters refuse every call, because their SDK constructors raise (§5);
- fault tokens are honoured (§9.5) and crash points armed (§9.6.6).

**Start-up refusals.** The engine refuses to start in fake mode, with `VP_ERROR` code `startup`,
before writing any file; §4 does the checks.

| Refused when | Check |
|---|---|
| the app home is the real one | after `realpath`, it equals `~/.local/share/voxpop` |
| the library is the real one | after `realpath`, it equals `/mnt/c/Users/david/Music/VoxPop`, ignoring case (§1.8.6) |
| the lease directory is the real one | `VOXPOP_GPU_LEASE_DIR` is unset; or it resolves to `~/.local/state/gpu-lease`; or its `nvidia0.lock` has the real lock file's device and inode (§1.8.4) |
| the model cache is the real one | `VOXPOP_MODELS` is unset, or resolves to `~/.local/share/voxpop/models` |
| the port isn't a fake one | fake engines bind 8680–8685 (the launcher's `--fake`) or 8690–8694 (§1.7) |

The real paths are computed from `$HOME`, so tests prove these refusals with a temporary `HOME` and
never touch the real directories (§9.11 test 9).

**Elsewhere:**
- Real mode refuses to start when any `VOXPOP_FAKE_*` variable is set (`VP_ERROR` `startup`), and
  refuses to dispatch text containing `{{fault:` (`bad_request`: "Fault tokens work only in fake
  mode.", §6).
- A fake process given a `--lease-fd` on the real lease file exits 1 before `ready`. The real
  lease file is the one with the device and inode of `~/.local/state/gpu-lease/nvidia0.lock` when
  that exists, or any file whose `/proc/self/fd` link lies in the real lease directory.
- The dev engine (`--dev-no-auth`, port 8690) always runs in fake mode (§5: dev mode runs on
  mocks).
- *Decided here:* fake mode never runs on the real home, library, lease directory or model cache,
  so a fake take can never enter the owner's records. The launcher's `--fake` therefore starts the
  engine on a throwaway root, as its self-test does (§4; §9.8.1).

### 9.3 The fake TTS

`fake_tts.py`, used by every TTS host started with `--fake`.

#### 9.3.1 Models

A fake host serves the same model keys, ModelInfo and ParamSpecs as the real host it stands in for
(§8.6), so every engine path is the same in fake mode, except that `model_rev` is 40 zeros,
`device` and `precision` are `fake`, `installed` is true, and `vram_method` is `fake`.
*Decided here:* with an all-zero revision no record can pass a fake take off as a real model's.

#### 9.3.2 The audio

Speech-like audio whose length follows the text, deterministic per model, voice, seed, text,
settings and faults:

| Element | Rule |
|---|---|
| Words | the text's word tokens (Unicode letters and digits, with `'`, `’` or `-` allowed inside), in order |
| Voice band | from the SHA-256 of `"fake-voice/1\n" + (voice_key or "default")`: a speaking rate `cps` of 12.5–16.5 voiced characters a second, and a base pitch `f0` of 90–240 Hz, log-uniform. The built-in voice is 14.5 cps at 120 Hz |
| One word | one harmonic burst: 8 harmonics at amplitude 1/h; the word's pitch with a 5 Hz, ±3% vibrato; 10 ms raised-cosine attack and release |
| Word length | `max(0.12, letters / cps)` s, × (1 ± jitter), jitter uniform within ±8% |
| Word pitch | `f0 · 2^((u − 1.5·p) / 12)`: u uniform within ±2 semitones; p the word's position in its sentence, 0 to 1, giving 1.5 semitones of declination |
| Pauses | digital silence: 0.07 s between words; 0.25 s after `,`; 0.35 s after `;` or `:`; 0.30 s after `—` or `–`; 0.55 s after `.`, `!`, `?` or `…`; 0.80 s at a newline; 0.15 s before the first word; 0.35 s after the last |
| Level and grid | normalised to a peak of exactly 0.5 (−6 dBFS), then every sample rounded to a multiple of 2⁻¹² |
| Format | the model's native rate, mono |
| Randomness | one PCG64 generator, seeded from the first 8 bytes of the SHA-256 of the canonical JSON (§1.4.3) of `{"v": 1, "model_key", "voice_key", "seed", "text", "params": params_resolved, "fault": [...]}` |

Settings with an effect, so the capability-test machinery (PLAN §2 rule 10; §15) finds something
on fakes:
- `exaggeration` scales the per-word pitch spread by `exaggeration / 0.5`;
- `cfg_weight` multiplies every word and pause length by `1.15 − 0.30 · cfg_weight`;
- `temperature` scales the jitter by `temperature / 0.8`.

Every other setting has no effect, so a capability test on fakes finds it unmeasurable. The text is
whatever the host receives: from M1 that is the normalised spoken text, so the fake says
"nineteen eighty-four" where the manuscript had "1984", and NQ's comparison is exercised as it will
be on real takes.

Properties `test_fake_tts.py` checks (T0):
- identical inputs give a byte-identical WAV and sidecar; a different seed gives different audio;
- `duration` is within ±15% of the nominal length: lead-in, tail, every word's nominal length and
  every pause;
- every sample is a multiple of 2⁻¹², the peak is 0.5 (faults aside), and pauses are exact zeros;
- the sidecar's word intervals match the voiced samples to within 1 ms.

#### 9.3.3 Timing and behaviour

- A load takes 0.5 s, a `voice.prepare` 0.2 s, and a generation `VOXPOP_FAKE_SEC_PER_SEC` ×
  `duration` (default 0.05), times any `slow` factor. Each runs in 20 ms steps that check for a
  cancel (LyreBird `_simulate_steps`, `gpu_worker.py:757-775`), so fake models are
  `cancel: "step"`.
- `vram_peak_mb` and `vram_reserved_mb` are the loaded models' fake budgets; the host registers
  its reservation with the fake device (§9.6.2).
- At every `load` the fake backend writes one line with `print()` and one with `os.write(1, …)`,
  so the stdout-purity test (§9.7.1) always has stray output to catch.
- `voice.prepare` checks that each `ref_audio` file decodes (`voice_invalid` otherwise); its
  conditioning is the voice band itself.

#### 9.3.4 The sidecar

Before answering `done`, the fake TTS records what it said in
`<app home>/fake/sidecars/<audio key>.json`:

```json
{"schema": 1, "kind": "fake_tts_sidecar", "audio_key": "<64 hex>", "model_key": "chatterbox-en",
 "voice_key": null, "seed": 1234567, "text": "It was a bright cold day in April.", "sample_rate": 24000,
 "frames": 107520, "duration": 4.48, "fault": [{"name": "garble", "at": "generate", "value": 1}],
 "said": [{"word": "It", "start_s": 0.15, "end_s": 0.27, "f0_hz": 121.4, "heard_as": null, "probability": 0.97}],
 "speech": [[0.15, 1.92], [2.47, 4.13]],
 "asr": {"deaf": false, "fail": false, "slow": 1.0, "hang_s": null, "mishear": []}}
```

- `audio_key`: the SHA-256, as hex, of the audio's samples read as float64, multiplied by 4096,
  rounded, and stored as little-endian int16, frames × channels interleaved. The fake writes on
  the 2⁻¹² grid, so the key is the same whether read from its WAV or from any 16- or 24-bit FLAC
  the engine makes of it. *Decided here:* this is the review's "keyed by the audio's sha256", made
  to survive the WAV-to-FLAC step.
- `said`: the words actually voiced, after faults. Each carries the punctuation that followed it
  in the text, its burst's start and end, its pitch, `heard_as` (the word the fake ASR will report
  instead, for `mishear`) and the probability the fake ASR will report.
- `speech`: the voiced intervals; the fake VAD's answer.
- Written via `.part` and rename. If a sidecar with that key already exists it must be
  byte-identical (§9.1 rule 2); otherwise the call fails with `internal` ("fake sidecar
  collision").
- `<app home>/fake/` exists only in fake mode.

### 9.4 The fake ASR

`fake_asr.py`, used by `nq_worker --fake`. For `asr.transcribe` it:
1. Reads `audio`, computes its audio key (§9.3.4), and loads
   `<app home>/fake/sidecars/<key>.json`. No sidecar: `error` `bad_request` ("The fake ASR has no
   record of this audio.").
2. Reports `words`: each `said` entry (`heard_as` when set), with its interval and probability.
   Probabilities are 0.90–0.99, fixed per word by a hash of the key and the word's index; a
   misheard word gets 0.30.
3. Reports `text` as the words joined by single spaces, and one segment per sentence with
   `avg_logprob` the mean log probability, `no_speech_prob` 0.01 (0.95 when nothing was said) and
   `compression_ratio` computed from the segment text as Whisper computes it (text length over
   zlib-compressed length), so a `repeat` loop raises it.
4. Reports `vad` from the sidecar's `speech`. This is the fake VAD: Silero VAD is never loaded in
   a test (PLAN §2 rule 12).
5. Applies ASR faults (§9.5) from the sidecar and from its own command's `fault`: `deaf`,
   `asr_fail`, `asr_slow`, `asr_hang`, `mishear`.
6. Takes `0.5 × VOXPOP_FAKE_SEC_PER_SEC × duration` seconds, times any `asr_slow` factor.
7. Reports `judge` as `{"model_key", "model_rev": "<40 zeros>", "runtime": "fake-asr",
   "runtime_version": "1", "ctranslate2": null, "compute_type": "fake", "device": "fake",
   "cuda_build": null, "cudnn": null, "settings": {}}`, so fake verdicts get a judge id of their
   own and are never compared with a real judge's (PLAN §10).
8. Never opens a GPU device, whatever its placement.

M1+: `pitch.track` answers from the sidecar's `f0_hz` (a real pYIN may also run on the fake audio,
which is voiced at known pitches); M1 adds `asr_digits` and `asr_us_spelling` faults (number words
written as digits and British spellings written American, as Whisper does) for NQ's matching, and
composed sidecars, with a key that survives gain, for assembled masters.

### 9.5 Fault injection

#### 9.5.1 Tokens in text

A test puts faults into a line's text as tokens: `{{fault:<name>[@<at>][=<value>]}}`, for example
`The bell rang twice.{{fault:garble=2}}` or `{{fault:cuda@load}}Hello.`

- Grammar: `\{\{fault:([a-z][a-z0-9_]*)(?:@([a-z]+))?(?:=([0-9]+(?:\.[0-9]+)?))?\}\}`.
- In fake mode the dispatcher removes every token before anything else reads the text, so
  normalisation, the expected spoken text NQ compares against, the take's spoken text and the
  host's `text` never contain one. The faults go into the `fault` field of the commands the work
  item causes (§9.5.2).
- An unknown name, a malformed token or a name given twice in one text: `bad_request` from the API
  (§6). Real mode refuses any text containing `{{fault:` (§9.2).
- A fake take records the faults it was made with in its resolved settings
  (`params_resolved.fault`), for diagnosis.
- *Decided here:* tokens are removed before normalisation, because the normaliser and NQ would
  otherwise treat them as words. This adapts LyreBird's prompt tokens (`#oom`, `gpu_worker.py:92`)
  to text that is normalised and checked.

#### 9.5.2 The `fault` field

```json
"fault": [{"name": "cuda", "at": "generate", "value": 0.25}]
```

A list of `{"name", "at", "value"}` objects (`at` and `value` optional), allowed on any command
(§8.7) and honoured only by `--fake` processes. The dispatcher places token faults by stage:
- `at: "load"`: on the `load` it sends for that work item; if the model is already loaded, on the
  `tts.generate`, which then fails as that load would have (as LyreBird's fake did,
  `gpu_worker.py:732-737`);
- `at: "prepare"`: on its `voice.prepare`;
- ASR faults: on `tts.generate`; the fake TTS records them in the sidecar for the fake ASR;
- every other fault: on `tts.generate`.

Protocol tests set the field directly.

#### 9.5.3 Catalogue

| Name | `at` (default) | `value` (default) | Effect | Shows up as |
|---|---|---|---|---|
| `garble` | generate | words (1) | that many words of 3 or more letters, chosen by the generator, are voiced reversed ("lantern" → "nretnal") | substitutions |
| `truncate` | generate | fraction (0.6) | only the first ⌈fraction × words⌉ are voiced, and the audio ends 30 ms after the last burst | missing words; a truncated ending (PLAN §10 item 5) |
| `repeat` | generate | repeats (3) | one word is voiced that many extra times in a row | a loop; a higher compression ratio |
| `insert` | generate | words (3) | that many words of "thank you for watching and please subscribe" are inserted at one boundary | an inserted run (PLAN §18) |
| `gap` | generate | seconds (2.5) | that much digital silence inside the text | a gap over 2.0 s (PLAN §10 derailment gate) |
| `silent` | generate | — | all zeros at the nominal length; `said` and `speech` empty | no words heard |
| `clip` | generate | — | voiced bursts scaled until 5% of voiced samples sit at exactly ±1.0 | clipping (PLAN §10 item 5) |
| `hot` | generate | peak (1.6) | the output peaks above full scale | the engine's gain or clipping record (§13). The fake ASR can't find the stored take, whose samples changed |
| `nan` | generate | — | NaN samples | `error` `bad_output` from the host |
| `oom` | generate, or load | — | `error` `oom` | not fatal |
| `cuda` | generate, or load or prepare | fraction of steps (0.25) | `error` `cuda`, fatal, exit 2, inside the section while holding the lease | a device incident |
| `crash` | generate | fraction (0.25) | the host SIGKILLs itself inside the section, sending no event | `exited`; a device incident |
| `load_fail` | load | — | `error` `load` | the model isn't loaded |
| `voice_invalid` | prepare | — | `error` `voice_invalid` | |
| `voice_unknown` | generate | — | `error` `voice_unknown`, once, as after a restart | one prepare-and-retry |
| `slow` | generate | factor (20) | the generation takes that many times longer | |
| `hang` | generate | seconds (for ever) | after acquiring the lease, blocks that long, ignoring cancel, SIGTERM and stdin; SIGUSR1 still dumps the stacks | `hung` |
| `fork` | generate | seconds (30) | inside the section, `os.fork()`s a child that sleeps that long, then fails as `cuda` | §9.11 test 7 |
| `unseeded` | generate | — | the seed is left out of the generator's seed; `seed_used` null | the seed-ignored class (§15) |
| `nondeterministic` | generate | — | 16 random bytes join the generator's seed | the not-reproducible class (§15) |
| `mishear` | asr | words (1) | the audio is unchanged, but that many words get a reversed `heard_as` at probability 0.30 | an uncertain mismatch (PLAN §10 item 4) |
| `deaf` | asr | — | the fake ASR hears nothing although `speech` isn't empty | an empty transcript with speech (PLAN §10 item 7) |
| `asr_fail` | asr | — | `error` `internal` | NQ not run |
| `asr_slow` | asr | factor (20) | transcription takes that many times longer | |
| `asr_hang` | asr | seconds (for ever) | the fake ASR blocks that long | a hung CPU worker |

The fake TTS applies the generate, load and prepare faults; the fake ASR applies the `asr` ones,
which the fake TTS only records. LyreBird's `#oom`, `#cuda`, `#loadfail`, `#silent`, `#clip` and
`#slow` keep their meanings; `loadfail` is spelt `load_fail` (§1.1.3).

### 9.6 The fake device and other seams

#### 9.6.1 The control file

`<app home>/fake/device.json` scripts the fake machine. Tests write it atomically (`.part` and
rename), the seams read it on every query, and a missing file means every default.

| Field | Default | Drives |
|---|---|---|
| `schema` | 1 | §1.6 |
| `total_mb` | 32607 | the device total (PLAN §5.4) |
| `foreign_used_mb` | 0 | memory other apps use, as the WSL device-wide query reports it |
| `windows_used_mb` | null, meaning the WSL figure | Windows `nvidia-smi.exe` memory, for the guard |
| `windows_util_pct` | 0 | Windows utilisation, for the guard and the rolling record |
| `foreign_procs` | `[]` | processes the guard's scan finds: `[{"app", "pid", "cmdline", "side": "wsl" or "windows"}]` |
| `settle` | true | false: the memory of exited fake hosts is never freed |
| `settle_s` | 0.5 | seconds after a fake host exits until its memory is freed |
| `smi_fail` | false | device queries fail, so their readings are `not_measurable` |
| `kernel_log_readable` | true | the start-up readability check (§10) |
| `kmsg` | `[]` | lines the fake kernel log yields |
| `windows_events` | `[]` | records the fake Windows event query returns |

#### 9.6.2 Fake VRAM

Each fake GPU process writes `<app home>/fake/vram/<pid>.json`
(`{"schema": 1, "pid", "start_ticks", "reserved_mb"}`) whenever its reservation changes. The fake
device-wide query reports used memory as `foreign_used_mb`, plus the reservations of live fake
processes, plus those of exited ones not yet settled. A process counts as exited at the first query
that finds its pid gone, or reused (its start ticks differ). Its memory is freed `settle_s` later,
or never when `settle` is false.

#### 9.6.3 Other seams

| Real source (§10) | In fake mode |
|---|---|
| WSL `nvidia-smi` or NVML device memory | §9.6.2 |
| Windows `nvidia-smi.exe` through interop | `windows_used_mb`, `windows_util_pct` |
| WSL `/proc` and Windows command-line scans | `foreign_procs` |
| `/dev/kmsg`; Windows' System and Application logs | `kmsg`, `windows_events`; the real ones are never opened |
| driver, WSL kernel and torch/CUDA versions | the fixed string `fake` |
| tray and Chrome notifications | delivered as usual: they are VoxPop's own |

#### 9.6.4 The section ledger

Every fake GPU process, and the test helper that plays another app (§9.11), appends a line to
`<app home>/fake/sections.log` on entering a GPU section (straight after `lease acquired`) and on
leaving it (just before unlocking): `<enter|exit> <monotonic ns> <pid> <host> <req_id>`. Each line
is a single `write` on an `O_APPEND` descriptor, and `CLOCK_MONOTONIC` is shared by every process.
A test replays the ledger: at no instant may more than one process be inside a section.

#### 9.6.5 Fake time

| Variable | Default | Effect |
|---|---|---|
| `VOXPOP_FAKE_SEC_PER_SEC` | 0.05 | wall seconds per second of fake audio generated; transcription takes half that (LyreBird `LB_FAKE_SEC_PER_SEC`) |
| `VOXPOP_FAKE_TIME_SCALE` | 1.0 | 0 < value ≤ 1; multiplies every GPU-safety timer of §10 (settle deadline, back-off, maximum hold, minimum residency, idle unload, breaker windows, the cancel bound) and the fake `limits` (§8.11.2) |

Only fake processes and the fake engine read them. A test that shrinks the timers shrinks the fake
pace with them, so ordinary fake work stays well inside its bounds.

#### 9.6.6 Crash points

`VOXPOP_FAKE_CRASH_AT=<point>[#<n>]` makes the fake engine SIGKILL itself the n-th time (default 1)
it reaches `<point>`. M0's points, called by §13's take pipeline:

| Point | Where |
|---|---|
| `take.part_written` | the take's FLAC `.part` file written and fsynced, before its rename |
| `take.file_placed` | the FLAC in place, before the database transaction |
| `take.in_transaction` | inside the take's transaction, after its writes, before `COMMIT` |
| `take.committed` | after `COMMIT`, before the event is published |

A section adds points by name when it needs one. An unknown point stops the engine at start-up
(`VP_ERROR` `startup`).

### 9.7 Test tiers

| Tier | Runs in | Workers | GPU, lease and models | Network and paid calls | When |
|---|---|---|---|---|---|
| T0 | `control`, with pytest from `engine/`; the UI's own tests; the e2e harness | fakes only | none; a test lease directory | loopback only; paid constructors raise | on every change |
| T1 | each environment's own Python | the fake host loop, and the real backend's imports | no CUDA context, no lease, no model file opened | none | after building or changing an environment, and before a GPU window |
| T2 | real hosts under a test home | real | the real lease; real weights, read-only; CUDA | none | only in an owner's GPU window |

#### 9.7.1 T0

- Command: `engine/py.sh -m pytest -q` (§9.13). `engine/pytest.ini` keeps `testpaths = tests`, so
  T2's folder is never collected by accident.
- `engine/tests/conftest.py` (LyreBird's, extended) gives each test fresh roots (§9.8.1) and, for
  every test (autouse):
  - **the socket guard:** connections only to loopback (127.0.0.0/8, `::1`) and Unix sockets. Any
    other `connect`, `connect_ex` or name lookup raises `NetworkBlocked`. A test may also allow
    this machine's own interface addresses through the `own_addresses` fixture (the relay tests
    need the WSL address). Processes a test starts get `VOXPOP_NETGUARD=1`, which the engine,
    `gpu_worker` and `nq_worker` honour first thing (§8.3 step 1);
  - **the paid guard:** every paid SDK client constructor importable in `control`
    (`anthropic.Anthropic`, `anthropic.AsyncAnthropic`, `openai.OpenAI`, `openai.AsyncOpenAI`, and
    any that §5's paid layer adds) raises `PaidCallBlocked`;
  - **the path check:** every path the test's `Paths` resolves differs from the real one
    (§1.8.9).
- Cross-module scenario tests live in `engine/tests/scenarios/`, helpers in `engine/tests/helpers/`;
  unit tests are `engine/tests/test_<module>.py` (§1.1.2).
- Real backends are tested with stub libraries in place of torch and the model packages, which
  pins the exact calls without importing the real ones (LyreBird's `test_worker_backends.py`
  pattern).
- Live-engine tests start `python -m voxpop_engine --fake` on exactly 8691–8693. A busy port fails
  the test with `port_in_use`.
- The UI's T0 is `npm run typecheck`, `npm test` and `npm run build` (§9.13).

M0's T0 inventory, beyond each module's own unit tests:

| File | Checks |
|---|---|
| `test_protocol.py` | framing; the 1 MiB limit; parsing and refusals (§8.4); ParamSpec validation (§8.6); a real-mode parser refusing `fault`; event shapes; exit codes |
| `test_gpu_worker_fake.py` | every stdout line is JSON despite the fake's stray prints; `ready`'s fields; load, evict and unload with their `models` events; voice cache hit, miss and LRU eviction; `voice_unknown` and the one retry; generation telemetry; cancel in every case of §8.11.1; `ping` answered within 1 s during a long generation; progress rules; `oom`; `cuda` → exit 2; `crash` → `exited`; `hang` → `hung`, with stacks and no signal but SIGUSR1; lease events against a held test lease; `lease_wait_s`; stdin EOF → drain, exit 4; parent gone → exit 3; PDEATHSIG → drain; an engine SIGKILLed takes its hosts with it by draining. (Rewrites LyreBird `test_worker_fake.py:1001-1165`.) |
| `test_nq_worker_fake.py` | the same for `asr.transcribe`; the result document and word validation; the CPU placement refusals |
| `test_worker_client.py` | FIFO matching; bypass commands; the clocks and bounds of §8.11.2; late answers; every client code of §8.12.2 |
| `test_fake_tts.py`, `test_fake_asr.py`, `test_faults.py` | §9.3–§9.5: determinism, length, the grid, sidecars, every fault, the token grammar and its removal |
| `test_backend_chatterbox.py` | the parity adapter against stubs (§15) |
| `test_backend_faster_whisper.py` | the NQ adapter against stubs (§16) |
| `test_isolation.py` | §9.2's refusals; the guards above; `import torch` failing in `control` (§0 rule 10) |
| `scenarios/test_slice.py` | §9.10 |
| `scenarios/test_fault_*.py` | §9.11's nine |
| also | §1.1.1's copy-hygiene test; §4's sweep test against `/proc` fixtures of a LyreBird engine and worker; §9.12's database tests |

#### 9.7.2 T1

For each environment (M0: `control`, `chatterbox`, `nq`), `engine/selfcheck.sh [<env>…]` runs,
each with a temporary home and no lease:
1. **Fake loop:** `<env>/bin/python -m voxpop_engine.gpu_worker --host <key> --home <tmp> --fake --selfcheck`
   (`nq_worker` for `nq`; `--host chatterbox` for `control`). The worker-side modules (§8.15) must
   import and run on that interpreter: an in-process round trip of `ready` → `load` →
   `tts.generate` or `asr.transcribe` → `shutdown` with the fake backend, with torch never
   imported.
2. **Real imports** (not for `control`): `<env>/bin/python -m voxpop_engine.gpu_worker --host <key> --home <tmp> --selfcheck`,
   or `nq_worker --device cpu` with `CUDA_VISIBLE_DEVICES` empty. With
   `PYTORCH_NVML_BASED_CUDA_CHECK=1`, it imports the backend's start-up modules and the libraries
   its `load` imports, reports their versions, and runs §14's check that the environment matches
   its lock. Torch hosts also check that `sm_120` is among torch's compiled architectures (LyreBird
   `check_torch`, `setup/setup-backends.sh:54-62`), then require `torch.cuda.is_initialized()` to
   be false. The NQ worker requires `ctranslate2` to be exactly 4.9.2 (§16) and `libcuda.so` to be
   unmapped. No weights are opened, no model is built, no lease is taken.
3. **`control`:** `import torch` fails.

Each self-check prints one line,
`{"schema": 1, "kind": "selfcheck", "host", "env", "mode": "fake" or "real", "checks": [{"name", "state", "detail"}], "result": "pass" or "fail"}`,
with §1.5.4's states, and exits 0 or 5. `selfcheck.sh` prints one summary line per environment and
exits non-zero if any fails. §14's environment health check and the first-run checklist reuse it
(PLAN §4.4).

#### 9.7.3 T2

- Tests live in `engine/tests_gpu/` and run with `engine/py.sh -m pytest -q tests_gpu --gpu`
  (§9.13).
- The session reports every test `not_run`, with the reason, unless all of these hold at its start
  and again before each test:
  1. `--gpu` was given, and `VOXPOP_GPU_WINDOW` equals today's UTC date (`YYYYMMDD`): the owner's
     go-ahead for that day's window (PLAN §19.8; §17). *Decided here:* a flag that holds a date
     can't carry an old go-ahead into another day.
  2. `VOXPOP_GPU_LEASE_DIR` is unset, so the real lease is used, and a preflight acquires it within
     60 s and releases it (§10).
  3. The foreign-GPU guard reports the card idle (§10).
  4. No other VoxPop engine is running (§4's pid file).
- Each T2 session gets a fresh home in `/tmp/vp-gpu-<8 hex>/`, the real model cache (read-only) and
  the real environments.
- Which checks run in which window, and where their records go, is §17's (smoke tests, probes, the
  golden set, the NQ probe, RAM peaks). This section defines only the tier and its guards.

### 9.8 Isolation

#### 9.8.1 Roots

Every test, live engine, e2e run, self-test and dev engine gets a fresh root (§1.8.9):

| Use | Root | Made by |
|---|---|---|
| pytest unit tests and live engines | `/tmp/vp-test-<8 hex>/` | conftest |
| e2e | `/tmp/vp-e2e-<8 hex>/` | `ui/e2e/harness.ts` |
| launcher self-test | `/tmp/vp-launcher-selftest-<8 hex>/` | `VoxPop.exe --selftest` (§4) |
| launcher fake mode | `/tmp/vp-fake-<8 hex>/` | `VoxPop.exe --fake` (§4) |
| dev engine | `/tmp/vp-dev-<8 hex>/` | `engine/dev-engine.sh` |
| T2 | `/tmp/vp-gpu-<8 hex>/` | the T2 conftest, with the real lease and model cache (§9.7.3) |

- Each root holds `home/`, `library/`, `lease/` and `models/`. `models/` stays empty, because fakes
  read no weights. The engine gets `--home <root>/home` and `--library <root>/library`, with
  `VOXPOP_GPU_LEASE_DIR=<root>/lease` and `VOXPOP_MODELS=<root>/models`, so §1.8.3's tool caches
  fall under `<root>/home/cache/` and `<root>/models/hf/`.
- Environments (`envs/`) and Python builds (`python/`) are read from the install home
  (`VOXPOP_HOME`, default `~/.local/share/voxpop`), as LyreBird's `install_home` is
  (`config.py:82-95`). Tests run them and never write to them.
- From M1, a suite that must check library files through Windows paths and `/mnt/c`'s semantics
  puts `library/` under `%TEMP%\vp-e2e-<8 hex>\`, as LyreBird's harness does (§20).

#### 9.8.2 Ports

8690: the dev engine. 8691–8693: pytest's live engines. 8694: e2e and the launcher self-test. 8695:
Vite. 8696: the UI mock. 8697: fake served-engine servers (M4). All bind exactly (§1.7), and a busy
port fails with `port_in_use`. The e2e suites run one at a time, and never while the self-test
runs, because both use 8694.

#### 9.8.3 Leftovers and clean-up

- `ui/e2e/wsl-procs.sh <home> [--kill]` (LyreBird's, adapted) lists the processes of one test home:
  engines and hosts whose argv holds `--home <home>`, and servers whose environment holds
  `VOXPOP_OWNER_HOME=<home>`. With `--kill` it SIGKILLs only matches whose argv holds `--fake`. It
  never touches a real host, or anything outside that home. The pytest helper
  `tests/helpers/procs.py` does the same.
- A test or harness fails if any process of its home is left after its engine stops; only then does
  it clean up with `--kill`.
- Temporary roots are removed after a run, with a guard on their name pattern (LyreBird
  `removeTempDirs`, `harness.ts:339-346`). A failing pytest keeps its root and prints the path.

### 9.9 The e2e harness and the launcher self-test

#### 9.9.1 The harness

`ui/e2e/harness.ts` (LyreBird's, adapted) runs a real engine in fake mode in WSL, drives the
installed Chrome headless with `playwright-core`, and holds the helpers the suites share.
- `Engine.start({auth: "launcher" | "dev", fakeSecPerSec?, timeScale?, crashAt?})` makes the root
  (§9.8.1) and runs
  `wsl.exe -d <distro> --exec /bin/bash <repo>/engine/run-engine.sh --fake --port <port> --home … --library …`,
  with `--launcher-stdin` and a random secret, or `--dev-no-auth`. It passes
  `VOXPOP_GPU_LEASE_DIR`, `VOXPOP_MODELS`, `VOXPOP_NETGUARD=1` and any `VOXPOP_FAKE_*` values
  through `WSLENV` with the `/u` flag. It waits up to 90 s for `VP_READY`, then up to 30 s for
  `/api/health` to answer from Windows (LyreBird `harness.ts:170-204`).
- `engine.device(patch)` writes `fake/device.json`; `engine.ledger()` reads the section ledger;
  `engine.api()` calls the API as the launcher; `engine.stop("admin" | "stdin")` stops the engine
  and proves nothing is left (§9.8.3; LyreBird `harness.ts:306-336`).
- `launchChrome()` starts `VOXPOP_E2E_CHROME`, or the installed Chrome: headless, muted, with a
  throwaway profile. Never a downloaded browser, never Edge.
- Variables (§1.1.1): `VOXPOP_E2E_PORT` and `VOXPOP_E2E_AUTH_PORT`, both default 8694 and movable
  only to 8691–8693 (§1.7); `VOXPOP_E2E_CHROME`; `VOXPOP_E2E_DISTRO` (default `Ubuntu`).
- `npm run e2e` runs the suites one at a time, with Node's type stripping (erasable TypeScript
  only).

#### 9.9.2 M0's suites

| Suite | Covers |
|---|---|
| `auth.e2e.ts` (LyreBird's, adapted) | launcher secret → nonce → cookie; the Host and Origin checks, kept in dev mode (§5) |
| `slice.e2e.ts` (new; replaces `app.e2e.ts`) | §9.10 through the UI |
| `status.e2e.ts` (new) | while `tests/helpers/lease_holder.py` holds the test lease, the status chip (§18) names the holder (`otherapp`, its pid); it clears when the holder lets go |

`e2e/shots.ts` comes back with M1's walkthrough. M0's gallery screenshots use the mock and
`mock/shoot.ts` (§18).

#### 9.9.3 The launcher self-test

`VoxPop.exe --selftest` (§4; LyreBird `SelfTest`, `LyreBird.cs:4064-4353`, renamed) checks the
launcher headless, without the tray or Chrome, and prints a PASS or FAIL report. The engine runs
with `--fake` on 8694, on a fresh `/tmp/vp-launcher-selftest-<8 hex>/` root, with its `lease/` and
`models/` passed as §9.8.1 says. The checks are LyreBird's (paths, `wsl.exe`, Chrome found but not
started, engine start, Windows-side health directly or through the relay, auth required, nonce,
admin status, host RAM, relay, quit chain, clean-up) plus:
- the engine reports fake mode, and its `/api/health` carries this launch's health token (§6);
- after the quit chain, no process of the root is left (§9.8.3);
- the root is removed.

The exit code is 0 only if every check passed.

### 9.10 The M0 slice test

The end-to-end fake slice (PLAN §15 M0's "done when"): perform-line API → arbiter → fake TTS host →
fake NQ worker → FLAC take with its provenance and database row → event → playback. It has two
forms with the same assertions where they overlap:
- **T0:** `engine/tests/scenarios/test_slice.py`, a live fake engine on 8691, driven through the API
  (§6) and its events (§7);
- **e2e:** `ui/e2e/slice.e2e.ts`, with launcher auth, driven through the page §18 provides for M0's
  slice in headless Chrome.

Steps and assertions:
1. Perform the line `It was a bright cold day in April, and the clocks were striking thirteen.` on
   `chatterbox-en`, with its built-in voice and default settings, through §6's perform-line route
   (e2e: through the page).
2. That work item's events (§7) arrive in order: queued, lease acquired, take created, NQ checked.
   The section ledger shows one enter-and-exit pair for the generation, plus one for the load if
   the model wasn't loaded.
3. The segment has exactly one take. Its provenance (§12) holds: engine `chatterbox`; model
   `chatterbox-en`; `model_rev` of 40 zeros; `control`'s `env_lock_sha256`, or null where
   `control` has no stamp; device and precision `fake`; the dispatch's seed, equal to `seed_used`;
   `params_resolved` holding every `chatterbox-en` setting; its passes with their generative flags
   (§13); and a spoken text equal to the line.
4. The take's file is a FLAC (`fLaC` magic) at its stored `work:` path (§1.8.8). It decodes to the
   host's reported `sample_rate`, and to its `frames` and `duration` within one frame, and its audio
   key equals the sidecar's (§9.3.4): the take is losslessly the audio the host made.
5. The temporary WAV and every `.part` file are gone from `<home>/tmp/`.
6. The take has one NQ check (§12, §16), with the fake judge, a transcript equal to the line's
   words, and the state §16 defines for an exact match.
7. The audio route (§6) serves the take as `audio/flac` and honours a `Range` request. In the e2e
   form, the page's player plays it (muted): `currentTime` advances and `ended` fires.
8. **Fault variant** (`{{fault:garble}}` appended to the line): the take is made; its NQ check shows
   the substitution, in the non-pass state §16 defines; neither the spoken text nor NQ's expected
   text contains `{{fault:`.
9. On stop, the engine exits 0 after printing `VP_EXIT`, no process of its home is left, and the
   lease file is free (a probe takes `LOCK_EX|LOCK_NB` at once).

### 9.11 The nine M0 fault tests

All T0, on fakes, in `engine/tests/scenarios/`, each on its own fresh root, with
`VOXPOP_FAKE_TIME_SCALE` at 0.05 or less where a wait would otherwise be long (PLAN §15 M0; the
review's item 1). The behaviour and its numbers are §10's; these tests pin them.

The helper `tests/helpers/lease_holder.py` plays another app:
`py.sh -m tests.helpers.lease_holder --lease-dir <dir> --home <home> --hold-s <s> --gap-s <s> --times <n>`.
It opens the test lease file through its own open file description, takes `LOCK_EX`, writes §10's
holder note with `app` set to `otherapp`, appends section-ledger lines, holds for `--hold-s`,
releases, waits `--gap-s`, and repeats.

| # | Test | Set-up | Must hold |
|---|---|---|---|
| 1 | `test_fault_foreign_holder.py`: another app holds the lease | the helper holds for 3 s, 5 times, with 0.2 s gaps; Tier 2 forced on, with the fake `chatterbox` host and the fake NQ worker in GPU placement both resident; 10 lines queued | While the helper holds, each waiting host's `lease waiting` names the helper's pid and `otherapp`, and the status (§6, §7) shows that holder. The section ledger never shows more than one process inside a section. Every line completes, with its `lease_wait_s` recorded. Cancelling a line whose command is waiting ends it with `cancelled`, `at: "lease_wait"`, and that command never held the lease. |
| 2 | `test_fault_cuda_incident.py`: a CUDA incident | lines A (`{{fault:cuda}}`), B and C queued; the fake NQ worker in GPU placement resident | When A's host reports `cuda` and exits 2: admission stops; every other GPU process is stopped with `shutdown` under the engine's hold (exit 0, never killed); the engine waits for the fake VRAM to settle; the hosts restart; a canary line renders, with finite, non-empty audio, before anything else; A is requeued with its infrastructure count at 1 and its content attempts unchanged; B and C complete. Two more `{{fault:cuda}}` lines within §10's breaker window trip the breaker: the GPU lane pauses with a notice (§7). Resuming runs the canary before any queued line. Restarts back off as §10 says. |
| 3 | `test_fault_vram_never_settles.py`: VRAM never settles | `device.json` `settle: false`; one line with `{{fault:cuda}}`; the NQ worker on the CPU, with a check queued | After §10's settle deadline: the GPU is "wedged"; the GPU lane is paused; a notice says a WSL restart is needed and lists what it would also stop; no host restarted and no canary ran; the engine still holds the lease (a probe can't take it); the queued CPU NQ check completes. An engine restarted on the same root, with `settle: true`, comes back paused. |
| 4 | `test_fault_poison_pill.py`: a line crashes its host twice | line P (`{{fault:cuda}}`) and lines Q and R; the studio attended (§10) | P is dispatched exactly twice (`<item>:1` and `<item>:2`). After its second incident it is quarantined with the engine key and a text excerpt (§10, §12) and never dispatched again. Q and R complete. |
| 5 | `test_fault_hung_host.py`: a host hangs | line H (`{{fault:hang}}`); the NQ worker on the CPU, with a check queued for an earlier take | H's host acquires the lease and stops answering. After `max_hold_s` the client raises `hung`, the host is marked hung, and the GPU lane pauses with a notice. The host got SIGUSR1, and its stacks are in the engine log and the hung host's evidence (§10). The host is still alive afterwards (its pid exists and isn't a zombie), and its log shows no handled signal but SIGUSR1. The lease is still held. The CPU NQ check completes meanwhile. "Keep waiting" (§10, through §6) changes nothing. Variant `{{fault:hang=2}}`, under "Keep waiting": the host comes back by itself, and its late `done` becomes the take through `on_late`. The test itself ends the hung fake in clean-up (§9.1 rule 6). |
| 6 | `test_fault_engine_killed.py`: the engine is killed mid-write and mid-transaction, once per crash point of §9.6.6 | engine 1 on 8691 performs line A, whose take is recorded (and circled, as §6 provides in M0); clean stop. Engine 2, same root, `VOXPOP_FAKE_CRASH_AT=<point>`, performs line B and SIGKILLs itself | Engine 2's hosts drain and exit (PDEATHSIG SIGTERM): their pids go, and their logs end with the drain line; nothing killed them. Engine 3, same root, no crash variable: starts paused, with a reason (§10, §13); A's take, its file and its circled state are intact; B has no take row before `COMMIT`, exactly one at `take.committed`, never two; no `.part` file is left; a placed FLAC with no row (`take.file_placed`, `take.in_transaction`) is in `work/_quarantine/` (§13); B's work item is back in the queue. After resume, B ends with exactly one take; nothing of engine 2 is left; the lease is free. |
| 7 | `test_fault_forked_child.py`: a host forks a child, then dies | one line with `{{fault:fork=3}}` | The child holds no descriptor of the lease file: no entry in `/proc/<child>/fd` has the lease file's device and inode. After the host exits 2, a probe finds the lease held until the engine has reaped the host and the fake VRAM has settled, in that order (engine log). The engine then releases it, and the probe takes it while the child is still alive. The engine never signals the child. |
| 8 | `test_fault_cpu_nq_no_cuda.py`: the CPU NQ worker never initialises CUDA | NQ placement CPU; a check with `{{fault:asr_slow}}`, to keep a transcription running | The worker was spawned with `--device cpu`, no `--lease-fd`, and `CUDA_VISIBLE_DEVICES` set and empty. `ready` reports `device` `cpu`, `cuda_visible_devices` `""`, `cuda_initialized` false and `lease` false. During the transcription, `/proc/<pid>/maps` maps no `libcuda` and `/proc/<pid>/fd` has nothing under `/dev/dxg` or `/dev/nvidia*`. Started by hand with `CUDA_VISIBLE_DEVICES` unset, or set to `0`, or with a `--lease-fd`, `nq_worker --device cpu` exits 1 naming the problem. (T1 checks the real libraries' imports, §9.7.2; window 1 checks a real CPU transcription, §16.) |
| 9 | `test_fault_isolation_guards.py`: fake mode refuses the real lease, and paid SDKs raise | `HOME` set to a temporary folder, so §9.2's real paths resolve inside it | `python -m voxpop_engine --fake` exits with `VP_ERROR` `startup` when `VOXPOP_GPU_LEASE_DIR` is unset, is the real lease directory, is a symlink to it, or holds a hard link to the real lock file; and when the home, library or model cache is the real one. Nothing is created at the temporary `HOME`'s real paths. A fake host given a `--lease-fd` on that real lock file exits 1 before `ready`. In the test process, paid SDK constructors raise (§9.7.1), and the fake engine's paid-call guard refuses every provider (§5). A real-mode engine started with any `VOXPOP_FAKE_*` set exits with `VP_ERROR` `startup` before writing anything. |

M4 adds a fake ZONOS3 HTTP server test on port 8697: start, ready, streaming, a stall, and clean-up
of an orphan (PLAN §15 M4).

### 9.12 Milestone exit checks

(PLAN §15: for every milestone)

| Check | How | Kind |
|---|---|---|
| a fixture database saved at the exit | `tools/make_fixture_db.py --milestone m<N>` runs the milestone's fake scenarios on a fresh root and copies the database to `engine/tests/fixtures/db/m<N>-exit.db`, which is committed. M0's comes from §9.10's slice plus fault test 2 | tool |
| from M1, the schema upgrade passes on the previous milestone's fixture | `test_db_upgrade.py` copies each committed fixture into a temporary root and opens it with the current engine: the migrations succeed (§12), `PRAGMA quick_check` is `ok`, and every fixture row reads back through the current API | T0 |
| from M1, the upgrade passes on a copy of the latest live backup | `tools/check_upgrade.py <backup>` copies the backup into a temporary root and migrates the copy. It is run by the owner or with the owner's OK, never by a test: the backup is the owner's data, outside every test root | review step |
| a newer schema is refused | a test sets `PRAGMA user_version` one above the engine's and requires `VP_ERROR` `db` (§1.6, §12; LyreBird `db.py`) | T0 |
| `SPEC.md` and `STATUS.md` updated; the milestone's port-ledger rows closed | checked at sign-off (PLAN §15, §16) | review step |

### 9.13 Dev commands

From Git Bash on Windows (`MSYS_NO_PATHCONV=1` stops `/bin/bash` being rewritten; LyreBird SPEC
§19):

```bash
# T0: the engine's tests, in control, on fakes
MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q
# a dev engine on fakes: a fresh /tmp/vp-dev-<8 hex>/ root, --dev-no-auth, port 8690
MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/dev-engine.sh
# T1: every environment's self-check, or the ones named
MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/selfcheck.sh [control chatterbox nq]
# T2: only in a GPU window the owner gives (§9.7.3)
MSYS_NO_PATHCONV=1 VOXPOP_GPU_WINDOW=$(date -u +%Y%m%d) WSLENV=VOXPOP_GPU_WINDOW/u \
  wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh -m pytest -q tests_gpu --gpu
```

From `ui/`:

```bash
npm run typecheck && npm test && npm run build
npm run dev      # Vite on 8695 (strictPort), proxying /api to VOXPOP_ENGINE_URL (default http://127.0.0.1:8690)
npm run mock     # the mock engine on 8696, for the gallery and screenshots (§18)
npm run shots    # screenshots through mock/shoot.ts, in normal and reduced motion (§18)
npm run e2e      # the Playwright suites against a fake engine on 8694, one at a time
```

The launcher (§4), from PowerShell:

```powershell
launcher\build.ps1
launcher\VoxPop.exe --selftest   # a fake engine on 8694 and a throwaway root; PASS or FAIL report
launcher\VoxPop.exe --fake       # the app on a throwaway fake root (§9.2)
```

| Script | Does |
|---|---|
| `engine/py.sh` | `exec "${VOXPOP_HOME:-$HOME/.local/share/voxpop}/envs/control/bin/python" "$@"` with `engine/` as the working folder and `PYTHONDONTWRITEBYTECODE=1` (LyreBird `py.sh`) |
| `engine/run-engine.sh` | §4 |
| `engine/dev-engine.sh` | removes this user's `/tmp/vp-dev-*` roots older than 24 h; makes `/tmp/vp-dev-<8 hex>/{home,library,lease,models}`; exports `VOXPOP_GPU_LEASE_DIR` and `VOXPOP_MODELS`; runs `py.sh -m voxpop_engine --fake --dev-no-auth --port 8690 --home … --library …`; prints the root |
| `engine/selfcheck.sh` | §9.7.2 |
| `ui/e2e/wsl-procs.sh` | §9.8.3 |
| `tools/make_fixture_db.py`, `tools/check_upgrade.py` | §9.12 |

## 10. GPU safety

This section is the contract for every GPU-heavy action VoxPop takes (PLAN §6 Rules 1–7): lease v1,
the no-kill rules, the arbiter, residency, budgets, the foreign-GPU guard, incidents and the
evidence trail. M0 builds all of it on fake workers before the first real render (PLAN §15); real
behaviour is exercised only in the owner's GPU windows (§17). §10.2–§10.3 are also the contract
LyreBird's patch follows (§11). LyreBird code is cited by path and line at `b9f631f`, as the spec's
preamble says.

### 10.1 Terms

| Term | Meaning |
|---|---|
| GPU-heavy action | Creating a CUDA context; loading or warming a model; generating; GPU transcription or enhancement; `torch.cuda.empty_cache()`; tearing a context down (PLAN §6 Rule 1). |
| GPU section | The time one process spends on GPU-heavy actions under the lease. It ends when the GPU has finished its work, not when the call returns (PLAN §6 Rule 1). |
| GPU host | A process that may create a CUDA context: a `gpu_worker` host, a GPU-placed `nq` host, or (M4+) a supervised server with its supervisor. The CPU `nq` worker (`CUDA_VISIBLE_DEVICES=''`, §16) is not a GPU host. |
| Lease | The exclusive `flock` on `nvidia0.lock` in the lease directory (§10.2), shared machine-wide by the apps that take part. |
| Holder | A process whose open file description holds the lock (§10.3.8). |
| Waiter | An app polling for the lease (§10.3.4). |
| Foreign app | Any app other than this VoxPop engine and its hosts. A VoxPop process left from an earlier run is VoxPop, not foreign. |
| Settled | Device-wide VRAM has stopped falling after a host exit, and the host's memory came back (§10.9.5). |
| Device incident | A fatal GPU failure as §10.9.1 defines it. |
| GPU lane | VoxPop's GPU work as the arbiter dispatches it (§10.5). CPU lanes (CPU NQ, mastering, mirroring) are separate and keep running when the GPU lane stops. |
| Tier 1, Tier 2 | Residency tiers (§10.6; PLAN §6 Rule 2). |

### 10.2 Lease v1: files and formats

#### 10.2.1 The lease directory

| Mode | Lease directory `L` | Override |
|---|---|---|
| Real | `<pw_dir>/.local/state/gpu-lease/`, where `<pw_dir>` is `pwd.getpwuid(os.getuid()).pw_dir` (`/home/david`) | `VOXPOP_GPU_LEASE_DIR` set in real mode: start-up is refused (`VP_ERROR` code `startup`, §4) |
| Fake (`--fake`) | `VOXPOP_GPU_LEASE_DIR` if set, else `<app home>/tmp/fake-gpu-lease/` | A path that resolves to the real `L` (same `realpath`, or same `st_dev` and `st_ino`) is refused (`startup`) |

- The lease covers one WSL distro (`Ubuntu`) and one Linux user (`david`) (PLAN §6 Rule 1; §1.8.1).
  Windows processes and other distros can't take part; the guard (§10.8) covers them.
- *Decided here:* the real path comes from the password database, not `$HOME` or `XDG_STATE_HOME`,
  so both apps resolve the same directory whatever their environment.
- *Decided here:* a real-mode engine refuses the override, because a real engine on a private lease
  would stop sharing the card without anyone seeing it.

| File in `L` | What | Written by | Mode |
|---|---|---|---|
| `nvidia0.lock` | The `flock` target. Empty. | Created by whichever app needs it first | 0600 |
| `nvidia0.holder.json` | Holder note (§10.2.3) | The app holding the lease | 0600 |
| `nvidia0.wait.<app>.json` | Waiter note of `<app>` (§10.2.4) | That app only | 0600 |
| `<note name>.<8 hex>.part` | Temporary file of an atomic note write (§1.8.8) | Its writer | 0600 |

- `L` and any missing parent are created with mode 0700 (the XDG base-directory rule). The lock
  file is opened with `O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW`, mode 0600, never `O_TRUNC` or
  `O_EXCL`, so two apps creating it at once get the same file.
- `nvidia0.lock` is never deleted, renamed, truncated, replaced or written (§1.8.4).
- A `.part` file older than 10 minutes is stale, and either app may delete it.

#### 10.2.2 Start-up checks (real mode)

Run in this order. Any failure pauses the GPU lane (`pause_reason = lease_problem`, §10.5.6) with
a notice (§10.10.7), and no GPU work runs until the problem is gone and the owner resumes.

1. `L` isn't under `/mnt/`, and the filesystem holding it (from `/proc/self/mountinfo`) is `ext4`,
   `xfs`, `btrfs` or `tmpfs`. *Decided here:* an allowlist, because `flock` on drvfs, 9p, FUSE or
   network filesystems isn't reliable.
2. `L` is a directory, not a symlink, owned by the current user. Group and other permission bits are
   removed (mode 0700) and the change is logged.
3. `nvidia0.lock` is a regular file, not a symlink, owned by the current user. Its `(st_dev,
   st_ino)` becomes the **lease identity** for the life of this engine.
4. Every later open of the lock file (one per host, §10.3.2) checks with `fstat` that it still has
   the lease identity. A mismatch means the file was replaced: the lane pauses (`lease_problem`)
   with the notice "The GPU lease file was replaced while VoxPop was running, so VoxPop and LyreBird
   may no longer be sharing it. Quit both apps, then start them again."

In fake mode, checks 1–4 run against the fake directory; only the refusal of the real path differs.

#### 10.2.3 Holder note

```json
{"v": 1, "app": "voxpop", "pid": 4242, "pid_start_ticks": 1234567, "host": "chatterbox",
 "purpose": "tts.generate", "since": "2026-12-08T18:15:00.000Z"}
```

| Field | Type | Rule |
|---|---|---|
| `v` | integer | `1` (§1.6) |
| `app` | string | The holding app's id: `voxpop` or `lyrebird`, an open enum matching `^[a-z][a-z0-9-]{0,39}$` |
| `pid` | integer | The process that took the lock. For VoxPop, the engine; a draining host writes its own pid (§10.4.6) |
| `pid_start_ticks` | integer | Field 22 (`starttime`) of `/proc/<pid>/stat`, which guards against pid reuse |
| `host` | string | The app's name for the GPU process the section is for: a VoxPop host key (§1.1.4) or a LyreBird backend name. At most 40 characters |
| `purpose` | string | The section's kind: for VoxPop one of `load`, `voice.prepare`, `tts.generate`, `asr.transcribe`, `unload`, `teardown`, `settle`, `guard_check`, `canary`, `probe` (§10.3.5); for another app its own word. At most 40 characters |
| `since` | string | The instant the lock was acquired (§1.3) |

- The holder writes the note (`.part`, then rename) right after acquiring, and deletes it right
  before releasing. Deleting first means a new holder's note is never deleted by the old one. A
  holder that keeps the lease across steps (teardown, then settle) may rewrite `purpose`, keeping
  `since`. Nobody else writes it.
- The note is advisory: the lock is the truth. A reader ignores a note that isn't valid JSON, is
  larger than 4 KiB, has `v` other than 1, or isn't **live**. A note is live when (a) the lease is
  held (§10.3.8), (b) `pid` exists with the same `pid_start_ticks`, and (c) `pid` is one of the
  holder processes or the pid `/proc/locks` names.
- v1 writers write exactly these seven fields; readers ignore unknown ones (§1.4.2).

#### 10.2.4 Waiter note

```json
{"v": 1, "app": "voxpop", "pid": 4242, "pid_start_ticks": 1234567, "purpose": "tts.generate",
 "since": "2026-12-08T18:15:02.250Z"}
```

- Name `nvidia0.wait.<app>.json`. Each app writes only its own, and has at most one wait at a time,
  so at most one waiter note. Fields as in the holder note, without `host`; `since` is when the wait
  began.
- Written when a wait starts (the first `EWOULDBLOCK`). Deleted when the app acquires the lease,
  stops waiting with no other wait following at once (cancel, withdrawal, shutdown), or finds a
  stale one of its own at start-up.
- Live when `pid` exists with the same `pid_start_ticks`. Used only for turn-taking (§10.3.7) and
  status.
- *Decided here:* one waiter file per app, so two apps never write the same file. The holder note
  needs no such split, because only the holder writes it. This assumes one real-mode VoxPop engine
  per Linux user; §4 enforces it.

### 10.3 Lease v1: locking semantics

#### 10.3.1 What `flock` guarantees (Linux; the WSL2 kernel was 6.18 on 2026-12-08)

- A `flock` lock belongs to an **open file description** (OFD), not to a process or an fd number.
  Every fd that refers to the OFD, through `dup`, `fork` or `pass_fds`, shares the lock.
- Locks taken through two different OFDs of the same file conflict, even inside one process.
  `LOCK_EX` on an OFD that already holds `LOCK_EX` succeeds at once and changes nothing.
- `LOCK_UN` through any fd of the OFD releases the lock for every fd. Otherwise the kernel releases
  it only when the last fd referring to the OFD is closed, including when the last process holding
  one exits, SIGKILL included.
- A process stuck in the driver (state `D`) keeps its fds, so it keeps the lock. That is correct:
  the card isn't free.

#### 10.3.2 Who opens the lock file and who calls `flock`

- The engine opens **one OFD per GPU host**: `os.open(L/nvidia0.lock, O_RDWR | O_CLOEXEC |
  O_NOFOLLOW)`, checked against the lease identity (§10.2.2). It passes the OFD to the host at spawn
  with `pass_fds` and `VOXPOP_LEASE_FD=<fd number>` (§5's allowlist passes `VOXPOP_*`). The engine
  keeps its own fd until the host has been reaped and the lease released (§10.3.6), then closes it.
- **While the engine is alive, only the engine calls `flock` on a host's OFD.** It takes the lease
  before sending a GPU-heavy command or starting a lifecycle step, and releases it after the host's
  terminal event (§10.3.6). *Decided here:* one caller per OFD, so a host can never release a lock
  the engine is holding for that host's teardown, and the engine already knows where every section
  starts and ends. This replaces the reuse note's worker-held lock.
- A host calls `flock` only on its teardown paths (§10.4.6): `LOCK_EX`, never `LOCK_UN`. Its exit
  ends its reference. When the engine already holds the lock through the same OFD, the host's
  `LOCK_EX` is a no-op.
- The host's reference keeps the lock alive if the engine dies mid-section: the lease stays held
  until the host has drained and exited. The engine's reference keeps it alive if the host crashes
  or is stopped: the lease stays held until the engine has reaped the host and VRAM has settled.
  Together they give PLAN §6 Rule 1's "covers a host's start, stop, unload and crash".
- The CPU `nq` worker, CPU helpers (ffmpeg, DeepFilterNet3, scorers) and interop processes never get
  a lease fd. Because every engine lease fd is `O_CLOEXEC` and spawns use `close_fds=True`, a host
  receives only its own OFD.
- Hosts' OFDs conflict with each other, so the kernel also enforces one VoxPop section at a time.
  The engine finding the lease held through one of its own other OFDs is an internal error
  (`arbiter_overlap`, logged with both hosts); it then waits like any other wait.
- Tools that use the GPU outside the engine (§17's probes, the M4 residency probe) open their own
  OFD and take part as app `voxpop` with purpose `probe`.

#### 10.3.3 Hosts and their lease fd

At start-up, before importing anything that may fork, every GPU host:
1. reads `VOXPOP_LEASE_FD` and checks that `/proc/self/fd/<n>` resolves to a regular file named
   `nvidia0.lock`; otherwise it fails start-up with error code `lease_fd_invalid` (§8);
2. makes the fd non-inheritable (`os.set_inheritable(n, False)`), so no exec'd child gets it;
3. registers `os.register_at_fork(after_in_child=…)` to close it in forked children;
4. sets the multiprocessing start method to `spawn` (or `forkserver`) with `force=True`, so pool
   workers are fresh processes without it;
5. never passes it on, except a supervisor to its server (M4+, §10.3.9).

- A host's child processes never initialise CUDA; only a process holding a lease reference may. M0's
  hosts start no children that use the GPU.
- *Errata (reuse note §3.4):* "non-inheritable (Python's default)" holds only across `exec`;
  steps 2–4 also cover `fork`. Fault test 7 (§10.11.2) checks it.

#### 10.3.4 Acquire

- Each wait runs on its own thread (`vp-lease`), never on the event loop.
- Try `fcntl.flock(fd, LOCK_EX | LOCK_NB)`. On `EWOULDBLOCK`: write the waiter note (first failure
  only), publish `waiting`, sleep, try again. The sleep starts at 0.1 s and grows ×1.5 after each
  failure to at most 1.0 s; every new wait starts again at 0.1 s. *Decided here:* the cap keeps a
  waiter's longest gap at half the yield window (§10.3.7).
- While waiting, re-identify the holder every 1.0 s (§10.3.8) and publish `holder` when it changes.
- A wait has no timeout; lease v1 has no `lease_timeout`. It ends when the lease is acquired; when it
  is cancelled (its work item cancelled, the lane paused, engine shutdown, suspend); or when it is
  withdrawn for a higher-priority request (§10.5.4). Ending without the lease deletes the waiter
  note unless another wait follows at once.
- On success: delete the waiter note, write the holder note, record `wait_s`, publish `acquired`.
  Then, before dispatching, run the foreign-GPU guard where §10.8.1 requires it, and admission
  (§10.7.3). Either may release the lease and go back to waiting.

#### 10.3.5 Sections: what the lease covers

| Step | GPU-heavy? | Lease (`purpose`) | Section starts | Section ends |
|---|---|---|---|---|
| Spawn → `ready` | No. A host creates no CUDA context before its first `load` (§0 rule 10) | None | — | — |
| Guard check (§10.8.1) | No, but the card must stay still | Held (`guard_check`) | Acquired | Verdict reached |
| `load`; the first one creates the context | Yes | Held (`load`) | Acquired; the timeout starts when the command is sent, after any guard check and admission | Terminal event |
| `voice.prepare` on a GPU host | Yes | Held (`voice.prepare`) | Acquired | Terminal event |
| `tts.generate` | Yes | Held (`tts.generate`) | Acquired | Terminal event: `result`, `cancelled` or a non-fatal `error` |
| `asr.transcribe` on a GPU `nq` host | Yes | Held (`asr.transcribe`) | Acquired | Terminal event |
| `asr.transcribe` on the CPU `nq` worker | No | None | — | — |
| `unload` | Yes (`empty_cache`) | Held (`unload`) | Acquired | Terminal event |
| Teardown: `shutdown` → exit | Yes | Held (`teardown`, then `settle`) | Acquired, before `shutdown` is sent | Host reaped and VRAM settled (§10.9.5) |
| Unexpected host exit | Yes (its context is torn down) | Held, or taken at once if it wasn't (§10.9.2) | Detection | Host reaped and VRAM settled |
| Canary (§10.9.7) | Yes | Held (`canary`) | Acquired | Terminal event |
| `ping`, `cancel` | No; they never touch CUDA | None | — | — |

- **One command per section.** The engine releases between commands, so the apps take turns at
  segment boundaries (PLAN §6 Rule 1). *Decided here:* holding the lease across a whole job would
  starve LyreBird for the length of a chapter.
- **The GPU has finished when the terminal event is sent.** Before a host emits the terminal event
  of a leased command, all GPU work for it is complete: `torch.cuda.synchronize()` where torch has
  initialised CUDA, and CTranslate2 or ONNX Runtime results already copied to host memory (§8 states
  this as a host rule; fake hosts record the call so T0 can check it comes first).
- A terminal event with `fatal: true`, or the host's exit, never releases the lease (§10.9.2).
- PLAN §6 Rule 1's "start" is covered from the first `load`, because that is where a host creates
  its context.

#### 10.3.6 Release

1. A non-fatal terminal event arrives.
2. Delete the holder note.
3. `flock(fd, LOCK_UN)`.
4. Write the lease log record (§10.10.4) and publish `released`.
5. Apply the turn-taking rule (§10.3.7) before the next acquire.

For teardown, release comes only after `waitpid` has returned for the host (M4+: for every process
of a server's process group) and VRAM has settled (§10.9.5). If the GPU is declared wedged instead,
the lease stays held (§10.9.6). After releasing, the engine closes its fd for that host.

#### 10.3.7 Turn-taking (both apps)

- After releasing, an app that wants the lease again doesn't try for it while a live waiter note of
  another app exists: for at most 2.0 s, or until the holder note names that app, whichever comes
  first. It checks every 0.1 s.
- A waiter's polling gap is at most 1.0 s (§10.3.4), so it always gets at least one attempt inside
  the window. The apps therefore alternate at segment boundaries while both have work.
- There is no ticket protocol (PLAN §6 Rule 1; review G4). VoxPop never yields to itself, because one
  arbiter orders its own work.
- *Decided here:* a 2.0 s window, twice the longest polling gap.

#### 10.3.8 Identifying the holder

1. The lease is **held** when `/proc/locks` has a `FLOCK` line of type `WRITE` whose
   `major:minor:inode` field matches the lease identity (major and minor are printed in hex).
2. **Holder processes** are the current user's processes with an fd whose `/proc/<pid>/fdinfo/<fd>`
   lists a `lock:` line for that lock. (fdinfo lists the `flock` locks held through that fd's OFD.)
   Check the pid `/proc/locks` names first. Once that process has died while another still holds
   the OFD, the pid shown is 0 or no longer that process, so fdinfo is always the confirmation.
   Scan other processes only when needed.
3. Each holder process is classified by `/proc/<pid>/cmdline`, using the sweep's matching (§10.4.8):
   this engine or one of its hosts; a VoxPop process from an earlier run; `lyrebird` (`python -m
   lyrebird_engine…`); or `other` (its executable's name).
4. A live holder note supplies `host`, `purpose` and `since` (`source: "note"`). Without one,
   VoxPop shows what `/proc` gives (`source: "proc"`), or `"unknown"`.

Identification only reads `/proc` (§1.8.10); it never signals a process.

**Lease status object.** Published on every change; §6 serves it inside the GPU status (§10.5.6)
and §7 carries it.

```json
{"held": true, "ours": false,
 "holder": {"app": "lyrebird", "pid": 5123, "host": "audiocraft", "purpose": "generate",
            "since": "2026-12-08T18:15:00.000Z", "source": "note", "earlier_run": false},
 "waiting": {"since": "2026-12-08T18:15:02.250Z", "host": "chatterbox", "purpose": "tts.generate",
             "work_item_id": "w_3f9a0c2b7d14e865"},
 "other_waiters": [{"app": "lyrebird", "since": "2026-12-08T18:14:58.100Z"}],
 "lyrebird_sharing": "yes"}
```

- `holder` and `waiting` are `null` when not applicable. `earlier_run` marks a VoxPop process from
  an earlier run.
- `lyrebird_sharing` (§10.8.7): `yes`, `no_patch`, `mismatch`, `not_running` or `not_measurable`.
- Transitions published: `waiting`, `holder` (the holder changed during a wait), `acquired` and
  `released`.

#### 10.3.9 Supervised servers (M4+)

- A supervisor host gets its OFD like any host, and passes it to its server with `pass_fds`. The
  server holds a reference and never calls `flock`. The engine takes the lease per request, exactly
  as for any command, and teardown covers the whole server process group (§10.3.6).
- The server starts in its own process group through a shim that arms `PR_SET_PDEATHSIG(SIGTERM)`
  and sets `VOXPOP_OWNER_HOME` and `VOXPOP_OWNER_HOST`, the ownership marker the sweep reads
  (§10.4.8).
- *Decided here:* the engine, not the supervisor, takes the lease per request (the review proposed
  the supervisor), so one locking rule covers every host.
- Launch to `ready` is one `load` section. A liveness check takes the lease unless its endpoint has
  been verified never to generate (PLAN §6 Rule 7). An HTTP 5xx or a dropped connection mid-request
  is a possible device incident (`server_error`, §10.9.1). Memory: §10.7.2.

### 10.4 Timeouts, hung hosts and the no-kill rules

A hard kill inside a GPU section is what has needed a WSL restart on this machine, so VoxPop never
kills inside one, never kills a lease holder and never kills on a timeout (PLAN §6 Rule 5; §0
rule 11). LyreBird kills in five places (`worker_client.py:276-292, 302-316, 446-466`,
`scheduler.py:1045-1064`, `gpu_worker.py:1373-1386`, `lifecycle.py:263-273`); each changes as below
when copied.

#### 10.4.1 Timeouts

- Every leased command's clock starts when it is sent, which is right after the lease has been
  acquired and any guard check and admission have passed (PLAN §6 Rule 1: "generate timeouts start
  once the lease is acquired"). Lease waits, guard checks and admission don't count.
- `timeout_s = clamp(3 × expected_s, floor_s, max_hold_s)`.
- `expected_s` is the learned 90th percentile for that model, and for `tts.generate` that voice,
  scaled to the request's size, once the perf store (§12) has 5 samples. Before that it is the bound
  the host reports in `ready` (§8), or the default below.
- A request whose `expected_s` exceeds `max_hold_s` is refused before dispatch with
  `gpu_call_too_long` (§6 maps it).

| Step | `expected_s` from | Default `expected_s` | `floor_s` | `max_hold_s` |
|---|---|---|---|---|
| `load` | Load seconds per model | 600 | 120 | 900 |
| `voice.prepare` | Seconds per voice | 60 | 30 | 180 |
| `tts.generate` | Seconds per audio second × expected audio seconds (characters ÷ 15) | 2.0 s per audio second | 30 | 600 |
| `asr.transcribe` (GPU or CPU) | Seconds per audio second × audio seconds | 1.0 s per audio second | 30 | 600 |
| `unload` | — | 60 | 30 | 120 |
| Teardown: `shutdown` sent → process exited | — | 120 | 60 | 300 |
| `ping` | — | — | 30 | 30 |
| Spawn → `ready` | — | 120 | 120 | 300 |
| `cancel` acknowledged, outside a GPU section only | — | — | 10 | 10 |

*Decided here:* three times the learned 90th percentile, because a slow but healthy call must not
look hung, and the caps are PLAN's "maximum hold per section". Fake hosts report small bounds so
tests reach these states in seconds (§9).

#### 10.4.2 Hung hosts

A host is **hung** when a timeout above expires, or a `cancel` sent outside a GPU section isn't
acknowledged within 10 s.

1. Nothing is killed. The host is marked `hung`. For a GPU host the GPU lane becomes `hung`: nothing
   is dispatched to any host. CPU lanes carry on. A hung CPU worker blocks only its own lane.
2. The lease stays held if a section was running (PLAN §6 Rule 5).
3. Evidence: the engine sends `SIGUSR1`, for which every host registers `faulthandler` with all
   threads, writing to stderr (§10.4.5). It records each thread's state and `wchan` from
   `/proc/<pid>/task/*/stat` and `/proc/<pid>/task/*/wchan`, and keeps the host's stderr tail. This
   is an incident record of kind `hung`, which isn't a device incident (§10.9.1).
4. Notice (tray and Chrome, §10.10.7): "The <engine> host hasn't answered for <n> min. [Keep
   waiting] [Stop it (may need a WSL restart, which you run)]". For a host that has never created a
   CUDA context, the second button says "Stop it (it hasn't used the GPU)".
5. **Keep waiting** adds one more timeout period, and can be repeated.
6. **It answers by itself.** If the host sends the terminal event before the owner chooses, and the
   dispatch is still current (its `req_id`, §1.2.3), the answer is accepted, `overrun_s` is logged,
   `hung` clears and the lane resumes. The record's outcome is `recovered_by_itself`.
7. **Stop it** (the owner's click only): the engine first takes the lease on that host's OFD if it
   doesn't already hold it (a `teardown` section), then sends `SIGTERM`, waits the teardown timeout
   (§10.4.1), sends `SIGKILL`, and waits 10 s. If the process is gone, the lease stays held until
   VRAM settles (§10.9.5), and the stop is handled as a device incident of kind `stopped_by_owner`
   (requeue or quarantine, back-off, canary; §10.9.2). If it isn't gone, the host is stuck in the
   driver: GPU wedged (§10.9.6).

The 10 s cancel watchdog never applies inside a GPU section. There, a cancel takes effect at the
next step of an engine that has a per-step hook, or at the end of the call, and only the command's
timeout can mark the host hung. *Errata (reuse note G5):* "kill after 10 s without
acknowledgement… Verbatim" is superseded.

#### 10.4.3 Cancel

| Where the work is | What happens |
|---|---|
| Queued in the arbiter | Removed |
| Waiting for the lease, the guard or admission | The wait is withdrawn (§10.3.4) |
| In flight in a GPU section | `cancel` is sent (§8). The host stops at its next step, or at the end of the call, synchronises and answers `cancelled`. The lease is released after that answer, never before |
| In flight outside a GPU section | `cancel` is sent; 10 s to acknowledge, then `hung` (§10.4.2) |

Chatterbox stops mid-call through the T3 per-token hook installed at
`T3HuggingfaceBackend.__init__`, as ChapterStream's server installs its watcher
(`tools/chatterbox_server/server.py:227-273`); §15 defines the hook. Other engines stop at the end
of the call until their kit adds a per-step hook (§8).

#### 10.4.4 Every situation that could stop a process

This is the complete list for engines, GPU hosts and servers. Apart from `SIGUSR1` for a stack dump
(§10.4.2), nothing else signals them. (VoxPop's interop `nvidia-smi.exe` stream ends when the engine
closes its pipe. CPU helpers are outside this section: open questions, §20.)

| Situation | What VoxPop does | Never |
|---|---|---|
| A command times out; a cancel outside a section isn't acknowledged | Marks the host hung (§10.4.2) | Kill |
| The owner chooses Stop it on a hung host | Takes the lease, then `SIGTERM`, the teardown timeout, `SIGKILL`; logged as owner-authorised | Without the owner's click |
| Planned stop, idle unload, Tier 1 switch, quit | Teardown under the lease (§10.3.5). A host that doesn't exit within the teardown timeout is hung, or stuck if it is in state `D` (§10.9.1) | `SIGTERM` or `SIGKILL` |
| (M4+) Stopping a supervised server | Under the lease, the supervisor sends `SIGTERM` to the server's process group, waits for every process in it to exit, then the engine settles (§10.9.5). Not exited within the teardown timeout: hung, or stuck in state `D` | `SIGKILL` |
| The engine dies | Its hosts drain on `PR_SET_PDEATHSIG(SIGTERM)` (§10.4.6) | `SIGKILL` through PDEATHSIG (LyreBird `gpu_worker.py:1373-1386` arms SIGKILL) |
| Start-up sweep | §10.4.8. `SIGTERM`; `SIGKILL` only for a leftover of an earlier run that holds no lease, after its grace, logged | A lease holder; an engine whose descendant holds the lease; any process that isn't VoxPop's |
| The launcher's last resort after quit | §10.4.7. Only when neither the engine nor a descendant holds the lease | — |

These are the only automatic kills §0 rule 11 allows. Fake hosts follow the same rules (§9).

#### 10.4.5 Host signal handling

§8 implements these in every host; fake hosts included.
- `PR_SET_PDEATHSIG(SIGTERM)` is armed at start-up, followed by LyreBird's check that the parent is
  still the engine (`_parent_is_gone`, `gpu_worker.py:1402-1417`, with `VOXPOP_PARENT_PID`). The
  engine spawns hosts from its event-loop thread, because PDEATHSIG fires when the spawning thread
  exits (LyreBird `worker_client.py:21-23`).
- `faulthandler.enable(all_threads=True)` to stderr for fatal signals, and
  `faulthandler.register(signal.SIGUSR1, all_threads=True, chain=False)` to stderr for §10.4.2.
- The `SIGTERM` handler only sets the drain flag.
- stdin EOF without a `shutdown` command first means the engine is gone: drain.

#### 10.4.6 Drain: a host's teardown

A host drains on `shutdown` (the engine already holds the lease), `SIGTERM` or stdin EOF:
1. It accepts no more commands. The running command stops at its next step (the cancel flag) or
   runs to the end.
2. It synchronises (§10.3.5).
3. It takes `LOCK_EX` on its lease fd: one non-blocking attempt, then §10.3.4's polling. This is a
   no-op when the engine holds the lock through this OFD, which it does for `shutdown` and Stop it;
   the call is defence in depth there. When the engine is gone (the host's parent is no longer
   `VOXPOP_PARENT_PID`, or stdin closed without `shutdown`), the host then writes the holder note
   with its own pid and `purpose: "teardown"`.
4. It unloads every model, calls `empty_cache` and synchronises.
5. It deletes the holder note if it wrote one, and exits with code 0. It never calls `LOCK_UN`; its
   exit ends its reference.

A draining host whose engine has gone waits for the lease as long as another app holds it, so it
never tears down a context during another app's section. After `shutdown` it sends no more events;
the engine waits for its exit (§10.3.6).

#### 10.4.7 Quit

- On the shutdown request (from the launcher or the API, §6), the GPU lane pauses (`quit`) and
  nothing new is dispatched. The command in flight runs to its end, bounded by its timeout, and its
  take is saved. Then every host is torn down (§10.3.5), one at a time, and the engine exits.
  *Decided here:* quit finishes the current line rather than cancelling it, because a line costs
  seconds and cancelling would throw it away.
- The response carries `drain_s` = the in-flight command's remaining timeout + (teardown timeout +
  120 s settle) for each live host. The status shows "Finishing the current line…" until then.
- If the in-flight command overruns, the host is hung. The engine logs it, prints
  `VP_EXIT {"reason": "shutdown", "left_running": [{"host": "chatterbox", "pid": 4321}]}` and
  exits without killing it. The host's own lease reference keeps the lease held until it drains on
  PDEATHSIG. The next start's sweep finds it (§10.4.8).
- The launcher's timers (§4 implements them; LyreBird `LyreBird.cs:2488-2568`):
  1. Wait `drain_s + 20 s` for the engine to exit.
  2. Close stdin. On this EOF the engine stops waiting for an in-flight command (that host is left
     to drain on PDEATHSIG, holding its own lease reference), finishes any teardown or settle it
     has started (at most 125 s more), and exits.
  3. Wait 130 s, then close the Job Object.
  4. The last-resort kill inside WSL runs only if a script there finds that neither the engine nor
     any descendant holds the lease (`/proc/locks` and fdinfo, as in §10.3.8). Otherwise the
     launcher logs it and shows "VoxPop is still finishing GPU work in WSL and will stop by
     itself".
- Windows logoff or shutdown (`SystemEvents.SessionEnded`) takes the launcher's short path, as
  LyreBird's `StopNow` does (`LyreBird.cs:2570-2581`): stdin EOF, 3 s, then the Job Object. Windows
  then stops WSL, which ends every process in it. This is the only path that cuts the drain short
  (PLAN §6 Rule 5).

#### 10.4.8 The start-up sweep

Adapted from LyreBird `lifecycle.py:86-287`. It runs where §4's start-up order places it, before the
database is opened, and looks only at the current user's processes, never this one.

| Role | Matches (all of them) |
|---|---|
| Engine | `python … -m voxpop_engine` (LyreBird's `python_module` parsing), whose app home (`--home`, `VOXPOP_HOME` or the default) is this engine's |
| Host | `-m voxpop_engine.gpu_worker` or `-m voxpop_engine.nq_worker`, whose `TMPDIR` is this home's `tmp/`, and whose engine (`VOXPOP_PARENT_PID`) is gone or isn't its parent any more |
| Server (M4+) | A process whose environment has `VOXPOP_OWNER_HOME` equal to this home and whose executable is under `<home>/envs/`. A listener on 8686–8689 only corroborates, and its pid must descend from a matched supervisor |

A candidate is **lease-involved** if it is a holder process (§10.3.8) or any of its descendants is.

1. **Engines first.** Each gets `SIGTERM`; a VoxPop engine then shuts down, draining its hosts under
   the lease. Wait up to 90 s, checking every second. If it is still running and lease-free at that
   moment: `SIGKILL`, logged. If it is still running and lease-involved: no kill; start-up fails
   with `VP_ERROR` code `stale_engine` (§4) and the message "A previous VoxPop engine (pid <n>) is
   still finishing GPU work. Wait a few minutes and start VoxPop again. If it doesn't stop, WSL may
   need a restart, which you run." *Decided here:* two engines must never share the database, and a
   lease holder is never killed.
2. **Then hosts and servers left by an earlier run.** Each gets `SIGTERM` and drains (§10.4.6).
   Lease-involved ones are left to finish: logged, and shown in the GPU status as "a VoxPop host
   from an earlier run (pid <n>) is finishing". The new engine counts such a host as occupying the
   Tier 1 slot (§10.6.1), so it starts no host of its own until that one has exited. Lease-free ones
   get 10 s; if one is still alive and still lease-free, it gets `SIGKILL`, logged.
3. A leftover still in state `D` 60 s after `SIGTERM` puts the new engine's GPU lane in `wedged`
   (§10.9.6).

- Before any signal, the sweep repeats LyreBird's same-process check (`_same_process`, start
  ticks) and, before `SIGKILL`, the lease check.
- Each kill is logged at WARNING with pid, role, command line, lease state and reason.
- Matching never uses ports or process names alone. A T0 fixture proves that LyreBird's engine and
  worker `/proc` entries never match (§9).

### 10.5 The GPU arbiter

The `GpuArbiter` dispatches at most one GPU-heavy command at a time across all of VoxPop's hosts,
in priority order (PLAN §6 Rule 1). It replaces LyreBird's `WorkerPool` (`worker_client.py:658-750`)
and the GPU half of its scheduler (`_gpu_lock`, `_admit`, `_pick`; `scheduler.py:476-548`).

#### 10.5.1 Requests

The scheduler (render queue), the Booth and Lab handlers, incident recovery and the arbiter's own
lifecycle steps submit `GpuRequest`s:

| Field | Meaning |
|---|---|
| `id` | Request id, unique for the engine's life |
| `host`, `command` | Target host key and command (§8) |
| `priority` | Class (§10.5.2) |
| `enqueued_at` | Monotonic time it was submitted |
| `work_item_id`, `chapter_id` | The work item (§12) and its chapter, or `null` |
| `expected_s` | §10.4.1 |
| `switch` | `now`, `after_chapter`, `queue`, or `null` when no switch is needed (§10.5.5) |
| `long_call` | `true` for an opt-in long-context Lab call with `expected_s` over 120 s (M4+) |

#### 10.5.2 Priority classes

| Class | Rank | Used for |
|---|---|---|
| `recovery` | 0 | The canary after an incident, a resume or Stop it (§10.9.7) |
| `interactive` | 1 | Booth Perform, voice and Lab previews, a re-take the owner asks for in Review (PLAN §9.5: previews jump the queue) |
| `production` | 2 | Chapter and book renders and their retries; GPU `nq` passes; GPU enhancement (M3) |
| `background` | 3 | Lab batch runs, canary sets, probes (M4+) |

*Decided here:* four classes; the order follows PLAN §9.5 and puts recovery first, because no other
work may run before the canary passes.

#### 10.5.3 Order and fairness

The next request is the first by:
1. lowest rank;
2. within a rank, a **warm** request (its host is alive with the model loaded) before one that needs
   a load or a switch, unless the cold one has waited at least 10 minutes;
3. then `enqueued_at`.

- A request that needs a Tier 1 switch waits while the current host is inside its minimum residency
  (10 minutes since its last `load`), unless its `switch` is `now` or its class is `recovery`.
- `after_chapter` waits until no `production` request remains for the current host with the same
  `chapter_id` as the last production command dispatched.
- A `long_call` isn't dispatched while any `interactive` request waits.
- Nothing pre-empts. A dispatched command is never cancelled to make room; only waiting requests are
  reordered (PLAN §6 Rule 2).
- *Decided here:* the 10-minute bound on the warm preference equals the minimum residency, so a cold
  request waits at most about as long as a switch is held off anyway.

#### 10.5.4 The dispatch loop

```
loop:
    r = next request (§10.5.3); none -> lane idle, wait for work
    make sure r.host is alive and ready; a Tier 1 switch first tears the current host down (§10.6.1)
    acquire the lease on r.host's OFD (§10.3.4)
        while waiting, if a request with a lower rank (higher priority) arrives:
            withdraw r (it keeps its place) and restart with the new one
    guard, where §10.8.1 requires it; not clear and not covered -> release, lane waiting_card, re-check in 30 s
    admission (§10.7.3); refused -> release, lane waiting_memory, re-check in 10 s
    send r.command; its timeout starts
    terminal event -> release (§10.3.6); fatal error or exit -> incident (§10.9); timeout -> hung (§10.4.2)
    turn-taking check (§10.3.7)
```

With engine-held locking, withdrawing a request costs nothing: nothing has been sent to a host yet.

#### 10.5.5 Switch costs, announced waits and estimates

- `switch_s` = the current host's teardown (median) + the settle median + the new host's spawn to
  `ready` (median) + the model's load time (median), all from the measured load and lifecycle logs
  in the perf store (§12; PLAN §6 Rule 6). Before there are measurements, the host bounds (§8).
  Shown as a range from the medians to the 90th percentiles.
- A request that would need a switch, an idle-unload reload or ZONOS3's first-start compile is
  announced before it is queued. The API answer carries `switch_s` and what it pauses, so the button
  can say "Perform · loads VoxCPM2, about 1–2 min, pauses the book render" (PLAN §4.3); the owner
  chooses Now, After this chapter or Queue (§6).
- An interactive request's wait estimate = what remains of the command in flight + the expected time
  of the requests ahead of it + `switch_s` if it needs a switch. While another app holds the lease,
  the estimate is `null` and the reason names the holder.

#### 10.5.6 GPU lane states and the GPU status

| `state` | Meaning | Ends when |
|---|---|---|
| `idle` | No GPU work | Work arrives |
| `running` | A GPU command is in flight | It ends |
| `waiting_lease` | Another app, or a VoxPop host from an earlier run, holds the lease | The lease is acquired, or the wait cancelled |
| `waiting_card` | The guard found another app on the card (§10.8.6) | The guard says clear, or the owner proceeds |
| `waiting_memory` | Admission refused: VRAM, RAM or Windows memory short, or memory unreadable | Admission passes |
| `switching` | A Tier 1 switch: teardown, settle, spawn, load | The new host has loaded |
| `recovering` | The incident procedure (§10.9.2), including back-off | The canary passes |
| `paused` | Paused for `pause_reason` (below) | The owner resumes; or resume from sleep |
| `hung` | A GPU host is hung | It answers, or the owner stops it |
| `wedged` | The GPU needs a WSL restart | The owner restarts WSL and VoxPop |

`pause_reason`: `owner`; `restart` (work was queued when the engine started; PLAN §9.5);
`breaker`; `canary_failed`; `oom`; `versions_changed`; `suspend`; `quit`; `lease_problem`;
`wedged_previous_run`. When several states apply, the first in this order is shown: `wedged`,
`hung`, `recovering`, `paused`, `switching`, `waiting_memory`, `waiting_card`, `waiting_lease`,
`running`, `idle`.

**GPU status.** §6 serves it and §7 publishes it on every change; §18's status chip and its popover
show it.

```json
{"lane": {"state": "waiting_card", "pause_reason": null,
          "message": "Waiting for the GPU: ChapterStream's Chatterbox has about 9.8 GB loaded",
          "since": "2026-12-08T18:15:00.000Z", "retry_at": "2026-12-08T18:15:30.000Z",
          "canary_pending": false},
 "lease": {"held": false, "ours": false, "holder": null, "waiting": null, "other_waiters": [],
           "lyrebird_sharing": "not_running"},
 "guard": {"verdict": "shared", "checked_at": "2026-12-08T18:15:00.000Z", "foreign_mb": 10035,
           "activity": false, "baseline_at": "2026-12-08T10:02:11.000Z",
           "apps": [{"app": "chapterstream-chatterbox", "label": "ChapterStream's Chatterbox",
                     "evidence": ["process", "listener"], "remembered": false,
                     "hint": "Stop ChapterStream's GPU services"}]},
 "device": {"total_mb": 32607, "used_mb": 14540, "free_mb": 18067, "at": "2026-12-08T18:15:00.000Z"},
 "hosts": [{"host": "chatterbox", "pid": 4321, "state": "idle", "cuda_context": true,
            "models": [{"model_key": "chatterbox-en", "vram_mb": 3400,
                        "last_used_at": "2026-12-08T18:14:40.000Z"}],
            "vram_mb": 4000, "rss_mb": 5200, "loaded_at": "2026-12-08T18:02:00.000Z",
            "idle_unload_at": "2026-12-08T18:24:40.000Z", "earlier_run": false}],
 "in_flight": null,
 "tier": {"mode": "tier1", "pairs": []},
 "incidents": {"open": [], "last_24h": 0, "quarantined_items": 0}}
```

- Host `state`: `starting`, `ready` (no context yet), `loading`, `idle`, `busy`, `draining`, `hung`,
  `stuck`. `in_flight`: `{host, command, req_id, since, timeout_at}` or `null`.
- Numbers follow §1.4.1 (MiB; the UI shows GB).

### 10.6 Residency tiers

#### 10.6.1 Tier 1, the default (M0 builds only this)

- At most one VoxPop GPU host process is alive at a time, with or without a CUDA context; a VoxPop
  host left from an earlier run counts. It may hold several models of its own environment (PLAN §6
  Rule 2). Inside a host, the least recently used idle model is evicted first (`load` with `evict`,
  §8).
- **Idle unload:** a host that has had no GPU command for 10 minutes, with no queued request for
  it, is torn down (§10.3.5), which frees its context (PLAN §6 Rule 3).
- **Switch:** teardown, settle, spawn, `ready`, guard, `load`. Each GPU step is its own section, so
  another app may take a turn in between; after a foreign holder, the guard runs again (§10.8.1).
- The CPU `nq` worker isn't a GPU host and runs beside any host (§16). If NQ moves to the GPU, the
  `nq` host is a GPU host like any other, and under Tier 1 it runs chapter-level passes: TTS, then
  NQ, then retries (PLAN §6 Rule 2; §16).

#### 10.6.2 Tier 2 (M4+)

- **Pair record** (an M4 migration, §12): the two environment keys (unordered), `state` (`tier1`,
  `monitored` or `reverted`), probe runs, cumulative alternations, incidents, dates.
- **Probe** (`tools/gpu_residency_probe.py`): only with the owner's go-ahead, the guard `clear`, and
  the real lease (`probe`). For each real pair of host environments, including the cu130 parity
  environment and ZONOS3's server: (a) strictly alternating short generations; (b) one process
  creating its context and loading beside the other, resident and idle; (c) one tearing down beside
  the other; (d) a soak of 3 hours or more.
- **Pass:** zero incidents over at least 3 runs and at least 3,000 alternations, which can
  accumulate across sessions. The report says what that bounds: at 95% confidence, failures rarer
  than about 1 in 1,000 alternations (PLAN §6 Rule 2).
- **Monitored:** a passing pair is enabled at once. Both hosts may then be alive with contexts;
  execution is still serialised by the arbiter and the lease, and one host's teardown beside the
  other is a normal teardown section. The first device incident involving either host reverts the
  pair to Tier 1 (`reverted`, recorded); re-enabling needs a new probe pass.
- Settings shows "Keep models loaded between jobs" once at least one pair is monitored (§18); off
  keeps Tier 1.
- Two processes generating at the same moment is never allowed in v1 (PLAN §19.14).

### 10.7 Budgets and admission

#### 10.7.1 Device memory readings

- Admission and settle read the whole card from WSL:
  `/usr/lib/wsl/lib/nvidia-smi --query-gpu=memory.total,memory.used,memory.free --format=csv,noheader,nounits`,
  5 s timeout, first GPU line (LyreBird `gpu.py:45-107`, kept). This sees every app's use and needs
  no CUDA context. Windows `nvidia-smi.exe` is never called per segment; it serves the guard and the
  rolling record (§10.8, §10.10.2).
- A failed reading refuses admission: lane `waiting_memory`, "Can't read GPU memory: <reason>",
  checked again every 10 s, one notice. *Decided here:* LyreBird warns and loads anyway
  (`scheduler.py:533-539`); VoxPop refuses, because a skipped check is never silent (§0 rule 3).

#### 10.7.2 VRAM per host and per model

- A host's VRAM = `reserved_mb` + `context_mb`. `reserved_mb` is `torch.cuda.max_memory_reserved()`
  as the host reports it (§8). `context_mb` is measured once per environment, at its first `load`:
  the device-wide delta across context creation minus what torch reserved (§8 reports it). Until it
  is measured, it is 600. CTranslate2 and ONNX Runtime models are measured as device-wide deltas
  (`cudaMemGetInfo`, through `torch.cuda.mem_get_info()` where the environment has torch) with
  nothing else loaded (PLAN §6 Rule 3).
- A model's `need_mb` = the larger of its registry guess (§14, §15) and 1.10 × its measured peak
  (LyreBird `BUDGET_MARGIN`).
- A generation's `gen_increment_mb` = the learned rise from the reservation before generating to
  the peak during it; 1,024 until measured.
- (M4+) A supervised server's budget is its device-wide delta, measured once with the server alone.
  Its `--memory-ratio` is set at each launch to that budget ÷ the free memory read just before
  launch, and the server doesn't start, saying why, if the budget doesn't fit (PLAN §6 Rule 7).

#### 10.7.3 Admission rules

Admission runs after the lease is acquired, so lease-sharing apps can't change the card between the
check and the command.

| Before | Condition |
|---|---|
| Every `load` | `free_mb + evictable_mb ≥ need_mb + 3072`, where `evictable_mb` is VRAM of the idle models this load evicts; and WSL `MemAvailable` (`/proc/meminfo`) `≥ ram_peak_mb + 4096`; and Windows' available memory `≥ 2048`, from the launcher's report (§4) |
| Every `voice.prepare`, `tts.generate` and GPU `asr.transcribe` | `free_mb ≥ gen_increment_mb + 3072` |

- Refused: release the lease and set the lane to `waiting_memory`, with the shortfall in plain words.
  First unload VoxPop's own least recently used idle models if that would cover it. Check again
  every 10 s; one notice per episode. If the shortfall isn't explained by VoxPop's own usage, run
  the guard (§10.8.1).
- Without a launcher report (dev, tests), or with one older than 30 s, the Windows check is
  `not_measurable`: recorded on the lease log line, shown in the GPU status, and not blocking.
- The CPU `nq` worker's model load takes the RAM and Windows rules only; it has no lease and no
  VRAM.
- The headroom settings (3,072 MiB of VRAM, 4,096 MiB of RAM) can be raised in Settings → Advanced,
  never lowered below PLAN §6 Rule 3's minimums. *Decided here:* the Windows check is built (the
  review made it optional), because WSL's memory comes from Windows and the launcher already reports
  it every 5 s.

#### 10.7.4 RAM

- After each load, the engine reads the host's `/proc/<pid>/status`: `VmHWM` is the loading peak
  (`ram_peak_mb`), and `VmRSS` 60 s later is its steady use. Both are recorded per model in the
  perf store (§12); GPU window 1 records the first real values (§17).
- Until measured: `ram_peak_mb` = 2 × the model's weight bytes (from `models/MANIFEST.json`) +
  2,048. *Decided here:* weights pass through RAM on their way to the GPU, often twice.
- Loaders prefer memory-mapped safetensors and `low_cpu_mem_usage=True` where the library offers
  them (§14, §15 per engine).
- **Out-of-memory order.** Expendable helpers raise their own `oom_score_adj`, so the kernel kills
  them before a GPU host (PLAN §6 Rule 3):

| Process | `oom_score_adj` | How |
|---|---|---|
| Engine, GPU hosts | 0 (unchanged) | — |
| CPU `nq` worker | +500 | Writes `/proc/self/oom_score_adj` at start-up |
| Lab scorers (M4+) | +600 | Same |
| ffmpeg; DeepFilterNet3 (M3) | +700 | Started through `/usr/bin/choom -n 700 --` (util-linux; present 2026-12-08) |
| Compile and JIT jobs (M4+) | +800 | `choom -n 800 --` |

#### 10.7.5 Out of GPU memory

An `oom` error (non-fatal, §8) is not an incident (PLAN §6 Rule 5).
1. The host frees memory (garbage collection, `empty_cache`) inside the same section before it
   answers.
2. The arbiter unloads VoxPop's least recently used idle models and retries the command once, as a
   new section.
3. A second `oom` fails the work item: "Out of GPU memory: needs about <x> GB, <y> GB free". The
   guard then runs, in case another app is growing.
4. Three work items failing with `oom` in a row pause the lane (`oom`).

*Decided here:* one item's `oom` fails that item only, because one over-long line shouldn't stop a
book; a run of them points at the card, so the lane pauses.

#### 10.7.6 Possible spill and memory pressure

- The Windows driver may let CUDA spill into system memory instead of failing (unverified under
  WSL). Once a (model, voice) pair has 20 generations, a generation whose real-time factor is more
  than 2.0 × that pair's median is flagged `possible_vram_spill` on its telemetry (§12) and in the
  rolling record, with at most one notice per model per hour. It isn't an incident and nothing is
  retried for it (PLAN §6 Rule 3).
- A device incident is tagged `memory_pressure` when the last device reading before detection was
  above 90% of `total_mb`.
- The driver's CUDA sysmem-fallback setting is recorded by the machine baseline (§17) and kept in
  the version record (§10.10.5).

### 10.8 The foreign-GPU guard

Other apps keep models loaded while idle, so the guard looks for residency, not just activity
(PLAN §6 Rule 4). It is in place before VoxPop's first real render.

#### 10.8.1 When it runs

- Before every CUDA context creation, that is, a host's first `load`.
- After acquiring the lease, when the previous holder was another app, before the first command is
  sent. VoxPop counts the previous holder as foreign when it saw a foreign holder during its wait,
  or when the lease directory's modification time (`st_mtime_ns`) has changed since VoxPop's own
  last write there: every other app's note write or delete changes it, even for a section too short
  to see.
- For a handover from a lease-sharing app (`lyrebird_sharing: yes`), a `clear` verdict is reused for
  60 s while the cheap WSL checks are unchanged: WSL `nvidia-smi` device memory within 512 MiB of the
  guarded reading, and the same WSL process matches. Context creation always runs the full guard.
  *Decided here:* alternating with LyreBird line by line would otherwise cost about 6 s of sampling
  per line, and LyreBird's own activity is already excluded by the lease.
- After a second `oom` (§10.7.5), when an admission shortfall isn't VoxPop's own (§10.7.3), when a
  settle can't account for memory (§10.9.5), and when a T2 test or a GPU window asks for "the guard
  reports idle" (`clear`; §9, §17).
- It runs while VoxPop holds the lease (`guard_check`). *Decided here:* PLAN §6 Rule 4 says
  "before it takes the lease"; holding the lease during the 5 s sample stops LyreBird starting
  meanwhile, so any activity measured comes from an app outside the lease.

#### 10.8.2 What it samples

All of these only read (§1.8.10).
- **Card, from Windows** (inside WSL, `nvidia-smi` can't report utilisation; PLAN §6): five samples
  1 s apart of `/mnt/c/Windows/System32/nvidia-smi.exe --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits`,
  and one `--query-compute-apps=pid,process_name,used_memory --format=csv,noheader,nounits`. A
  Windows process listed there names an app; WSL processes don't appear one by one. *Errata (reuse
  note §2.1, `gpu.py`):* `utilization.gpu` comes from the Windows tool, never from WSL.
- **WSL processes:** `/proc/*/cmdline` of every readable process.
- **Windows processes and listeners:** one PowerShell call through LyreBird's kept interop
  (`interop.run_powershell`, `interop.py:80-92`):
  `Get-CimInstance Win32_Process | Select-Object ProcessId,Name,CommandLine` and
  `Get-NetTCPConnection -State Listen | Select-Object LocalPort,OwningProcess`, as compressed JSON.
- **WSL listeners:** `/proc/net/tcp` and `/proc/net/tcp6`.
- Ports only corroborate: VoxPop never connects to another app's port (§1.7.2).
- If the Windows tool or the interop call fails, the verdict is `not_measurable`, never `clear`.

#### 10.8.3 The idle baseline

- Measured in GPU window 1 (§17), with ChapterStream and LyreBird stopped by the owner and no VoxPop
  host running: 60 samples 1 s apart of the Windows query above.
- Stored as the setting `gpu.idle_baseline` (§12): `{measured_at, used_mb` (median), `util_p95_pct,
  driver_version}`.
- It becomes stale when the driver version changes (§10.10.5) and must be measured again.
- Without a valid baseline, the memory test is `not_measurable`, so every context creation asks the
  owner (§10.8.6). *Decided here:* asking is the honest default until the baseline exists.

#### 10.8.4 The verdict

- `foreign_mb` = mean `memory.used` − baseline `used_mb` − `voxpop_mb`, where `voxpop_mb` is the
  VRAM of VoxPop's live hosts that have a context (§10.7.2).
- `activity` = mean `utilization.gpu` more than 10 percentage points above the baseline's
  `util_p95_pct`, while no VoxPop command runs.
- `apps` = the apps of §10.8.5 found running, each with its evidence: `process`, `listener` or
  `compute_app`.

| Verdict | When |
|---|---|
| `clear` | `foreign_mb ≤ 1536`, no `activity`, and no app found whose residency signal is `process` |
| `shared` | Otherwise. Memory above the threshold with no app found adds the app `unknown` |
| `not_measurable` | The Windows samples or scans failed, or there is no valid baseline |

*Decided here:* 1,536 MiB, the low end of the review's 1.5–2 GB, so a small resident model isn't
missed; a 10-point utilisation margin above the measured idle level, because the desktop and the
Chrome window use the GPU a little.

#### 10.8.5 The apps table

Kept as data in one module (`foreign_apps.py`), which §1.1.1's copy-hygiene test lists as an
exception. Adding an app is a SPEC change.

| App key | Shown as | Side | Matched by (read-only) | Residency signal | Hint shown |
|---|---|---|---|---|---|
| `lyrebird` | LyreBird | WSL | `python -m lyrebird_engine.gpu_worker` | `process`: its worker exists only while a model is loaded or loading | "Unload models from LyreBird's tray menu" |
| `chapterstream-chatterbox` | ChapterStream's Chatterbox | WSL | command line contains `chatterbox_server/server.py` | `process` (about 5 GB per pool instance) | "Stop ChapterStream's GPU services" |
| `chapterstream-musicgen` | ChapterStream's MusicGen | WSL | `musicgen_server/server.py` | `process` | Same |
| `chapterstream-audiogen` | ChapterStream's AudioGen | WSL | `audiogen_server/server.py` | `process` | Same |
| `chapterstream-whisper` | ChapterStream (Whisper) | Windows | `python.exe` whose command line runs `backend/main.py` or `backend\main.py` | `memory`: Whisper loads on demand and unloads 180 s after use | "Wait about 3 minutes after ChapterStream's last check" |
| `qwen-llm` | ChapterStream's Qwen model | WSL | `vllm.entrypoints.openai.api_server` or `sglang.launch_server` | `process` (about 24 GB) | "Stop the Qwen service" |
| `comfyui` | ComfyUI | Windows | `python.exe` whose command line contains `ComfyUI\main.py` or `ComfyUI/main.py` | `memory`: models load on first use | "Close ComfyUI" |
| `chapterstream-other` | One of ChapterStream's GPU services | WSL | command line contains `server.py --port 87` (the pattern ChapterStream's own stop script uses, which also covers its Orpheus servers) | `process` | "Stop ChapterStream's GPU services" |

- Rows are tried in order and the first match wins, so a Chatterbox server isn't also counted as
  `chapterstream-other`.
- `process` means the process running implies GPU memory. `memory` means the process names the app,
  but residency is judged from `foreign_mb` (or a `compute_app` listing).
- Listeners that corroborate: 8765–8799 (ChapterStream's GPU services), 8010–8011 (Qwen), 8188
  (ComfyUI), 8642–8649 (LyreBird) (§1.7.2).
- Sources: ChapterStream `tools/stop_gpu_services.sh`, `tools/chatterbox_server/launch_pool.sh`,
  `start-qwen.bat`, `scripts/run_llm_fg.sh`, `scripts/run_sglang.sh`, `start-comfyui.bat`,
  `backend/services/narration_quality.py:1686`. *Decided here:* ChapterStream's MusicGen, AudioGen
  and other port-87xx servers are added to PLAN's list, because its own stop script treats them as
  GPU services.

#### 10.8.6 What VoxPop does with the verdict

| Verdict | Action |
|---|---|
| `clear` | Proceed |
| `shared` with `activity` | Wait, always. A remembered choice covers residency, never another app computing |
| `shared`, residency only, and every app listed has a remembered "proceed while loaded" | Proceed. The lease log records the choices used, and so does every incident note |
| `shared` otherwise | Release the lease; lane `waiting_card`, e.g. "Waiting for the GPU: ChapterStream's Chatterbox has about 9.8 GB loaded"; check again every 30 s; one notice per episode, with a button per app and its hint |
| `not_measurable` | As `shared`, with the app `unknown` and the reason, e.g. "VoxPop can't read the card from Windows" or "The card's idle baseline isn't measured yet" |

- **Proceed while <app> is loaded (unproven)** (PLAN §19.13). Remembered per app in the setting
  `gpu.proceed_while_loaded` = `{app key: instant chosen}` (§12), listed and revocable in Settings →
  Advanced → GPU policy (§18). Every incident note lists the choices in force and whether one was in
  use.
- `unknown` can only be proceeded once ("Proceed once (unproven)"), never remembered. *Decided
  here:* an unidentified tenant could be anything, so a standing exception would be blind.
- When one app is listed, `foreign_mb` is shown as its memory ("about 9.8 GB"); with several, as
  their total.

#### 10.8.7 Is LyreBird sharing the lease?

At engine start and at every guard run, VoxPop finds LyreBird's processes (§10.8.5) and the fds they
have on a file named `nvidia0.lock` in a directory named `gpu-lease` (`/proc/<pid>/fd`, compared by
`os.stat` with the lease identity):

| `lyrebird_sharing` | When | Consequence |
|---|---|---|
| `yes` | A LyreBird process has a lease fd with the lease identity | LyreBird takes turns through the lease |
| `no_patch` | A LyreBird GPU worker runs without a lease fd | LyreBird is treated as an app outside the lease: its activity counts as foreign activity. One info notice per engine start: "LyreBird isn't sharing the GPU lease yet (its patch isn't applied)" |
| `mismatch` | A LyreBird process has a lease fd with another identity | Lane paused (`lease_problem`), notice: the apps resolve different lease files |
| `not_running` | No LyreBird process | — |
| `not_measurable` | `/proc` couldn't be read | Recorded |

### 10.9 Device incidents

#### 10.9.1 Record kinds

Every record gets an id `i_…` (§1.2.2), a row in `incidents` (§12) and a note directory
(§10.10.6).

| Kind | Device incident? | Trigger |
|---|---|---|
| `cuda_error` | Yes | A host's `error` with `code: "cuda"` and `fatal: true` (§8) |
| `host_died` | Yes if the host had initialised CUDA (`cuda_initialized`, §8), otherwise no | A host exits without the engine having sent `shutdown` |
| `server_error` | Yes (M4+) | A supervised server answers 5xx or drops the connection mid-request (PLAN §6 Rule 7) |
| `stopped_by_owner` | Yes | The owner chose Stop it on a hung host (§10.4.2) |
| `hung` | No | §10.4.2 |
| `stuck_host` | No: the lane is wedged | A host's teardown timeout (§10.4.1) expires while it is in state `D`, or it survives `SIGKILL` by 10 s |
| `settle_failed` | No: the lane is wedged | §10.9.5 |
| `canary_failed` | No: the lane pauses | §10.9.7 |

- Out of memory is never an incident (§10.7.5).
- Device incidents feed the breakers (§10.9.4) and the work items' infrastructure counts (§10.9.3).
- Incidents are counted per engine, for the Lab's reliability figures (PLAN §6 Rule 6; M4+).

#### 10.9.2 Procedure

1. **Stop admitting GPU work.** Lane `recovering`; waits are withdrawn; nothing is dispatched.
2. **Keep the lease.** The failing section already holds it. If no section was running (an idle host
   died), take it now; a foreign holder delays the rest.
3. **Stop every VoxPop GPU host,** because the evidence is that all contexts die (PLAN §6 Rule 5).
   Each live host is torn down (§10.3.5) one at a time, and a dead host is reaped. The lock already
   held covers every step, because it is held through one OFD the engine keeps open.
4. **Settle** (§10.9.5). Failure: GPU wedged (§10.9.6).
5. **Requeue or quarantine** the items in flight (§10.9.3).
6. **Breakers** (§10.9.4). If one trips: lane paused (`breaker`), lease released, notification; the
   procedure ends here.
7. **Back off:** wait 30 s × 2^(k−1), where k is the number of device incidents in the last 60
   minutes including this one, at most 900 s. The lease is released during the back-off.
8. **Canary pending:** the next GPU request first runs the canary in a fresh host (§10.9.7).

The incident note is written at step 1, updated at each step, and finalised after the canary or at
the end state (§10.10.6).

#### 10.9.3 Infrastructure attempts and quarantine

- A work item is **in flight at an incident** when its GPU command had been sent and had no terminal
  event when the incident was detected; for `stopped_by_owner`, the hung command.
- Each such item's `infra_incidents` count rises by 1 (a work-item column, §12). It is separate from
  NQ retries, and PLAN §9.5's retry limits don't count it (PLAN §6 Rule 5).
- At 1: the item is requeued in its old place with the same inputs and the same attempt number, so
  the same seed, because the interrupted attempt never finished. *Decided here:* two failures on
  identical inputs are the evidence quarantine relies on.
- At 2: the item is **quarantined**. It is never dispatched again automatically, and the queue
  carries on. The reason records the two incidents, the engine key and a text excerpt (the first 80
  characters of the spoken text): "Suspected crash trigger: in flight at two GPU incidents
  (i_…, i_…)". The owner can retry it; one more incident quarantines it again at once.
- *Decided here:* "at most 2" counts incidents, not retries, following PLAN §6 Rule 5's "a segment
  in flight at two incidents is quarantined".

#### 10.9.4 Breakers

| Breaker | Trips when |
|---|---|
| B1, burst | 3 device incidents within 10 minutes (PLAN §6 Rule 5) |
| B2, unattended | 2 device incidents within 60 minutes while unattended |
| B3, after a restart | A device incident within the first 5 GPU commands after a restart (incident recovery, resume from sleep, or the owner resuming), the canary included |

- A trip pauses the lane (`breaker`) and notifies (tray and Chrome). Resuming is the owner's action
  (§6), and the canary runs first. Windows are rolling by `detected_at`; resuming doesn't reset
  them.
- **Unattended** means no state-changing request from the UI in the last 15 minutes (§6 records
  `last_user_action_at`).
- *Decided here:* 15 minutes for "unattended", and N = 5 commands for B3, because a fault the
  restart didn't clear shows up within a few lines.

#### 10.9.5 Settle

Inputs: `before_mb`, the highest of the last three device readings before the stop was sent or the
failure detected; and `host_mb`, the host's VRAM (§10.7.2).

1. After the host has been reaped (M4+: every process of the server group), read device `used_mb`
   (§10.7.1) every 0.5 s.
2. **Flat:** the last 4 readings lie within 16 MiB of each other, at least 2 s after the reap
   (LyreBird's launcher uses the same 16 MiB step, `LyreBird.cs:2130-2153`).
3. Once flat, `released_mb = before_mb − used_mb`. **Settled** if `released_mb ≥ 0.5 × host_mb`, or
   `host_mb < 256`.
4. Flat but not released: run the guard. If it names another app (`shared`), the memory is taken to
   be that app's: settled, with `vram_unexplained` recorded, and the guard governs what follows.
   Otherwise `settle_failed` (`vram_not_returned`).
5. Not flat within 120 s: `settle_failed` (`vram_not_flat`).
6. Three failed readings in a row: hold the lease for the full 120 s, then release it, recording
   settle as `not_measurable`; admission then refuses until readings work (§10.7.1).

- Planned stops settle too. Every settle records `before_mb`, `after_mb`, `released_mb` and its
  duration in the lease log. GPU window 1 records the first real curves, which may move these
  constants (§17).
- *Decided here:* "settled" also needs half the host's memory back, because memory held by a crashed
  process has needed a WSL restart here (PLAN §6), and a flat reading alone wouldn't see that.

#### 10.9.6 GPU wedged

Entered on `settle_failed`, `stuck_host`, or a leftover from an earlier run in state `D` (§10.4.8).
- Lane `wedged`: no GPU work. The lease stays held while any VoxPop host is unreaped. After a failed
  settle, VoxPop keeps holding it too. *Decided here:* LyreBird shouldn't start on a card in an
  unknown state. The owner can still choose "Release the GPU lease anyway" (§6).
- Notice (error; tray and Chrome): "The GPU needs a WSL restart. VoxPop has stopped GPU work.
  Restarting WSL also stops <the apps found in WSL now, e.g. LyreBird, ChapterStream's Chatterbox>
  and every other WSL program. When you're ready, run `wsl --shutdown` in PowerShell, then start
  VoxPop again."
- VoxPop never runs `wsl --shutdown` or restarts WSL (§0 rule 11).
- The setting `gpu.wedged_at` (§12) makes the next start come back with the lane paused
  (`wedged_previous_run`). The first GPU work after the owner resumes runs the canary.

#### 10.9.7 Canary

- Runs before the first GPU request after: incident recovery, a resume from sleep, the owner resuming
  after a breaker, a wedge or a failed canary, and Stop it. Class `recovery`, its own section
  (`canary`), in a fresh host, one started after the event.
- **TTS host:** `tts.generate` of "This is a short check that the voice engine is working." with the
  model and voice of the request that triggered it, its default settings and seed 1. It passes when
  the output decodes, lasts at least 0.5 s, has only finite samples, and has an RMS level of at least
  −50 dBFS (§1.4.1). The audio is kept as `canary.flac` in the incident directory, never as a take.
- **GPU `nq` host:** transcribes the most recent take with an NQ verdict of `pass`. It passes when
  the transcript isn't empty.
- **Pass:** the triggering request runs next; for B3 the canary is command 1 (§10.9.4).
- **Fail:** record `canary_failed`, pause the lane (`canary_failed`), notify. There is no automatic
  retry.
- *Decided here:* the text, the seed and the thresholds. PLAN asks only for "finite, non-empty
  audio"; the length and level checks stop silence or a click passing.

#### 10.9.8 Sleep and resume

- The launcher forwards Windows `SystemEvents.PowerModeChanged` (`Suspend`, `Resume`) to the engine,
  best effort within 2 s (§4; the endpoint is §6's).
- **Suspend:** lane paused (`suspend`). Nothing new is dispatched; the command in flight continues
  until Windows freezes the VM.
- **Resume:** from the launcher's event, or the engine's backstop: every 5 s it compares wall-clock
  time with monotonic time, and a jump of more than 30 s means the VM was suspended. VoxPop then
  waits for the in-flight command (bounded by its timeout), tears down every GPU host, unpauses the
  lane with `canary_pending`, and runs the canary in a fresh host before work continues (PLAN §6
  Rule 5).
- An error from the in-flight command after resume starts the incident procedure.
- *Decided here:* the backstop, so a dev engine without the launcher, or a lost event, still
  recovers safely.

#### 10.9.9 At engine start

- The lane starts paused when: work was queued (`restart`; PLAN §9.5); the last run ended wedged
  (`wedged_previous_run`); the version record changed (`versions_changed`, §10.10.5); or the lease
  checks failed (`lease_problem`, §10.2.2).
- The first GPU work after resuming runs the canary when the last run ended with an open incident,
  a wedge or a version change.

### 10.10 The evidence trail

The November crashes left no trace in Windows' logs, and their cause is unknown, so VoxPop keeps
evidence from both sides from start-up (PLAN §6 Rules 5–6). All files below are under
`<app home>/logs/`, UTF-8, with instants as §1.3 defines; their retention is §13's (14 days unless
stated).

#### 10.10.1 The kernel log

- At start-up (real mode), the engine opens `/dev/kmsg` read-only and non-blocking. If that fails,
  the kernel log is `unavailable: <reason>`: every incident note says "kernel log unavailable:
  <reason>", and one info notice says so. (`kernel.dmesg_restrict` was 0 on 2026-12-08.)
- If it opens, the thread `vp-kmsg` reads every record from the oldest still in the ring buffer,
  then follows new ones, appending each to `kernel-<YYYYMMDD>.log` as
  `<instant read> <kernel seconds since boot> <seq> <priority> <message>`. It skips records already
  written, using `/proc/sys/kernel/random/boot_id` and the last `seq`, kept in `kernel.state`, so a
  restarted engine doesn't duplicate them. Above 100 lines a second it writes the first 100 of each
  second and then "… <n> lines suppressed".
- Streaming from start-up means a long render can't push the dxg lines out of the ring buffer
  (PLAN §6 Rule 5).
- Fake mode never opens `/dev/kmsg`; it reads a scripted source (§10.11.1).

#### 10.10.2 The rolling record

- One long-running interop process, VoxPop's own:
  `nvidia-smi.exe --query-gpu=timestamp,memory.used,memory.total,utilization.gpu,utilization.memory,temperature.gpu,power.draw,clocks.sm,clocks.mem,clocks_event_reasons.active,pstate --format=csv,noheader,nounits -lms 3000`.
  If the driver rejects `clocks_event_reasons.active`, VoxPop uses the older
  `clocks_throttle_reasons.active` and records which one. If the process exits, it is restarted
  after 5 s, doubling to at most 5 minutes. It ends when the engine closes its pipe.
- Every 3 s (PLAN asks for 2–5 s) one JSON line:

```json
{"at": "2026-12-08T18:15:03.000Z",
 "win": {"used_mb": 14540, "total_mb": 32607, "util_pct": 87, "mem_util_pct": 41, "temp_c": 61,
         "power_w": 312.5, "sm_mhz": 2602, "mem_mhz": 13801, "event_reasons": "0x0000000000000000",
         "pstate": "P1"},
 "wsl": {"mem_available_mb": 18311, "swap_total_mb": 8192, "swap_free_mb": 8192},
 "lease": {"held": true, "holder": {"app": "voxpop", "pid": 4242, "host": "chatterbox",
                                    "purpose": "tts.generate"}, "waiters": []},
 "voxpop": {"section": {"host": "chatterbox", "command": "tts.generate",
                        "req_id": "w_3f9a0c2b7d14e865:1", "since": "2026-12-08T18:15:01.250Z"},
            "hosts": [{"host": "chatterbox", "pid": 4321, "vram_mb": 4000, "rss_mb": 5200}]}}
```

- If the Windows stream fails, `win` is `null` with `win_error`, and `wsl.device_used_mb` comes from
  WSL `nvidia-smi` (§10.7.1) every 3 s instead.
- Kept: the last 60 minutes in memory, and on disk as hourly files `gpu-record-<YYYYMMDD>-<HH>.jsonl`,
  the newest 24 kept, so an engine crash doesn't lose it. *Decided here:* one streaming process
  instead of a Windows process start every 3 s; disk copies because the engine itself may be what
  crashed.

#### 10.10.3 Windows events

When an incident is finalised, one PowerShell call through interop collects
`Get-WinEvent -FilterHashtable @{LogName='System','Application'; StartTime=<detected − 10 min>; EndTime=<now>; Level=1,2,3}`,
keeping events whose provider matches `nvlddmkm|Display|DxgKrnl|dxgkrnl|WHEA|Kernel-Power|Windows Error Reporting|LiveKernelEvent|Hyper-V|Lxss|WSL`,
at most 500, written as `windows-events.json`. A failure is recorded with its reason. Fake mode
never runs it.

#### 10.10.4 The lease log

`lease-<YYYYMMDD>.jsonl`: one line per VoxPop section, and one per foreign section VoxPop observed.

```json
{"at": "2026-12-08T18:15:05.460Z", "app": "voxpop", "host": "chatterbox", "purpose": "tts.generate",
 "req_id": "w_3f9a0c2b7d14e865:1", "work_item_id": "w_3f9a0c2b7d14e865",
 "wait_s": 12.4, "hold_s": 4.21, "yield_s": 0.0,
 "foreign_holders": [{"app": "lyrebird", "pid": 5123, "purpose": "generate", "seen_s": 12.4}],
 "guard": "clear", "proceeded_unproven": [], "admission": {"free_mb": 18067, "need_mb": 1024},
 "settle": null, "outcome": "released"}
```

- `guard`: `skipped`, `clear`, `shared`, `not_measurable` or `proceeded_unproven`. `outcome`:
  `released`, `hung`, `incident`, `withdrawn` or `cancelled`. `settle` holds §10.9.5's figures for
  teardown sections.
- A foreign section line has `app`, `pid`, `host`, `purpose` (from its note) and `held_s`.
- **Long waits raise a notice:** an interactive request waiting more than 60 s; a production request
  waiting more than 15 minutes, then every further 15 minutes (PLAN §6 Rule 6). A VoxPop hold past
  its `max_hold_s` is already hung (§10.4.2).

#### 10.10.5 The version record

- At start-up (real mode), VoxPop records: the GPU name, driver and VBIOS versions from Windows
  `nvidia-smi.exe --query-gpu=name,driver_version,vbios_version --format=csv,noheader`; the WSL
  `nvidia-smi` driver version and the CUDA version in its header; the WSL kernel (`uname -r`); for
  each environment, the torch, torch CUDA and cuDNN versions from its last self-check record (§14);
  and the sysmem-fallback setting from the machine baseline (§17).
- It is stored as the setting `gpu.versions` (§12) with `recorded_at`.
- If the driver, the WSL kernel or an environment's torch or CUDA version changed, the lane starts
  paused (`versions_changed`) with the notice "The NVIDIA driver changed from 610.62 to <new>. Re-run
  the smoke tests in a GPU window, or continue without re-testing." Either choice is recorded, and
  the idle baseline is marked stale (§10.8.3). *Decided here:* PLAN §6 Rule 6 asks the owner to
  re-run the smoke tests; pausing until the owner answers stops unattended renders on an unproven
  stack.

#### 10.10.6 Incident notes

One directory per record: `<app home>/logs/incidents/<incident id>/` (§1.8.2).

| File | Contents |
|---|---|
| `incident.json` | The record (below), schema 1 |
| `kernel.log` | Every kernel line from 60 minutes before detection to finalisation, plus every line since start-up containing any of `dxg`, `dxgkrnl`, `nvidia`, `NVRM`, `Xid`, `oom-kill`, `Out of memory`, `segfault` or `hung_task`; or the reason it is unavailable |
| `gpu-record.jsonl` | The last 60 minutes of the rolling record |
| `lease.jsonl` | The last 60 minutes of the lease log |
| `windows-events.json` | §10.10.3 |
| `host-stderr.txt` | The affected host's last 500 stderr lines, including any `faulthandler` dump, redacted (§5) |
| `canary.flac` | The canary's audio, when one ran |

`incident.json`:

| Field | Type | Meaning |
|---|---|---|
| `schema` | integer | 1 (§1.6) |
| `id` | string | `i_…` |
| `kind`, `device_incident` | enum, boolean | §10.9.1 |
| `detected_at`, `ended_at` | instant | `ended_at` is `null` while open |
| `outcome` | enum | `open`, `recovered`, `recovered_by_itself`, `paused_breaker`, `paused_canary`, `wedged`, `released_by_owner` |
| `host`, `pid`, `pid_start_ticks`, `env_lock_sha256` | | The affected host |
| `command`, `req_id`, `model_key`, `voice_id` | | The command in flight, or `null` |
| `error` | object | `{code, message}`, redacted (§5) |
| `in_flight` | list | `{work_item_id, infra_incidents, action, text_excerpt}`; `action` is `requeued` or `quarantined` |
| `device` | object | `{used_mb, total_mb, memory_pressure}` |
| `lease` | object | The lease status object at detection (§10.3.8) |
| `card` | object | `{verdict, apps, foreign_mb, proceed_while_loaded: {app: instant}, used_unproven: [app]}` |
| `steps` | list | `{at, step, detail}`; `step` is one of `admission_stopped`, `host_stop_sent`, `host_reaped`, `settle`, `requeued`, `quarantined`, `breaker`, `backoff`, `canary`, `resumed`, `wedged`, `owner_action` |
| `settle` | object | `{result, before_mb, after_mb, released_mb, host_mb, seconds}`; `result` is `settled`, `vram_not_flat`, `vram_not_returned` or `not_measurable` |
| `canary` | object | `{result, reason, duration_s, rms_dbfs}`; `result` is `pass`, `fail` or `not_run` |
| `breaker` | object | `{tripped, backoff_s}`; `tripped` is `b1`, `b2`, `b3` or `null` |
| `stacks_dumped` | boolean | A `faulthandler` dump was captured |
| `kernel_log` | string | `available`, or `unavailable: <reason>` |
| `windows_events` | string | `collected`, `failed: <reason>`, or `not_run` |
| `versions` | object | The version record (§10.10.5) |

The `incidents` row (§12) holds `id`, `kind`, `device_incident`, `detected_at`, `ended_at`,
`outcome`, `host`, `model_key` and the note directory's stored path.

#### 10.10.7 Notices

§7 carries notices. The launcher shows a tray balloon for those marked "tray" (§4), and the UI
raises a Chrome notification for the same ones, as LyreBird's `notify.ts` does (§18; PLAN §4.4).

| Kind | Level | Tray and Chrome | When |
|---|---|---|---|
| `incident` | error | Yes | A device incident is detected |
| `gpu_paused` | warn | Yes | The lane pauses for `breaker`, `canary_failed`, `oom`, `versions_changed` or `lease_problem` |
| `gpu_wedged` | error | Yes | §10.9.6 |
| `host_hung` | error | Yes | §10.4.2 |
| `card_shared` | info | After 15 minutes of waiting | §10.8.6 |
| `lease_wait_long` | info | After 15 minutes of waiting | §10.10.4 |
| `memory_short` | info | No | §10.7.3 |
| `possible_vram_spill` | info | No | §10.7.6 |
| `kernel_log_unavailable` | info | No | §10.10.1 |
| `lyrebird_not_sharing` | warn | No | §10.8.7 |

The overnight summary on the Continue card (PLAN §4.4; §18) counts the period's device incidents,
quarantined items and the time the lane spent paused, hung or wedged.

### 10.11 Fakes, test hooks and the M0 fault tests

#### 10.11.1 Injection points

Each outside reading goes through one interface, defined in the module named; the engine wires the
fakes when started with `--fake` (§9 builds them).

| Interface | Module | Real | Fake |
|---|---|---|---|
| `DeviceMemory` | `gpu.py` | WSL `nvidia-smi` | A simulated 32,607 MiB card (LyreBird `scheduler.py:80-84`): fake hosts' reservations, scripted foreign memory, a settle delay or no settle |
| `WindowsGpu` | `gpu.py` | `nvidia-smi.exe` queries and the stream | Scripted samples |
| `ProcessScan` | `guard.py` | `/proc` and PowerShell | Fixture process tables, LyreBird and ChapterStream included |
| `KernelLog` | `evidence.py` | `/dev/kmsg` | Scripted lines |
| `WindowsEvents` | `evidence.py` | PowerShell `Get-WinEvent` | Scripted events |
| `Clock` | `gpu.py` | `time.monotonic`, `time.time` | Controllable |

- Fake mode never runs `nvidia-smi`, `nvidia-smi.exe` or PowerShell for GPU evidence, and never reads
  `/dev/kmsg` (PLAN §2 rule 12). `/proc/locks` and fdinfo stay real, because they describe the
  test's own lease file.
- Fake hosts follow every host rule in this section: the lease fd checks, the drain, the
  `faulthandler` registration, and a recorded synchronise point before every terminal event.

#### 10.11.2 The M0 fault tests (T0, on fakes)

§9 runs these in its harness and may renumber them; the pass conditions here are normative. Tests 6
and 8 belong to §12–§13 (a SIGKILLed engine) and §16 (CPU NQ never creates a CUDA context).

| # | Scenario | Passes when |
|---|---|---|
| 1 | A test helper holds the lease as app `lyrebird`, with a holder note | The lane shows `waiting_lease` naming the helper; no fake host enters a section while it holds the lease; a shared counter of processes inside a section never exceeds 1; after the helper releases and the turn-taking window passes, VoxPop proceeds; with a helper that keeps asking, the two alternate |
| 2 | `fault: cuda` during `tts.generate` (owner attended) | §10.9.2's steps happen in order: dispatch stops, every fake host is torn down, settle, the item is requeued with `infra_incidents = 1`, back-off, canary, resume; a third incident within 10 minutes trips B1 |
| 3 | VRAM never settles | `settle_failed` puts the lane in `wedged`; the lease stays held; the notice lists the WSL apps; the next engine start comes back paused (`wedged_previous_run`) |
| 4 | One line crashes its host twice | The item is quarantined (`infra_incidents = 2`) with its engine and excerpt; the next item runs |
| 5 | `fault: hang` | After the timeout the host is `hung`; it receives no signal except `SIGUSR1`; the lease stays held; the stacks are in the note; CPU lanes keep working; a late answer clears it; Stop it signals only after the owner's action |
| 7 | A host forks a child, then dies | The engine keeps the lease until it has reaped the host and settle has passed; the child has no fd on the lease file; after release, `/proc/locks` shows the lease free while the child still runs |
| 9 (lease part) | A fake engine pointed at the real lease directory; a real engine with `VOXPOP_GPU_LEASE_DIR` | Both refuse to start (`startup`) |
| 10 | The engine is SIGKILLed mid-section | The fake host drains, keeping the lease held until it exits; the next engine's sweep sends it `SIGTERM` only, and waits |
| 11 | Sweep fixtures | LyreBird engine and worker `/proc` fixtures never match; a lease-holding leftover gets `SIGTERM` only; a lease-free leftover is killed after its grace, and the kill is logged |
| 12 | Guard | A ChapterStream fixture puts the lane in `waiting_card`; a remembered choice lets it proceed and the incident note lists it; `unknown` can only be proceeded once; activity always waits |
| 13 | Suspend, then resume | Suspend stops dispatch; resume tears the hosts down and runs the canary before the next command |
| 14 | Cancel during a lease wait, and during a section | The wait ends within 1.1 s and the waiter note is deleted; in a section the lease is released only after `cancelled` |

### 10.12 Constants

Every number in this section, in one place. "Plan" means PLAN §6 or the review's starting value;
"here" means *decided here*. Settings marked "yes" are editable in Settings → Advanced → GPU policy
(§18), within the limits stated.

| Constant | Value | Source | Setting |
|---|---|---|---|
| Lease poll: start, growth, maximum | 0.1 s, ×1.5, 1.0 s | Plan (100 ms), here | No |
| Turn-taking window | 2.0 s, checked every 0.1 s | Here | No |
| Holder re-identification while waiting | 1.0 s | Here | No |
| Note size limit; stale `.part` age | 4 KiB; 10 min | Here | No |
| Timeout factor; floors and maximum holds | 3 × expected; §10.4.1 table | Plan (maximum hold), here | No |
| Cancel acknowledgement outside a section | 10 s | Plan, LyreBird `CANCEL_ACK_S` | No |
| Settle: interval, flat readings, flat band, minimum, returned share, deadline | 0.5 s, 4, 16 MiB, 2 s, 50%, 120 s | Plan (about 120 s), LyreBird launcher, here | No |
| Infrastructure incidents before quarantine | 2 | Plan | No |
| B1; B2; B3 | 3 in 10 min; 2 in 60 min unattended; any within 5 commands | Plan, here | No |
| Unattended after | 15 min without a UI action | Here | No |
| Back-off | 30 s × 2^(k−1), at most 900 s | Here | No |
| Canary: minimum length, minimum RMS | 0.5 s, −50 dBFS | Here | No |
| Guard: samples, foreign memory threshold, activity margin, re-check | 5 at 1 s, 1,536 MiB, 10 points, 30 s | Plan (about 5 s, 1.5–2 GB), here | No |
| Guard reuse after a lease-sharing handover | 60 s, while WSL memory stays within 512 MiB | Here | No |
| Idle baseline | 60 samples at 1 s | Here | No |
| VRAM headroom; RAM headroom | 3,072 MiB; 4,096 MiB | Plan | Yes, raise only |
| Windows available memory for a load | 2,048 MiB | Plan (optional), here | No |
| Budget margin; default context; default generation increment | 1.10; 600 MiB; 1,024 MiB | LyreBird, here | No |
| Admission re-check | 10 s | LyreBird `VRAM_RECHECK_S` | No |
| Idle unload | 10 min | Plan | Yes, 5–60 min |
| Minimum residency; warm-preference bound | 10 min | Plan (for example 10 min) | Yes, 0–60 min |
| Long call | `expected_s` over 120 s | Here | No |
| `oom` failures before the lane pauses | 3 in a row | Here | No |
| Possible spill | RTF over 2.0 × median, after 20 generations | Plan (about 2×), here | No |
| Memory pressure | Above 90% of device memory | Plan (about 90%) | No |
| Rolling record: interval, in memory, on disk | 3 s, 60 min, 24 hourly files | Plan (2–5 s, 60 min), here | No |
| Kernel log rate cap | 100 lines a second | Here | No |
| Long-wait notices | Interactive 60 s; production 15 min | Here | No |
| Resume backstop: check, jump | 5 s, 30 s | Here | No |
| Sweep: engine wait, leftover grace, state `D` limit | 90 s, 10 s, 60 s | Here | No |
| After `SIGKILL` (Stop it) | 10 s | Here | No |
| Launcher: wait after `drain_s`; after stdin EOF | 20 s; 130 s | LyreBird `ShutdownGrace`, here | No |
| `oom_score_adj` | CPU NQ +500, scorers +600, ffmpeg and DeepFilterNet3 +700, compile jobs +800 | Plan (+500 to +800), here | No |

## 11. The LyreBird lease patch

LyreBird shares the GPU lease through a patch the owner approved on 2026-12-08 (PLAN §19.6). The
owner sees the diff first and commits it (PLAN §2 rule 1). It is the only change VoxPop makes to
another app (§0 rule 1). Whether it should also unload LyreBird's idle model before handing over is
open (PLAN §19.12); VoxPop builds to the default, "share the lease only".

### 11.1 Scope

The patch makes LyreBird a lease v1 participant (§10.2–§10.3) as app `lyrebird`, and does nothing
else. Each item in scope is something lease v1 requires of a participant:

1. **Files and formats:** the same directory (from the password database), lock file, holder note,
   waiter note and atomic writes (§10.2).
2. **Engine-held locking:** LyreBird's engine opens one OFD per worker process, passes it with
   `pass_fds` and `LB_LEASE_FD`, takes the lease before sending `load`, `generate` or `unload`, and
   releases it after the answer (§10.3.2, §10.3.5, §10.3.6). `ping` and `cancel` stay unleased.
3. **Teardown and crash cover:** for `stop()` it takes the lease before sending `shutdown` and holds
   it until the worker has been reaped and VRAM has settled. After an unexpected exit, it keeps (or
   takes) the lease until the same point. Settle uses LyreBird's own `gpu.query_gpu` and §10.9.5's
   flat and released rules with the 120 s deadline. LyreBird has no wedged state, so at the deadline
   it logs a warning and releases; VoxPop's guard then judges what is left on the card.
4. **Worker rules:** the inherited fd made non-inheritable, closed in forked children, multiprocessing
   set to `spawn`; `torch.cuda.synchronize()` before `loaded`, `result`, `unloaded` and a non-fatal
   `error` in real mode; on its orderly shutdown and stdin-EOF paths, `LOCK_EX` on the fd, never
   `LOCK_UN` (§10.3.3, §10.4.6).
5. **Waits:** §10.3.4's polling, waiter note and turn-taking (§10.3.7). A wait ends on the job's
   cancel, Stop now and shutdown. While waiting, the job's phase reads "Waiting for the GPU: VoxPop
   is using it" (the holder from its note), and the waits are logged.
6. **Timeouts from acquisition:** because the lease is taken before the command is sent, LyreBird's
   existing command timeouts start when the lease is acquired (PLAN §6 Rule 1). Their values don't
   change.
7. **Isolation:** LyreBird's tests and fake mode never use the real lease directory. `Paths` gains
   the lease directory; the `paths` fixture uses `<tmp>/lease`; `--fake` uses
   `<app home>/tmp/fake-gpu-lease/`; `LYREBIRD_GPU_LEASE_DIR` is accepted only with `--fake` or in
   tests.
8. **LyreBird's own spec:** its `docs/SPEC.md` states lease v1 as it applies to LyreBird, adds the
   lease directory to its ground rule 2, and names VoxPop's SPEC §10 as the shared contract.

**Not in the patch.** Each would need the owner's separate approval:
- unloading LyreBird's idle model before handing over (PLAN §19.12's alternative), or any change to
  its idle unload, GPU modes or performance mode;
- LyreBird's kill paths: the command-timeout kill (`worker_client.py:446-466`), stop then kill
  (`:276-292`), the retiring-worker kill (`:302-316`), the cancel watchdog
  (`scheduler.py:1045-1064`), `PR_SET_PDEATHSIG(SIGKILL)` (`gpu_worker.py:1373-1386`), the sweep's
  `SIGKILL` (`lifecycle.py:263-273`) and the launcher's last-resort kill (`LyreBird.cs:1525-1559`);
- a foreign-GPU guard, incident handling, breakers, a rolling record or a kernel-log stream in
  LyreBird;
- any API, UI or launcher change beyond the job phase text;
- any import of, or call into, VoxPop. The patch adds a self-contained module.

*Decided here:* every in-scope item is needed for lease v1 as PLAN §6 Rule 1 states it ("LyreBird's
patch follows the same contract"); the kill paths are left alone because PLAN §19.6 approved sharing
the lease, not changing LyreBird's supervision.

### 11.2 Files it touches

All paths are in `c:\repos\MusicPrompter` at `b9f631f`. The new code follows LyreBird's own
conventions (`LB_` variables, `lb-` thread names), because it is LyreBird code.

| File | Change | Size (estimate) |
|---|---|---|
| `engine/lyrebird_engine/gpu_lease.py` | New: the lease v1 client (paths, open and identity check, acquire with polling and cancel, notes, waiter note, turn-taking, release, settle). Standard library only | ~250 lines |
| `engine/lyrebird_engine/config.py` | `Paths.gpu_lease_dir`; `default_paths()` resolves it; `LYREBIRD_GPU_LEASE_DIR` | ~25 |
| `engine/lyrebird_engine/__main__.py` | `--fake` uses the fake lease directory; real mode refuses the override | ~10 |
| `engine/lyrebird_engine/worker_client.py` | OFD per worker process, `pass_fds`, `LB_LEASE_FD`; acquire and release around `load`, `generate` and `unload` in `_request`, with the wait taken before `_command_lock` so `ping` isn't held up; teardown and crash holds with settle; lease waits cancellable | ~120 |
| `engine/lyrebird_engine/gpu_worker.py` | fd checks and hygiene; synchronise before answers; `LOCK_EX` on the shutdown and EOF paths | ~40 |
| `engine/lyrebird_engine/scheduler.py` | The job phase while the lease is awaited | ~15 |
| `engine/tests/conftest.py` | `paths` uses a temporary lease directory; a check that the real one is never opened | ~15 |
| `engine/tests/test_gpu_lease.py` | New: the conformance tests C1–C10 (§11.3) | ~250 |
| `engine/tests/test_worker_fake.py` | The worker's fd, the teardown hold, the crash hold | ~80 |
| `docs/SPEC.md` | Lease v1 for LyreBird; ground rule 2; notes in its §7 and §12 | ~40 |

Nothing else changes: not `app.py`, `lifecycle.py`, `launcher/`, `ui/` or `setup/`.

### 11.3 Conformance tests

Both implementations must pass these: VoxPop's lease client in its T0 suite (§9), LyreBird's in
`test_gpu_lease.py`.

| # | Test |
|---|---|
| C1 | The real path comes from the password database; fake mode and tests refuse it; real mode refuses the override |
| C2 | Each app reads the other's holder and waiter notes. The patch's tests carry a VoxPop-written note as a byte fixture, and VoxPop's carry a LyreBird one. Notes that aren't live are ignored |
| C3 | Two OFDs of the same file exclude each other, also inside one process |
| C4 | The holder note is written after acquiring and deleted before releasing; there is never a note naming the wrong holder |
| C5 | With both apps asking, sections alternate within the 2.0 s window |
| C6 | A cancelled wait ends within 1.1 s and deletes its waiter note |
| C7 | Teardown: the lock is held from before `shutdown` until the worker has been reaped and settle has passed |
| C8 | Unexpected exit: the lock is held, or taken at once, until reap and settle |
| C9 | A worker's forked child has no fd on the lease file |
| C10 | No test, and no fake-mode run, opens the real lease directory |

Before the diff goes to the owner, a dev-only VoxPop script (`tools/lease_conformance.py`) runs C3,
C5 and C7 across the two implementations: it loads the patched `gpu_lease.py` from the throwaway
clone (§11.4) in a separate process, against VoxPop's lease client, on a temporary directory.

### 11.4 Delivery

- **When:** in M0, after §10's lease code passes its T0 tests.
- **How it is made:** in a throwaway clone, `git clone --no-hardlinks c:\repos\MusicPrompter
  /tmp/vp-lyrebird-patch-<random>/` checked out at `b9f631f`. LyreBird's repository, its environments,
  its app home and its running processes are never written to or touched. Its fake test suite runs in
  the clone with a throwaway environment VoxPop builds (uv, from the clone's `engine/lock.txt`,
  leaving out what the fake suite doesn't import, such as torch), with `PYTHONDONTWRITEBYTECODE=1`
  and `LYREBIRD_GPU_LEASE_DIR` set to a temporary directory.
- **What the owner gets:** `patches/lyrebird-gpu-lease-v1.diff` in VoxPop's repository (§2), a
  `git diff b9f631f` of the clone. Its first lines, before the first `diff --git` line (which
  `git apply` skips), say what it does, its scope (§11.1), how to apply, test and revert it, and the
  residual risks below. *Decided here:* a plain diff, not `git format-patch`, so the commit in
  LyreBird is the owner's own.
- **The owner's steps:** read it; quit LyreBird;
  `git -C c:\repos\MusicPrompter apply --check <diff>`, then `apply`; run LyreBird's tests with the
  commands its own SPEC gives (its section 19); commit; start LyreBird again. Reverting is `git apply -R`. VoxPop then reports
  `lyrebird_sharing: yes` once a LyreBird worker runs (§10.8.7).
- **If LyreBird has moved on:** if `apply --check` fails because LyreBird's HEAD is past `b9f631f`,
  the patch is remade from a new clone of the new HEAD, never by editing LyreBird.
- **Until it is applied,** VoxPop treats LyreBird as an app outside the lease (`no_patch`, §10.8.7),
  and the guard covers it.
- **Residual risks the cover text states.** LyreBird still hard-kills in the places §11.1 lists. A
  kill inside a section can still wedge the card. When LyreBird's engine dies, PDEATHSIG kills its
  worker at once, so the lease is released without waiting for VRAM to settle; VoxPop's guard runs
  after any foreign holder and sees memory that hasn't come back. A follow-up patch (a `SIGTERM`
  drain, no kill inside a section) is the owner's call.
- **Changes later:** any change to §10.2–§10.3 is lease v2: a new LyreBird patch and the owner's
  approval (§1.6). M5's handover lists this patch as the one file set changed outside VoxPop.

## 12. Database schema v1 and migrations

The database is the single record of what VoxPop knows: projects and their text, voices, every take and how it was made, the queue, incidents and the Lab. This section fixes the database file and its connection, schema v1 in full, the states rows move through, the writes that must be atomic, and how the schema changes later. The files that rows point to are §13's. (PLAN §5.2 item 1, §5.3, §8)

### 12.1 What M0 builds

| Part | Built | First written |
|---|---|---|
| The database file, connection rules and open checks (§12.2) | M0 | M0 |
| The migration framework and the backup before a migration (§12.9, §13.8) | M0 | M0 |
| Schema v1: every table in §12.4, created by migration 1 | M0 | — |
| `migrations`, `properties`, `settings`, `file_intents` | M0 | M0 |
| The Booth: `projects`, `chapters`, `segments`, `segment_texts` | M0 | M0 (the fake slice) |
| `voices`, `voice_rights`, `voice_engines`, `voice_clips`, `assets` | M0 | M0 (one fixture voice); M1a (the New voice flow) |
| `recipes`, `takes`, `judges`, `nq_checks`, `work_items`, `incidents`, `perf_stats` | M0 | M0 (the fake slice and the fault tests) |
| `nq_thresholds` | M0 | M1a (gate v1's starting values, §16) |
| `manuscript_revisions`, `blocks`, `block_texts`, `roles`, `edits`, `lexicon_entries`, `renders`, `render_segments`, `exports` | M0 | M1b |
| `flags`, `plays`, `approvals` | M0 | M1b (chapter-proof flags), M1c |
| `lab_systems`, `lab_runs`, `lab_entries`, `lab_scorers`, `lab_scores`, `listening_copies`, `lab_trials` | M0 | M4, or §17's GPU windows if §17 records its runs as Lab runs |
| Later migrations (§12.9.6) | M2, M3, M6, M7 | — |

*Decided here:* schema v1 holds every table up to M1 plus the Lab core, and M2+ features (title and narration records, the production lock, deliveries, the LLM and spend ledgers, recordings, mixing) get migrations of their own. No real data exists before M1, so a broad v1 costs no migration, the Lab's records are in place before the first purge runs (M1b), and the M2+ designs aren't settled yet.

### 12.2 The database file and connection

- **File.** `<app home>/db/voxpop.db`, with its `-wal` and `-shm` files, on WSL's ext4 (§1.8.2), never under `/mnt/`. §4's start-up guarantees one engine per app home before the database opens.
- **Connection.** As LyreBird's (`db.py:6-14`, `545-566`, `652-666`): one read-write connection opened with `check_same_thread=False`, `isolation_level=None` and a 5 s timeout; one `RLock` held by every public database method; every write in one `BEGIN IMMEDIATE` transaction, which a nested call joins. Long work (a bulk import, the purge's selection, a reconcile) runs in a thread that holds the lock, never on the event loop.
- **Read-only connection.** Backups (§13.8) and the consistency checks (§12.10.1) use a second connection opened as `file:<path>?mode=ro` (a URI), so `VACUUM INTO` never holds the write lock. *Decided here:* LyreBird runs `VACUUM INTO` under its only connection's lock (`db.py:615-616`), which would stall the engine for seconds on a book-sized database.
- **Close.** `PRAGMA optimize`, then `PRAGMA wal_checkpoint(TRUNCATE)` (LyreBird `db.py:580-589`).

**Pragmas,** set at every open:

| Pragma | Value | Note |
|---|---|---|
| `journal_mode` | `WAL`; the reply must be `wal` | LyreBird `db.py:553-557`: WAL needs a local file system |
| `synchronous` | `FULL` (2) | Every commit is flushed, so a crash or a WSL restart can't undo a recorded take (PLAN §5.3). LyreBird uses `NORMAL` (`db.py:560-561`) |
| `foreign_keys` | `ON` | |
| `busy_timeout` | `5000` | LyreBird `BUSY_TIMEOUT_MS` |
| `application_id` | `1448103760` (`0x56504F50`, "VPOP") | set by migration 1. *Decided here:* the engine refuses a LyreBird or other SQLite file opened by mistake |
| `user_version` | the schema version | §1.6 |

**Requirements.** SQLite 3.38.0 or newer, built with FTS5 (`PRAGMA compile_options` lists `ENABLE_FTS5`); JSON functions are built in from 3.38. The version is logged and recorded in `properties` at every open, and a T0 test asserts the requirement in the `control` environment (§14). *Decided here:* 3.38 gives STRICT tables and `json_valid` in CHECK constraints.

**Open sequence,** run by §4's start-up after the stale-process sweep and before any port is bound. Each failure ends start-up with `VP_ERROR` code `db` (§1.6) and the message shown; `{backups}` is the library's `Backups` folder as a Windows path.

| # | Step | On failure |
|---|---|---|
| 1 | Check the SQLite version and FTS5 | `SQLite {version} can't run VoxPop's database: it needs 3.38.0 or newer, built with FTS5.` |
| 2 | Connect and set WAL | `SQLite refused WAL mode for {path}. The database must be on WSL's ext4 disk, never under /mnt.` |
| 3 | Classify the file (below) | `{path} isn't a VoxPop database (application id {id}). Nothing was changed.` |
| 4 | Refuse a newer schema | `This database is schema v{n}, newer than this VoxPop (schema v{m}). Use a newer VoxPop, or restore an older backup from {backups}.` |
| 5 | `PRAGMA quick_check` must return `ok` (LyreBird `__main__.py:325-327`) | `The database {path} failed its integrity check. Restore a backup from {backups} (§13.8).` |
| 6 | If `1 ≤ user_version < SCHEMA_VERSION`: back up first (§13.8, reason `premigrate`) | `Couldn't back up the database before migrating it from v{n} to v{m}: {reason}. Nothing was changed.` |
| 7 | Run the pending migrations (§12.9) | `Migration to schema v{k} failed: {reason}. The database is still at v{k-1}, and the backup {name} is in {backups}.` |
| 8 | After any migration: `PRAGMA foreign_key_check` returns no rows and `quick_check` returns `ok` | `After migrating to v{m}, the database failed {check}. Restore {name} from {backups}.` |
| 9 | Record the open in `properties`; make sure the Booth exists (§12.5.1) | `VP_ERROR` code `startup` (§4) |

Classification (step 3):

| `application_id` | `user_version` | Tables | Result |
|---|---|---|---|
| 0 | 0 | none | a new database: every migration runs, with no backup |
| 1448103760 | 1 or more | any | VoxPop's: steps 4–8 |
| anything else | | | refused |

### 12.3 Schema rules

These hold for every table in §12.4 and in every later migration. §12.10 says which test checks each.

1. **STRICT tables.** Column types are only INTEGER, REAL, TEXT and BLOB, and SQLite refuses a value it can't store losslessly. *Decided here:* a type error then fails at the write, not at a later read.
2. **Ids.** A record's primary key is `id TEXT` with `CHECK (id GLOB '<prefix>_*' AND length(id) = 18)`; the database layer checks the full grammar `^[a-z]_[0-9a-f]{16}$` before writing (§1.2.1). Recipes (`q`), judges (`j`) and Lab systems (`y`) have derived ids: the prefix plus the first 16 hex digits of the SHA-256 of the row's canonical JSON (§1.4.3), which the row stores. Inserting a derived id that already exists compares the stored JSON byte for byte: equal is a no-op, different raises `IdCollisionError` (`id_collision`, §1.2.1).
3. **Row ids.** `INTEGER PRIMARY KEY` is used only for logs whose rows have no id of their own (§1.2.2): `plays`, `approvals`, `lab_entries`, `lab_scores`, `lab_trials` and `file_intents`.
4. **Times, text and numbers.** Every `_at` column holds a §1.3 instant of 24 characters or NULL, and every `_date` column `YYYY-MM-DD`; the database layer validates both before writing (LyreBird `_check_timestamp`, `db.py:339-346`). Text is NFC. Units follow §1.4.1.
5. **JSON columns.** Every `_json` column has `CHECK (json_valid(…))`. The layer writes them with `allow_nan=False` (LyreBird `_dumps`, `db.py:240-244`), in canonical form wherever an id or a hash is derived from them.
6. **Booleans** are INTEGER with `CHECK (x IN (0,1))`; the API shows `true` and `false` (§1.4.2).
7. **Stored paths** (`path`, `mirror_path`, `words_path`, `report_path`) follow §1.8.8: `work:` or `library:` plus a relative path. A `folder` column holds a library-relative folder. No absolute path is ever stored.
8. **Closed and open enums.** A closed enum has a CHECK that lists every value the plan names, later milestones' included, because changing a CHECK means rebuilding the table (§12.9.4). An open enum belongs to another section and may grow, so it has no CHECK, and the database layer validates it against its owner's list: `incidents.kind` and `incidents.state` (§10), `recipes.precision` (§8), `flags.category` and `flags.reason_code` (§16; PLAN §4.3), `work_items.reason`, `work_items.wait_reason` and `work_items.error_code` (§12.6.2, §10), `perf_stats.metric` (§12.4.6) and `lab_scores.metric` (M4). *Decided here:* owners can add values without a migration, and the plan's fixed enums still fail at the write.
9. **Nothing is deleted.** The engine deletes rows only from `settings` (a reset to the default), `properties`, `perf_stats` (a reset) and `file_intents` (consumed, §13.4.4). Every other row is kept, and removal is a state or a `removed_at`, `archived_at` or `trashed_at` instant. Triggers refuse a DELETE on `takes`, `recipes`, `nq_checks`, `work_items`, `segment_texts`, `block_texts` and `render_segments`, so foreign keys need no `ON DELETE` action. Projects are archived, never deleted, in v1. *Decided here:* provenance is permanent (PLAN §2 rule 6), and the purge keeps each take's row and recipe (PLAN §5.3).
10. **Immutable records.** Triggers refuse any UPDATE of `recipes`, `judges`, `lab_systems`, `nq_checks`, `segment_texts`, `block_texts`, `render_segments`, `plays` and `approvals`; an UPDATE that names a provenance column of `takes` or `assets`; an UPDATE of a render's audio or manifest once it has left `building`; any change to a Lab manifest once frozen; and any change to a voice's source or engine binding. An `UPDATE OF` trigger fires when the column is named even with an unchanged value, so the layer never names these columns in an UPDATE.
11. **One transaction per change.** A change that touches several rows is one transaction (§12.7), so nothing ever reads a half-applied change (LyreBird `db.py:9-11`).

### 12.4 Schema v1 (migration 1)

The SQL blocks of this section, in order, are migration 1, kept verbatim in `engine/voxpop_engine/sql/schema_v1.sql`. A T0 test strips the comments and collapses the whitespace of both and fails on any difference, so code and spec can't drift (§0). The SQL was run on SQLite 3.51 on 2026-12-08, statement by statement inside one transaction as the runner does (§12.9.1): 112 statements, 40 tables plus the search index, 29 triggers and 41 indexes, with every guard refusing the bad write it exists for.

A foreign key may name a table created further down; SQLite resolves it when a row is written.

#### 12.4.1 Engine state

```sql
PRAGMA application_id = 1448103760;

CREATE TABLE migrations (
  version      INTEGER PRIMARY KEY CHECK (version >= 1),
  applied_at   TEXT NOT NULL,
  app_version  TEXT NOT NULL,
  backup_name  TEXT,                -- library:Backups file made first; NULL for version 1
  duration_ms  INTEGER NOT NULL CHECK (duration_ms >= 0)
) STRICT;

CREATE TABLE properties (
  key          TEXT PRIMARY KEY,
  value_json   TEXT NOT NULL CHECK (json_valid(value_json)),
  updated_at   TEXT NOT NULL
) STRICT;

CREATE TABLE settings (
  key          TEXT PRIMARY KEY,
  value_json   TEXT NOT NULL CHECK (json_valid(value_json)),
  updated_at   TEXT NOT NULL
) STRICT;

CREATE TABLE file_intents (
  id            INTEGER PRIMARY KEY,
  kind          TEXT NOT NULL CHECK (kind IN ('take','nq_words','render','export','mirror','asset','listening_copy')),
  record_id     TEXT NOT NULL,
  work_item_id  TEXT REFERENCES work_items(id),
  dispatch_n    INTEGER,
  files_json    TEXT NOT NULL CHECK (json_valid(files_json)),
  apply_json    TEXT NOT NULL CHECK (json_valid(apply_json)),  -- the rows to write on completion (§13.4.4)
  created_at    TEXT NOT NULL,
  UNIQUE (kind, record_id)
) STRICT;
```

- `migrations` has one row per applied migration (§12.9.1). `properties` is the engine's own state and `settings` the owner's preferences (§12.8). `file_intents` makes writes of files and rows crash-safe (§13.4.4).

#### 12.4.2 Projects and the manuscript

```sql
CREATE TABLE projects (
  id             TEXT PRIMARY KEY CHECK (id GLOB 'p_*' AND length(id) = 18),
  kind           TEXT NOT NULL CHECK (kind IN ('book','script','show','line_list','booth','lab')),
  title          TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 300),
  author         TEXT,
  language       TEXT NOT NULL DEFAULT 'en-GB',
  narration      TEXT NOT NULL DEFAULT 'ai' CHECK (narration IN ('ai','owner','both')),
  folder         TEXT NOT NULL UNIQUE,   -- library-relative, fixed at creation: Projects/<slug>_<id6> (§1.8.6)
  settings_json  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(settings_json)),
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  archived_at    TEXT
) STRICT;
CREATE UNIQUE INDEX projects_one_booth ON projects(kind) WHERE kind = 'booth';

CREATE TABLE manuscript_revisions (
  id               TEXT PRIMARY KEY CHECK (id GLOB 'm_*' AND length(id) = 18),
  project_id       TEXT NOT NULL REFERENCES projects(id),
  n                INTEGER NOT NULL CHECK (n >= 1),
  parent_id        TEXT REFERENCES manuscript_revisions(id),
  reason           TEXT NOT NULL CHECK (reason IN ('import','reimport','edit')),
  note             TEXT NOT NULL DEFAULT '',
  source_asset_id  TEXT REFERENCES assets(id),
  parser_version   TEXT,
  created_at       TEXT NOT NULL,
  UNIQUE (project_id, n)
) STRICT;

CREATE TABLE chapters (
  id                 TEXT PRIMARY KEY CHECK (id GLOB 'c_*' AND length(id) = 18),
  project_id         TEXT NOT NULL REFERENCES projects(id),
  position           REAL NOT NULL,
  kind               TEXT NOT NULL DEFAULT 'chapter' CHECK (kind IN ('chapter','front_matter','back_matter','opening_credits','closing_credits','episode','booth','lab')),
  title              TEXT NOT NULL DEFAULT '',
  narrate            INTEGER NOT NULL DEFAULT 1 CHECK (narrate IN (0,1)),
  skip_reason        TEXT,
  narrator_role_id   TEXT REFERENCES roles(id),
  current_render_id  TEXT REFERENCES renders(id),   -- the working master Review plays
  frozen_render_id   TEXT REFERENCES renders(id),   -- the last approved master
  approved_at        TEXT,
  created_at         TEXT NOT NULL,
  updated_at         TEXT NOT NULL,
  removed_at         TEXT,
  UNIQUE (project_id, position),
  CHECK (narrate = 1 OR skip_reason IS NOT NULL),
  CHECK (approved_at IS NULL OR frozen_render_id IS NOT NULL)
) STRICT;
CREATE UNIQUE INDEX chapters_one_booth ON chapters(project_id) WHERE kind = 'booth';

CREATE TABLE blocks (
  id                 TEXT PRIMARY KEY CHECK (id GLOB 'b_*' AND length(id) = 18),
  chapter_id         TEXT NOT NULL REFERENCES chapters(id),
  position           REAL NOT NULL,
  kind               TEXT NOT NULL CHECK (kind IN ('heading','paragraph','scene_break','footnote','epigraph','quote','list_item','table','credits','other')),
  narrate            INTEGER NOT NULL DEFAULT 1 CHECK (narrate IN (0,1)),
  skip_reason        TEXT,
  manuscript_rev_id  TEXT REFERENCES manuscript_revisions(id),   -- current text: kept by block_texts_current
  text               TEXT NOT NULL DEFAULT '',
  text_sha256        TEXT,
  created_at         TEXT NOT NULL,
  removed_at         TEXT,
  UNIQUE (chapter_id, position),
  CHECK (narrate = 1 OR skip_reason IS NOT NULL)
) STRICT;

CREATE TABLE block_texts (
  block_id           TEXT NOT NULL REFERENCES blocks(id),
  manuscript_rev_id  TEXT NOT NULL REFERENCES manuscript_revisions(id),
  text               TEXT NOT NULL,
  text_sha256        TEXT NOT NULL CHECK (length(text_sha256) = 64),
  created_at         TEXT NOT NULL,
  PRIMARY KEY (block_id, manuscript_rev_id)
) STRICT;

CREATE TRIGGER block_texts_current AFTER INSERT ON block_texts BEGIN
  SELECT RAISE(ABORT, 'block text revisions must be added in revision order')
   WHERE (SELECT n FROM manuscript_revisions WHERE id = NEW.manuscript_rev_id)
         <= COALESCE((SELECT r.n FROM blocks b JOIN manuscript_revisions r ON r.id = b.manuscript_rev_id
                      WHERE b.id = NEW.block_id), 0);
  UPDATE blocks SET text = NEW.text, text_sha256 = NEW.text_sha256,
                    manuscript_rev_id = NEW.manuscript_rev_id
   WHERE id = NEW.block_id;
END;
CREATE TRIGGER block_texts_no_update BEFORE UPDATE ON block_texts BEGIN
  SELECT RAISE(ABORT, 'block_texts is append-only');
END;
CREATE TRIGGER block_texts_no_delete BEFORE DELETE ON block_texts BEGIN
  SELECT RAISE(ABORT, 'block_texts is append-only');
END;

CREATE TABLE roles (
  id            TEXT PRIMARY KEY CHECK (id GLOB 'k_*' AND length(id) = 18),
  project_id    TEXT NOT NULL REFERENCES projects(id),
  kind          TEXT NOT NULL CHECK (kind IN ('narrator','section_narrator','character')),
  name          TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
  voice_id      TEXT REFERENCES voices(id),
  engine_key    TEXT,
  post_json     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(post_json)),     -- speed, pitch, tone filter (PLAN §12)
  profile_json  TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(profile_json)),  -- character profile (PLAN §9.3)
  position      REAL NOT NULL,
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL,
  removed_at    TEXT,
  UNIQUE (project_id, name)
) STRICT;
CREATE UNIQUE INDEX roles_one_narrator ON roles(project_id) WHERE kind = 'narrator' AND removed_at IS NULL;
```

- **Project kinds.** `book`, `script` and `show` are the plan's (§1.1.5), `line_list` is M7's (PLAN §19.23), and `booth` and `lab` are internal (§12.5.1). `narration` records who narrates: an AI voice, you, or both (PLAN §4.2).
- **The block level.** *Decided here:* the manuscript has blocks (headings, paragraphs, scene breaks, footnotes and so on) inside chapters, and segments inside blocks, as PLAN §5.2 item 1 says. A block's text is stored once per manuscript revision in the append-only `block_texts`, and the trigger copies the newest into `blocks`. The manuscript at any revision is each block's newest text at or before it, and the imported file itself is kept as an asset (PLAN §2 rule 4).
- **Positions** are REAL, so a split or an insert takes a midpoint without renumbering (reuse note §3.5).
- **Removal.** A chapter, block or segment that leaves the manuscript gets `removed_at`; its takes and renders still point at it.
- **Roles.** One narrator per project until M6 adds section narrators and characters (PLAN §9.3). `post_json` holds the speed, pitch and tone settings that go with the role's voice in this book (PLAN §12).

#### 12.4.3 Segments, text revisions, edits and the lexicon

```sql
CREATE TABLE segments (
  id               TEXT PRIMARY KEY CHECK (id GLOB 's_*' AND length(id) = 18),
  chapter_id       TEXT NOT NULL REFERENCES chapters(id),
  block_id         TEXT REFERENCES blocks(id),
  position         REAL NOT NULL,
  role_id          TEXT REFERENCES roles(id),
  boundary         TEXT NOT NULL DEFAULT 'sentence' CHECK (boundary IN ('clause','sentence','dialogue_turn','narration_dialogue','paragraph','voice_change','scene','heading','chapter_end')),
  pause_after_ms   INTEGER CHECK (pause_after_ms IS NULL OR pause_after_ms BETWEEN 0 AND 10000),
  state            TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','queued','rendering','checking','pass','listen','failed','skipped','removed')),
  text_rev         INTEGER NOT NULL DEFAULT 0 CHECK (text_rev >= 0),   -- current revision: kept by segment_texts_current
  manuscript_text  TEXT NOT NULL DEFAULT '',
  spoken_text      TEXT NOT NULL DEFAULT '',
  spoken_sha256    TEXT,
  circled_take_id  TEXT REFERENCES takes(id),
  circled_by       TEXT CHECK (circled_by IN ('nq','owner')),
  circled_reason   TEXT,
  circled_at       TEXT,
  approved_at      TEXT,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL,
  removed_at       TEXT,
  UNIQUE (chapter_id, position),
  CHECK ((circled_take_id IS NULL) = (circled_by IS NULL)),
  CHECK ((circled_take_id IS NULL) = (circled_at IS NULL)),
  CHECK ((state = 'removed') = (removed_at IS NOT NULL))
) STRICT;
CREATE INDEX segments_state ON segments(chapter_id, state);
CREATE INDEX segments_block ON segments(block_id) WHERE block_id IS NOT NULL;

CREATE TABLE segment_texts (
  segment_id          TEXT NOT NULL REFERENCES segments(id),
  text_rev            INTEGER NOT NULL CHECK (text_rev >= 1),
  manuscript_rev_id   TEXT REFERENCES manuscript_revisions(id),
  span_start_char     INTEGER,
  span_end_char       INTEGER,
  manuscript_text     TEXT NOT NULL,
  spoken_text         TEXT NOT NULL CHECK (length(spoken_text) >= 1),
  spoken_sha256       TEXT NOT NULL CHECK (length(spoken_sha256) = 64),
  normaliser_version  TEXT,               -- performance layer that produced spoken_text (§9.2)
  splitter_version    TEXT,
  lexicon_sha256      TEXT,               -- snapshot of the lexicon entries applied
  edit_ids_json       TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(edit_ids_json)),
  reason              TEXT NOT NULL CHECK (reason IN ('new','manuscript_edit','lexicon','normaliser','edit','booth_edit')),
  created_at          TEXT NOT NULL,
  PRIMARY KEY (segment_id, text_rev),
  CHECK ((span_start_char IS NULL) = (span_end_char IS NULL)),
  CHECK (span_start_char IS NULL OR (span_start_char >= 0 AND span_end_char >= span_start_char))
) STRICT;

CREATE TRIGGER segment_texts_current AFTER INSERT ON segment_texts BEGIN
  SELECT RAISE(ABORT, 'segment text revisions must be consecutive')
   WHERE NEW.text_rev <> (SELECT text_rev FROM segments WHERE id = NEW.segment_id) + 1;
  UPDATE segments SET text_rev = NEW.text_rev, manuscript_text = NEW.manuscript_text,
                      spoken_text = NEW.spoken_text, spoken_sha256 = NEW.spoken_sha256,
                      updated_at = NEW.created_at
   WHERE id = NEW.segment_id;
END;
CREATE TRIGGER segment_texts_no_update BEFORE UPDATE ON segment_texts BEGIN
  SELECT RAISE(ABORT, 'segment_texts is append-only');
END;
CREATE TRIGGER segment_texts_no_delete BEFORE DELETE ON segment_texts BEGIN
  SELECT RAISE(ABORT, 'segment_texts is append-only');
END;

CREATE VIRTUAL TABLE segments_fts USING fts5(
  manuscript_text, spoken_text,
  content = 'segments', content_rowid = 'rowid',
  tokenize = 'unicode61 remove_diacritics 2'
);
CREATE TRIGGER segments_fts_ai AFTER INSERT ON segments BEGIN
  INSERT INTO segments_fts(rowid, manuscript_text, spoken_text)
  VALUES (NEW.rowid, NEW.manuscript_text, NEW.spoken_text);
END;
CREATE TRIGGER segments_fts_ad AFTER DELETE ON segments BEGIN
  INSERT INTO segments_fts(segments_fts, rowid, manuscript_text, spoken_text)
  VALUES ('delete', OLD.rowid, OLD.manuscript_text, OLD.spoken_text);
END;
CREATE TRIGGER segments_fts_au AFTER UPDATE OF manuscript_text, spoken_text ON segments BEGIN
  INSERT INTO segments_fts(segments_fts, rowid, manuscript_text, spoken_text)
  VALUES ('delete', OLD.rowid, OLD.manuscript_text, OLD.spoken_text);
  INSERT INTO segments_fts(rowid, manuscript_text, spoken_text)
  VALUES (NEW.rowid, NEW.manuscript_text, NEW.spoken_text);
END;

CREATE TABLE edits (
  id                 TEXT PRIMARY KEY CHECK (id GLOB 'e_*' AND length(id) = 18),
  project_id         TEXT NOT NULL REFERENCES projects(id),
  segment_id         TEXT REFERENCES segments(id),
  block_id           TEXT REFERENCES blocks(id),
  manuscript_rev_id  TEXT REFERENCES manuscript_revisions(id),
  span_start_char    INTEGER,
  span_end_char      INTEGER,
  kind               TEXT NOT NULL CHECK (kind IN ('respell','direction','adaptation_replace','adaptation_insert','adaptation_skip','pause')),
  text               TEXT NOT NULL DEFAULT '',
  reason             TEXT NOT NULL DEFAULT '',
  status             TEXT NOT NULL DEFAULT 'accepted' CHECK (status IN ('suggested','accepted','rejected','superseded')),
  author_approved    INTEGER NOT NULL DEFAULT 0 CHECK (author_approved IN (0,1)),
  source             TEXT NOT NULL CHECK (source IN ('owner','llm','normaliser','import')),
  source_ref         TEXT,
  created_at         TEXT NOT NULL,
  decided_at         TEXT,
  CHECK (segment_id IS NOT NULL OR block_id IS NOT NULL),
  CHECK ((span_start_char IS NULL) = (span_end_char IS NULL)),
  CHECK (span_start_char IS NULL OR (span_start_char >= 0 AND span_end_char >= span_start_char))
) STRICT;
CREATE INDEX edits_segment ON edits(segment_id, status) WHERE segment_id IS NOT NULL;
CREATE INDEX edits_block ON edits(block_id, status) WHERE block_id IS NOT NULL;

CREATE TABLE lexicon_entries (
  id              TEXT PRIMARY KEY CHECK (id GLOB 'l_*' AND length(id) = 18),
  project_id      TEXT REFERENCES projects(id),   -- NULL = the global lexicon
  engine_key      TEXT NOT NULL DEFAULT '',       -- '' = every engine; else a per-engine override
  term            TEXT NOT NULL CHECK (length(term) BETWEEN 1 AND 200),
  case_sensitive  INTEGER NOT NULL DEFAULT 0 CHECK (case_sensitive IN (0,1)),
  say_as          TEXT,                           -- ordinary-English respelling
  ipa             TEXT,
  status          TEXT NOT NULL CHECK (status IN ('suggested','accepted','author_confirmed','default_confirmed','rejected')),
  source          TEXT NOT NULL CHECK (source IN ('owner','llm_scan','seed','import','gate')),
  source_ref      TEXT,
  notes           TEXT NOT NULL DEFAULT '',
  created_at      TEXT NOT NULL,
  updated_at      TEXT NOT NULL,
  CHECK (status NOT IN ('accepted','author_confirmed') OR say_as IS NOT NULL OR ipa IS NOT NULL)
) STRICT;
CREATE UNIQUE INDEX lexicon_unique ON lexicon_entries(COALESCE(project_id, ''), engine_key, term);
```

- **Text revisions.** A segment's text lives in `segment_texts`, one row per revision, and the trigger copies the newest into `segments`. `text_rev` counts from 1 per segment and goes up by exactly one whenever its manuscript text or its spoken text changes: a manuscript edit, a lexicon or normaliser change that alters this segment's spoken text, a line edit, or a Booth edit. *Decided here:* one counter for every cause lets the completion check (§12.7) catch any change to what should be spoken (PLAN §9.1, §9.5).
- `manuscript_text` is the exact manuscript span, with `_char` offsets (§1.4.1) into the block's text at `manuscript_rev_id`. `spoken_text` is the expected spoken words after the performance layer, with no markup (PLAN §2 rule 4). Booth and Lab segments have no block and no manuscript revision.
- **Search.** `segments_fts` indexes the current manuscript and spoken text with accents folded (`remove_diacritics 2`), so "cafe" finds "café". Queries go through LyreBird's `fts_query` (`db.py:139-149`), which turns any input into quoted prefix terms, and join `segments` to leave out removed ones.
- **Edits** are line-scope entries of the performance layer: respellings, direction, adaptations and pauses (PLAN §9.2). A suggestion is an edit or lexicon entry in state `suggested` (§1.2.2). A fix for this book or all books is a lexicon entry; a manuscript fix is a new manuscript revision (PLAN §9.2).
- **Lexicon.** A NULL `project_id` means the global lexicon, and `engine_key` `''` means every engine. `default_confirmed` records the pronunciation gate's "default confirmed", which has no respelling (PLAN §9.2). The unique index treats NULL as global, so a term appears once per scope and engine.

#### 12.4.4 Voices and assets

```sql
CREATE TABLE assets (
  id               TEXT PRIMARY KEY CHECK (id GLOB 'a_*' AND length(id) = 18),
  kind             TEXT NOT NULL CHECK (kind IN ('reference_clip','raw_recording','room_tone','bed','cover','consent_document','derived_reference','zonos3_embedding','manuscript_file','upload')),
  origin           TEXT NOT NULL CHECK (origin IN ('upload','recorded','derived','imported','generated')),
  path             TEXT NOT NULL UNIQUE,
  sha256           TEXT NOT NULL CHECK (length(sha256) = 64),
  bytes            INTEGER NOT NULL CHECK (bytes >= 0),
  media_type       TEXT NOT NULL,
  original_name    TEXT,
  sample_rate      INTEGER,
  channels         INTEGER,
  duration_s       REAL,
  parent_asset_id  TEXT REFERENCES assets(id),
  passes_json      TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(passes_json)),
  generative       INTEGER NOT NULL DEFAULT 0 CHECK (generative IN (0,1)),
  file_state       TEXT NOT NULL DEFAULT 'present' CHECK (file_state IN ('present','missing','corrupt')),
  verified_at      TEXT,
  created_at       TEXT NOT NULL,
  CHECK (origin <> 'derived' OR parent_asset_id IS NOT NULL)
) STRICT;
CREATE INDEX assets_sha256 ON assets(sha256);
CREATE TRIGGER assets_provenance_immutable BEFORE UPDATE OF
  kind, origin, path, sha256, bytes, media_type, original_name, sample_rate, channels, duration_s,
  parent_asset_id, passes_json, generative, created_at
ON assets BEGIN
  SELECT RAISE(ABORT, 'asset provenance is immutable');
END;

CREATE TABLE voices (
  id                         TEXT PRIMARY KEY CHECK (id GLOB 'v_*' AND length(id) = 18),
  name                       TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
  source                     TEXT NOT NULL CHECK (source IN ('clone','design','preset','cloud')),
  bound_engine_key           TEXT,          -- presets, cloud voices and embedding-only clones (PLAN §8)
  design_json                TEXT CHECK (design_json IS NULL OR json_valid(design_json)),
  design_state               TEXT CHECK (design_state IN ('designing','locked')),
  locked_reference_asset_id  TEXT REFERENCES assets(id),
  language                   TEXT NOT NULL DEFAULT 'en-GB',
  description                TEXT NOT NULL DEFAULT '',
  tags_json                  TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(tags_json)),
  folder                     TEXT NOT NULL UNIQUE,
  preview_take_id            TEXT REFERENCES takes(id),
  created_at                 TEXT NOT NULL,
  updated_at                 TEXT NOT NULL,
  archived_at                TEXT,
  CHECK (source NOT IN ('preset','cloud') OR bound_engine_key IS NOT NULL),
  CHECK (source <> 'design' OR bound_engine_key IS NULL),
  CHECK ((source = 'design') = (design_state IS NOT NULL)),
  CHECK (design_state IS NOT 'locked' OR locked_reference_asset_id IS NOT NULL)
) STRICT;
CREATE TRIGGER voices_binding_fixed BEFORE UPDATE OF source, bound_engine_key ON voices BEGIN
  SELECT RAISE(ABORT, 'a voice''s source and engine binding never change');
END;

CREATE TABLE voice_rights (
  voice_id                 TEXT PRIMARY KEY REFERENCES voices(id),
  basis                    TEXT NOT NULL CHECK (basis IN ('own_voice','licensed_person','engine_preset','designed','cloud')),
  label                    TEXT NOT NULL CHECK (label IN ('voice_replica','ai_voice')),
  self_declared_at         TEXT,
  declaration_version      INTEGER,
  consent_person           TEXT,
  consent_asset_id         TEXT REFERENCES assets(id),
  consent_scope            TEXT,
  consent_date             TEXT,
  commercial_use           TEXT NOT NULL DEFAULT 'unknown' CHECK (commercial_use IN ('yes','conditional','no','unknown')),
  commercial_note          TEXT NOT NULL DEFAULT '',
  watermark                TEXT NOT NULL DEFAULT 'none',   -- e.g. 'perth'
  presentation             TEXT NOT NULL DEFAULT 'unspecified' CHECK (presentation IN ('male','female','unspecified')),
  real_person              INTEGER NOT NULL DEFAULT 0 CHECK (real_person IN (0,1)),
  real_person_name         TEXT,
  real_person_consent_ref  TEXT,
  updated_at               TEXT NOT NULL,
  CHECK ((basis IN ('own_voice','licensed_person')) = (label = 'voice_replica')),
  CHECK (basis = 'licensed_person' OR (consent_person IS NULL AND consent_asset_id IS NULL AND consent_scope IS NULL AND consent_date IS NULL)),
  CHECK (basis = 'own_voice' OR self_declared_at IS NULL),
  CHECK ((self_declared_at IS NULL) = (declaration_version IS NULL)),
  CHECK (real_person = 0 OR real_person_name IS NOT NULL)
) STRICT;

CREATE TABLE voice_engines (
  voice_id              TEXT NOT NULL REFERENCES voices(id),
  engine_key            TEXT NOT NULL,
  state                 TEXT NOT NULL DEFAULT 'not_prepared' CHECK (state IN ('not_prepared','preparing','ready','failed','unsupported')),
  state_reason          TEXT,
  provider_voice_id     TEXT,                  -- preset name, ElevenLabs voice id, Google voice name
  reference_asset_id    TEXT REFERENCES assets(id),   -- the reference derived for this engine
  reference_sha256      TEXT,
  reference_transcript  TEXT,
  derivation_version    INTEGER,
  tweaks_json           TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(tweaks_json)),
  nq_calibration_json   TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(nq_calibration_json)),  -- §12.5.5
  prepared_at           TEXT,
  updated_at            TEXT NOT NULL,
  PRIMARY KEY (voice_id, engine_key),
  CHECK (state <> 'ready' OR reference_asset_id IS NOT NULL OR provider_voice_id IS NOT NULL),
  CHECK (state NOT IN ('failed','unsupported') OR state_reason IS NOT NULL),
  CHECK ((reference_asset_id IS NULL) = (reference_sha256 IS NULL))
) STRICT;
CREATE TRIGGER voice_engines_bound BEFORE INSERT ON voice_engines BEGIN
  SELECT RAISE(ABORT, 'this voice is bound to another engine')
   WHERE (SELECT bound_engine_key FROM voices WHERE id = NEW.voice_id) IS NOT NULL
     AND (SELECT bound_engine_key FROM voices WHERE id = NEW.voice_id) <> NEW.engine_key;
END;
CREATE TRIGGER voice_engines_key_fixed BEFORE UPDATE OF voice_id, engine_key ON voice_engines BEGIN
  SELECT RAISE(ABORT, 'a per-engine voice record never changes its voice or engine');
END;

CREATE TABLE voice_clips (
  voice_id           TEXT NOT NULL REFERENCES voices(id),
  position           INTEGER NOT NULL CHECK (position >= 1),
  asset_id           TEXT NOT NULL REFERENCES assets(id),
  transcript         TEXT,
  transcript_source  TEXT CHECK (transcript_source IN ('script','whisper','owner')),
  transcript_check   TEXT NOT NULL DEFAULT 'not_run' CHECK (transcript_check IN ('pass','fail','not_run')),
  confirmed_at       TEXT,
  gate_state         TEXT NOT NULL DEFAULT 'not_run' CHECK (gate_state IN ('pass','fail','not_run')),
  gate_json          TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(gate_json)),
  snr_db             REAL,
  created_at         TEXT NOT NULL,
  removed_at         TEXT,
  PRIMARY KEY (voice_id, position),
  CHECK ((transcript IS NULL) = (transcript_source IS NULL))
) STRICT;
```

- **A voice is a source, a rights record and per-engine records** (PLAN §8). `voices` is the source; `voice_rights` is the rights record; `voice_engines` has one record per voice and engine (readiness, the derived reference, tweaks, NQ calibration); `voice_clips` lists a clone's clips with their checked transcripts.
- **Binding.** Presets and cloud voices are bound to one engine, and so is a ZONOS3 clone that has only an embedding; a clone from clips and a locked design move between engines (PLAN §8). The trigger refuses a per-engine record on any other engine, and a binding never changes.
- **Rights record** (PLAN §8, §9.10). `basis` is where the rights come from: your own voice, a licensed person, an engine preset, a design or a cloud voice. `label` follows from it, and the CHECK enforces the mapping: `voice_replica` (shown as "Authorized Voice Replica") for your own voice or a licensed person, otherwise `ai_voice` ("AI Voice"). Consent is a dated one-tick declaration for your own voice (`self_declared_at`, with the version of the declaration's wording), or, for a licensed person only, whose voice it is, the signed consent file, its scope and its date. `presentation` and `real_person` feed the stores' narrator subtypes (Google's and Kobo's, ONIX; M2).
- **Consent state** is computed, never stored: `recorded` when every field its basis needs is set, `missing` otherwise, and `not_applicable` for presets, designs and cloud voices. A voice whose consent is `missing` can't be used in a delivery profile (PLAN §8; M2).
- Every voice has its rights row from the start: the layer writes both in one transaction, and the consistency checks (§12.10.1) find a voice without one.
- **Assets** are stored files that aren't takes, renders or exports (§1.2.2). Their provenance columns never change, and a derived asset (a cleaned clip, a reference derived for one engine) names its parent and the passes that made it (§13.3).

#### 12.4.5 Recipes, takes and NQ

```sql
CREATE TABLE recipes (
  id               TEXT PRIMARY KEY CHECK (id GLOB 'q_*' AND length(id) = 18),
  recipe_json      TEXT NOT NULL CHECK (json_valid(recipe_json)),   -- canonical JSON (§12.5.2); the columns below copy it
  engine_key       TEXT NOT NULL,
  model_key        TEXT,
  model_rev        TEXT,
  env_lock_sha256  TEXT,
  device           TEXT NOT NULL CHECK (device IN ('cuda','cpu','cloud')),
  precision        TEXT NOT NULL,
  voice_id         TEXT REFERENCES voices(id),
  fake             INTEGER NOT NULL CHECK (fake IN (0,1)),
  created_at       TEXT NOT NULL
) STRICT;
CREATE INDEX recipes_engine ON recipes(engine_key, model_key);
CREATE TRIGGER recipes_no_update BEFORE UPDATE ON recipes BEGIN
  SELECT RAISE(ABORT, 'recipes are immutable');
END;
CREATE TRIGGER recipes_no_delete BEFORE DELETE ON recipes BEGIN
  SELECT RAISE(ABORT, 'recipes are never deleted');
END;

CREATE TABLE judges (
  id           TEXT PRIMARY KEY CHECK (id GLOB 'j_*' AND length(id) = 18),
  config_json  TEXT NOT NULL CHECK (json_valid(config_json)),   -- canonical JSON of §16's judge configuration
  created_at   TEXT NOT NULL
) STRICT;
CREATE TRIGGER judges_no_update BEFORE UPDATE ON judges BEGIN
  SELECT RAISE(ABORT, 'judges are immutable');
END;

CREATE TABLE nq_thresholds (
  judge_id         TEXT NOT NULL REFERENCES judges(id),
  profile          TEXT NOT NULL CHECK (profile IN ('tts','human')),
  version          INTEGER NOT NULL CHECK (version >= 1),
  thresholds_json  TEXT NOT NULL CHECK (json_valid(thresholds_json)),
  evidence_json    TEXT NOT NULL CHECK (json_valid(evidence_json)),   -- the calibration data behind it (PLAN §2 rule 3)
  approved_at      TEXT,
  created_at       TEXT NOT NULL,
  PRIMARY KEY (judge_id, profile, version)
) STRICT;

CREATE TABLE takes (
  id                         TEXT PRIMARY KEY CHECK (id GLOB 't_*' AND length(id) = 18),
  segment_id                 TEXT NOT NULL REFERENCES segments(id),
  text_rev                   INTEGER NOT NULL CHECK (text_rev >= 1),
  attempt                    INTEGER NOT NULL CHECK (attempt >= 1),
  retry_step                 INTEGER NOT NULL DEFAULT 1 CHECK (retry_step IN (1,2,3)),
  source                     TEXT NOT NULL CHECK (source IN ('render','recording','import','derived')),
  recipe_id                  TEXT REFERENCES recipes(id),
  parent_take_id             TEXT REFERENCES takes(id),
  source_asset_id            TEXT REFERENCES assets(id),
  source_start_s             REAL,
  source_end_s               REAL,
  seed                       INTEGER,
  engine_text                TEXT,          -- exactly what was sent, when it differs from spoken_text
  spoken_text                TEXT NOT NULL, -- the expected spoken words NQ compares against
  spoken_sha256              TEXT NOT NULL CHECK (length(spoken_sha256) = 64),
  passes_json                TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(passes_json)),
  generative                 INTEGER NOT NULL DEFAULT 0 CHECK (generative IN (0,1)),
  paid                       INTEGER NOT NULL DEFAULT 0 CHECK (paid IN (0,1)),
  cost_usd_micro             INTEGER CHECK (cost_usd_micro IS NULL OR cost_usd_micro >= 0),
  billed_chars               INTEGER CHECK (billed_chars IS NULL OR billed_chars >= 0),
  provider_request_ids_json  TEXT CHECK (provider_request_ids_json IS NULL OR json_valid(provider_request_ids_json)),
  requested_at               TEXT,
  work_item_id               TEXT REFERENCES work_items(id),
  req_id                     TEXT,
  path                       TEXT NOT NULL UNIQUE,
  audio_sha256               TEXT NOT NULL CHECK (length(audio_sha256) = 64),
  bytes                      INTEGER NOT NULL CHECK (bytes > 0),
  sample_rate                INTEGER NOT NULL CHECK (sample_rate BETWEEN 8000 AND 192000),
  channels                   INTEGER NOT NULL DEFAULT 1 CHECK (channels IN (1,2)),
  bit_depth                  INTEGER NOT NULL DEFAULT 24 CHECK (bit_depth IN (16,24)),
  frames                     INTEGER NOT NULL CHECK (frames > 0),
  duration_s                 REAL NOT NULL CHECK (duration_s > 0),
  peak_dbfs                  REAL,
  rms_dbfs                   REAL,
  qc_json                    TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(qc_json)),
  peaks                      BLOB,          -- §13.4.5
  gen_s                      REAL,
  rtf                        REAL,
  vram_peak_mb               INTEGER,
  rss_mb                     INTEGER,
  nq_state                   TEXT NOT NULL DEFAULT 'not_run' CHECK (nq_state IN ('pass','listen','retry','not_run')),
  nq_score                   REAL,
  nq_check_id                TEXT REFERENCES nq_checks(id),
  keep                       INTEGER NOT NULL DEFAULT 0 CHECK (keep IN (0,1)),
  keep_reason                TEXT,
  rating                     INTEGER CHECK (rating IS NULL OR rating BETWEEN 1 AND 5),
  notes                      TEXT NOT NULL DEFAULT '',
  trashed_at                 TEXT,
  file_state                 TEXT NOT NULL DEFAULT 'present' CHECK (file_state IN ('present','missing','corrupt','purging','purged')),
  file_state_at              TEXT,
  verified_at                TEXT,
  mirror_state               TEXT NOT NULL DEFAULT 'none' CHECK (mirror_state IN ('none','pending','done','missing','failed')),
  mirror_path                TEXT,
  mirrored_at                TEXT,
  adopted                    TEXT CHECK (adopted IN ('crash','restore')),
  created_at                 TEXT NOT NULL,
  CHECK (CASE source
           WHEN 'render'    THEN recipe_id IS NOT NULL AND parent_take_id IS NULL AND source_asset_id IS NULL AND work_item_id IS NOT NULL
           WHEN 'recording' THEN recipe_id IS NULL AND parent_take_id IS NULL AND source_asset_id IS NOT NULL
           WHEN 'import'    THEN recipe_id IS NULL AND parent_take_id IS NULL AND source_asset_id IS NOT NULL
           WHEN 'derived'   THEN parent_take_id IS NOT NULL AND source_asset_id IS NULL
         END),
  CHECK (paid = 0 OR source = 'render'),
  CHECK (keep = 0 OR keep_reason IS NOT NULL),
  CHECK (nq_check_id IS NOT NULL OR (nq_state = 'not_run' AND nq_score IS NULL)),
  CHECK (mirror_state IN ('none','pending','failed') OR mirror_path IS NOT NULL),
  CHECK ((source_start_s IS NULL) = (source_end_s IS NULL))
) STRICT;
CREATE UNIQUE INDEX takes_one_per_attempt ON takes(segment_id, text_rev, attempt) WHERE source = 'render';
CREATE INDEX takes_segment ON takes(segment_id, created_at);
CREATE INDEX takes_recipe ON takes(recipe_id) WHERE recipe_id IS NOT NULL;
CREATE INDEX takes_work_item ON takes(work_item_id) WHERE work_item_id IS NOT NULL;
CREATE INDEX takes_parent ON takes(parent_take_id) WHERE parent_take_id IS NOT NULL;
CREATE INDEX takes_mirror_todo ON takes(mirror_state) WHERE mirror_state IN ('pending','missing','failed');
CREATE INDEX takes_file_problem ON takes(file_state) WHERE file_state <> 'present';
CREATE TRIGGER takes_provenance_immutable BEFORE UPDATE OF
  segment_id, text_rev, attempt, retry_step, source, recipe_id, parent_take_id, source_asset_id,
  source_start_s, source_end_s, seed, engine_text, spoken_text, spoken_sha256, passes_json, generative,
  paid, cost_usd_micro, billed_chars, provider_request_ids_json, requested_at, work_item_id, req_id,
  path, audio_sha256, bytes, sample_rate, channels, bit_depth, frames, duration_s, peak_dbfs, rms_dbfs,
  qc_json, peaks, gen_s, rtf, vram_peak_mb, rss_mb, adopted, created_at
ON takes BEGIN
  SELECT RAISE(ABORT, 'take provenance is immutable');
END;
CREATE TRIGGER takes_no_delete BEFORE DELETE ON takes BEGIN
  SELECT RAISE(ABORT, 'take rows are never deleted');
END;
CREATE TRIGGER segments_circle_check BEFORE UPDATE OF circled_take_id ON segments
WHEN NEW.circled_take_id IS NOT NULL BEGIN
  SELECT RAISE(ABORT, 'the circled take belongs to another segment')
   WHERE (SELECT segment_id FROM takes WHERE id = NEW.circled_take_id) IS NOT NEW.id;
  SELECT RAISE(ABORT, 'a purged take cannot be circled')
   WHERE (SELECT file_state FROM takes WHERE id = NEW.circled_take_id) IN ('purging','purged');
END;

CREATE TABLE nq_checks (
  id                  TEXT PRIMARY KEY CHECK (id GLOB 'n_*' AND length(id) = 18),
  kind                TEXT NOT NULL CHECK (kind IN ('take','proof')),
  take_id             TEXT REFERENCES takes(id),
  render_id           TEXT REFERENCES renders(id),
  judge_id            TEXT NOT NULL REFERENCES judges(id),
  role                TEXT NOT NULL DEFAULT 'primary' CHECK (role IN ('primary','second_opinion')),
  profile             TEXT NOT NULL DEFAULT 'tts' CHECK (profile IN ('tts','human')),
  thresholds_version  INTEGER,
  state               TEXT NOT NULL CHECK (state IN ('pass','listen','retry','fail','not_run')),
  score               REAL CHECK (score IS NULL OR (score >= 0 AND score <= 10)),
  reasons_json        TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(reasons_json)),
  components_json     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(components_json)),
  expected_sha256     TEXT NOT NULL CHECK (length(expected_sha256) = 64),
  heard_text          TEXT,
  words_path          TEXT,              -- work:nq/... word rows and transcript (§13.2)
  work_item_id        TEXT REFERENCES work_items(id),
  started_at          TEXT,
  finished_at         TEXT NOT NULL,
  CHECK ((kind = 'take' AND take_id IS NOT NULL AND render_id IS NULL AND state IN ('pass','listen','retry','not_run'))
      OR (kind = 'proof' AND render_id IS NOT NULL AND take_id IS NULL AND state IN ('pass','fail','not_run'))),
  CHECK (state <> 'not_run' OR json_array_length(reasons_json) >= 1)
) STRICT;
CREATE INDEX nq_checks_take ON nq_checks(take_id, finished_at) WHERE take_id IS NOT NULL;
CREATE INDEX nq_checks_render ON nq_checks(render_id, finished_at) WHERE render_id IS NOT NULL;
CREATE TRIGGER nq_checks_no_update BEFORE UPDATE ON nq_checks BEGIN
  SELECT RAISE(ABORT, 'NQ checks are immutable');
END;
CREATE TRIGGER nq_checks_no_delete BEFORE DELETE ON nq_checks BEGIN
  SELECT RAISE(ABORT, 'NQ checks are never deleted');
END;
```

- **Recipes are stored once** (PLAN §5.2 item 1): every setting that shaped a render, shared by many takes, under a derived id (§12.5.2).
- **A take is never written without its provenance** (PLAN §2 rule 6). `source` says what voiced it: `render` (an engine, through its recipe), `recording` (your microphone; M3), `import` (an uploaded file used as a take) or `derived` (a pass applied to another take, such as clean-up or bandwidth extension, which keeps its parent). `passes_json` lists every processing pass with its generative flag, and `generative` is set when any of them is generative (§13.3.3).
- **Attempts.** `attempt` counts from 1 per segment and text revision, and a partial unique index allows one rendered take per attempt. With the matching index on `work_items`, "no duplicate take" is a database guarantee (PLAN §15, M0 fault tests). An infrastructure retry dispatches the same attempt again with the same seed (§10); a content retry is a new attempt.
- **Cloud provenance** (PLAN §7 Notes): the recipe holds the provider's model id and voice id, and the take holds the request's time and the provider's request ids.
- **NQ.** `nq_state` and `nq_score` copy the check that decides the take's verdict (`nq_check_id`), so lists need no join, and a take with no check reads `not_run` (§1.5.4). Every check is kept unchanged with its judge, profile and thresholds version, and verdicts of different judges are never compared (PLAN §10). A check of `kind` `proof` is a master's chapter proof (PLAN §9.8), whose states are `pass`, `fail` and `not_run`. A `not_run` check must give a reason.
- **Circling** (§1.1.5) sets `segments.circled_take_id`, who circled it (`nq` for best-take selection, or `owner`) and why (PLAN §10 item 3). The trigger refuses another segment's take and a purged one.

#### 12.4.6 Queue, incidents and measurements

```sql
CREATE TABLE work_items (
  id                   TEXT PRIMARY KEY CHECK (id GLOB 'w_*' AND length(id) = 18),
  kind                 TEXT NOT NULL CHECK (kind IN ('generate','check','proof','master','encode','mirror','prepare_voice','canary','score','listening_copy','enhance','align')),
  lane                 TEXT NOT NULL CHECK (lane IN ('gpu','cloud','cpu','io')),
  status               TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','waiting','dispatched','done','failed','cancelled','quarantined','check_before_resend')),
  origin               TEXT NOT NULL CHECK (origin IN ('booth','project','lab','system','client')),
  reason               TEXT NOT NULL,      -- why it exists (open list, §12.6.2)
  priority             INTEGER NOT NULL DEFAULT 0,   -- higher first; §10 sets the bands
  seq                  INTEGER NOT NULL,             -- enqueue order; reading order within a bulk enqueue
  project_id           TEXT REFERENCES projects(id),
  chapter_id           TEXT REFERENCES chapters(id),
  segment_id           TEXT REFERENCES segments(id),
  take_id              TEXT REFERENCES takes(id),
  render_id            TEXT REFERENCES renders(id),
  voice_id             TEXT REFERENCES voices(id),
  lab_run_id           TEXT REFERENCES lab_runs(id),
  engine_key           TEXT,
  model_key            TEXT,
  host_key             TEXT,
  text_rev             INTEGER,
  attempt              INTEGER CHECK (attempt IS NULL OR attempt >= 1),
  retry_step           INTEGER CHECK (retry_step IS NULL OR retry_step IN (1,2,3)),
  seed                 INTEGER,
  params_json          TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(params_json)),
  paid                 INTEGER NOT NULL DEFAULT 0 CHECK (paid IN (0,1)),
  est_cost_usd_micro   INTEGER CHECK (est_cost_usd_micro IS NULL OR est_cost_usd_micro >= 0),
  dispatch_n           INTEGER NOT NULL DEFAULT 0 CHECK (dispatch_n >= 0),   -- req_id = '<id>:<dispatch_n>' (§1.2.3)
  infra_attempts       INTEGER NOT NULL DEFAULT 0 CHECK (infra_attempts >= 0),
  not_before_at        TEXT,
  wait_reason          TEXT,
  cancel_requested_at  TEXT,
  error_code           TEXT,
  error_message        TEXT,
  incident_ids_json    TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(incident_ids_json)),
  result_json          TEXT CHECK (result_json IS NULL OR json_valid(result_json)),
  parent_item_id       TEXT REFERENCES work_items(id),
  created_at           TEXT NOT NULL,
  updated_at           TEXT NOT NULL,
  started_at           TEXT,
  finished_at          TEXT,
  CHECK (kind <> 'generate' OR (segment_id IS NOT NULL AND text_rev IS NOT NULL AND attempt IS NOT NULL AND engine_key IS NOT NULL)),
  CHECK (kind <> 'check' OR take_id IS NOT NULL),
  CHECK (kind NOT IN ('proof','master') OR chapter_id IS NOT NULL),
  CHECK ((status IN ('done','failed','cancelled','quarantined')) = (finished_at IS NOT NULL)),
  CHECK (status NOT IN ('failed','quarantined') OR (error_code IS NOT NULL AND error_message IS NOT NULL)),
  CHECK (status <> 'check_before_resend' OR paid = 1),
  CHECK (status <> 'dispatched' OR dispatch_n >= 1)
) STRICT;
CREATE INDEX work_runnable ON work_items(lane, status, priority DESC, seq) WHERE status IN ('queued','waiting');
CREATE INDEX work_active ON work_items(status) WHERE status IN ('dispatched','check_before_resend');
CREATE INDEX work_segment ON work_items(segment_id, kind, status) WHERE segment_id IS NOT NULL;
CREATE INDEX work_chapter ON work_items(chapter_id, status) WHERE chapter_id IS NOT NULL;
CREATE UNIQUE INDEX work_one_generate_per_attempt ON work_items(segment_id, text_rev, attempt)
  WHERE kind = 'generate' AND status <> 'cancelled';
CREATE TRIGGER work_items_no_delete BEFORE DELETE ON work_items BEGIN
  SELECT RAISE(ABORT, 'work items are never deleted');
END;

CREATE TABLE incidents (
  id                     TEXT PRIMARY KEY CHECK (id GLOB 'i_*' AND length(id) = 18),
  kind                   TEXT NOT NULL,      -- §10's list
  state                  TEXT NOT NULL,      -- §10's list
  summary                TEXT NOT NULL,
  opened_at              TEXT NOT NULL,
  closed_at              TEXT,
  host_key               TEXT,
  engine_key             TEXT,
  model_key              TEXT,
  work_items_json        TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(work_items_json)),
  quarantined_json       TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(quarantined_json)),
  lease_json             TEXT CHECK (lease_json IS NULL OR json_valid(lease_json)),
  memory_pressure        INTEGER NOT NULL DEFAULT 0 CHECK (memory_pressure IN (0,1)),
  vram_used_mb           INTEGER,
  vram_total_mb          INTEGER,
  proceed_unproven_json  TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(proceed_unproven_json)),
  breaker                TEXT,
  canary_state           TEXT NOT NULL DEFAULT 'not_run' CHECK (canary_state IN ('pass','fail','not_run')),
  kernel_log             TEXT NOT NULL CHECK (kernel_log IN ('captured','unavailable','fake')),
  versions_json          TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(versions_json)),
  fake                   INTEGER NOT NULL DEFAULT 0 CHECK (fake IN (0,1)),
  notes                  TEXT NOT NULL DEFAULT ''
) STRICT;
CREATE INDEX incidents_opened ON incidents(opened_at);
CREATE INDEX incidents_engine ON incidents(engine_key, opened_at) WHERE engine_key IS NOT NULL;

CREATE TABLE perf_stats (
  engine_key   TEXT NOT NULL,
  model_key    TEXT NOT NULL DEFAULT '',
  voice_id     TEXT NOT NULL DEFAULT '',
  metric       TEXT NOT NULL,
  ema          REAL,
  median       REAL,
  samples      INTEGER NOT NULL DEFAULT 0 CHECK (samples >= 0),
  window_json  TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(window_json) AND json_array_length(window_json) <= 64),
  updated_at   TEXT NOT NULL,
  PRIMARY KEY (engine_key, model_key, voice_id, metric)
) STRICT;
```

- **Work items** are the persistent, resumable queue (PLAN §9.5): one row per unit of queued work, kept for good. §12.6.2 gives their states; §10 orders dispatch and owns the infrastructure-retry limit and quarantine.
- **Incidents.** One row per device incident (PLAN §6 Rule 5). §10 defines the kinds, states, breakers and canary; the evidence is in `<app home>/logs/incidents/<incident id>/` (§1.8.2), found from the id. `proceed_unproven_json` copies the "proceed while <app> is loaded" choices in force at the time (PLAN §6 Rule 4), and `fake` marks incidents that fake workers raised (§9).
- **Measurements** (`perf_stats`) re-key LyreBird's per-model `perf` (`db.py:1425-1489`) by engine, model, voice and metric; `''` in a key column means "any". v1's metrics:

| Metric | Unit | Keyed by | Updated from | Used by |
|---|---|---|---|---|
| `sec_per_char` | s per character | engine, model, voice | each finished generate: `gen_s` ÷ characters | ETAs (PLAN §9.5) |
| `rtf` | ratio | engine, model, voice | each finished generate: `gen_s` ÷ duration | the "possible VRAM spill" flag at about twice the median (§10) |
| `load_s` | s | engine, model | each load | announced waits (PLAN §4.3) |
| `vram_peak_mb` | MiB | engine, model | each load or generate whose figure is attributable (LyreBird `scheduler.py:727-730`) | admission (§10) |
| `rss_load_peak_mb` | MiB | engine | the host's `VmHWM` after a load | RAM admission (§10) |
| `rss_steady_mb` | MiB | engine | the host's RSS while loaded and idle | RAM admission (§10) |
| `bytes_per_s` | bytes per second of audio | engine, model | each take | disk estimates (§13.10) |

  `ema` uses LyreBird's weight of 0.3 (`db.py:68`). `vram_peak_mb` and `rss_load_peak_mb` rise at once to a higher reading and decay slowly through the EMA (`db.py:1464-1465`). `median` is the median of `window_json`, the newest 64 readings. §10 may add metrics (§12.3 rule 8).

#### 12.4.7 Renders, Review and exports

```sql
CREATE TABLE renders (
  id               TEXT PRIMARY KEY CHECK (id GLOB 'r_*' AND length(id) = 18),
  project_id       TEXT NOT NULL REFERENCES projects(id),
  chapter_id       TEXT NOT NULL REFERENCES chapters(id),
  kind             TEXT NOT NULL DEFAULT 'chapter_master' CHECK (kind IN ('chapter_master','sample')),
  state            TEXT NOT NULL CHECK (state IN ('building','current','superseded','frozen','retired','failed')),
  path             TEXT UNIQUE,
  audio_sha256     TEXT CHECK (audio_sha256 IS NULL OR length(audio_sha256) = 64),
  bytes            INTEGER,
  sample_rate      INTEGER NOT NULL DEFAULT 44100,
  bit_depth        INTEGER NOT NULL DEFAULT 24 CHECK (bit_depth IN (16,24)),
  channels         INTEGER NOT NULL DEFAULT 1 CHECK (channels IN (1,2)),
  duration_s       REAL,
  chain_json       TEXT NOT NULL CHECK (json_valid(chain_json)),           -- §13.3.4
  targets_json     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(targets_json)),   -- measured targets, each with a state
  timeline_json    TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(timeline_json)),  -- §13.3.4
  manifest_sha256  TEXT,
  frozen_from_id   TEXT REFERENCES renders(id),
  work_item_id     TEXT REFERENCES work_items(id),
  error_message    TEXT,
  file_state       TEXT NOT NULL DEFAULT 'present' CHECK (file_state IN ('present','missing','corrupt','deleted')),
  created_at       TEXT NOT NULL,
  frozen_at        TEXT,
  superseded_at    TEXT,
  CHECK (state IN ('building','failed') OR (path IS NOT NULL AND audio_sha256 IS NOT NULL AND duration_s IS NOT NULL AND manifest_sha256 IS NOT NULL)),
  CHECK ((state IN ('frozen','retired')) = (frozen_at IS NOT NULL)),
  CHECK (state <> 'failed' OR error_message IS NOT NULL),
  CHECK (file_state <> 'deleted' OR state IN ('superseded','failed'))
) STRICT;
CREATE INDEX renders_chapter ON renders(chapter_id, state);
CREATE UNIQUE INDEX renders_one_current ON renders(chapter_id, kind) WHERE state = 'current';
CREATE UNIQUE INDEX renders_one_frozen ON renders(chapter_id, kind) WHERE state = 'frozen';
CREATE TRIGGER renders_sealed BEFORE UPDATE OF
  project_id, chapter_id, kind, path, audio_sha256, bytes, sample_rate, bit_depth, channels,
  duration_s, chain_json, timeline_json, manifest_sha256, frozen_from_id
ON renders WHEN OLD.state <> 'building' BEGIN
  SELECT RAISE(ABORT, 'a finished render never changes');
END;

CREATE TABLE render_segments (
  render_id      TEXT NOT NULL REFERENCES renders(id),
  position       INTEGER NOT NULL CHECK (position >= 1),
  segment_id     TEXT NOT NULL REFERENCES segments(id),
  take_id        TEXT NOT NULL REFERENCES takes(id),
  text_rev       INTEGER NOT NULL CHECK (text_rev >= 1),
  start_s        REAL NOT NULL CHECK (start_s >= 0),
  end_s          REAL NOT NULL,
  gain_db        REAL NOT NULL DEFAULT 0,
  pause_after_s  REAL NOT NULL DEFAULT 0 CHECK (pause_after_s >= 0),
  clip_json      TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(clip_json)),   -- trims, excisions, fades applied to the take
  PRIMARY KEY (render_id, position),
  CHECK (end_s > start_s)
) STRICT;
CREATE INDEX render_segments_take ON render_segments(take_id);
CREATE INDEX render_segments_segment ON render_segments(segment_id);
CREATE TRIGGER render_segments_no_update BEFORE UPDATE ON render_segments BEGIN
  SELECT RAISE(ABORT, 'render manifests are append-only');
END;
CREATE TRIGGER render_segments_no_delete BEFORE DELETE ON render_segments BEGIN
  SELECT RAISE(ABORT, 'render manifests are append-only');
END;

CREATE TABLE flags (
  id            TEXT PRIMARY KEY CHECK (id GLOB 'f_*' AND length(id) = 18),
  chapter_id    TEXT NOT NULL REFERENCES chapters(id),
  segment_id    TEXT REFERENCES segments(id),
  take_id       TEXT REFERENCES takes(id),
  render_id     TEXT REFERENCES renders(id),
  at_s          REAL CHECK (at_s IS NULL OR at_s >= 0),
  source        TEXT NOT NULL CHECK (source IN ('nq','proof','owner','storage','system')),
  category      TEXT NOT NULL,
  nq_check_id   TEXT REFERENCES nq_checks(id),
  message       TEXT NOT NULL,
  state         TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open','accepted','fixed','closed','withdrawn')),
  reason_code   TEXT,
  note          TEXT NOT NULL DEFAULT '',
  created_at    TEXT NOT NULL,
  updated_at    TEXT NOT NULL,
  resolved_at   TEXT,
  CHECK (state <> 'accepted' OR reason_code IS NOT NULL),
  CHECK ((state IN ('accepted','closed','withdrawn')) = (resolved_at IS NOT NULL)),
  CHECK (at_s IS NULL OR render_id IS NOT NULL)
) STRICT;
CREATE INDEX flags_chapter ON flags(chapter_id, state);
CREATE INDEX flags_segment ON flags(segment_id, state) WHERE segment_id IS NOT NULL;

CREATE TABLE plays (
  id          INTEGER PRIMARY KEY,
  chapter_id  TEXT NOT NULL REFERENCES chapters(id),
  render_id   TEXT NOT NULL REFERENCES renders(id),
  start_s     REAL NOT NULL CHECK (start_s >= 0),
  end_s       REAL NOT NULL,
  rate        REAL NOT NULL DEFAULT 1.0 CHECK (rate > 0 AND rate <= 4),
  started_at  TEXT NOT NULL,
  ended_at    TEXT NOT NULL,
  CHECK (end_s > start_s)
) STRICT;
CREATE INDEX plays_chapter ON plays(chapter_id, started_at);

CREATE TABLE approvals (
  id          INTEGER PRIMARY KEY,
  chapter_id  TEXT NOT NULL REFERENCES chapters(id),
  render_id   TEXT NOT NULL REFERENCES renders(id),
  action      TEXT NOT NULL CHECK (action IN ('approve','approve_waived','reopen')),
  heard_frac  REAL CHECK (heard_frac IS NULL OR (heard_frac >= 0 AND heard_frac <= 1)),
  note        TEXT NOT NULL DEFAULT '',
  created_at  TEXT NOT NULL
) STRICT;
CREATE INDEX approvals_chapter ON approvals(chapter_id, created_at);
CREATE TRIGGER plays_no_update BEFORE UPDATE ON plays BEGIN
  SELECT RAISE(ABORT, 'the listen log is append-only');
END;
CREATE TRIGGER approvals_no_update BEFORE UPDATE ON approvals BEGIN
  SELECT RAISE(ABORT, 'approvals are append-only');
END;

CREATE TABLE exports (
  id              TEXT PRIMARY KEY CHECK (id GLOB 'x_*' AND length(id) = 18),
  render_id       TEXT REFERENCES renders(id),
  take_id         TEXT REFERENCES takes(id),
  profile_key     TEXT NOT NULL,
  format          TEXT NOT NULL,
  path            TEXT NOT NULL UNIQUE,
  sha256          TEXT NOT NULL CHECK (length(sha256) = 64),
  bytes           INTEGER NOT NULL CHECK (bytes > 0),
  duration_s      REAL,
  master_start_s  REAL,              -- the span of the master this file holds (PLAN §9.9 offset map)
  master_end_s    REAL,
  spec_json       TEXT NOT NULL CHECK (json_valid(spec_json)),
  qa_state        TEXT NOT NULL DEFAULT 'not_run' CHECK (qa_state IN ('pass','fail','not_run')),
  qa_json         TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(qa_json)),
  file_state      TEXT NOT NULL DEFAULT 'present' CHECK (file_state IN ('present','missing','corrupt')),
  created_at      TEXT NOT NULL,
  CHECK ((render_id IS NULL) <> (take_id IS NULL)),
  CHECK ((master_start_s IS NULL) = (master_end_s IS NULL))
) STRICT;
CREATE INDEX exports_render ON exports(render_id) WHERE render_id IS NOT NULL;
```

- **Renders** are chapter masters with their manifests (PLAN §5.2 item 5, §9.8). `render_segments` maps each segment to the take and text revision used and to its place in the master, and `timeline_json` covers every second of the master (§13.3.4). The trigger seals a render once it leaves `building`; §12.6.4 gives the states. A render is stale when a row of its manifest no longer matches its segment's circled take or `text_rev`; staleness is computed, never stored (reuse note §3.5).
- **Flags** are Review's list (PLAN §9.7): from NQ, from chapter-proof differences, from the X key, and from storage (a circled take whose audio is missing, §13.7). A flag is unresolved while `open` or `fixed`: a fix stays open until you've heard it in context (PLAN §9.7). Accepting a flag needs a reason (PLAN §4.3).
- **The listen log** (`plays`) records the ranges you actually heard and how fast, for the proof-listening gate (PLAN §9.7, §19.19). `approvals` records each approval, each waiver printed as "not proof-listened", and each reopening.
- **Exports** are encoded files: chapter deliverables from a master (M1b's chapter files; M2's delivery profiles add `delivery_id`) and Booth exports from a take. Each keeps the span of the master it holds, so a store's "file N at mm:ss" maps back to its line (PLAN §9.9).

#### 12.4.8 Lab

```sql
CREATE TABLE lab_systems (
  id           TEXT PRIMARY KEY CHECK (id GLOB 'y_*' AND length(id) = 18),
  system_json  TEXT NOT NULL CHECK (json_valid(system_json)),   -- canonical JSON (§12.5.4)
  engine_key   TEXT NOT NULL,
  model_key    TEXT,
  created_at   TEXT NOT NULL
) STRICT;
CREATE TRIGGER lab_systems_no_update BEFORE UPDATE ON lab_systems BEGIN
  SELECT RAISE(ABORT, 'Lab systems are immutable');
END;

CREATE TABLE lab_runs (
  id               TEXT PRIMARY KEY CHECK (id GLOB 'u_*' AND length(id) = 18),
  kind             TEXT NOT NULL CHECK (kind IN ('shootout','screen','benchmark','pilot','canary','probe','rescore')),
  project_id       TEXT REFERENCES projects(id),
  state            TEXT NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','frozen','generating','scoring','listening','reported','cancelled','failed')),
  title            TEXT NOT NULL DEFAULT '',
  folder           TEXT NOT NULL UNIQUE,
  manifest_json    TEXT NOT NULL CHECK (json_valid(manifest_json)),
  manifest_sha256  TEXT,
  frozen_at        TEXT,
  uses_holdout     INTEGER NOT NULL DEFAULT 0 CHECK (uses_holdout IN (0,1)),
  estimate_json    TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(estimate_json)),
  report_path      TEXT,
  created_at       TEXT NOT NULL,
  finished_at      TEXT,
  CHECK (state IN ('draft','cancelled') OR (frozen_at IS NOT NULL AND manifest_sha256 IS NOT NULL)),
  CHECK (state <> 'reported' OR report_path IS NOT NULL)
) STRICT;
CREATE TRIGGER lab_runs_manifest_frozen BEFORE UPDATE OF manifest_json, manifest_sha256, frozen_at ON lab_runs
WHEN OLD.frozen_at IS NOT NULL BEGIN
  SELECT RAISE(ABORT, 'a frozen Lab manifest never changes');
END;

CREATE TABLE lab_entries (
  id           INTEGER PRIMARY KEY,
  run_id       TEXT NOT NULL REFERENCES lab_runs(id),
  system_id    TEXT REFERENCES lab_systems(id),
  voice_id     TEXT REFERENCES voices(id),
  item_key     TEXT,              -- '<suite>/<item>@<revision>' (§1.2.2)
  condition    TEXT CHECK (condition IN ('controlled','production','as_written','long_context')),
  seed         INTEGER,
  segment_id   TEXT REFERENCES segments(id),
  chapter_id   TEXT REFERENCES chapters(id),
  take_id      TEXT REFERENCES takes(id),
  listen_pick  INTEGER NOT NULL DEFAULT 0 CHECK (listen_pick IN (0,1)),
  state        TEXT NOT NULL DEFAULT 'planned' CHECK (state IN ('planned','rendered','failed','skipped')),
  created_at   TEXT NOT NULL,
  CHECK (segment_id IS NOT NULL OR chapter_id IS NOT NULL)
) STRICT;
CREATE INDEX lab_entries_run ON lab_entries(run_id);
CREATE INDEX lab_entries_take ON lab_entries(take_id) WHERE take_id IS NOT NULL;
CREATE INDEX lab_entries_chapter ON lab_entries(chapter_id) WHERE chapter_id IS NOT NULL;

CREATE TABLE lab_scorers (
  scorer_sha256  TEXT PRIMARY KEY CHECK (length(scorer_sha256) = 64),
  scorer_json    TEXT NOT NULL CHECK (json_valid(scorer_json)),
  lab_only       INTEGER NOT NULL CHECK (lab_only IN (0,1)),
  created_at     TEXT NOT NULL
) STRICT;

CREATE TABLE lab_scores (
  id             INTEGER PRIMARY KEY,
  take_id        TEXT NOT NULL REFERENCES takes(id),
  run_id         TEXT REFERENCES lab_runs(id),
  metric         TEXT NOT NULL,
  value          REAL,
  state          TEXT NOT NULL CHECK (state IN ('measured','pass','fail','not_run','not_measurable')),
  reason         TEXT,
  scorer_sha256  TEXT NOT NULL REFERENCES lab_scorers(scorer_sha256),
  created_at     TEXT NOT NULL,
  CHECK ((value IS NULL) = (state IN ('not_run','not_measurable'))),
  CHECK (state NOT IN ('not_run','not_measurable') OR reason IS NOT NULL)
) STRICT;
CREATE INDEX lab_scores_take ON lab_scores(take_id, metric);

CREATE TABLE listening_copies (
  id          TEXT PRIMARY KEY CHECK (id GLOB 'o_*' AND length(id) = 18),
  run_id      TEXT NOT NULL REFERENCES lab_runs(id),
  take_id     TEXT NOT NULL REFERENCES takes(id),
  mode        TEXT NOT NULL CHECK (mode IN ('matched','as_delivered')),
  path        TEXT UNIQUE,
  sha256      TEXT CHECK (sha256 IS NULL OR length(sha256) = 64),
  spec_json   TEXT NOT NULL CHECK (json_valid(spec_json)),
  file_state  TEXT NOT NULL DEFAULT 'present' CHECK (file_state IN ('present','missing','deleted')),
  created_at  TEXT NOT NULL
) STRICT;
CREATE INDEX listening_copies_take ON listening_copies(take_id);

CREATE TABLE lab_trials (
  id           INTEGER PRIMARY KEY,
  run_id       TEXT NOT NULL REFERENCES lab_runs(id),
  session_no   INTEGER NOT NULL CHECK (session_no >= 1),
  position     INTEGER NOT NULL CHECK (position >= 1),
  protocol     TEXT NOT NULL CHECK (protocol IN ('cmos','abx','mushra','mos','pronunciation')),
  mode         TEXT NOT NULL CHECK (mode IN ('matched','as_delivered')),
  copies_json  TEXT NOT NULL CHECK (json_valid(copies_json)),   -- listening copies in on-screen order
  takes_json   TEXT NOT NULL CHECK (json_valid(takes_json)),    -- the takes behind them, same order; never sent to the browser
  answer_json  TEXT CHECK (answer_json IS NULL OR json_valid(answer_json)),
  replays      INTEGER NOT NULL DEFAULT 0 CHECK (replays >= 0),
  repeat_of    INTEGER REFERENCES lab_trials(id),
  null_pair    INTEGER NOT NULL DEFAULT 0 CHECK (null_pair IN (0,1)),
  anchor       TEXT,
  excluded     TEXT,
  shown_at     TEXT,
  answered_at  TEXT,
  UNIQUE (run_id, session_no, position),
  CHECK ((answer_json IS NULL) = (answered_at IS NULL))
) STRICT;
```

- These are PLAN §13.7's records: the system (`lab_systems`, §12.5.4); the inputs (each entry's item key and its segment's text revision, whose spoken text, normaliser, splitter and lexicon versions are in `segment_texts`, with the reference hash in the take's recipe; edit:B6#4); the scorer stack with every metric (`lab_scorers`, `lab_scores`); every listening trial (`lab_trials`); and the blind copies (`listening_copies`).
- **Lab runs use the production pipeline.** A shoot-out, screen, benchmark, canary, probe or re-score run gets a project of kind `lab` whose suite items are segments, so generating, checking and storing are the same code (reuse note §3.5). A pilot runs whole chapters of a real project, and its entries name those chapters (`chapter_id`).
- **The manifest** is frozen before generation and never changes after (PLAN §13.7). `uses_holdout` logs each use of the holdout (PLAN §13.7).
- **Trials** keep the copies in on-screen order with the takes behind them, which records sides and order. `answer_json` holds the CMOS score, forced choice, tags, ratings or ABX answer; `repeat_of` marks a swapped repeat and `null_pair` a pair of one model on two seeds (PLAN §13.3).
- **Scorers.** `lab_scorers` is keyed by the SHA-256 of the scorer stack's canonical JSON (model, weights hash, library versions; edit:B6#4), which needs no id prefix (§1.2.2). `lab_only` marks the non-commercial scorers (PLAN §13.2).

### 12.5 Records with structure

#### 12.5.1 The Booth and Lab projects

- **The Booth is a project.** *Decided here:* exactly one project of kind `booth` (title "Booth", folder `Projects/booth_<id6>`) with one chapter of kind `booth`, and each line performed in the Booth is a segment there, with no block and no role. Every take then has a segment, and Booth takes go through the same work items, NQ and storage as a book's. The engine creates the project and chapter in one transaction at the end of the open sequence (§12.2 step 9) if they don't exist; partial unique indexes allow one of each.
- **Voice previews** (the preview line on each voice card, PLAN §4.2) are Booth takes, referenced by `voices.preview_take_id`.
- **Lab runs** (M4) each create a project of kind `lab`, whose folder is the run's library folder (§13.2.3), with one chapter of kind `lab` and one segment per suite item and condition.

#### 12.5.2 The recipe

A recipe is a JSON object in canonical form (§1.4.3). Its id is `q_` plus the first 16 hex digits of the SHA-256 of that form; `recipe_json` stores it, and the table's other columns copy fields from it for queries.

| Field | Type | Holds | Comes from (what actually ran) |
|---|---|---|---|
| `schema` | int | 1 | |
| `engine_key` | key | the engine (§1.1.4) | the work item |
| `model_key` | key or null | the model (§1.1.4) | the host's result (§8) |
| `model_rev` | 40 hex or null | the weights revision | the host's result; it must equal the pin in `setup/models.lock.json` (§14) |
| `weights_sha256` | hex or null | for weights with no Hugging Face revision (`models/MANIFEST.json`) | the host |
| `provider_model_id` | text or null | a cloud model as its provider names it (`eleven_v4`) | the provider's reply (M4b) |
| `host_key` | key | the host process | the work item |
| `host_version` | text | `<VoxPop version>+<host key>.<adapter version>` | the host's `ready` (§8) |
| `patch_set` | text or null | the parity engine's patch-set id | the host's `ready` (§15) |
| `env_key` | key | the environment (§1.1.4) | the host's `ready` |
| `env_lock_sha256` | hex or null | the environment's lock (§14); null for cloud engines | the host's `ready` |
| `runtime` | object or null | `python`, `torch`, `cuda`, `cudnn`, `driver` and `gpu`, each a version, a name or null | the host's `ready` and §10's start-up version record |
| `device` | `cuda`, `cpu` or `cloud` | | the host's result |
| `precision` | text | from §8's list (`fp32`, `tf32`, `bf16` and so on) | the host's result |
| `voice_id` | id or null | the voice | the work item |
| `voice_ref_sha256` | hex or null | the per-engine reference or embedding the host was given | `voice_engines.reference_sha256` as sent |
| `provider_voice_id` | text or null | a preset's name, an ElevenLabs voice id or a Google voice name | the voice's per-engine record |
| `params` | object | every `ParamSpec` parameter after defaults, direction included; never the text, the seed or a fault | the request as validated (§8) |
| `sample_rate` | int | the native output rate | the host's result |
| `fake` | bool | true when the host ran with `--fake` | the host's `ready` (§9) |

- A recipe never holds a time, a path, a request id or a secret.
- **As run, never as requested.** If the host's result disagrees with the request on `model_key`, `model_rev`, `device`, `precision` or `sample_rate`, the take writer stores no take and fails the item with `provenance_mismatch` (§13.5.1): a substitution is refused, never recorded as what was asked for (§0 rule 3).
- *Decided here:* `runtime` is part of the recipe, so a driver or torch change starts new recipes, and every take shows the software stack that made it (PLAN §6 Rule 6).

#### 12.5.3 Judges

A judge is one NQ configuration (§1.2.2). `config_json` is the canonical JSON of the fields §16 lists: at least the model key and revision, compute type, device, the CTranslate2 and cuDNN builds, and every decoding setting (beam size, the VAD and word-timestamp settings, `condition_on_previous_text`). Its id is `j_` plus the first 16 hex digits of its SHA-256. Verdicts are comparable only within one judge id (PLAN §10).

#### 12.5.4 Lab systems (M4)

A Lab system (§1.2.2) is the canonical JSON of the adapter version; the model repo and revision, or the weights' SHA-256; quantisation; precision; the inference stack and its version; the attention backend; the environment lock hash; the torch, CUDA and driver versions; the settings; and the seed schedule (edit:B6#3; PLAN §13.7). Its id is `y_` plus the first 16 hex digits of its SHA-256. A candidate is a voice on a system (`lab_entries.voice_id`; PLAN §8).

#### 12.5.5 Per-voice tweaks and calibration

- `voice_engines.tweaks_json`: per-engine settings over the engine's defaults, validated against its `ParamSpec` (§8).
- `voice_engines.nq_calibration_json`: `{"pitch_p95_hz", "cps_low", "cps_high", "samples", "judge_id", "calibrated_at", "low_conf_penalty"}`. A change to `low_conf_penalty` also records `{"previous", "evidence", "approved_at"}`, because it needs the per-engine sample behind it and your approval (PLAN §10 item 6). §16 owns the values.

### 12.6 States

The code that changes one of these states does it in the same transaction as the change that causes it (§12.7).

#### 12.6.1 Segment state

`segments.state` drives the chapter counts and the segment events (§7). It is derived, and the layer recomputes it in every transaction that changes one of its inputs. The first matching row wins:

| # | Condition | State |
|---|---|---|
| 1 | `removed_at` is set | `removed` |
| 2 | its block or its chapter isn't narrated | `skipped` |
| 3 | a generate item for the current `text_rev` is `dispatched` | `rendering` |
| 4 | a generate item for the current `text_rev` is `queued`, `waiting` or `check_before_resend` | `queued` |
| 5 | a check item for a take of the current `text_rev` is active | `checking` |
| 6 | no take of the current `text_rev` exists, and its last generate item for this revision ended `failed` or `quarantined` | `failed` |
| 7 | no take of the current `text_rev` exists | `pending` |
| 8 | the circled take is of the current `text_rev`, its NQ state is `pass`, and no flag on the segment is unresolved | `pass` |
| 9 | the circled take is of the current `text_rev` and its NQ state is `retry` (its retries are used up) | `failed` |
| 10 | anything else: a `listen` or `not_run` verdict, an unresolved flag, or takes of this revision with none circled | `listen` |

A circled take of an older revision is stale (computed), and the segment is then `pending`, `queued` or `rendering`. `not_run` never counts as a pass (§1.5.4).

#### 12.6.2 Work item status

| From | To | When |
|---|---|---|
| (new) | `queued` | created; `seq` comes from an in-memory counter that starts at `MAX(seq)` |
| `queued` | `waiting` | it can't be dispatched yet, and `wait_reason` says why (an open list: `host_switch`, `lease`, `backoff`, `backpressure`, `lane_paused`, `disk_low`, `library_unavailable` and so on) |
| `waiting` | `queued` | the reason has cleared |
| `queued` | `dispatched` | it is sent: `dispatch_n` goes up by one, `req_id` is `<id>:<dispatch_n>` (§1.2.3), and `started_at` is set on the first dispatch. This commits before the command is sent (PLAN §18: set status before queuing) |
| `dispatched` | `done` | its result has been applied (§12.7) |
| `dispatched` | `queued` | an infrastructure failure under §10's limit: `infra_attempts` goes up by one and `incident_ids_json` gains the incident |
| `dispatched` | `quarantined` | an infrastructure failure at §10's limit (PLAN §6 Rule 5), with `error_code` and a text excerpt in `error_message` |
| `dispatched` | `failed` | a final failure that isn't infrastructure (`bad_audio`, `provenance_mismatch`, `voice_unknown` and so on; §8, §13.5) |
| `queued`, `waiting` | `cancelled` | you cancelled it |
| `dispatched` | `cancelled` | cancelled mid-call through the engine's per-step hook, with no result (§10). Otherwise a cancel only sets `cancel_requested_at`: the call finishes at the segment boundary and its take is kept |
| `dispatched` | `check_before_resend` | start-up recovery found a paid item in flight (§13.5.2) |
| `check_before_resend` | `done`, `queued` or `cancelled` | the audio was recovered from the provider's history, you allowed a re-send, or you cancelled it (PLAN §9.5; M4b) |

`done`, `failed`, `cancelled` and `quarantined` are final and set `finished_at`; trying again after a final state makes a new item. A generate item carries `segment_id`, `text_rev`, `attempt` and the planned `seed`, and `reason` says why it exists (an open list: `booth`, `render_chapter`, `render_book`, `nq_retry`, `owner_retake`, `lab`, `canary` and so on).

#### 12.6.3 Take file and mirror states

§13.7 and §13.9 change these:

| Column | Moves |
|---|---|
| `file_state` | `present` → `missing` (reconcile) → `present` (restored from the mirror); `present` → `corrupt` (verify) → `present` (restored); `present`, `missing` or `corrupt` → `purging` → `purged` (§13.9) |
| `mirror_state` | `none` → `pending` → `done` or `failed`, and `failed` → `pending` on a retry; `done` → `missing` (reconcile) → `pending`; any → `none` when the take is purged |

#### 12.6.4 Render state

| From | To | When |
|---|---|---|
| (new) | `building` | mastering starts (CPU lane) |
| `building` | `current` | the master is written and its manifest stored; in the same transaction, the chapter's previous `current` master becomes `superseded` |
| `building` | `failed` | with `error_message` |
| `current` | `superseded` | a newer master became current; its file is deleted later (§13.9), and its row and manifest are kept |
| (new) | `frozen` | approval copies the current master into the library as a new render whose `frozen_from_id` names it (§13.2.3; M1c) |
| `frozen` | `retired` | a later approval froze a newer master of the chapter |

A chapter has at most one `current` and one `frozen` render of each kind (unique indexes).

#### 12.6.5 Flag state

`open` → `accepted` (with a reason), `fixed` (a fix was made and waits to be heard in context) or `withdrawn` (its segment was removed, or the take it was about was replaced by one that passed). `fixed` → `closed` once the fix has been heard in context with at least 5 s either side (PLAN §9.7; edit:B4#9), or back to `open`.

#### 12.6.6 Other states

- `voice_engines.state`: `not_prepared` → `preparing` → `ready` or `failed`; `unsupported` when the engine can't use this kind of source. `failed` and `unsupported` carry a reason.
- `lab_runs.state`: `draft` → `frozen` (the manifest and its SHA-256 are fixed) → `generating` → `scoring` → `listening` → `reported`; any state → `cancelled` or `failed`.

### 12.7 Atomic writes

Each of these is one transaction:

1. **A new text revision:** insert the `segment_texts` row (the trigger updates the segment), cancel the segment's `queued` and `waiting` generate items for older revisions, and recompute the segment's state.
2. **A dispatch** (§12.6.2), committed before the command is sent.
3. **A generate result,** which is the take writer's last step (§13.5.1) and a compare-and-set:

   ```sql
   BEGIN IMMEDIATE;
   UPDATE work_items SET status = 'done', finished_at = :now, updated_at = :now, result_json = :result
    WHERE id = :item AND status = 'dispatched' AND dispatch_n = :n;   -- must change exactly 1 row
   INSERT INTO recipes (...) VALUES (...) ON CONFLICT (id) DO NOTHING; -- then compare recipe_json (§12.3 rule 2)
   INSERT INTO takes (...) VALUES (...);                              -- text_rev and attempt come from the item
   -- if the item's text_rev = segments.text_rev: queue the NQ check item; segment state -> checking
   -- otherwise the take is stale: kept, never circled, and the segment is left alone (PLAN §9.5)
   -- if the take is paid: queue its mirror item (§13.6)
   DELETE FROM file_intents WHERE kind = 'take' AND record_id = :take;
   COMMIT;
   ```

   If the UPDATE changes no row, the transaction rolls back and the result is late: §13.5.1 deletes its files and logs `late_result`. *Decided here:* the review's "compare-and-set on (attempt, text_rev)" (edit:B4#6) becomes a compare on the dispatch, which names the attempt exactly, plus a comparison of `text_rev` that decides whether the take is stale.
4. **An NQ result:** insert the `nq_checks` row; update the take's `nq_state`, `nq_score` and `nq_check_id`; circle the best take where §16's best-take rule says so (PLAN §10 item 2); open or close flags; queue a retry or a mirror item; recompute the segment's state; and delete the word-rows file's intent.
5. **A circle:** set the circle fields, recompute the segment's state and queue the mirror item (§13.6).
6. **An approval** (M1c): insert the `approvals` row; set `chapters.approved_at` and `frozen_render_id`; mark the chapter's earlier frozen master `retired`; set `approved_at` on the chapter's segments; and queue the `approval` backup (§13.8). Reopening clears the instants and inserts a `reopen` row.
7. **The purge's mark and finish** (§13.9.3), and an infrastructure requeue or quarantine (§10).

A bulk insert, such as a manuscript import's thousands of segments, is one `executemany` transaction in a thread that holds the lock (reuse note §3.5; LyreBird lesson U1).

### 12.8 Settings and properties

- **Settings** (`settings`) are the owner's preferences, handled as in LyreBird (`db.py:674-764`): `get_settings` returns `DEFAULT_SETTINGS` with the valid stored values over it, and logs and ignores a stored value that no longer validates; `update_settings` validates a whole patch and stores all of it or none, and an unknown key is `bad_request`. Each section defines its own keys with their types and ranges; §13.11 lists §12's and §13's.
- **No secrets.** No setting, property or other column ever holds an API key, token or password (§0 rule 16, §5). A T0 test asserts that no key of `DEFAULT_SETTINGS` matches `key|token|secret|password`, and that after a fake run with a fake API key set, the key's bytes appear in neither `voxpop.db`, its WAL nor a backup.
- **Properties** (`properties`) are the engine's own state:

| Key | Value |
|---|---|
| `db_uuid` | 32 hex digits from `secrets.token_hex(16)`, set when the database is created; sidecars and backups carry it (§13.3.5) |
| `created_version` | the VoxPop version that created the database |
| `last_open` | `{"version", "sqlite", "schema", "at"}` |
| `last_clean_shutdown_at` | the instant of the last clean close |
| `last_daily_backup` | the UTC day of the last `daily` backup, `YYYYMMDD` |
| `last_reconcile` | the summary of the last reconcile report (§13.7) |
| `last_purge` | `{"at", "takes", "bytes", "failures"}` |
| `restored_from` | `{"backup", "at"}`, after a restore (§13.8.3) |

### 12.9 Migrations

#### 12.9.1 The runner

- `MIGRATIONS` is an append-only tuple: `MIGRATIONS[i]` upgrades schema `i` to `i + 1`, and `SCHEMA_VERSION = len(MIGRATIONS)` (LyreBird `db.py:230-233`). Migration 1 is `sql/schema_v1.sql`; a later migration is a `.sql` file, a Python function, or both.
- Each migration runs in its own `BEGIN IMMEDIATE` transaction, which also sets `PRAGMA user_version` to its number and inserts its `migrations` row (LyreBird `db.py:634-650`). A failure rolls that migration back; earlier ones in the same run stay applied, and start-up stops (§12.2 step 7).
- A `.sql` file runs statement by statement inside that transaction, split with `sqlite3.complete_statement`. The runner never calls `executescript`, which commits first and would break the transaction.
- Before the first pending migration of an existing database, the runner makes one `premigrate` backup (§13.8); without it, nothing migrates (§12.2 step 6). A new database needs none.
- Migrations only go forward. There is no downgrade: going back means restoring the backup made before the migration. A database newer than the code is refused (§12.2 step 4).

#### 12.9.2 Frozen migrations

A migration is frozen once a milestone exit has saved a fixture database made with it (§12.10.2), and a frozen migration is never edited: a fix is a new migration. Until M0's exit, migration 1 may still change, because no real data exists yet.

#### 12.9.3 Adding

- A column: `ALTER TABLE … ADD COLUMN`, nullable or with a constant default. It may reference another table when its default is NULL. Never NOT NULL without a default.
- A table, index or trigger: CREATE it in the migration.
- A value of an open enum (§12.3 rule 8): no migration.

#### 12.9.4 Changing a CHECK, a foreign key or a column type, or removing something

SQLite can't make these changes in place, so the migration rebuilds the table, following SQLite's documented procedure:

1. The migration is marked `rebuilds = True`, and the runner sets `PRAGMA foreign_keys = OFF` before its transaction, because the pragma does nothing inside one.
2. In the transaction: create `new_<table>` with the new definition; copy the rows with `INSERT INTO new_<table> SELECT …`; `DROP TABLE <table>`; `ALTER TABLE new_<table> RENAME TO <table>`.
3. Recreate the table's indexes and triggers. For `segments`, rebuild the search index too: `INSERT INTO segments_fts(segments_fts) VALUES ('rebuild')`.
4. `PRAGMA foreign_key_check` must return no rows, or the migration fails.
5. Set `user_version` and commit; the runner sets `foreign_keys = ON` again.

#### 12.9.5 What every migration must pass

- On the fixture database of every earlier milestone (§12.10.2): it migrates to the latest schema; `integrity_check` returns `ok`; `foreign_key_check` returns nothing; the consistency checks pass (§12.10.1); and the fixture's expected rows are unchanged, unless the migration documents the change.
- An exception injected mid-migration leaves the database at the previous version with identical content (`iterdump` compared).
- The `premigrate` backup exists, opens, and is at the previous version.

#### 12.9.6 Planned migrations

Each is designed and specified with its milestone. This table only reserves their scope, so that later work only adds.

| Milestone | Adds | Holds |
|---|---|---|
| M2 | `title_records`; `narration_records`; `production_locks` and `lock_breaks`; `deliveries` (`d`) and `exports.delivery_id`; `store_wordings`; `llm_calls`, `spend_entries` and `budgets` | the title record's fields (edit:B4#0); the lock's contents and its canary takes, which the purge must spare (edit:B4#8, §13.9.2); each Claude call's requested and serving model and any fallback, and refused batch items (PLAN §14); every paid send, counted as it goes out (PLAN §9.5) |
| M3 | `recording_sessions` (`z`), `recording_setups` with their chains, `region_edits`; `takes.recording_session_id` | PLAN §11; edit:B5#14 and #15 |
| M6 | whatever casting and multi-voice need beyond `roles` | PLAN §9.3 |
| M7 | cues, mix lanes, show defaults and line lists | PLAN §12, §12.1, §19.23 |

### 12.10 Tests and milestone exit checks

#### 12.10.1 T0 tests (§9)

Every test uses a temporary database (§1.8.9).

| Area | Test |
|---|---|
| Opening | the pragmas of §12.2 are set; each refusal of §12.2 happens with its message: too old an SQLite (a patched version), WAL refused (a patched reply), a foreign `application_id`, a LyreBird-shaped database, `user_version` one above `SCHEMA_VERSION`, a damaged file; after any number of opens the Booth exists exactly once |
| Schema | migration 1's SQL equals §12.4's blocks, comments and whitespace normalised; a new database's `sqlite_master` equals the result of running `sql/schema_v1.sql` on its own |
| Rules | every id, time, stored path and JSON column of a populated fixture database passes §12.3; each trigger and CHECK of §12.4 refuses the bad write it guards against, as the 2026-12-08 run did |
| Derived ids | a recipe's, judge's or Lab system's id equals its derivation; a different definition under an existing id raises `id_collision` |
| Completion | a late result changes nothing; a result for an older `text_rev` stores a stale take and leaves the segment alone; two completions of one attempt store one take |
| States | after a scripted scenario, segment states recomputed from scratch equal the stored ones |
| Search | a segment is found after an insert and an edit, and not after its removal; accents fold; hostile input (`"`, `*`, `NEAR`, `-`) is harmless (LyreBird's `fts_query` tests) |
| Settings | an unknown key is refused; an invalid stored value falls back to its default; no secret-like key exists, and a fake key never reaches the database, its WAL or a backup |
| Measurements | the EMA, rise-at-once and median rules |
| Consistency checks | each check below catches its seeded fault |

**Consistency checks** (`dbcheck.py`) run in tests, in `tools/db_upgrade_check.py` and on demand from Settings, on the read-only connection: each segment's and block's current text equals its newest revision; each segment's state equals its recomputation; each take's NQ columns equal its deciding check; every voice has a rights row; each recipe's columns equal its JSON, and its id equals its derivation; every stored path follows §1.8.8; every time and id follows §1.3 and §1.2.1.

#### 12.10.2 Fixture databases and exit checks

- **Fixture databases.** `tools/make_fixture_db.py --milestone m<k>` drives a fake-mode engine through a scripted scenario that writes every table the milestone uses, then saves `engine/tests/fixtures/db/m<k>.db` (made with `VACUUM INTO`, at most 5 MB) and `m<k>.json` (`{"schema": 1, "user_version", "counts": {<table>: <rows>}, "rows": [a few expected rows]}`). *Decided here:* binary SQLite files, because a text dump can't restore the search index cleanly, and the files are small and frozen.
- **Every milestone's exit** (PLAN §15): save that milestone's fixture database; from M1, the upgrade passes on the previous milestone's fixture (T0) and on a copy of the latest live backup (below); a newer schema is refused (T0); `SPEC.md` and `STATUS.md` are updated.
- **The live-backup check** is a script you run: `tools/db_upgrade_check.py <backup.db>`. It copies the backup into a fresh temporary home (§1.8.9) and opens it with the new code, which makes a `premigrate` backup in the temporary library and migrates. It then runs `integrity_check`, `foreign_key_check` and the consistency checks, prints each table's row count before and after, and exits 0 only if everything passes and no table that existed before lost rows. It refuses a path inside the real app home's `db/` folder, so it never touches the live database.

### 12.11 Changes from LyreBird's database code

Checked against `c:\repos\MusicPrompter@b9f631f` on 2026-12-08, for the reuse-note errata (§20).

| LyreBird | VoxPop | Why |
|---|---|---|
| `synchronous=NORMAL` (`db.py:560-561`), which the reuse note carries over "verbatim" (D1) | `FULL` | PLAN §5.3; review R45 |
| Ids of 10 or 12 hex digits for five prefixes (`db.py:72`, `91-102`) | 16 hex digits and 24 prefixes | §1.2.1 |
| No `application_id` | `VPOP`, and other files are refused | §12.2 |
| Untyped tables, with JSON checked only in Python | STRICT tables and `json_valid` CHECKs | §12.3 |
| `VACUUM INTO` under the only connection's lock (`db.py:615-616`) | a separate read-only connection | §12.2 |
| A backup copied through a plain `dest.part` (`db.py:613`) | `<name>.<8 hex>.part`, a `quick_check` of the copy, and a sidecar | §1.8.8, §13.8 |
| Migration 1 as Python strings (`db.py:156-222`) | a `.sql` file split with `complete_statement`, a `migrations` table, and a backup before migrating | §12.9 |
| `perf` keyed by model (`db.py:194-195`, `1425-1489`) | keyed by engine, model, voice and metric, with a median window | reuse note §2.1 |
| Search over take prompts and tags (`db.py:196-214`) | search over segment text, accents folded | §12.4.3 |
| Purging deletes take rows (`db.py:1292-1325`) | rows are kept, and only files are purged | PLAN §5.3 |
| `recover_interrupted` requeues every active job (`db.py:1034-1048`) | write intents are resolved first, local items requeued, and paid items held to be checked before re-sending | PLAN §9.5; §13.5.2 |

## 13. Storage, provenance, mirrors, backups and retention

Where every file lives; how files are written so a crash never loses or duplicates one; what each audio file records about how it was made; which files are copied to Windows; how the database is backed up and restored; and what is deleted, and when. The rows and their columns are §12's. (PLAN §2 rules 5–6, §5.3)

### 13.1 What M0 builds

| Part | Built |
|---|---|
| The `work:` layout for takes and NQ word rows, and stored-path resolution (§13.2) | M0 |
| Atomic writes, write intents, the take writer and the FLAC rules (§13.4, §13.5.1) | M0 |
| Start-up recovery: intents, interrupted items, and the `.part` and `tmp/` sweeps (§13.5.2) | M0, for fault test 6 (PLAN §15) |
| `daily` and `premigrate` backups with their retention (§13.8.1, §13.8.2) | M0 |
| The disk readings, and the `stop` level for writing items (§13.10) | M0 |
| Mirroring (§13.6), the full reconcile and deep verify (§13.7), restore (§13.8.3), the retention purge (§13.9), chapter exports | M1b |
| Frozen masters, `approval` backups | M1c |
| Deliveries (§13.2.3) | M2 |
| Recordings (M3); listening copies and Lab folders (M4) | M3, M4 |

### 13.2 Where files live

#### 13.2.1 Roots

§1.8 gives the roots, their overrides and the stored-path grammar. Rows store `work:<relative path>` or `library:<relative path>` (§1.8.8). `library.py` turns a stored path into a real one through `config.Paths`, and refuses one that would leave its root. Folders are created when first needed.

#### 13.2.2 The working set (`work:`, ext4)

Thousands of small files stay off `/mnt/c` (PLAN §5.3).

```
work/
  takes/<project id>/<chapter id>/<take id>.flac           every take, FLAC at its native rate
  nq/<project id>/<chapter id>/<check id>.json             NQ word rows and transcript (§13.3.6)
  masters/<project id>/<chapter id>/<render id>.flac       working masters (M1b)
  lab/<run id>/<copy id>.flac                              listening copies (M4)
  cache/clips/…, cache/peaks/…                             derived files, deleted freely (§13.9)
  _quarantine/<YYYYMMDD-HHMMSSZ>/<original relative path>  unknown files (§13.7)
```

- Names are full record ids, so they never clash and need no placeholder.
- The working set has no sidecars: its provenance is in the database (PLAN §5.2 item 5).
- *Decided here:* the working master lives here, because it is rebuilt after every change in Review; approval copies it into the library byte for byte, with no re-encoding (§13.2.3).

#### 13.2.3 The library (`library:`, Windows)

(PLAN §3, §5.3; §1.8.6.) Every file below has a sidecar beside it, named `<file name>.json` (§13.3.5).

```
C:\Users\david\Music\VoxPop\
  Projects\<slug>_<id6>\
      takes\<take id>.flac                                 mirrored takes (§13.6; M1b)
      masters\<NNN>_<chapter slug>_<render id6>.flac       frozen masters (M1c)
      deliveries\<profile key>\<file name>                 encoded deliverables (M1b chapter files; M2)
      source\<asset id>.<ext>                              the imported manuscript file (M1b)
      cover\<asset id>.<ext>                               the cover (M2)
  Voices\<slug>_<id6>\
      clips\<asset id>.<ext>                               clips as uploaded or recorded
      references\<engine key>\<asset id>.<ext>             references and embeddings derived per engine
      consent\<asset id>.<ext>                             consent documents
  Recordings\<YYYYMMDD>_<session id6>\…                    raw recordings and room tone (M3)
  Lab\<YYYYMMDD>_<run kind>_<run id6>\                     report.json, report.html, packs\ (M4; §17 for M0's windows)
  Exports\<YYYYMMDD>\<slug>_<export id6>.<ext>             Booth and other ad hoc exports
  Backups\voxpop-<YYYYMMDD-HHMMSSZ>-<reason>.db            database backups (§13.8)
  _quarantine\<YYYYMMDD-HHMMSSZ>\…                         unknown files, with a quarantine.json and no sidecars (§13.7)
```

- **Names.** Days and stamps are UTC (§1.3); LyreBird used local time (`library.py:12-15`). `NNN` is the chapter's reading position among the narrated chapters when it was frozen, zero-padded to three digits. A deliverable's name comes from its delivery profile (M2); until M2, chapter files are `deliveries\chapter-files\<NNN>_<chapter slug>_<export id6>.<ext>`. Every name follows §1.8.8: legal on Windows, and at most 200 characters relative to the library.
- **Sidecars.** *Decided here:* every file VoxPop writes into the library has a `<file name>.json` sidecar. PLAN §5.3 gives library files a sidecar recipe, and a mirrored take's sidecar lets it be recovered even when the database is lost with the WSL disk (§13.7). Using the full file name keeps a sidecar from clashing with another file.
- **Your own files.** VoxPop never moves or deletes a library file whose name isn't one of its record names (§13.7), so files you add to a project folder are safe.
- **Not in OneDrive.** The library root must not be inside a folder OneDrive syncs (LyreBird SPEC §2); §4's library-root setting refuses one.

#### 13.2.4 Other places

- `<app home>/tmp/`: hosts' float32 WAV outputs (§8 names them). No row refers to them. Emptied at start-up and swept by maintenance (§13.9).
- `<app home>/db/`: the database, and `.backup-<8 hex>.db` while a backup runs (§13.8.2).
- `<app home>/logs/`: reconcile reports, `reconcile-<YYYYMMDD-HHMMSSZ>.json` (§13.7), and incident evidence (§10).

#### 13.2.5 At a glance

| File | Where | Sidecar | Mirrored | Deleted automatically |
|---|---|---|---|---|
| Take | `work:takes/…` | no | when circled or paid (§13.6) | by the retention purge (§13.9) |
| Mirrored take | `library:Projects/…/takes/` | yes | — | with its take |
| NQ word rows | `work:nq/…` | no | no | never (PLAN §10 item 3) |
| Working master | `work:masters/…` | no | no | 1 h after it is superseded |
| Frozen master | `library:Projects/…/masters/` | yes, with the manifest | — | never (PLAN §5.3) |
| Export | `library:Projects/…/deliveries/`, `library:Exports/` | yes | — | never |
| Asset | `library:Voices/…`, `library:Projects/…/source/` or `cover/`, `library:Recordings/` | yes | — | never |
| Listening copy (M4) | `work:lab/…` | no | no | 30 days after its run is reported |
| Lab report (M4) | `library:Lab/…` | `report.json` describes itself | — | never |
| Backup | `library:Backups/` | yes | — | by count per reason (§13.8.1) |
| Host output | `<app home>/tmp/` | no | no | at start-up, and when 24 h old |
| Cache file | `work:cache/` | no | no | least recently used first, above `cache_max_gb` |
| Quarantined file | `…/_quarantine/` | `quarantine.json` per batch | — | never |

### 13.3 Provenance

#### 13.3.1 What every audio file records

Every second of audio records who or what voiced it and every pass with its generative flag, from the first take (PLAN §2 rule 6).

| Audio | Recorded in | Holds |
|---|---|---|
| Rendered take | `takes`, `recipes` | the recipe (§12.5.2); seed; attempt and retry step; the engine text and the spoken text with its hash; text revision; passes and the generative flag; paid and cost; the provider's request ids and the request time; the work item and `req_id`; the audio's hash, format and write-time QC; the run's telemetry (`gen_s`, `rtf`, `vram_peak_mb`, `rss_mb`) |
| Recorded take (M3) | `takes` | the raw recording (an asset) and the span cut from it; the recording session; passes |
| Imported take | `takes` | the uploaded file as received (an asset); passes |
| Derived take | `takes` | its parent take and the passes applied |
| NQ verdict | `nq_checks`, the word-rows file | judge, profile, thresholds version, the expected text's hash, transcript, word rows, components and reasons |
| Master | `renders`, `render_segments` | the chain and its version; each segment's take and text revision; a timeline that covers every second; the bed's source; measured targets with their states |
| Export | `exports` | its master and span; the spec (profile, encoder version and arguments); QA results |
| Asset | `assets` | origin, original name, parent asset, passes |
| Lab result (M4) | the `lab_` tables | system, inputs, scorer stack and every trial (§12.4.8) |

#### 13.3.2 Recorded as run

Provenance comes from what ran: the host's `ready` and its result (§8), never the request alone, and a disagreement fails the item (`provenance_mismatch`, §12.5.2). A fake take is marked by its recipe's `"fake": true`, and its `qc_json` records any injected `fault` (§9).

#### 13.3.3 Passes

`passes_json` (takes and assets) lists passes in the order they ran:

```json
[{"pass": "encode_gain", "version": 1, "generative": false, "params": {"gain_db": -0.84}},
 {"pass": "bandwidth_extension", "version": 1, "generative": true,
  "model_key": "<key>", "model_rev": "<40 hex>", "params": {}}]
```

- `pass` is a snake_case key from the pass registry of the section that runs it; `version` is that implementation's version; `model_key` and `model_rev` appear for passes that use a model.
- Each registered pass declares `generative` once, from PLAN §9.10 and §11: voice conversion, re-synthesis ("rescue") and bandwidth extension are generative; denoise, EQ, de-ess, levelling, high-pass, de-clip, de-click, de-reverb and bleed removal are clean-up. A T0 test asserts that every registered pass declares it.
- A take's or asset's `generative` is set when any of its passes is generative; it feeds the narration record (M2).
- M0's only pass is `encode_gain` (§13.4.5).

#### 13.3.4 Every second of a master

- `chain_json`: `{"chain": "<key>", "version": <int>, "settings": {…}, "bed": {"source": "asset" or "synthetic", "asset_id": <id or null>, "params": {…}, "level_dbfs": <float>}}`.
- `timeline_json`: pieces in order, each `{"start_s", "end_s", "kind"}`, where `kind` is `head`, `take`, `pause` or `tail`; a `take` piece also has `position` (its `render_segments` row), and a `pause` piece its `boundary`.
- The pieces tile the master: the first starts at 0, each starts where the one before ended, and the last ends at `duration_s` to within one sample frame; every `render_segments` row has its `take` piece; and the bed runs under the whole timeline (PLAN §9.8). A T0 test checks the tiling of every master the fake slice builds.

#### 13.3.5 Sidecars

A library file's sidecar (§13.2.3) is UTF-8 JSON (§1.4.2), written once with its file under the same intent (§13.4.4) and never rewritten:

```json
{"schema": 1, "app": "VoxPop", "version": "0.1.3", "kind": "take",
 "db_uuid": "<32 hex>", "written_at": "2026-12-08T18:15:00.000Z", "record": {}}
```

| `kind` | `record` | Also |
|---|---|---|
| `take` | the take row's provenance columns (§12.4.5), without `peaks` | `recipe`: `{"id", "json"}`; `segment`: `{"id", "chapter_id", "project_id", "text_rev", "manuscript_text"}`; `voice`: `{"id", "name", "label"}` or null; `licence`: `{"class", "text", "watermark"}` from the engine's licence record (PLAN §7), or null; `nq`: the deciding verdict when it was written, `{"state", "score", "judge_id"}`, for information only |
| `master` | the render row, without its timeline | `timeline`; `segments` (its `render_segments` rows); `takes`: `{<take id>: {"recipe_id", "seed", "source", "nq_state"}}`; `recipes`: `{<recipe id>: <recipe>}`; `voices`; `licences`. M2 adds the narration record |
| `export` | the export row | `master`: `{"id", "audio_sha256"}` |
| `asset` | the asset row | `owner`: `{"voice_id"}` or `{"project_id"}` |
| `backup` | `{"schema_version", "reason", "chapter_id", "bytes", "sha256", "quick_check"}` | |

A sidecar holds no absolute path and no secret (§5). Readers apply §1.6's rule for `schema`.

#### 13.3.6 NQ word rows

`work:nq/<project id>/<chapter id>/<check id>.json`:

```json
{"schema": 1, "kind": "nq_words", "check_id": "n_…", "judge_id": "j_…",
 "take_id": "t_…", "render_id": null, "audio_sha256": "<64 hex>",
 "language": "en", "transcript": "…", "words": [], "segments": []}
```

`words` and `segments` are the rows `asr.transcribe` returned (§8), validated before they are written (PLAN §10 item 7). `nq_checks.heard_text` copies the transcript for lists.

### 13.4 Writing files

#### 13.4.1 Atomic writes

Every file is written as §1.8.8 says: to `<name>.<8 hex>.part` in its destination folder, flushed and fsynced, then renamed into place, never over an existing file (LyreBird `library._place`, `library.py:226-245`). In addition:

- **Folder fsync.** On ext4 the folder is fsynced after the rename, so the new name survives a crash too. On `/mnt/<drive>` (drvfs) a folder fsync can fail; that failure is ignored there and only there.
- **Case.** Windows names are case-insensitive, so a clash check in the library compares names that way; record names are lowercase anyway.
- **Human-named library files** (frozen masters, deliverables, exports) first claim their name with an empty placeholder opened with `O_CREAT | O_EXCL`, which is atomic on `/mnt/c` too, then rename the `.part` over their own placeholder (LyreBird `export.py:1007-1029`). Names made of record ids need no placeholder.
- **Windows locks.** A library file that another program has open may refuse a move or a delete. The operation fails with the reason, maintenance retries it, and nothing waits for it.

#### 13.4.2 File first, row second

- A row that points at a file is committed only after the file is complete, renamed, and its folder fsynced.
- A file is deleted only after the row that pointed at it no longer does (committed).

A crash therefore leaves at worst a complete file with no row, which §13.4.4 or §13.7 deals with, and never a row whose file was never written.

#### 13.4.3 Who writes

Only the engine writes into `work:` and the library; hosts write only to `tmp/` (§8). The take writer, mirroring, mastering, encoding and asset storage all use the one atomic-write function in `library.py`.

#### 13.4.4 Write intents

A write that puts files in place and then changes rows registers an intent first, so a crash at any point resolves exactly one way:

1. Write every file to its `.part`; fsync; compute each file's SHA-256 and size.
2. Insert a `file_intents` row and commit it: `kind`; `record_id`; the work item and the dispatch it answers; `files_json`, a list of `{"path", "part", "sha256", "bytes"}`; and `apply_json`, the rows to write.
3. Rename each `.part` into place, and fsync the folders.
4. In one transaction, apply the rows and delete the intent (§12.7).

Start-up recovery resolves any intent left behind (§13.5.2). `kind` is `take`, `nq_words`, `render`, `export`, `mirror`, `asset` or `listening_copy`. *Decided here:* one extra commit per write means a crash after the audio is written never loses that audio or stores it twice, a paid take included (PLAN §9.5).

#### 13.4.5 Audio formats

- **Takes** are FLAC, 24-bit, at the engine's native rate, mono (PLAN §2 rule 5, §5.3); recordings are 48 kHz, 24-bit (PLAN §11); masters are FLAC 44.1 kHz, 24-bit, mono (PLAN §9.9).
- **From a host's float32 WAV,** the take writer:
  - refuses an unreadable file, zero frames or any non-finite sample with `bad_audio`, and stores no take;
  - if the peak is above 0 dBFS, applies one constant gain that brings it to −0.1 dBFS and records an `encode_gain` pass, and never clips. *Decided here:* levels are set later by level matching (PLAN §9.8), so a gain loses nothing and a clip would;
  - quantises to 24-bit without dither. *Decided here:* the encoding stays deterministic, and 24-bit quantisation noise (about −144 dBFS) is far below any noise floor;
  - writes with `soundfile.write(…, format="FLAC", subtype="PCM_24")`, naming the format because the `.part` name has no audio extension;
  - records `frames`, `duration_s` (frames ÷ rate), `peak_dbfs` and `rms_dbfs` (§1.4.1), and in `qc_json` the DC offset, the share of 10 ms windows below −60 dBFS (`silence_frac`), the encode gain, and any `fault` (fake takes only).
- **Peaks** for the waveform: N = min(600, frames) equal bins; for each bin, its lowest and highest sample as signed bytes, `round(x × 127)` clamped to ±127; stored as a BLOB of 2N bytes, lowest then highest per bin. *Decided here:* about 1.2 KB per take, against LyreBird's 600 JSON pairs per take (`db.py:399`; reuse note §3.5).

### 13.5 The take writer and start-up recovery

#### 13.5.1 The take writer (M0)

It runs in the engine's thread pool when a host returns a `tts.generate` result, so the GPU lane has already moved on (PLAN §5.2 item 2).

| # | Step | On failure |
|---|---|---|
| 1 | The item must be `dispatched` with the result's `dispatch_n` | a late result: delete the host's output, log `late_result`, store nothing |
| 2 | Read and check the host's output (§13.4.5) | `bad_audio`: the item fails (§12.6.2), and §10 decides any retry |
| 3 | Mint the take id, and build the recipe from the item, the host's `ready` and the result (§12.5.2) | `provenance_mismatch`: the item fails |
| 4 | Encode to `work:takes/<project id>/<chapter id>/<take id>.flac.<8 hex>.part`; fsync; hash | an I/O error fails the item with `write_failed`; a full disk holds writing items back (§13.10) |
| 5 | Register the intent (§13.4.4) | |
| 6 | Rename; fsync the folder | |
| 7 | The completion transaction (§12.7 item 3) | no item row changed: roll back, delete the file and the intent, log `late_result` |
| 8 | Delete the host's output from `tmp/` | ignored; maintenance sweeps it |

An NQ result is stored the same way: the word-rows file under an `nq_words` intent, then §12.7 item 4.

#### 13.5.2 Start-up recovery (M0)

It runs after the database opens (§12.2) and before the scheduler or any host starts, in this order:

1. **Resolve intents.** For each `file_intents` row, check each file: the final file with the recorded size and SHA-256 is ready; failing that, a `.part` with them is renamed into place; failing both, the file is lost.
   - Every file ready: apply the rows (§12.7), marking a take `adopted = 'crash'`. Nothing ran in between, so the compare-and-set holds; if it doesn't, the intent counts as lost.
   - Any file lost: delete that intent's files and `.part` files, delete the intent, and requeue its item as step 2 does.
2. **Requeue interrupted items.** A `dispatched` item with no intent goes back to `queued` if it is local, with `error_message` "Interrupted by an engine restart" (LyreBird `db.py:1034-1048`); it keeps its `dispatch_n`, so its next dispatch gets a new `req_id` and a new `tmp/` name. A paid one goes to `check_before_resend` and is never re-sent automatically (PLAN §9.5). `waiting` items go back to `queued`.
3. **Finish purges** left in `purging` (§13.9.3).
4. **Sweep `.part` files:** every `*.<8 hex>.part` under `work:` and under the library's VoxPop folders, with the empty placeholder each claimed (LyreBird `lifecycle.py:391-429`, here with no age limit, because no writer is running yet).
5. **Empty `tmp/`.**
6. **Recompute** the state of every segment that steps 1 and 2 touched.
7. **Start paused** if steps 1–3 changed anything: the queue's pause reason is `restart_recovery` (PLAN §9.5), and a notice (§7) lists what was adopted, requeued, and held to be checked before re-sending.
8. **Reconcile** (M1b): `work:` now, the library in the `io` lane (§13.7).

Fault test 6 of M0 ("the engine is killed mid-write", PLAN §15) kills the engine at each step of §13.5.1 and of this list, restarts it, and checks: at most one take per attempt; no circled take lost; no `.part` file left; each item `done`, `queued` or `check_before_resend` as above; the queue paused.

### 13.6 Mirroring (M1b)

Circled, approved and paid takes are copied to `Library\Projects\<book>\takes\` in the background, so losing the WSL disk never loses them, and the GPU never waits for the copy (PLAN §5.3).

- **Which takes.** A take is mirrored when it is paid (from its creation) or circled (whenever that happens). Approval needs circled takes, so approved takes are covered. Booth takes go to the Booth's project folder.
- **When.** The transaction that makes a take eligible also queues a `mirror` item, in lane `io` below every item you're waiting on, and sets `mirror_state` to `pending` unless it is `done`. The `io` lane has its own loop, so the GPU lane never waits for it.
- **How:**
  1. Copy the work copy to `takes\<take id>.flac.<8 hex>.part`, hashing as it reads. A hash that differs from `audio_sha256` means the work copy is corrupt: its `file_state` becomes `corrupt`, the item fails with `source_corrupt`, and a notice says so.
  2. Write the sidecar's `.part` (§13.3.5).
  3. Register the intent, then rename the sidecar and then the audio.
  4. Commit `mirror_state` `done`, with `mirror_path` and `mirrored_at`.
- **A file already at the target:** one with the same SHA-256 is adopted as the mirror, with no write; a different one is moved to `library:_quarantine` (reason `mirror_conflict`) before the copy is written. Nothing is overwritten.
- **Library unavailable:** the item waits (`library_unavailable`) and is retried after 1, 5 and 30 minutes, then hourly, with one notice.
- **Lifetime.** A mirror copy stays when its take is uncircled, and goes only when the take is purged (§13.9).
- **Back the other way.** Reconcile restores a missing or corrupt work copy from a mirror copy that verifies (§13.7).

### 13.7 Reconcile (M1b)

At start-up and after a restore, VoxPop checks the database against the files: a missing file marks its take "audio missing", an approved segment is never regenerated on its own, and unknown files are quarantined, never deleted (PLAN §5.3).

**When.** At start-up after recovery (mode `startup`) and after a restore (mode `restore`): `work:` before the scheduler starts, and the library in the `io` lane. Maintenance runs only the deep verify (below).

**What it never does:** delete a file, queue a render, or touch a library file whose name isn't a record name (an id, `[a-z]_[0-9a-f]{16}`, followed by an extension).

| Finding | Action |
|---|---|
| A root is unreachable: `work:` is missing, or the library root isn't a folder | mark nothing in that root; report it unavailable; notice; library writes wait |
| At least 50 files referenced in one root, and at least 20% of them missing | mark nothing in that root; report "the library folder looks wrong" with the counts; the notice asks you to check the library setting (§4). *Decided here:* a wrong or unmounted path must not turn into thousands of "audio missing" marks |
| A take's work copy missing; its mirror copy present and verified | copy it back (under an intent); `file_state` `present`; reported as `restored_from_mirror` |
| A take's work copy missing, with no verified mirror copy | `file_state` `missing`; if the take is circled, an open flag (source `storage`, category `audio_missing`) on its chapter. No render is queued |
| A mirror copy missing (`mirror_state` `done`) | `mirror_state` `missing`, and a mirror item if the work copy is present |
| A master, export, asset or listening copy missing | its `file_state` `missing`; a missing frozen master also opens a flag on its chapter |
| A word-rows file missing | reported only; checking the take again is your call |
| A file whose size differs from its row | `file_state` `corrupt`; restored from the other copy if one verifies |
| A file in `work:` with no row and no intent | adopted if it is a take with a valid mirror sidecar (below); otherwise moved to `work:_quarantine` |
| A file with a record name in a library folder, with no row | adopted if it is a mirrored take with a valid sidecar; otherwise moved, with its sidecar, to `library:_quarantine` |
| Any other library file | left alone |
| A `.part` file older than 1 hour (any age at start-up, §13.5.2) | deleted, with its empty placeholder |

**Adopting after a restore.** A take file with no row is adopted only when its mirror sidecar has `kind` `take`, a supported `schema` and this database's `db_uuid`; its record id matches the file name; the audio's SHA-256 matches the record; the take id isn't in use; its segment exists; and the recipe id derives from the recipe in the sidecar. Then the recipe (if absent) and the take are inserted with `adopted = 'restore'`, `nq_state` `not_run` and `mirror_state` `done`; the take isn't circled; and the audio is copied into `work:` if it is missing there. Anything else is quarantined with its sidecar. *Decided here:* in v1 only takes are adopted; other unknown files keep their sidecars in quarantine for recovery by hand.

**Quarantine.** Files keep their relative path under `_quarantine/<YYYYMMDD-HHMMSSZ>/`, listed in a `quarantine.json`: `{"schema": 1, "kind": "quarantine", "at", "mode", "files": [{"from", "to", "bytes", "why"}]}`. VoxPop never deletes quarantined files itself. Settings shows their size, and offers "Delete quarantined files", which asks you first (M1b).

**Report.** `<app home>/logs/reconcile-<YYYYMMDD-HHMMSSZ>.json`: `{"schema": 1, "kind": "reconcile", "mode", "started_at", "finished_at", "roots": {"work": {"state"}, "library": {"state"}}, "counts": {…}, "items": [the first 200 findings]}`. Its counts go into `properties.last_reconcile`, and a notice is raised when anything was found.

**Deep verify.** Each maintenance run hashes up to 2 GiB of files, those verified longest ago first: takes' work and mirror copies, masters, exports and assets. A match sets `verified_at`. A mismatch sets `file_state` `corrupt` and restores from the other copy if it verifies; otherwise it raises a notice and, for a circled take or a frozen master, a flag.

### 13.8 Backups and restore

#### 13.8.1 When, and how many are kept

The database is backed up daily (14 kept), when a chapter is approved, and before each migration (PLAN §5.3).

| Reason | Made | Kept |
|---|---|---|
| `daily` | at the first maintenance run of each UTC day (§1.3) | the newest 14 |
| `approval` | after a chapter's approval commits (M1c) | the newest 14 |
| `premigrate` | before an existing database is migrated (§12.9.1); its name adds `-v<from version>` | the newest 10 |
| `prerestore` | before a restore replaces the database (§13.8.3) | the newest 5 |
| `manual` | Settings → Backups → "Back up now" (M1b) | never pruned automatically |

- Names are `voxpop-<YYYYMMDD-HHMMSSZ>-<reason>.db`, for example `voxpop-20261208-181500Z-premigrate-v1.db`, each with its `.db.json` sidecar (§13.3.5). *Decided here:* LyreBird's `lyrebird-<YYYYMMDD>.db` (`lifecycle.py:294-296`) allows one backup a day, while approvals and migrations need several, and the reason tells you which one to restore.
- Pruning works per reason in name order (LyreBird `prune_backups`, `lifecycle.py:317-334`): it always keeps the newest backup of each reason, deletes a backup and its sidecar together, and never prunes a file whose sidecar is missing or unreadable.

#### 13.8.2 Making a backup

Adapted from LyreBird's `backup_to` (`db.py:600-625`):

1. `VACUUM INTO '<app home>/db/.backup-<8 hex>.db'` on the read-only connection (§12.2), so the engine keeps working meanwhile.
2. Open the copy read-only. `PRAGMA quick_check` must return `ok`; otherwise stop, delete the copy and raise a notice.
3. Hash the copy and take its size.
4. Copy it to `library:Backups/<name>.<8 hex>.part`, fsync, refuse if the name exists, and rename (§13.4.1).
5. Write its sidecar, delete the temporary copy, and prune.

A failed `daily` or `approval` backup raises a notice and is tried again at the next maintenance run; a failed `premigrate` backup stops start-up (§12.2); a failed `prerestore` backup refuses the restore. A backup holds only the database, so never a key (§5). Takes are protected by mirroring, and masters and deliverables already live in the library.

#### 13.8.3 Restoring (M1b)

From Settings → Backups, which lists each backup's time, reason, schema version and size from its sidecar. A backup whose `db_uuid` isn't this database's is labelled "from another database", and needs a second confirmation.

1. Pause the queue, and wait for any GPU section in flight to end, as quitting does (§10).
2. Make a `prerestore` backup.
3. Close the database, which checkpoints and truncates its WAL, then delete `voxpop.db-wal` and `voxpop.db-shm`, so an old WAL can never be replayed onto the restored file.
4. Copy the backup to `db/voxpop.db.<8 hex>.part`, fsync it, and rename it over `voxpop.db`.
5. Open it (§12.2): a newer schema is refused, and an older one is backed up and migrated.
6. Record `properties.restored_from`, and reconcile in mode `restore` (§13.7). The queue stays paused, and a notice gives the reconcile's counts.

**By hand,** with VoxPop closed: delete `~/.local/share/voxpop/db/voxpop.db-wal` and `voxpop.db-shm`, copy the backup over `voxpop.db`, and start VoxPop; the start-up reconcile does the rest. A restore never deletes a file: files newer than the backup are adopted or quarantined (§13.7).

### 13.9 Retention and the purge

#### 13.9.1 What is kept

| What | Kept |
|---|---|
| Rows: takes, recipes, NQ checks, flags, plays, approvals, work items, incidents and the rest | for good (§12.3 rule 9) |
| NQ word-rows files | for good (PLAN §10 item 3) |
| Each segment's circled take | always |
| Each segment's newest `purge_keep_rejects` (2) uncircled takes | always |
| Other takes' audio | until purged (§13.9.2) |
| Current, frozen and retired masters | never deleted automatically (PLAN §5.3) |
| Superseded working masters | the file is deleted 1 h after it was superseded, and the row and manifest are kept (`file_state` `deleted`). *Decided here:* otherwise a master rebuilt after every change would keep every take it ever used |
| Exports, assets and Lab reports | never deleted automatically |
| Listening copies (M4) | deleted 30 days after their run is reported, and rebuilt on demand |
| Backups | by count per reason (§13.8.1) |
| `tmp/` | emptied at start-up; maintenance deletes files over 24 h old |
| `work:cache/` | the least recently used files are deleted above `cache_max_gb` |
| Quarantine | until you delete it |

#### 13.9.2 Which takes the purge deletes

A take's audio is purged when every one of these holds (PLAN §5.3, §13.5, §18; edit:B6#6):

1. Its `file_state` is `present`, `missing` or `corrupt`.
2. It is no segment's circled take.
3. It is not among its segment's newest `purge_keep_rejects` uncircled takes (by `created_at`, then id).
4. No render in state `current`, `frozen` or `retired` lists it in `render_segments`.
5. `keep` is 0. You can pin a take, which sets `keep_reason` to `owner`.
6. No row of `lab_entries`, `lab_scores` or `listening_copies` and no `lab_trials.takes_json` names it; its project isn't of kind `lab`; and its chapter isn't in a pilot entry (`lab_entries.chapter_id`). Lab and pilot takes are the benchmark archive, which re-scoring needs (PLAN §13.5).
7. No voice uses it as its preview.
8. It is not the parent of a take that these conditions keep, at any depth, so a kept clean take keeps its raw take (PLAN §11).
9. Its project is a `book`, `script`, `show` or `line_list`, never the Booth or a Lab project.
10. Its chapter is approved, and both the chapter's approval and the take are at least `purge_age_floor_days` (14) old. *Decided here:* 14 days matches the 14 daily backups and leaves two weeks to reopen a chapter before its alternatives go.

**Trash.** A take you have trashed is also purged once `trashed_at` is `trash_purge_days` (30) old, in any project, the Booth included, if conditions 1, 2 and 4–8 hold (LyreBird's 30-day trash, `lifecycle.py:44`).

Paid takes get no exemption: the plan names none, so a rejected paid take is purged like any other once it qualifies.

**A structural test (T0)** lists every foreign key and JSON field in the schema that refers to `takes(id)`, and fails unless each is classified as keeping a take (conditions 2–8) or not (`nq_checks`, `flags`, `work_items`, `exports`, `file_intents`). A later table that refers to takes, such as M2's production-lock canary takes (edit:B4#8), can't land without that decision.

#### 13.9.3 How it runs

Daily, in maintenance:

1. One transaction selects up to 500 eligible takes and sets them `purging`.
2. Each take's work copy, mirror copy and mirror sidecar are deleted.
3. One transaction sets them `purged`, with `file_state_at`, `mirror_state` `none` and `mirror_path` NULL.
4. `properties.last_purge` and the log record the takes and bytes freed.

A file that can't be deleted (one locked on Windows) leaves its take `purging`, and the next run or start-up finishes it (§13.5.2). Settings → Storage shows what the next purge would delete (M1b).

#### 13.9.4 Maintenance

As in LyreBird (`lifecycle.py:432-455`; `app.py:69`, `632-644`): at start-up after recovery, then every 6 hours, in a thread. Each part runs even if another fails, and a failure raises a notice. The parts: the daily backup and pruning; the purge; superseded masters; `.part` files over an hour old; `tmp/` files over 24 hours old; the cache trim; listening copies; one deep-verify slice; and the disk readings (§13.10).

### 13.10 Disk space

The WSL disk is a file on C: that grows and doesn't shrink by itself, so C:'s free space is the real limit (PLAN §5.3, §5.4).

**Readings,** taken every 60 seconds for the status chip (§18) and before admitting any item that writes a file (cached for at most 10 seconds):

| Reading | How |
|---|---|
| Free space on the WSL disk's drive | `shutil.disk_usage("/mnt/<wsl_disk_drive>")`: the Windows drive that holds `ext4.vhdx`, C: here (§17's machine baseline records where it is) |
| Free space inside ext4 | `shutil.disk_usage(<app home>)`; it matters only if the VHDX reaches its maximum size |
| Free space on the library's drive | `shutil.disk_usage(<library root>)` |

The working set's free space is the smaller of the first two, and the library's is the third (the same drive here). The virtual disk's own figure is never used alone (edit:B7#18).

| Level | When either free figure is | Effect |
|---|---|---|
| ok | at least `disk_warn_free_gb` (50) | — |
| low | below 50 GB | one notice a day; the status chip shows the free space |
| stop | below `disk_stop_free_gb` (20) | no `generate`, `master`, `encode`, `listening_copy` or `score` item is admitted (they wait with `disk_low`); NQ, mirroring, backups and the purge carry on; a notice |
| floor | below 5 GB (fixed) | every file write waits except the database's commits and the logs, backups and mirroring included; the notice says what to free |

**Estimates.** A chapter- or book-scale render shows its expected disk use: for each segment, its characters ÷ the learned characters per second × `bytes_per_s` (by default the native rate × 1.8 bytes) × 2.5 takes (reuse note §3.7's average), plus one master per chapter (its duration × 44,100 × 3 bytes × 0.6). A render whose estimate would cross the `stop` level is refused with the figures (`disk_low`).

**Getting space back** is a step you run. VoxPop never runs it, never changes `.wslconfig` and never runs `wsl --shutdown` (§0 rules 2 and 11). Settings → Storage shows the steps:

1. In VoxPop, see what the next purge would free, and delete the quarantine once you've checked it.
2. Quit VoxPop and anything else running in WSL.
3. Either make the WSL disk sparse (`wsl --manage Ubuntu --set-sparse true`), so space comes back as files are deleted, or compact it once: in an elevated prompt, `wsl --shutdown`, then `diskpart` with `select vdisk file="<path to ext4.vhdx>"`, `attach vdisk readonly`, `compact vdisk` and `detach vdisk`. Windows 11 Home has no `Optimize-VHD`.

The exact commands are checked read-only on this machine (`wsl --version`, and the VHDX's path from the machine baseline) before this help text ships in M1b.

### 13.11 Settings and constants

| Setting | Type | Default | Range |
|---|---|---|---|
| `purge_age_floor_days` | int | 14 | 1–3650 |
| `purge_keep_rejects` | int | 2 | 2–50, never below the plan's 2 |
| `trash_purge_days` | int | 30 | 1–3650 |
| `disk_warn_free_gb` | int | 50 | 10–100000 |
| `disk_stop_free_gb` | int | 20 | 5–100000, and below `disk_warn_free_gb` |
| `wsl_disk_drive` | text | `c` | one letter, `^[a-z]$` |
| `cache_max_gb` | int | 10 | 1–1000 |

Constants live in code, and changing one is a SPEC change: the 5 GB disk floor; the backup counts (§13.8.1); the 1-hour age for sweeping `.part` files; the 24-hour age for `tmp/` files; the 1-hour grace for superseded masters; the 30 days for listening copies; 2 GiB of deep verify per run; maintenance every 6 hours; the mass-missing guard at 50 files and 20%; and mirror retries after 1, 5 and 30 minutes, then hourly.

### 13.12 Tests

T0 (§9), on fakes, in temporary roots (§1.8.9). drvfs behaviour (a failing folder fsync, a case-insensitive clash, a locked file) is simulated.

| Area | Test |
|---|---|
| Take writer | FLAC, 24-bit, at the native rate; the hash, size and frames match the row; no final name ever holds a partial file; the row commits after the rename; the host's output is removed; an overshoot gives a recorded `encode_gain`, never a clip; NaN, infinity and empty audio give `bad_audio` and no take; a mismatched result gives `provenance_mismatch` |
| Crash safety | the engine killed at each step of §13.5.1 and §13.5.2 (fault test 6, PLAN §15) |
| Intents | each kind ends applied or abandoned, never half-done |
| Mirroring | it copies, verifies and writes the sidecar; it never overwrites; a corrupt source is caught; the `gpu` lane's timing is unchanged while it runs |
| Reconcile | each row of §13.7's table, including both guards, both kinds of adoption, and "never touch other files" |
| Backups | names and reasons; the read-only connection (a write commits while a backup runs); `quick_check`; pruning per reason; never overwriting; `premigrate` before a migration; a failed `premigrate` stops start-up |
| Restore | `prerestore` first; the old WAL never replays; reconcile in mode `restore`; the queue paused |
| Purge | each condition of §13.9.2 spares what it should; rows stay, files go, word rows stay; a crash mid-purge finishes; the structural test fails on an unclassified reference |
| Disk | each level's effect, with patched readings; a render whose estimate crosses `stop` is refused; mirroring and backups carry on until the floor |
| Paths and sidecars | every stored path follows §1.8.8, with no absolute path; every library name is legal on Windows and at most 200 characters; every sidecar validates and holds no path outside the roots and no key |

### 13.13 Changes from LyreBird's storage code

Checked against `c:\repos\MusicPrompter@b9f631f` on 2026-12-08, for the reuse-note errata (§20).

| LyreBird | VoxPop | Why |
|---|---|---|
| Each take a float32 WAV and a JSON sidecar in `Library/<YYYY-MM>/`, named in local time (`library.py:4-15`, `117-130`) | FLAC takes in `work:` with no sidecar and their recipes in the database; sidecars only on library files; UTC names | PLAN §5.2 item 5, §5.3; §1.3 |
| The reuse note's §3.7 item 7 and claim K13: takes as FLAC on the Windows library drive | the ext4 working set, with circled and paid takes mirrored | PLAN §5.3 (review G8) |
| `_place` writes a plain `<name>.part` and doesn't fsync the folder (`library.py:226-245`) | `<name>.<8 hex>.part`, a folder fsync on ext4, and write intents | §1.8.8, §13.4 |
| One backup per local day, `lyrebird-<YYYYMMDD>.db`, 14 kept (`lifecycle.py:43-45`, `294-334`) | backups with a reason and a UTC stamp, kept per reason | §13.8 |
| The trash purge deletes take rows and files after 30 days and leaves exports (`lifecycle.py:337-388`) | the retention purge with its exemptions; rows kept; exports never purged | PLAN §5.3 |
| `.part` leftovers swept only under `Exports`, after an hour (`lifecycle.py:391-429`) | every VoxPop folder, and all of them at start-up | §13.5.2 |
| `default_paths` silently falls back to `<home>/library` when Windows' Music folder can't be found (`config.py:144-146`) | no fallback: the library root comes from §4, and an unreachable one is reported | §0 rule 3, §13.7 |

## 14. Environments, locks and the model cache

(PLAN §2 rule 8, §3, §5.1, §6 Rule 1, §7, §10, §15 M0)

Every Python process VoxPop runs in WSL runs in one of the environments below. Each is built from a
hash-checked lock kept in the repo, and never changed by a dependency-resolving install. Weights
come only from VoxPop's model cache (§1.8.5), loaded offline at the pinned revision.

### 14.1 Environments

| Key | Kind (§14.4) | Python | torch | What it holds | What runs in it | Built |
|---|---|---|---|---|---|---|
| `tools` | `resolved` | 3.12.13 | none | `huggingface_hub` 2.6.0, `hf_xet` 1.8.0 | `setup/download_models.py`, `setup/env_tools.py` | exists (2026-12-08); rebuilt to these rules in M0 |
| `control` | `resolved` | 3.12.13 | none: `import torch` raises `ModuleNotFoundError` | fastapi, uvicorn, pydantic, httpx, python-multipart, numpy, soundfile, jiwer, regex, more-itertools, pytest | `python -m voxpop_engine`, T0 tests, `tools/*.py` except where §17 says otherwise | M0 |
| `nq` | `resolved` | 3.12.13 | none in M0 | faster-whisper 1.2.1, `ctranslate2==4.9.2`, numpy, soundfile, librosa; `nvidia-cublas-cu12` and `nvidia-cudnn-cu12`, loaded only in GPU mode (§16.4) | `python -m voxpop_engine.nq_worker` | M0 |
| `chatterbox` | `clone` | 3.12.13 | 2.12.1+cu130 | a frozen copy of ChapterStream's Chatterbox environment: chatterbox-tts 0.1.7 (§14.6) | `python -m voxpop_engine.gpu_worker --host chatterbox` | M0 |
| `chatterbox-v3` | `resolved`, with a source | 3.12.13 | 2.12.1+cu130 | `resemble-ai/chatterbox` at master `ab55923` (full SHA recorded) | the spike (§17.5); a host from M4 | before GPU window 2 |
| `qwen3tts` | `resolved` | 3.12.13 | 2.12.1+cu130 | qwen-tts 0.1.1, transformers 4.57.3, accelerate 1.12.0 | the spike; a host from M4 | before window 2 |
| `voxcpm2` | `resolved` | 3.12.13 | 2.12.1+cu130 | voxcpm 2.0.3 | the spike; a host from M4 | before window 2 |
| `zonos3` | `uv_project`, with a source | upstream's `.python-version` (3.12), as a VoxPop interpreter | upstream's pin (2.9.1+cu128) | `Zyphra/ZONOS3-Mini` at a pinned commit; its ggml-CUDA server built from the same commit | Zyphra's CUDA server on 8686 and the ggml-CUDA server on 8687 (§1.7.1) | before window 2 |

Rules:
1. One environment per key (§1.1.4). Models that share an environment may share a host process
   (PLAN §6 Rule 2).
2. faster-whisper and ctranslate2 are never installed in a TTS environment, and torch is never in
   `control` or, in M0, in `nq`. The standard check (§14.7) fails if one is present (PLAN §10).
3. Every environment contains numpy and soundfile, which the worker-side modules §8 lists import at
   module level.
4. *Decided here:* `chatterbox-v3`, `qwen3tts` and `voxcpm2` use torch 2.12.1+cu130 from the
   PyTorch cu130 index, the build the parity environment already runs on this card; `zonos3` keeps
   the torch its own lock pins. One fewer unknown per spike.
5. *Decided here:* `chatterbox-v3` takes the parity environment's version (from its
   `pip-freeze.txt`) of every dependency chatterbox needs, and leaves out gradio and its UI
   dependencies. V3's results then differ from parity's by the model and code, not the libraries.
6. Sizes, as estimates: `control` 0.3 GB, `nq` 2 GB, `chatterbox` 7.2 GB plus a 4–5 GB archive on
   C: (§14.6), each spike environment 6–9 GB, `zonos3` up to 15 GB with its compile caches. Before a
   build, setup checks C:'s free space against the estimate plus 20 GB (§13's disk check).

### 14.2 VoxPop's interpreters

- VoxPop runs only its own CPython builds, under `<app home>/python/cpython-<version>-linux-x86_64-gnu/`,
  one directory per exact patch release (§1.8.2). M0 needs 3.12.13, the version the parity source
  runs (its `pyvenv.cfg`).
- `setup/setup-engine.sh python 3.12.13` runs `uv python install 3.12.13 --no-bin` with §14.3's
  variables. uv downloads the official python-build-standalone archive, checks its hash, and writes
  only under `<app home>/python/`. The listing of `~/.local/bin` must be identical before and after;
  otherwise the step fails.
- *Decided here:* install with uv rather than copy `~/.local/share/uv/python/cpython-3.12.13-…`, as
  LyreBird does (`setup-env.sh:24, 47`). Setup then reads no other tool's store, and the interpreter
  comes from an official, hash-checked download.
- An environment names its interpreter by the exact patch directory:
  `--python <app home>/python/cpython-3.12.13-linux-x86_64-gnu/bin/python3.12`. It never uses
  `python3.12` from `PATH`, nor uv's minor-version link `cpython-3.12-linux-x86_64-gnu`, which the
  parity source's `pyvenv.cfg` points at and which moves when uv installs another patch release. The
  standard check fails if `pyvenv.cfg`'s `home` isn't the exact patch directory's `bin`.
- `setup/python.lock.json` (schema 1) records each interpreter:

  ```json
  {"schema": 1, "uv_version": "0.11.21",
   "pythons": [{"version": "3.12.13", "dir": "cpython-3.12.13-linux-x86_64-gnu",
                "sys_version": "<the full sys.version string>",
                "manifest_sha256": "<SHA-256 of the interpreter's file manifest, §14.4>"}]}
  ```
  The first install writes `sys_version` and `manifest_sha256`; every later install must reproduce
  them, and the full check compares them.
- Setup runs `~/.local/bin/uv` (§1.8.10) and stops if `uv --version` differs from `uv_version`
  (0.11.21 on 2026-12-08), saying how to change the pin. *Decided here:* the uv version decides which
  interpreter build `uv python install` fetches and how locks resolve, so it is pinned like
  everything else.

### 14.3 Variables for every setup process

Every setup process gets §1.8.3's variables, with `<env>` the environment being built, plus:

| Variable | Value | Why |
|---|---|---|
| `UV_LINK_MODE` | `copy` | no environment file is a hard link into the uv cache, so cleaning the cache can't change an environment |
| `UV_PYTHON_DOWNLOADS` | `manual` | uv downloads an interpreter only in `setup-engine.sh python` |
| `UV_PYTHON_PREFERENCE` | `only-managed` | uv finds only VoxPop's interpreters (`UV_PYTHON_INSTALL_DIR`, §1.8.3) |
| `UV_NO_CONFIG` | `1` | the owner's own uv configuration never changes a VoxPop build |
| `PYTHONNOUSERSITE` | `1` | no user site-packages |
| `CUDA_CACHE_PATH` | `<app home>/cache/<env>/nv` | CUDA's JIT cache would otherwise go to `~/.nv` |

- Setup never runs `pip install`, `uv add` or `uv lock`. It runs `uv pip install` only for the
  `--no-deps` install of a verified source checkout (§14.5, step 5). It runs no installer at all
  against `chatterbox`. A T0 test scans `setup/` for these commands.
- *Decided here:* `CUDA_CACHE_PATH` joins the cache variables, for setup and for hosts (§14.8),
  because torch and the ZONOS3 servers JIT CUDA code. §1.8.3's table should list it (§20).

### 14.4 Locks

```
setup/
  setup-engine.sh              builds, checks and locks environments (§14.5)
  env_tools.py                 runs in `tools`: manifests, freezes, pin violations, lock writing, archives
  python.lock.json             VoxPop's interpreters (§14.2)
  models.lock.json             model weights (§14.9)
  envs/<env>/
    env.lock.json              the environment's lock document; its SHA-256 is env_lock_sha256
    requirements.in            resolved: direct requirements, each pinned with ==, each with a comment saying why
    overrides.txt              resolved, optional: pins that override a package's own metadata, each with its reason
    requirements.lock.txt      resolved: uv pip compile --generate-hashes output
    uv.lock                    uv_project: a copy of the upstream lock at the pinned commit, for review
    site-packages.sha256       clone: the file manifest
    pip-freeze.txt             clone: name==version for every distribution
    pin-violations.json        clone, and any environment with overrides: every unmet requirement
```

- *Decided here:* `setup/tools.in` and `setup/tools.lock.txt` move to `setup/envs/tools/` as
  `requirements.in` and `requirements.lock.txt`, so every environment follows one layout.
- **`env.lock.json`** (schema 1), one per environment:

  ```json
  {
    "schema": 1,
    "env": "nq",
    "kind": "resolved",
    "python": "3.12.13",
    "uv_version": "0.11.21",
    "files": {"requirements.in": "<sha256>", "requirements.lock.txt": "<sha256>"},
    "indexes": ["https://pypi.org/simple"],
    "index_strategy": "first-index",
    "sources": [],
    "reviewed": [],
    "clone": null,
    "torch": null,
    "cuda_arch": null,
    "imports": ["faster_whisper", "ctranslate2", "numpy", "soundfile", "librosa"],
    "forbid": ["torch"],
    "host_env": {},
    "pin_violations": []
  }
  ```

  | Field | Meaning |
  |---|---|
  | `kind` | `resolved`, `uv_project` or `clone` |
  | `files` | the SHA-256 of every lock input in `setup/envs/<env>/`, so `env_lock_sha256` covers them |
  | `indexes`, `index_strategy` | passed to both compile and sync; torch envs add `https://download.pytorch.org/whl/cu130` |
  | `sources` | `[{"name", "repo", "commit", "path", "install"}]`: an `https` URL of the official repository, a 40-hex commit, the checkout `<app home>/envs/<env>/src/<name>`, and `no_deps`, `project` or `build_only` |
  | `reviewed` | `[{"path", "at"}]`: the install scripts, build hooks and serve scripts read at the pinned commit before the first build (PLAN §2 rule 8). A build with sources refuses an empty list |
  | `clone` | §14.6; `null` for other kinds |
  | `torch`, `cuda_arch` | the expected torch version and the CUDA architecture its build must include (`sm_120`), or `null` |
  | `imports` | the modules the standard check imports |
  | `forbid` | distributions that must not be installed (`torch` in `control` and `nq`; `faster-whisper` and `ctranslate2` in every TTS env) |
  | `host_env` | fixed-value variables every host in this env gets (§14.8). Path-valued ones are computed at run time |
  | `pin_violations` | the expected list from `pin-violations.json`; a build that finds a different list fails |

- **`env_lock_sha256`** is the SHA-256 of `env.lock.json`'s bytes (§1.6).
  `setup-engine.sh <env> lock` writes it with sorted keys, two-space indents, LF line ends and a
  final newline; nobody edits it by hand. Every take records its host's `env_lock_sha256`, and every
  NQ check records that of `nq` (§12).
- **Manifests** (`site-packages.sha256` and interpreter manifests): one line per file,
  `<sha256>  <path>` (two spaces, as `sha256sum` writes), with the path relative to the manifest's
  root, `/`-separated, sorted by its UTF-8 bytes, with LF line ends. Directories named `__pycache__`
  and their contents are left out. A symlink is listed as `symlink:<target>  <path>`.
- **`resolved` locks** are written by:

  ```
  uv pip compile setup/envs/<env>/requirements.in --python <exact interpreter> --generate-hashes \
      [--override setup/envs/<env>/overrides.txt] [--index-url … --extra-index-url … --index-strategy …] \
      -o setup/envs/<env>/requirements.lock.txt
  ```
  A package whose metadata pins the wrong torch or numpy (chatterbox V3 pins torch 2.6.0, which has
  no sm_120 kernels) is handled by an override line, recorded in `pin_violations`. *Decided here:*
  overrides replace LyreBird's `--no-deps` installs and its one resolving install, so every
  installed distribution is in a hashed lock.
- **`uv_project` locks** use the upstream `uv.lock` at the pinned commit, installed with `uv sync
  --locked`, which refuses a lock that doesn't match the project's metadata.
- **Sources** are fetched by commit only: `git init`, `git fetch --depth 1 origin <commit>`,
  `git checkout --detach FETCH_HEAD`, then `git rev-parse HEAD` must equal `commit`. A branch or tag
  name is refused. LyreBird's `clone_at` takes any ref and defaults to `main`
  (`setup-backends.sh:29, 32, 42-52`).

### 14.5 Building and checking

| Command (in WSL, from the repo) | What it does |
|---|---|
| `setup/setup-engine.sh python <version>` | installs and checks an interpreter (§14.2) |
| `setup/setup-engine.sh <env>` | builds the environment if it is missing or stale, then runs the standard check |
| `setup/setup-engine.sh <env> --check` | the standard check only; changes nothing |
| `setup/setup-engine.sh <env> --full-check` | the full check (§14.7); changes nothing |
| `setup/setup-engine.sh <env> --force` | rebuilds. A clone is re-made only from its archive or an unchanged source (§14.6) |
| `setup/setup-engine.sh <env> lock` | `resolved`: recompiles the lock from `requirements.in` and rewrites `env.lock.json`. `clone`: refused |
| `setup/setup-engine.sh <env> --rebuild-check` | builds into `<app home>/tmp/rebuild-<env>-<8 hex>/`, compares, deletes it (below) |

`install.ps1` (§4) runs `python 3.12.13`, then `tools`, `control`, `nq` and `chatterbox`, in that
order. The spike environments are built by hand before window 2 (§17.5).

**Build steps** (`resolved` and `uv_project`):
1. The interpreter matches `setup/python.lock.json`; C: has the space (§14.1); every source is
   fetched and verified (§14.4).
2. An existing environment is moved to `envs/<env>.old-<YYYYMMDD-HHMMSSZ>`.
3. `uv venv --python <exact interpreter> <app home>/envs/<env>`.
4. `resolved`: `uv pip sync --python <env>/bin/python --require-hashes [indexes] requirements.lock.txt`.
   `uv_project`: `UV_PROJECT_ENVIRONMENT=<app home>/envs/<env> uv sync --locked --python <exact interpreter>`,
   run in the checkout, with upstream's documented extras.
5. A source with `install: no_deps` is installed with `uv pip install --python <env>/bin/python
   --no-deps --no-build-isolation --no-index <checkout>`. It resolves nothing and fetches nothing,
   and its build requirements come from the lock. This is the only install outside a lock.
6. The stamp `<app home>/envs/<env>/voxpop-env.json` is written:

   ```json
   {"schema": 1, "env": "nq", "kind": "resolved", "env_lock_sha256": "<sha256>", "python": "3.12.13",
    "built_at": "2026-12-09T10:00:00.000Z", "setup_rev": "<repo HEAD>", "setup_dirty": false,
    "size_bytes": 1834000000, "file_count": 21000,
    "standard_check": {"state": "pass", "at": "2026-12-09T10:01:12.000Z"}}
   ```
7. The standard check runs (§14.7). If it fails, the new environment is deleted and the old one
   moved back, and the command exits non-zero. If it passes, the `.old-*` environment is deleted.

- Every setup run writes `<app home>/logs/setup-<env>-<YYYYMMDD-HHMMSSZ>.log`.
- **Stale:** a stamp whose `env_lock_sha256` differs from the SHA-256 of the repo's `env.lock.json`
  makes the quick check fail with `env_stale`: "The nq environment was built from an older lock. In
  WSL run: setup/setup-engine.sh nq".
- **Rebuild check** (PLAN §15 M4: "its environment rebuilds from its lock"): `pass` when the rebuilt
  environment has the same distributions at the same versions, and every file every distribution's
  `RECORD` lists has the same SHA-256 as in the live one (`RECORD`, `INSTALLER`, `direct_url.json`
  and `__pycache__/` excepted). A clone's rebuild check restores its archive into the temporary
  directory and compares manifests.

### 14.6 The parity environment, cloned

(PLAN §7 Notes: "re-homed as LyreBird's `setup-env.sh` does, and never rebuilt or installed into")

**The source, as read on 2026-12-08** (read-only listing, §0 rule 1):

| Fact | Value |
|---|---|
| Path | `~/orpheus-tts-setup/chatterbox-env` (§1.8.10) |
| `pyvenv.cfg` | uv 0.11.21; `version_info = 3.12.13`; `home` = uv's minor-version link `~/.local/share/uv/python/cpython-3.12-linux-x86_64-gnu/bin` |
| Installer | uv (`INSTALLER` files), so there is no pip in it |
| Key distributions | chatterbox-tts 0.1.7, torch 2.12.1+cu130, torchaudio 2.11.0+cu130, torchvision 0.27.1+cu130, transformers 5.2.0, diffusers 0.29.0, resemble-perth 1.0.1, s3tokenizer 0.3.0, librosa 0.11.0, numpy 2.4.4, soundfile 0.14.0 |
| NVIDIA wheels | both the cu13 set and leftover cu12 wheels (`nvidia_cudnn_cu12` 9.1.0.70, `nvidia_cublas_cu12` 12.4.5.8 and others), with files on disk |
| Not present | ctranslate2, faster-whisper, pip |
| Size | 7.2 GB, 44,570 files in `site-packages` |
| Hard links | 39,189 files have a link count above 1: they share inodes with uv's cache and other environments |
| `.pth` files | `_virtualenv.pth`, `distutils-precedence.pth`; no `.py`, `.pth`, `.json`, `.txt` or `.cfg` file names the source's own path |
| Pin violations | chatterbox-tts's metadata requires `numpy<2.0.0,>=1.24.0`, `torch==2.6.0` and `torchaudio==2.6.0` for Python below 3.13 or 3.14; installed are numpy 2.4.4, torch 2.12.1+cu130 and torchaudio 2.11.0+cu130 |

**Clone procedure** (`setup/setup-engine.sh chatterbox`):
1. Re-read the source: `pyvenv.cfg` says `version_info = 3.12.13`, and the `chatterbox_tts-0.1.7`
   and `torch-2.12.1+cu130` dist-info directories exist. Otherwise stop: "ChapterStream's Chatterbox
   environment has changed; VoxPop's clone needs the owner's decision."
2. Create the venv from VoxPop's interpreter: `<exact interpreter> -m venv --without-pip
   <app home>/envs/chatterbox`. No uv and no pip touch it.
3. Copy only `site-packages`:
   `cp -R --preserve=mode,timestamps --no-dereference <source>/lib/python3.12/site-packages/. <app home>/envs/chatterbox/lib/python3.12/site-packages/`.
   `bin/`, `share/`, `include/` and the venv's own files are not copied, because the source's
   console scripts point at the source; everything runs with `python -m`.
4. Check the copy: no regular file in it has a link count above 1, and no symlink points outside it.
   *Decided here:* `cp -R` without preserving links, where LyreBird's `cp -a` (`setup-env.sh:51`)
   preserves them. Every file then has its own new inode, shared with neither uv's cache nor the
   source.
5. `env_tools.py` (in `tools`) writes `site-packages.sha256`, `pip-freeze.txt` (from
   `importlib.metadata` over the copy's `site-packages`, names normalised as PEP 503 says, sorted)
   and `pin-violations.json` (every `Requires-Dist` whose marker holds for Python 3.12 on Linux and
   whose specifier the installed version doesn't meet, or whose distribution is missing:
   `[{"dist", "requirement", "installed"}]`).
6. On the first clone these three files and `env.lock.json` are committed. On any later clone they
   must match the committed ones byte for byte; otherwise the new copy is deleted and the old one is
   kept.
7. A text scan confirms no `.py`, `.pth`, `.json`, `.txt` or `.cfg` file in the copy contains the
   source's absolute path.
8. Write the stamp and run the standard check (§14.7): imports `chatterbox.tts`, `chatterbox.mtl_tts`,
   `perth`, `torch`, `librosa`, `numpy` and `soundfile`; `sm_120` in torch's architectures; no CUDA
   context; `perth.PerthImplicitWatermarker` isn't `None` (perth's `__init__` catches its own import
   error and sets it to `None`).
9. Archive: `tar -C <app home>/envs/chatterbox/lib/python3.12 -czf
   <library>/Backups/envs/chatterbox-<first 16 hex of the manifest's SHA-256>.tar.gz site-packages`,
   written as a `.part` file and renamed (§1.8.8), with its SHA-256 beside it in a `.sha256` file.
   *Decided here:* the clone can't be rebuilt from upstream, and the source lives on the same WSL
   disk, so one copy on C: keeps parity if that disk is lost.

`env.lock.json` for `chatterbox` has `kind: "clone"`, `files` with the three files' SHA-256, and:

```json
"clone": {"source": "~/orpheus-tts-setup/chatterbox-env", "source_python": "3.12.13", "source_uv": "0.11.21",
          "file_count": 44570, "bytes": 7731000000, "source_linked_files": 39189,
          "cloned_at": "2026-12-09T10:00:00.000Z"},
"torch": "2.12.1+cu130", "cuda_arch": "sm_120",
"host_env": {"KMP_DUPLICATE_LIB_OK": "TRUE", "PYTORCH_NVML_BASED_CUDA_CHECK": "1",
             "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"}
```
(The counts are those the first clone measures; the values above are illustrative.)

Rules:
- Nothing is ever installed into `chatterbox`; no uv or pip command names it; VoxPop never writes
  into the source; nothing runs the source's `bin/`.
- The clone is re-made only from its archive, or from a source that still produces the committed
  manifest. Any other change to it is a new parity baseline: the owner approves it, the patch
  version (§15.3) changes, and a new golden set is rendered (§15.10).
- Hosts in `chatterbox` load weights with `from_local(<snapshot dir>)` from VoxPop's cache, with
  `HF_HUB_OFFLINE=1` (§14.9, §15.2).

### 14.7 Self-checks and health checks

Three modes. Each check records `pass`, `fail`, `not_run` or `not_measurable`, with a reason
(§1.5.4); an environment passes only if every applicable check passes.

| Mode | Where it runs | Cost | When |
|---|---|---|---|
| `quick` | in the engine (`voxpop_engine/envs.py`), reading files only; no subprocess | under 1 s | before starting a host; in the health check |
| `standard` | inside the environment: `<env>/bin/python -m voxpop_engine.envcheck --env <key>` | seconds (imports) | after every build; T1 (§9); on demand from Settings |
| `full` | as `standard`, with `--mode full` | minutes (hashes every file) | after a build with `--full-check`; on demand |

`envcheck` runs with CWD `<repo>/engine` and the host environment of §14.8 (for `nq`, its CPU-mode
values). It prints one JSON document (schema 1) on stdout and exits 0 if the state is `pass`, 1 if
`fail`, and 2 for a usage error or `not_run`:

```json
{"schema": 1, "env": "chatterbox", "mode": "standard", "state": "pass",
 "checked_at": "2026-12-09T10:01:12.000Z", "env_lock_sha256": "<sha256>", "python": "3.12.13",
 "torch": "2.12.1+cu130", "cuda_archs": ["sm_80", "sm_90", "sm_100", "sm_120"],
 "checks": [{"key": "no_cuda_context", "state": "pass", "message": "No CUDA context: torch.cuda.is_initialized() is false, libcuda.so isn't mapped and /dev/dxg isn't open."}],
 "duration_s": 6.4}
```

| Check key | Modes | Envs | Passes when |
|---|---|---|---|
| `stamp` | all | all | the stamp exists and its `env_lock_sha256` equals the SHA-256 of the repo's `env.lock.json` (else `env_stale`) |
| `python` | all (manifest: full) | all | `pyvenv.cfg` `home` is the exact interpreter directory's `bin`; `sys.version` equals `setup/python.lock.json`; full: the interpreter's manifest SHA-256 matches |
| `distributions` | all | all | the installed set (from dist-info names) equals the lock's set at the same versions; nothing in `forbid` is installed |
| `files` | full | all | `resolved`, `uv_project`: every `RECORD` hash matches. `clone`: `site-packages.sha256` matches |
| `sys_path` | standard, full | all | every `sys.path` entry is inside the environment, its interpreter directory or `<repo>/engine`; no user site; no entry under `~/orpheus-tts-setup`, `/mnt/c/repos/ChapterStream`, `/mnt/c/repos/MusicPrompter` or `~/.local/share/lyrebird` (§0 rule 1) |
| `imports` | standard, full | all | every module in `imports` imports |
| `cuda_arch` | standard, full | envs with `cuda_arch` | the architecture is in torch's compiled list, read with `torch._C._cuda_getArchFlags()`; if that isn't available, `torch.cuda.get_arch_list()` runs in a separate child process, so its NVML query can't affect `no_cuda_context` |
| `no_cuda_context` | standard, full | all | after every import: `torch.cuda.is_initialized()` is false (torch envs); `/proc/self/maps` has no `libcuda.so`; `/proc/self/fd` has no link to `/dev/dxg` |
| `no_torch` | standard, full | `control` | `import torch` raises `ModuleNotFoundError` |
| `ctranslate2` | standard, full | `nq` | `ctranslate2.__version__` is `4.9.2`; `"int8"` is in `ctranslate2.get_supported_compute_types("cpu")`; `CUDA_VISIBLE_DEVICES` is the empty string |
| `watermarker` | standard, full | `chatterbox` | `perth.PerthImplicitWatermarker` is not `None` |
| `weights` | all (hashes: full) | host envs | every file of every model the env's host can load is present as §14.9 says; full: re-hashed against `MANIFEST.json` |

- The self-check never calls `torch.cuda.is_available()`, `torch.cuda.device_count()`,
  `torch.cuda.get_arch_list()` (in-process) or `ctranslate2.get_cuda_device_count()`, because they
  query NVML or initialise the CUDA driver. With `PYTORCH_NVML_BASED_CUDA_CHECK=1` set, a host may
  report `cuda_available` through NVML at `ready` (§8); NVML is not a CUDA context.
- If an import maps `libcuda.so` or opens `/dev/dxg`, `no_cuda_context` fails, and that import moves
  inside the host's leased `load` (§0 rule 10).
- **Health check** (PLAN §7: "a health check that does no GPU work"): the quick check, plus the last
  standard check recorded in the stamp for the same `env_lock_sha256`. A stamp whose standard check
  is missing or older than its lock reads `not_run`. §6 serves it; §18's first-run checklist shows
  it with the environment's `size_bytes`.

### 14.8 The environment of host processes

The engine starts a host as `<app home>/envs/<env>/bin/python -m voxpop_engine.gpu_worker --host
<key> [--fake]` (`nq`: `-m voxpop_engine.nq_worker`), with CWD `<repo>/engine` (§8). Its environment
is §5's allowlist, §1.8.3's cache variables, and:

| Variable | Value | Hosts |
|---|---|---|
| `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE` | `1` | all (§1.8.3) |
| `HF_HUB_DISABLE_TELEMETRY` | `1` | all |
| `PYTHONNOUSERSITE`, `PYTHONUNBUFFERED` | `1` | all |
| `PYTHONPYCACHEPREFIX` | `<app home>/cache/<env>/pycache` | all: bytecode is written there, never into an environment |
| `TOKENIZERS_PARALLELISM` | `false` | all (LyreBird `config.py:358-364`) |
| `TMPDIR` | `<app home>/tmp` | all |
| `CUDA_CACHE_PATH` | `<app home>/cache/<env>/nv` | all except CPU-mode `nq` |
| `PYTORCH_NVML_BASED_CUDA_CHECK` | `1` | torch hosts (PLAN §6 Rule 1) |
| `PYTORCH_CUDA_ALLOC_CONF` | `expandable_segments:True` | torch hosts |
| `KMP_DUPLICATE_LIB_OK` | `TRUE` | `chatterbox` (ChapterStream `launch.sh:17`, `launch_pool.sh:41`) |
| `CUDA_VISIBLE_DEVICES` | the empty string | `nq` in CPU mode (§16.4) |
| `OMP_NUM_THREADS` | `8` | `nq` in CPU mode, equal to `cpu_threads` (§16.2) |
| `LD_LIBRARY_PATH` | `<nq>/lib/python3.12/site-packages/nvidia/cublas/lib:<nq>/lib/python3.12/site-packages/nvidia/cudnn/lib` | `nq` in GPU mode only |

- The fixed values are the env's `host_env` in `env.lock.json`, so changing one changes
  `env_lock_sha256`. Path values come from `config.Paths` (§1.8.1), so tests get their own roots.
- No key, token or `HF_TOKEN` reaches a host (§0 rule 16, §5).
- *Decided here:* `PYTHONPYCACHEPREFIX` keeps start-up fast while an environment's files, and so
  its manifest, never change. `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` is LyreBird's
  setting on this machine (`config.py:363`); it changes memory layout, not output.

### 14.9 The model cache

(PLAN §3, §7; §1.8.5)

**The lock.** `setup/models.lock.json` (schema 1) is the source of truth for every revision. Each
entry has `name` (the model key when one entry makes one model, §1.1.4), `repo`, a 40-hex
`revision`, `licence`, `use`, and optional `copy_from`, `include` and `exclude`. *Decided here:* an
entry may also carry `"deferred": true`, which pins a revision before its weights are needed:
`download_models.py` lists it, downloads nothing, verifies nothing, and `MANIFEST.json` records it
with `"status": "deferred"`. Parakeet's entry uses it until M2 (§16.11).

**On disk** (read 2026-12-08): huggingface_hub 2.6.0 also keeps a shared content store at
`<models>/hf/hub/blobs/<2 hex>/<sha256>`, and a repo's `blobs/` entries may be symlinks into it.
Files copied from the owner's caches are regular files directly in `snapshots/<revision>/`. Loaders
and checks use only `snapshots/<revision>/<path>`, following symlinks.

**The files each M0 model needs:**

| Model key | Snapshot directory under `<models>/hf/hub/` | Files |
|---|---|---|
| `chatterbox-en` | `models--ResembleAI--chatterbox/snapshots/5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18/` | `ve.safetensors`, `t3_cfg.safetensors`, `s3gen.safetensors`, `tokenizer.json`, `conds.pt` |
| `chatterbox-mtl-v2` | the same | `ve.pt`, `t3_mtl23ls_v2.safetensors`, `s3gen.pt`, `grapheme_mtl_merged_expanded_v1.json`, `conds.pt`, `Cangjie5_TC.json` |
| `faster-whisper-large-v3` | `models--Systran--faster-whisper-large-v3/snapshots/edaa852ec7e145841d8ffdb056a99866b5f0a478/` | `config.json`, `preprocessor_config.json`, `model.bin`, `tokenizer.json`, `vocabulary.json` |
| `faster-whisper-large-v3-turbo` | `models--mobiuslabsgmbh--faster-whisper-large-v3-turbo/snapshots/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf/` | the same five |

The spike models (window 2) read the snapshots of `chatterbox` (`t3_mtl23ls_v3.safetensors`, `ve.pt`,
`s3gen.pt` and the tokenizer files), `qwen3-tts-base`, `voxcpm2` and `zonos3-mini` at their
`models.lock.json` revisions.

**Offline loading:**
1. Hosts run with the variables of §14.8 and §1.8.3, so `HF_HOME` is `<models>/hf` and no token
   exists there.
2. A host loads from the snapshot directory wherever the library takes a path:
   `ChatterboxTTS.from_local(<dir>, "cuda")`, `WhisperModel(<dir>, …)`, a `from_pretrained(<dir>)`
   with a local path.
3. Where a library takes only a repository id, the host passes `revision=<pin>` if it can. `refs/main`
   holds the pin (`download_models.py` `set_main_ref`), so an offline load by repository id resolves
   to it.
4. A host never downloads. A missing file fails the `load` with §8's load error, naming the file and
   the command that fixes it: "In WSL run: setup/download-models.sh --only <name>".

**Verification:**
- `MANIFEST.json` (written by `download_models.py`, read as schema 1, §1.6) holds, per
  `<repo>@<revision>:<path>`, the file's `size`, `mtime_ns`, `hash` (SHA-256 for LFS files, a git
  blob SHA-1 for small ones) and `verified` time, and per model its `status`, `revision`, `files` and
  `bytes`.
- Quick: the model's `MANIFEST.json` entry has `status: "verified"` and the lock's revision;
  `refs/main` holds the pin; each needed file exists with its recorded `size` and `mtime_ns`.
- Full: each needed file is re-hashed offline and compared with `hash`.
- A mismatch fails the `weights` check with the file named. VoxPop never re-downloads by itself;
  the owner runs `setup/download-models.sh`.

**Changes and writes:**
- A revision changes only by editing `setup/models.lock.json` and running the download, with the
  reason recorded in `STATUS.md` (PLAN §3). A new revision of `chatterbox` means a new parity
  baseline (§14.6, §15.10); a new revision of the NQ model is a new judge (§16.3).
- Only `setup/download_models.py`, in `tools`, writes to the model cache. Hosts open weights
  read-only.
- `setup/download-models.sh` gets §1.8.3's and §14.3's variables and builds `tools` with
  `setup-engine.sh tools`. On 2026-12-08 it built `tools` against uv's minor-version link and the
  default uv cache (`~/.cache/uv`); M0 rebuilds it.

### 14.10 Errata to the LyreBird reuse note, for this section

Against `c:\repos\MusicPrompter` at `b9f631f`:
- "Pinned shallow clone with `SOURCE_COMMIT`": `setup-backends.sh` defaults `MOSS_REF` and `ACE_REF`
  to `main` (:29, :32) and records the commit only after fetching. VoxPop fetches by commit (§14.4).
- "Torch from the cu128 index": the parity environment is torch 2.12.1+cu130. The new torch
  environments default to cu130 (§14.1).
- "The `--no-deps` discipline": LyreBird's MOSS install is a resolving `uv pip install -e`
  (`setup-backends.sh:69-70`). VoxPop has no such exception (§14.4).
- "The smoke test proves sm_120 without a CUDA context": it calls `torch.cuda.get_arch_list()`
  (`setup-env.sh:84`, `setup-backends.sh:57`), which queries NVML first. VoxPop reads the compiled
  list without it (§14.7).
- LyreBird's lock is `pip freeze` without hashes (`setup-env.sh:95`); VoxPop's are hashed.
- LyreBird copies with `cp -a` (`setup-env.sh:47, 51`), which keeps hard links between copied
  files; VoxPop's clone copies without them (§14.6).

---

## 15. The parity engine (Chatterbox)

(PLAN §5.1, §7, §18, §19.15, §19.20)

The parity engine is the `chatterbox` host (§1.1.4): Chatterbox as Serially narrates with it today.
It is VoxPop's default narrator engine for new projects (PLAN §7, §19.20), the Lab's fixed anchor
(PLAN §13), and starts without the "Not yet piloted" tag (PLAN §7). M0 builds it, runs it in GPU
window 1 (§17.4), and runs it on fakes everywhere else.

### 15.1 What parity means

- **Model-call parity** with ChapterStream's server `tools/chatterbox_server/server.py` (read on
  2026-12-08 at HEAD `a371cc2`; the file is committed): the same package build, weights, patches and
  output-changing settings. Given the same text, reference file, settings and seed, VoxPop makes the
  same model call.
- VoxPop's text preparation, segmentation and post-processing differ from Serially's, so finished
  audio is never compared for identity (PLAN §7 Notes).
- Parity is checked by the golden set's tolerances, never by an audio hash, because GPU output
  isn't bit-exact (§15.10).

### 15.2 Models on the parity host

| Model key | Loaded with (chatterbox 0.1.7) | Language | Use |
|---|---|---|---|
| `chatterbox-en` | `ChatterboxTTS.from_local(<snapshot dir>, "cuda")` (`tts.py:129`) | English (`t3_cfg`) | narration, and every M0 window step |
| `chatterbox-mtl-v2` | `ChatterboxMultilingualTTS.from_local(<snapshot dir>, "cuda")` (`mtl_tts.py:163`) | 23 languages (`t3_mtl23ls_v2`) | experimental, Lab only, never narrates (§15.9) |

- The snapshot directory and files are §14.9's. `from_pretrained` is never called: it reaches the
  hub, and the multilingual one asks for `revision="main"` (`mtl_tts.py:202-220`).
- *Decided here:* the voice-conversion model, which ChapterStream loads at start-up
  (`server.py:276-279`), isn't loaded. It makes no TTS call, and loading it costs VRAM on every
  start. Whether VoxPop ever ports voice conversion is the port ledger's question (§20).
- Both models can be loaded in one host process; each loads only when a `load` names it (§8), and
  each unloads when idle (PLAN §6 Rule 3).

### 15.3 Patches and settings ported

| Id | ChapterStream (`server.py`) | What it does | VoxPop |
|---|---|---|---|
| P1 | :56-63 | TF32: `torch.backends.cuda.matmul.allow_tf32 = True` and `torch.backends.cudnn.allow_tf32 = True` | set in `load`, before the first model is built |
| P2 | :100-112, :331-332 | watermarker on CUDA: `model.watermarker.perth_net = model.watermarker.perth_net.to("cuda")` | after each model loads. The load fails if `perth.PerthImplicitWatermarker` is `None` |
| P3 | :114-136 | wraps `T3HuggingfaceBackend.forward` so `output_attentions=False` | once per process, at class level |
| P4 | :138-201 | wraps `T3.inference`: when `text_tokens` and `max_new_tokens` are passed, `max_new_tokens = min(requested, max(200, round(text_tokens.shape[-1] × 8)))` | the same formula and inputs: `text_tokens.shape[-1]` as passed, with the CFG copy and the start and stop tokens. `generate` always requests 1,000 (`tts.py:249`) |
| P5 | :203-274, installed at :268-273 | wraps `T3HuggingfaceBackend.__init__`: when `alignment_stream_analyzer is None`, installs an object whose `step(logits, next_token=None)` is called once per token and returns `logits` unchanged | `TokenHook`, at the same point with the same contract: it logs same-token runs of 10 or more (log only), counts steps, and raises `GenerationCancelled` at the next step after the host's cancel flag is set (§8 `cancel`; §10). It never changes `logits` |
| P6 | :413-426 | English model only: `cfg_weight <= 0.0` becomes `1e-4` (0.1.7's CFG batch bug) | the same; the take records the requested and applied values |
| P7 | :395-399, :445-454, :492-493 | prepares a voice's conditionals only when the voice changes | a cache keyed by (model key, the reference file's SHA-256). `voice.prepare` (§8) runs `prepare_conditionals(<file>, exaggeration=<the voice's value>)` and keeps the result; before `generate` the host sets `model.conds` to the cached object |
| S1 | :340-362 | sampler defaults temperature 0.8, `repetition_penalty` 1.2, `min_p` 0.08, `top_p` 0.92 (the library's are 0.05 and 1.0, `tts.py:212-213`) | the parity defaults (§15.7) |
| S2 | :436-441 | `torch.manual_seed(seed)` immediately before `generate` | every call is seeded (§15.5) |
| S3 | :284-295 | after load, `generate("Warming up.", exaggeration=0.5, cfg_weight=0.5)` with the built-in conditionals | inside `load`, under the lease. Seeded calls make it irrelevant to output |

- The patch set's version is `PATCH_VERSION = "chatterbox-parity-1"` in
  `voxpop_engine/hosts/chatterbox_patches.py`. Every take records it as its host or patch version
  (§12). Any change to P1–P7 or S1–S3 changes it, and needs a golden regression run (§15.10).
- Patches are applied once per process, are idempotent, and P3–P5 keep a reference to the original
  method, as ChapterStream's do.

**Not copied:**

| What | Where | Why |
|---|---|---|
| Peak normalisation and conversion to 16-bit | `server.py:372-390` | VoxPop keeps raw float32 output and sets levels in mastering (PLAN §7 Notes, §9.8); hosts write float32 WAV (§8) |
| Input clamping | `server.py:556-561` | out-of-range values are refused with `bad_request`, never clamped silently (§0 rule 3); ranges in §15.7 |
| The retry when conditionals aren't ready | `server.py:475-484` | conditionals are always prepared explicitly (P7) |
| The fallback for older chatterbox builds | `server.py:485-490` | the environment is frozen at 0.1.7 |
| Voice conversion, `/v1/voices`, the voices folder | `server.py:276-279, 595-610` | §15.2; voices are VoxPop's own (PLAN §8) |
| The client's transport retries, Whisper derailment loop and MP3 chain | `soundbooth_engine.py:198-209, 1464-1727` | VoxPop's queue, NQ and mastering own these (PLAN §9.5, §9.8, §10) |

### 15.4 The generation call

For `tts.generate` on `chatterbox-en` (§8):
1. The text has 1–1,000 characters (the host's hard limit; the engine's limit is 350, §15.8).
   Otherwise `bad_request`.
2. The voice's conditionals are cached (P7); otherwise §8's `voice_unknown`.
3. `model.conds = cache[(model_key, reference_sha256)]`.
4. Under `torch.no_grad()`: `torch.manual_seed(seed)`, then immediately
   `wav = model.generate(text, exaggeration=…, cfg_weight=<applied>, temperature=…, repetition_penalty=…, min_p=…, top_p=…)`.
   `chatterbox-mtl-v2` takes `(text, language_id, …)`.
5. `torch.cuda.synchronize()`. The host writes `wav.squeeze(0).cpu().numpy().astype(numpy.float32)`
   as a float32 WAV at `model.sr` (24,000 Hz) into `<app home>/tmp` (§8), with no gain change.
6. It reports §8's telemetry, plus this engine block:

   | Field | Meaning |
   |---|---|
   | `max_new_tokens_requested`, `max_new_tokens_applied` | P4's input and output |
   | `speech_tokens` | the steps `TokenHook` counted |
   | `hit_token_cap` | `speech_tokens` reached `max_new_tokens_applied`: a likely runaway |
   | `max_token_run` | the longest same-token run the hook saw |
   | `cfg_weight_requested`, `cfg_weight_applied` | P6 |
   | `conds_cache_hit` | whether P7 reused cached conditionals |
   | `tf32`, `watermark_device` | P1 and P2 as applied (`true`, `"cuda"`) |

- `GenerationCancelled` is caught, the GPU is synchronised, and the call reports cancelled (§8). A
  cancel never kills (§10).
- `chatterbox-mtl-v2` has an alignment analyser, so P5's hook isn't installed and a V2 call is
  cancelled only between calls, as in ChapterStream.

### 15.5 Seeds and determinism

- Every call is seeded, and the seed is never `null`. The engine derives it with §17.7's schedule
  in the range 0–4,294,967,295 (2³² − 1). *Decided here:* ChapterStream allows no seed, but every
  VoxPop take must record one (§0 rule 7), and 2³² − 1 fits numpy and stays exact in JavaScript.
- **Order.** ChapterStream seeds, then calls `generate`, which may prepare conditionals itself;
  VoxPop prepares first and seeds last. The orders give the same output: in chatterbox 0.1.7 the only
  random draws are T3's `torch.multinomial` sampling (`t3.py`) and S3Gen's noise (`torch.randn_like`
  in `flow_matching.py` and `hifigan.py`, `torch.randn` in `s3gen.py`). Preparing conditionals
  (librosa load and resample, `embed_ref`, the voice encoder, the S3 tokenizer) draws none.
- The same seed with the same text, settings, reference, environment and weights reproduces the
  same output within the engine's determinism class, which the probe measures (§17.7) and the
  capability manifest records. A retry takes a new seed, because the same seed reproduces the same
  derailment (`soundbooth_engine.py:1523-1528`).

### 15.6 The reference

- Chatterbox conditions T3 on the first 6 s of the reference (at 16 kHz) and S3Gen on the first 10 s
  (at 24 kHz) (`tts.py:107-108`). `prepare_conditionals` reads any format librosa can, and resamples
  it itself.
- The host is given the reference file unchanged. In M0 that is the owner kit's `r01` (§17.3), used
  as recorded. From M1 it is the voice's derived Chatterbox reference (PLAN §8: the composite,
  primary clip first).
- The cache key is the file's SHA-256, so an edited reference is a new conditioning.

### 15.7 Parameters

`ParamSpec` v1 values for both models (the format is §8's):

| Key | Type | Range | Default | Step | Passed as | Offered in the UI and API |
|---|---|---|---|---|---|---|
| `exaggeration` | float | 0.0–1.0 | 0.5 | 0.05 | `exaggeration` | only after its capability test passes (§17.7) |
| `cfg_weight` | float | 0.0–1.0 | 0.35 | 0.05 | `cfg_weight`, after P6 | only after its capability test passes |
| `temperature` | float | 0.05–2.0 | 0.8 | — | `temperature` | no: fixed; the retry policy may vary it (PLAN §9.5) |
| `repetition_penalty` | float | 1.0–2.0 | 1.2 | — | `repetition_penalty` | no: fixed |
| `min_p` | float | 0.0–1.0 | 0.08 | — | `min_p` | no: fixed |
| `top_p` | float | 0.1–1.0 | 0.92 | — | `top_p` | no: fixed; the retry policy may vary it |
| `seed` | int | 0–4,294,967,295 | from the schedule | — | `torch.manual_seed` | the API accepts an explicit seed to reproduce a take (§6) |
| `language_id` | choice | `chatterbox-mtl-v2` only: the 23 codes of `SUPPORTED_LANGUAGES` | `en` | — | `language_id` | Lab only |

- *Decided here:* the defaults are ChapterStream's engine fallbacks (`soundbooth_engine.py:143-148,
  1543-1548`), which match its server's sampler defaults and the Soundbooth guide's advice of
  `cfg_weight` about 0.3. Its database defaults (`cfg_weight` 0.6, temperature 0.4, repetition
  penalty 1.4, seed 42) drifted from both (narration audit :424-430).
- **Parameter map** (for `docs/engines`, PLAN §16): a Serially voice profile's `exaggeration`,
  `cfg_weight`, `temperature`, `repetition_penalty`, `min_p`, `top_p` and `seed` map one to one,
  reading each with an `is None` check, never `or` (`soundbooth_engine.py:1511-1521`). Its
  `pitch_shift` and speed are Post settings (PLAN §12), not model inputs. Chatterbox V3 (M4) takes
  the same keys plus `t3_model="v3"` and `language_id`.

### 15.8 Capabilities

The capability manifest (format and transport §8; probe results §17.7) carries, for
`chatterbox-en`:

| Capability | Value |
|---|---|
| Native rate, channels, sample format | 24,000 Hz, mono, float32 |
| Languages | `en`; the accent follows the reference |
| Clone | yes: the first 6 s (T3) and 10 s (S3Gen) of the reference |
| Design, presets, direction tags | none; direction is `exaggeration` and `cfg_weight` only, once tested |
| Seed | yes: torch seed set just before generation; class from the determinism probe |
| Safe call length | 350 characters (PLAN §18), held by the engine: a longer text is refused with `bad_request` and `details` `{"field": "text", "limit_chars": 350}`. The host's hard limit is 1,000 |
| Per-call ceiling | 1,000 speech tokens, about 40 s of audio |
| Licence class | production: MIT (PLAN §7) |
| Watermark | Perth implicit watermark on every output; can't be turned off; recorded in provenance and the voice's rights record |
| Expected call time | provisionally 120 s; after window 1, 40 s × the measured 99th-percentile RTF + 15 s. §8 reports it at `ready` and §10 bounds waits with it |
| Expected load time | provisionally 180 s; after window 1, the measured load plus warm-up time × 1.5 |
| Determinism class | `not_run` until window 1 (§17.7) |
| Experimental, Lab only, narrates | no, no, yes |

`chatterbox-mtl-v2` carries the same, except: 23 languages; experimental yes; Lab only yes;
narrates no; known issue "truncates real speech" (§15.9).

### 15.9 Multilingual V2, Lab only

(PLAN §7 Notes, §19.15: Claude's choice of 2026-12-08, open for the owner's review)
- `chatterbox-mtl-v2` runs exactly as ChapterStream's server would run it: the same lazy load, P1–P4,
  P7, S1–S3, and no P6, which the multilingual model doesn't need (`server.py:422-425`).
- Its known issue is kept: the stock analyser's stop after two identical tokens truncates real
  speech, and the attention-based checks see no attentions under P3 (`server.py:203-216`).
  ChapterStream moved its one V2 voice back to English for this reason. *Decided here:* no fix,
  because a fixed V2 would no longer be "Chatterbox v2 as in Serially".
- The API refuses it anywhere but the Lab (§6): as a project's narrator or role, in a render, in a
  delivery. The Lab labels it "Experimental: truncates speech".
- M0 runs only an optional smoke test in window 1 (§17.4). Lab use starts in M4.

### 15.10 The golden set

(PLAN §7 Notes "Checking parity", §15 M0 window 1; §10 item 9)

**What.** Set `parity-v1`: the ten texts `g01`–`g10` of §17.3, each × three seeds, with the owner
kit's `r01` as the reference, on `chatterbox-en` with §15.7's defaults: 30 cells. Seeds come from
§17.7's schedule with `base_seed` 0, key `golden/<item key>` and attempts 1–3; the manifest stores
the resulting integers.

**Rendering, in window 1.** Run A renders all 30 cells in one fresh host process, then renders
`g05` and `g08` again, all three seeds, in the same process (6 in-process repeats). Run B renders
all 30 cells in a second fresh process. Run A is the baseline; A against B gives the spread.

**Per cell, from each run:**

| Metric | How |
|---|---|
| `duration_s` | samples ÷ 24,000 of the raw output |
| `wer`, `cer` | the M0 judge (§16.2, CPU int8) against the text, as §16.6 computes them |
| `max_gap_s` | the longest gap between consecutive words in the judge's word timestamps |
| `words_heard` | the judge's word count |
| `hit_token_cap`, `speech_tokens` | §15.4's telemetry |
| `audio_sha256` | of the stored FLAC; provenance only, never compared |
| `speaker_sim` | ECAPA similarity to `r01`: `not_run` until the scorer exists (M4–M5), never counted as passed |
| `owner_verdict` | run A only: `pass` or `flag`, with defect types (§16.10), given after the window |

**Tolerances**, computed once from runs A and B and stored in the manifest. For each metric m,
s_c = |m_A − m_B| per cell, and tol_m = max(floor_m, 3 × the 90th percentile of s_c):

| Metric | Floor |
|---|---|
| `duration_s` | the larger of 0.10 s and 3% of the baseline duration (applied per cell) |
| `wer` | 0.02 |
| `cer` | 0.01 |
| `speaker_sim` | 0.02, once measured |

**Regression rule.** A later run re-renders all 30 cells with the same reference file, seeds and
settings, and passes when:
1. in every cell: audio is finite and non-empty; `words_heard` ≥ 1; `max_gap_s` < 2.0 s, unless the
   baseline's was 2.0 s or more; `hit_token_cap` is false, unless the baseline's was true;
2. at least 27 of the 30 cells are within tolerance on `duration_s`, `wer` and `cer`, each against
   its own baseline;
3. the median of new ÷ baseline `duration_s` over the cells is within 0.95–1.05;
4. once speaker similarity exists, at least 27 cells are within its tolerance;
5. from M1, when gate v1 exists, no cell whose baseline verdict is `pass` becomes `retry`, and at
   most 3 cells change verdict at all; each change is listed for the owner.

A failed regression blocks the change that caused it until the owner decides. **Re-run** (a T2 run,
in a window, PLAN §15) after any change to the `chatterbox` environment, `PATCH_VERSION` or the
`chatterbox` revision; after each engine is added in M4 (PLAN §15 M4: "the parity engine's
regression passages keep their NQ verdicts"); and in M5. A new NQ judge or scorer only re-scores the
stored baseline audio, with no GPU work, and stores the new baseline metrics beside the old under
the new judge's id.

**Stored** in `engine/tests/fixtures/golden/parity-v1.json` (schema 1): the set key, engine, model
key and revision, `env_lock_sha256`, `PATCH_VERSION`, the reference's SHA-256 and `library:` path,
settings, `judge_id`, the items' keys and texts, each cell's seed and run A and B metrics with the
audio's `library:` paths, and the tolerances. The audio stays in the library (§17.1); git holds no
audio.

*Decided here:* rendering the whole set twice measures the real spread of every cell instead of
guessing tolerances, and doubles as the determinism probe's cross-process pairs (§17.7).

### 15.11 Optional ear check against Serially (M5)

(PLAN §7 Notes, §15 M5 "More tests")
- The owner renders a few lines in Serially with the same text, seed and settings, using the
  reference file Serially's server actually reads (its composite WAV, which the owner uploads to
  VoxPop; VoxPop never reads ChapterStream's voices folder, §0 rule 1).
- VoxPop renders the same lines. For the comparison only, its raw output is peak-normalised and
  converted to 16-bit as `server.py:372-390` does, so both sides match before Serially's own
  post-processing.
- 16 ABX trials: 12 or more correct means the owner can tell them apart; fewer means
  indistinguishable at this power. Reported as a Lab result, never a gate.

### 15.12 Tests

| Tier (§9) | Test |
|---|---|
| T0 (`control`, fakes) | the adapter's logic against stub `torch` and `chatterbox` modules: `manual_seed` is the call immediately before `generate`; P4's formula, including the floor of 200 and `min` with the request; P6 maps 0 to `1e-4` for English only; P7 keys on SHA-256; out-of-range values are refused, never clamped; a text over 350 is refused by the engine; `TokenHook` returns `logits` unchanged and raises on cancel; patches applied twice wrap once |
| T1 (`chatterbox`, standard check plus `python -m voxpop_engine.hosts.chatterbox --selftest`) | the patch targets exist with the expected signatures in the installed 0.1.7; P3–P5 install at class level without CUDA; no CUDA context afterwards. These scripts use only the standard library and the environment's own packages, because nothing, pytest included, may be installed in the clone |
| T2 (window 1) | the smoke test, the golden set and the probes (§17.4) |

---

## 16. NQ in M0

(PLAN §6 Rule 2, §10, §15 M0)

NQ is one judge for every engine, in its own `nq` environment and worker (PLAN §10). In M0 the
worker transcribes, the engine computes a deliberately strict gate v0, and GPU window 1 decides
where the judge runs. Calibrated verdicts (gate v1) arrive in M1.

### 16.1 The nq worker's role in M0

- One process at most: `<app home>/envs/nq/bin/python -m voxpop_engine.nq_worker --placement
  cpu_int8|gpu_fp16 [--fake]`, started on the first check and exited after 10 minutes idle (PLAN §6
  Rule 3).
- It serves `asr.transcribe` (§8), loading the judge model on `load`. It reports the judge's
  defining fields (§16.3) at `ready`; the engine mints the judge id, because workers never mint ids
  (§1.2.1).
- It judges the stored take file (the FLAC), decoded by faster-whisper itself (PyAV, resampled to
  16 kHz mono). *Decided here:* what is kept is what is judged, decoded the way ChapterStream's
  judge decodes.
- M0's slice runs it in fake mode (§9): the fake reads the fake TTS's sidecar and returns its words.
  Real mode runs only in GPU window 1 and later.

### 16.2 The judge

(PLAN §10 "Whisper settings that work"; ChapterStream `narration_quality.py:1888-1891`)

- Model `faster-whisper-large-v3` at `edaa852e…` (§1.1.4), loaded from its snapshot directory
  (§14.9).
- Runtime faster-whisper 1.2.1 on `ctranslate2==4.9.2` exactly. 4.9.1 added the Blackwell targets
  to the CUDA 12 builds; ChapterStream runs 4.8.0 on Windows, so verdicts are re-calibrated, not
  assumed equal (PLAN §10). *Decided here:* faster-whisper 1.2.1, the version ChapterStream's judge
  runs.
- **Construction:**

  | Placement | `WhisperModel(...)` |
  |---|---|
  | `cpu_int8` | `(<snapshot dir>, device="cpu", compute_type="int8", cpu_threads=8, num_workers=1, local_files_only=True)` |
  | `gpu_fp16` | `(<snapshot dir>, device="cuda", device_index=0, compute_type="float16", num_workers=1, local_files_only=True)` |

- **`transcribe` arguments**, every one passed explicitly so a library default can't change the
  judge silently. ChapterStream sets the four in bold and language; the rest are faster-whisper
  1.2.1's defaults:

  | Argument | Value |
  |---|---|
  | `language`, `task` | `"en"`, `"transcribe"` |
  | `beam_size`, `best_of`, `patience`, `length_penalty` | 5, 5, 1.0, 1.0 |
  | `repetition_penalty`, `no_repeat_ngram_size` | 1.0, 0 |
  | `temperature` | `[0.0, 0.2, 0.4, 0.6, 0.8, 1.0]` |
  | `compression_ratio_threshold`, `log_prob_threshold`, `no_speech_threshold` | 2.4, −1.0, 0.6 |
  | **`condition_on_previous_text`** | **`False`** |
  | `prompt_reset_on_temperature`, `initial_prompt`, `prefix` | 0.5, `None`, `None` |
  | `suppress_blank`, `suppress_tokens` | `True`, `[-1]` |
  | `without_timestamps`, `max_initial_timestamp` | `False`, 1.0 |
  | **`word_timestamps`** | **`True`** |
  | `prepend_punctuations`, `append_punctuations` | faster-whisper 1.2.1's defaults, stored verbatim in the judge record |
  | `multilingual` | `False` |
  | **`vad_filter`** | **`True`** |
  | **`vad_parameters`** | `{"threshold": 0.5, "neg_threshold": null, "min_speech_duration_ms": 0, "max_speech_duration_s": null, "min_silence_duration_ms": 2000, "speech_pad_ms": 400}`; `null` duration means no limit (JSON has no infinity, §1.4.2) |
  | `chunk_length`, `clip_timestamps`, `hallucination_silence_threshold`, `hotwords` | `None`, `"0"`, `None`, `None` |

- `ctranslate2.set_random_seed(0)` is called immediately before every `transcribe`, so the
  temperature fallback, which samples, gives the same transcript for the same file. *Decided here:*
  a judge must give one answer per take; the fallback itself stays as ChapterStream runs it.
- The whole segment generator is consumed. The result carries §8's word rows (word text as
  returned, with its leading space; start; end; probability), the joined transcript,
  `info.duration` and `info.duration_after_vad` (as `vad_speech_s`).
- No silent fallback (PLAN §10 item 7): a failed load or transcription is `not_run` with its
  reason. The judge never swaps device, precision or model; ChapterStream's swap to CPU `medium`
  isn't ported.

### 16.3 The judge record

(PLAN §10: "Every verdict records its judge… a new judge marks earlier results as not comparable")

A judge is a derived id (`j_`, §1.2.1) over the canonical JSON of these defining fields:

```json
{"asr": "faster-whisper", "asr_version": "1.2.1", "ctranslate2_version": "4.9.2",
 "model_key": "faster-whisper-large-v3", "model_rev": "edaa852ec7e145841d8ffdb056a99866b5f0a478",
 "device": "cpu", "compute_type": "int8", "cpu_threads": 8,
 "gpu_name": null, "cublas_version": null, "cudnn_version": null,
 "onnxruntime_version": "<from the nq lock>", "av_version": "<from the nq lock>",
 "settings": {"<every transcribe argument of §16.2>": "…", "random_seed": 0},
 "input": "take_file"}
```

- For `gpu_fp16`: `device` `"cuda"`, `compute_type` `"float16"`, `cpu_threads` `null`, `gpu_name`
  as the driver reports it, and the installed `nvidia-cublas-cu12` and `nvidia-cudnn-cu12` versions.
- *Decided here:* the fields are what can change the ASR output. The `nq` environment's lock hash is
  recorded on every NQ check (§12), but isn't part of the judge, so adding librosa for M1 isn't a
  new judge. `onnxruntime` (Silero VAD) and `av` (decoding) are part of it. `cpu_threads` is part of
  it until the probe shows transcripts don't change with it.
- §12 stores judges as rows; checks by different judges are never compared or pooled. A fake
  worker's judge has `"asr": "fake"`, so it can never share an id with a real one.

### 16.4 Placement

(PLAN §6 Rule 2: one global setting, never per engine)

| Placement | Status | How it runs |
|---|---|---|
| `cpu_int8` | the provisional default | `CUDA_VISIBLE_DEVICES` empty and `device="cpu"` (§14.8). Not a GPU host: no lease, no arbiter, never inside a GPU section, so it runs beside any TTS host. An expendable helper for memory (§10). *Decided here:* it runs at `nice` 10, so a TTS host feeding the GPU wins any contention for the CPU |
| `gpu_fp16` | only if the probe or M1c's calibration says so; in M0 only during the probe | a GPU host under lease v1, the guard and the budgets (§10). It holds no CUDA context until its leased `load`. `LD_LIBRARY_PATH` points at the `nq` environment's cuBLAS and cuDNN (§14.8). Under Tier 1 it runs in chapter-level passes: TTS, then NQ, then retries (PLAN §6 Rule 2; scheduling M1) |

- The setting is `nq_placement`, with values `cpu_int8` and `gpu_fp16` and default `cpu_int8`,
  stored with the settings §12 defines and shown in the status chip (§18). Changing it is a new
  judge (§16.3).
- CPU NQ is a measured, recorded choice, not a fallback (PLAN §6 Rule 6). If the GPU judge fails,
  its checks are `not_run`; they never move to the CPU on their own.

### 16.5 The M0 NQ check: gate v0

M0 has no calibrated thresholds, so its gate is deliberately strict and never retries. Gate v1, the
ported ChapterStream scorer with its Retry and Listen rules, replaces it in M1a (PLAN §10, §15).

| Outcome | When |
|---|---|
| `not_run` | the worker is unavailable, the load or transcription failed or timed out, or the take file is unreadable. The reason is recorded. Never shown as passed |
| `pass` | the normalised transcript equals the normalised expected text word for word (`wer` = 0), no gap between consecutive words is 2.0 s or longer, and the engine's audio QC (§8) raised nothing |
| `listen` | anything else, with every reason that applies: `mismatch` (with the word diff), `gap` (≥ 2.0 s), `nothing_heard` (no words), `qc` (an engine QC flag) |

- Gate v0 never gives `retry`. An empty transcript is `listen`, never derailed, matching PLAN §10
  item 7's rule until a second opinion exists.
- In M0 the expected text is the line as given; the performance layer arrives in M1 (§0 rule 5).
- Each check records the gate (`"v0"`) beside its outcome. The fields M0 writes, which §12 maps to
  its NQ-check table: take id, judge id, gate, state, reasons, transcript, word rows (a `work:` JSON
  file), `wer`, `cer`, expected and heard word counts, `max_gap_s`, `vad_speech_s`, the `nq`
  environment's `env_lock_sha256`, start and finish times, and `rtf`.

### 16.6 WER and CER

- Both texts go through OpenAI Whisper's `EnglishTextNormalizer`, vendored with its spelling map as
  `voxpop_engine/textnorm.py` (MIT licence, recorded in third-party notices), version `whisper-en-1`.
- Words are the normalised text split on whitespace. `wer` = (substitutions + deletions +
  insertions) ÷ reference words, from jiwer's alignment. `cer` is the same over the normalised
  strings' characters, single spaces included. Pooled figures divide total errors by total
  reference units.
- The alignment's operations also give the failure classes of §17.7 (skips and hallucinations).
- These run in `control`. The worker only transcribes.

### 16.7 The placement probe

(PLAN §6 Rule 2: "M0's probe compares CPU int8 with GPU fp16 on throughput, WER on a labelled
human-read set, and agreement on fixed renders, against a decision rule written into `SPEC.md`
first")

**Data:**

| Set | What | Labels |
|---|---|---|
| H, human-read | the owner kit (§17.3): `r01`, `g01`–`g10` and `p01` read by the owner, about 525 words | the script texts. After the window, each item where both judges agree with each other but not with the script is played to the owner, who corrects the label if they misread |
| F, fixed renders | the golden set's run A, 30 renders | the owner's verdicts (§15.10) |
| K, known-bad | about 36 renders made from F's first-seed renders by §17.4's planted defects | the defect planted |

**Measurements** for each judge J (`large-v3` as `cpu_int8` and `gpu_fp16`; `large-v3-turbo` the
same, §16.9):
- WER_J and CER_J on H, pooled.
- Detection on K: a planted defect counts as detected when J's output of the defective render shows
  the defect's signature (§17.4) beyond what J shows on the clean render. det_J is the count.
- Agreement on F: the inter-judge WER between the CPU and GPU transcripts, pooled (A); the median
  and 95th-percentile |Δ start| over aligned words.
- Throughput: rtf_J, the median over F of transcription time ÷ audio duration, with the model
  loaded and warm. For `cpu_int8` it is measured twice: alone, and while run B of the golden set
  generates (§17.4). rtf_tts is the parity engine's median generation RTF in run B; the slowdown of
  parity generation is rtf_tts in run B ÷ in run A.
- Stability: the same file transcribed twice by J gives identical words and timestamps.
- Confirmation, on the CPU judge, that its process never mapped `libcuda.so` nor opened `/dev/dxg`
  while loaded and transcribing (fault test 8's real-world counterpart).

### 16.8 The decision rule

Written before the run, with starting values the owner confirms when signing off this spec (PLAN
§15). ΔWER = WER_cpu − WER_gpu on H; its 95% confidence interval comes from a paired bootstrap
over H's items (10,000 resamples, random seed 0).

The first rule that applies decides:

| # | Condition | `nq_placement` |
|---|---|---|
| R1 | either placement couldn't be measured (`not_run` or `not_measurable`) | stays `cpu_int8`, provisionally; the probe is recorded as not run, and M1c re-decides |
| R2 | GPU materially more accurate: ΔWER ≥ 0.005 with the interval's lower bound above 0; or det_gpu ≥ det_cpu + 1, with no defect the CPU judge detects that the GPU judge misses | `gpu_fp16` |
| R3 | CPU materially more accurate: ΔWER ≤ −0.005 with the interval's upper bound below 0; or det_cpu ≥ det_gpu + 1, with no defect the GPU judge detects that the CPU judge misses | `cpu_int8` |
| R4 | neither is materially more accurate, and the CPU keeps up: rtf_cpu measured during generation ≤ rtf_tts | `cpu_int8` |
| R5 | neither is materially more accurate, the CPU can't keep up, and the GPU costs no accuracy: WER_gpu ≤ WER_cpu + 0.002 and det_gpu ≥ det_cpu | `gpu_fp16` |
| R6 | otherwise | `cpu_int8`, with NQ running as a later pass |

- **Disagreement first.** If A > 0.02 before the rule is applied, every render of F where the two
  judges differ is played to the owner blind, and the owner writes down what was said. Those
  transcripts join H as labelled items, and the rule is applied once, to the enlarged set.
- Speed can move NQ to the GPU only through R5, never at a cost in accuracy (PLAN §6 Rule 2). The
  thresholds aren't changed after the data is seen (§0 rule 4).
- **Output:** `Library\Lab\gpu-windows\<window id>\nq-probe.json` (schema 1) holds every
  measurement, the rule that fired and the resulting placement, which sets `nq_placement`. The
  window's research note summarises it (§17.1). M1c's calibration can re-decide with its ~300
  labelled segments (PLAN §15 M1c).
- Also recorded, for information: the parity slowdown while CPU NQ runs. Above 15% the note says so,
  and M1's scheduler is asked to take it into account.

### 16.9 large-v3-turbo

`faster-whisper-large-v3-turbo` is measured in the same steps (§17.4), and becomes the judge only
if it proves as accurate as large-v3 (PLAN §10): on H, WER_turbo ≤ WER_large and the 95% interval's
upper bound for WER_turbo − WER_large is at most 0.003; on K, it detects every defect large-v3
detects; on F, the inter-judge WER between them is at most 0.01. Otherwise large-v3 stays, and M1c
measures turbo again with its larger set.

### 16.10 NQ fixtures

(PLAN §10 item 9: the first fixtures come from the M0 NQ probe and the parity smoke test)

`engine/tests/fixtures/nq/<window id>/<key>.json`, one per transcribed item of H, F and K, schema 1:

```json
{"schema": 1, "key": "g05-s2",
 "source": {"window_id": "20261210-w1", "step": "golden_a", "engine_key": "chatterbox",
            "model_key": "chatterbox-en", "model_rev": "5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18",
            "seed": 3141592653, "settings": {"exaggeration": 0.5, "cfg_weight": 0.35}},
 "expected_text": "By the time the lamps were lit…",
 "audio": {"audio_sha256": "<sha256>", "duration_s": 21.48, "sample_rate": 24000,
           "path": "library:Lab/gpu-windows/20261210-w1/golden_a/g05-s2.flac"},
 "judges": {"j_3f9a0c2b7d14e865": {"transcript": "…", "words": [{"word": " By", "start_s": 0.12, "end_s": 0.28, "probability": 0.97}],
                                    "vad_speech_s": 20.9, "wer": 0.0, "cer": 0.0, "max_gap_s": 0.61}},
 "planted": null,
 "owner_verdict": {"verdict": "pass", "defects": [], "note": "", "at": "2026-12-11T09:30:00.000Z"}}
```

- `words` are §8's word rows, stored exactly as the worker returned them, leading spaces included,
  so M1's port can be tested on raw output (PLAN §10 item 7).
- `planted`: `null`, or `{"kind", "at_s", "len_s"}` (§17.4). `source.step` is `owner_kit` for H.
- `owner_verdict.defects` take values from `derail`, `truncation`, `omission`, `insertion`,
  `invented_audio`, `mispronunciation`, `prosody`, `noise` and `other`. Fixtures hold no audio; the
  audio stays in the library.
- T0 tests read them; nothing in a test ever loads the judge (§0 rule 14).

### 16.11 Parakeet (M2+)

- Parakeet-TDT-0.6B-v2 (CC BY 4.0) is NQ's second opinion from M2 (PLAN §10 item 4). Its entry,
  `parakeet-tdt-0.6b-v2` for `nvidia/parakeet-tdt-0.6b-v2`, is added to `setup/models.lock.json`
  with a 40-hex revision and `"deferred": true` (§14.9), and is downloaded when M2 builds it.
- It joins `nq` if its lock compiles without changing any pin the judge's defining fields depend on;
  otherwise it gets a sibling environment, whose key a SPEC change fixes then. It runs one batch per
  chapter on the CPU by default, so a mismatch never forces a host switch.
- Contract fixed now: a second opinion is stored as its own row against the same take, and never
  changes a stored Whisper check. The batching trigger and merge rule are M2's SPEC update.

### 16.12 Tests

| Tier (§9) | Test |
|---|---|
| T0 | gate v0's three outcomes on fixture word rows and on fake faults (`garble`, `truncate`, `gap`, `insert` give `listen`; a worker crash gives `not_run`); WER and CER against hand-worked cases; the decision rule's evaluator on synthetic probe data for each of R1–R6 and the disagreement step; judge ids: equal fields give one id, any field change a new id, and fake and real ids never collide |
| T0, fault test 8 (PLAN §15 M0) | the engine starts the CPU nq worker with `CUDA_VISIBLE_DEVICES` empty and `--placement cpu_int8`, and its `ready` reports no CUDA initialised (§8, §9) |
| T1 (`nq`) | the standard check (§14.7): imports, `ctranslate2` 4.9.2, int8 available on the CPU, no `libcuda.so` mapped and no `/dev/dxg` open after importing faster-whisper and ctranslate2 |
| T2 (window 1) | the probe (§16.7), including the real CPU worker's no-CUDA confirmation |

---

## 17. GPU windows: probes and engine spikes

(PLAN §5.4, §6, §7, §15, §19.8, §19.11)

Real GPU work in M0 happens only in windows the owner gives (§0 rules 14–15). M0 asks for two:
window 1 for parity and NQ, window 2 for the engine spikes. ZONOS3 may need a third (PLAN §19.11).
Everything else is built and tested on fakes.

### 17.1 Rules for every window

**The request** (PLAN §15, §19.8) is a note, `docs/research/<YYYY-MM-DD>-gpu-window-<n>-request.md`,
linked from `STATUS.md`. It gives:
- the window id, `<YYYYMMDD>-w<n>` in UTC (for example `20261210-w1`), and its plan: the steps of
  §17.4 or §17.5, each with its estimate;
- a whole-session estimate, and the owner's own tasks before, during and after, with estimates;
- the asks: stop ChapterStream (its Chatterbox pool, Whisper and LLM service) and LyreBird; close
  other GPU users (ComfyUI, games, video); keep the PC awake on mains power; be on hand to restart
  WSL if VoxPop reports a wedged GPU, because VoxPop never restarts WSL (§0 rule 11);
- what happens on an incident (below);
- the go-ahead question. The owner's reply is recorded verbatim, with its time, in `window.json`.

**Running.** `tools/gpu_window.py` (in `control`) runs a window:

| Subcommand | What |
|---|---|
| `kit-check` | checks the owner kit (§17.3) and writes its `kit.json`; no GPU |
| `machine-baseline` | §17.2's read-only checks; no CUDA |
| `run --window <id> --plan w1\|w2 [--from <step>] [--only <step>]` | runs the plan's steps in order |
| `report --window <id>` | drafts the research note from the window's records |

- `run` refuses to start unless §9's T2 go-ahead flag names this window's id; refuses in fake mode
  and with a test lease directory; and refuses if the preflight fails.
- Every GPU-heavy step runs under the real lease v1, `~/.local/state/gpu-lease/nvidia0.lock`, held
  as §10 says, with holder purpose `gpu_window:<window id>:<step>`. GPU-heavy steps run strictly one
  at a time (PLAN §6 Rule 1). §10's foreign-GPU guard runs before every context creation.
- **Stop rules.** A fatal CUDA error is a device incident and follows §10: the window's GPU steps
  stop, hosts stop, VRAM settles, and the owner decides whether to continue after a canary. A hung
  host is never killed (§10); the owner chooses. Each step not reached is `not_run`, with the reason.
- Each step ends in `pass`, `fail`, `not_run` or `not_measurable` (§1.5.4). A spike also has a
  verdict (§17.6).
- A window changes only VoxPop's own records: the evidence below, fixtures, `nq_placement`,
  manifests, the research note and `STATUS.md`. It changes no system setting and no other app.

**Evidence:**

```
<library>\Lab\gpu-windows\<window id>\
  window.json              schema 1: the plan, the go-ahead, machine facts, the idle baseline, step states, incident ids, times
  telemetry.jsonl          one line a second: Windows nvidia-smi.exe and WSL memory, lease holder and waiters (§10's sampler)
  <step>\step.json         schema 1: state, reason, start and finish, lease wait and hold, measurements, outputs, errors
  <step>\*.flac            every rendered output, 24-bit FLAC at the native rate, with any clipping recorded
  <step>\logs\             host stderr, and the kernel-log lines of the step's period
  nq-probe.json            window 1 (§16.8)
  spikes\<engine>.json     window 2 (§17.6)
docs/research/<YYYY-MM-DD>-gpu-window-<n>.md        the research note
engine/tests/fixtures/nq/<window id>/*.json          the NQ fixtures (§16.10)
engine/tests/fixtures/golden/parity-v1.json          the golden set (§15.10)
```

- The research note has: a summary with the verdicts and decisions; a table of steps with states;
  the measurements; the decisions (NQ placement, golden tolerances, capability results, spike
  verdicts); incidents; owner time used; and the evidence paths. `STATUS.md` links it.
- *Decided here:* research notes keep `docs/research/`'s `YYYY-MM-DD-` names; everything else uses
  §1.3's `YYYYMMDD`.

### 17.2 The machine baseline

(PLAN §5.4, §15 M0) Read-only, with no CUDA and no window needed. It runs once in M0, then again as
window 1's preflight so the window has same-day facts.

| Check | Command (read-only) |
|---|---|
| Windows build, WSL version, `.wslconfig` | `Get-CimInstance Win32_OperatingSystem`; `wsl.exe --version`; read `%USERPROFILE%\.wslconfig` |
| GPU and driver | `nvidia-smi.exe -q`; `nvidia-smi.exe --query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu,power.draw,clocks.sm,clocks.mem --format=csv` |
| Display-driver events | `Get-WinEvent` on the System log for providers `nvlddmkm` and `Display` (TDR 4101 and others), and Application `LiveKernelEvent` entries, for 180 days |
| Live kernel reports | the names, dates and sizes in `C:\Windows\LiveKernelReports` |
| Disk | C:'s free space; the WSL disk's path (the distro's `BasePath` under `HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss`) and the size of its `ext4.vhdx` |
| Ports | `Get-NetTCPConnection -State Listen`; `ss -ltn` in WSL (listing only, §1.7.2) |
| CUDA sysmem fallback policy | no command reads it: the owner reads NVIDIA Control Panel, Manage 3D settings, "CUDA - Sysmem Fallback Policy", globally and for any program entry. Recorded as reported, or `not_measurable` (PLAN §6 Rule 3). Never provoked |
| WSL | `uname -a`; `/etc/os-release`; `nproc`; `/proc/meminfo` (MemTotal, MemAvailable, SwapTotal); CPU model |
| GPU from WSL | `/usr/lib/wsl/lib/nvidia-smi --query-gpu=memory.total,memory.used --format=csv` |
| Toolkits | `ls /usr/local` for `cuda-*`; `nvcc --version` of each |
| Tools | `ffmpeg -version`; `uv --version` |
| Kernel log | whether `dmesg` and `/dev/kmsg` are readable, and `/proc/sys/kernel/dmesg_restrict` |
| Model cache | the summary of `<models>/MANIFEST.json`, read; nothing is downloaded |

The note `docs/research/<YYYY-MM-DD>-machine-baseline.md` keeps each command and its raw output,
through §5's redaction filter. PLAN §5.4 cites it.

### 17.3 The owner kit and the fixed texts

**The owner kit**, recorded by the owner before window 1, about 10 minutes of reading (PLAN §15:
"a new reference clip"): `r01` (the reference) and the human-read set, `g01`–`g10` and `p01`, read
from the texts below.
- Lossless WAV or FLAC, 44.1 kHz or more, 16- or 24-bit, mono (stereo is mixed down), in a quiet
  room, with no noise suppression or other processing. Peaks below −1 dBFS.
- Saved as `<library>\Lab\m0-owner-kit\<key>.wav` or `.flac`. `gpu_window.py kit-check` measures
  duration, rate, format and peak, and writes `kit.json` (schema 1) with each file's SHA-256 and
  script text, plus the owner's confirmation that it was read verbatim, or the corrected label.
- *Decided here:* one sitting gives both the reference and a British, in-domain labelled set; the
  rights are the owner's own voice (PLAN §8). A public labelled set would need a download and its
  own licence record.
- `r01` is used as recorded, with silence trimmed to at most 0.3 s at each end. Its transcript is
  the script text.

**The texts.** These are written for VoxPop (no third-party rights), in spoken form with no digits,
because M0 has no text preparation. They are stored in `engine/tests/fixtures/golden/texts-v1.json`.

| Key | Text | Purpose |
|---|---|---|
| `r01` | I'd like to start with a short reading. Last Thursday afternoon, I walked along the river path. Afterwards I stopped at a little bakery for a cup of tea and a slice of cake. The baker laughed and said the rain would pass by half past four. It didn't, of course, but nobody seemed to mind very much. | the reference: about 22 s, with British anchors (BATH: afternoon, path, laughed, pass, half, past; non-rhotic endings). Its first two sentences, about 6–7 s, are Qwen3-TTS's clone prompt |
| `g01` | The kettle had boiled twice before anyone noticed. | a short sentence |
| `g02` | "Are you coming to the station?" asked Margaret. "Only if the rain stops," Tom replied, without looking up. | dialogue and quotes |
| `g03` | On the fourth of March, nineteen sixty-eight, the ferry left Dover at a quarter past nine, carrying two hundred and twelve passengers. | dates and numbers, spoken |
| `g04` | Siobhan met Aoife outside the Worcester Arms, and together they walked the long way round to Marylebone. | names and places |
| `g05` | By the time the lamps were lit along the harbour wall, the fishing boats had all come in, and the smell of tar and salt hung over the narrow streets. Mrs Penrose stood at her window, counting the masts as she always did, though she had long since stopped expecting the one she was looking for to return before the winter storms. | near the 350-character limit |
| `g06` | Stop! Don't touch that wire, it's still live! | exclamation |
| `g07` | She packed only three things: a torch, a map and a flask of tea; nothing else would fit in the bag. | colon and semicolon |
| `g08` | He searched the drawer twice, sifting through string, old receipts, spare keys and a watch that had stopped years ago. Nothing. | a short last sentence, which Chatterbox has dropped (narration audit :415-416) |
| `g09` | The house — if you could call it that — stood alone at the end of the lane, its windows dark and its garden gone wild. | dashes |
| `g10` | Forty-two pounds and fifty pence for a bowl of soup? Surely there must be some mistake, she said, reaching for her glasses. | money and a question |
| `p01` | The library at the end of Station Road had been closed for nearly a year when Eleanor finally found the courage to ask for the key. The council clerk, a tall man with ink on his cuffs, handed it over without a word, as though he had been expecting her. Inside, the air smelt of dust and old paper, and the afternoon light fell in long bars across the reading tables. Someone had left a cup on the counter, its tea long since dried to a brown ring. Eleanor walked slowly between the shelves, reading the familiar titles under her breath: atlases, cookery books, a row of faded detective stories that her father had borrowed every summer. She stopped at the local history section and pulled out a thin blue volume she had not seen since she was a girl. On the flyleaf, in pencil, was her own name, written in the careful, looping hand of a nine-year-old. Beneath it, in different ink, someone had added a single line: Come back when you are ready. Outside, a bus rumbled past, and the windows rattled in their frames. She sat down at the nearest table, opened the book, and began to read. | the fixed passage of about 200 words for spike speed (PLAN §15), and the safe-length items |

### 17.4 Window 1: parity and NQ

(PLAN §15 M0) Estimate: 2–3 hours for the whole session, of which about 1.5 hours is GPU work.
Afterwards the owner gives about 30 minutes: golden verdicts, the capability A/B, and checking
labels.

| Step | What | Records | Estimate |
|---|---|---|---|
| `preflight` | the owner's confirmations; §17.2 re-run; no VoxPop host running; the lease is free (no holder in `/proc/locks`); the kernel log is readable; standard checks pass for `chatterbox` and `nq`; weights verified (full check for the window's models); the owner kit passes `kit-check`. If Windows' `memory.used` is above 4,096 MiB, the owner is asked what's running before going on | `window.json` | 15 min |
| `idle_baseline` | with nothing running, 120 one-second samples of Windows `nvidia-smi.exe` (memory used, utilisation, power, temperature, clocks) and WSL `nvidia-smi` memory used | median, 95th percentile and maximum of each, for the guard (§10) | 3 min |
| `parity_smoke` | the smoke test, in a fresh `chatterbox` host: `ready` with no CUDA initialised; load `chatterbox-en` (P1–P7, S3); `voice.prepare` with `r01`; `g01` with seed `smoke` (§17.7); unload and exit; VRAM settles | start, load, warm-up and generation times; RTF; device memory before CUDA, after the context, after weights and at peak; `max_memory_reserved`; `VmHWM` after load and `VmRSS` after 60 s loaded and idle; the patch telemetry | 10 min |
| `golden_a` | host process 1: run A of the golden set and its 6 in-process repeats (§15.10), then `capability` and `safe_length`, then exit | per render: §15.10's metrics (transcripts after the window), generation time and RTF | 20 min |
| `capability` | inside process 1: §17.7's capability tests for `exaggeration` (0.25, 0.5, 0.9) and `cfg_weight` (0.2, 0.35, 0.6), on `g03`, `g05`, `g07`, `g09`, `g10` × 2 seeds: 60 renders | the renders; metrics after the window | (in `golden_a`) |
| `safe_length` | inside process 1: §17.7's probe at nominal 200, 350 and 500 characters × 2 items × 3 seeds: 18 renders | as above | (in `golden_a`) |
| `golden_b` | host process 2: run B, while the CPU judge (`large-v3`, `cpu_int8`) transcribes run A's files beside it | run B's metrics; rtf_tts in A and B; rtf_cpu under load | 10 min |
| `known_bad` | no GPU: the planted defects below, from run A's first-seed renders | the K set, with each defect's position | 2 min |
| `nq_gpu` | an `nq` host in `gpu_fp16`, under the lease, after the TTS host has exited and VRAM has settled: `large-v3` on H, F and K, 5 files twice; unload; then `large-v3-turbo` the same | rtf_J, transcripts, load time, VRAM (device-wide delta measured alone, PLAN §6 Rule 3), `VmHWM` and `VmRSS` | 15 min |
| `nq_cpu` | `cpu_int8`, with nothing else running: `large-v3` on H, F and K, 5 files twice; then turbo; and, if time allows, `large-v3` at `cpu_threads` 16 on H, to see whether transcripts change with threads | rtf_J alone; transcripts; `VmHWM`, `VmRSS`; the no-CUDA confirmation (§16.7) | 25 min |
| `v2_smoke` | optional, last: load `chatterbox-mtl-v2` in a fresh host, one line (`g01`, `language_id` `en`), unload | as `parity_smoke` | 5 min |
| `wrap_up` | no VoxPop process left; the lease free; Windows memory back within 256 MiB of the idle baseline; `window.json` closed; the note drafted | | 10 min |

**After the window**, with no GPU: the owner's verdicts on run A's 30 renders and the 10 capability
A/B pairs; the H label check (§16.7); then `tools/nq_probe.py decide`, the golden manifest with its
tolerances, the determinism class, the capability results and the fixtures. CPU transcription left
unfinished in the window may finish afterwards, under the same go-ahead.

**Planted defects (K).** Each is made deterministically from a first-seed run A render of duration
d. "Snapped" means moved to the centre of the quietest 20 ms frame within ±150 ms. Fades and
crossfades are linear.

| Kind | Edit | Signature |
|---|---|---|
| `truncate_tail` | keep [0, 0.70·d], snapped, with a 50 ms fade-out | more expected words missing at the end than in the clean render |
| `insert_gap` | insert 3.00 s of digital silence at 0.5·d, snapped | a new gap between words of 2.0 s or more |
| `drop_span` | remove [0.4·d, 0.4·d + 0.8 s], both ends snapped, with a 10 ms crossfade | more deletions in the middle |
| `repeat_span` | repeat [0.3·d, 0.3·d + 1.2 s], snapped, straight after itself, with 10 ms crossfades | more insertions |

`drop_span` and `repeat_span` are made only for renders of 3 s or more, which gives about 36 items.

**Window 1 is done** (PLAN §15 M0) when `parity_smoke` passes; the golden set is recorded with its
tolerances; `nq_placement` is set from the rule (R1 counts); the determinism class and capability
results are in the manifest; each host's RAM at its loading peak and at rest is recorded; and the
fixtures are committed.

### 17.5 Window 2: engine spikes

(PLAN §15 M0, §19.11) A spike answers one question: does this engine run on this card, and at
what cost? Full integration is M4's.

**Before the window**, with no GPU:
1. Build `chatterbox-v3`, `qwen3tts`, `voxcpm2` and `zonos3` (§14.1, §14.5). First read each
   upstream's install scripts, build hooks and, for ZONOS3, `serve.sh` and `env.sh`, and list them
   in `reviewed` (PLAN §2 rule 8).
2. Resolve `ab55923` to its full 40-hex commit (master, 2026-11-04) and record it; an ambiguous
   short id stops the build. Read `mtl_tts.py` at that commit to see whether `from_local` accepts
   `t3_model="v3"`.
3. Pin ZONOS3's code at the default branch's commit on the day the environment is built, recorded
   in `env.lock.json`, and build its ggml-CUDA server from the same commit with CMake, the CUDA 12.8
   toolkit (`/usr/local/cuda-12.8`), CUDA architecture 120 and at most 4 parallel jobs. Record the
   binary's SHA-256.
4. Write each spike script, `tools/spike/spike_<engine>.py`, from the pinned package's own
   documentation. It runs in its engine's environment with the host settings of §14.8, loads weights
   offline from the snapshot directory, and writes its result as JSON to the path given in
   `--result`.

**In the window**, one engine at a time, in this order, each behind the guard reporting idle and
under the real lease. `gpu_window.py` holds the lease and passes it on as §10 says; it samples
telemetry, and stops each process gracefully, never with a kill.

| Step | Engine and path | Load and call | Overrides tried, in order | In-window cap |
|---|---|---|---|---|
| `spike_chatterbox_v3` | `chatterbox-v3` in process | `ChatterboxMultilingualTTS` with `t3_model="v3"`: `from_local(<snapshot>, …)` if `ab55923` supports it, else `from_pretrained` offline (`refs/main` holds the pin); `language_id` `en`; `r01`; parity's settings; P01 split at sentence ends into pieces of at most 350 characters | none, then TF32 and the watermarker on CUDA as parity has them | 45 min |
| `spike_qwen3tts` | `qwen3tts`, Base, in process | loaded from the Base snapshot directory with `device_map="cuda:0"` and bfloat16; cloned from `r01`'s first two sentences with their exact text; `non_streaming_mode=True` (PLAN §7); torch seed, best effort; P01 in one call | none | 45 min |
| `spike_voxcpm2` | `voxcpm2` in process | loaded from its snapshot directory without the denoiser; "ultimate" cloning from `r01` with its transcript; its seed argument; P01 in pieces at sentence ends, as its documentation advises | none, then `optimize` off if it is on by default | 45 min |
| `spike_zonos3_cuda` | Zyphra's CUDA server on 127.0.0.1:8686 | started in its own process group through §8's start shim (the PDEATHSIG and ownership marker the sweep needs, §10), from the local snapshot, with JIT compiles at most 4 jobs and every compile cache under `<app home>/cache/zonos3/`; `--memory-ratio` at upstream's 0.5 on the otherwise idle card for the first start, then once more derived from the measured budget (PLAN §6 Rule 7); clone from `r01` | `FLA_TILELANG=0 ZONOS3_USE_TRAINING_SONIC_EXPERTS=0` (PLAN §7) from the start; then `--attn fi`, noting LACI needs `fa` | 2 h |
| `spike_zonos3_ggml` | the ggml-CUDA server on 127.0.0.1:8687 | the binary built beforehand, with the highest-precision GGUF that Zyphra's snapshot ships in `gguf/`; the same requests | none | 90 min |

For each engine: one warm-up render of `g01`, then `p01`.
- **Records:** whether CUDA works; first-start time, including any JIT compile; load time; RTF on
  `p01` after the warm-up (generation time ÷ audio duration, summed over pieces); peak VRAM, in
  process (`max_memory_reserved` plus the measured context overhead) for in-process engines, or the
  device-wide delta for the servers, with pre-allocated memory flagged; RAM at the loading peak
  (`VmHWM`, summed over a server's process group) and at rest (`VmRSS` after 60 s loaded and idle);
  every override used; and the outputs.
- **Caches:** `~/.cache`, `~/.nv` and `~/.triton` are listed before and after each spike. Anything
  new or changed there is a leak, and is recorded (§0 rule 2).
- **Stopping a server:** SIGTERM to its process group; wait until every descendant has exited and
  VRAM has settled; then release the lease (PLAN §6 Rule 7). One that won't exit is hung (§10).
- **ZONOS3's two paths:** both are spiked. If time runs out and the CUDA server works, the ggml
  spike is `not_run` and moves to M4. If the CUDA server is blocked, the ggml spike gets a third
  window if needed (PLAN §15).
- There is no Whisper co-hosting test, because there is one judge (PLAN §10). There is no Tier 2
  residency probe in M0: it starts in M4a, per real host pair (PLAN §6 Rule 2, §15 M4).

Estimate: 4–6 hours in the window, beside about a working day of preparation per ZONOS3 path and
half a day per other engine. The owner's part is the window itself.

### 17.6 Spike verdicts and records

| Verdict | When |
|---|---|
| `works` | the smoke test passes with the engine's stock settings in VoxPop's pinned environment: CUDA confirmed (the model's parameters are on CUDA and `torch.cuda.is_initialized()` is true after load; for a server, the device-wide delta is 500 MiB or more while it runs); `g01`'s output is finite, non-empty, at the declared native rate and at least 1 s long; `p01` is intelligible, with WER ≤ 0.15 by the M0 judge (§16.2, judged after the window); and no incident |
| `works_with_overrides` | the same, but only with at least one documented override: an environment variable, a flag, a patch, another attention backend or another torch. Each override is recorded with its reason |
| `blocked` | no path met the bar within the timebox. The blocker is documented |

*Decided here:* intelligibility at WER 0.15 or lower separates "runs" from "makes speech", while
leaving quality to M4 and M5; speed is recorded, never judged.

`Library\Lab\gpu-windows\<window id>\spikes\<engine>.json` (schema 1):

```json
{"schema": 1, "window_id": "20261214-w2", "engine": "zonos3", "path": "cuda_server",
 "env": "zonos3", "env_lock_sha256": "<sha256>",
 "source": {"repo": "https://github.com/Zyphra/ZONOS3-Mini", "commit": "<40 hex>"},
 "model_key": "zonos3-mini", "model_rev": "2921b8821772b0bd10a04456863d21abf9d2f283",
 "overrides": [{"name": "FLA_TILELANG", "value": "0", "why": "Hopper-only TileLang kernels on sm_120"}],
 "measurements": {"cuda_ok": true, "first_start_s": 412.0, "jit_s": 380.0, "load_s": 25.1,
                  "warmup_s": 3.2, "sample_rate": 44100,
                  "passage": {"key": "p01", "chars": 1121, "words": 201, "pieces": 1,
                              "audio_s": 78.4, "gen_s": 21.0, "rtf": 0.268, "wer": 0.03, "cer": 0.01},
                  "vram_peak_mb": 14820, "vram_method": "device_delta", "vram_preallocated": true,
                  "ram_load_peak_mb": 9120, "ram_steady_mb": 6310, "cache_leaks": []},
 "verdict": "works_with_overrides",
 "blocker": null,
 "timebox": {"budget_h": 8, "used_h": 5.5, "window_cap_min": 120, "window_used_min": 74},
 "evidence": ["library:Lab/gpu-windows/20261214-w2/spike_zonos3_cuda/p01.flac"]}
```

- `path`: `in_process`, `cuda_server` or `ggml_cuda`. `vram_method`: `in_process` or
  `device_delta`. A `blocked` spike's `blocker` is `{"symptom", "evidence", "tried", "next",
  "upstream"}`: what happened, the log or output that shows it, what was tried, the next thing to
  try, and any upstream issue.
- The research note gives each engine's verdict, its numbers and, for a blocker, the record's text.
  A blocked engine stays a documented blocker for M4 and doesn't hold up M0 (PLAN §15). Window 2 is
  done when every target engine has a verdict with its evidence (PLAN §15 M0).

**Timeboxes**

| Item | Preparation | In-window cap |
|---|---|---|
| `chatterbox-v3`, `qwen3tts`, `voxcpm2` | half a working day each | 45 min each |
| ZONOS3, CUDA server | about a day (PLAN §15) | 2 h |
| ZONOS3, ggml-CUDA | about a day | 90 min |

When a cap is reached, the step stops at its next safe point, never by a kill. Its state is `fail`
with reason `timebox`, and a spike's verdict is `blocked`, with "timebox reached" and what is left to
try.

### 17.7 The kit's probes and seeds

(PLAN §7 Notes: "`SPEC.md` defines the procedures and the per-take seed schedule") These run on the
parity engine in window 1 and on each engine in M4. On a paid engine every probe render is a paid
call, shown with its cost and run only with the owner's approval (PLAN §2 rule 7; §5; M4b).

**The seed schedule**, for every take of every engine:

```
seed = lo + (u64 mod (hi − lo + 1))
u64  = the first 8 bytes, big-endian, of SHA-256(UTF-8("<base_seed>:<key>:<attempt>"))
```
- `lo` and `hi` are the engine's seed range, from its `ParamSpec` (§8); parity's is
  0–4,294,967,295. An engine without a seed records the seed it was given, with the class
  `seed_ignored` (below).
- `base_seed`: the project's, minted at creation as 0–4,294,967,295 and stored with it (§12); for a
  Lab run or the golden set, the one in its manifest; for a probe, 0.
- `key`: the segment id, or a probe or Lab item key such as `golden/g05`; for the smoke test,
  `smoke`.
- `attempt`: 1 for the first render of that key; plus 1 for each NQ-driven re-render or "Perform
  again". An infrastructure re-dispatch of the same attempt reuses its seed (§10).
- *Decided here:* SHA-256 rather than Python's `hash()`, which is salted per process, so a seed is
  the same in every process and on every machine. The seed used is recorded on every take (§12).

**The determinism probe:**
- Renders: for each of K items and one or more seeds, r1 and r2 in one process; r3 and r4 in two
  fresh processes. Pairs SS_in = (r1, r2); SS_x = (r3, r4) and (r1, r3); DS = the same item with two
  seeds in one process. On the parity engine, the golden runs supply them (§15.10): the in-process
  repeats, A against B, and the seeds within A.
- *Identical:* the same number of samples, and every sample within 1 × 10⁻⁴.
- *Equivalent:* the same normalised transcript from the M0 judge, and |Δ duration| ≤ max(0.10 s, 3%
  of the duration).

| Class | When | What follows |
|---|---|---|
| `deterministic` | every SS and DS pair is identical: the seed does nothing | NQ failures go to Review, never to a retry (PLAN §10 item 8); the Lab renders each item once |
| `seed_reproducible` | every SS pair is equivalent or identical, and some DS pair isn't identical | retries take new seeds; a take can be re-rendered from its recorded seed |
| `seeded_not_reproducible` | the engine takes a seed, and some SS pair isn't equivalent | retries vary; a take can't be reproduced exactly |
| `seed_ignored` | the engine takes no seed, and its outputs aren't all identical | as above, and seeds are recorded only |

The class, its pairs and the judge used go in the capability manifest (§8). The retry limits that
follow are PLAN §9.5's (M1).

**The safe-length probe:**
- Items: pieces cut from two long texts at whole-sentence boundaries, at the cut closest to each
  nominal length; the actual length is recorded. For parity: `p01` from its start, and `p01` from
  its sixth sentence, at nominal 200, 350 and 500 characters, × 3 seeds.
- Failures, from the M0 judge's alignment: a *skip* is 10 or more consecutive deleted words; a
  *hallucination* is 20 or more consecutive substituted or inserted words; *catastrophic* is WER
  above 0.30.
- Safe length is the longest nominal length L at which failures(ℓ) ≤ failures(200) for every
  ℓ ≤ L. It is provisional until the long-form pilot confirms it (PLAN §13.5).
- M4 engines use nominal 200, 350, 500, 1,000 and 2,000 characters, on two texts of at least 2,000
  characters from the Lab's starter set.
- For parity the limit stays ChapterStream's 350 (PLAN §18). Nominal 1,000 and 2,000 are `not_run`,
  because they exceed the 1,000-token ceiling of about 40 s. If 350 fails more often than 200, the
  owner is told; the probe never changes the limit by itself.

**Capability tests** (PLAN §2 rule 10: a control appears only once a test shows a measurable
effect):
- Renders: for each control, 5 items × 2 seeds at three levels, low, default and high, with every
  other setting at its default.
- Metric by kind of control: pace (`cfg_weight`, rate controls): articulation rate, the expected
  words ÷ the time from the first word's start to the last word's end, and total duration. Pitch
  controls: median F0 in semitones (pYIN). Style (`exaggeration`): the standard deviation of F0 in
  semitones over voiced frames, and the energy range, the 90th minus the 10th percentile of frame
  RMS in dB over voiced frames. Pitch and energy are measured with librosa in `nq` (§14.1).
- Noise, for each metric: the median over items of |metric(seed 1) − metric(seed 2)| at the
  default level.
- **Measurable** when all hold:
  1. the sign of (high − low) is the same in at least 8 of the 10 item-and-seed pairs;
  2. |median(high − low)| ≥ 2 × the noise and ≥ the minimum effect: 5% for articulation rate and
     duration; 1.0 semitone for median F0; 10% for F0 spread; 1.0 dB for energy range;
  3. for a style control, the owner also picks the more expressive of each low/high pair, blind and
     in random order, correctly in at least 9 of 10 pairs (one-sided p ≈ 0.011).
- Not measurable: the control stays hidden and is refused by the API (§6), with the evidence in the
  manifest (§8).
- *Decided here:* these thresholds ask for an effect larger than both the engine's own variation
  and what a listener would miss, and confirm style by ear as PLAN §2 rule 10's example implies.

**Served engines** also record wall-clock time per request and the device-wide VRAM delta measured
with the server alone on the card, with pre-allocated memory flagged (PLAN §7 Notes, §13.2).

### 17.8 Tests of the window tooling

T0, on fakes (§9): `gpu_window.py run` refuses without the go-ahead flag, with a different window's
id, in fake mode, with a test lease directory, and when a fake guard reports the card shared. A plan
on fake hosts produces the evidence tree, `window.json`'s step states, and `not_run` with reasons
for the steps after an injected `cuda` fault. The planted-defect generator gives the same bytes for
the same input. The decision rule (§16.8), the golden tolerances and the regression rule (§15.10),
the determinism classes, the safe-length rule and the capability rule are each tested on synthetic
data, including a case for every outcome.

## 18. Studio shell

The look, the basic controls and the parts of the window every room shares: design tokens, the two
fonts, the app icon and splash, the primitives, the status chip, the Settings drawer, and the gallery
page the owner signs off. It comes from PLAN §4 (the experience) and PLAN §15 M0 ("Studio shell").
M0 builds everything here that is untagged and shows it on the gallery; heavier parts arrive with the
M1 screens that use them. Every screen follows these rules from its first version (PLAN §4).

### 18.1 Scope and milestones

| Part | M0 builds (shown on the gallery) | Arrives later |
|---|---|---|
| Tokens | colour, type, space, radius, elevation, layers, motion and reduced motion (§18.3) | — |
| Fonts | Inter (variable, roman and italic) and JetBrains Mono (400, 500), vendored (§18.4) | — |
| Icon and splash | `setup/make_icon.py` (ICO, PNG, SVG), the favicon, the launcher splash (§18.5) | — |
| UI icons | the M0 set (§18.5.5) | more with each screen |
| Shell | top bar with the Booth tab, status chip, Messages and Settings; session screens; toasts and the message log; window title; one keyboard handler (§18.6, §18.10) | room tabs as rooms land (Booth and Voices M1a, Projects M1b, Lab M4a); Search, Ctrl+K (M1b); breadcrumb and rail (M1b); first-run checklist, empty rooms and Continue card (M1); Chrome notifications (M1b); keyboard help (M1) |
| Booth | the M0 preview: one line end to end on fake workers (§18.6.6) | the Booth (M1a) replaces it |
| Primitives | buttons, fields, segmented control, slider, switch, checkbox, modal and confirm dialogs, popovers, drawer, badges, progress, meter, timecode, toasts, empty and load-failed states, the ON AIR tally (unwired) (§18.7) | waveform with markers and take card (M1a); virtual list (M1b); Engine room controls from `ParamSpec` (M1a, §18.7.4); VU meter, recorder, ON AIR wiring and teleprompter (M3); listening controls (M4a) |
| Status chip | every state tagged M0; the popover's work, GPU memory, lease, checker and incident blocks (§18.8) | run wording and mastering (M1b); quiet room (M3); spend block (M2, M4b) |
| Settings drawer | the frame; Engines (health, licence), Paths (read-only), General, Advanced › GPU, About (§18.9) | the sections tagged in §18.9.2 |
| Gallery | `gallery.html`, the shooter's sign-off pack, the owner's sign-off (§18.11) | the M1 walkthrough (PLAN §15 M1) reuses the shooter |

### 18.2 Stack, files and global rules

- **Stack** (LyreBird SPEC §17, kept): React 19, Vite, TypeScript, Tailwind v4 (`@tailwindcss/vite`)
  and zustand. No other runtime UI library: no component kit, icon library, CSS-in-JS or animation
  library. No font comes from a CDN or an npm font package (§18.4).
- **Browser.** The installed Chrome only, as the launcher's `--app` window (§4); never Edge. Minimum
  Chrome 129, for CSS anchor positioning under its current names (`position-area`,
  `position-try-fallbacks`, which LyreBird's CSS already uses) and the Popover API; Chrome 157 was
  installed on 2026-12-08. Vite's `build.target` is `chrome129` (LyreBird `ui/vite.config.ts:32`
  says `chrome120`).
- **One theme, dark.** `<html lang="en-GB">` and `<meta name="color-scheme" content="dark">`.
  *Decided here:* no light theme (the reuse note's §3.8 offered one), because PLAN §3 and §4.1 ask for
  a dark studio and one theme halves the contrast checks.
- **Window.** Designed at 1440×900 CSS px (the launcher opens 1440×920, §4); usable without
  horizontal scrolling down to 1280×720.
- **Words.** British English in sentence case; no all-caps labels except the ON AIR tally. The UI uses
  the studio words of §1.1.5, never the code names.
- **Files** (inside `ui/`, whose place in the repo is §2's):

```
ui/index.html, ui/gallery.html       the two entries (§18.11)
ui/public/voxpop.svg                 generated by setup/make_icon.py and committed (§18.5)
ui/public/voxpop-small.svg
ui/src/index.css                     tokens, base styles, component layer (§18.3)
ui/src/assets/fonts/                 vendored fonts and fonts.lock.json (§18.4)
ui/src/kit/                          primitives (§18.7)
ui/src/shell/                        top bar, status chip and popover, Settings drawer,
                                     session screens, toasts and message log (§18.6, §18.8, §18.9)
ui/src/screens/booth/BoothPreview.tsx   M0's end-to-end screen (§18.6.6); replaced in M1a
ui/src/gallery/                      the gallery page and its fixtures (§18.11)
ui/src/lib/                          keyboard, motion, format, chip, tokens, appIcon, storage, notify
ui/mock/shoot.ts                     the sign-off pack (§18.11.3)
ui/tests/                            UI unit tests (`node --test`, no DOM)
```

- **Browser storage** (`lib/storage.ts`, LyreBird's, adapted): keys `voxpop.*` with no legacy
  migration (§1.1.1), only for conveniences such as the Booth's line draft; anything that must
  persist lives in the engine (LyreBird `ui/src/lib/storage.ts:1-6`).
- **Styling.** Tailwind utilities for layout; components in `@layer components` with the class prefix
  `vp-` and their variants in attributes (`data-variant`, `data-size`, `data-state`); custom
  properties outside Tailwind's theme namespaces take the prefix `--vp-`. No `.ts` or `.tsx` file
  contains a hex colour: code that needs a token reads it with `cssVar('--color-amber')` from
  `lib/tokens.ts` (test, §18.12).

### 18.3 Design tokens

All tokens live in `ui/src/index.css`, in Tailwind v4's `@theme static` block so the component layer
can read every variable (as LyreBird's does, `ui/src/index.css:17-67`), after resetting Tailwind's
defaults (`--color-*: initial`, `--text-*: initial`, `--radius-*: initial`, `--shadow-*: initial`).

#### 18.3.1 Colour

(PLAN §4.1: near-black graphite surfaces, crisp off-white type, one warm accent, amber; a red ON AIR
tally; teal for playback; otherwise green and red only for pass and fail.)

| Token | Value | Use |
|---|---|---|
| `--color-bg` | `#0E0F11` | window background |
| `--color-surface` | `#15171A` | top bar, panels, cards, list rows |
| `--color-raised` | `#1C1F23` | popovers, dialogs, the drawer, toasts |
| `--color-sunken` | `#0A0B0D` | fields, tracks, wells |
| `--color-hover` | `#252930` | hover fill on any surface |
| `--color-line` | `#2C3036` | hairlines and dividers (decorative) |
| `--color-line-strong` | `#6C727B` | control borders: fields, checkbox, switch track, secondary buttons |
| `--color-ink` | `#ECEAE5` | primary text and icons |
| `--color-ink-2` | `#A6AAB1` | secondary text, labels, secondary figures |
| `--color-ink-3` | `#8E939B` | hints, placeholders, disabled labels |
| `--color-amber` | `#F2A93B` | the accent (rule 1) and the focus ring |
| `--color-amber-hover` | `#F5B85A` | hover on amber fills |
| `--color-amber-ink` | `#1A1206` | text and icons on amber |
| `--color-teal` | `#2FBFC4` | playback (rule 2) |
| `--color-teal-hover` | `#4CCDD1` | hover on teal fills |
| `--color-teal-ink` | `#04191B` | text and icons on teal |
| `--color-pass` | `#62C26E` | pass (rule 3) |
| `--color-fail` | `#F2665F` | fail (rule 4) |
| `--color-fail-ink` | `#2A0605` | text on a `fail` fill (the unseen-errors count) |
| `--color-onair` | `#D92B22` | the lit ON AIR tally |
| `--color-onair-ink` | `#FFFFFF` | text on the lit tally |
| `--color-onair-off` | `#3A1D1B` | the unlit tally |
| `--color-backdrop` | `rgb(5 6 8 / 0.64)` | modal dialog backdrop |
| `--color-amber-wash`, `--color-teal-wash`, `--color-pass-wash`, `--color-fail-wash` | `color-mix(in srgb, var(--color-<tone>) 14%, transparent)` | badge fills, the selected row (amber), the playing row (teal) |

Text selection is `color-mix(in srgb, var(--color-amber) 35%, transparent)` behind `ink`.

Rules:
1. **Amber** is the only accent and means "act or look here": the primary button, the focus ring,
   the selected tab and row, a switch or slider that is on, progress fills, the chip's working and
   waiting dots, the Listen verdict, VoxPop's share of a memory meter and "Testing only". Never
   decoration.
2. **Teal** means playback, only: a play button while playing, the playing row, and from M1 the
   playhead, the played part of a waveform and the line being heard.
3. **Green** (`pass`) means pass, only: the Pass verdict and a passed check (§1.5.4).
4. **Red** (`fail`) means fail, with two named exceptions: the ON AIR tally, which has its own
   tokens, and the label and border of a `danger` button, which is always behind a confirmation.
   *Decided here:* a destructive or GPU-risky action (Stop a hung engine, Proceed beside another app)
   needs a risk signal, and red only on its label keeps the screen calm.
5. `not_run` and `not_measurable` are neutral with a dashed border and are never green (§0 rule 3).
6. Colour never carries meaning alone: every tone has a word and an icon or line style (§18.10).
7. Text on a wash is `ink` or `ink-2`, never `ink-3`.
8. *Decided here:* teal (hue 182°) and pass green (hue 128°) are 54° apart, because a play button
   and a Pass badge sit side by side on every take row.

Contrast (WCAG 2.2 AA: text 4.5:1; control boundaries, the focus ring and meaningful icons 3:1),
computed on 2026-12-08:

| Pair | Lowest ratio over `bg`, `surface`, `raised`, `sunken`, `hover` | Needs |
|---|---|---|
| `ink` | 12.1 | 4.5 |
| `ink-2` | 6.2 | 4.5 |
| `ink-3` | 4.7 | 4.5 |
| `amber`, `teal`, `pass` as text or icon | 6.5 | 4.5 |
| `fail` as text | 4.7 | 4.5 |
| `line-strong` (control borders) | 3.0 | 3.0 |
| `amber-ink` on `amber`; `teal-ink` on `teal`; `fail-ink` on `fail` | 9.3; 8.1; 6.1 | 4.5 |
| `onair-ink` on `onair`; `onair` against `surface` | 4.9; 3.7 | 4.5; 3.0 |
| `ink`, `ink-2` on any wash over `surface` or `raised` | 5.4 | 4.5 |
| a tone's icon on its own wash over `surface` or `raised` | 4.4 | 3.0 |

`ui/tests/tokens.test.ts` reads the `@theme` block, blends the washes over `surface` and `raised`,
and fails if any pair is under its threshold, if a token in this table is missing, or if a
`--color-*` token exists that this table doesn't list.

#### 18.3.2 Type

- `--font-sans`: `'Inter', 'Segoe UI Variable Text', 'Segoe UI', system-ui, sans-serif`, for all UI
  text.
- `--font-mono`: `'JetBrains Mono', Consolas, ui-monospace, monospace`, for timecodes (PLAN §4.1) and
  machine values: ids, hashes, revisions, paths and versions. *Decided here:* mono for machine values
  too, so they line up and keep 0/O and 1/l apart.

| Token | Size / line height | Use |
|---|---|---|
| `--text-xs` | 12 / 16 px | badges, captions, timestamps |
| `--text-sm` | 13 / 18 px | the chip, hints, secondary text, table cells |
| `--text-md` | 14 / 20 px | body and controls (the default) |
| `--text-lg` | 16 / 24 px | reading text: lines and manuscript (M1) |
| `--text-xl` | 20 / 28 px | section and dialog titles |
| `--text-2xl` | 24 / 32 px | room titles |
| `--text-3xl` | 32 / 40 px | empty-state and session-screen headlines |

- Weights 400, 500 (labels, buttons, tabs) and 600 (titles), nothing else. Italic only for text that
  is italic in its source (manuscript emphasis, M1). `font-synthesis: none` everywhere.
- Every figure that changes or lines up (counts, GB, percentages, the chip, meters, tables) uses
  `font-variant-numeric: tabular-nums`.
- No letter spacing except the tally (+0.08em). Nothing smaller than 12 px.

#### 18.3.3 Space, size, radius, elevation and layers

- **Spacing:** Tailwind's `--spacing: 4px`; only steps 1, 2, 3, 4, 6, 8, 12 and 16 (4–64 px) are used.
  Page padding 24, between sections 32, between fields 16, inline gaps 8.
- **Heights:** controls `sm` 28, `md` 32 (default), `lg` 40; the top bar 48; list rows 40 (dense 32).
  Every pointer target is at least 24×24 px.
- **Radius:** `--radius-sm` 4 px (badges, checkbox, key caps), `--radius-md` 6 px (buttons, fields,
  segmented, toasts), `--radius-lg` 10 px (cards, popovers, dialogs, session card),
  `--radius-full` 9999px (chip, switch, pills, tally).
- **Elevation:** a surface gets lighter as it rises (`bg` → `surface` → `raised`). Popovers, dialogs,
  the drawer and toasts also take `--shadow-raised`: `0 8px 24px rgb(0 0 0 / 0.48), 0 0 0 1px
  var(--color-line)`. Nothing else has a shadow.
- **Layers:** the page 0; the drawer 30 (`--vp-z-drawer`); toasts 40 (`--vp-z-toasts`). Popovers and
  modal dialogs live in the browser's top layer, above all of these.
- **Icons:** 16 px in `sm` and `md` controls, 20 px in `lg` controls and the top bar.

#### 18.3.4 Motion and reduced motion

(PLAN §4.1: "subtle motion".)

| Token | Value | Use |
|---|---|---|
| `--vp-dur-press` | 80ms | press feedback |
| `--vp-dur-fast` | 140ms | hover, focus, exits |
| `--vp-dur-enter` | 200ms | popover, dialog, drawer and toast entrances |
| `--vp-dur-pulse` | 1600ms | the chip's working dot (loop) |
| `--vp-dur-indeterminate` | 1400ms | indeterminate progress (loop) |
| `--vp-dur-spin` | 900ms | spinner (loop) |
| `--ease-out` | `cubic-bezier(0.2, 0, 0, 1)` | entrances |
| `--ease-in` | `cubic-bezier(0.4, 0, 1, 1)` | exits |
| `--ease-in-out` | `cubic-bezier(0.4, 0, 0.2, 1)` | loops |

1. Only opacity, transform, colour and background colour animate. An entrance moves at most 8 px (the
   drawer 16 px).
2. The three loops above are the only ones, and none runs while VoxPop is idle.
3. Nothing flashes more than three times a second (WCAG 2.3.1).
4. Reduced motion is on when the OS asks (`prefers-reduced-motion: reduce`, which Chrome takes from
   Windows' "Animation effects") or the setting `reduce_motion` is true. `lib/motion.ts` (LyreBird's,
   kept) mirrors the result onto `<html data-motion="reduce">` or `"full"` (LyreBird
   `ui/src/App.tsx:24-30`), and Tailwind's `reduced:` variant keys on it (LyreBird
   `ui/src/index.css:14-15`).
5. Under `data-motion="reduce"` every animation and transition is off (LyreBird
   `ui/src/index.css:567-573`): the working dot is steady, indeterminate progress is a static bar at
   40% amber, the spinner is a static arc, entrances appear at once, and `scroll-behavior` is
   `auto`.
6. Information never depends on motion. A playhead (M1) still moves under reduced motion, because its
   position is information.

#### 18.3.5 The same colours outside the browser

- The launcher's `Palette` (C#, §4) holds `Bg`, `Surface`, `Raised`, `Line`, `Ink`, `Ink2`, `Ink3`,
  `Amber` and `Fail` with the values above.
- `setup/make_icon.py` uses `bg`, `ink` and `amber` with the values above (§18.5.1).
- `engine/tests/test_palette.py` (T0) reads `ui/src/index.css`, `launcher/VoxPop.cs` and
  `setup/make_icon.py` and fails if a shared value differs.

### 18.4 Fonts

(PLAN §4.1: Inter for UI type, JetBrains Mono for timecodes, both SIL OFL and vendored.)

| Family | Files in `ui/src/assets/fonts/` | Taken from | Licence |
|---|---|---|---|
| Inter | `inter/InterVariable.woff2`, `inter/InterVariable-Italic.woff2` | the official release archive (github.com/rsms/inter/releases), its `web/` folder | SIL OFL 1.1, `inter/OFL.txt`: the archive's `LICENSE.txt`, verbatim |
| JetBrains Mono | `jetbrains-mono/JetBrainsMono-Regular.woff2`, `jetbrains-mono/JetBrainsMono-Medium.woff2` | the official release archive (github.com/JetBrains/JetBrainsMono/releases), its `fonts/webfonts/` folder | SIL OFL 1.1, `jetbrains-mono/OFL.txt`: the archive's `OFL.txt`, verbatim |

- *Decided here:* files from the upstream releases rather than the `@fontsource` packages the review
  offered (`docs/research/2026-12-08-plan-review.md` §5.1 item 16), because PLAN §4.1 says vendored,
  §0 rule 9 wants the official source pinned by hash, and `.gitattributes` already marks `*.woff2`
  binary.
- **Version:** the latest stable release on the day they're vendored. The newest known when this was
  written are Inter 4.1 and JetBrains Mono 2.304; the implementer confirms them on the release pages
  and records what was used.
- **Unmodified:** no subsetting, renaming or conversion, so the hashes match the release and the OFL's
  Reserved Font Name clause never applies.
- **Lock** `ui/src/assets/fonts/fonts.lock.json` (schema 1, §1.6):

```json
{
  "schema": 1,
  "fonts": [
    {
      "family": "Inter",
      "version": "4.1",
      "archive_url": "https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip",
      "archive_sha256": "<64 hex>",
      "licence": "OFL-1.1",
      "licence_file": "inter/OFL.txt",
      "files": [
        {"path": "inter/InterVariable.woff2", "archive_path": "web/InterVariable.woff2",
         "bytes": 0, "sha256": "<64 hex>"}
      ]
    }
  ]
}
```

- **Declarations** in `index.css`; `font-display: block`, because the files are local and load in
  milliseconds, so the window never paints a fallback first (*decided here*):

```css
@font-face { font-family: 'Inter'; font-style: normal; font-weight: 100 900; font-display: block;
  src: url('./assets/fonts/inter/InterVariable.woff2') format('woff2'); }
@font-face { font-family: 'Inter'; font-style: italic; font-weight: 100 900; font-display: block;
  src: url('./assets/fonts/inter/InterVariable-Italic.woff2') format('woff2'); }
@font-face { font-family: 'JetBrains Mono'; font-style: normal; font-weight: 400; font-display: block;
  src: url('./assets/fonts/jetbrains-mono/JetBrainsMono-Regular.woff2') format('woff2'); }
@font-face { font-family: 'JetBrains Mono'; font-style: normal; font-weight: 500; font-display: block;
  src: url('./assets/fonts/jetbrains-mono/JetBrainsMono-Medium.woff2') format('woff2'); }
```

- **Nothing else:** Press Start 2P, VT323 and their `@fontsource` packages go (LyreBird
  `ui/package.json`, `ui/src/main.tsx:1-3`); no remote font URL appears anywhere in `ui/`.
- **Licences** reach the owner through THIRD_PARTY_NOTICES (§2), whose generator reads
  `fonts.lock.json` as well as the npm and uv locks, and through Settings › About (§18.9.3).
- **Tests:** `ui/tests/fonts.test.ts` checks every file's size and SHA-256 against the lock, that each
  licence file contains `SIL Open Font License, Version 1.1`, and that the `@font-face` URLs name
  exactly the lock's files; the e2e test (§9) checks that all four faces in `document.fonts` are
  `loaded` and that the body's computed font family starts with `Inter`; a build check finds no
  `http://` or `https://` URL in `ui/dist`'s CSS.

### 18.5 App icon, favicon, splash and UI icons

#### 18.5.1 The mark

PLAN §4.1: a round pop filter in front of a microphone capsule, drawn in code. Geometry is in a
256-unit square, origin top left, y down, drawn in table order. Three detail tiers keep small sizes
legible: **A** for frames of 64 px and more, **B** for 32–48 px, **C** for 16–24 px.

| Element | Geometry (design units) | Fill | Tiers |
|---|---|---|---|
| Tile | rounded square (8,8)–(248,248), radius 56 | vertical gradient `#262A30` → `#111316`, with a 2-unit inner edge of white at 6% | all |
| Capsule | stadium (140,40)–(212,176), fully round ends | vertical gradient `#ECEAE5` (`ink`) → `#BDB9B1` | all |
| Grille | slots 40×6, radius 3, centred on x 176, at y 70, 86, 102, 118, 134; `#2B2F35` | — | A: five slots; B: three (y 86, 102, 118), 8 units tall; C: none |
| Stand | neck (168,176)–(184,204); base (144,204)–(208,216), radius 6; `#8D9199` | — | A, B |
| Filter ring | circle centre (100,140), outer radius 76, ring 12 units wide | `#F2A93B` (`amber`) | A: ring 12; B: ring 16; C: outer radius 84, ring 26 |
| Filter screen | the disc inside the ring | `#0E0F11` (`bg`) at 72% (C: 85%), so the capsule shows faintly through it | all |
| Mesh | lines at +45° and −45°, 10 units apart, 1.5 units wide, clipped to the screen | `ink` at 16% | A |

The numbers are v1. The owner may change them at sign-off (§18.11.4), and this table then changes
with them.

#### 18.5.2 `setup/make_icon.py`

§4.13 owns the script's place in the build, its default output, its frames (16, 20, 24, 32, 40, 48,
64, 128 and 256 px; DIBs below 128 px, PNG from 128 px) and its determinism test. This section owns
the drawing and adds the SVG and sign-off options. It keeps LyreBird's standard-library PNG and ICO
encoders and atomic write (LyreBird `setup/make_icon.py:289-363`) and replaces the pixel art and its
rasteriser (`:37-288`).

- **Rendering.** Each frame is drawn at its own size from the table's shapes, with 4×4 supersampling
  (§4.13): a pixel's coverage of a shape is the share of its 16 sample points inside it, and layers
  composite source-over in sRGB, in table order. Only `+`, `−`, `×`, `÷` and `math.sqrt` are used,
  so the output bytes are the same on every machine with Python 3.10 or later.
- **SVGs:** `viewBox="0 0 256 256"`, the same shapes in the same order with `linearGradient`,
  `clipPath` and `path`, numbers with at most two decimals and fixed ids, so each file is
  deterministic. `voxpop.svg` is tier A and `voxpop-small.svg` tier C.

```
python setup/make_icon.py [OUT_DIR] [--svg-dir DIR] [--frames] [--check]
```

| Argument | Default | Effect |
|---|---|---|
| `OUT_DIR` | `<repo>/assets/generated` (git-ignored; §2, §4.13) | writes `voxpop.ico` and `voxpop-256.png` |
| `--svg-dir DIR` | none | also writes `voxpop.svg` and `voxpop-small.svg` into DIR. Run by hand with `ui/public` when the drawing changes, and the two files are committed |
| `--frames` | off | also writes `voxpop-<size>.png` for every frame into `OUT_DIR`, for the sign-off pack |
| `--check` | off | writes nothing; with `--svg-dir`, exits 1 if a committed SVG differs by a byte from what it would write; always exits 1 if a frame fails validation |

- **Validation** on every run: each frame is N×N; its four corner pixels have alpha 0 and its centre
  pixel alpha 255; tier C frames contain amber pixels.
- Exit 0 on success, 1 on failure (`make_icon: error: <reason>` on stderr), 2 on a usage error. One
  stdout line per file: `make_icon: wrote <path> (<bytes> bytes)`. It imports only the standard
  library.
- *Decided here:* the SVGs are committed and a T0 test runs
  `make_icon.py --check --svg-dir ui/public`, so `npm run build` never depends on Python having run
  first, and §4.13's build still writes only `assets\generated\`.

#### 18.5.3 The icon in the UI and on Windows

| Where | What |
|---|---|
| Favicon | `<link rel="icon" type="image/svg+xml" href="/voxpop-small.svg">` in both entries; replaces LyreBird's canvas favicon (`ui/src/pixel/favicon.ts`) |
| Top bar | `voxpop-small.svg` at 20 px, decorative (`alt=""`), beside the word "VoxPop" |
| Session screens | `voxpop.svg` at 48 px |
| Chrome notifications (M1b) | `lib/appIcon.ts` draws `voxpop.svg` onto a 128 px canvas once and caches the PNG data URL |
| Launcher, tray, shortcut | `voxpop.ico`, embedded as the Win32 icon and as a resource; the tray takes the frame for `SystemInformation.SmallIconSize` (LyreBird `launcher/LyreBird.cs:3089-3095`; §4) |

#### 18.5.4 The splash

The launcher's start and restart splash. §4 decides when it shows and which status texts it gives;
this fixes its look. It replaces LyreBird's pixel `Palette`, `PixelFont` and `SplashForm`
(`launcher/LyreBird.cs:2599-2904`).

| Item | Position (px at 96 DPI) | Look |
|---|---|---|
| Window | 480×200, borderless, centred, shown in the taskbar | `Surface` with a 1 px `Line` border; rounded corners through `DwmSetWindowAttribute(DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND)`, square if that call fails |
| Icon | 96×96 at (28, 52) | the ICO's 96 px frame (its 128 px frame, scaled down, above 100%) |
| Wordmark | "VoxPop", x 148, top 44 | Segoe UI Semibold 28 px, `Ink` |
| Tagline | "Voice studio", x 148, top 82 | Segoe UI 13 px, `Ink2` |
| Status | x 148, top 116 | Segoe UI 14 px, `Ink`; sentence case, at most 40 characters ("Starting the engine…") |
| Elapsed | right-aligned to x 452, top 116 | Consolas 14 px, `Ink2`, `m:ss` |
| Progress | track from x 148 to 452, top 146, 2 px tall | track `Line`; a 72 px `Amber` segment sweeps left to right every 1.6 s |
| Hint | x 28, top 172 | Segoe UI 12 px, `Ink3`; optional, from §4 |
| Cancel hint | right-aligned to x 452, top 172 | "Esc to cancel", Segoe UI 12 px, `Ink3` |
| Fake badge | top right, 16 px in | "Fake workers", Segoe UI 11 px, `Ink2`, dashed 1 px `Line` border, fully rounded; only when the engine runs with `--fake` |

- **Scaling:** every size × (system DPI ÷ 96), at any factor, drawn anti-aliased
  (`SmoothingMode.AntiAlias`, `TextRenderingHint.ClearTypeGridFit`). LyreBird's `SetProcessDPIAware`
  stays (`LyreBird.cs:107`).
- **Motion:** 20 frames a second while the sweep runs. When Windows' animation effects are off
  (`SystemParametersInfo(SPI_GETCLIENTAREAANIMATION)` returns false), the track is drawn full width in
  `Amber` at 40% and doesn't move; the elapsed time still ticks each second.
- Esc or Alt+F4 asks to cancel the start, as LyreBird's splash does (`LyreBird.cs:2799-2817`).
- *Decided here:* Segoe UI rather than Inter, because GDI+ can't load woff2, Segoe UI is Windows' own
  face, and the splash is up for seconds; Consolas because Cascadia Mono isn't installed here.
- **`--render-splash <dir>`**, a launcher option in §4's table, draws the splash into PNGs without
  starting anything, then exits 0: `splash-100.png` (scale 1.0), `splash-150.png` (1.5),
  `splash-fake-100.png` and `splash-reduced-100.png`, all with "Starting the engine…", elapsed `0:12`
  and the sweep at 40%. It feeds the sign-off pack (§18.11.3).

#### 18.5.5 UI icons

- An own set in `ui/src/kit/icons.ts`, drawn in code like the app icon (PLAN §4.1): 24-unit viewBox,
  stroked paths in `currentColor`, stroke 1.75 at 20 px, round caps and joins. `kit/Icon.tsx` renders
  one as inline SVG, `aria-hidden` unless it has a `title`. *Decided here:* no icon library, so
  nothing is added to the stack.
- M0 set: `play`, `pause`, `stop`, `close`, `check`, `cross`, `minus`, `plus`, `warning`, `info`,
  `chevron-down`, `chevron-right`, `settings`, `search`, `mic`, `headphones`, `retry`, `reset`,
  `folder`, `copy`, `external`, `more`, `gpu`, `clock`, `messages`, `keyboard`.
- `ui/tests/icons.test.ts`: every name has path data that uses only absolute commands
  (`M L H V C Q A Z`) with every number between 0 and 24.

### 18.6 The shell

#### 18.6.1 Top bar

48 px tall, `surface`, with a `line` hairline below. From left to right:

| Part | M0 | Later |
|---|---|---|
| `voxpop-small.svg` at 20 px and "VoxPop" (600, 15 px, `ink`) | yes | |
| Room tabs, a `tablist` labelled "Rooms" | Booth only | Voices (M1a), Projects (M1b), Lab (M4a), as each lands |
| Breadcrumb, `project ▸ step` | | M1b |
| Search button, "Search (Ctrl+K)" | | M1b |
| Status chip (§18.8) | yes | |
| Messages button: opens the message log; shows the unseen-error count | yes | |
| Settings button (gear): opens the drawer (§18.9) | yes | |

Tabs are `quiet` buttons: the selected one in `ink` with a 2 px amber underline, the others `ink-2`.
They use a roving tabindex: Left and Right move and select, wrapping, and Home and End jump (LyreBird
`ui/src/components/Header.tsx:35-43`). Rooms stay mounted while hidden (the `hidden` attribute), so
drafts and scroll positions survive (LyreBird `ui/src/App.tsx:44-52`).

#### 18.6.2 Routing

Rooms are hash routes, as LyreBird's tabs are (`ui/src/state/ui.ts`): `#/booth`, `#/voices`,
`#/projects`, `#/lab`. A missing or unknown hash opens `#/booth`. The launcher's `#k=<nonce>` fragment
is removed before routing (§5). The drawer and popovers aren't routes. Tab switches use
`history.replaceState`, so they don't pile up history entries.

#### 18.6.3 Window title

Taken from the chip (§18.8), so the taskbar shows progress and problems (LyreBird
`ui/src/App.tsx:32-42`):

| Chip | `document.title` |
|---|---|
| tone `alert` | `Needs you · VoxPop` |
| state `working` with `progress` | `<floor(done ÷ total × 100)>% · VoxPop` |
| state `paused` | `Paused · VoxPop` |
| anything else | `VoxPop` |

#### 18.6.4 Session screens

Full-window screens shown instead of the shell while there is no usable session or engine (LyreBird
`ui/src/components/SessionScreen.tsx`, restyled). When each appears is §5's.

| Screen | Title | Body | Action |
|---|---|---|---|
| `booting` | "Loading", with a spinner | — | — |
| `no-session` | "Open VoxPop from its desktop icon" | "This window has no session with the engine." "Start VoxPop from the desktop icon, or from the tray menu (Open VoxPop), and it opens a signed-in window for you." | "Reload this window" |
| `expired` | "Session ended" | "The engine no longer accepts this window, usually because it restarted." "Reopen VoxPop from the desktop icon or the tray menu. Your work is safe." | "Reload this window" |
| `unreachable` | "Can't reach the engine" | "The VoxPop engine isn't answering. If you quit it from the tray, start it again from the desktop icon." "Retrying every 4 s." (LyreBird `ui/src/state/bootstrap.ts:17`) | "Retry now" |

Look: a centred `raised` card, at most 560 px wide, radius `lg`; `voxpop.svg` at 48 px and the
wordmark; the title in `--text-xl` 600; the engine's reason, when there is one, in a `sunken` well in
mono 13 px.

#### 18.6.5 Toasts, the message log and notifications

- **Toasts** (LyreBird `ui/src/components/Toasts.tsx` and `ui/src/state/toasts.ts`, kept and
  restyled): levels `info`, `success`, `warn` and `error`; at most 5 visible, bottom right, 16 px in;
  each leaves after 5, 5, 9 or 14 s (LyreBird `toasts.ts:33-35`); `error` toasts have `role="alert"`,
  the rest `role="status"`, inside an `aria-live="polite"` container; each has a close button and at
  most two actions. Each level has a 3 px bar and icon: `ink-3` (info), `pass` (success), `amber`
  (warn), `fail` (error).
- **Message log.** Every toast is also kept in the log, newest first, the last 100, so nothing that
  fades is lost (§0 rule 3). *Decided here:* the log is a popover anchored to the Messages button
  (LyreBird used a fixed panel above its bottom status bar, which VoxPop doesn't have). The button
  shows the number of unseen errors (`9+` above nine) in a `fail` pill with `fail-ink` text; opening
  the log marks them seen.
- The engine's `notice` events (§7) become toasts; the UI never adds a second toast for the same
  notice.
- **Windows notifications, one per event.** The tray raises §10's notices (incidents, a paused GPU
  lane, a wedged GPU) through the launcher (§4). The UI raises Chrome notifications (LyreBird
  `ui/src/lib/notify.ts`, adapted) only for events §10 doesn't cover (finished runs and the overnight
  summary, PLAN §4.4), only while the window is hidden, with `tag` set to the event's id so a repeat
  replaces it. *Decided here:* Chrome notifications arrive with the render queue in M1b, since M0 has
  no runs and the tray already covers M0's incidents.
- No modal ever opens for a notification (LyreBird `ui/src/pixel/Overlay.tsx:22`).

#### 18.6.6 The M0 Booth preview

PLAN §15 M0's slice ends "shown and played in the UI". `screens/booth/BoothPreview.tsx` is the only
room in M0, and the Booth replaces it in M1a.

- **Voice:** a Select of the voices §6 lists. In fake mode §9 provides at least one. With none, the
  room shows an EmptyState, "No voices yet" / "The first voice can be added in M1.", and no Perform
  button.
- **Line:** a TextArea labelled "Line" with a counter `{n} / {limit}`, counting code points after NFC
  (§1.4.1). The limit is the engine's per-call limit as §6 reports it (350 characters for the parity
  engine, §15). Over the limit the field is `aria-invalid`, the counter turns `fail`, and Perform is
  disabled with the reason in its title.
- **Perform:** the primary button (Ctrl+Enter, also while typing in the line) sends §6's perform-line
  request. A refusal shows the API's `message` (§1.5.1) under the field.
- **Takes,** newest first, one row each; the selected row has `aria-current="true"` and an
  `amber-wash` fill, the playing row a `teal-wash` fill:

| Part | Content |
|---|---|
| Name | "Take {n}" |
| Status | words for the work item's state (§12): "Waiting", "Performing", "Checking", "Cancelled", or "Failed: {reason}" in `fail`; nothing once done |
| Verdict | a VerdictBadge for the take's NQ check (§12, §16); "Not checked" until one exists |
| Length | Timecode with tenths (`0:04.2`) |
| Play | a PlayButton on the shared player (LyreBird `ui/src/audio/player.ts`, kept), playing the take through §6's audio route |
| Cancel | while Waiting or Performing (§6) |
| Details | a popover with the take's provenance (§12): engine; model and revision (8 hex); voice; seed; device; precision; environment lock (`env_lock_sha256`, 12 hex); recipe; audio format, rate and length; NQ judge, verdict and reason |

- **Test hooks:** each row has `data-take-id`, `data-take-status` (§12's state value) and
  `data-nq-verdict` (`pass`, `listen`, `retry`, `not_run` or `not_measurable`). §9's e2e test
  performs a line on fakes and plays it (PLAN §15 M0 "Done when").

### 18.7 Primitives

#### 18.7.1 The set

| Primitive | File | Rules | Origin |
|---|---|---|---|
| `Button` | `kit/Button.tsx` | `<button type="button">` unless told otherwise; variants `primary`, `secondary`, `quiet`, `danger`; sizes `sm`, `md`, `lg`; `busy` disables it, sets `aria-busy` and swaps the icon for a spinner; `pressed` sets `aria-pressed`; `note` and `shortcut` as §18.7.2 | LyreBird `ui/src/pixel/Button.tsx`: behaviour kept, look replaced |
| `IconButton` | same | `label` is required and becomes both `aria-label` and `title` | same |
| `PlayButton` | `kit/PlayButton.tsx` | a toggle with `aria-pressed`, labelled "Play {what}" or "Pause {what}"; `secondary` with a teal icon at rest, a `teal` fill with a `teal-ink` icon while playing | new |
| `Field` | `kit/Field.tsx` | a visible `<label>`; hint and error linked by `aria-describedby`; an `aside` slot for a readout or reset button | LyreBird `ui/src/pixel/controls.tsx:26-40` |
| `TextInput`, `TextArea`, `Select`, `NumberField`, `SearchField` | `kit/fields.tsx` | `sunken` fill, 1 px `line-strong` border, radius `md`, height `md`; when invalid, `aria-invalid`, a `fail` border and the message under the field; TextArea grows to 8 rows and counts code points; NumberField commits only valid values, on blur or Enter (LyreBird `controls.tsx:208-253`); Select is the native `<select>` | LyreBird `controls.tsx` |
| `Segmented` | `kit/Segmented.tsx` | a `radiogroup` of `radio` buttons with `aria-checked`; roving tabindex; arrow keys move and select, wrapping; Home and End; disabled options are skipped; the selected option is `raised` with `ink`, the rest `ink-2` | LyreBird `controls.tsx:83-104`, plus the arrow keys it lacks |
| `Slider` | `kit/Slider.tsx` | the native `<input type="range">` (arrows one step, Page Up and Down ten, Home and End); `aria-valuetext` with the unit; the readout in the Field's aside; an `amber` fill from the minimum to the value; a tick at the default, and a "Reset to {default}" IconButton while the value differs | LyreBird `controls.tsx:171-190` |
| `Switch` | `kit/Switch.tsx` | `role="switch"` with `aria-checked`; off: `sunken` track and `ink-3` knob; on: `amber` track and `amber-ink` knob; `busy` disables it | LyreBird `controls.tsx:118-139` |
| `Checkbox` | `kit/Checkbox.tsx` | the native checkbox; checked and indeterminate fill `amber` | LyreBird `ui/src/index.css:604-643` |
| `Modal` | `kit/Overlay.tsx` | the native `<dialog>` with `showModal()`: focus trap, Esc, top layer, inert page (LyreBird `Overlay.tsx:1-57`); only for forms and confirmations the owner opened; first focus on `[data-autofocus]`, else the first control; on close, focus returns to the control that opened it; clicks on the backdrop do nothing; widths 400, 560 or 720 px; with `dirty` set, Esc asks "Discard changes?" first | LyreBird |
| `ConfirmDialog` | same | `confirm({title, body, confirmLabel, tone}) → Promise<boolean>`; with tone `danger`, focus starts on the safe choice; also the frame for §5's paid-run confirmations (M2+), whose wording and rules are §5's | new |
| `PopoverButton`, `Popover` | same | the Popover API, `popover="auto"` (light dismiss and Esc); anchored with CSS anchor positioning, `position-area: block-end span-inline-end` and `position-try-fallbacks: flip-block, flip-inline` (LyreBird `ui/src/index.css:544-556`); the trigger uses `popovertarget`, so Chrome sets `aria-expanded`; content scrolls inside its frame; `onOpen` loads data on demand | LyreBird `Overlay.tsx:59-110` |
| `Drawer` | `kit/Drawer.tsx` | a non-modal side panel (§18.9.1) | new |
| `Badge`, `VerdictBadge`, `LicenceBadge`, `Kbd` | `kit/Badge.tsx` | 20 px tall, radius `sm`, `--text-xs` 500, icon and word (§18.7.3); the `title` carries the reason where there is one | replaces LyreBird `Pill`, `StatusPill`, `QcBadges` |
| `ProgressBar`, `Spinner` | `kit/Progress.tsx` | `role="progressbar"` with `aria-valuenow`, `-min`, `-max` and `aria-valuetext` ("312 of 1,840"); a 4 px `sunken` track with an `amber` fill; indeterminate and spinner follow §18.3.4 | new; replaces LyreBird `HealthBar` |
| `Meter` | `kit/Meter.tsx` | a stacked bar (memory: other apps `ink-3`, VoxPop `amber`, free `sunken`; budgets: §18.8.6); `role="img"` with an `aria-label` that gives every part in words | new, from LyreBird `ui/src/components/StatusBar.tsx:63-123` |
| `Timecode` | `kit/Timecode.tsx` | mono, tabular; `m:ss` below an hour, `h:mm:ss` from one hour, tenths on request (`0:04.2`) | new |
| `EmptyState`, `LoadFailed` | `kit/EmptyState.tsx`, `shell/LoadFailed.tsx` | one icon, one title, one line, at most one action (PLAN §4.4); LoadFailed reads "Couldn't load {what}: {message}" with "Try again" | LyreBird `ui/src/pixel/Panel.tsx:100`, `ui/src/components/LoadFailed.tsx` |
| `OnAirTally` | `kit/OnAirTally.tsx` | a 24 px pill reading "ON AIR" (12 px, 600, uppercase, +0.08em); unlit: `onair-off` with `ink-3`; lit: `onair` with `onair-ink` and a steady 12 px glow; `role="status"`, named "Microphone live" or "Microphone off"; lit only while a mic is live (PLAN §4.1). M0 builds it unwired; M3 wires it | new |
| `Icon` | `kit/Icon.tsx` | §18.5.5 | replaces LyreBird `ui/src/pixel/Icon.tsx` |

#### 18.7.2 Buttons

| Variant | Rest | Hover | Text and icon |
|---|---|---|---|
| `primary` | `amber` fill | `amber-hover` | `amber-ink` |
| `secondary` | `surface`, 1 px `line-strong` border | `hover` fill | `ink` |
| `quiet` | none | `hover` fill | `ink-2`, `ink` on hover |
| `danger` | `surface`, 1 px `fail` border | `fail-wash` fill | `fail` |

Sizes `sm` 28 px, `md` 32 px, `lg` 40 px. Disabled: 40% opacity and the `not-allowed` cursor. Pressed
(`aria-pressed="true"`): `raised` fill with `ink`.

- **One primary button** is visible per screen (PLAN §4.3); a dialog may have its own.
- **`note`**, the wait or cost on the button (PLAN §4.3: "Perform · loads VoxCPM2, about 1–2 min,
  pauses the book render"; "Perform · about $0.02"): drawn after the label as ` · {note}` at weight
  400 and 80% opacity, wrapping under the label past 480 px, and linked by `aria-describedby`, so the
  accessible name stays the label. Its text comes from §10 (announced waits, M1a) and §5 (estimates,
  M2+); the UI never makes one up.
- **`shortcut`** sets `aria-keyshortcuts` and adds the key to the title ("Perform (Ctrl+Enter)").
- **A disabled button says why** in its title ("Add a voice first").

#### 18.7.3 Badges

| Badge | Word | Icon | Look |
|---|---|---|---|
| Verdict `pass` | Pass | `check` | `pass-wash`, `pass` icon, `ink` word |
| Verdict `listen` | Listen | `headphones` | `amber-wash`, `amber` icon |
| Verdict `retry` | Retry | `retry` | `fail-wash`, `fail` icon |
| Verdict `not_run` | Not checked | `minus` | no fill, dashed `line-strong` border, `ink-2` |
| Verdict `not_measurable` | Couldn't check | `warning` | as `not_run` |
| Licence `production` | Commercial use OK | `check` | `surface`, `line-strong` border |
| Licence `conditional` | Conditions apply | `info` | `surface`, `line-strong` border |
| Licence `evaluation_only` | Testing only | `warning` | `amber-wash`, `amber` icon |
| Pilot (M1) | Not yet piloted | `info` | `surface`, `line-strong` border |
| Fake mode | Fake workers | `gpu` | dashed `line-strong` border |

The licence words are PLAN §7's; the class values are §14's. "Not checked" and "Couldn't check" are
what people see for `not_run` and `not_measurable` (§1.1.5).

#### 18.7.4 Engine room controls (M1a)

So that only honest controls appear (§0 rule 12), the Engine room builds each control from the
engine's `ParamSpec` (§8), and shows only parameters whose capability test passed:

| `ParamSpec` type | Control |
|---|---|
| float or int with a minimum and maximum | Slider, plus a NumberField where exact entry matters |
| bool | Switch |
| choice of up to 4 | Segmented |
| choice of more than 4 | Select |
| text | TextInput |

### 18.8 The status chip

(PLAN §4.2: always visible, in plain words, with the queue and GPU-memory figures; click for VRAM per
model, the lease, the NQ worker and spend; lease and foreign-GPU details come forward only when they
block work.)

#### 18.8.1 Who composes it

- The engine composes the chip: `voxpop_engine/chip.py` derives one `chip` object from the engine's
  own state (queue, arbiter, lease, guard, incidents, hosts, NQ worker). §6 carries it in the status
  snapshot as `chip`, and §7 sends it whenever its `state`, `reason`, `text` or `actions` change.
  *Decided here:* the engine writes the words once, so the UI, the tray (§4) and a later outside
  client say the same thing, and §9's fault tests can check them without a browser.
- The UI adds two states of its own while it has no live link (§7's stream): `connecting` and
  `offline`. It then ignores the last `chip`, which may be stale: the chip shows "GPU —", and the
  popover shows only the headline, the UI's own detail ("VoxPop lost its live link to the engine and
  is reconnecting. Nothing here is current until it's back.") and `retry_now`. The link's status and
  its reconnect back-off are LyreBird's (`ui/src/state/live.ts:25-31`, kept, §7).
- The Fake workers badge comes from §6's `fake` flag, not from the chip.

#### 18.8.2 The chip object

```json
{
  "state": "waiting",
  "reason": "lease",
  "tone": "waiting",
  "text": "Waiting for the GPU: LyreBird is using it",
  "detail": "LyreBird holds the GPU lease (generating audio), and has for 2 min. VoxPop starts as soon as it's free; the apps take turns between lines.",
  "gpu_text": "GPU 14.2/31.8 GB",
  "progress": null,
  "eta_s": null,
  "since_at": "2026-12-08T18:15:00.000Z",
  "actions": ["cancel_wait"]
}
```

| Field | Type | Rule |
|---|---|---|
| `state` | enum, closed | `idle`, `working`, `waiting`, `paused`, `recovering`, `blocked` or `stopping` |
| `reason` | enum, open (§1.6), or null | per state, §18.8.3; null for `idle` and `stopping` |
| `tone` | enum, closed | `neutral`, `busy`, `waiting` or `alert` |
| `text` | string, 1–80 characters | the headline, §18.8.3; plain words, no full stop |
| `detail` | string of at most 400 characters, or null | one to three sentences for the popover; never null when `tone` is `waiting` or `alert` |
| `gpu_text` | string or null | `GPU {used}/{total} GB`, device-wide (§10); null when device memory isn't read |
| `progress` | `{"done": int, "total": int}` or null | the current run's lines (M1b); null for Booth work |
| `eta_s` | float or null | null when there is no measured basis; never a guess |
| `since_at` | instant (§1.3) | when this `state` and `reason` began |
| `actions` | list of action keys, open enum | ordered, primary first (§18.8.5) |

The UI shows `text` and `detail` verbatim. An unknown `reason` still shows its `text`; an unknown
action is not shown (§1.6).

#### 18.8.3 States and wording

The engine takes the first row that holds, in this order.

| # | `state` / `reason` | When (owner) | Tone | `text` | Actions | M |
|---|---|---|---|---|---|---|
| 1 | `stopping` | the engine is shutting down (§4) | busy | "Finishing the current line…" while a GPU section is in flight (PLAN §6 Rule 5), else "Shutting down…" | — | M0 |
| 2 | `blocked` / `gpu_wedged` | VRAM didn't settle by the deadline, or a host is stuck in the driver (§10) | alert | "GPU needs a WSL restart" | `restart_help`, `open_incident` | M0 |
| 3 | `blocked` / `host_hung` | a GPU call passed its timeout (§10) | alert | "{engine} isn't responding" | `keep_waiting`, `stop_hung` | M0 |
| 4 | `recovering` / `incident` | a device incident is being handled, until its canary passes (§10) | alert | "Recovering from a GPU error" | `open_incident` | M0 |
| 5 | `paused` / `breaker` | the incident breaker tripped (§10) | alert | "GPU work paused after {n} errors" | `resume`, `open_incident` | M0 |
| 6 | `blocked` / `checker_down` | the NQ worker is down and couldn't restart, with checks waiting (§16) | alert | "Checker stopped · {n} take(s) unchecked" | — | M0 |
| 7 | `paused` / `sleep` | Windows is suspending (§10) | waiting | "Paused for sleep" | — | M0 |
| 8 | `recovering` / `after_sleep` | the canary after a resume is running (§10) | busy | "Checking the GPU after sleep" | — | M0 |
| 9 | `paused` / `quiet_room` | the mic is armed (PLAN §11) | waiting | "Quiet room · GPU work paused" | — | M3 |
| 10 | `paused` / `user` | the owner paused GPU work (§6) | waiting | "Paused · {n} line(s) waiting", or "Paused" when none wait | `resume` | M0 |
| 11 | `paused` / `restart` | the engine came back paused after a crash or restart (§10, §12) | waiting | "Paused after a restart · {n} line(s) waiting" | `resume` | M0 |
| 12 | `waiting` / `lease` | another process holds the lease (§10) | waiting | "Waiting for the GPU: {app} is using it" | `cancel_wait` | M0 |
| 13 | `waiting` / `foreign_app` | the foreign-GPU guard found another app's model on the card (§10) | waiting | "Waiting for the GPU: {app} has {gb} GB loaded" | `proceed_unproven`, `cancel_wait` | M0 |
| 14 | `waiting` / `memory` | admission is short of VRAM or RAM headroom (§10) | waiting | "Waiting for GPU memory · {gb} GB short"; for RAM, "Waiting for memory · {gb} GB short" | `cancel_wait` | M0 |
| 15 | `working` / `loading` | a host is starting or loading a model (§8, §10) | busy | "Loading {engine} · {about}", or "Loading {engine}" | `pause` | M0 |
| 16 | `working` / `unloading` | a host is unloading or exiting (§10) | busy | "Unloading {engine}" | — | M0 |
| 17 | `working` / `rendering` | generation is running | busy | Booth: "Performing {n} line(s)"; a run: "Performing ch {k} · {done}/{total} · {eta}" | `pause`; a run adds `cancel_run` | M0; runs M1b |
| 18 | `working` / `checking` | only NQ checks are running | busy | Booth: "Checking {n} line(s)"; a run: "Checking ch {k} · {done}/{total} · {eta}" | as row 17 | M0; runs M1b |
| 19 | `working` / `mastering` | only the CPU lane is mastering (PLAN §9.8) | busy | "Mastering ch {k}" | — | M1b |
| 20 | `idle` | none of the above | neutral | "Ready" | — | M0 |
| — | `connecting` (UI only) | the stream is connecting or reconnecting, for under 10 s | neutral | "Connecting…" | — | M0 |
| — | `offline` (UI only) | no stream for 10 s or more | alert | "Can't reach the engine · retrying" | `retry_now` | M0 |

- **Placeholders.** `{engine}`: the engine's display name (§14). `{app}`: the other app's display name
  from §10, or "another app"; a name longer than 24 characters ends in "…". `{n}`, `{done}`, `{total}`:
  counts, and "line(s)" and "take(s)" agree with them ("1 line", "2 lines"). `{gb}`, `{about}`, `{eta}`:
  §18.8.4; the `{about}` or `{eta}` clause is left out when `eta_s` is null. `{k}`: the chapter's
  number in the book (M1b).
- *Decided here:* "Performing ch 9 · 312/1,840 · about 2 h left", not PLAN §4.2's example "Rendering
  ch 9 …", because §1.1.5 keeps the code name *render* out of the UI and the Booth already says
  Perform.

`detail`, by reason (`{for}`, `{gb}` and the like as §18.8.4; `{purpose}`, `{phase}`, `{list}` and
the numbers from §10):

| `reason` | `detail` |
|---|---|
| `gpu_wedged` | "The GPU didn't release its memory after an error, so GPU work is paused. Restarting WSL frees it. A restart also stops {list}. VoxPop never restarts WSL itself; after you do, start VoxPop again and it comes back paused." `{list}` names what §10 found running in WSL, or reads "every other app running in WSL". |
| `host_hung` | "{engine} has been inside one GPU call for {for}, longer than its expected {expected}. VoxPop never stops an engine inside a GPU call on its own, because that can leave the GPU needing a WSL restart. Its stack traces are in the log." |
| `incident` | "A GPU error stopped {engine}. VoxPop is {phase}. Lines in flight go back in the queue, and this doesn't count against their NQ retries." `{phase}`: "stopping the engines", "waiting for GPU memory to settle", "restarting {engine}" or "running a test line" (PLAN §6 Rule 5). |
| `breaker` | "{n} GPU errors in {window}, so GPU work is paused. Each error has an incident note. Resuming runs a test line first." |
| `checker_down` | "The checker (NQ) stopped and couldn't restart: {reason}. New takes are kept but stay unchecked until it runs again." |
| `sleep` | "Windows is going to sleep. Work stopped at a line boundary, and a test line runs after it wakes." |
| `after_sleep` | "A test line runs in a fresh engine before work continues." |
| `quiet_room` | "The mic is armed, so GPU and heavy CPU work wait until you disarm it." |
| `user` | "You paused GPU work. Nothing new starts until you resume." |
| `restart` | "VoxPop restarted while work was in progress, so it came back paused. Takes already saved are safe; resume when you're ready." |
| `lease` | "{app} holds the GPU lease ({purpose}), and has for {for}. VoxPop starts as soon as it's free; the apps take turns between lines." |
| `foreign_app` | "{app} has a model loaded on the GPU ({gb} GB). Starting beside it is unproven on this machine, so VoxPop waits. You can proceed anyway; VoxPop remembers that for {app} and notes it in every incident report." |
| `memory` | "Starting {engine} needs {need} GB with {headroom} GB kept spare, and {free} GB is free." |

#### 18.8.4 Formatting

The engine and the UI format the same way.

- **Counts:** digits with comma thousands separators ("1,840").
- **Memory:** MiB ÷ 1024 to one decimal, then " GB" ("14.2 GB"), totals included (§1.4.1). So this
  card reads "GPU 14.2/31.8 GB"; PLAN §4.2's "14.2/32 GB" was illustrative.
- **Durations.** Let `m` = round(s ÷ 60). If `m` < 60, X is "{m} min". Otherwise `h` = m div 60 and
  `r` = (m mod 60) rounded to the nearest 10, with 60 carrying into `h`; X is "{h} h" when `r` is 0,
  else "{h} h {r} min". Rounding is half up (`floor(x + 0.5)`) in both languages, never Python's
  banker's rounding.
  - `{about}`: "under a minute" below 60 s, else "about X".
  - `{eta}`: "under a minute left" below 60 s, else "about X left".
  - `{for}`: "under a minute" below 60 s, else X.
  - Examples: 59 s "under a minute"; 61 s "1 min"; 3,599 s "1 h"; 4,320 s "1 h 10 min"; 7,200 s "2 h".
- **Times of day** in the popover: local, 24-hour ("18:15"), per §1.3.
- `engine/tests/fixtures/format_vectors.json` (`{"schema": 1, "vectors": [{"kind": "about", "input":
  61, "output": "about 1 min"}, …]}`) lists inputs and outputs; the pytest suite and
  `ui/tests/format.test.ts` both run every vector.

#### 18.8.5 Actions

Each calls the §6 route named by its effect; a failure toasts the API's `message` (§1.5.1).

| Key | Label | Effect | Confirmation |
|---|---|---|---|
| `pause` | "Pause after this line" | pause GPU work at the next line boundary | — |
| `resume` | "Resume" | resume GPU work; after `breaker`, a test line runs first (§10) | after `breaker`: "Resume GPU work? There were {n} GPU errors in {window}. A test line runs first." [Resume] [Stay paused] |
| `cancel_run` | "Cancel run" | cancel the run at the next line boundary (M1b) | "Cancel the rest of this run? The current line finishes first; {n} lines won't be performed." [Cancel run] [Keep going] |
| `cancel_wait` | "Stop waiting" | withdraw the waiting work; it goes back in the queue, paused | — |
| `proceed_unproven` | "Proceed while {app} is loaded (unproven)" (PLAN §6 Rule 4) | §10's per-app choice: remembered, written into every incident note, and forgettable in Settings (§18.9.3) | `danger`: "Start beside {app}? {app} keeps {gb} GB on the GPU. Starting a model beside another app's is unproven here and may crash both. This lowers the risk but can't remove it. VoxPop remembers this for {app}." [Proceed] [Keep waiting], focus on Keep waiting |
| `keep_waiting` | "Keep waiting" | §10: leave the host, the lease and the paused lane as they are | — |
| `stop_hung` | "Stop it (may need a WSL restart, which you run)" (PLAN §6 Rule 5) | §10: stop the hung host; the lease stays held until it has exited and VRAM has settled | `danger`: "Stop {engine}? It's stuck inside a GPU call. Stopping it may leave the GPU needing a WSL restart, which you run." [Stop it] [Keep waiting], focus on Keep waiting |
| `restart_help` | "How to restart WSL" | shows the steps in the popover: close other apps that run in WSL; run `wsl --shutdown` in PowerShell; start VoxPop from its desktop icon. VoxPop runs nothing (§0 rule 11) | — |
| `open_incident` | "Open the incident note" | opens the latest incident's folder (§10's note, through §6's open-folder action) | — |
| `retry_now` | "Retry now" | UI only: reconnect the stream at once | — |

#### 18.8.6 The popover

A `popover="auto"` anchored below the chip and aligned to its right edge, 400 px wide, at most
min(640 px, viewport − 80 px) tall, scrolling inside. Blocks, top to bottom, each a `<section>` with
a heading:

| Block | Shows | When |
|---|---|---|
| Headline | the tone dot, `text` wrapped in full, and "for {for}" from `since_at` | always |
| Needs you | `detail`, then the action buttons. For `lease`: the holder's app, purpose and pid, how long it has held the lease and how long VoxPop has waited. For `foreign_app`: each app found, its GPU memory and the processes matched | tone `waiting` or `alert` |
| Work | the GPU lane (current item, ProgressBar, ETA), NQ checks waiting, the CPU lane (M1b); `pause` and `cancel_run` | while anything is queued or running |
| GPU memory | a Meter of other apps, VoxPop and free; one row per loaded model: name, host, state, GB, and "unloads in m:ss" while idle; WSL RAM available | always; "Not measured" when null |
| GPU lease | one line: "Free", "Held by VoxPop ({purpose})" or "Held by {app}", then " · {app} waiting" for each other waiter §10 reports | always; its detail moves to Needs you when it blocks work |
| Checker (NQ) | placement in words ("On the CPU, int8"), the judge model, its state, checks waiting (§16) | always |
| Spend | this month against the studio budget, the project against its budget, Google's free characters left; Meter fill `ink-2`, `amber` from 80%, `fail` at 100% (Serially's meter; review note §5.1 item 1) | M2 (projects); M4b (studio, Google) |
| Last incident | time, engine, kind, and `open_incident` | after an incident in the last 24 h |
| Footer | "GPU settings" (opens Settings at Advanced › GPU) and "Messages" | always |

- Foreign-GPU details appear only inside Needs you (PLAN §4.2).
- Apart from the headline, the popover shows §6's status snapshot as §7 keeps it live, formatted per
  §18.8.4; it derives no state of its own.

#### 18.8.7 Look, accessibility and test hooks

- **Look.** A pill in the top bar: 28 px tall, radius `full`, `surface` fill, 1 px `line` border
  (`fail` at 50% when the tone is `alert`), at most min(520 px, 40vw) wide. Inside: an 8 px dot;
  `text` in `--text-sm` `ink` with tabular numerals; a hairline; `gpu_text` in `ink-2` ("GPU —" when
  null); and the Fake workers badge in fake mode.
- **Dot.** `neutral`: a hollow `ink-3` ring. `busy`: `amber`, pulsing (opacity 1 to 0.45 over
  `--vp-dur-pulse`), steady under reduced motion. `waiting`: a hollow `amber` ring, steady. `alert`:
  `fail`, steady.
- **Truncation.** `text` ends in an ellipsis when it doesn't fit; `gpu_text` and the badge never do.
  The full text is in the `title`, the accessible name and the popover.
- **Accessibility.** The chip is a `<button>` with `popovertarget`; its accessible name is
  "{text}. {gpu_text}. Details". A visually hidden `role="status"` region announces `text` when
  `state` or `reason` changes, at most once every 5 s (the latest change wins); figure-only changes
  are never announced.
- **Hooks:** `data-chip-state`, `data-chip-reason` and `data-chip-tone` on the button.

#### 18.8.8 Fixtures

`python -m voxpop_engine.chip --fixtures ui/src/gallery/chip-fixtures.json` writes
`{"schema": 1, "chips": [...]}` with one example `chip` per row of §18.8.3, from canonical states
kept in `chip.py` and with fixed instants; rows tagged later than M0 carry `"preview": true`. A T0 test fails if the committed file differs from what the
command would write. The gallery and §9's UI mock both read this file, so the wording the owner signs
off is the engine's.

### 18.9 The Settings drawer

(PLAN §4.2: engines, keys, budgets, paths and defaults; under Advanced, GPU policy, "Keep models
loaded between jobs" once a residency probe has passed, and each LLM stage's model and effort.)

#### 18.9.1 Behaviour

- **Opening.** The Settings button and Ctrl+, both toggle it. `openSettings(section)` opens it at a
  section, as the chip popover's "GPU settings" does.
- **Non-modal.** `kit/Drawer.tsx`: `<aside role="dialog" aria-modal="false" aria-labelledby=…>`,
  docked right under the top bar, full height, min(480 px, 100vw − 64 px) wide, `raised` with
  `--shadow-raised`, layer 30. It enters with a 16 px slide and fade (none under reduced motion). No
  backdrop: the room and the top bar stay usable. *Decided here:* non-modal, because a modal
  `<dialog>` makes the chip and every toast inert, and Settings must never hide a blocking GPU state.
- **Focus.** Opening moves focus to its heading. Esc (§18.10) or its close button closes it and
  returns focus to the Settings button.
- **Saving.** Every control saves on change (switches, segmented controls and selects at once; text
  and numbers on commit) through §6's settings update. The control shows busy, then adopts the
  engine's validated value; a refusal toasts its `message` and restores the old value (LyreBird
  `ui/src/screens/settings/SettingsScreen.tsx:1-4`). There is no Save button.
- **Only what's built.** A section or row appears once its milestone has built it: no placeholder and
  no "coming soon" (PLAN §4.4, §0 rule 12).
- **Layout.** A header ("Settings" and a close button), then one scrolling column of sections, each
  with an `<h3>`. "Advanced" is a disclosure, closed by default.

#### 18.9.2 Sections

| Section | Contents | M |
|---|---|---|
| Engines | one row per engine (§18.9.3) | M0; the "Not yet piloted" tag M1; "Install · {size} · {time}" buttons, and ZONOS3's first-start compile warning until its compile cache exists, M4a (PLAN §4.4; the first-run checklist reuses these rows in M1) |
| Keys | one form for Claude, GPT, ElevenLabs and Google: "Set" or "Not set" only, never the key; which Claude credential is in use; replace and remove (§5) | M2 |
| Budgets | per-project caps with their hard stop (M2); the monthly studio budget and the confirmation threshold (M4b) (§5) | M2, M4b |
| Paths | §18.9.3 | M0, read-only; changing the library comes with the first-run checklist (M1) |
| Defaults | the default narrator engine (Chatterbox parity, PLAN §19.20), and more as features land | M1 |
| General | Reduce motion (M0); Desktop notifications (M1b); Closing the window, with §4's options if §4 defines that setting; Open the first-run checklist (M1); Microphone and Quiet room (M3) | M0 |
| Keyboard | the key map (§18.10.3) | M1 |
| Advanced › GPU | §18.9.3; "Keep models loaded between jobs" appears once §10 reports a passed host pair (M4a) | M0 |
| Advanced › LLM stages | each stage's model and effort (PLAN §14) | M2 |
| About | §18.9.3 | M0 |

#### 18.9.3 What M0 shows

**Engines,** one row per engine §6 lists:

| Part | Content (source) |
|---|---|
| Name and role | display name; role "Narration", "Checker (NQ)" or "Lab only" (§14, §15, §16) |
| Licence | a LicenceBadge for the licence class (§14; PLAN §7) |
| Installed | "Installed", or "Not installed — run `setup/setup-engine.sh {key}`" (§14) |
| Health | the environment self-check (§14) as §1.5.4 states: `pass` "Ready"; `fail` "Problem: {reason}"; `not_run` "Not checked yet"; `not_measurable` "Couldn't check: {reason}". Only `pass` ever reads "Ready" |
| Weights | "Weights verified", or "{n} weight files missing" (§14, `models/MANIFEST.json`) |
| Revision | the pinned model revision, 8 hex, mono |
| Check | "Check again" runs §6's engine check, which never touches the GPU, and stays busy until the result arrives |
| Fake | the Fake workers badge in fake mode |

**Paths,** read-only in M0, mono: Library (the Windows path, and where it came from: the setting,
`--library`, `VOXPOP_LIBRARY` or the default, §4); App home, Model cache and Logs (§1.8, as §6
reports them). Each has a Copy button; Windows paths also have "Open" (§6's open-folder action).

**General:** Reduce motion, a Switch for the setting `reduce_motion` (bool, default false; §6, §12),
with the hint "VoxPop also follows Windows' animation setting." LyreBird's `crt_effect` and
`ui_sounds` settings are dropped (LyreBird `engine/lyrebird_engine/config.py:351-353`).

**Advanced › GPU,** read-only in M0; every value comes from §10 or §16:

| Row | Example |
|---|---|
| Engines on the card | "One at a time" (Tier 1, PLAN §6 Rule 2) |
| The checker runs on | "The CPU (int8), provisional until the M0 probe", or "The GPU (fp16), set by the probe on {date}" |
| Idle engines unload after | "10 min" |
| Always kept free | "3 GB of GPU memory and 4 GB of RAM" |
| Error breaker | "Pauses GPU work after 3 errors in 10 min", with §10's numbers |
| Apps you allowed | each per-app "proceed while loaded (unproven)" choice with its date and a "Forget" button (§10, through §6), or "None" |
| GPU lease directory | the lease directory (§1.8.4), mono |

**About:** "VoxPop {version}" (§1.6); "Engine API {major}.{minor}"; "Database schema {n}"; the mode,
"Fake workers" or "Real engines"; "Component gallery", which opens `/gallery.html` in a new window;
"Third-party notices", a Modal with the THIRD_PARTY_NOTICES text bundled at build (§2); and
"VoxPop's own licence: private".

### 18.10 Keyboard and accessibility

#### 18.10.1 Rules kept from LyreBird

(LyreBird `ui/src/lib/keyboard.ts:1-11`, `ui/src/index.css:116-120`, LyreBird SPEC §17.)

1. One global key handler, `lib/keyboard.ts`. Screens register their shortcuts with it and add no
   `keydown` listeners of their own, so the whole map lives in one place. Its decision function,
   `resolveKey(key, context) → action | null`, is pure.
2. Single-key shortcuts never fire while typing: in a `textarea`, a `select`, a content-editable
   element, or an `input` that isn't a button, checkbox, radio, range, submit or reset (LyreBird
   `keyboard.ts:23-31`).
3. They never take a focused control's own Space or Enter: on a button, link, input, select,
   textarea or summary, or an element with role `button`, `switch`, `tab`, `radio`, `checkbox`,
   `slider`, `option` or `menuitem` (LyreBird `keyboard.ts:33-36`, with roles added).
4. They never fire with Ctrl, Alt or Meta held, so browser shortcuts keep working; the only chords
   are those in §18.10.3.
5. Events with `defaultPrevented` or `isComposing` set are ignored (LyreBird `keyboard.ts:100`).
6. While a modal dialog is open (`dialog:modal`), it owns the keyboard and the global handler does
   nothing (LyreBird `keyboard.ts:102` tests `dialog[open]`).
7. Esc closes the innermost overlay. Open popovers and modal dialogs close natively, and the handler
   then does nothing; otherwise Esc closes the Settings drawer (LyreBird `keyboard.ts:84-97`,
   `:112-116`).
8. Arrow keys move between tabs and between the options of a segmented control, with a roving
   tabindex (LyreBird `ui/src/components/Header.tsx:35-43`).
9. One focus style, never removed or clipped: `:focus-visible { outline: 2px solid
   var(--color-amber); outline-offset: 2px }` (LyreBird's was dashed cyan). No rule sets
   `outline: none` without it, and no focusable element sits inside an `overflow: hidden` box that
   would cut its outline.
10. Icon-only buttons have an accessible name that is also their tooltip; toggles use
    `aria-pressed`; tabs use `role="tab"` with `aria-selected` and `aria-controls`; switches use
    `role="switch"` (LyreBird `ui/src/pixel/Button.tsx`, `controls.tsx`).
11. Toasts announce politely and errors assertively, and the message log keeps them all (§18.6.5).
12. Modals are only for forms and confirmations the owner opened; nothing modal opens on its own.
13. Rooms stay mounted while hidden; reduced motion as §18.3.4; the window title carries progress
    (§18.6.3).

#### 18.10.2 Rules added

14. Contrast as §18.3.1 (WCAG 2.2 AA), tested.
15. Colour never carries meaning alone: every tone and verdict also has a word and an icon or line
    style.
16. Pointer targets are at least 24×24 px.
17. Every control has a visible label, or an `aria-label` where the context labels it; hints and
    errors are linked with `aria-describedby`.
18. `lang="en-GB"`, and sentence case, so a screen reader never spells out a word in capitals.
19. Every shortcut can be found: the control's title shows it, `aria-keyshortcuts` names it, and the
    keyboard help (M1) lists them all.
20. Tab order follows the visual order, and no element has a positive `tabindex`.
21. The chip's live announcements are throttled (§18.8.7).

#### 18.10.3 Key map

| Keys | Action | Scope | M |
|---|---|---|---|
| Esc | close the innermost overlay (rule 7) | everywhere | M0 |
| Ctrl+, | open or close Settings | everywhere, also while typing | M0 |
| Ctrl+Enter | Perform | Booth, also while typing in the line | M0 |
| Space | play or pause the selected take | Booth | M0 |
| J / K | select the next / previous take | Booth | M0 |
| Ctrl+K | Search | everywhere | M1b |
| ? | keyboard help | everywhere | M1 |
| Space, J/K, Enter, X, R, E, C, A, P | Review triage, as PLAN §4.3 lists them | Review | M1c |
| (M4a's choice) | Lab listening: CMOS scores and forced choices (PLAN §13.3) | Lab | M4a |

`ui/tests/keyboard.test.ts` fails if two actions share a key in one scope.

### 18.11 The gallery and sign-off

#### 18.11.1 The page

- `ui/gallery.html` loads `src/gallery/main.tsx`, a second Vite entry built into
  `ui/dist/gallery.html`. It renders every primitive and shell part from fixtures and calls no API, so
  it needs no session and works on the real engine and the mock alike (§6 serves it as a static file).
  Settings › About links to it. *Decided here:* a separate entry rather than a route, so it can't
  disturb the app's stores and needs no engine.
- **Fixtures:** `src/gallery/fixtures.ts` (engines, paths, takes, toasts) and `chip-fixtures.json`
  (§18.8.8), with British text from the plan ("The Long Quiet"; "Night came in off the estuary like a
  slow tide of ink.").
- Every section has an `id`. `?motion=reduce` forces reduced motion for viewing by hand. Once
  `document.fonts.ready` has resolved and the first render is done, `<html>` gets
  `data-gallery-ready="true"`.
- Demos of hover, pressed and focus carry `data-demo-state`; the shooter forces those pseudo-classes
  (§18.11.3), and someone viewing by hand sees the resting state.
- Overlays (sections 13, 16 and 20) are shown as their panels laid out in the page, using the same
  components the overlays use, each with a button that opens the real overlay.

#### 18.11.2 Sections

| # | `id` | Shows |
|---|---|---|
| 01 | `colour` | every colour token: swatch, name, value, and its contrast against `bg`, `surface` and `raised`, computed live |
| 02 | `type` | the scale in Inter at 400, 500, 600 and italic; tabular figures; JetBrains Mono timecodes; a reading paragraph |
| 03 | `space` | spacing steps, radii, the raised shadow, control heights |
| 04 | `motion` | durations and easings, the working dot, indeterminate progress, the spinner, and "Replay entrances" |
| 05 | `icon` | `voxpop.svg` and `voxpop-small.svg` at 16, 24, 32, 48, 64, 128 and 256 px, on `bg` and on white |
| 06 | `icons` | the UI icon set at 16 and 20 px, with names |
| 07 | `buttons` | each variant at rest, hover, focus, pressed, disabled and busy; the three sizes; with the notes from §18.7.2; IconButton; PlayButton at rest and playing |
| 08 | `fields` | text, textarea with its counter below, at and over the limit, select, number with a unit, search, hint, error, disabled, a read-only path |
| 09 | `choices` | Segmented; Switch on, off, busy and disabled; Checkbox on, off and mixed |
| 10 | `slider` | a slider with its default tick and reset; disabled |
| 11 | `badges` | the five verdicts, three licences, "Not yet piloted", Fake workers, key caps |
| 12 | `progress` | ProgressBar determinate and indeterminate, Spinner, a memory Meter, a spend Meter at 50%, 85% and 100% |
| 13 | `overlays` | a Modal, a `danger` ConfirmDialog and a popover menu |
| 14 | `toasts` | the four levels, one with actions, and the message log |
| 15 | `chip` | the chip for every fixture, in a grid, M0 rows first |
| 16 | `chip-popover` | popover content for `working`/`rendering`, `waiting`/`lease`, `waiting`/`foreign_app`, `blocked`/`host_hung` and `blocked`/`gpu_wedged` |
| 17 | `drawer` | the Settings drawer with M0's sections and fixture data, Advanced open |
| 18 | `on-air` | the tally unlit and lit |
| 19 | `states` | EmptyState, LoadFailed and the four session screens, framed |
| 20 | `booth` | take rows waiting, performing, checking, with each verdict, and failed; the Details popover |

#### 18.11.3 The shooter and the sign-off pack

`ui/mock/shoot.ts`, adapted from LyreBird's screenshot driver.

```
node mock/shoot.ts [--out DIR] [--sizes 1440x900,1280x800] [--chrome PATH] [--only gallery,app,session]
```

| Option | Default |
|---|---|
| `--out` | `%LOCALAPPDATA%\VoxPop\shots\<YYYYMMDD-HHMMSSZ>\` |
| `--sizes` | `1440x900,1280x800` |
| `--chrome` | Chrome from the registry's App Paths, else Program Files; `msedge.exe` is refused |
| `--only` | all three parts |

1. It needs `ui/dist`; without it, it exits 2 with "Run npm run build first."
2. It starts §9's UI mock on 8696 and waits for `VP_MOCK_READY`, then starts the installed Chrome
   headless with a fresh profile in `<out>\chrome-profile\`.
3. **Gallery.** For each size, in `full` and in `reduced` motion (`Emulation.setEmulatedMedia` with
   `prefers-reduced-motion`): load `/gallery.html`, wait for `data-gallery-ready`, force the
   `data-demo-state` pseudo-classes (`CSS.forcePseudoState`), pause every animation at 400 ms when in
   `full`, and capture each section as `<size>-<motion>-<nn>-<id>.png`.
4. **App.** For each size, in full motion: the Booth preview empty; a line performed on fakes with
   its Pass take; the take playing; the chip popover open; the Settings drawer open; the message log
   open. Files `<size>-app-<nn>-<name>.png`.
5. **Session.** It stops the mock, restarts it on 8696 with `--auth`, and captures `no-session`,
   `booting`, `expired` (through the mock's expiry route) and `unreachable` (with the mock stopped) as
   `<size>-session-<name>.png`. *Decided here:* one mock at a time on 8696, so nothing touches 8697,
   which §1.7.1 gives to fake served engines (LyreBird's `ui/mock/shoot.ts:28` put the auth mock on
   port + 1).
6. It copies `assets/generated/voxpop-<size>.png` (from `make_icon.py --frames`) as `icon-<size>.png`,
   and runs `launcher\VoxPop.exe --render-splash <out>` (§18.5.4). A missing file is recorded in the
   manifest, never skipped silently.
7. It writes `manifest.json` (schema 1): `created_at`; the git commit and whether the tree was dirty;
   the Chrome version; the sizes; every file with `bytes` and `sha256`; and `missing`, a list of
   `{item, reason}`.
8. It cleans up even after a failure: closes Chrome, ends its process tree by pid, then ends only
   Chrome processes whose command line contains this run's unique profile path (LyreBird
   `ui/mock/shoot.ts`, `stopChrome`); stops the mock; deletes the profile.

Exit 0 when nothing is missing; 1 when something is missing or a step failed (the pack is still
written); 2 on a usage error.

#### 18.11.4 Sign-off

- The owner reviews the pack (PLAN §15 M0 budgets under an hour for it and the LyreBird diff). Changes
  he asks for are made, this section is updated wherever it fixes a value (tokens, the mark's
  geometry, the splash), and a new pack is shot.
- Sign-off is recorded in `docs/STATUS.md` with the date, the pack's folder, the SHA-256 of its
  `manifest.json` and the commit. M0 can't exit without it.
- After sign-off, a change to a token, a primitive's look, the icon or the splash needs a new pack
  and the owner's look (a review step).
- M1's walkthrough (PLAN §15 M1) reuses the shooter, with room scripts added.

### 18.12 Tests

| Test | Tier (§9) | Checks |
|---|---|---|
| `ui/tests/tokens.test.ts` | UI unit | every pair in §18.3.1 meets its ratio; no colour token outside the table; no hex colour in `ui/src/**/*.ts` or `*.tsx` |
| `ui/tests/fonts.test.ts` | UI unit | file sizes and hashes against `fonts.lock.json`; licence files; `@font-face` URLs; no remote font URL |
| `ui/tests/keyboard.test.ts` | UI unit | `resolveKey` over keys × contexts (typing, a focused button, a modal open, a popover open, the drawer open, chords); no clash within a scope |
| `ui/tests/format.test.ts` | UI unit | §18.8.4's vectors; timecodes |
| `ui/tests/chip.test.ts` | UI unit | `connecting` under 10 s then `offline`; window titles; announcement throttling; unknown reasons and actions |
| `ui/tests/icons.test.ts` | UI unit | §18.5.5's path rule |
| `engine/tests/test_chip.py` | T0 | one case per row of §18.8.3; the priority between rows; `detail` present when required; lengths; §18.8.4's vectors; `chip-fixtures.json` up to date |
| `engine/tests/test_make_icon.py` | T0 | `make_icon.py --check`; frame validation; two runs byte-identical |
| `engine/tests/test_palette.py` | T0 | §18.3.5's shared values |
| e2e on fakes | T0 (§9) | the M0 slice: perform, verdict, play; the chip from §9's fault tests (another process holds the lease → `waiting`/`lease` naming the holder; a hung host → `blocked`/`host_hung`; VRAM never settles → `blocked`/`gpu_wedged`); Esc and focus return for the drawer and dialogs; typing never triggers Space or J/K; fonts loaded; `data-motion` follows emulated media and `reduce_motion`; at most one visible primary button per screen |
| the shooter | dev | the sign-off pack, complete or with its gaps listed |
| sign-off | review | the owner, §18.11.4 |

### 18.13 Errata to the reuse note (UI)

1. §3.8's "one bundled OFL variable font" and "neutral dark and light themes": PLAN §4.1 has two
   fonts and a dark studio (§18.2, §18.4).
2. §2.3's `StatusBar` "ADAPT": the bottom status bar becomes the top-bar chip and its popover
   (PLAN §4.2). LyreBird's VRAM split (`ui/src/components/StatusBar.tsx:63-72`) carries into the
   popover's Meter, and its link LED into `connecting` and `offline`.
3. §2.2's "anti-aliased minimal mark" for `make_icon.py`: the mark is PLAN §4.1's pop filter and
   capsule (§18.5.1). The encoders it says to keep (`:289-363`) are kept.
4. LyreBird's `Segmented` (`ui/src/pixel/controls.tsx:83-104`) has no arrow-key handling, which a
   radio group needs; VoxPop's adds it.
5. LyreBird's shooter puts its auth mock on port + 1 (`ui/mock/shoot.ts:28`), which in VoxPop's block
   would be 8697; VoxPop's runs both passes on 8696 (§18.11.3).
6. LyreBird's `ui/vite.config.ts:27` runs `vite preview` on 4173, outside VoxPop's block (§1.7).
7. LyreBird's `ui/index.html:2` says `lang="en"`; VoxPop's says `en-GB`.

## 19. Module map

Written by the `spec-module-map` unit from the tree and `docs/build/m0-units.json` (2026-12-15). Origin letters are those of §2.1. **A** here means the unit lists LyreBird sources; a unit that copied a file unchanged apart from renaming would be **K** (only `engine/py.sh` and `engine/pytest.ini` are). Files marked **N** have no LyreBird source listed. The unit column names the M0 unit that owns the file.

Python files under `engine/voxpop_engine/`, scripts under `tools/` and `setup/`, and the dev scripts in `engine/`:

| file | origin | unit |
|---|---|---|
| `engine/dev-engine.sh` | N | dev-scripts |
| `engine/py.sh` | K | skel-repo |
| `engine/pytest.ini` | K | skel-repo |
| `engine/run-engine.sh` | A | run-engine |
| `engine/selfcheck.sh` | N | dev-scripts |
| `engine/voxpop_engine/__init__.py` | A | env-control |
| `engine/voxpop_engine/__main__.py` | A | main-cli |
| `engine/voxpop_engine/admission.py` | N | admission |
| `engine/voxpop_engine/app.py` | A | app-core |
| `engine/voxpop_engine/arbiter.py` | N | arbiter-core |
| `engine/voxpop_engine/audio.py` | A | skel-engine-media |
| `engine/voxpop_engine/auth.py` | A | skel-engine-media |
| `engine/voxpop_engine/backends/__init__.py` | A | gpu-worker-host |
| `engine/voxpop_engine/backends/chatterbox.py` | N | backend-chatterbox |
| `engine/voxpop_engine/backends/chatterbox_patches.py` | N | chatterbox-patches |
| `engine/voxpop_engine/backends/faster_whisper.py` | N | backend-faster-whisper |
| `engine/voxpop_engine/backup.py` | A | backup-disk |
| `engine/voxpop_engine/chip.py` | N | chip-engine |
| `engine/voxpop_engine/config.py` | A | skel-engine-paths |
| `engine/voxpop_engine/credentials.py` | A | redact-logging |
| `engine/voxpop_engine/db.py` | A | db-core |
| `engine/voxpop_engine/dbcheck.py` | A | dbcheck |
| `engine/voxpop_engine/disk.py` | A | backup-disk |
| `engine/voxpop_engine/envcheck.py` | A | env-control |
| `engine/voxpop_engine/envs.py` | N | routes-state |
| `engine/voxpop_engine/events.py` | A | skel-engine-media |
| `engine/voxpop_engine/evidence.py` | N | evidence-trail |
| `engine/voxpop_engine/fake_asr.py` | N | fake-asr |
| `engine/voxpop_engine/fake_device.py` | N | fake-device |
| `engine/voxpop_engine/fake_tts.py` | A | fake-tts-audio |
| `engine/voxpop_engine/faults.py` | A | faults |
| `engine/voxpop_engine/foreign_apps.py` | N | guard |
| `engine/voxpop_engine/gpu.py` | A | skel-engine-paths |
| `engine/voxpop_engine/gpu_worker.py` | A | gpu-worker-host |
| `engine/voxpop_engine/guard.py` | N | guard |
| `engine/voxpop_engine/helpers.py` | A | helpers-nokill |
| `engine/voxpop_engine/host_pool.py` | A | host-pool |
| `engine/voxpop_engine/hostenv.py` | A | hostenv |
| `engine/voxpop_engine/ids.py` | A | db-core |
| `engine/voxpop_engine/incidents.py` | N | incidents-procedure |
| `engine/voxpop_engine/interop.py` | A | skel-engine-paths |
| `engine/voxpop_engine/lease.py` | N | lease-files |
| `engine/voxpop_engine/library.py` | A | skel-engine-paths |
| `engine/voxpop_engine/lifecycle.py` | A | lifecycle-identity |
| `engine/voxpop_engine/netguard.py` | A | test-isolation |
| `engine/voxpop_engine/nq.py` | N | nq-gate |
| `engine/voxpop_engine/nq_worker.py` | N | nq-worker-fake |
| `engine/voxpop_engine/paid/__init__.py` | A | test-isolation |
| `engine/voxpop_engine/paid/guard.py` | A | test-isolation |
| `engine/voxpop_engine/protocol.py` | A | protocol-messages |
| `engine/voxpop_engine/records.py` | N | db-records |
| `engine/voxpop_engine/recovery.py` | A | recovery |
| `engine/voxpop_engine/redact.py` | A | redact-logging |
| `engine/voxpop_engine/registry.py` | A | registry |
| `engine/voxpop_engine/routes/__init__.py` | A | app-core |
| `engine/voxpop_engine/routes/admin.py` | N | routes-admin |
| `engine/voxpop_engine/routes/booth.py` | A | routes-booth |
| `engine/voxpop_engine/routes/events.py` | A | events-stream |
| `engine/voxpop_engine/routes/gpu.py` | N | routes-gpu |
| `engine/voxpop_engine/routes/state.py` | N | routes-state |
| `engine/voxpop_engine/scheduler.py` | A | scheduler-items |
| `engine/voxpop_engine/seeds.py` | N | seeds-nq-text |
| `engine/voxpop_engine/server_shim.py` | N | server-shim |
| `engine/voxpop_engine/settings.py` | N | db-settings |
| `engine/voxpop_engine/sql/schema_v1.sql` | A | db-schema |
| `engine/voxpop_engine/states.py` | N | db-states |
| `engine/voxpop_engine/takes.py` | N | take-writer |
| `engine/voxpop_engine/textnorm.py` | N | seeds-nq-text |
| `engine/voxpop_engine/views.py` | N | views |
| `engine/voxpop_engine/wiring.py` | N | engine-wiring |
| `engine/voxpop_engine/worker_client.py` | A | worker-client |
| `setup/download-models.ps1` | E | before M0 |
| `setup/download-models.sh` | A | env-resolved |
| `setup/download_models.py` | E | before M0 |
| `setup/env_tools.py` | A | env-python |
| `setup/install.ps1` | A | skel-install |
| `setup/make_icon.py` | A | skel-launcher |
| `setup/models.lock.json` | E | before M0 |
| `setup/python.lock.json` | A | env-python |
| `setup/setup-engine.sh` | A | env-python |
| `tools/export_openapi.py` | N | openapi |
| `tools/gpu_window.py` | N | window-runner |
| `tools/lease_conformance.py` | A | lb-patch-diff |
| `tools/lyrebird_patch.sh` | A | lb-patch-lease |
| `tools/make_fixture_db.py` | N | fixture-db |
| `tools/make_notices.py` | N | notices |
| `tools/nq_probe.py` | N | window-rules |
| `tools/probe_rules.py` | N | window-rules |
| `tools/spike/spike_chatterbox_v3.py` | N | w2-env-chatterbox-v3 |
| `tools/spike/spike_qwen3tts.py` | N | w2-env-qwen3tts |
| `tools/spike/spike_voxcpm2.py` | N | w2-env-voxcpm2 |
| `tools/spike/spike_zonos3.py` | N | w2-env-zonos3 |

Other folders, by §2.1: `engine/tests/` (**A**, §9: tests, `helpers/`, `scenarios/`, `fixtures/`), `engine/tests_gpu/` (**N**, gpu-marked tests, never in T0), `setup/envs/<env key>/` (**N**, §14; one folder per environment: `chatterbox`, `chatterbox-v3`, `control`, `nq`, `qwen3tts`, `tools`, `voxcpm2`, `zonos3`), `launcher/` (**A**, §4.8-§4.13), `ui/` (**A**, §18), `docs/build/` (**N**: M0 plan, units, `done/`, `spec-errata/`, `spec_excerpt.py`), and `assets/generated/` (**G**). `THIRD_PARTY_NOTICES.md` is generated by `tools/make_notices.py`.

Extra folders beyond §2.1's tree: `engine/tests_gpu/`, `docs/build/`, `setup/envs/` (listed there), `engine/voxpop_engine/{backends,paid,routes,sql}/`.

## 20. Open questions and decisions taken in this spec

**Status of this draft (2026-12-09).** The seven section authors were cut off by a usage limit after writing complete drafts but before returning. Claude assembled their drafts unchanged except for one heading style. **The planned cross-section integration and the two independent reviews did not run.** Mismatches between sections are fixed as the M0 build finds them, and logged in `docs/build/spec-errata.md`. Every decision below was taken while the owner was away: owner to review.

Decisions taken inline (184), by section:


**?**
- - **Decisions.** "*Decided here:*" marks a choice the plan left open, with its reason in one line.

**§1 Conventions**
- - *Decided here:* one environment prefix, `VOXPOP_`, replaces both of LyreBird's, so the review's
- format or protocol keeps its own (`color` in CSS, `normalize` in Unicode APIs). *Decided here:*
- `gemini-tts`. *Decided here:* one key per row of PLAN §7's engine table.
- - *Decided here:* the parity environment is `chatterbox`, as PLAN §5.1 and §15 name it, not the
- `name` as its key. *Decided here:* fixed now, so §8, §9, §15 and §16 name the same models.
- `db.py:91-102`) *Decided here:* 16 hex digits for every type, not LyreBird's 10 or 12. A
- error (`id_collision`), never a merge. *Decided here:* identical definitions then share one row,
- or reassigned; a new entity takes a free letter through a SPEC change. *Decided here:* a letter
- | suggestion in the Suggestions inbox (§9.2) | the edit or lexicon entry it proposes, in state `suggested`. *Decided here:* accepting a suggestion then changes its state instead of copying it. |
- that item's dispatches from 1; §8 defines the rest. *Decided here:* this is the reuse note's "work
- fields ending `_rev`: a Hugging Face or git commit is 40 hex digits. *Decided here:* the review's
- - *Decided here:* nothing depends on WSL's time-zone setting, which needn't match Windows, so
- *Decided here:* RMS without the sine correction matches the ACX targets VoxPop checks (PLAN
- - *Decided here:* this keeps LyreBird's `error`/`message` shape, which the copied UI client and tests
- sidecars. *Decided here:* the version then says which milestone a build belongs to.
- - *Decided here:* an outside client such as ChapterStream (PLAN §19.7) needs a stable contract
- written before this spec, has no field and is read as schema 1. *Decided here:* `schema` is the
- `__main__.py:163-175` falls back from any port, which VoxPop doesn't). *Decided here:* refusing
- - *Decided here:* PLAN §3 fixed 8680–8694. 8695–8699 are added for the UI tooling, because LyreBird's
- - From PLAN §3. *Decided here:* 3002, 5173 and 8011 are added from ChapterStream's and LyreBird's
- *Decided here:* PLAN §3 lists `{db,envs,python,models,cache,work,logs,tmp}`. `bin/`, `secrets/`,
- - *Decided here:* `HF_HOME` inside the model cache also keeps the owner's Hugging Face token out of
- - *Decided here:* `files/<name>/` for weights that don't come from the Hugging Face hub, so every
- change of title doesn't move files. *Decided here:* `<slug>_<id6>`, as LyreBird's batch export
- `-3`, … (LyreBird `library._place`, `unique_path`). §13 sweeps old `.part` files. *Decided here:*

**§2 Repository layout and ownership**
- - *Decided here:* each environment's lock lives in `setup/envs/<env key>/`, one folder per key of
- keeps `"private": true` and `"license": "UNLICENSED"`, as LyreBird's does. *Decided here:* a

**§3 Processes and runtime layout**
- - *Decided here:* LyreBird's last-resort `kill -KILL` of the engine inside WSL
- *Decided here:* this keeps §0 rule 11's "never kills on a timeout" for CPU work too; a stuck
- - *Decided here:* `VOXPOP_OWNER_HOME`, the mark §10.4.8 already gives model servers, marks every
- - *Decided here:* a throwaway `--home` (dev, tests, the self-test) still runs the installed

**§4 Engine CLI, start-up and the launcher**
- - `--dev-no-auth` without `--fake`. *Decided here:* an unauthenticated engine never runs a real
- why and reports `ips: []`. *Decided here:* in WSL's mirrored networking mode eth0 can carry the
- - *Decided here:* `env -i` guarantees that no exported key, token, proxy or `BASH_ENV` reaches the
- under any `/mnt/<letter>/Users/<name>/Music/` folder. *Decided here:* the real library always
- - What the sweep then does to each match, and how long it waits, is §10.4.8's. *Decided here:*
- - **No work at start.** *Decided here:* a start never puts work on the GPU by itself, because the
- (§10.4.7). *Decided here:* the lifeline then shortens the drain without killing anything.
- - **Tags.** `VP_STARTING`, `VP_READY`, `VP_ERROR`, `VP_STOPPING`, `VP_EXIT`. *Decided here:*
- `engine.stderr`. *Decided here:* UTC replaces LyreBird's local-time format (`LyreBird.cs:380,
- and self-test modes. *Decided here:* no other Windows variable reaches WSL, whatever the
- notifies instead (§18). `kind` `gpu_wedged` always shows. *Decided here:* one surface per
- the UI thread (LyreBird `SetKeepAwake`). The display may still sleep. *Decided here:* keep-awake
- *Decided here:* this replaces LyreBird's fixed 20 s, 10 s and 5 s escalation and its last-resort
- | `PixelFont` (`2623-2681`) | Dropped. Text is drawn by GDI+ in Segoe UI. *Decided here:* GDI+ can't load the UI's vendored WOFF2 fonts, and Segoe UI ships with Windows. |
- - Node.js 22.12 or newer with npm, unless `-SkipUi`. *Decided here:* this matches
- `assets\generated\`), and the self-test's throwaway engine. *Decided here:* building an
- - *Decided here:* `install.ps1 -Fake` makes the shortcut start `VoxPop.exe --fake`. M0's exit

**§5 Auth, secrets and paid calls**
- - *Decided here:* check 3 is new. Cookies aren't scoped by port, and `SameSite` counts every port of
- *Decided here:* under mirrored networking eth0 carries the LAN address. This PC's `.wslconfig`
- - *Decided here:* the policy admits only VoxPop's own files. The built `index.html` must hold no
- - *Decided here:* the review asked for a per-launch token in `/api/health` (review §5.1 item 16).
- `--bind-wsl-ip`; otherwise start-up fails with `VP_ERROR` code `startup` (§4). *Decided here:* the
- - *Decided here:* a bearer token kept apart from the cookie flow, so the UI's sign-in never changes
- - *Decided here:* one key per provider, not per engine (ChapterStream's
- - Precedence: the key file's key when it is set, otherwise the `ant` profile. *Decided here:* the
- *Decided here:* httpx logs each request's full URL at INFO, which LyreBird's root INFO level
- - *Decided here:* hosts get a private `HOME` inside the app home, so a library that writes to `~`
- - *Decided here:* REST adapters for ElevenLabs and Google keep the key header under VoxPop's control
- note's table). An estimate prices only the units beyond what's left. *Decided here:* months are UTC
- - *Decided here:* a confirmation is one-shot and bound to the exact action, so it can't be replayed
- Lab. A scope with no budget refuses paid runs (409 `budget_missing`). *Decided here:* PLAN §19.5

**§6 HTTP API v1**
- (LyreBird `app.py:667-668`). *Decided here:* a checked-in OpenAPI file gives an outside client a
- - *Decided here:* the M0 UI plays `/audio` and labels it "take (unmastered)": an audition other than
- - *Decided here:* one route for waits and costs, because PLAN §4.3 puts both on the same button.

**§7 Events (SSE)**
- - *Decided here:* the reuse note proposed `POST /api/events/subscribe`. `PUT` with the whole set is
- memory, rebuilt from the database only at start-up. *Decided here:* LyreBird decodes every runnable
- - *Decided here:* LyreBird drops the oldest events, which deltas can't afford: one lost
- - *Decided here:* splitting by `ui_clients` gives one notification per event, never two.

**§8 Worker protocol v1 (TTS hosts and the NQ worker)**
- *Decided here:* `PYTHONNOUSERSITE=1`, so a package in `~/.local/lib/python3.12` can never shadow
- `req_id`; an unknown field; a field of the wrong type. *Decided here:* unknown fields are
- *Decided here:* `code_sha256` and `registry_sha256` make the engine refuse a host started from code
- *Decided here:* a seed is an integer in [0, 2³²−1] unless the model declares a smaller range.
- hashes, transcript, preset). *Decided here:* a content-derived key means a re-derived reference
- - The worker applies the judge's fixed decoding settings (§16). *Decided here:* the command has no
- `precision`, `judge`. *Decided here:* the result goes to a file, as TTS audio does, because a
- hung host's evidence. *Decided here:* LyreBird queued `ping` behind the running command; answering
- *Decided here:* LyreBird's `loaded`, `unloaded`, `result` and `pong` become `done` and `models`.
- *Decided here:* LyreBird's cancel watchdog (`scheduler.py:1045-1064`), which SIGKILLed a worker 10

**§9 Fake workers, test tiers, the e2e harness and dev commands**
- - *Decided here:* fake mode never runs on the real home, library, lease directory or model cache,
- *Decided here:* with an all-zero revision no record can pass a fake take off as a real model's.
- the engine makes of it. *Decided here:* this is the review's "keyed by the audio's sha256", made
- - *Decided here:* tokens are removed before normalisation, because the normaliser and NQ would
- go-ahead for that day's window (PLAN §19.8; §17). *Decided here:* a flag that holds a date

**§10 GPU safety**
- - *Decided here:* the real path comes from the password database, not `$HOME` or `XDG_STATE_HOME`,
- - *Decided here:* a real-mode engine refuses the override, because a real engine on a private lease
- `xfs`, `btrfs` or `tmpfs`. *Decided here:* an allowlist, because `flock` on drvfs, 9p, FUSE or
- - *Decided here:* one waiter file per app, so two apps never write the same file. The holder note
- terminal event (§10.3.6). *Decided here:* one caller per OFD, so a host can never release a lock
- failure to at most 1.0 s; every new wait starts again at 0.1 s. *Decided here:* the cap keeps a
- segment boundaries (PLAN §6 Rule 1). *Decided here:* holding the lease across a whole job would
- - *Decided here:* a 2.0 s window, twice the longest polling gap.
- - *Decided here:* the engine, not the supervisor, takes the lease per request (the review proposed
- *Decided here:* three times the learned 90th percentile, because a slow but healthy call must not
- *Decided here:* quit finishes the current line rather than cancelling it, because a line costs
- need a restart, which you run." *Decided here:* two engines must never share the database, and a
- *Decided here:* four classes; the order follows PLAN §9.5 and puts recovery first, because no other
- - *Decided here:* the 10-minute bound on the warm preference equals the minimum residency, so a cold
- checked again every 10 s, one notice. *Decided here:* LyreBird warns and loads anyway
- never lowered below PLAN §6 Rule 3's minimums. *Decided here:* the Windows check is built (the
- 2,048. *Decided here:* weights pass through RAM on their way to the GPU, often twice.
- *Decided here:* one item's `oom` fails that item only, because one over-long line shouldn't stop a
- *Decided here:* alternating with LyreBird line by line would otherwise cost about 6 s of sampling
- - It runs while VoxPop holds the lease (`guard_check`). *Decided here:* PLAN §6 Rule 4 says
- owner (§10.8.6). *Decided here:* asking is the honest default until the baseline exists.
- *Decided here:* 1,536 MiB, the low end of the review's 1.5–2 GB, so a small resident model isn't
- `backend/services/narration_quality.py:1686`. *Decided here:* ChapterStream's MusicGen, AudioGen
- the same seed, because the interrupted attempt never finished. *Decided here:* two failures on
- - *Decided here:* "at most 2" counts incidents, not retries, following PLAN §6 Rule 5's "a segment
- - *Decided here:* 15 minutes for "unattended", and N = 5 commands for B3, because a fault the
- - *Decided here:* "settled" also needs half the host's memory back, because memory held by a crashed
- settle, VoxPop keeps holding it too. *Decided here:* LyreBird shouldn't start on a card in an
- - *Decided here:* the text, the seed and the thresholds. PLAN asks only for "finite, non-empty
- - *Decided here:* the backstop, so a dev engine without the launcher, or a lost event, still
- the newest 24 kept, so an engine crash doesn't lose it. *Decided here:* one streaming process
- the idle baseline is marked stale (§10.8.3). *Decided here:* PLAN §6 Rule 6 asks the owner to

**§11 The LyreBird lease patch**
- *Decided here:* every in-scope item is needed for lease v1 as PLAN §6 Rule 1 states it ("LyreBird's
- residual risks below. *Decided here:* a plain diff, not `git format-patch`, so the commit in

**§12 Database schema v1 and migrations**
- *Decided here:* schema v1 holds every table up to M1 plus the Lab core, and M2+ features (title and narration records, the production lock, deliveries, the LLM and spend ledgers, recordings, mixing) get migrations of their own. No real data exists before M1, so a broad v1 costs no migration, the Lab's records are in place before the first purge runs (M1b), and the M2+ designs aren't settled yet.
- - **Read-only connection.** Backups (§13.8) and the consistency checks (§12.10.1) use a second connection opened as `file:<path>?mode=ro` (a URI), so `VACUUM INTO` never holds the write lock. *Decided here:* LyreBird runs `VACUUM INTO` under its only connection's lock (`db.py:615-616`), which would stall the engine for seconds on a book-sized database.
- | `application_id` | `1448103760` (`0x56504F50`, "VPOP") | set by migration 1. *Decided here:* the engine refuses a LyreBird or other SQLite file opened by mistake |
- **Requirements.** SQLite 3.38.0 or newer, built with FTS5 (`PRAGMA compile_options` lists `ENABLE_FTS5`); JSON functions are built in from 3.38. The version is logged and recorded in `properties` at every open, and a T0 test asserts the requirement in the `control` environment (§14). *Decided here:* 3.38 gives STRICT tables and `json_valid` in CHECK constraints.
- 1. **STRICT tables.** Column types are only INTEGER, REAL, TEXT and BLOB, and SQLite refuses a value it can't store losslessly. *Decided here:* a type error then fails at the write, not at a later read.
- 8. **Closed and open enums.** A closed enum has a CHECK that lists every value the plan names, later milestones' included, because changing a CHECK means rebuilding the table (§12.9.4). An open enum belongs to another section and may grow, so it has no CHECK, and the database layer validates it against its owner's list: `incidents.kind` and `incidents.state` (§10), `recipes.precision` (§8), `flags
- 9. **Nothing is deleted.** The engine deletes rows only from `settings` (a reset to the default), `properties`, `perf_stats` (a reset) and `file_intents` (consumed, §13.4.4). Every other row is kept, and removal is a state or a `removed_at`, `archived_at` or `trashed_at` instant. Triggers refuse a DELETE on `takes`, `recipes`, `nq_checks`, `work_items`, `segment_texts`, `block_texts` and `render_s
- - **The block level.** *Decided here:* the manuscript has blocks (headings, paragraphs, scene breaks, footnotes and so on) inside chapters, and segments inside blocks, as PLAN §5.2 item 1 says. A block's text is stored once per manuscript revision in the append-only `block_texts`, and the trigger copies the newest into `blocks`. The manuscript at any revision is each block's newest text at or befo
- - **Text revisions.** A segment's text lives in `segment_texts`, one row per revision, and the trigger copies the newest into `segments`. `text_rev` counts from 1 per segment and goes up by exactly one whenever its manuscript text or its spoken text changes: a manuscript edit, a lexicon or normaliser change that alters this segment's spoken text, a line edit, or a Booth edit. *Decided here:* one c
- - **The Booth is a project.** *Decided here:* exactly one project of kind `booth` (title "Booth", folder `Projects/booth_<id6>`) with one chapter of kind `booth`, and each line performed in the Booth is a segment there, with no block and no role. Every take then has a segment, and Booth takes go through the same work items, NQ and storage as a book's. The engine creates the project and chapter in 
- - *Decided here:* `runtime` is part of the recipe, so a driver or torch change starts new recipes, and every take shows the software stack that made it (PLAN §6 Rule 6).
- If the UPDATE changes no row, the transaction rolls back and the result is late: §13.5.1 deletes its files and logs `late_result`. *Decided here:* the review's "compare-and-set on (attempt, text_rev)" (edit:B4#6) becomes a compare on the dispatch, which names the attempt exactly, plus a comparison of `text_rev` that decides whether the take is stale.
- - **Fixture databases.** `tools/make_fixture_db.py --milestone m<k>` drives a fake-mode engine through a scripted scenario that writes every table the milestone uses, then saves `engine/tests/fixtures/db/m<k>.db` (made with `VACUUM INTO`, at most 5 MB) and `m<k>.json` (`{"schema": 1, "user_version", "counts": {<table>: <rows>}, "rows": [a few expected rows]}`). *Decided here:* binary SQLite files,

**§13 Storage, provenance, mirrors, backups and retention**
- - *Decided here:* the working master lives here, because it is rebuilt after every change in Review; approval copies it into the library byte for byte, with no re-encoding (§13.2.3).
- - **Sidecars.** *Decided here:* every file VoxPop writes into the library has a `<file name>.json` sidecar. PLAN §5.3 gives library files a sidecar recipe, and a mirrored take's sidecar lets it be recovered even when the database is lost with the WSL disk (§13.7). Using the full file name keeps a sidecar from clashing with another file.
- Start-up recovery resolves any intent left behind (§13.5.2). `kind` is `take`, `nq_words`, `render`, `export`, `mirror`, `asset` or `listening_copy`. *Decided here:* one extra commit per write means a crash after the audio is written never loses that audio or stores it twice, a paid take included (PLAN §9.5).
- - if the peak is above 0 dBFS, applies one constant gain that brings it to −0.1 dBFS and records an `encode_gain` pass, and never clips. *Decided here:* levels are set later by level matching (PLAN §9.8), so a gain loses nothing and a clip would;
- - quantises to 24-bit without dither. *Decided here:* the encoding stays deterministic, and 24-bit quantisation noise (about −144 dBFS) is far below any noise floor;
- - **Peaks** for the waveform: N = min(600, frames) equal bins; for each bin, its lowest and highest sample as signed bytes, `round(x × 127)` clamped to ±127; stored as a BLOB of 2N bytes, lowest then highest per bin. *Decided here:* about 1.2 KB per take, against LyreBird's 600 JSON pairs per take (`db.py:399`; reuse note §3.5).
- | At least 50 files referenced in one root, and at least 20% of them missing | mark nothing in that root; report "the library folder looks wrong" with the counts; the notice asks you to check the library setting (§4). *Decided here:* a wrong or unmounted path must not turn into thousands of "audio missing" marks |
- **Adopting after a restore.** A take file with no row is adopted only when its mirror sidecar has `kind` `take`, a supported `schema` and this database's `db_uuid`; its record id matches the file name; the audio's SHA-256 matches the record; the take id isn't in use; its segment exists; and the recipe id derives from the recipe in the sidecar. Then the recipe (if absent) and the take are inserted 
- - Names are `voxpop-<YYYYMMDD-HHMMSSZ>-<reason>.db`, for example `voxpop-20261208-181500Z-premigrate-v1.db`, each with its `.db.json` sidecar (§13.3.5). *Decided here:* LyreBird's `lyrebird-<YYYYMMDD>.db` (`lifecycle.py:294-296`) allows one backup a day, while approvals and migrations need several, and the reason tells you which one to restore.
- | Superseded working masters | the file is deleted 1 h after it was superseded, and the row and manifest are kept (`file_state` `deleted`). *Decided here:* otherwise a master rebuilt after every change would keep every take it ever used |
- 10. Its chapter is approved, and both the chapter's approval and the take are at least `purge_age_floor_days` (14) old. *Decided here:* 14 days matches the 14 daily backups and leaves two weeks to reopen a chapter before its alternatives go.

**§14 Environments, locks and the model cache**
- 4. *Decided here:* `chatterbox-v3`, `qwen3tts` and `voxcpm2` use torch 2.12.1+cu130 from the
- 5. *Decided here:* `chatterbox-v3` takes the parity environment's version (from its
- - *Decided here:* install with uv rather than copy `~/.local/share/uv/python/cpython-3.12.13-…`, as
- (0.11.21 on 2026-12-08), saying how to change the pin. *Decided here:* the uv version decides which
- - *Decided here:* `CUDA_CACHE_PATH` joins the cache variables, for setup and for hosts (§14.8),
- - *Decided here:* `setup/tools.in` and `setup/tools.lock.txt` move to `setup/envs/tools/` as
- no sm_120 kernels) is handled by an override line, recorded in `pin_violations`. *Decided here:*
- *Decided here:* `cp -R` without preserving links, where LyreBird's `cp -a` (`setup-env.sh:51`)
- *Decided here:* the clone can't be rebuilt from upstream, and the source lives on the same WSL
- - *Decided here:* `PYTHONPYCACHEPREFIX` keeps start-up fast while an environment's files, and so
- `revision`, `licence`, `use`, and optional `copy_from`, `include` and `exclude`. *Decided here:* an

**§15 The parity engine (Chatterbox)**
- - *Decided here:* the voice-conversion model, which ChapterStream loads at start-up
- in the range 0–4,294,967,295 (2³² − 1). *Decided here:* ChapterStream allows no seed, but every
- - *Decided here:* the defaults are ChapterStream's engine fallbacks (`soundbooth_engine.py:143-148,
- ChapterStream moved its one V2 voice back to English for this reason. *Decided here:* no fix,
- *Decided here:* rendering the whole set twice measures the real spread of every cell instead of

**§16 NQ in M0**
- 16 kHz mono). *Decided here:* what is kept is what is judged, decoded the way ChapterStream's
- assumed equal (PLAN §10). *Decided here:* faster-whisper 1.2.1, the version ChapterStream's judge
- temperature fallback, which samples, gives the same transcript for the same file. *Decided here:*
- - *Decided here:* the fields are what can change the ASR output. The `nq` environment's lock hash is
- | `cpu_int8` | the provisional default | `CUDA_VISIBLE_DEVICES` empty and `device="cpu"` (§14.8). Not a GPU host: no lease, no arbiter, never inside a GPU section, so it runs beside any TTS host. An expendable helper for memory (§10). *Decided here:* it runs at `nice` 10, so a TTS host feeding the GPU wins any contention for the CPU |

**§17 GPU windows: probes and engine spikes**
- - *Decided here:* research notes keep `docs/research/`'s `YYYY-MM-DD-` names; everything else uses
- - *Decided here:* one sitting gives both the reference and a British, in-domain labelled set; the
- *Decided here:* intelligibility at WER 0.15 or lower separates "runs" from "makes speech", while
- - *Decided here:* SHA-256 rather than Python's `hash()`, which is salted per process, so a seed is
- - *Decided here:* these thresholds ask for an effect larger than both the engine's own variation

**§18 Studio shell**
- *Decided here:* no light theme (the reuse note's §3.8 offered one), because PLAN §3 and §4.1 ask for
- *Decided here:* a destructive or GPU-risky action (Stop a hung engine, Proceed beside another app)
- 8. *Decided here:* teal (hue 182°) and pass green (hue 128°) are 54° apart, because a play button
- machine values: ids, hashes, revisions, paths and versions. *Decided here:* mono for machine values
- - *Decided here:* files from the upstream releases rather than the `@fontsource` packages the review
- - *Decided here:* the SVGs are committed and a T0 test runs
- - *Decided here:* Segoe UI rather than Inter, because GDI+ can't load woff2, Segoe UI is Windows' own
- one as inline SVG, `aria-hidden` unless it has a `title`. *Decided here:* no icon library, so
- fades is lost (§0 rule 3). *Decided here:* the log is a popover anchored to the Messages button
- replaces it. *Decided here:* Chrome notifications arrive with the render queue in M1b, since M0 has
- *Decided here:* the engine writes the words once, so the UI, the tray (§4) and a later outside
- - *Decided here:* "Performing ch 9 · 312/1,840 · about 2 h left", not PLAN §4.2's example "Rendering
- backdrop: the room and the top bar stay usable. *Decided here:* non-modal, because a modal
- Settings › About links to it. *Decided here:* a separate entry rather than a route, so it can't
- `<size>-session-<name>.png`. *Decided here:* one mock at a time on 8696, so nothing touches 8697,
