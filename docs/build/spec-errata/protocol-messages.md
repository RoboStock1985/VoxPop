# protocol-messages: SPEC errata and decisions

Unit: `engine/voxpop_engine/protocol.py`, `engine/tests/test_protocol.py` (2026-12-09).

## Framing (§8.4)
- **1 MiB limit, measured exactly.** A line's bytes, its newline not counted, may be at most 1,048,576. `read_lines` enforces this however the reads split the line. LyreBird checked only the unterminated remainder, so a long line completed by a large read could get through. The limit applies both ways: `encode_line` refuses a longer event or command (`EventError`).
- **Naming the command in a refusal.** A refusal carries the line's `req_id` whenever that `req_id` is well formed and unused, so the client's command still gets its terminal event. `req_id` is null only when no usable one exists: a framing error, or a missing, malformed or reused `req_id` (§8.8 rule 4). The first line that carries a `req_id` uses it up, even if that line is refused for another reason. Order of checks: object, `req_id`, `cmd`, unknown fields, then field types and values.
- **Blank lines.** A line holding only whitespace is skipped with no answer, as LyreBird did. It is not answered with `bad_request`.
- **Strict JSON** (§1.4.2), in both directions (`loads_line`). Refused: a field name given twice, a number that overflows a double (`1e999` would become Infinity), a lone surrogate, nesting too deep for the parser (`RecursionError` is caught), and NaN or Infinity. Lines are written as real UTF-8 (`ensure_ascii=False`); the reader splits only on `\n`.

## Commands (§8.7)
- **Absent and null mean the same** for every optional field. `progress: null` means false.
- **`lease_wait_s`** is allowed only on the five leased commands (`load`, `unload`, `voice.prepare`, `tts.generate`, `asr.transcribe`). On `cancel`, `ping` or `shutdown` it is an unknown field. It must be at least 0.
- **`fault`.** In real mode, any `fault` that is not null is refused, `[]` included. In fake mode this module checks only the shape: a list of `{name, at, value}` objects, where `name` is snake_case, `at` is `[a-z]+` or null and `value` is a finite number or null. It fills in missing `at` and `value` as null. Checking names against the catalogue belongs to `faults.py` (§9.5.3).
- **`seed`** (§8.7.4 against the registry's `seed` ParamSpec). The seed travels only in the command's own `seed` field, and `params.seed` is refused (`bad_request`, details `param: "seed"`). `params_resolved.seed` is filled from the command's seed. `seed` is required for every model whose `seed` range isn't null, so it is required for both Chatterbox models.
- **`text`.** A `{{fault:` token is refused in both modes, because §9.5.1 says no token ever reaches a host. Text that isn't NFC is refused, never normalised. "Control character" means Unicode Cc (C0, DEL and C1), except `\n` and `\t`.
- **`language`.** TTS takes BCP 47 checked as `[a-z]{2,3}(-[A-Za-z0-9]{1,8})*`, with a lowercase primary subtag that must be in the model's `languages`. ASR takes `[a-z]{2}` only; null is refused (no automatic detection).
- **`voice_key`.** 1–64 characters of `[a-z0-9_.:-]`, the same grammar as `req_id` (the engine's `<voice id>:<16 hex>` fits). `voice.prepare` needs at least one input that isn't null. `embedding` (M4) is typed for now as a non-empty list of finite numbers; M4 may redefine it. `preset` is a short name (at most 200 characters, no control characters). `ref_text` must be NFC.
- **`evict` and `unload.model_keys`.** A listed key the host doesn't serve is refused, and so is a key listed twice. An absent or null `evict` means `[]`. `model_keys: []` unloads nothing.
- **Output paths** (`out_wav`, `out_json`). They must be absolute and normalised, end in `.wav` or `.json`, lie inside `tmp_dir` (resolved, at any depth) when the parser knows it, not exist yet, and have a parent folder that exists. Input paths (`audio`, `ref_audio`) are checked for shape only. Whether they can be read is the host's to report (for example `voice_invalid`).
- **Unknown model.** A `model_key` the host doesn't serve, or one of the wrong task, is `bad_request` (§8.12.1, "an unknown model").

## Events (§8.5, §8.8, §8.10)
- **Required fields.** `done_event` requires every documented payload field (`DONE_FIELDS`, taken from §8.7.1–§8.7.8 and §8.9.3, with the union of §8.7.5 and §8.9.3 for `asr.transcribe`). Extra fields are allowed, because clients ignore unknown fields (§1.6).
- **Writer guards** (`ProtocolWriter`):
  - A terminal event that is malformed or can't be encoded (NaN, over 1 MiB) is replaced by `error` `internal` for the same `req_id` and `cmd`, so the command still gets exactly one terminal event.
  - Any other malformed event is logged and dropped. A malformed `ready` raises `EventError` instead, so start-up fails.
  - Nothing is sent for a `req_id` after its terminal event.
  - `ready` is sent at most once.
  - A broken pipe sets `broken` and calls `on_broken` once. LyreBird exited 3 here; §8.17 makes it a drain, which the protocol-loop unit wires up.
- **Progress** (§8.8 rule 2, `ProgressLimiter`). `frac` is 0 at start and 1 at finish, and both are always sent. Updates in between are at least 0.1 s apart (with a 1 µs float tolerance). A value that decreases or is out of range is held at the bounds and not sent, since progress is only for display. This is unlike params, which are never clamped.
- **Messages** (§8.8 rule 3). The message is the first line, with control characters turned into spaces, redacted before truncation, and at most 1,000 characters (ending "…"). An empty message becomes the code name.
- **`app_version`** defaults to `config.VERSION` through a lazy import, because `config.py` isn't a worker-side module (§8.15).

## `code_sha256` (§8.5, §8.15)
- **Files covered:** the §8.15 list plus `backends/*.py`, `__init__.py` (it runs in every worker), and `ids.py` and `redact.py`, which worker-side modules import. Files that don't exist yet are skipped; the engine and its hosts read the same tree.
- **"Concatenated in path order"** is implemented as: for each file, sorted by relative path, `<rel path>\n<byte length>\n<bytes>`. Moving code from one file to another therefore still changes the hash.

## The client's checks of `ready` (§8.5, `check_ready`)
- A `ready` that says protocol 1 but has shape problems is `protocol_mismatch`.
- In real mode, an `env_lock_sha256` that is null or doesn't match is `env_mismatch`. That includes the case where the caller passed no expected lock.
- The checks run in table order and the first failure wins.

## Errors (§8.12.3, `classify_exception`)
- `OutOfMemoryError` and `AcceleratorError` are matched by class name anywhere in the MRO, so torch is never imported. Stubs with those names behave like the real classes.
- The CUDA markers are tested only on `RuntimeError` and its subclasses, as the SPEC says.
- **Conflict found:** CTranslate2's out-of-memory text, "CUDA failed with error out of memory", contains the fatal marker "CUDA failed with error". Decision: an adapter documents its out-of-memory equivalents through `oom=` (exception types or message substrings), and these are checked before the CUDA markers. **The faster-whisper adapter must pass `oom=("CUDA failed with error out of memory",)`**, or an out-of-memory error is treated as fatal.
- A `HostError` holds only strings and plain data, never the exception, so an `oom` can drop the failed call's tensors. A test checks this with a weakref.

## Found elsewhere (not this unit's files)
- **Registry `progress`.** `registry.py` sets `progress: ["synthesize"]` and `["transcribe"]`, but §8.6 says `progress` lists the *commands* that report progress (for example `tts.generate`, `asr.transcribe`, `load`). The protocol-loop and backend units should read it as command names. Follow-up for the registry owner: change the values to command names.
