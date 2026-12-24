from __future__ import annotations

import asyncio
import math
from pathlib import Path

import httpx

from app.services.media_engine import probe_media_duration, resolve_ffmpeg_bin

from .base import (
    ProviderCapability,
    ProviderUnavailableError,
    UnsupportedVoiceOptionError,
    VoiceChangeRequest,
    VoiceChangerError,
    VoiceChangerProvider,
    VoicePresetInfo,
)

VOICE_PRESETS: list[VoicePresetInfo] = [
    VoicePresetInfo(id="male", label="Male", description="Lowered vocal formant and warm mid-range."),
    VoicePresetInfo(id="female", label="Female", description="Raised vocal pitch and bright presence."),
    VoicePresetInfo(id="deep", label="Deep", description="Rich, resonant low-register voice."),
    VoicePresetInfo(id="narrator", label="Narrator", description="Balanced broadcast clarity with light compression."),
]

_PRESET_BASE_SEMITONES: dict[str, float] = {
    "male": -3.5,
    "female": 4.0,
    "deep": -6.5,
    "narrator": -2.0,
}

_PRESET_EQ_FILTERS: dict[str, str] = {
    "male": "equalizer=f=180:t=q:w=1.2:g=3,equalizer=f=3200:t=q:w=1.5:g=1.5",
    "female": "equalizer=f=220:t=q:w=1.2:g=-2,equalizer=f=4200:t=q:w=1.5:g=3",
    "deep": "equalizer=f=110:t=q:w=1.0:g=5,equalizer=f=3000:t=q:w=1.5:g=-1,acompressor=threshold=-18dB:ratio=3:attack=10:release=120",
    "narrator": "highpass=f=80,equalizer=f=160:t=q:w=1.2:g=2,equalizer=f=3500:t=q:w=1.5:g=2.5,acompressor=threshold=-16dB:ratio=2.5:attack=8:release=100",
}


def _atempo_chain(factor: float) -> list[str]:
    """Build valid FFmpeg atempo filters (each stage must be in [0.5, 2.0])."""
    filters: list[str] = []
    remaining = max(0.25, min(4.0, factor))
    while remaining > 2.0:
        filters.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        filters.append("atempo=0.5")
        remaining /= 0.5
    filters.append(f"atempo={remaining:.4f}")
    return filters


async def _run_ffmpeg(args: list[str]) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    if not ffmpeg:
        raise ProviderUnavailableError("FFmpeg binary is not available on this system.")
    proc = await asyncio.create_subprocess_exec(
        ffmpeg,
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise VoiceChangerError(f"FFmpeg audio processing failed: {stderr.decode(errors='ignore')[:300]}", status_code=500)


async def extract_audio_for_voice_changer(video_path: Path, output_wav_path: Path) -> Path:
    """Extract clean 44.1kHz stereo WAV audio from an uploaded MP4 video."""
    output_wav_path.parent.mkdir(parents=True, exist_ok=True)
    await _run_ffmpeg(
        [
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(output_wav_path),
        ]
    )
    return output_wav_path


async def replace_video_audio_preserve_stream(video_path: Path, converted_audio_path: Path, output_video_path: Path) -> Path:
    """Replace video's audio track while preserving original resolution, frame rate, and duration."""
    output_video_path.parent.mkdir(parents=True, exist_ok=True)
    duration = probe_media_duration(video_path)
    args = [
        "-y",
        "-i",
        str(video_path),
        "-i",
        str(converted_audio_path),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-af",
        "apad",
    ]
    if duration and duration > 0:
        args.extend(["-t", f"{duration:.3f}"])
    else:
        args.append("-shortest")
    args.extend(["-movflags", "+faststart", str(output_video_path)])
    await _run_ffmpeg(args)
    return output_video_path


async def render_audio_to_mp4(audio_path: Path, output_video_path: Path) -> Path:
    """Wrap converted audio into a clean 1280x720 MP4 container when audio-only input is exported as MP4."""
    output_video_path.parent.mkdir(parents=True, exist_ok=True)
    duration = probe_media_duration(audio_path) or 1.0
    await _run_ffmpeg(
        [
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=#101116:s=1280x720:r=24:d={duration:.3f}",
            "-i",
            str(audio_path),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-tune",
            "stillimage",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_video_path),
        ]
    )
    return output_video_path


