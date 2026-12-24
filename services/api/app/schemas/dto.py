from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

ProjectType = Literal["translation", "generation", "voiceover", "subtitles", "editor"]
ProjectStatus = Literal["draft", "processing", "completed", "failed"]
JobStatus = Literal[
    "PENDING",
    "RUNNING",
    "WAITING_FOR_APPROVAL",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
]
JobType = Literal["transcribe", "translate", "tts", "render", "separate", "generate"]


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    database: str


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    role: str
    plan_code: str
    is_active: bool
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserProfile


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    project_type: ProjectType = "translation"
    source_language: str = Field(default="auto", max_length=16)
    target_language: str = Field(default="km", max_length=16)


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_language: str | None = Field(default=None, max_length=16)
    target_language: str | None = Field(default=None, max_length=16)
    status: ProjectStatus | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    title: str
    description: str | None
    project_type: str
    source_language: str
    target_language: str
    status: str
    thumbnail_url: str | None
    created_at: datetime
    updated_at: datetime


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    project_id: str | None
    job_type: str
    status: str
    progress: int
    output_path: str | None
    error_message: str | None
    ai_minutes_used: float
    created_at: datetime
    updated_at: datetime


class DashboardSummary(BaseModel):
    total_projects: int
    completed_renders: int
    processing_jobs: int
    failed_jobs: int
    ai_minutes_used: float
    storage_used_bytes: int
    recent_projects: list[ProjectResponse]
    recent_jobs: list[JobResponse]


class AIProviderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    provider_key: str
    display_name: str
    default_model: str | None
    base_url: str | None
    is_enabled: bool
    has_api_key: bool
    capabilities: list[str]
    updated_at: datetime


class AIProviderUpdate(BaseModel):
    default_model: str | None = Field(default=None, max_length=120)
    base_url: str | None = Field(default=None, max_length=512)
    is_enabled: bool | None = None
    api_key: str | None = Field(default=None, max_length=512)


class ProviderTestResponse(BaseModel):
    ok: bool
    provider_key: str
    message: str


class TranslateTextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=30000)
    source_language: str = Field(default="auto", max_length=32)
    target_language: str = Field(default="km", max_length=32)
    provider_key: str | None = Field(default=None, max_length=40)
    glossary: str | None = Field(default=None, max_length=4000)
    project_id: str | None = None


class TranslateTextResponse(BaseModel):
    translated_text: str
    provider_key: str
    model_used: str
    job_id: str


class VoiceOption(BaseModel):
    short_name: str
    locale: str
    gender: str
    label: str


class SynthesizeVoiceRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    voice: str = Field(default="km-KH-SreymomNeural", max_length=120)
    rate: str = Field(default="+0%", max_length=16)
    pitch: str = Field(default="+0Hz", max_length=16)
    project_id: str | None = None


class MediaAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    project_id: str | None
    name: str
    category: str
    mime_type: str
    size_bytes: int
    storage_key: str
    duration_secs: float | None
    created_at: datetime


class SynthesizeVoiceResponse(BaseModel):
    asset: MediaAssetResponse
    job_id: str
    audio_url: str


class SystemCapabilitiesResponse(BaseModel):
    ffmpeg_available: bool
    ffprobe_available: bool
    edge_tts_available: bool
    ollama_reachable: bool
    free_stack_ready: bool


class ExtractAudioRequest(BaseModel):
    audio_format: Literal["mp3", "wav"] = "mp3"


class RenderDubRequest(BaseModel):
    video_asset_id: str
    audio_asset_id: str | None = None
    subtitle_asset_id: str | None = None
    keep_original_audio: bool = False
    original_volume: float = Field(default=0.2, ge=0.0, le=1.0)
    project_id: str | None = None


class GlossaryTermCreate(BaseModel):
    source_term: str = Field(min_length=1, max_length=200)
    target_term: str = Field(min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=500)


class GlossaryTermResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_term: str
    target_term: str
    notes: str | None
    created_at: datetime


class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str


