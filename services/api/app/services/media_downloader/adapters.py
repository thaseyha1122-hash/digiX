from __future__ import annotations

import asyncio
import mimetypes
import re
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import httpx
import yt_dlp
from yt_dlp.utils import DownloadError

from app.services.media_engine import probe_media_duration, resolve_ffmpeg_bin

from .base import (
    DownloadedMediaResult,
    DownloadProgress,
    ExtractedMediaInfo,
    ExtractionError,
    MediaFormatOption,
    MediaNotFoundError,
    MediaProviderAdapter,
    PrivateContentError,
    ProgressCallback,
    RestrictedDownloadError,
    UnsupportedUrlError,
)

ALLOWED_DIRECT_EXTENSIONS: dict[str, tuple[str, str]] = {
    ".mp4": ("video", "video/mp4"),
    ".mov": ("video", "video/quicktime"),
    ".mkv": ("video", "video/x-matroska"),
    ".webm": ("video", "video/webm"),
    ".mp3": ("audio", "audio/mpeg"),
    ".wav": ("audio", "audio/wav"),
    ".flac": ("audio", "audio/flac"),
    ".m4a": ("audio", "audio/mp4"),
    ".png": ("image", "image/png"),
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".webp": ("image", "image/webp"),
}

STANDARD_HEIGHTS = (2160, 1440, 1080, 720, 480, 360, 240)


def sanitize_filename(name: str, default_ext: str = ".mp4") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip(" .")
    if not cleaned:
        cleaned = f"media_{uuid.uuid4().hex[:8]}"
    if not Path(cleaned).suffix:
        cleaned = f"{cleaned}{default_ext}"
    return cleaned[:160]


def _host_matches(url: str, domains: tuple[str, ...]) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        return False
    host = parsed.hostname.lower() if parsed.hostname else ""
    return any(host == d or host.endswith(f".{d}") for d in domains)


def _map_ytdlp_error(exc: Exception, platform_label: str) -> ExtractionError | PrivateContentError | RestrictedDownloadError | MediaNotFoundError:
    msg = str(exc).strip()
    low = msg.lower()

    if any(k in low for k in ("private", "sign in", "login", "log in", "members-only", "followers only", "cookies", "authentication")):
        return PrivateContentError(
            f"This {platform_label} content is private or requires login. DigiX AI Studio respects platform access controls and never extracts browser cookies."
        )
    if any(k in low for k in ("drm", "widevine", "protected", "copyright", "blocked in your country", "geo", "unavailable in your country", "not available in your country", "forbidden", "403")):
        return RestrictedDownloadError(
            f"This {platform_label} media is restricted (DRM, copyright, or regional restriction) and cannot be downloaded."
        )
    if any(k in low for k in ("404", "not found", "does not exist", "removed", "deleted", "video unavailable", "has been terminated")):
        return MediaNotFoundError(f"The requested {platform_label} media was not found or is no longer available.")

    # Trim noisy yt-dlp prefix for cleaner UI errors
    cleaned = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?", "", msg).strip()
    return ExtractionError(cleaned or f"Failed to inspect {platform_label} media.")


