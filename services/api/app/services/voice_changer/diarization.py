from __future__ import annotations

import asyncio
import math
import statistics
import struct
import uuid
import wave
from dataclasses import dataclass
from pathlib import Path

from app.services.media_engine import probe_media_duration, resolve_ffmpeg_bin

from .base import ProviderUnavailableError, VoiceChangerError, VoicePresetId


@dataclass(slots=True)
class DetectedSpeakerSegment:
    id: str
    speaker_id: str
    speaker_label: str
    suggested_gender: str  # "male" | "female" | "unknown"
    suggested_preset: VoicePresetId
    estimated_pitch_hz: float | None
    start_secs: float
    end_secs: float


@dataclass(slots=True)
class DetectedSpeakerSummary:
    speaker_id: str
    speaker_label: str
    suggested_gender: str
    suggested_preset: VoicePresetId
    avg_pitch_hz: float | None
    segment_count: int
    total_duration_secs: float


async def _to_mono_16k_wav(input_path: Path, out_wav: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    if not ffmpeg:
        raise ProviderUnavailableError("FFmpeg is required for speaker detection.")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    proc = await asyncio.create_subprocess_exec(
        ffmpeg,
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-acodec",
        "pcm_s16le",
        str(out_wav),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0 or not out_wav.exists():
        raise VoiceChangerError(f"Failed to prepare audio for speaker detection: {stderr.decode(errors='ignore')[:200]}")


def _estimate_pitch_hz(samples: list[float], sample_rate: int = 16000) -> float | None:
    """Estimate median fundamental frequency (F0) across 40ms frames via autocorrelation."""
    frame_size = int(sample_rate * 0.04)  # 40ms = 640 samples
    hop = int(sample_rate * 0.02)  # 20ms
    min_lag = int(sample_rate / 320)  # 320 Hz max
    max_lag = int(sample_rate / 75)   # 75 Hz min

    pitches: list[float] = []
    for start in range(0, len(samples) - frame_size, hop):
        frame = samples[start : start + frame_size]
        energy = sum(x * x for x in frame) / frame_size
        if energy < 0.0005:
            continue

        best_lag = 0
        best_corr = 0.0
        for lag in range(min_lag, min(max_lag, frame_size // 2)):
            num = 0.0
            den1 = 0.0
            den2 = 0.0
            for i in range(frame_size - lag):
                a = frame[i]
                b = frame[i + lag]
                num += a * b
                den1 += a * a
                den2 += b * b
            denom = math.sqrt(den1 * den2)
            if denom > 1e-9:
                corr = num / denom
                if corr > best_corr:
                    best_corr = corr
                    best_lag = lag

        if best_corr >= 0.45 and best_lag > 0:
            pitches.append(sample_rate / best_lag)

    if not pitches:
        return None
    return round(statistics.median(pitches), 1)


def _segment_wav_and_cluster(wav_path: Path) -> tuple[list[DetectedSpeakerSummary], list[DetectedSpeakerSegment]]:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if n_frames == 0:
        return [], []

    total_secs = n_frames / sr
    ints = struct.unpack(f"<{n_frames}h", raw)
    samples = [x / 32768.0 for x in ints]

    # Compute RMS energy in 50ms windows
    win = int(sr * 0.05)
    energies: list[float] = []
    for i in range(0, len(samples), win):
        chunk = samples[i : i + win]
        if not chunk:
            break
        rms = math.sqrt(sum(x * x for x in chunk) / len(chunk))
        energies.append(rms)

    if not energies:
        return [], []

    peak = max(energies)
    threshold = max(0.012, peak * 0.08)

    # Group contiguous active windows, bridging short pauses (< 0.35s = 7 windows)
    raw_spans: list[tuple[int, int]] = []
    in_speech = False
    seg_start = 0
    silence_run = 0
    max_bridge = 7

    for idx, rms in enumerate(energies):
        if rms >= threshold:
            if not in_speech:
                in_speech = True
                seg_start = idx
            silence_run = 0
        else:
            if in_speech:
                silence_run += 1
                if silence_run > max_bridge:
                    end_idx = idx - silence_run + 1
                    if end_idx > seg_start:
                        raw_spans.append((seg_start, end_idx))
                    in_speech = False
                    silence_run = 0

    if in_speech:
        end_idx = len(energies) - silence_run
        if end_idx > seg_start:
            raw_spans.append((seg_start, end_idx))

    if not raw_spans:
        raw_spans = [(0, len(energies))]

    # Filter out tiny blips < 0.25s unless it's the only segment
    spans = [(s, e) for s, e in raw_spans if (e - s) * 0.05 >= 0.25] or raw_spans

    seg_pitches: list[tuple[float, float, float | None]] = []
    for s_idx, e_idx in spans:
        start_sec = round(max(0.0, s_idx * 0.05), 2)
        end_sec = round(min(total_secs, e_idx * 0.05), 2)
        seg_samples = samples[s_idx * win : e_idx * win]
        pitch = _estimate_pitch_hz(seg_samples, sr)
        seg_pitches.append((start_sec, end_sec, pitch))

    # Cluster into Lower-pitch (Male-range < 165 Hz) vs Higher-pitch (Female-range >= 165 Hz)
    # Only create 2+ speakers if both pitch groups actually appear
    voiced_pitches = [p for _, _, p in seg_pitches if p is not None]
    has_low = any(p < 165.0 for p in voiced_pitches)
    has_high = any(p >= 165.0 for p in voiced_pitches)

    segments: list[DetectedSpeakerSegment] = []
    for idx, (start_sec, end_sec, pitch) in enumerate(seg_pitches):
        if has_low and has_high and pitch is not None:
            if pitch < 165.0:
                spk_id = "speaker_1"
                spk_label = "Speaker 1 (Male range)"
                gender = "male"
                preset: VoicePresetId = "male"
            else:
                spk_id = "speaker_2"
                spk_label = "Speaker 2 (Female range)"
                gender = "female"
                preset = "female"
        else:
            spk_id = "speaker_1"
            if pitch is None:
                gender = "unknown"
                preset = "narrator"
                spk_label = "Speaker 1"
            elif pitch < 165.0:
                gender = "male"
                preset = "male"
                spk_label = "Speaker 1 (Male range)"
            else:
                gender = "female"
                preset = "female"
                spk_label = "Speaker 1 (Female range)"

        segments.append(
            DetectedSpeakerSegment(
                id=f"seg_{idx + 1}_{uuid.uuid4().hex[:6]}",
                speaker_id=spk_id,
                speaker_label=spk_label,
                suggested_gender=gender,
                suggested_preset=preset,
                estimated_pitch_hz=pitch,
                start_secs=start_sec,
                end_secs=end_sec,
            )
        )

    # Summarize speakers
    by_speaker: dict[str, list[DetectedSpeakerSegment]] = {}
    for seg in segments:
        by_speaker.setdefault(seg.speaker_id, []).append(seg)

    summaries: list[DetectedSpeakerSummary] = []
    for spk_id, spk_segs in by_speaker.items():
        pitches = [s.estimated_pitch_hz for s in spk_segs if s.estimated_pitch_hz is not None]
        avg_p = round(statistics.mean(pitches), 1) if pitches else None
        total_dur = round(sum(max(0.0, s.end_secs - s.start_secs) for s in spk_segs), 2)
        first = spk_segs[0]
        summaries.append(
            DetectedSpeakerSummary(
                speaker_id=spk_id,
                speaker_label=first.speaker_label,
                suggested_gender=first.suggested_gender,
                suggested_preset=first.suggested_preset,
                avg_pitch_hz=avg_p,
                segment_count=len(spk_segs),
                total_duration_secs=total_dur,
            )
        )

    return summaries, segments


async def detect_speakers_in_media(media_path: Path, work_dir: Path) -> tuple[list[DetectedSpeakerSummary], list[DetectedSpeakerSegment]]:
    """Extract mono 16kHz WAV and detect speaker segments + pitch ranges."""
    work_dir.mkdir(parents=True, exist_ok=True)
    tmp_wav = work_dir / f"diarize_{uuid.uuid4().hex[:8]}.wav"
    try:
        await _to_mono_16k_wav(media_path, tmp_wav)
        return await asyncio.to_thread(_segment_wav_and_cluster, tmp_wav)
    finally:
        tmp_wav.unlink(missing_ok=True)
