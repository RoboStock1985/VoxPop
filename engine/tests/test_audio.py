"""Tests for audio.py: reading masters, QC flags (SPEC §15), waveform peaks and the preview WAV."""
from __future__ import annotations

import io
import json
import math
import struct
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from voxpop_engine import audio

SR = 32000


def tone(seconds: float, *, amp: float = 0.5, freq: float = 440.0, sr: int = SR,
         phase: float = math.pi / 2) -> np.ndarray:
    """Mono sine as float32 (frames, 1). The default phase starts at the peak (a cosine), so the
    very first sample is already loud and lead-silence measurements are exact."""
    t = np.arange(round(seconds * sr)) / sr
    return (amp * np.sin(2 * np.pi * freq * t + phase)).astype(np.float32)[:, None]


def silence(seconds: float, *, sr: int = SR, channels: int = 1) -> np.ndarray:
    return np.zeros((round(seconds * sr), channels), dtype=np.float32)


def amp_of(db: float) -> float:
    return 10 ** (db / 20)


def decode_wav_bytes(data: bytes) -> tuple[np.ndarray, int]:
    samples, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    return samples, sr


# ---------------------------------------------------------------------------
# read_audio
# ---------------------------------------------------------------------------

def test_read_audio_returns_float32_2d_for_mono(tmp_path: Path) -> None:
    data = tone(0.5)
    path = tmp_path / "mono.wav"
    sf.write(path, data, SR, subtype="FLOAT")
    samples, sr = audio.read_audio(path)
    assert sr == SR
    assert samples.dtype == np.float32
    assert samples.shape == (data.shape[0], 1)
    np.testing.assert_array_equal(samples, data)


def test_read_audio_scales_pcm16_and_keeps_stereo(tmp_path: Path) -> None:
    data = np.stack([np.full(100, 0.5), np.full(100, -0.25)], axis=1).astype(np.float32)
    path = tmp_path / "stereo16.wav"
    sf.write(path, data, 16000, subtype="PCM_16")
    samples, sr = audio.read_audio(str(path))
    assert sr == 16000
    assert samples.shape == (100, 2)
    np.testing.assert_allclose(samples, data, atol=1 / 32768)


def test_read_audio_frame_range(tmp_path: Path) -> None:
    data = np.arange(1000, dtype=np.float32)[:, None] / 1000
    path = tmp_path / "ramp.wav"
    sf.write(path, data, SR, subtype="FLOAT")
    samples, _ = audio.read_audio(path, start=100, stop=250)
    np.testing.assert_array_equal(samples, data[100:250])


def test_read_audio_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="not found"):
        audio.read_audio(tmp_path / "nope.wav")


def test_read_audio_unreadable_file(tmp_path: Path) -> None:
    path = tmp_path / "garbage.wav"
    path.write_bytes(b"this is not audio at all" * 10)
    with pytest.raises(ValueError, match="Cannot read audio file"):
        audio.read_audio(path)


def test_read_audio_rejects_bad_range(tmp_path: Path) -> None:
    path = tmp_path / "a.wav"
    sf.write(path, tone(0.1), SR, subtype="FLOAT")
    with pytest.raises(ValueError, match="Invalid frame range"):
        audio.read_audio(path, start=-1)
    with pytest.raises(ValueError, match="Invalid frame range"):
        audio.read_audio(path, start=10, stop=5)


# ---------------------------------------------------------------------------
# peak_dbfs / normalize_gain_db
# ---------------------------------------------------------------------------

def test_peak_dbfs_values() -> None:
    assert audio.peak_dbfs(np.array([0.0, 0.5, -0.25], dtype=np.float32)) == pytest.approx(
        20 * math.log10(0.5))
    assert audio.peak_dbfs(np.array([[0.1, -1.0]], dtype=np.float32)) == pytest.approx(0.0)
    assert audio.peak_dbfs(np.array([2.0], dtype=np.float32)) == pytest.approx(6.0206, abs=1e-3)


def test_peak_dbfs_of_silence_is_the_floor() -> None:
    assert audio.peak_dbfs(silence(1.0)) == audio.DB_FLOOR
    assert audio.peak_dbfs(np.zeros((0, 1), np.float32)) == audio.DB_FLOOR
    assert audio.peak_dbfs(np.array([1e-9], np.float32)) == audio.DB_FLOOR