class YtDlpBaseAdapter(MediaProviderAdapter):
    """Modular yt-dlp-backed adapter that respects DRM, private content, and platform terms."""

    domains: tuple[str, ...] = ()

    def can_handle(self, url: str) -> bool:
        return _host_matches(url, self.domains)

    def _base_ydl_opts(self) -> dict[str, Any]:
        opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "cookiefile": None,
            "cookiesfrombrowser": None,
            "socket_timeout": 20,
            "retries": 2,
        }
        ffmpeg_bin = resolve_ffmpeg_bin()
        if ffmpeg_bin:
            opts["ffmpeg_location"] = ffmpeg_bin
        return opts

    def _build_formats(self, info: dict[str, Any]) -> list[MediaFormatOption]:
        raw_formats = info.get("formats") or []
        ffmpeg_available = resolve_ffmpeg_bin() is not None
        options: list[MediaFormatOption] = []

        # Collect best video heights available
        video_heights: dict[int, int | None] = {}
        has_any_video = False
        has_any_audio = False

        for fmt in raw_formats:
            vcodec = fmt.get("vcodec") or "none"
            acodec = fmt.get("acodec") or "none"
            ext = (fmt.get("ext") or "").lower()
            height = fmt.get("height")
            size = fmt.get("filesize") or fmt.get("filesize_approx")

            if acodec != "none":
                has_any_audio = True

            if vcodec != "none":
                # Without ffmpeg, only list muxed MP4 formats so download succeeds reliably
                if not ffmpeg_available and (acodec == "none" or ext != "mp4"):
                    continue
                has_any_video = True
                if isinstance(height, int) and height > 0:
                    prev = video_heights.get(height)
                    if prev is None or (size and size > prev):
                        video_heights[height] = size

        matched_heights: list[int] = []
        for target in STANDARD_HEIGHTS:
            # Find closest available height <= target (or exact)
            if target in video_heights:
                matched_heights.append(target)

        if matched_heights:
            for h in matched_heights:
                options.append(
                    MediaFormatOption(
                        format_id=f"mp4:{h}",
                        label=f"{h}p MP4 Video",
                        container="mp4",
                        media_type="video",
                        quality=f"{h}p",
                        height=h,
                        filesize_bytes=video_heights.get(h),
                        has_audio=True,
                        requires_ffmpeg=ffmpeg_available,
                    )
                )
        elif has_any_video or raw_formats:
            options.append(
                MediaFormatOption(
                    format_id="mp4:best",
                    label="Best Available MP4 Video",
                    container="mp4",
                    media_type="video",
                    quality="best",
                    height=None,
                    filesize_bytes=None,
                    has_audio=True,
                    requires_ffmpeg=ffmpeg_available,
                )
            )

        if (has_any_audio or has_any_video or raw_formats) and ffmpeg_available:
            options.append(
                MediaFormatOption(
                    format_id="mp3:192",
                    label="MP3 Audio (192 kbps)",
                    container="mp3",
                    media_type="audio",
                    quality="192kbps",
                    height=None,
                    filesize_bytes=None,
                    has_audio=True,
                    requires_ffmpeg=True,
                )
            )

        return options

    async def extract_info(self, url: str) -> ExtractedMediaInfo:
        def _run() -> dict[str, Any]:
            opts = self._base_ydl_opts()
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
                if not info:
                    raise ExtractionError(f"Could not extract media information from {self.platform_label}.")
                if info.get("_has_drm"):
                    raise RestrictedDownloadError(
                        f"This {self.platform_label} media is DRM-protected and cannot be downloaded."
                    )
                if info.get("is_live"):
                    raise RestrictedDownloadError("Live streams cannot be downloaded.")
                return info

        try:
            info = await asyncio.to_thread(_run)
        except (PrivateContentError, RestrictedDownloadError, MediaNotFoundError, ExtractionError):
            raise
        except DownloadError as exc:
            raise _map_ytdlp_error(exc, self.platform_label) from exc
        except Exception as exc:
            raise _map_ytdlp_error(exc, self.platform_label) from exc

        formats = self._build_formats(info)
        if not formats:
            raise RestrictedDownloadError(f"No downloadable MP4 or MP3 formats are permitted for this {self.platform_label} URL.")

        duration = info.get("duration")
        return ExtractedMediaInfo(
            url=url,
            platform=self.platform_id,
            platform_label=self.platform_label,
            title=(info.get("title") or f"{self.platform_label} Media").strip(),
            thumbnail_url=info.get("thumbnail"),
            duration_secs=round(float(duration), 2) if duration is not None else None,
            uploader=info.get("uploader") or info.get("channel"),
            formats=formats,
        )

    async def download(
        self,
        url: str,
        format_id: str,
        output_dir: Path,
        filename: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> DownloadedMediaResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        loop = asyncio.get_running_loop()
        last_emit = {"time": 0.0, "percent": -1, "stage": ""}

        def _emit(progress: DownloadProgress, force: bool = False) -> None:
            if on_progress is None:
                return
            now = time.monotonic()
            if (
                not force
                and progress.stage == last_emit["stage"]
                and abs(progress.percent - last_emit["percent"]) < 2
                and (now - last_emit["time"]) < 0.25
            ):
                return
            last_emit["time"] = now
            last_emit["percent"] = progress.percent
            last_emit["stage"] = progress.stage
            loop.call_soon_threadsafe(asyncio.create_task, on_progress(progress))

        is_audio = format_id.startswith("mp3:")
        target_ext = ".mp3" if is_audio else ".mp4"
        stem = uuid.uuid4().hex
        outtmpl = str(output_dir / f"{stem}.%(ext)s")

        def _progress_hook(d: dict[str, Any]) -> None:
            status = d.get("status")
            if status == "downloading":
                downloaded = d.get("downloaded_bytes") or 0
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                pct = int(min(90, max(5, (downloaded / total) * 90))) if total else 15
                eta = d.get("eta")
                speed = d.get("speed")
                _emit(
                    DownloadProgress(
                        percent=pct,
                        stage="downloading",
                        downloaded_bytes=int(downloaded),
                        total_bytes=int(total) if total else None,
                        speed_bytes_per_sec=float(speed) if speed else None,
                        eta_seconds=int(eta) if eta is not None else None,
                    )
                )
            elif status == "finished":
                _emit(DownloadProgress(percent=92, stage="converting"), force=True)

        def _postprocessor_hook(d: dict[str, Any]) -> None:
            if d.get("status") == "started":
                _emit(DownloadProgress(percent=94, stage="converting"), force=True)
            elif d.get("status") == "finished":
                _emit(DownloadProgress(percent=98, stage="finalizing"), force=True)

        def _run() -> tuple[dict[str, Any], Path]:
            opts = self._base_ydl_opts()
            opts["outtmpl"] = outtmpl
            opts["progress_hooks"] = [_progress_hook]
            opts["postprocessor_hooks"] = [_postprocessor_hook]

            if is_audio:
                if resolve_ffmpeg_bin() is None:
                    raise ExtractionError("FFmpeg is required for MP3 audio extraction.")
                bitrate = format_id.split(":", 1)[1] if ":" in format_id else "192"
                opts["format"] = "bestaudio/best"
                opts["postprocessors"] = [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": bitrate,
                    }
                ]
            else:
                height_part = format_id.split(":", 1)[1] if ":" in format_id else "best"
                if height_part.isdigit():
                    h = int(height_part)
                    opts["format"] = (
                        f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/"
                        f"bestvideo[height<={h}]+bestaudio/best[height<={h}][ext=mp4]/best[height<={h}]"
                    )
                else:
                    opts["format"] = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best[ext=mp4]/best"
                if resolve_ffmpeg_bin() is not None:
                    opts["merge_output_format"] = "mp4"

            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if not info:
                    raise ExtractionError(f"Download failed for {self.platform_label}.")

            candidates = list(output_dir.glob(f"{stem}.*"))
            if not candidates:
                raise ExtractionError("Downloaded file could not be located on disk.")
            # Prefer target extension if multiple files exist
            preferred = [p for p in candidates if p.suffix.lower() == target_ext]
            final_file = preferred[0] if preferred else candidates[0]
            return info, final_file

        await _emit_async(on_progress, DownloadProgress(percent=2, stage="inspecting"))
        try:
            info, downloaded_path = await asyncio.to_thread(_run)
        except (PrivateContentError, RestrictedDownloadError, MediaNotFoundError, ExtractionError):
            raise
        except DownloadError as exc:
            raise _map_ytdlp_error(exc, self.platform_label) from exc
        except Exception as exc:
            raise _map_ytdlp_error(exc, self.platform_label) from exc

        actual_ext = downloaded_path.suffix.lower() or target_ext
        display_name = sanitize_filename(filename or info.get("title") or f"{self.platform_label}_media", actual_ext)
        if not display_name.lower().endswith(actual_ext):
            display_name = f"{Path(display_name).stem}{actual_ext}"

        category: str = "audio" if actual_ext in {".mp3", ".m4a", ".wav", ".flac"} else "video"
        mime_type = "audio/mpeg" if actual_ext == ".mp3" else (mimetypes.guess_type(display_name)[0] or "video/mp4")
        duration = info.get("duration")
        probed_dur = round(float(duration), 2) if duration is not None else probe_media_duration(downloaded_path)

        return DownloadedMediaResult(
            file_path=downloaded_path,
            filename=display_name,
            category=category,  # type: ignore[arg-type]
            mime_type=mime_type,
            duration_secs=probed_dur,
            title=info.get("title"),
        )