async def convert_multi_speaker_segments(
    *,
    provider: VoiceChangerProvider,
    input_audio_path: Path,
    output_audio_path: Path,
    output_format: str,
    segments: list[dict],
    language: str,
    speed: float,
    pitch_semitones: float,
    emotion: str,
    api_key: str | None,
    base_url: str | None,
    model_id: str | None,
    work_dir: Path,
) -> Path:
    """Convert each speaker segment with its assigned preset and assemble into one timeline track."""
    work_dir.mkdir(parents=True, exist_ok=True)
    total_duration = probe_media_duration(input_audio_path) or 1.0
    valid_segments = [s for s in segments if float(s["end_secs"]) > float(s["start_secs"])]
    if not valid_segments:
        raise VoiceChangerError("No valid speaker segments provided for multi-speaker conversion.")

    segment_wavs: list[tuple[float, Path]] = []
    try:
        for idx, seg in enumerate(valid_segments):
            start = max(0.0, float(seg["start_secs"]))
            end = min(total_duration, float(seg["end_secs"]))
            if end <= start:
                continue
            preset = seg["preset"]
            raw_slice = work_dir / f"slice_{idx}.wav"
            await _run_ffmpeg(
                [
                    "-y",
                    "-ss",
                    f"{start:.3f}",
                    "-to",
                    f"{end:.3f}",
                    "-i",
                    str(input_audio_path),
                    "-vn",
                    "-ac",
                    "2",
                    "-ar",
                    "44100",
                    "-acodec",
                    "pcm_s16le",
                    str(raw_slice),
                ]
            )
            if preset == "keep_original":
                segment_wavs.append((start, raw_slice))
            else:
                conv_slice = work_dir / f"conv_{idx}.wav"
                await provider.convert(
                    VoiceChangeRequest(
                        input_audio_path=raw_slice,
                        output_audio_path=conv_slice,
                        output_format="wav",
                        preset=preset,
                        language=language,
                        speed=speed,
                        pitch_semitones=pitch_semitones,
                        emotion=emotion,  # type: ignore[arg-type]
                        api_key=api_key,
                        base_url=base_url,
                        model_id=model_id,
                    )
                )
                segment_wavs.append((start, conv_slice))

        if not segment_wavs:
            raise VoiceChangerError("All speaker segments were empty or out of range.")

        # Assemble on a silent 44.1kHz stereo base of exact total_duration using adelay + amix
        inputs: list[str] = [
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r=44100:cl=stereo:d={total_duration:.3f}",
        ]
        filter_parts: list[str] = []
        mix_labels: list[str] = ["[0:a]"]

        for idx, (start_sec, seg_path) in enumerate(segment_wavs, start=1):
            inputs.extend(["-i", str(seg_path)])
            delay_ms = int(round(start_sec * 1000))
            label = f"[s{idx}]"
            filter_parts.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms}{label}")
            mix_labels.append(label)

        n_inputs = len(mix_labels)
        filter_parts.append(
            f"{''.join(mix_labels)}amix=inputs={n_inputs}:duration=first:normalize=0[outa]"
        )

        output_audio_path.parent.mkdir(parents=True, exist_ok=True)
        codec_args = ["-c:a", "libmp3lame", "-b:a", "192k"] if output_format == "mp3" else ["-c:a", "pcm_s16le"]
        await _run_ffmpeg(
            [
                *inputs,
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[outa]",
                "-t",
                f"{total_duration:.3f}",
                *codec_args,
                str(output_audio_path),
            ]
        )
        return output_audio_path
    finally:
        for p in work_dir.glob("*.wav"):
            p.unlink(missing_ok=True)


