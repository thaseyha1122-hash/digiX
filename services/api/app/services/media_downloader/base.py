from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, Literal


class MediaDownloaderError(Exception):
    """Base error for URL inspection and media downloading."""

    def __init__(self, message: str, *, code: str = "DOWNLOAD_ERROR", status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class UnsupportedUrlError(MediaDownloaderError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="UNSUPPORTED_URL", status_code=400)


class PrivateContentError(MediaDownloaderError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="PRIVATE_CONTENT", status_code=403)


class RestrictedDownloadError(MediaDownloaderError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="RESTRICTED_DOWNLOAD", status_code=403)


class MediaNotFoundError(MediaDownloaderError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="MEDIA_NOT_FOUND", status_code=404)


class ExtractionError(MediaDownloaderError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="EXTRACTION_FAILED", status_code=502)


@dataclass(slots=True)
class MediaFormatOption:
    format_id: str
    label: str
    container: str
    media_type: Literal["video", "audio", "image"]
    quality: str
    height: int | None = None
    filesize_bytes: int | None = None
    has_audio: bool = True
    requires_ffmpeg: bool = False


@dataclass(slots=True)
class ExtractedMediaInfo:
    url: str
    platform: str
    platform_label: str
    title: str
    thumbnail_url: str | None = None
    duration_secs: float | None = None
    uploader: str | None = None
    formats: list[MediaFormatOption] = field(default_factory=list)


@dataclass(slots=True)
class DownloadProgress:
    percent: int
    stage: Literal["inspecting", "downloading", "converting", "finalizing"]
    downloaded_bytes: int | None = None
    total_bytes: int | None = None
    speed_bytes_per_sec: float | None = None
    eta_seconds: int | None = None


@dataclass(slots=True)
class DownloadedMediaResult:
    file_path: Path
    filename: str
    category: Literal["video", "audio", "image"]
    mime_type: str
    duration_secs: float | None = None
    title: str | None = None


ProgressCallback = Callable[[DownloadProgress], Awaitable[None]]


class MediaProviderAdapter(ABC):
    """Abstract adapter for a media source platform or direct URL."""

    platform_id: str
    platform_label: str

    @abstractmethod
    def can_handle(self, url: str) -> bool:
        """Return True if this adapter handles the given URL."""

    @abstractmethod
    async def extract_info(self, url: str) -> ExtractedMediaInfo:
        """Extract metadata and available formats without downloading."""

    @abstractmethod
    async def download(
        self,
        url: str,
        format_id: str,
        output_dir: Path,
        filename: str | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> DownloadedMediaResult:
        """Download the selected format into output_dir and report progress."""
