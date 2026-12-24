from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path

from app.core.config import settings


def resolve_ffmpeg_bin() -> str | None:
    if settings.ffmpeg_path and Path(settings.ffmpeg_path).exists():
        return settings.ffmpeg_path
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    return None


def resolve_ffprobe_bin() -> str | None:
    if settings.ffprobe_path and Path(settings.ffprobe_path).exists():
        return settings.ffprobe_path
    return shutil.which("ffprobe")


def probe_media_duration(file_path: Path) -> float | None:
    """Return media duration in seconds using ffprobe or ffmpeg stderr."""
    ffprobe = resolve_ffprobe_bin()
    if ffprobe:
        try:
            proc = subprocess.run(
                [
                    ffprobe,
                    "-v",
                    "quiet",
                    "-print_format",
                    "json",
                    "-show_format",
                    str(file_path),
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0:
                data = json.loads(proc.stdout)
                dur = data.get("format", {}).get("duration")
                if dur is not None:
                    return round(float(dur), 2)
        except Exception:
            pass

    ffmpeg = resolve_ffmpeg_bin()
    if not ffmpeg:
        return None
    try:
        proc = subprocess.run(
            [ffmpeg, "-i", str(file_path)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
        if m:
            hrs, mins, secs = int(m.group(1)), int(m.group(2)), float(m.group(3))
            return round(hrs * 3600 + mins * 60 + secs, 2)
    except Exception:
        pass
    return None


async def extract_audio_ffmpeg(
    input_video: Path,
    output_audio: Path,
    audio_format: str = "mp3",
) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    if not ffmpeg:
        raise RuntimeError("FFmpeg binary is not available on this system.")

    output_audio.parent.mkdir(parents=True, exist_ok=True)
    codec_args = (
        ["-vn", "-acodec", "libmp3lame", "-q:a", "2"]
        if audio_format == "mp3"
        else ["-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2"]
    )
    cmd = [ffmpeg, "-y", "-i", str(input_video), *codec_args, str(output_audio)]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg audio extraction failed: {stderr.decode(errors='ignore')[-400:]}")


async def render_dubbed_video_ffmpeg(
    input_video: Path,
    output_video: Path,
    dub_audio: Path | None = None,
    subtitle_file: Path | None = None,
    keep_original_audio: bool = False,
    original_volume: float = 0.2,
) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    if not ffmpeg:
        raise RuntimeError("FFmpeg binary is not available on this system.")

    output_video.parent.mkdir(parents=True, exist_ok=True)
    cmd: list[str] = [ffmpeg, "-y", "-i", str(input_video)]

    if dub_audio is not None:
        cmd.extend(["-i", str(dub_audio)])

    filter_complex_parts: list[str] = []
    map_args: list[str] = ["-map", "0:v:0"]

    if subtitle_file is not None:
        escaped_sub = str(subtitle_file).replace("\\", "/").replace(":", "\\:")
        filter_complex_parts.append(f"[0:v:0]subtitles='{escaped_sub}'[vout]")
        map_args = ["-map", "[vout]"]

    if dub_audio is not None:
        if keep_original_audio:
            vol = max(0.0, min(1.0, original_volume))
            filter_complex_parts.append(
                f"[0:a:0]volume={vol}[orig];[orig][1:a:0]amix=inputs=2:duration=longest:dropout_transition=2[aout]"
            )
            map_args.extend(["-map", "[aout]"])
        else:
            map_args.extend(["-map", "1:a:0"])
    else:
        map_args.extend(["-map", "0:a?"])

    if filter_complex_parts:
        cmd.extend(["-filter_complex", ";".join(filter_complex_parts)])

    cmd.extend(map_args)
    if subtitle_file is not None:
        cmd.extend(["-c:v", "libx264", "-preset", "veryfast", "-crf", "22"])
    else:
        cmd.extend(["-c:v", "copy"])

    cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest", str(output_video)])

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg render failed: {stderr.decode(errors='ignore')[-500:]}")


async def assemble_dub_track_ffmpeg(
    clips: list[tuple[Path, float]],
    output_audio: Path,
) -> None:
    """Place each TTS clip at its start timestamp (seconds) and mix into one MP3."""
    if not clips:
        raise ValueError("No audio clips provided to assemble.")
    ffmpeg = resolve_ffmpeg_bin()
    if not ffmpeg:
        raise RuntimeError("FFmpeg binary is not available on this system.")

    output_audio.parent.mkdir(parents=True, exist_ok=True)
    if len(clips) == 1 and clips[0][1] <= 0.05:
        cmd = [ffmpeg, "-y", "-i", str(clips[0][0]), "-acodec", "libmp3lame", "-q:a", "2", str(output_audio)]
    else:
        cmd = [ffmpeg, "-y"]
        filter_parts: list[str] = []
        mix_inputs: list[str] = []
        for idx, (clip_path, start_secs) in enumerate(clips):
            cmd.extend(["-i", str(clip_path)])
            delay_ms = max(0, int(round(start_secs * 1000)))
            label = f"a{idx}"
            filter_parts.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms}[{label}]")
            mix_inputs.append(f"[{label}]")
        filter_parts.append(
            f"{''.join(mix_inputs)}amix=inputs={len(clips)}:duration=longest:normalize=0[out]"
        )
        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[out]", "-acodec", "libmp3lame", "-q:a", "2", str(output_audio)])

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg dub track assembly failed: {stderr.decode(errors='ignore')[-400:]}")


async def process_audio_ffmpeg(
    input_audio: Path,
    output_audio: Path,
    operation: str,
    output_format: str = "mp3",
    trim_start: float = 0.0,
    trim_duration: float | None = None,
) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    if not ffmpeg:
        raise RuntimeError("FFmpeg binary is not available on this system.")

    output_audio.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-y"]
    if operation == "trim" and trim_start > 0:
        cmd.extend(["-ss", str(trim_start)])
    cmd.extend(["-i", str(input_audio)])
    if operation == "trim" and trim_duration is not None:
        cmd.extend(["-t", str(trim_duration)])

    if operation == "normalize":
        cmd.extend(["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"])
    elif operation == "karaoke_reduce":
        # Center-channel vocal attenuation fallback when Demucs isn't installed
        cmd.extend(["-af", "stereotools=mlev=0.015625"])

    if output_format == "mp3":
        cmd.extend(["-vn", "-acodec", "libmp3lame", "-q:a", "2"])
    elif output_format == "wav":
        cmd.extend(["-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2"])
    elif output_format == "flac":
        cmd.extend(["-vn", "-acodec", "flac"])

    cmd.append(str(output_audio))
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg audio processing failed: {stderr.decode(errors='ignore')[-400:]}")


async def edit_export_video_ffmpeg(
    input_video: Path,
    output_video: Path,
    trim_start: float = 0.0,
    trim_duration: float | None = None,
    aspect_ratio: str = "original",
    speed: float = 1.0,
) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    if not ffmpeg:
        raise RuntimeError("FFmpeg binary is not available on this system.")

    output_video.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-y"]
    if trim_start > 0:
        cmd.extend(["-ss", str(trim_start)])
    cmd.extend(["-i", str(input_video)])
    if trim_duration is not None:
        cmd.extend(["-t", str(trim_duration)])

    vf_parts: list[str] = []
    if aspect_ratio == "16:9":
        vf_parts.append("scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2")
    elif aspect_ratio == "9:16":
        vf_parts.append("scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2")
    elif aspect_ratio == "1:1":
        vf_parts.append("scale=720:720:force_original_aspect_ratio=decrease,pad=720:720:(ow-iw)/2:(oh-ih)/2")
    else:
        vf_parts.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")

    if abs(speed - 1.0) > 0.01:
        vf_parts.append(f"setpts={1.0 / speed:.4f}*PTS")

    if vf_parts:
        cmd.extend(["-vf", ",".join(vf_parts)])

    has_audio = False
    try:
        probe = subprocess.run([ffmpeg, "-i", str(input_video)], capture_output=True, text=True, timeout=10)
        has_audio = bool(re.search(r"Stream #\d+:\d+.*Audio:", probe.stderr or ""))
    except Exception:
        has_audio = True

    if has_audio and abs(speed - 1.0) > 0.01:
        cmd.extend(["-af", f"atempo={speed:.2f}"])

    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "23"])
    if has_audio:
        cmd.extend(["-c:a", "aac"])
    else:
        cmd.append("-an")
    cmd.extend(["-movflags", "+faststart", str(output_video)])
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg video export failed: {stderr.decode(errors='ignore')[-400:]}")