class LocalFFmpegPresetProvider(VoiceChangerProvider):
    """Local acoustic voice preset converter powered by FFmpeg DSP filters."""

    provider_id = "local_ffmpeg"
    display_name = "Local Acoustic Presets (FFmpeg)"
    supported_languages = ["en", "km"]
    supported_presets = ["male", "female", "deep", "narrator"]
    supports_speed = True
    supports_pitch = True
    supports_emotion = False
    requires_api_key = False

    def capability(self, *, has_api_key: bool = False, base_url: str | None = None) -> ProviderCapability:
        ffmpeg_ok = resolve_ffmpeg_bin() is not None
        return ProviderCapability(
            provider_id=self.provider_id,
            display_name=self.display_name,
            is_available=ffmpeg_ok,
            unavailable_reason=None if ffmpeg_ok else "FFmpeg is not installed.",
            supported_languages=list(self.supported_languages),
            supported_presets=list(self.supported_presets),
            supports_speed=self.supports_speed,
            supports_pitch=self.supports_pitch,
            supports_emotion=self.supports_emotion,
            requires_api_key=False,
            notes="Runs locally with zero external API keys. Emotion control is not supported by acoustic DSP.",
        )

    async def convert(self, req: VoiceChangeRequest) -> Path:
        if req.language not in self.supported_languages:
            raise UnsupportedVoiceOptionError(f"Language '{req.language}' is not supported by {self.display_name}.")
        if req.preset not in self.supported_presets:
            raise UnsupportedVoiceOptionError(f"Preset '{req.preset}' is not supported by {self.display_name}.")

        total_semitones = _PRESET_BASE_SEMITONES[req.preset] + req.pitch_semitones
        pitch_ratio = math.pow(2.0, total_semitones / 12.0)
        sample_rate = 44100
        shifted_rate = int(round(sample_rate * pitch_ratio))

        # Shift pitch via asetrate+aresample, then compensate duration with atempo, then apply user speed & EQ
        filter_parts = [
            f"aresample={sample_rate}",
            f"asetrate={shifted_rate}",
            f"aresample={sample_rate}",
            *_atempo_chain((1.0 / pitch_ratio) * req.speed),
            _PRESET_EQ_FILTERS[req.preset],
        ]
        af_chain = ",".join(filter_parts)

        req.output_audio_path.parent.mkdir(parents=True, exist_ok=True)
        codec_args = ["-c:a", "libmp3lame", "-b:a", "192k"] if req.output_format == "mp3" else ["-c:a", "pcm_s16le"]
        await _run_ffmpeg(
            [
                "-y",
                "-i",
                str(req.input_audio_path),
                "-vn",
                "-af",
                af_chain,
                *codec_args,
                str(req.output_audio_path),
            ]
        )
        return req.output_audio_path


class LocalRVCProvider(VoiceChangerProvider):
    """Modular adapter for a local RVC (Retrieval-based Voice Conversion) inference server."""

    provider_id = "local_rvc"
    display_name = "Local RVC Model Server"
    supported_languages = ["en", "km"]
    supported_presets = ["male", "female", "deep", "narrator"]
    supports_speed = True
    supports_pitch = True
    supports_emotion = False
    requires_api_key = False

    def capability(self, *, has_api_key: bool = False, base_url: str | None = None) -> ProviderCapability:
        configured = bool(base_url and base_url.strip())
        return ProviderCapability(
            provider_id=self.provider_id,
            display_name=self.display_name,
            is_available=configured,
            unavailable_reason=None
            if configured
            else "Local RVC server URL is not configured. Add an RVC provider URL in AI Models (e.g. http://127.0.0.1:7865).",
            supported_languages=list(self.supported_languages),
            supported_presets=list(self.supported_presets),
            supports_speed=self.supports_speed,
            supports_pitch=self.supports_pitch,
            supports_emotion=self.supports_emotion,
            requires_api_key=False,
            notes="Connects to your local RVC inference server for neural voice conversion.",
        )

    async def convert(self, req: VoiceChangeRequest) -> Path:
        if not req.base_url:
            raise ProviderUnavailableError("Local RVC server URL is not configured.")
        if req.language not in self.supported_languages:
            raise UnsupportedVoiceOptionError(f"Language '{req.language}' is not supported by {self.display_name}.")

        endpoint = f"{req.base_url.rstrip('/')}/convert"
        pitch_shift = int(round(_PRESET_BASE_SEMITONES.get(req.preset, 0.0) + req.pitch_semitones))

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                with req.input_audio_path.open("rb") as fh:
                    res = await client.post(
                        endpoint,
                        files={"audio": (req.input_audio_path.name, fh, "audio/wav")},
                        data={
                            "preset": req.preset,
                            "pitch": str(pitch_shift),
                            "speed": str(req.speed),
                            "model_id": req.model_id or req.preset,
                        },
                    )
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(f"Could not reach Local RVC server at {endpoint}: {exc}") from exc

        if res.status_code >= 400:
            raise VoiceChangerError(f"Local RVC server returned HTTP {res.status_code}: {res.text[:200]}", status_code=502)

        raw_out = req.output_audio_path.with_suffix(".rvc_raw.wav")
        raw_out.parent.mkdir(parents=True, exist_ok=True)
        raw_out.write_bytes(res.content)

        codec_args = ["-c:a", "libmp3lame", "-b:a", "192k"] if req.output_format == "mp3" else ["-c:a", "pcm_s16le"]
        await _run_ffmpeg(["-y", "-i", str(raw_out), *codec_args, str(req.output_audio_path)])
        raw_out.unlink(missing_ok=True)
        return req.output_audio_path


