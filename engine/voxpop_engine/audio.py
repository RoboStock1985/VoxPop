"""Audio analysis for takes: reading masters, QC, waveform peaks and the preview stream.

SPEC §8 (interface) and §15 (QC dict and flag thresholds). numpy + soundfile only: the engine
control process imports this module, so it must never import torch.

Conventions
-----------
* Audio arrays are float32 shaped (frames, channels), the layout the GPU worker writes. 1-D arrays
  are accepted as mono.
* Levels are dBFS relative to full scale 1.0. Every dB figure is floored at ``DB_FLOOR`` because
  silence has no finite level and -inf is not valid JSON (Starlette's JSONResponse rejects it).
* Non-finite samples (NaN/inf, e.g. from a numerically broken generation) raise ``ValueError``
  instead of producing NaN statistics that would silently poison the database and the UI.
"""
from __future__ import annotations

import io
import math
import os
from typing import Any, Final

import numpy as np
import soundfile as sf
from numpy.typing import ArrayLike, NDArray

AudioArray = NDArray[np.float32]

# Floor for every dB value we report (see module docstring); far below any audible signal.
DB_FLOOR: Final[float] = -120.0

# QC thresholds, SPEC §15.
SILENT_PEAK_DBFS: Final[float] = -60.0    # 'silent': peak below this
QUIET_RMS_DBFS: Final[float] = -40.0      # 'quiet': RMS below this
CLIP_LEVEL: Final[float] = 0.999          # a sample at |x| >= this counts as clipped
CLIP_MAX_SAMPLES: Final[int] = 10         # 'clipping': more clipped samples than this
DC_OFFSET_MAX: Final[float] = 0.01        # 'dc_offset': |mean| above this
SILENCE_LEVEL_DBFS: Final[float] = -50.0  # lead/tail silence = samples below this level
LEAD_SILENCE_MAX_S: Final[float] = 0.5    # 'lead_silence': more silence than this at the start
TAIL_SILENCE_MAX_S: Final[float] = 1.0    # 'tail_silence': more silence than this at the end

PEAK_BUCKETS: Final[int] = 600            # default waveform resolution (SPEC §8)
# The preview plays at the level of the default export preset ('video_edit': peak -1 dBFS).
PREVIEW_TARGET_DBFS: Final[float] = -1.0

# A "(frames, channels)" array with more channels than this is almost certainly a transposed
# (channels, frames) tensor; refusing it beats silently analysing nonsense.
_MAX_CHANNELS: Final[int] = 8


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def read_audio(path: str | os.PathLike[str], *, start: int = 0,
               stop: int | None = None) -> tuple[AudioArray, int]:
    """Read an audio file as float32 (frames, channels) plus its sample rate.

    ``start``/``stop`` select a frame range (stop exclusive) so callers can read just the part
    they need, e.g. the trimmed region of an export.

    Raises FileNotFoundError if the file is missing and ValueError if it cannot be decoded.
    """
    file_path = os.fspath(path)
    if start < 0 or (stop is not None and stop < start):
        raise ValueError(f"Invalid frame range start={start} stop={stop} for {file_path}")
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"Audio file not found: {file_path}")
    try:
        data, sample_rate = sf.read(file_path, start=start, stop=stop, dtype="float32",
                                    always_2d=True)
    except sf.SoundFileError as exc:
        raise ValueError(f"Cannot read audio file {file_path}: {exc}") from exc
    return np.ascontiguousarray(data, dtype=np.float32), int(sample_rate)


# ---------------------------------------------------------------------------
# Levels
# ---------------------------------------------------------------------------

def peak_dbfs(audio: ArrayLike) -> float:
    """Sample peak of all channels in dBFS (``DB_FLOOR`` for silent or empty audio)."""
    frames = _frames(audio)
    if frames.size == 0:
        return DB_FLOOR
    return _amplitude_db(float(np.max(np.abs(frames))))


