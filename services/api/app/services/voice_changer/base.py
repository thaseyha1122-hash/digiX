from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

VoicePresetId = Literal["male", "female", "deep", "narrator"]
VoiceEmotionId = Literal["neutral", "calm", "energetic", "dramatic"]
SupportedLanguage = Literal["en", "km"]


class VoiceChangerError(Exception):
    """Base error for AI Voice Changer operations."""

    def __init__(self, message: str, *, code: str = "VOICE_CHANGER_ERROR", status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class UnsupportedVoiceOptionError(VoiceChangerError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="UNSUPPORTED_OPTION", status_code=400)


class ProviderUnavailableError(VoiceChangerError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="PROVIDER_UNAVAILABLE", status_code=503)


class UsageLimitExceededError(VoiceChangerError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="USAGE_LIMIT_EXCEEDED", status_code=429)


@dataclass(slots=True)
class VoicePresetInfo:
    id: VoicePresetId
    label: str
    description: str


@dataclass(slots=True)
class VoiceChangeRequest:
    input_audio_path: Path
    output_audio_path: Path
    output_format: Literal["mp3", "wav"]
    preset: VoicePresetId
    language: str = "en"
    speed: float = 1.0
    pitch_semitones: float = 0.0
    emotion: VoiceEmotionId = "neutral"
    api_key: str | None = None
    base_url: str | None = None
    model_id: str | None = None


@dataclass(slots=True)
class ProviderCapability:
    provider_id: str
    display_name: str
    is_available: bool
    unavailable_reason: str | None
    supported_languages: list[str] = field(default_factory=list)
    supported_presets: list[VoicePresetId] = field(default_factory=list)
    supports_speed: bool = False
    supports_pitch: bool = False
    supports_emotion: bool = False
    requires_api_key: bool = False
    notes: str | None = None


class VoiceChangerProvider(ABC):
    """Abstract provider for speech-to-speech voice conversion."""

    provider_id: str
    display_name: str
    supported_languages: list[str]
    supported_presets: list[VoicePresetId]
    supports_speed: bool = False
    supports_pitch: bool = False
    supports_emotion: bool = False
    requires_api_key: bool = False

    @abstractmethod
    def capability(self, *, has_api_key: bool = False, base_url: str | None = None) -> ProviderCapability:
        """Return honest availability and feature support for this provider."""

    @abstractmethod
    async def convert(self, req: VoiceChangeRequest) -> Path:
        """Convert input_audio_path to output_audio_path and return output path."""