class TranscribeAssetRequest(BaseModel):
    asset_id: str
    source_language: str = Field(default="auto", max_length=32)
    provider_key: str | None = Field(default=None, max_length=40)


class TranscribeAssetResponse(BaseModel):
    segments: list[TranscriptSegment]
    provider_key: str
    model_used: str
    job_id: str


class DubSegmentInput(BaseModel):
    start: float = Field(ge=0.0)
    end: float = Field(ge=0.0)
    text: str = Field(min_length=1, max_length=2000)
    voice: str = Field(default="km-KH-SreymomNeural", max_length=120)
    rate: str = Field(default="+0%", max_length=16)


class DubSegmentsRequest(BaseModel):
    segments: list[DubSegmentInput] = Field(min_length=1, max_length=200)
    project_id: str | None = None


class DubSegmentsResponse(BaseModel):
    audio_asset: MediaAssetResponse
    subtitle_asset: MediaAssetResponse
    job_id: str


class VoiceProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    language: str = Field(default="km", max_length=32)
    consent_confirmed: bool
    consent_owner_name: str = Field(min_length=1, max_length=120)
    sample_asset_id: str | None = None


class VoiceProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    language: str
    provider: str
    sample_asset_id: str | None
    consent_confirmed: bool
    consent_owner_name: str
    consent_recorded_at: datetime


class StoryboardRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=2000)
    target_language: str = Field(default="km", max_length=32)
    scene_count: int = Field(default=4, ge=2, le=10)
    aspect_ratio: Literal["16:9", "9:16", "1:1"] = "16:9"
    provider_key: str | None = None


class StoryboardScene(BaseModel):
    scene_number: int
    visual_prompt: str
    narration: str
    duration_secs: float


class StoryboardResponse(BaseModel):
    title: str
    scenes: list[StoryboardScene]
    provider_key: str
    model_used: str


class AudioProcessRequest(BaseModel):
    asset_id: str
    operation: Literal["trim", "normalize", "convert", "karaoke_reduce"] = "normalize"
    output_format: Literal["mp3", "wav", "flac"] = "mp3"
    trim_start: float = Field(default=0.0, ge=0.0)
    trim_duration: float | None = Field(default=None, gt=0.0)


class VideoEditExportRequest(BaseModel):
    asset_id: str
    trim_start: float = Field(default=0.0, ge=0.0)
    trim_duration: float | None = Field(default=None, gt=0.0)
    aspect_ratio: Literal["original", "16:9", "9:16", "1:1"] = "original"
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    watermark_text: str | None = Field(default=None, max_length=80)
    output_format: Literal["mp4", "mov"] = "mp4"


class ImportUrlRequest(BaseModel):
    url: str = Field(min_length=10, max_length=2000)
    category: Literal["video", "audio", "image", "subtitle"] = "video"
    filename: str | None = Field(default=None, max_length=160)


class InspectMediaUrlRequest(BaseModel):
    url: str = Field(min_length=10, max_length=2000)


class MediaFormatOptionResponse(BaseModel):
    format_id: str
    label: str
    container: str
    media_type: Literal["video", "audio", "image"]
    quality: str
    height: int | None = None
    filesize_bytes: int | None = None
    has_audio: bool = True
    requires_ffmpeg: bool = False


class InspectMediaUrlResponse(BaseModel):
    url: str
    platform: str
    platform_label: str
    title: str
    thumbnail_url: str | None = None
    duration_secs: float | None = None
    uploader: str | None = None
    formats: list[MediaFormatOptionResponse]


class StartMediaDownloadRequest(BaseModel):
    url: str = Field(min_length=10, max_length=2000)
    format_id: str = Field(min_length=1, max_length=64)
    filename: str | None = Field(default=None, max_length=160)


class MediaDownloadJobStatusResponse(BaseModel):
    job_id: str
    status: str
    progress: int
    stage: str
    platform: str
    platform_label: str
    title: str | None = None
    downloaded_bytes: int | None = None
    total_bytes: int | None = None
    speed_bytes_per_sec: float | None = None
    eta_seconds: int | None = None
    error_message: str | None = None
    asset: MediaAssetResponse | None = None