def test_normalize_gain_db() -> None:
    assert audio.normalize_gain_db(-20.0, -1.0) == pytest.approx(19.0)
    assert audio.normalize_gain_db(3.0, -1.0) == pytest.approx(-4.0)
    assert audio.normalize_gain_db(-60.0, -1.0) == pytest.approx(59.0)  # boundary: not silent
    assert audio.normalize_gain_db(-60.01, -1.0) is None
    assert audio.normalize_gain_db(audio.DB_FLOOR, -1.0) is None


# ---------------------------------------------------------------------------
# analyze
# ---------------------------------------------------------------------------

QC_KEYS = ["peak_dbfs", "rms_dbfs", "lead_silence_s", "tail_silence_s", "clipped_samples",
           "dc_offset", "duration_s", "flags"]


def test_analyze_clean_tone() -> None:
    qc = audio.analyze(tone(2.0, amp=0.5), SR)
    assert list(qc) == QC_KEYS
    assert qc["flags"] == []
    assert qc["peak_dbfs"] == pytest.approx(-6.02, abs=0.01)
    assert qc["rms_dbfs"] == pytest.approx(-9.03, abs=0.01)  # sine RMS = peak / sqrt(2)
    assert qc["lead_silence_s"] == 0.0
    assert qc["tail_silence_s"] < 0.001
    assert qc["clipped_samples"] == 0
    assert qc["dc_offset"] == pytest.approx(0.0, abs=1e-4)
    assert qc["duration_s"] == 2.0
    json.dumps(qc, allow_nan=False)


def test_analyze_silent_take_is_flagged_and_json_safe() -> None:
    qc = audio.analyze(silence(2.0), SR)
    assert qc["flags"] == ["silent", "quiet", "lead_silence", "tail_silence"]
    assert qc["peak_dbfs"] == audio.DB_FLOOR
    assert qc["rms_dbfs"] == audio.DB_FLOOR
    assert qc["lead_silence_s"] == qc["tail_silence_s"] == 2.0
    # -inf would make Starlette's JSONResponse raise; the floor keeps it valid JSON.
    json.dumps(qc, allow_nan=False)


@pytest.mark.parametrize(("peak_db", "silent"), [(-61.0, True), (-59.0, False)])
def test_analyze_silent_threshold(peak_db: float, silent: bool) -> None:
    qc = audio.analyze(tone(1.0, amp=amp_of(peak_db)), SR)
    assert ("silent" in qc["flags"]) is silent
    assert "quiet" in qc["flags"]


def test_analyze_quiet_but_not_silent() -> None:
    qc = audio.analyze(tone(1.0, amp=amp_of(-45.0)), SR)
    assert qc["peak_dbfs"] == pytest.approx(-45.0, abs=0.01)
    assert qc["rms_dbfs"] == pytest.approx(-48.01, abs=0.02)
    # Lead/tail silence is measured against -50 dBFS, so a -45 dBFS tone has none.
    assert qc["flags"] == ["quiet"]


def test_analyze_quiet_threshold() -> None:
    # RMS -39 dBFS -> not quiet; -41 -> quiet (sine: RMS = peak - 3.01 dB).
    assert "quiet" not in audio.analyze(tone(1.0, amp=amp_of(-35.99)), SR)["flags"]
    assert "quiet" in audio.analyze(tone(1.0, amp=amp_of(-37.99)), SR)["flags"]


@pytest.mark.parametrize(("count", "flagged"), [(10, False), (11, True)])
def test_analyze_clipping_needs_more_than_ten_samples(count: int, flagged: bool) -> None:
    data = tone(1.0, amp=0.5)
    data[1000:1000 + count, 0] = np.where(np.arange(count) % 2 == 0, 1.0, -0.9995)
    qc = audio.analyze(data, SR)
    assert qc["clipped_samples"] == count
    assert ("clipping" in qc["flags"]) is flagged


def test_analyze_counts_samples_beyond_full_scale() -> None:
    qc = audio.analyze(tone(1.0, amp=1.5), SR)  # unnormalised float master
    assert qc["peak_dbfs"] == pytest.approx(3.52, abs=0.01)
    assert qc["clipped_samples"] > 10
    assert "clipping" in qc["flags"]


@pytest.mark.parametrize(("offset", "flagged"), [(0.02, True), (-0.02, True), (0.005, False)])
def test_analyze_dc_offset(offset: float, flagged: bool) -> None:
    qc = audio.analyze(tone(1.0, amp=0.3) + np.float32(offset), SR)
    assert qc["dc_offset"] == pytest.approx(offset, abs=1e-3)
    assert ("dc_offset" in qc["flags"]) is flagged


