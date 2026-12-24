from __future__ import annotations

from .base import UnsupportedVoiceOptionError, VoiceChangerProvider
from .providers import (
    ExternalSpeechToSpeechProvider,
    LocalFFmpegPresetProvider,
    LocalRVCProvider,
)


class VoiceChangerRegistry:
    """Registry of modular voice changer providers."""

    def __init__(self, providers: list[VoiceChangerProvider] | None = None) -> None:
        self._providers: dict[str, VoiceChangerProvider] = {}
        for provider in providers or [
            LocalFFmpegPresetProvider(),
            LocalRVCProvider(),
            ExternalSpeechToSpeechProvider(),
        ]:
            self._providers[provider.provider_id] = provider

    def list_providers(self) -> list[VoiceChangerProvider]:
        return list(self._providers.values())

    def get(self, provider_id: str) -> VoiceChangerProvider:
        provider = self._providers.get(provider_id)
        if not provider:
            raise UnsupportedVoiceOptionError(f"Unknown voice changer provider '{provider_id}'.")
        return provider


voice_changer_registry = VoiceChangerRegistry()