class ExternalSpeechToSpeechProvider(VoiceChangerProvider):
    """Modular adapter for external Speech-to-Speech APIs (e.g., ElevenLabs)."""

    provider_id = "elevenlabs_sts"
    display_name = "ElevenLabs Speech-to-Speech"
    supported_languages = ["en"]
    supported_presets = ["male", "female", "deep", "narrator"]
    supports_speed = False
    supports_pitch = False
    supports_emotion = True
    requires_api_key = True

    _DEFAULT_VOICE_MAP = {
        "male": "ErXwobaYiN019PkySvjV",
        "female": "EXAVITQu4vr4xnSDxMaL",
        "deep": "VR6AewLTigWG4xSOukaG",
        "narrator": "pNInz6obpgDQGcFmaJgB",
    }

    def capability(self, *, has_api_key: bool = False, base_url: str | None = None) -> ProviderCapability:
        return ProviderCapability(
            provider_id=self.provider_id,
            display_name=self.display_name,
            is_available=has_api_key,
            unavailable_reason=None
            if has_api_key
            else "External Speech-to-Speech API key is not configured in AI Models.",
            supported_languages=list(self.supported_languages),
            supported_presets=list(self.supported_presets),
            supports_speed=self.supports_speed,
            supports_pitch=self.supports_pitch,
            supports_emotion=self.supports_emotion,
            requires_api_key=True,
            notes="Cloud Speech-to-Speech. Supports English and emotion style controls; Khmer is not supported on this adapter.",
        )

    async def convert(self, req: VoiceChangeRequest) -> Path:
        if not req.api_key:
            raise ProviderUnavailableError("External Speech-to-Speech API key is not configured.")
        if req.language not in self.supported_languages:
            raise UnsupportedVoiceOptionError(
                f"Language '{req.language}' is not supported by {self.display_name}. Supported languages: {', '.join(self.supported_languages)}."
            )

        voice_id = req.model_id or self._DEFAULT_VOICE_MAP.get(req.preset, self._DEFAULT_VOICE_MAP["narrator"])
        base = (req.base_url or "https://api.elevenlabs.io").rstrip("/")
        endpoint = f"{base}/v1/speech-to-speech/{voice_id}"

        style_map = {"neutral": 0.0, "calm": 0.15, "energetic": 0.65, "dramatic": 0.85}
        stability_map = {"neutral": 0.55, "calm": 0.75, "energetic": 0.35, "dramatic": 0.30}

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                with req.input_audio_path.open("rb") as fh:
                    res = await client.post(
                        endpoint,
                        headers={"xi-api-key": req.api_key},
                        files={"audio": (req.input_audio_path.name, fh, "audio/wav")},
                        data={
                            "model_id": "eleven_english_sts_v2",
                            "voice_settings": (
                                f'{{"stability":{stability_map.get(req.emotion, 0.55)},'
                                f'"similarity_boost":0.75,"style":{style_map.get(req.emotion, 0.0)}}}'
                            ),
                        },
                    )
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(f"External Speech-to-Speech request failed: {exc}") from exc

        if res.status_code in (401, 403):
            raise ProviderUnavailableError("External Speech-to-Speech API key was rejected.")
        if res.status_code >= 400:
            raise VoiceChangerError(f"External Speech-to-Speech returned HTTP {res.status_code}: {res.text[:200]}", status_code=502)

        raw_mp3 = req.output_audio_path.with_suffix(".ext_raw.mp3")
        raw_mp3.parent.mkdir(parents=True, exist_ok=True)
        raw_mp3.write_bytes(res.content)

        if req.output_format == "mp3":
            raw_mp3.replace(req.output_audio_path)
        else:
            await _run_ffmpeg(["-y", "-i", str(raw_mp3), "-c:a", "pcm_s16le", str(req.output_audio_path)])
            raw_mp3.unlink(missing_ok=True)
        return req.output_audio_path