async def _emit_async(on_progress: ProgressCallback | None, progress: DownloadProgress) -> None:
    if on_progress is not None:
        await on_progress(progress)


class YouTubeAdapter(YtDlpBaseAdapter):
    platform_id = "youtube"
    platform_label = "YouTube"
    domains = ("youtube.com", "youtu.be", "youtube-nocookie.com")


class TikTokAdapter(YtDlpBaseAdapter):
    platform_id = "tiktok"
    platform_label = "TikTok"
    domains = ("tiktok.com",)


class FacebookAdapter(YtDlpBaseAdapter):
    platform_id = "facebook"
    platform_label = "Facebook"
    domains = ("facebook.com", "fb.watch", "fb.com")


class InstagramAdapter(YtDlpBaseAdapter):
    platform_id = "instagram"
    platform_label = "Instagram"
    domains = ("instagram.com", "instagr.am")


class XAdapter(YtDlpBaseAdapter):
    platform_id = "x"
    platform_label = "X (Twitter)"
    domains = ("x.com", "twitter.com", "t.co")


class VimeoAdapter(YtDlpBaseAdapter):
    platform_id = "vimeo"
    platform_label = "Vimeo"
    domains = ("vimeo.com",)


class DirectUrlAdapter(MediaProviderAdapter):
    """Adapter for direct HTTPS media file URLs (.mp4, .mp3, .webm, etc.)."""

    platform_id = "direct"
    platform_label = "Direct Media URL"

    def _extract_extension(self, url: str) -> str:
        parsed = urlparse(url)
        if parsed.scheme.lower() != "https" or not parsed.netloc:
            return ""
        path_name = unquote(Path(parsed.path).name)
        return Path(path_name).suffix.lower()

    def can_handle(self, url: str) -> bool:
        ext = self._extract_extension(url)
        return ext in ALLOWED_DIRECT_EXTENSIONS

    async def extract_info(self, url: str) -> ExtractedMediaInfo:
        ext = self._extract_extension(url)
        if ext not in ALLOWED_DIRECT_EXTENSIONS:
            raise UnsupportedUrlError("Direct URL does not point to a supported media file extension.")

        media_type, _ = ALLOWED_DIRECT_EXTENSIONS[ext]
        raw_name = unquote(Path(urlparse(url).path).name) or f"media{ext}"

        content_length: int | None = None
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            try:
                res = await client.head(url)
                if res.status_code == 405:
                    res = await client.get(url, headers={"Range": "bytes=0-0"})
            except httpx.HTTPError as exc:
                raise ExtractionError(f"Could not reach media URL: {exc}") from exc

            if res.status_code in (401, 403):
                raise RestrictedDownloadError(f"Access denied by remote server (HTTP {res.status_code}).")
            if res.status_code == 404:
                raise MediaNotFoundError("The direct media file was not found (HTTP 404).")
            if res.status_code >= 400:
                raise ExtractionError(f"Remote server returned HTTP {res.status_code}.")

            ctype = res.headers.get("content-type", "").lower()
            if "text/html" in ctype:
                raise UnsupportedUrlError("URL returned an HTML webpage instead of a direct media file.")

            cl_header = res.headers.get("content-length")
            if cl_header and cl_header.isdigit():
                content_length = int(cl_header)

        formats = [
            MediaFormatOption(
                format_id=f"direct:{ext.lstrip('.')}",
                label=f"Original {ext.lstrip('.').upper()}",
                container=ext.lstrip("."),
                media_type=media_type,  # type: ignore[arg-type]
                quality="original",
                filesize_bytes=content_length,
                has_audio=True,
                requires_ffmpeg=False,
            )
        ]

        if media_type == "video" and resolve_ffmpeg_bin() is not None:
            formats.append(
                MediaFormatOption(
                    format_id="mp3:192",
                    label="MP3 Audio (192 kbps)",
                    container="mp3",
                    media_type="audio",
                    quality="192kbps",
                    filesize_bytes=None,
                    has_audio=True,
                    requires_ffmpeg=True,
                )
            )

        return ExtractedMediaInfo(
            url=url,
            platform=self.platform_id,
            platform_label=self.platform_label,
            title=raw_name,
            thumbnail_url=url if media_type == "image" else None,
            duration_secs=None,
            uploader=urlparse(url).hostname,
            formats=formats,
        )

    async def download(
        self,
        url: str,
        format_id: str,
        output_dir: Path,
        filename: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> DownloadedMediaResult:
        ext = self._extract_extension(url)
        if ext not in ALLOWED_DIRECT_EXTENSIONS:
            raise UnsupportedUrlError("Unsupported direct media file extension.")

        output_dir.mkdir(parents=True, exist_ok=True)
        media_type, mime_type = ALLOWED_DIRECT_EXTENSIONS[ext]
        raw_path = output_dir / f"{uuid.uuid4().hex}{ext}"

        await _emit_async(on_progress, DownloadProgress(percent=2, stage="inspecting"))

        async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
            try:
                async with client.stream("GET", url) as res:
                    if res.status_code in (401, 403):
                        raise RestrictedDownloadError(f"Access denied by remote server (HTTP {res.status_code}).")
                    if res.status_code == 404:
                        raise MediaNotFoundError("The direct media file was not found (HTTP 404).")
                    if res.status_code >= 400:
                        raise ExtractionError(f"Download failed (HTTP {res.status_code}).")

                    ctype = res.headers.get("content-type", "").lower()
                    if "text/html" in ctype:
                        raise UnsupportedUrlError("URL returned an HTML webpage instead of a direct media file.")

                    cl_header = res.headers.get("content-length")
                    total_bytes = int(cl_header) if cl_header and cl_header.isdigit() else None
                    downloaded = 0
                    started = time.monotonic()
                    last_report = 0.0
                    last_pct = -1

                    with raw_path.open("wb") as fh:
                        async for chunk in res.aiter_bytes(chunk_size=65536):
                            fh.write(chunk)
                            downloaded += len(chunk)
                            now = time.monotonic()
                            pct = int(min(92, max(5, (downloaded / total_bytes) * 92))) if total_bytes else 50
                            if abs(pct - last_pct) >= 2 or (now - last_report) >= 0.25:
                                elapsed = max(now - started, 0.001)
                                speed = downloaded / elapsed
                                eta = int((total_bytes - downloaded) / speed) if total_bytes and speed > 0 else None
                                last_report = now
                                last_pct = pct
                                await _emit_async(
                                    on_progress,
                                    DownloadProgress(
                                        percent=pct,
                                        stage="downloading",
                                        downloaded_bytes=downloaded,
                                        total_bytes=total_bytes,
                                        speed_bytes_per_sec=speed,
                                        eta_seconds=eta,
                                    ),
                                )
            except (RestrictedDownloadError, MediaNotFoundError, UnsupportedUrlError, ExtractionError):
                raw_path.unlink(missing_ok=True)
                raise
            except httpx.HTTPError as exc:
                raw_path.unlink(missing_ok=True)
                raise ExtractionError(f"Download failed: {exc}") from exc

        final_path = raw_path
        final_ext = ext
        final_category = media_type
        final_mime = mime_type

        if format_id.startswith("mp3:") and media_type == "video":
            ffmpeg_bin = resolve_ffmpeg_bin()
            if not ffmpeg_bin:
                raise ExtractionError("FFmpeg is required to convert video to MP3.")
            await _emit_async(on_progress, DownloadProgress(percent=94, stage="converting"))
            mp3_path = output_dir / f"{uuid.uuid4().hex}.mp3"
            proc = await asyncio.create_subprocess_exec(
                ffmpeg_bin,
                "-y",
                "-i",
                str(raw_path),
                "-vn",
                "-ab",
                "192k",
                str(mp3_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await proc.communicate()
            raw_path.unlink(missing_ok=True)
            if proc.returncode != 0 or not mp3_path.exists():
                raise ExtractionError(f"MP3 conversion failed: {stderr.decode(errors='ignore')[:200]}")
            final_path = mp3_path
            final_ext = ".mp3"
            final_category = "audio"
            final_mime = "audio/mpeg"

        await _emit_async(on_progress, DownloadProgress(percent=98, stage="finalizing"))
        default_name = unquote(Path(urlparse(url).path).name) or f"media{final_ext}"
        display_name = sanitize_filename(filename or default_name, final_ext)
        if not display_name.lower().endswith(final_ext):
            display_name = f"{Path(display_name).stem}{final_ext}"

        return DownloadedMediaResult(
            file_path=final_path,
            filename=display_name,
            category=final_category,  # type: ignore[arg-type]
            mime_type=final_mime,
            duration_secs=probe_media_duration(final_path) if final_category in {"video", "audio"} else None,
            title=Path(display_name).stem,
        )
