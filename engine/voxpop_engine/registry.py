"""The engine registry: environments, hosts, models and ParamSpec v1 (SPEC §1.1.4, §8.6, §15.7-15.8, §16.2).

The registry is the engine's copy of what each host's ``ready.models`` reports. ``registry_sha256``
proves the two agree (§8.2). The capability manifest (§8.6) is a model's entry plus the kit's
measured probe results, read from ``capabilities/<engine>.json`` (D6).

Parameter validation follows §8.6 exactly and is strict: an unknown key, a wrong type, a boolean
where a number is wanted, a non-finite or out-of-range number, a non-NFC text, all raise
``ParamError`` (code ``bad_request``). Nothing is ever clamped or coerced, and a stored 0 is a
value (never ``value or default``). Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from .ids import canonical_json

PARAM_TYPES: Final = ("float", "int", "bool", "choice", "text")
ROLES: Final = ("voice", "pace", "sampling", "other")
UNITS: Final = ("st", "ratio", "s", "hz")
TASKS: Final = ("tts", "asr")
LICENCE_CLASSES: Final = ("production", "conditional", "evaluation_only")
CANCEL_MODES: Final = ("step", "call")
VOICE_INPUTS: Final = ("ref_audio", "ref_text", "preset", "embedding")

SEED_MIN: Final = 0
SEED_MAX: Final = 2**32 - 1
FAKE_MODEL_REV: Final = "0" * 40

_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_MODEL_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_HEX40_RE = re.compile(r"^[0-9a-f]{40}$")


class RegistryError(Exception):
    """The registry data itself is malformed (a programming error, not a bad request)."""


class ParamError(ValueError):
    """A parameter set is refused (``bad_request``, SPEC §8.6). ``details`` names the field."""

    code = "bad_request"

    def __init__(self, message: str, key: str | None = None, **details: Any):
        super().__init__(message)
        self.key = key
        self.details: dict[str, Any] = {"field": key, **details} if key else dict(details)


# ---------------------------------------------------------------------------
# ParamSpec v1
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Choice:
    value: str | int
    label: str


@dataclass(frozen=True)
class ParamSpec:
    """One setting a model accepts (SPEC §8.6)."""
    key: str
    label: str
    type: str
    default: Any
    optional: bool = False
    min: float | int | None = None
    max: float | int | None = None
    step: float | int | None = None
    choices: tuple[Choice, ...] = ()
    max_len: int | None = None
    role: str = "other"
    unit: str | None = None
    help: str = ""

    def __post_init__(self) -> None:
        if not _KEY_RE.match(self.key):
            raise RegistryError(f"param key {self.key!r} is not snake_case")
        if self.type not in PARAM_TYPES:
            raise RegistryError(f"{self.key}: bad type {self.type!r}")
        if self.role not in ROLES:
            raise RegistryError(f"{self.key}: bad role {self.role!r}")
        if self.unit is not None and (self.unit not in UNITS or self.type not in ("float", "int")):
            raise RegistryError(f"{self.key}: bad unit {self.unit!r}")
        if self.type in ("float", "int"):
            if self.min is None or self.max is None or self.min > self.max:
                raise RegistryError(f"{self.key}: numeric params need min <= max")
        elif self.min is not None or self.max is not None or self.step is not None:
            raise RegistryError(f"{self.key}: min/max/step are for float and int only")
        if self.type == "choice":
            if not self.choices:
                raise RegistryError(f"{self.key}: a choice param needs choices")
            if len({c.value for c in self.choices}) != len(self.choices):
                raise RegistryError(f"{self.key}: duplicate choice values")
        elif self.choices:
            raise RegistryError(f"{self.key}: choices are for choice params only")
        if self.type == "text":
            if self.max_len is None or self.max_len < 0:
                raise RegistryError(f"{self.key}: a text param needs max_len")
        elif self.max_len is not None:
            raise RegistryError(f"{self.key}: max_len is for text params only")
        if self.default is None:
            return
        try:
            self.check_value(self.default)
        except ParamError as exc:
            raise RegistryError(f"{self.key}: default is invalid: {exc}") from None

    def check_value(self, value: Any) -> Any:
        """Validate one non-null value; return it as the stored type. Never clamps."""
        k = self.key
        if self.type == "float":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ParamError(f"{k} must be a number", k)
            v = float(value)
            if not math.isfinite(v):
                raise ParamError(f"{k} must be finite", k)
            if not (self.min <= v <= self.max):
                raise ParamError(f"{k} must be between {self.min} and {self.max}", k,
                                 min=self.min, max=self.max)
            return v
        if self.type == "int":
            if isinstance(value, bool) or not isinstance(value, int):
                raise ParamError(f"{k} must be an integer", k)
            if not (self.min <= value <= self.max):
                raise ParamError(f"{k} must be between {self.min} and {self.max}", k,
                                 min=self.min, max=self.max)
            return value
        if self.type == "bool":
            if not isinstance(value, bool):
                raise ParamError(f"{k} must be true or false", k)
            return value
        if self.type == "choice":
            for c in self.choices:
                # bool is an int in Python: True must not match the choice 1.
                if type(c.value) is type(value) and c.value == value:
                    return c.value
            raise ParamError(f"{k} must be one of {[c.value for c in self.choices]}", k)
        # text
        if not isinstance(value, str):
            raise ParamError(f"{k} must be a string", k)
        if unicodedata.normalize("NFC", value) != value:
            raise ParamError(f"{k} must be NFC-normalised", k)
        if len(value) > self.max_len:
            raise ParamError(f"{k} is longer than {self.max_len} characters", k, limit_chars=self.max_len)
        return value

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"key": self.key, "label": self.label, "type": self.type,
                             "default": self.default, "optional": self.optional,
                             "role": self.role, "help": self.help}
        if self.type in ("float", "int"):
            d.update(min=self.min, max=self.max, step=self.step, unit=self.unit)
        if self.type == "choice":
            d["choices"] = [{"value": c.value, "label": c.label} for c in self.choices]
        if self.type == "text":
            d["max_len"] = self.max_len
        return d


def validate_params(specs: tuple[ParamSpec, ...] | list[ParamSpec],
                    params: dict[str, Any] | None) -> dict[str, Any]:
    """Validate ``params`` against ``specs`` (SPEC §8.6 rules 1-3); return every param resolved.

    Unknown keys are refused. Absent or null means the default; a null default on a
    non-optional param refuses the command. The result has one entry per spec (null for an
    optional param left to the model).
    """
    params = {} if params is None else params
    if not isinstance(params, dict):
        raise ParamError("params must be an object", "params")
    by_key = {s.key: s for s in specs}
    for key in params:
        if key not in by_key:
            raise ParamError(f"unknown param {key!r}", str(key))
    out: dict[str, Any] = {}
    for spec in specs:
        value = params.get(spec.key)
        if value is None:
            value = spec.default
            if value is None:
                if not spec.optional:
                    raise ParamError(f"{spec.key} is required", spec.key)
                out[spec.key] = None
                continue
        out[spec.key] = spec.check_value(value)
    return out


# ---------------------------------------------------------------------------
# ModelInfo
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ModelInfo:
    model_key: str
    engine: str
    task: str
    weights: str
    model_rev: str
    licence_class: str
    sample_rate: int
    languages: tuple[str, ...]
    max_chars: int
    cancel: str
    progress: tuple[str, ...]
    vram_budget_mb: int
    params: tuple[ParamSpec, ...] = ()
    lab_only: bool = False
    channels: int = 1
    voice: dict[str, Any] | None = None
    seed: dict[str, int] | None = None
    devices: dict[str, str] | None = None
    limits: dict[str, Any] = field(default_factory=dict)
    warmup: bool = False

    def __post_init__(self) -> None:
        if not _MODEL_KEY_RE.match(self.model_key):
            raise RegistryError(f"bad model key {self.model_key!r}")
        if self.task not in TASKS or self.licence_class not in LICENCE_CLASSES \
                or self.cancel not in CANCEL_MODES:
            raise RegistryError(f"{self.model_key}: bad task, licence_class or cancel")
        if not _HEX40_RE.match(self.model_rev):
            raise RegistryError(f"{self.model_key}: model_rev must be 40 hex")
        if len({p.key for p in self.params}) != len(self.params):
            raise RegistryError(f"{self.model_key}: duplicate param keys")
        if self.voice is not None and not set(self.voice["inputs"]) <= set(VOICE_INPUTS):
            raise RegistryError(f"{self.model_key}: bad voice inputs")
        if self.task == "tts" and self.voice is None:
            raise RegistryError(f"{self.model_key}: a tts model declares voice")

    def param(self, key: str) -> ParamSpec | None:
        return next((p for p in self.params if p.key == key), None)

    def validate_params(self, params: dict[str, Any] | None) -> dict[str, Any]:
        """The resolved params of a command (§8.6); ``seed`` is a param like the others."""
        return validate_params(self.params, params)

    def to_dict(self, *, installed: bool = True, fake: bool = False) -> dict[str, Any]:
        return {
            "model_key": self.model_key, "engine": self.engine, "task": self.task,
            "weights": self.weights,
            "model_rev": FAKE_MODEL_REV if fake else self.model_rev,
            "installed": installed, "licence_class": self.licence_class,
            "lab_only": self.lab_only, "sample_rate": self.sample_rate,
            "channels": self.channels, "languages": list(self.languages),
            "max_chars": self.max_chars, "voice": self.voice, "seed": self.seed,
            "cancel": self.cancel, "progress": list(self.progress),
            "params": [p.to_dict() for p in self.params], "devices": self.devices,
            "limits": dict(self.limits), "vram_budget_mb": self.vram_budget_mb,
            "warmup": self.warmup,
        }


# ---------------------------------------------------------------------------
# Chatterbox parameters (§15.7)
# ---------------------------------------------------------------------------

MTL_LANGUAGES: Final = ("ar", "da", "de", "el", "en", "es", "fi", "fr", "he", "hi", "it", "ja",
                        "ko", "ms", "nl", "no", "pl", "pt", "ru", "sv", "sw", "tr", "zh")
_LANGUAGE_NAMES: Final = {
    "ar": "Arabic", "da": "Danish", "de": "German", "el": "Greek", "en": "English",
    "es": "Spanish", "fi": "Finnish", "fr": "French", "he": "Hebrew", "hi": "Hindi",
    "it": "Italian", "ja": "Japanese", "ko": "Korean", "ms": "Malay", "nl": "Dutch",
    "no": "Norwegian", "pl": "Polish", "pt": "Portuguese", "ru": "Russian", "sv": "Swedish",
    "sw": "Swahili", "tr": "Turkish", "zh": "Chinese",
}

_CHATTERBOX_PARAMS: Final = (
    ParamSpec("exaggeration", "Exaggeration", "float", 0.5, min=0.0, max=1.0, step=0.05,
              role="voice", help="How strongly the delivery is emphasised."),
    ParamSpec("cfg_weight", "CFG weight", "float", 0.35, min=0.0, max=1.0, step=0.05,
              role="voice", help="Guidance towards the reference; also affects pace."),
    ParamSpec("temperature", "Temperature", "float", 0.8, min=0.05, max=2.0,
              role="sampling", help="Higher is more varied."),
    ParamSpec("repetition_penalty", "Repetition penalty", "float", 1.2, min=1.0, max=2.0,
              role="sampling"),
    ParamSpec("min_p", "Min-p", "float", 0.08, min=0.0, max=1.0, role="sampling"),
    ParamSpec("top_p", "Top-p", "float", 0.92, min=0.1, max=1.0, role="sampling"),
    ParamSpec("seed", "Seed", "int", None, optional=True, min=SEED_MIN, max=SEED_MAX,
              help="Null: the engine's seed schedule picks one."),
)

_MTL_LANGUAGE_PARAM: Final = ParamSpec(
    "language_id", "Language", "choice", "en",
    choices=tuple(Choice(c, _LANGUAGE_NAMES[c]) for c in MTL_LANGUAGES),
    help="Lab only.")

# The revisions of setup/models.lock.json (a test keeps them equal).
_CHATTERBOX_REV: Final = "5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18"
_WHISPER_REV: Final = "edaa852ec7e145841d8ffdb056a99866b5f0a478"
_WHISPER_TURBO_REV: Final = "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"

_TTS_VOICE: Final = {"inputs": ["ref_audio"], "default_voice": True, "cache_max": 4}
_SEED_RANGE: Final = {"min": SEED_MIN, "max": SEED_MAX}


def _chatterbox(key: str, languages: tuple[str, ...], params: tuple[ParamSpec, ...],
                lab_only: bool) -> ModelInfo:
    return ModelInfo(
        model_key=key, engine="chatterbox", task="tts", weights="chatterbox",
        model_rev=_CHATTERBOX_REV, licence_class="production", lab_only=lab_only,
        sample_rate=24000, channels=1, languages=languages, max_chars=1000,
        voice=dict(_TTS_VOICE), seed=dict(_SEED_RANGE), cancel="step",
        progress=("synthesize",), params=params, vram_budget_mb=6000, warmup=True)


def _whisper(key: str, rev: str) -> ModelInfo:
    return ModelInfo(
        model_key=key, engine="nq", task="asr", weights=key, model_rev=rev,
        licence_class="production", sample_rate=16000, channels=1, languages=("en",),
        max_chars=0, voice=None, seed=None, cancel="step", progress=("transcribe",),
        params=(), devices={"cpu": "int8", "cuda": "float16"},
        vram_budget_mb=3500 if key.endswith("turbo") else 4500, warmup=True)


MODELS: Final[dict[str, ModelInfo]] = {m.model_key: m for m in (
    _chatterbox("chatterbox-en", ("en",), _CHATTERBOX_PARAMS, lab_only=False),
    _chatterbox("chatterbox-mtl-v2", MTL_LANGUAGES,
                _CHATTERBOX_PARAMS + (_MTL_LANGUAGE_PARAM,), lab_only=True),
    _whisper("faster-whisper-large-v3", _WHISPER_REV),
    _whisper("faster-whisper-large-v3-turbo", _WHISPER_TURBO_REV),
)}


# ---------------------------------------------------------------------------
# Environments and hosts (§1.1.4)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EnvSpec:
    key: str
    what: str
    first_built: str
    host: bool = True          # False: not a model host (control, tools)


ENVIRONMENTS: Final[dict[str, EnvSpec]] = {e.key: e for e in (
    EnvSpec("control", "the engine's torch-free environment", "M0", host=False),
    EnvSpec("chatterbox", "the parity host: Chatterbox as in Serially", "M0"),
    EnvSpec("nq", "the NQ worker", "M0"),
    EnvSpec("chatterbox-v3", "Chatterbox Multilingual V3", "M0 window 2 spike; M4"),
    EnvSpec("qwen3tts", "Qwen3-TTS 1.7B", "M0 window 2; M4"),
    EnvSpec("voxcpm2", "VoxCPM2", "M0 window 2; M4"),
    EnvSpec("zonos3", "the ZONOS3 server's supervisor", "M0 window 2; M4"),
    EnvSpec("enhance", "clean-up and enhancement", "M3"),
    EnvSpec("lab", "Lab scorers", "M4-M5"),
    EnvSpec("tools", "setup tooling (setup/download_models.py)", "in use since 2026-12-08",
            host=False),
    EnvSpec("elevenlabs", "ElevenLabs (cloud)", "M4b"),
    EnvSpec("google-tts", "Google Cloud TTS: Chirp 3 HD and legacy (cloud)", "M4b"),
    EnvSpec("gemini-tts", "Gemini TTS (cloud)", "M4b"),
)}

# The hosts that exist in M0 and the models each serves.
HOSTS: Final[dict[str, tuple[str, ...]]] = {
    "chatterbox": ("chatterbox-en", "chatterbox-mtl-v2"),
    "nq": ("faster-whisper-large-v3", "faster-whisper-large-v3-turbo"),
}


def get_model(model_key: str) -> ModelInfo:
    try:
        return MODELS[model_key]
    except KeyError:
        raise ParamError(f"unknown model {model_key!r}", "model") from None


def host_models(host: str) -> list[ModelInfo]:
    """The registry entries a host serves, in key order."""
    if host not in HOSTS:
        raise RegistryError(f"unknown host {host!r}")
    return [MODELS[k] for k in sorted(HOSTS[host])]


def registry_entries(host: str, *, fake: bool = False) -> list[dict[str, Any]]:
    """The ``ready.models`` entries for ``host`` (§8.6), without the live ``installed`` flag."""
    return [m.to_dict(installed=True, fake=fake) for m in host_models(host)]


def registry_sha256(host: str, *, fake: bool = False) -> str:
    """SHA-256 of the canonical JSON of the entries ``host`` serves (§8.2, §1.4.3).

    ``installed`` is excluded: it is live state (§8.6), not registry data, and would make the
    engine's and the host's hashes differ whenever a snapshot folder appears.
    """
    entries = [{k: v for k, v in e.items() if k != "installed"}
               for e in registry_entries(host, fake=fake)]
    return hashlib.sha256(canonical_json(entries).encode("utf-8")).hexdigest()


def entries_sha256(entries: list[dict[str, Any]]) -> str:
    """The same hash for a ``ready.models`` list as a host reported it (sorted by key)."""
    stripped = [{k: v for k, v in e.items() if k != "installed"}
                for e in sorted(entries, key=lambda e: e["model_key"])]
    return hashlib.sha256(canonical_json(stripped).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Capability manifests (§8.6, §15.8; D6: capabilities/<engine>.json)
# ---------------------------------------------------------------------------

DEFAULT_CAPABILITIES_DIR: Final = Path(__file__).resolve().parent.parent.parent / "capabilities"

_CHATTERBOX_FACTS: Final = {
    "sample_format": "float32",
    "clone": {"ref_seconds_t3": 6, "ref_seconds_s3gen": 10},
    "design": False, "presets": False, "direction_tags": False,
    "safe_chars": 350,
    "per_call_ceiling_tokens": 1000,
    "watermark": "perth",
    "expected_call_s": 120, "expected_load_s": 180,
    "determinism_class": "not_run",
}


def capability_facts(model_key: str) -> dict[str, Any]:
    """The static capability rows of §15.8 for a model (the probes' measurements come later)."""
    m = get_model(model_key)
    if m.engine == "chatterbox":
        facts = json.loads(json.dumps(_CHATTERBOX_FACTS))
        facts["experimental"] = m.lab_only
        facts["narrates"] = not m.lab_only
        if m.lab_only:
            facts["known_issues"] = ["truncates real speech"]
        return facts
    return {"expected_call_s": 120, "expected_load_s": 180, "determinism_class": "not_run"}


def load_capabilities(engine: str, directory: Path | str | None = None) -> dict[str, Any]:
    """Read ``capabilities/<engine>.json``: ``{"models": {model_key: {...probe results...}}}``.

    A missing file is not an error (the probes have not run): it returns ``{}``.
    """
    if not _KEY_RE.match(engine.replace("-", "_")):
        raise RegistryError(f"bad engine key {engine!r}")
    path = Path(directory if directory is not None else DEFAULT_CAPABILITIES_DIR) / f"{engine}.json"
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    data = json.loads(text)
    if not isinstance(data, dict):
        raise RegistryError(f"{path.name} is not a JSON object")
    return data


def manifest(model_key: str, directory: Path | str | None = None, *,
             installed: bool = True, fake: bool = False) -> dict[str, Any]:
    """The capability manifest of a model: its ModelInfo, the §15.8 facts and measured probes.

    Measured values in ``capabilities/<engine>.json`` override the provisional facts. The
    ParamSpecs the UI and API may offer are those whose probe ``effect`` is true; a param
    the file does not mention is not offered (§8.6: only parameters with a measurable effect).
    """
    m = get_model(model_key)
    measured = load_capabilities(m.engine, directory).get("models", {}).get(model_key, {})
    out = m.to_dict(installed=installed, fake=fake)
    out["capabilities"] = {**capability_facts(model_key), **measured.get("capabilities", {})}
    probes = measured.get("probes", {})
    out["probes"] = probes
    out["offered_params"] = [p.key for p in m.params
                             if p.key == "seed" or probes.get(p.key, {}).get("effect") is True]
    return out