class VoicePresetResponse(BaseModel):
    id: Literal["male", "female", "deep", "narrator"]
    label: str
    description: str


class VoiceChangerProviderCapabilityResponse(BaseModel):
    provider_id: str
    display_name: str
    is_available: bool
    unavailable_reason: str | None = None
    supported_languages: list[str]
    supported_presets: list[Literal["male", "female", "deep", "narrator"]]
    supports_speed: bool
    supports_pitch: bool
    supports_emotion: bool
    requires_api_key: bool
    notes: str | None = None


class VoiceChangerCapabilitiesResponse(BaseModel):
    max_upload_bytes: int
    daily_limit_conversions: int
    daily_used_conversions: int
    allowed_extensions: list[str]
    presets: list[VoicePresetResponse]
    providers: list[VoiceChangerProviderCapabilityResponse]


class VoiceChangerUploadResponse(BaseModel):
    source_asset: MediaAssetResponse
    preview_audio_asset: MediaAssetResponse


class DetectSpeakersRequest(BaseModel):
    source_asset_id: str = Field(min_length=1, max_length=64)


class DetectedSpeakerSummaryResponse(BaseModel):
    speaker_id: str
    speaker_label: str
    suggested_gender: str
    suggested_preset: Literal["male", "female", "deep", "narrator"]
    avg_pitch_hz: float | None = None
    segment_count: int
    total_duration_secs: float


class DetectedSpeakerSegmentResponse(BaseModel):
    id: str
    speaker_id: str
    speaker_label: str
    suggested_gender: str
    suggested_preset: Literal["male", "female", "deep", "narrator"]
    estimated_pitch_hz: float | None = None
    start_secs: float
    end_secs: float


class DetectSpeakersResponse(BaseModel):
    speakers: list[DetectedSpeakerSummaryResponse]
    segments: list[DetectedSpeakerSegmentResponse]


class SpeakerVoiceSegmentInput(BaseModel):
    start_secs: float = Field(ge=0.0)
    end_secs: float = Field(gt=0.0)
    preset: Literal["male", "female", "deep", "narrator", "keep_original"]


class VoiceChangerConvertRequest(BaseModel):
    source_asset_id: str = Field(min_length=1, max_length=64)
    provider_id: str = Field(default="local_ffmpeg", max_length=64)
    preset: Literal["male", "female", "deep", "narrator"] = "narrator"
    language: Literal["en", "km"] = "en"
    speed: float = Field(default=1.0, ge=0.75, le=1.5)
    pitch_semitones: float = Field(default=0.0, ge=-12.0, le=12.0)
    emotion: Literal["neutral", "calm", "energetic", "dramatic"] = "neutral"
    output_format: Literal["mp3", "wav", "mp4"] = "mp3"
    replace_video_audio: bool = False
    authorization_confirmed: bool = False
    speaker_segments: list[SpeakerVoiceSegmentInput] | None = None


class VoiceChangerJobStatusResponse(BaseModel):
    job_id: str
    status: str
    progress: int
    stage: str
    error_message: str | None = None
    original_audio_asset: MediaAssetResponse | None = None
    converted_audio_asset: MediaAssetResponse | None = None
    output_video_asset: MediaAssetResponse | None = None


class AgentRunCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    topic_or_prompt: str = Field(min_length=2, max_length=3000)
    target_language: str = Field(default="km", max_length=32)
    asset_id: str | None = None


class AgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_type: str
    title: str
    status: str
    input_payload: dict
    output_payload: dict | None
    logs: list[str]
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    nodes: list[dict] = Field(default_factory=list)


class WorkflowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    nodes: list[dict]
    last_status: str
    last_output: dict | None
    created_at: datetime
    updated_at: datetime


class AdminOverviewResponse(BaseModel):
    total_users: int
    total_projects: int
    total_jobs: int
    failed_jobs: int
    total_media_bytes: int
    users: list[UserProfile]