def test_analyze_dc_offset_reports_the_worst_channel() -> None:
    left = tone(1.0, amp=0.3) + np.float32(0.03)
    right = tone(1.0, amp=0.3) - np.float32(0.03)
    qc = audio.analyze(np.concatenate([left, right], axis=1), SR)
    assert abs(qc["dc_offset"]) == pytest.approx(0.03, abs=1e-3)  # channels do not cancel out
    assert "dc_offset" in qc["flags"]


@pytest.mark.parametrize(("lead", "flagged"), [(0.6, True), (0.4, False)])
def test_analyze_lead_silence(lead: float, flagged: bool) -> None:
    qc = audio.analyze(np.concatenate([silence(lead), tone(1.0)]), SR)
    assert qc["lead_silence_s"] == pytest.approx(lead, abs=1e-3)
    assert ("lead_silence" in qc["flags"]) is flagged
    assert "tail_silence" not in qc["flags"]


@pytest.mark.parametrize(("tail", "flagged"), [(1.2, True), (0.8, False)])
def test_analyze_tail_silence(tail: float, flagged: bool) -> None:
    qc = audio.analyze(np.concatenate([tone(1.0), silence(tail)]), SR)
    assert qc["tail_silence_s"] == pytest.approx(tail, abs=1e-3)
    assert ("tail_silence" in qc["flags"]) is flagged
    assert "lead_silence" not in qc["flags"]


def test_analyze_low_level_noise_still_counts_as_silence() -> None:
    hiss = (np.random.default_rng(3).uniform(-1, 1, (round(0.7 * SR), 1))
            * amp_of(-55.0)).astype(np.float32)
    qc = audio.analyze(np.concatenate([hiss, tone(1.0)]), SR)
    assert qc["lead_silence_s"] == pytest.approx(0.7, abs=1e-3)
    assert "lead_silence" in qc["flags"]


def test_analyze_one_loud_channel_ends_the_silence() -> None:
    stereo = np.concatenate([silence(1.0), tone(1.0)], axis=1)
    qc = audio.analyze(stereo, SR)
    assert qc["lead_silence_s"] == 0.0
    assert "silent" not in qc["flags"]


def test_analyze_accepts_1d_mono() -> None:
    qc = audio.analyze(tone(1.0)[:, 0], SR)
    assert qc["duration_s"] == 1.0
    assert qc["flags"] == []


def test_analyze_empty_audio() -> None:
    qc = audio.analyze(np.zeros((0, 1), np.float32), SR)
    assert qc["duration_s"] == 0.0
    assert qc["flags"] == ["silent", "quiet"]
    json.dumps(qc, allow_nan=False)


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_analyze_rejects_non_finite_samples(bad: float) -> None:
    data = tone(0.5)
    data[100, 0] = bad
    with pytest.raises(ValueError, match="NaN or infinite"):
        audio.analyze(data, SR)


@pytest.mark.parametrize("sr", [0, -1, 32000.0, True, "32000"])
def test_analyze_rejects_bad_sample_rate(sr: object) -> None:
    with pytest.raises(ValueError, match="Sample rate"):
        audio.analyze(tone(0.1), sr)  # type: ignore[arg-type]


def test_analyze_rejects_channels_first_arrays() -> None:
    with pytest.raises(ValueError, match=r"\(channels, frames\)"):
        audio.analyze(tone(1.0).T, SR)


def test_analyze_rejects_integer_audio() -> None:
    with pytest.raises(ValueError, match="floating point"):
        audio.analyze(np.zeros((100, 1), dtype=np.int16), SR)


# ---------------------------------------------------------------------------
# compute_peaks
# ---------------------------------------------------------------------------

def test_peaks_default_shape_and_rounding() -> None:
    peaks = audio.compute_peaks(tone(1.0, amp=0.8))
    assert len(peaks) == audio.PEAK_BUCKETS == 600
    for low, high in peaks:
        assert isinstance(low, float) and isinstance(high, float)
        assert low <= high
        assert round(low, 3) == low and round(high, 3) == high
    assert max(high for _, high in peaks) == pytest.approx(0.8, abs=1e-3)
    assert min(low for low, _ in peaks) == pytest.approx(-0.8, abs=1e-3)


def test_peaks_bucket_values() -> None:
    # 6 buckets of 10 samples; bucket k spans -k/10 .. +k/10.
    data = np.concatenate([np.linspace(-k / 10, k / 10, 10) for k in range(6)])
    peaks = audio.compute_peaks(data.astype(np.float32), n=6)
    assert peaks == [[-k / 10, k / 10] for k in range(6)]