def normalize_gain_db(peak_db: float, target_dbfs: float) -> float | None:
    """Gain in dB that moves a signal peaking at ``peak_db`` to ``target_dbfs``.

    Returns None for silent audio (peak below SILENT_PEAK_DBFS): normalising it would only lift
    the noise floor by 60+ dB. The preview and every peak-normalised export use this one function,
    so what the user hears in the app is exactly the level the export gets (SPEC ground rule 6).
    """
    if peak_db < SILENT_PEAK_DBFS:
        return None
    return target_dbfs - peak_db


# ---------------------------------------------------------------------------
# QC
# ---------------------------------------------------------------------------

def analyze(audio: ArrayLike, sr: int) -> dict[str, Any]:
    """Quality-check a take (SPEC §15).

    Returns ``{"peak_dbfs", "rms_dbfs", "lead_silence_s", "tail_silence_s", "clipped_samples",
    "dc_offset", "duration_s", "flags"}``. Flags are independent conditions (a silent take is
    also 'quiet' and has lead/tail silence). The 'short' flag needs the requested duration, so the
    scheduler adds it, not this function.
    """
    frames = _frames(audio)
    rate = _sample_rate(sr)
    n_frames = frames.shape[0]
    duration = n_frames / rate

    if n_frames == 0:
        peak_db = rms_db = DB_FLOOR
        lead = tail = 0.0
        clipped = 0
        dc = 0.0
    else:
        magnitude = np.abs(frames)
        peak_db = _amplitude_db(float(magnitude.max()))
        # float64 accumulation: summing millions of float32 squares loses precision.
        rms_db = _power_db(float(np.square(frames, dtype=np.float64).mean()))
        # A frame is "sound" when any channel reaches the silence threshold (per-sample level,
        # like ffmpeg's silencedetect), so a single loud channel ends the lead silence.
        sound = magnitude.max(axis=1) >= _db_amplitude(SILENCE_LEVEL_DBFS)
        sounding = np.flatnonzero(sound)
        if sounding.size:
            lead = sounding[0] / rate
            tail = (n_frames - 1 - sounding[-1]) / rate
        else:
            lead = tail = duration
        clipped = int(np.count_nonzero(magnitude >= CLIP_LEVEL))
        # Report the channel with the largest offset: averaging channels could cancel a real
        # +offset on one channel against a -offset on the other.
        means = frames.mean(axis=0, dtype=np.float64)
        dc = float(means[int(np.argmax(np.abs(means)))])

    flags: list[str] = []
    if peak_db < SILENT_PEAK_DBFS:
        flags.append("silent")
    if rms_db < QUIET_RMS_DBFS:
        flags.append("quiet")
    if clipped > CLIP_MAX_SAMPLES:
        flags.append("clipping")
    if abs(dc) > DC_OFFSET_MAX:
        flags.append("dc_offset")
    if lead > LEAD_SILENCE_MAX_S:
        flags.append("lead_silence")
    if tail > TAIL_SILENCE_MAX_S:
        flags.append("tail_silence")

    # Flags are decided on unrounded values; rounding only keeps the JSON readable.
    return {
        "peak_dbfs": round(peak_db, 2),
        "rms_dbfs": round(rms_db, 2),
        "lead_silence_s": round(float(lead), 3),
        "tail_silence_s": round(float(tail), 3),
        "clipped_samples": clipped,
        "dc_offset": round(dc, 4) + 0.0,  # + 0.0 turns -0.0 into 0.0
        "duration_s": round(duration, 3),
        "flags": flags,
    }


# ---------------------------------------------------------------------------
# Waveform
# ---------------------------------------------------------------------------

