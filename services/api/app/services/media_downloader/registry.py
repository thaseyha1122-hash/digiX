from __future__ import annotations

from urllib.parse import urlparse

from .adapters import (
    DirectUrlAdapter,
    FacebookAdapter,
    InstagramAdapter,
    TikTokAdapter,
    VimeoAdapter,
    XAdapter,
    YouTubeAdapter,
)
from .base import MediaProviderAdapter, UnsupportedUrlError


class ProviderRegistry:
    """Registry of modular media provider adapters."""

    def __init__(self, adapters: list[MediaProviderAdapter] | None = None) -> None:
        self._adapters: list[MediaProviderAdapter] = adapters or [
            YouTubeAdapter(),
            TikTokAdapter(),
            FacebookAdapter(),
            InstagramAdapter(),
            XAdapter(),
            VimeoAdapter(),
            DirectUrlAdapter(),
        ]

    @property
    def adapters(self) -> list[MediaProviderAdapter]:
        return list(self._adapters)

    def register(self, adapter: MediaProviderAdapter, *, prepend: bool = False) -> None:
        if prepend:
            self._adapters.insert(0, adapter)
        else:
            self._adapters.append(adapter)

    def detect(self, url: str) -> MediaProviderAdapter:
        cleaned = url.strip()
        parsed = urlparse(cleaned)
        if parsed.scheme.lower() != "https" or not parsed.netloc:
            raise UnsupportedUrlError("Only valid HTTPS URLs are supported.")

        for adapter in self._adapters:
            if adapter.can_handle(cleaned):
                return adapter

        supported = ", ".join(a.platform_label for a in self._adapters)
        raise UnsupportedUrlError(
            f"Unsupported website or URL. Supported sources: {supported}."
        )


provider_registry = ProviderRegistry()