def test_peaks_cover_every_sample_when_buckets_do_not_divide_evenly() -> None:
    rng = np.random.default_rng(5)
    data = rng.uniform(-0.9, 0.9, (1001, 1)).astype(np.float32)
    peaks = np.array(audio.compute_peaks(data, n=600))
    assert peaks.shape == (600, 2)
    assert peaks[:, 0].min() == pytest.approx(round(float(data.min()), 3))
    assert peaks[:, 1].max() == pytest.approx(round(float(data.max()), 3))


def test_peaks_mix_stereo_down_to_mono() -> None:
    left = tone(0.5, amp=0.6)
    assert audio.compute_peaks(np.concatenate([left, -left], axis=1), n=50) == [[0.0, 0.0]] * 50
    const = np.concatenate([np.full((100, 1), 0.5), np.full((100, 1), 0.3)], axis=1)
    assert audio.compute_peaks(const.astype(np.float32), n=4) == [[0.4, 0.4]] * 4


def test_peaks_for_audio_shorter_than_n() -> None:
    data = np.array([0.1, 0.2, 0.3, 0.4, 0.5], dtype=np.float32)
    peaks = audio.compute_peaks(data, n=10)
    assert len(peaks) == 10
    assert peaks == [[v, v] for v in (0.1, 0.1, 0.2, 0.2, 0.3, 0.3, 0.4, 0.4, 0.5, 0.5)]


def test_peaks_of_empty_audio() -> None:
    assert audio.compute_peaks(np.zeros((0, 1), np.float32), n=8) == [[0.0, 0.0]] * 8


def test_peaks_never_contain_negative_zero() -> None:
    data = np.full((600, 1), -0.0001, dtype=np.float32)
    text = json.dumps(audio.compute_peaks(data))
    assert "-0.0" not in text


@pytest.mark.parametrize("n", [0, -5, 2.5, True, "600"])
def test_peaks_reject_bad_bucket_count(n: object) -> None:
    with pytest.raises(ValueError, match="bucket count"):
        audio.compute_peaks(tone(0.1), n=n)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# preview_wav_bytes
# ---------------------------------------------------------------------------

def test_preview_is_a_16bit_pcm_wav() -> None:
    data = tone(1.0, amp=0.2)
    wav = audio.preview_wav_bytes(data, SR)
    assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"
    assert wav[12:16] == b"fmt "
    fmt_tag, channels, rate, _byte_rate, _align, bits = struct.unpack("<HHIIHH", wav[20:36])
    assert (fmt_tag, channels, rate, bits) == (1, 1, SR, 16)  # WAVE_FORMAT_PCM
    info = sf.info(io.BytesIO(wav))
    assert info.subtype == "PCM_16"
    assert info.frames == data.shape[0]


@pytest.mark.parametrize("source_db", [-20.0, -1.0, 6.0])
def test_preview_peak_lands_on_minus_1_dbfs(source_db: float) -> None:
    samples, _ = decode_wav_bytes(audio.preview_wav_bytes(tone(1.0, amp=amp_of(source_db)), SR))
    assert audio.peak_dbfs(samples) == pytest.approx(-1.0, abs=0.05)


def test_preview_custom_target() -> None:
    samples, _ = decode_wav_bytes(audio.preview_wav_bytes(tone(1.0, amp=0.05), SR, -6.0))
    assert audio.peak_dbfs(samples) == pytest.approx(-6.0, abs=0.05)


def test_preview_applies_no_gain_to_silence() -> None:
    samples, _ = decode_wav_bytes(audio.preview_wav_bytes(silence(1.0), SR))
    assert not samples.any()
    # A -70 dBFS hum stays at -70 dBFS instead of being blown up by 69 dB.
    hum, _ = decode_wav_bytes(audio.preview_wav_bytes(tone(1.0, amp=amp_of(-70.0)), SR))
    assert audio.peak_dbfs(hum) == pytest.approx(-70.0, abs=1.0)


def test_preview_keeps_channels_and_rate() -> None:
    stereo = np.concatenate([tone(0.5, sr=16000), tone(0.5, amp=0.1, sr=16000)], axis=1)
    samples, sr = decode_wav_bytes(audio.preview_wav_bytes(stereo, 16000))
    assert sr == 16000
    assert samples.shape == stereo.shape


def test_preview_clamps_instead_of_wrapping() -> None:
    raw = audio.preview_wav_bytes(tone(0.5, amp=0.3), SR, target_peak_dbfs=0.0)
    ints, _ = sf.read(io.BytesIO(raw), dtype="int16", always_2d=True)
    reference = tone(0.5, amp=0.3)
    # Full scale maps to the largest positive value; nothing wrapped around to the opposite sign.
    assert ints.max() == 32767
    assert not np.any((reference > 0.1) & (ints < 0))