def compute_peaks(audio: ArrayLike, n: int = PEAK_BUCKETS) -> list[list[float]]:
    """Waveform overview: exactly ``n`` buckets of ``[min, max]`` of the mono mix-down.

    Values are the raw sample values (not normalised; they can exceed 1.0 for an unnormalised
    master), rounded to 3 decimals. Audio shorter than ``n`` frames is stretched: each bucket shows
    the frame it falls on, so the UI always gets ``n`` bars. Empty audio gives ``n`` x ``[0, 0]``.
    """
    if isinstance(n, bool) or not isinstance(n, (int, np.integer)) or n < 1:
        raise ValueError(f"Peak bucket count must be a positive integer, got {n!r}")
    buckets = int(n)
    frames = _frames(audio)
    total = frames.shape[0]
    if total == 0:
        return [[0.0, 0.0] for _ in range(buckets)]
    mono = frames[:, 0] if frames.shape[1] == 1 else frames.mean(axis=1)

    if total >= buckets:
        # floor(i * total / n) is strictly increasing when total >= n, so no bucket is empty
        # (reduceat would return a single element, not a reduction, for an empty bucket).
        starts = (np.arange(buckets, dtype=np.int64) * total) // buckets
        lows = np.minimum.reduceat(mono, starts)
        highs = np.maximum.reduceat(mono, starts)
    else:
        lows = highs = mono[(np.arange(buckets, dtype=np.int64) * total) // buckets]

    pairs: list[list[float]] = np.stack([_round3(lows), _round3(highs)], axis=1).tolist()
    return pairs


# ---------------------------------------------------------------------------
# Preview
# ---------------------------------------------------------------------------

def preview_wav_bytes(audio: ArrayLike, sr: int,
                      target_peak_dbfs: float = PREVIEW_TARGET_DBFS) -> bytes:
    """16-bit PCM WAV of ``audio`` peak-normalised to ``target_peak_dbfs``.

    Same gain as the default export preset ('video_edit': peak -1 dBFS) via
    ``normalize_gain_db``; silent audio gets no gain. Channel layout and sample rate are kept
    (the browser resamples). Samples are clamped to [-1, 1] before conversion because libsndfile
    does not clip float->int conversions by default and an overflow would wrap into a loud click.
    """
    frames = _frames(audio)
    rate = _sample_rate(sr)
    if (isinstance(target_peak_dbfs, bool) or not isinstance(target_peak_dbfs, (int, float))
            or not math.isfinite(target_peak_dbfs) or target_peak_dbfs > 0.0):
        raise ValueError(f"Preview target must be a finite level <= 0 dBFS, got {target_peak_dbfs!r}")
    gain_db = normalize_gain_db(peak_dbfs(frames), float(target_peak_dbfs))
    scaled = frames if gain_db is None else frames * np.float32(_db_amplitude(gain_db))
    buffer = io.BytesIO()
    sf.write(buffer, np.clip(scaled, -1.0, 1.0), rate, format="WAV", subtype="PCM_16")
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Take encoding (SPEC §13.4.5)
# ---------------------------------------------------------------------------

ENCODE_PEAK_TARGET_DBFS: Final[float] = -0.1   # a peak above 0 dBFS is brought to this
SILENCE_WINDOW_S: Final[float] = 0.010
TAKE_SILENCE_DBFS: Final[float] = -60.0


class BadAudio(ValueError):
    """A host's WAV is unreadable, empty or holds non-finite samples (error code ``bad_audio``)."""

    code = "bad_audio"


def silence_fraction(frames: AudioArray, sr: int) -> float:
    """Share of whole 10 ms windows whose RMS is below -60 dBFS (0.0 if shorter than a window)."""
    win = max(1, int(round(sr * SILENCE_WINDOW_S)))
    n = frames.shape[0] // win
    if n == 0:
        return 0.0
    block = frames[: n * win].astype(np.float64)
    power = np.square(block).reshape(n, win, -1).mean(axis=(1, 2))
    return float(np.count_nonzero(power < _db_amplitude(TAKE_SILENCE_DBFS) ** 2)) / n


def encode_take(src: str | os.PathLike[str], dest: str | os.PathLike[str], *,
                fault: str | None = None) -> dict[str, Any]:
    """Check a host's float32 WAV and write it as a 24-bit FLAC at its native rate.

    Raises BadAudio (nothing written) for an unreadable file, zero frames or any non-finite
    sample. A peak above 0 dBFS gets one constant gain to -0.1 dBFS, recorded as an
    ``encode_gain`` pass (never a clip). 24-bit quantisation is undithered, so output is
    deterministic. Returns frames, duration_s, sample_rate, channels, peak_dbfs, rms_dbfs
    (of the written audio) and qc (dc_offset, silence_frac, encode_gain_db, fault, passes).
    """
    try:
        data, rate = read_audio(src)
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        raise BadAudio(f"unreadable audio: {exc}") from exc
    if data.shape[0] == 0:
        raise BadAudio("audio has zero frames")
    if not np.isfinite(data).all():
        raise BadAudio("audio contains NaN or infinite samples")

    gain_db = 0.0
    passes: list[str] = []
    peak = float(np.max(np.abs(data)))
    if peak > 1.0:
        gain_db = ENCODE_PEAK_TARGET_DBFS - _amplitude_db(peak)
        # float64 multiply, then back to float32: the peak lands at -0.1 dBFS to within rounding.
        data = (data.astype(np.float64) * _db_amplitude(gain_db)).astype(np.float32)
        passes.append("encode_gain")
    data = np.clip(data, -1.0, 1.0)  # only guards float rounding; the gain already fits

    sf.write(os.fspath(dest), data, rate, format="FLAC", subtype="PCM_24")

    # Report on what was written: the 24-bit decode of the file.
    out, _ = read_audio(dest)
    means = out.mean(axis=0, dtype=np.float64)
    return {
        "frames": int(out.shape[0]),
        "duration_s": out.shape[0] / rate,
        "sample_rate": rate,
        "channels": int(out.shape[1]),
        "peak_dbfs": round(peak_dbfs(out), 2),
        "rms_dbfs": round(_power_db(float(np.square(out, dtype=np.float64).mean())), 2),
        "qc": {
            "dc_offset": round(float(means[int(np.argmax(np.abs(means)))]), 4) + 0.0,
            "silence_frac": round(silence_fraction(out, rate), 4),
            "encode_gain_db": round(gain_db, 3),
            "fault": fault,
            "passes": passes,
        },
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _frames(audio: ArrayLike) -> AudioArray:
    """Validate ``audio`` and return it as a float32 (frames, channels) array."""
    arr = np.asarray(audio)
    if not np.issubdtype(arr.dtype, np.floating):
        raise ValueError(f"Audio must be floating point (full scale 1.0), got dtype {arr.dtype}")
    if arr.ndim == 1:
        arr = arr[:, np.newaxis]
    elif arr.ndim != 2:
        raise ValueError(f"Audio must be 1-D or (frames, channels), got shape {arr.shape}")
    if not 1 <= arr.shape[1] <= _MAX_CHANNELS:
        raise ValueError(
            f"Audio must be (frames, channels) with 1-{_MAX_CHANNELS} channels, got shape "
            f"{arr.shape}; was it passed as (channels, frames)?")
    frames = arr.astype(np.float32, copy=False)
    if not np.isfinite(frames).all():
        raise ValueError("Audio contains NaN or infinite samples")
    return frames


def _sample_rate(sr: int) -> int:
    if isinstance(sr, bool) or not isinstance(sr, (int, np.integer)) or sr <= 0:
        raise ValueError(f"Sample rate must be a positive integer, got {sr!r}")
    return int(sr)


def _amplitude_db(amplitude: float) -> float:
    if amplitude <= 0.0:
        return DB_FLOOR
    return max(DB_FLOOR, 20.0 * math.log10(amplitude))


def _power_db(power: float) -> float:
    if power <= 0.0:
        return DB_FLOOR
    return max(DB_FLOOR, 10.0 * math.log10(power))


def _db_amplitude(db: float) -> float:
    # float(): typeshed types float ** float as Any (a negative base could give a complex).
    return float(10.0 ** (db / 20.0))


def _round3(values: NDArray[np.floating[Any]]) -> NDArray[np.float64]:
    # Round in float64 (float32 has no exact 3-decimal values either way, but float64 prints
    # cleanly), and add 0.0 so -0.0 becomes 0.0 in the JSON.
    rounded = np.round(values.astype(np.float64), 3) + 0.0
    return rounded.astype(np.float64, copy=False)