@pytest.mark.parametrize("target", [0.5, float("nan"), float("inf"), "loud", True])
def test_preview_rejects_bad_target(target: object) -> None:
    with pytest.raises(ValueError, match="Preview target"):
        audio.preview_wav_bytes(tone(0.1), SR, target)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# encode_take (SPEC §13.4.5)
# ---------------------------------------------------------------------------

def _host_wav(path: Path, data: np.ndarray, sr: int = SR) -> Path:
    sf.write(str(path), data, sr, format="WAV", subtype="FLOAT")
    return path


def test_encode_take_round_trips_to_24_bit_flac(tmp_path: Path) -> None:
    src = _host_wav(tmp_path / "h.wav", tone(1.0, amp=0.5))
    dest = tmp_path / "t.flac"
    info = audio.encode_take(src, dest)
    meta = sf.info(str(dest))
    assert (meta.format, meta.subtype, meta.samplerate) == ("FLAC", "PCM_24", SR)
    a, _ = audio.read_audio(src)
    b, _ = audio.read_audio(dest)
    assert a.shape == b.shape == (info["frames"], 1)
    assert np.max(np.abs(a - b)) < 2.0 ** -22
    assert info["qc"]["passes"] == [] and info["qc"]["encode_gain_db"] == 0.0
    assert info["duration_s"] == pytest.approx(1.0)


def test_encode_take_peak_over_full_scale_gets_gain_not_clip(tmp_path: Path) -> None:
    x = tone(0.5, amp=2.0)
    info = audio.encode_take(_host_wav(tmp_path / "h.wav", x), tmp_path / "t.flac")
    out, _ = audio.read_audio(tmp_path / "t.flac")
    assert info["qc"]["passes"] == ["encode_gain"]
    assert info["peak_dbfs"] == pytest.approx(-0.1, abs=0.01)
    # one constant gain: the shape is preserved (a clip would flatten the tops)
    ratio = out[:, 0] / x[:, 0]
    sel = np.abs(x[:, 0]) > 0.1
    assert np.allclose(ratio[sel], ratio[sel][0], rtol=1e-3)


def test_encode_take_at_exactly_full_scale_is_not_gained(tmp_path: Path) -> None:
    x = tone(0.2, amp=1.0)
    info = audio.encode_take(_host_wav(tmp_path / "h.wav", x), tmp_path / "t.flac")
    assert info["qc"]["passes"] == []


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_encode_take_refuses_non_finite(tmp_path: Path, bad: float) -> None:
    x = tone(0.1)
    x[5, 0] = bad
    dest = tmp_path / "t.flac"
    with pytest.raises(audio.BadAudio) as e:
        audio.encode_take(_host_wav(tmp_path / "h.wav", x), dest)
    assert e.value.code == "bad_audio" and not dest.exists()


def test_encode_take_refuses_empty_and_unreadable(tmp_path: Path) -> None:
    dest = tmp_path / "t.flac"
    with pytest.raises(audio.BadAudio):
        audio.encode_take(_host_wav(tmp_path / "e.wav", np.zeros((0, 1), np.float32)), dest)
    junk = tmp_path / "j.wav"
    junk.write_bytes(b"not audio")
    with pytest.raises(audio.BadAudio):
        audio.encode_take(junk, dest)
    with pytest.raises(audio.BadAudio):
        audio.encode_take(tmp_path / "missing.wav", dest)
    assert not dest.exists()


def test_encode_take_qc_values(tmp_path: Path) -> None:
    x = np.concatenate([silence(0.5), tone(0.5, amp=0.3)])
    info = audio.encode_take(_host_wav(tmp_path / "h.wav", x), tmp_path / "t.flac", fault="x")
    assert info["qc"]["silence_frac"] == pytest.approx(0.5, abs=0.03)
    assert info["qc"]["fault"] == "x"
    assert abs(info["qc"]["dc_offset"]) < 0.001
    assert info["rms_dbfs"] < info["peak_dbfs"]


def test_encode_take_is_deterministic(tmp_path: Path) -> None:
    src = _host_wav(tmp_path / "h.wav", tone(0.3))
    audio.encode_take(src, tmp_path / "a.flac")
    audio.encode_take(src, tmp_path / "b.flac")
    assert (tmp_path / "a.flac").read_bytes() == (tmp_path / "b.flac").read_bytes()
