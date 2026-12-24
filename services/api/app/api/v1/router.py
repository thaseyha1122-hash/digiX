import asyncio
from datetime import datetime, timezone
import re
import shutil
import uuid
from pathlib import Path

import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    verify_password,
)
from app.db.session import SessionLocal, engine, get_db
from app.models.entities import (
    AIProvider,
    AgentRun,
    AuditLog,
    AutomationWorkflow,
    GlossaryTerm,
    MediaAsset,
    ProcessingJob,
    Project,
    User,
    VoiceProfile,
)
from app.schemas.dto import (
    AIProviderResponse,
    AIProviderUpdate,
    AdminOverviewResponse,
    AgentRunCreate,
    AgentRunResponse,
    AudioProcessRequest,
    AuthResponse,
    DashboardSummary,
    DubSegmentsRequest,
    DubSegmentsResponse,
    ExtractAudioRequest,
    GlossaryTermCreate,
    GlossaryTermResponse,
    HealthResponse,
    ImportUrlRequest,
    InspectMediaUrlRequest,
    InspectMediaUrlResponse,
    JobResponse,
    LoginRequest,
    MediaAssetResponse,
    MediaDownloadJobStatusResponse,
    MediaFormatOptionResponse,
    ProjectCreate,
    ProjectResponse,
    ProjectUpdate,
    ProviderTestResponse,
    RegisterRequest,
    RenderDubRequest,
    StartMediaDownloadRequest,
    StoryboardRequest,
    StoryboardResponse,
    StoryboardScene,
    SynthesizeVoiceRequest,
    SynthesizeVoiceResponse,
    SystemCapabilitiesResponse,
    TranscribeAssetRequest,
    TranscribeAssetResponse,
    TranscriptSegment,
    TranslateTextRequest,
    TranslateTextResponse,
    UserProfile,
    DetectSpeakersRequest,
    DetectSpeakersResponse,
    DetectedSpeakerSegmentResponse,
    DetectedSpeakerSummaryResponse,
    VideoEditExportRequest,
    VoiceChangerCapabilitiesResponse,
    VoiceChangerConvertRequest,
    VoiceChangerJobStatusResponse,
    VoiceChangerProviderCapabilityResponse,
    VoiceChangerUploadResponse,
    VoiceOption,
    VoicePresetResponse,
    VoiceProfileCreate,
    VoiceProfileResponse,
    WorkflowCreate,
    WorkflowResponse,
)
from app.services.ai_providers import (
    generate_json_with_provider,
    test_provider_connection,
    transcribe_audio_with_provider,
    translate_with_provider,
)
from app.services.media_engine import (
    assemble_dub_track_ffmpeg,
    edit_export_video_ffmpeg,
    extract_audio_ffmpeg,
    probe_media_duration,
    process_audio_ffmpeg,
    render_dubbed_video_ffmpeg,
    resolve_ffmpeg_bin,
    resolve_ffprobe_bin,
)
from app.services.media_downloader import (
    DownloadProgress,
    MediaDownloaderError,
    provider_registry,
)
from app.services.voice_changer import (
    VOICE_PRESETS,
    VoiceChangeRequest,
    VoiceChangerError,
    convert_multi_speaker_segments,
    detect_speakers_in_media,
    extract_audio_for_voice_changer,
    render_audio_to_mp4,
    replace_video_audio_preserve_stream,
    voice_changer_registry,
)
from app.services.voice_tts import DEFAULT_VOICES, synthesize_speech
from app.services.ws_hub import job_hub

router = APIRouter()

DEFAULT_PROVIDERS = [
    {
        "provider_key": "openai",
        "display_name": "OpenAI",
        "default_model": "gpt-4o-mini",
        "base_url": "https://api.openai.com/v1",
        "capabilities": ["llm", "translation", "transcription"],
    },
    {
        "provider_key": "gemini",
        "display_name": "Google Gemini",
        "default_model": "gemini-2.5-flash",
        "base_url": "https://generativelanguage.googleapis.com",
        "capabilities": ["llm", "translation", "multimodal"],
    },
    {
        "provider_key": "groq",
        "display_name": "Groq",
        "default_model": "llama-3.3-70b-versatile",
        "base_url": "https://api.groq.com/openai/v1",
        "capabilities": ["llm", "translation", "transcription"],
    },
    {
        "provider_key": "openrouter",
        "display_name": "OpenRouter",
        "default_model": "google/gemini-2.5-flash",
        "base_url": "https://openrouter.ai/api/v1",
        "capabilities": ["llm", "translation"],
    },
    {
        "provider_key": "ollama",
        "display_name": "Ollama (Local)",
        "default_model": "llama3.2",
        "base_url": "http://127.0.0.1:11434",
        "capabilities": ["llm", "translation", "local"],
    },
    {
        "provider_key": "comfyui",
        "display_name": "ComfyUI (Local)",
        "default_model": None,
        "base_url": "http://127.0.0.1:8188",
        "capabilities": ["image-gen", "video-gen", "local"],
        "default_enabled": False,
    },
    {
        "provider_key": "edge_tts",
        "display_name": "Edge TTS (Free Voices)",
        "default_model": "km-KH-SreymomNeural",
        "base_url": None,
        "capabilities": ["tts", "khmer", "free"],
        "default_enabled": True,
    },
]


def _ensure_default_providers(db: Session, user_id: str) -> list[AIProvider]:
    existing = db.scalars(select(AIProvider).where(AIProvider.owner_id == user_id)).all()
    existing_keys = {p.provider_key for p in existing}
    created = False
    for spec in DEFAULT_PROVIDERS:
        if spec["provider_key"] not in existing_keys:
            db.add(
                AIProvider(
                    owner_id=user_id,
                    provider_key=spec["provider_key"],
                    display_name=spec["display_name"],
                    default_model=spec["default_model"],
                    base_url=spec["base_url"],
                    capabilities=spec["capabilities"],
                    is_enabled=bool(spec.get("default_enabled", False)),
                    has_api_key=False,
                )
            )
            created = True
    if created:
        db.commit()
    return list(
        db.scalars(
            select(AIProvider)
            .where(AIProvider.owner_id == user_id)
            .order_by(AIProvider.display_name.asc())
        ).all()
    )


@router.get("/health", response_model=HealthResponse, tags=["system"])
def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="digix-ai-studio-api",
        version=settings.version,
        environment=settings.env,
        database=engine.dialect.name,
    )


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED, tags=["auth"])
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    normalized_email = payload.email.lower().strip()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="user",
        plan_code="free",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    _ensure_default_providers(db, user.id)
    token = create_access_token(user.id, user.role)
    return AuthResponse(access_token=token, user=UserProfile.model_validate(user))


@router.post("/auth/login", response_model=AuthResponse, tags=["auth"])
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    normalized_email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    token = create_access_token(user.id, user.role)
    return AuthResponse(access_token=token, user=UserProfile.model_validate(user))


@router.get("/auth/me", response_model=UserProfile, tags=["auth"])
def me(current_user: User = Depends(get_current_user)) -> UserProfile:
    return UserProfile.model_validate(current_user)


@router.get("/dashboard/summary", response_model=DashboardSummary, tags=["dashboard"])
def dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummary:
    total_projects = db.scalar(
        select(func.count(Project.id)).where(Project.owner_id == current_user.id)
    ) or 0
    completed_renders = db.scalar(
        select(func.count(ProcessingJob.id)).where(
            ProcessingJob.owner_id == current_user.id,
            ProcessingJob.job_type == "render",
            ProcessingJob.status == "COMPLETED",
        )
    ) or 0
    processing_jobs = db.scalar(
        select(func.count(ProcessingJob.id)).where(
            ProcessingJob.owner_id == current_user.id,
            ProcessingJob.status.in_(["PENDING", "RUNNING"]),
        )
    ) or 0
    failed_jobs = db.scalar(
        select(func.count(ProcessingJob.id)).where(
            ProcessingJob.owner_id == current_user.id,
            ProcessingJob.status == "FAILED",
        )
    ) or 0
    ai_minutes_used = db.scalar(
        select(func.coalesce(func.sum(ProcessingJob.ai_minutes_used), 0.0)).where(
            ProcessingJob.owner_id == current_user.id
        )
    ) or 0.0
    storage_used_bytes = db.scalar(
        select(func.coalesce(func.sum(MediaAsset.size_bytes), 0)).where(
            MediaAsset.owner_id == current_user.id
        )
    ) or 0

    recent_projects = db.scalars(
        select(Project)
        .where(Project.owner_id == current_user.id)
        .order_by(Project.updated_at.desc())
        .limit(6)
    ).all()
    recent_jobs = db.scalars(
        select(ProcessingJob)
        .where(ProcessingJob.owner_id == current_user.id)
        .order_by(ProcessingJob.updated_at.desc())
        .limit(8)
    ).all()

    return DashboardSummary(
        total_projects=int(total_projects),
        completed_renders=int(completed_renders),
        processing_jobs=int(processing_jobs),
        failed_jobs=int(failed_jobs),
        ai_minutes_used=round(float(ai_minutes_used), 2),
        storage_used_bytes=int(storage_used_bytes),
        recent_projects=[ProjectResponse.model_validate(p) for p in recent_projects],
        recent_jobs=[JobResponse.model_validate(j) for j in recent_jobs],
    )


@router.get("/projects", response_model=list[ProjectResponse], tags=["projects"])
def list_projects(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ProjectResponse]:
    rows = db.scalars(
        select(Project)
        .where(Project.owner_id == current_user.id)
        .order_by(Project.updated_at.desc())
    ).all()
    return [ProjectResponse.model_validate(r) for r in rows]


@router.post("/projects", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED, tags=["projects"])
def create_project(
    payload: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = Project(
        owner_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        project_type=payload.project_type,
        source_language=payload.source_language,
        target_language=payload.target_language,
        status="draft",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.get("/projects/{project_id}", response_model=ProjectResponse, tags=["projects"])
def get_project(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return ProjectResponse.model_validate(project)


@router.patch("/projects/{project_id}", response_model=ProjectResponse, tags=["projects"])
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, field, value)
    db.commit()
    db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["projects"])
def delete_project(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.owner_id == current_user.id)
    )
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    db.delete(project)
    db.commit()


@router.get("/jobs", response_model=list[JobResponse], tags=["jobs"])
def list_jobs(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobResponse]:
    stmt = select(ProcessingJob).where(ProcessingJob.owner_id == current_user.id)
    if status_filter:
        stmt = stmt.where(ProcessingJob.status == status_filter)
    rows = db.scalars(stmt.order_by(ProcessingJob.updated_at.desc())).all()
    return [JobResponse.model_validate(r) for r in rows]


@router.post("/jobs/{job_id}/cancel", response_model=JobResponse, tags=["jobs"])
def cancel_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    job = db.scalar(
        select(ProcessingJob).where(
            ProcessingJob.id == job_id,
            ProcessingJob.owner_id == current_user.id,
        )
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    if job.status not in {"PENDING", "RUNNING", "WAITING_FOR_APPROVAL"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot cancel job in status {job.status}",
        )
    job.status = "CANCELLED"
    db.commit()
    db.refresh(job)
    return JobResponse.model_validate(job)


@router.post("/jobs/{job_id}/retry", response_model=JobResponse, tags=["jobs"])
def retry_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    job = db.scalar(
        select(ProcessingJob).where(
            ProcessingJob.id == job_id,
            ProcessingJob.owner_id == current_user.id,
        )
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    if job.status not in {"FAILED", "CANCELLED"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot retry job in status {job.status}",
        )
    job.status = "PENDING"
    job.progress = 0
    job.error_message = None
    db.commit()
    db.refresh(job)
    return JobResponse.model_validate(job)


@router.get("/providers", response_model=list[AIProviderResponse], tags=["providers"])
def list_providers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AIProviderResponse]:
    rows = _ensure_default_providers(db, current_user.id)
    return [AIProviderResponse.model_validate(r) for r in rows]


@router.put("/providers/{provider_key}", response_model=AIProviderResponse, tags=["providers"])
def update_provider(
    provider_key: str,
    payload: AIProviderUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIProviderResponse:
    _ensure_default_providers(db, current_user.id)
    provider = db.scalar(
        select(AIProvider).where(
            AIProvider.owner_id == current_user.id,
            AIProvider.provider_key == provider_key,
        )
    )
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")

    if payload.default_model is not None:
        provider.default_model = payload.default_model.strip() or None
    if payload.base_url is not None:
        provider.base_url = payload.base_url.strip() or None
    if payload.is_enabled is not None:
        provider.is_enabled = payload.is_enabled
    if payload.api_key is not None:
        cleaned = payload.api_key.strip()
        if cleaned:
            provider.encrypted_secret = encrypt_secret(cleaned)
            provider.has_api_key = True
            if payload.is_enabled is None:
                provider.is_enabled = True
        else:
            provider.encrypted_secret = None
            provider.has_api_key = False

    db.commit()
    db.refresh(provider)
    return AIProviderResponse.model_validate(provider)


@router.post("/providers/{provider_key}/test", response_model=ProviderTestResponse, tags=["providers"])
async def test_provider(
    provider_key: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProviderTestResponse:
    _ensure_default_providers(db, current_user.id)
    provider = db.scalar(
        select(AIProvider).where(
            AIProvider.owner_id == current_user.id,
            AIProvider.provider_key == provider_key,
        )
    )
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")
    ok, message = await test_provider_connection(provider)
    return ProviderTestResponse(ok=ok, provider_key=provider_key, message=message)


@router.post("/translate/text", response_model=TranslateTextResponse, tags=["translate"])
async def translate_text(
    payload: TranslateTextRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TranslateTextResponse:
    providers = _ensure_default_providers(db, current_user.id)
    llm_keys = {"gemini", "groq", "openai", "openrouter", "ollama"}

    chosen: AIProvider | None = None
    if payload.provider_key:
        chosen = next((p for p in providers if p.provider_key == payload.provider_key), None)
        if chosen is None or chosen.provider_key not in llm_keys:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported translation provider")
    else:
        # Prefer enabled providers with a key (or local ollama)
        enabled = [p for p in providers if p.provider_key in llm_keys and p.is_enabled]
        chosen = next((p for p in enabled if p.has_api_key or p.provider_key == "ollama"), None)
        if chosen is None:
            # Fallback to any provider that has an API key configured
            chosen = next((p for p in providers if p.provider_key in llm_keys and p.has_api_key), None)

    if chosen is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No AI translation provider is configured. Add a Gemini, Groq, or Ollama configuration in AI Models.",
        )

    job = ProcessingJob(
        owner_id=current_user.id,
        project_id=payload.project_id,
        job_type="translate",
        status="RUNNING",
        progress=15,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        translated, model_used = await translate_with_provider(
            provider=chosen,
            text=payload.text,
            source_language=payload.source_language,
            target_language=payload.target_language,
            glossary=payload.glossary,
        )
        job.status = "COMPLETED"
        job.progress = 100
        job.ai_minutes_used = round(max(0.1, len(payload.text) / 1500.0), 2)
        db.commit()
    except Exception as exc:
        job.status = "FAILED"
        job.error_message = str(exc)[:500]
        db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    return TranslateTextResponse(
        translated_text=translated,
        provider_key=chosen.provider_key,
        model_used=model_used,
        job_id=job.id,
    )


@router.get("/voice/voices", response_model=list[VoiceOption], tags=["voice"])
def list_voices(
    _current_user: User = Depends(get_current_user),
) -> list[VoiceOption]:
    return [VoiceOption(**v) for v in DEFAULT_VOICES]


@router.post("/voice/synthesize", response_model=SynthesizeVoiceResponse, tags=["voice"])
async def synthesize_voice(
    payload: SynthesizeVoiceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SynthesizeVoiceResponse:
    if not re.match(r"^[a-zA-Z0-9_-]+Neural$", payload.voice):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid voice identifier")
    if not re.match(r"^[+-]\d+%$", payload.rate):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid rate format (expected e.g. +0% or -10%)")
    if not re.match(r"^[+-]\d+Hz$", payload.pitch):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid pitch format (expected e.g. +0Hz)")

    job = ProcessingJob(
        owner_id=current_user.id,
        project_id=payload.project_id,
        job_type="tts",
        status="RUNNING",
        progress=20,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    asset_id = str(uuid.uuid4())
    storage_key = f"{current_user.id}/voiceovers/{asset_id}.mp3"
    output_path = Path(settings.storage_dir).resolve() / storage_key

    try:
        await synthesize_speech(
            text=payload.text,
            voice=payload.voice,
            output_path=output_path,
            rate=payload.rate,
            pitch=payload.pitch,
        )
        size_bytes = output_path.stat().st_size
        asset = MediaAsset(
            id=asset_id,
            owner_id=current_user.id,
            project_id=payload.project_id,
            name=f"voiceover-{payload.voice}.mp3",
            category="voiceover",
            mime_type="audio/mpeg",
            size_bytes=size_bytes,
            storage_key=storage_key,
        )
        db.add(asset)
        job.status = "COMPLETED"
        job.progress = 100
        job.output_path = storage_key
        job.ai_minutes_used = round(max(0.1, len(payload.text) / 1000.0), 2)
        db.commit()
        db.refresh(asset)
    except Exception as exc:
        job.status = "FAILED"
        job.error_message = str(exc)[:500]
        db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"TTS synthesis failed: {exc}")

    return SynthesizeVoiceResponse(
        asset=MediaAssetResponse.model_validate(asset),
        job_id=job.id,
        audio_url=f"/api/v1/media/{asset.id}/file",
    )


ALLOWED_MEDIA_EXTENSIONS = {
    ".mp4", ".mov", ".mkv", ".webm",
    ".mp3", ".wav", ".flac", ".m4a",
    ".png", ".jpg", ".jpeg", ".webp",
    ".srt", ".vtt", ".ass",
}


@router.get("/media", response_model=list[MediaAssetResponse], tags=["media"])
def list_media(
    category: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MediaAssetResponse]:
    stmt = select(MediaAsset).where(MediaAsset.owner_id == current_user.id)
    if category:
        stmt = stmt.where(MediaAsset.category == category)
    rows = db.scalars(stmt.order_by(MediaAsset.created_at.desc())).all()
    return [MediaAssetResponse.model_validate(r) for r in rows]


@router.post("/media/upload", response_model=MediaAssetResponse, status_code=status.HTTP_201_CREATED, tags=["media"])
async def upload_media(
    file: UploadFile = File(...),
    category: str = Form(default="video"),
    project_id: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MediaAssetResponse:
    original_name = Path(file.filename or "upload.bin").name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'.",
        )
    if category not in {"video", "image", "audio", "voiceover", "subtitle", "generated", "export"}:
        category = "video"

    asset_id = str(uuid.uuid4())
    storage_key = f"{current_user.id}/{category}/{asset_id}{ext}"
    dest_path = Path(settings.storage_dir).resolve() / storage_key
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    max_bytes = settings.max_upload_mb * 1024 * 1024
    total_bytes = 0
    with dest_path.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                out.close()
                dest_path.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"File exceeds {settings.max_upload_mb} MB limit.",
                )
            out.write(chunk)

    duration = probe_media_duration(dest_path) if ext in {".mp4", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".flac", ".m4a"} else None

    asset = MediaAsset(
        id=asset_id,
        owner_id=current_user.id,
        project_id=project_id or None,
        name=original_name,
        category=category,
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=total_bytes,
        storage_key=storage_key,
        duration_secs=duration,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return MediaAssetResponse.model_validate(asset)


@router.get("/media/{asset_id}/file", tags=["media"])
def get_media_file(
    asset_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == asset_id, MediaAsset.owner_id == current_user.id)
    )
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found")
    file_path = (Path(settings.storage_dir).resolve() / asset.storage_key).resolve()
    storage_root = Path(settings.storage_dir).resolve()
    if storage_root not in file_path.parents or not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored file not found")
    return FileResponse(path=file_path, media_type=asset.mime_type, filename=asset.name)


@router.delete("/media/{asset_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["media"])
def delete_media(
    asset_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == asset_id, MediaAsset.owner_id == current_user.id)
    )
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found")
    file_path = (Path(settings.storage_dir).resolve() / asset.storage_key).resolve()
    storage_root = Path(settings.storage_dir).resolve()
    if storage_root in file_path.parents:
        file_path.unlink(missing_ok=True)
    db.delete(asset)
    db.commit()


@router.get("/system/capabilities", response_model=SystemCapabilitiesResponse, tags=["system"])
async def system_capabilities(
    _current_user: User = Depends(get_current_user),
) -> SystemCapabilitiesResponse:
    ffmpeg_ok = resolve_ffmpeg_bin() is not None
    ffprobe_ok = resolve_ffprobe_bin() is not None
    try:
        import edge_tts  # noqa: F401
        edge_ok = True
    except ImportError:
        edge_ok = False

    ollama_ok = False
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            res = await client.get("http://127.0.0.1:11434/api/tags")
            ollama_ok = res.status_code == 200
    except Exception:
        ollama_ok = False

    return SystemCapabilitiesResponse(
        ffmpeg_available=ffmpeg_ok,
        ffprobe_available=ffprobe_ok,
        edge_tts_available=edge_ok,
        ollama_reachable=ollama_ok,
        free_stack_ready=edge_ok and ffmpeg_ok,
    )


def _resolve_user_asset_path(storage_key: str) -> Path:
    storage_root = Path(settings.storage_dir).resolve()
    file_path = (storage_root / storage_key).resolve()
    if storage_root not in file_path.parents or not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored media file not found")
    return file_path


@router.post("/media/{asset_id}/extract-audio", response_model=MediaAssetResponse, tags=["media"])
async def extract_audio_from_media(
    asset_id: str,
    payload: ExtractAudioRequest = ExtractAudioRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MediaAssetResponse:
    video_asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == asset_id, MediaAsset.owner_id == current_user.id)
    )
    if video_asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found")

    input_path = _resolve_user_asset_path(video_asset.storage_key)
    out_id = str(uuid.uuid4())
    ext = payload.audio_format
    storage_key = f"{current_user.id}/audio/{out_id}.{ext}"
    output_path = Path(settings.storage_dir).resolve() / storage_key

    job = ProcessingJob(
        owner_id=current_user.id,
        project_id=video_asset.project_id,
        job_type="separate",
        status="RUNNING",
        progress=25,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        await extract_audio_ffmpeg(input_path, output_path, audio_format=ext)
        size_bytes = output_path.stat().st_size
        duration = probe_media_duration(output_path)
        audio_asset = MediaAsset(
            id=out_id,
            owner_id=current_user.id,
            project_id=video_asset.project_id,
            name=f"{Path(video_asset.name).stem}.{ext}",
            category="audio",
            mime_type="audio/mpeg" if ext == "mp3" else "audio/wav",
            size_bytes=size_bytes,
            storage_key=storage_key,
            duration_secs=duration,
        )
        db.add(audio_asset)
        job.status = "COMPLETED"
        job.progress = 100
        job.output_path = storage_key
        db.commit()
        db.refresh(audio_asset)
        await job_hub.broadcast_job(current_user.id, JobResponse.model_validate(job).model_dump(mode="json"))
        return MediaAssetResponse.model_validate(audio_asset)
    except Exception as exc:
        job.status = "FAILED"
        job.error_message = str(exc)[:500]
        db.commit()
        await job_hub.broadcast_job(current_user.id, JobResponse.model_validate(job).model_dump(mode="json"))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


async def _run_render_dub_job(
    job_id: str,
    user_id: str,
    project_id: str | None,
    video_path: Path,
    video_name: str,
    audio_path: Path | None,
    subtitle_path: Path | None,
    keep_original_audio: bool,
    original_volume: float,
) -> None:
    db = SessionLocal()
    try:
        job = db.get(ProcessingJob, job_id)
        if job is None or job.status == "CANCELLED":
            return
        job.status = "RUNNING"
        job.progress = 30
        db.commit()
        await job_hub.broadcast_job(user_id, JobResponse.model_validate(job).model_dump(mode="json"))

        out_id = str(uuid.uuid4())
        storage_key = f"{user_id}/export/{out_id}.mp4"
        output_path = Path(settings.storage_dir).resolve() / storage_key

        await render_dubbed_video_ffmpeg(
            input_video=video_path,
            output_video=output_path,
            dub_audio=audio_path,
            subtitle_file=subtitle_path,
            keep_original_audio=keep_original_audio,
            original_volume=original_volume,
        )

        size_bytes = output_path.stat().st_size
        duration = probe_media_duration(output_path)
        export_asset = MediaAsset(
            id=out_id,
            owner_id=user_id,
            project_id=project_id,
            name=f"{Path(video_name).stem}-rendered.mp4",
            category="export",
            mime_type="video/mp4",
            size_bytes=size_bytes,
            storage_key=storage_key,
            duration_secs=duration,
        )
        db.add(export_asset)
        job.status = "COMPLETED"
        job.progress = 100
        job.output_path = storage_key
        db.commit()
        await job_hub.broadcast_job(user_id, JobResponse.model_validate(job).model_dump(mode="json"))
    except Exception as exc:
        job = db.get(ProcessingJob, job_id)
        if job is not None:
            job.status = "FAILED"
            job.error_message = str(exc)[:500]
            db.commit()
            await job_hub.broadcast_job(user_id, JobResponse.model_validate(job).model_dump(mode="json"))
    finally:
        db.close()


@router.post("/media/render-dub", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED, tags=["media"])
async def start_render_dub(
    payload: RenderDubRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    video_asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == payload.video_asset_id, MediaAsset.owner_id == current_user.id)
    )
    if video_asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video asset not found")
    video_path = _resolve_user_asset_path(video_asset.storage_key)

    audio_path: Path | None = None
    if payload.audio_asset_id:
        audio_asset = db.scalar(
            select(MediaAsset).where(MediaAsset.id == payload.audio_asset_id, MediaAsset.owner_id == current_user.id)
        )
        if audio_asset is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio asset not found")
        audio_path = _resolve_user_asset_path(audio_asset.storage_key)

    subtitle_path: Path | None = None
    if payload.subtitle_asset_id:
        sub_asset = db.scalar(
            select(MediaAsset).where(MediaAsset.id == payload.subtitle_asset_id, MediaAsset.owner_id == current_user.id)
        )
        if sub_asset is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subtitle asset not found")
        subtitle_path = _resolve_user_asset_path(sub_asset.storage_key)

    job = ProcessingJob(
        owner_id=current_user.id,
        project_id=payload.project_id or video_asset.project_id,
        job_type="render",
        status="PENDING",
        progress=5,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(
        _run_render_dub_job,
        job.id,
        current_user.id,
        job.project_id,
        video_path,
        video_asset.name,
        audio_path,
        subtitle_path,
        payload.keep_original_audio,
        payload.original_volume,
    )
    return JobResponse.model_validate(job)


@router.websocket("/ws/jobs")
async def ws_jobs(websocket: WebSocket, token: str = Query(...)) -> None:
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        if not user_id:
            await websocket.close(code=1008)
            return
    except Exception:
        await websocket.close(code=1008)
        return

    await job_hub.connect(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        job_hub.disconnect(user_id, websocket)


@router.get("/glossary", response_model=list[GlossaryTermResponse], tags=["glossary"])
def list_glossary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GlossaryTermResponse]:
    rows = db.scalars(
        select(GlossaryTerm)
        .where(GlossaryTerm.owner_id == current_user.id)
        .order_by(GlossaryTerm.created_at.desc())
    ).all()
    return [GlossaryTermResponse.model_validate(r) for r in rows]


@router.post("/glossary", response_model=GlossaryTermResponse, status_code=status.HTTP_201_CREATED, tags=["glossary"])
def create_glossary_term(
    payload: GlossaryTermCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GlossaryTermResponse:
    term = GlossaryTerm(
        owner_id=current_user.id,
        source_term=payload.source_term.strip(),
        target_term=payload.target_term.strip(),
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(term)
    db.commit()
    db.refresh(term)
    return GlossaryTermResponse.model_validate(term)


@router.delete("/glossary/{term_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["glossary"])
def delete_glossary_term(
    term_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    term = db.scalar(
        select(GlossaryTerm).where(GlossaryTerm.id == term_id, GlossaryTerm.owner_id == current_user.id)
    )
    if term is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Glossary term not found")
    db.delete(term)
    db.commit()


@router.post("/translate/transcribe", response_model=TranscribeAssetResponse, tags=["translate"])
async def transcribe_asset(
    payload: TranscribeAssetRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TranscribeAssetResponse:
    asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == payload.asset_id, MediaAsset.owner_id == current_user.id)
    )
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found")

    providers = _ensure_default_providers(db, current_user.id)
    stt_keys = {"gemini", "groq", "openai"}
    chosen: AIProvider | None = None
    if payload.provider_key:
        chosen = next((p for p in providers if p.provider_key == payload.provider_key), None)
    else:
        enabled = [p for p in providers if p.provider_key in stt_keys and p.is_enabled and p.has_api_key]
        chosen = enabled[0] if enabled else next((p for p in providers if p.provider_key in stt_keys and p.has_api_key), None)

    if chosen is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No transcription provider configured. Add a Gemini, Groq, or OpenAI key in AI Models.",
        )

    source_path = _resolve_user_asset_path(asset.storage_key)
    temp_audio: Path | None = None
    audio_path = source_path

    job = ProcessingJob(
        owner_id=current_user.id,
        project_id=asset.project_id,
        job_type="transcribe",
        status="RUNNING",
        progress=20,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        if source_path.suffix.lower() not in {".mp3", ".wav"}:
            temp_audio = Path(settings.storage_dir).resolve() / f"{current_user.id}/tmp/{uuid.uuid4()}.mp3"
            await extract_audio_ffmpeg(source_path, temp_audio, audio_format="mp3")
            audio_path = temp_audio

        raw_segments, model_used = await transcribe_audio_with_provider(
            provider=chosen,
            audio_path=audio_path,
            source_language=payload.source_language,
        )
        job.status = "COMPLETED"
        job.progress = 100
        job.ai_minutes_used = round(max(0.1, (asset.duration_secs or 30.0) / 60.0), 2)
        db.commit()
    except Exception as exc:
        job.status = "FAILED"
        job.error_message = str(exc)[:500]
        db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    finally:
        if temp_audio is not None:
            temp_audio.unlink(missing_ok=True)

    return TranscribeAssetResponse(
        segments=[TranscriptSegment(**s) for s in raw_segments],
        provider_key=chosen.provider_key,
        model_used=model_used,
        job_id=job.id,
    )


def _format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


@router.post("/translate/dub-segments", response_model=DubSegmentsResponse, tags=["translate"])
async def dub_segments(
    payload: DubSegmentsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DubSegmentsResponse:
    for seg in payload.segments:
        if not re.match(r"^[a-zA-Z0-9_-]+Neural$", seg.voice):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid voice '{seg.voice}'")
        if not re.match(r"^[+-]\d+%$", seg.rate):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid rate '{seg.rate}'")

    job = ProcessingJob(
        owner_id=current_user.id,
        project_id=payload.project_id,
        job_type="tts",
        status="RUNNING",
        progress=10,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    temp_files: list[Path] = []
    try:
        clips: list[tuple[Path, float]] = []
        srt_lines: list[str] = []
        tmp_dir = Path(settings.storage_dir).resolve() / f"{current_user.id}/tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        for idx, seg in enumerate(payload.segments, start=1):
            clip_path = tmp_dir / f"{uuid.uuid4()}.mp3"
            temp_files.append(clip_path)
            await synthesize_speech(
                text=seg.text,
                voice=seg.voice,
                output_path=clip_path,
                rate=seg.rate,
            )
            clips.append((clip_path, seg.start))
            srt_lines.append(
                f"{idx}\n{_format_srt_ts(seg.start)} --> {_format_srt_ts(max(seg.end, seg.start + 1.0))}\n{seg.text}\n"
            )

        audio_id = str(uuid.uuid4())
        audio_key = f"{current_user.id}/voiceovers/{audio_id}.mp3"
        audio_out = Path(settings.storage_dir).resolve() / audio_key
        await assemble_dub_track_ffmpeg(clips, audio_out)

        srt_id = str(uuid.uuid4())
        srt_key = f"{current_user.id}/subtitle/{srt_id}.srt"
        srt_out = Path(settings.storage_dir).resolve() / srt_key
        srt_out.parent.mkdir(parents=True, exist_ok=True)
        srt_out.write_text("\n".join(srt_lines), encoding="utf-8")

        audio_asset = MediaAsset(
            id=audio_id,
            owner_id=current_user.id,
            project_id=payload.project_id,
            name="dubbed-track.mp3",
            category="voiceover",
            mime_type="audio/mpeg",
            size_bytes=audio_out.stat().st_size,
            storage_key=audio_key,
            duration_secs=probe_media_duration(audio_out),
        )
        srt_asset = MediaAsset(
            id=srt_id,
            owner_id=current_user.id,
            project_id=payload.project_id,
            name="translated-dub.srt",
            category="subtitle",
            mime_type="text/plain",
            size_bytes=srt_out.stat().st_size,
            storage_key=srt_key,
        )
        db.add(audio_asset)
        db.add(srt_asset)
        job.status = "COMPLETED"
        job.progress = 100
        job.output_path = audio_key
        db.commit()
        db.refresh(audio_asset)
        db.refresh(srt_asset)

        return DubSegmentsResponse(
            audio_asset=MediaAssetResponse.model_validate(audio_asset),
            subtitle_asset=MediaAssetResponse.model_validate(srt_asset),
            job_id=job.id,
        )
    except Exception as exc:
        job.status = "FAILED"
        job.error_message = str(exc)[:500]
        db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Dub assembly failed: {exc}")
    finally:
        for f in temp_files:
            f.unlink(missing_ok=True)


# --- Phase 4: Authorized Voice Profiles & Consent Registry ---

@router.get("/voice/profiles", response_model=list[VoiceProfileResponse], tags=["voice"])
def list_voice_profiles(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[VoiceProfileResponse]:
    rows = db.scalars(
        select(VoiceProfile)
        .where(VoiceProfile.owner_id == current_user.id)
        .order_by(VoiceProfile.created_at.desc())
    ).all()
    return [VoiceProfileResponse.model_validate(r) for r in rows]


@router.post("/voice/profiles", response_model=VoiceProfileResponse, status_code=status.HTTP_201_CREATED, tags=["voice"])
def create_voice_profile(
    payload: VoiceProfileCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VoiceProfileResponse:
    if not payload.consent_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit permission from the voice owner is required before creating a voice profile.",
        )
    profile = VoiceProfile(
        owner_id=current_user.id,
        name=payload.name.strip(),
        language=payload.language,
        consent_confirmed=True,
        consent_owner_name=payload.consent_owner_name.strip(),
        sample_asset_id=payload.sample_asset_id,
    )
    db.add(profile)
    db.add(AuditLog(actor_id=current_user.id, action="voice_profile.create", resource=profile.name))
    db.commit()
    db.refresh(profile)
    return VoiceProfileResponse.model_validate(profile)


@router.delete("/voice/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["voice"])
def delete_voice_profile(
    profile_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    profile = db.scalar(
        select(VoiceProfile).where(VoiceProfile.id == profile_id, VoiceProfile.owner_id == current_user.id)
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice profile not found")
    db.add(AuditLog(actor_id=current_user.id, action="voice_profile.delete", resource=profile.name))
    db.delete(profile)
    db.commit()


# --- Phase 5: AI Video Generator (Storyboard & Script-to-Video) ---

def _pick_llm_provider(db: Session, user_id: str, provider_key: str | None = None) -> AIProvider:
    providers = _ensure_default_providers(db, user_id)
    llm_keys = {"gemini", "groq", "openai", "openrouter", "ollama"}
    if provider_key:
        chosen = next((p for p in providers if p.provider_key == provider_key and p.provider_key in llm_keys), None)
    else:
        enabled = [p for p in providers if p.provider_key in llm_keys and p.is_enabled and (p.has_api_key or p.provider_key == "ollama")]
        chosen = enabled[0] if enabled else next((p for p in providers if p.provider_key in llm_keys and p.has_api_key), None)
    if chosen is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No AI provider configured. Add a Gemini, Groq, or Ollama configuration in AI Models.",
        )
    return chosen


@router.post("/generate/storyboard", response_model=StoryboardResponse, tags=["generate"])
async def generate_storyboard(
    payload: StoryboardRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StoryboardResponse:
    chosen = _pick_llm_provider(db, current_user.id, payload.provider_key)
    system_prompt = (
        "You are an AI video director. Given a topic or script, return ONLY a JSON object with keys: "
        '"title" (string) and "scenes" (array of objects with "scene_number" int, "visual_prompt" string, '
        '"narration" string in the requested target language, "duration_secs" float).'
    )
    user_prompt = (
        f"Topic: {payload.topic}\n"
        f"Target narration language: {payload.target_language}\n"
        f"Number of scenes: {payload.scene_count}\n"
        f"Aspect ratio: {payload.aspect_ratio}"
    )
    try:
        data, model_used = await generate_json_with_provider(chosen, system_prompt, user_prompt)
        raw_scenes = data.get("scenes", []) if isinstance(data, dict) else []
        scenes = [
            StoryboardScene(
                scene_number=int(s.get("scene_number", idx + 1)),
                visual_prompt=str(s.get("visual_prompt", "")),
                narration=str(s.get("narration", "")),
                duration_secs=float(s.get("duration_secs", 5.0)),
            )
            for idx, s in enumerate(raw_scenes)
        ]
        title = str(data.get("title", payload.topic[:60])) if isinstance(data, dict) else payload.topic[:60]
        return StoryboardResponse(title=title, scenes=scenes, provider_key=chosen.provider_key, model_used=model_used)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


# --- Phase 6: Audio Studio & Video Editor ---

@router.post("/audio/process", response_model=MediaAssetResponse, tags=["audio"])
async def process_audio(
    payload: AudioProcessRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MediaAssetResponse:
    asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == payload.asset_id, MediaAsset.owner_id == current_user.id)
    )
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio asset not found")

    in_path = _resolve_user_asset_path(asset.storage_key)
    if not in_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source audio file is missing from storage.")
    out_id = str(uuid.uuid4())
    ext = payload.output_format
    storage_key = f"{current_user.id}/audio/{out_id}.{ext}"
    out_path = Path(settings.storage_dir).resolve() / storage_key

    try:
        await process_audio_ffmpeg(
            input_audio=in_path,
            output_audio=out_path,
            operation=payload.operation,
            output_format=ext,
            trim_start=payload.trim_start,
            trim_duration=payload.trim_duration,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    mime_map = {"mp3": "audio/mpeg", "wav": "audio/wav", "flac": "audio/flac"}
    new_asset = MediaAsset(
        id=out_id,
        owner_id=current_user.id,
        project_id=asset.project_id,
        name=f"{Path(asset.name).stem}-{payload.operation}.{ext}",
        category="audio",
        mime_type=mime_map[ext],
        size_bytes=out_path.stat().st_size,
        storage_key=storage_key,
        duration_secs=probe_media_duration(out_path),
    )
    db.add(new_asset)
    db.commit()
    db.refresh(new_asset)
    return MediaAssetResponse.model_validate(new_asset)


@router.post("/editor/export", response_model=MediaAssetResponse, tags=["editor"])
async def export_edited_video(
    payload: VideoEditExportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MediaAssetResponse:
    asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == payload.asset_id, MediaAsset.owner_id == current_user.id)
    )
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video asset not found")

    in_path = _resolve_user_asset_path(asset.storage_key)
    if not in_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source video file is missing from storage.")
    out_id = str(uuid.uuid4())
    ext = payload.output_format
    storage_key = f"{current_user.id}/export/{out_id}.{ext}"
    out_path = Path(settings.storage_dir).resolve() / storage_key

    try:
        await edit_export_video_ffmpeg(
            input_video=in_path,
            output_video=out_path,
            trim_start=payload.trim_start,
            trim_duration=payload.trim_duration,
            aspect_ratio=payload.aspect_ratio,
            speed=payload.speed,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
    new_asset = MediaAsset(
        id=out_id,
        owner_id=current_user.id,
        project_id=asset.project_id,
        name=f"{Path(asset.name).stem}-edited.{ext}",
        category="export",
        mime_type="video/mp4" if ext == "mp4" else "video/quicktime",
        size_bytes=out_path.stat().st_size,
        storage_key=storage_key,
        duration_secs=probe_media_duration(out_path),
    )
    db.add(new_asset)
    db.commit()
    db.refresh(new_asset)
    return MediaAssetResponse.model_validate(new_asset)


# --- Authorized Media URL Importer (No cookie stealing / private APIs) ---

_download_job_states: dict[str, dict] = {}


@router.post("/media/inspect-url", response_model=InspectMediaUrlResponse, tags=["media"])
async def inspect_media_url(
    payload: InspectMediaUrlRequest,
    current_user: User = Depends(get_current_user),
) -> InspectMediaUrlResponse:
    try:
        adapter = provider_registry.detect(payload.url)
        info = await adapter.extract_info(payload.url.strip())
    except MediaDownloaderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return InspectMediaUrlResponse(
        url=info.url,
        platform=info.platform,
        platform_label=info.platform_label,
        title=info.title,
        thumbnail_url=info.thumbnail_url,
        duration_secs=info.duration_secs,
        uploader=info.uploader,
        formats=[
            MediaFormatOptionResponse(
                format_id=f.format_id,
                label=f.label,
                container=f.container,
                media_type=f.media_type,
                quality=f.quality,
                height=f.height,
                filesize_bytes=f.filesize_bytes,
                has_audio=f.has_audio,
                requires_ffmpeg=f.requires_ffmpeg,
            )
            for f in info.formats
        ],
    )


async def _run_media_download_job(
    job_id: str,
    user_id: str,
    url: str,
    format_id: str,
    filename: str | None,
) -> None:
    db = SessionLocal()
    try:
        job = db.get(ProcessingJob, job_id)
        if not job:
            return
        adapter = provider_registry.detect(url)
        job.status = "RUNNING"
        job.progress = 2
        db.commit()
        await job_hub.broadcast_job(user_id, JobResponse.model_validate(job).model_dump(mode="json"))

        async def _on_progress(prog: DownloadProgress) -> None:
            state = _download_job_states.get(job_id)
            if state is not None:
                state["progress"] = prog.percent
                state["stage"] = prog.stage
                state["downloaded_bytes"] = prog.downloaded_bytes
                state["total_bytes"] = prog.total_bytes
                state["speed_bytes_per_sec"] = prog.speed_bytes_per_sec
                state["eta_seconds"] = prog.eta_seconds

            inner_job = db.get(ProcessingJob, job_id)
            if inner_job and inner_job.progress != prog.percent:
                inner_job.progress = prog.percent
                db.commit()
                await job_hub.broadcast_job(user_id, JobResponse.model_validate(inner_job).model_dump(mode="json"))

        staging_dir = Path(settings.storage_dir).resolve() / user_id / "_staging" / job_id
        result = await adapter.download(
            url=url,
            format_id=format_id,
            output_dir=staging_dir,
            filename=filename,
            on_progress=_on_progress,
        )

        asset_id = str(uuid.uuid4())
        ext = result.file_path.suffix.lower() or ".mp4"
        storage_key = f"{user_id}/{result.category}/{asset_id}{ext}"
        dest = Path(settings.storage_dir).resolve() / storage_key
        dest.parent.mkdir(parents=True, exist_ok=True)
        result.file_path.replace(dest)
        shutil.rmtree(staging_dir, ignore_errors=True)

        asset = MediaAsset(
            id=asset_id,
            owner_id=user_id,
            name=result.filename,
            category=result.category,
            mime_type=result.mime_type,
            size_bytes=dest.stat().st_size,
            storage_key=storage_key,
            duration_secs=result.duration_secs,
        )
        db.add(asset)

        job = db.get(ProcessingJob, job_id)
        if job:
            job.status = "COMPLETED"
            job.progress = 100
            job.output_path = storage_key
            db.commit()
            db.refresh(asset)
            state = _download_job_states.get(job_id)
            if state is not None:
                state["status"] = "COMPLETED"
                state["progress"] = 100
                state["stage"] = "completed"
                state["title"] = result.title or result.filename
                state["asset_id"] = asset.id
            await job_hub.broadcast_job(user_id, JobResponse.model_validate(job).model_dump(mode="json"))
    except MediaDownloaderError as exc:
        job = db.get(ProcessingJob, job_id)
        if job:
            job.status = "FAILED"
            job.error_message = exc.message[:500]
            db.commit()
            state = _download_job_states.get(job_id)
            if state is not None:
                state["status"] = "FAILED"
                state["stage"] = "failed"
                state["error_message"] = exc.message
            await job_hub.broadcast_job(user_id, JobResponse.model_validate(job).model_dump(mode="json"))
    except Exception as exc:
        job = db.get(ProcessingJob, job_id)
        if job:
            job.status = "FAILED"
            job.error_message = str(exc)[:500]
            db.commit()
            state = _download_job_states.get(job_id)
            if state is not None:
                state["status"] = "FAILED"
                state["stage"] = "failed"
                state["error_message"] = str(exc)[:500]
            await job_hub.broadcast_job(user_id, JobResponse.model_validate(job).model_dump(mode="json"))
    finally:
        db.close()


@router.post("/media/download-url", response_model=MediaDownloadJobStatusResponse, status_code=status.HTTP_202_ACCEPTED, tags=["media"])
async def start_media_download(
    payload: StartMediaDownloadRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MediaDownloadJobStatusResponse:
    try:
        adapter = provider_registry.detect(payload.url)
    except MediaDownloaderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    job = ProcessingJob(
        owner_id=current_user.id,
        job_type="download",
        status="PENDING",
        progress=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    _download_job_states[job.id] = {
        "job_id": job.id,
        "owner_id": current_user.id,
        "status": "PENDING",
        "progress": 0,
        "stage": "queued",
        "platform": adapter.platform_id,
        "platform_label": adapter.platform_label,
        "title": payload.filename,
        "downloaded_bytes": None,
        "total_bytes": None,
        "speed_bytes_per_sec": None,
        "eta_seconds": None,
        "error_message": None,
        "asset_id": None,
    }

    asyncio.create_task(
        _run_media_download_job(
            job_id=job.id,
            user_id=current_user.id,
            url=payload.url.strip(),
            format_id=payload.format_id,
            filename=payload.filename,
        )
    )

    state = _download_job_states[job.id]
    return MediaDownloadJobStatusResponse(
        job_id=job.id,
        status=state["status"],
        progress=state["progress"],
        stage=state["stage"],
        platform=state["platform"],
        platform_label=state["platform_label"],
        title=state["title"],
    )


@router.get("/media/download-jobs/{job_id}", response_model=MediaDownloadJobStatusResponse, tags=["media"])
def get_media_download_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MediaDownloadJobStatusResponse:
    job = db.get(ProcessingJob, job_id)
    if not job or job.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Download job not found")

    state = _download_job_states.get(job_id, {})
    asset_resp: MediaAssetResponse | None = None
    if state.get("asset_id"):
        asset = db.get(MediaAsset, state["asset_id"])
        if asset and asset.owner_id == current_user.id:
            asset_resp = MediaAssetResponse.model_validate(asset)
    elif job.output_path:
        asset = db.scalar(
            select(MediaAsset).where(MediaAsset.owner_id == current_user.id, MediaAsset.storage_key == job.output_path)
        )
        if asset:
            asset_resp = MediaAssetResponse.model_validate(asset)

    return MediaDownloadJobStatusResponse(
        job_id=job.id,
        status=job.status,
        progress=job.progress,
        stage=state.get("stage", job.status.lower()),
        platform=state.get("platform", "unknown"),
        platform_label=state.get("platform_label", "Media"),
        title=state.get("title"),
        downloaded_bytes=state.get("downloaded_bytes"),
        total_bytes=state.get("total_bytes"),
        speed_bytes_per_sec=state.get("speed_bytes_per_sec"),
        eta_seconds=state.get("eta_seconds"),
        error_message=job.error_message or state.get("error_message"),
        asset=asset_resp,
    )

@router.post("/media/import-url", response_model=MediaAssetResponse, status_code=status.HTTP_201_CREATED, tags=["media"])
async def import_authorized_url(
    payload: ImportUrlRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MediaAssetResponse:
    if not payload.url.startswith("https://"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only HTTPS authorized direct media URLs are supported.")

    raw_name = payload.filename or Path(payload.url.split("?")[0]).name or "imported.mp4"
    ext = Path(raw_name).suffix.lower()
    if ext not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported media file extension '{ext}'.")

    asset_id = str(uuid.uuid4())
    storage_key = f"{current_user.id}/{payload.category}/{asset_id}{ext}"
    dest = Path(settings.storage_dir).resolve() / storage_key
    dest.parent.mkdir(parents=True, exist_ok=True)

    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        res = await client.get(payload.url)
        if res.status_code != 200:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Download failed (HTTP {res.status_code}).")
        dest.write_bytes(res.content)

    asset = MediaAsset(
        id=asset_id,
        owner_id=current_user.id,
        name=raw_name,
        category=payload.category,
        mime_type=res.headers.get("content-type", "application/octet-stream").split(";")[0],
        size_bytes=dest.stat().st_size,
        storage_key=storage_key,
        duration_secs=probe_media_duration(dest),
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return MediaAssetResponse.model_validate(asset)


# --- Phase 7: AI Agents (Explicit State Machine + Human Approval Gate) ---

AGENT_CATALOG = {
    "video_translation": "Video Translation Agent",
    "youtube_content": "YouTube Content Agent",
    "facebook_content": "Facebook Content Agent",
    "social_repurpose": "Social Media Repurposing Agent",
    "content_research": "Content Research Agent",
}


@router.get("/agents/runs", response_model=list[AgentRunResponse], tags=["agents"])
def list_agent_runs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AgentRunResponse]:
    rows = db.scalars(
        select(AgentRun).where(AgentRun.owner_id == current_user.id).order_by(AgentRun.created_at.desc())
    ).all()
    return [AgentRunResponse.model_validate(r) for r in rows]


@router.post("/agents/{agent_type}/run", response_model=AgentRunResponse, status_code=status.HTTP_201_CREATED, tags=["agents"])
async def run_agent(
    agent_type: str,
    payload: AgentRunCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentRunResponse:
    if agent_type not in AGENT_CATALOG:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown agent type")

    chosen = _pick_llm_provider(db, current_user.id)
    run = AgentRun(
        owner_id=current_user.id,
        agent_type=agent_type,
        title=payload.title.strip(),
        status="RUNNING",
        input_payload=payload.model_dump(),
        logs=[f"Started {AGENT_CATALOG[agent_type]} using {chosen.display_name}."],
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    system_prompt = (
        f"You are the {AGENT_CATALOG[agent_type]} in DigiX AI Studio. "
        "Produce a structured JSON plan with keys: 'summary' (string), 'script_or_outline' (string), "
        "'captions_or_hashtags' (array of strings), and 'recommended_next_step' (string)."
    )
    user_prompt = f"Topic/Prompt: {payload.topic_or_prompt}\nTarget Language: {payload.target_language}"
    try:
        output, model_used = await generate_json_with_provider(chosen, system_prompt, user_prompt)
        run.output_payload = output if isinstance(output, dict) else {"result": output}
        run.status = "WAITING_FOR_APPROVAL"
        run.logs = [*run.logs, f"Generated plan via {model_used}. Waiting for human approval before publishing/render."]
        db.commit()
        db.refresh(run)
    except Exception as exc:
        run.status = "FAILED"
        run.error_message = str(exc)[:500]
        run.logs = [*run.logs, f"Failed: {exc}"]
        db.commit()
        db.refresh(run)

    return AgentRunResponse.model_validate(run)


@router.post("/agents/runs/{run_id}/approve", response_model=AgentRunResponse, tags=["agents"])
def approve_agent_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentRunResponse:
    run = db.scalar(select(AgentRun).where(AgentRun.id == run_id, AgentRun.owner_id == current_user.id))
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent run not found")
    if run.status != "WAITING_FOR_APPROVAL":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Run is in status {run.status}")
    run.status = "COMPLETED"
    run.logs = [*run.logs, "Human approval granted. Execution completed."]
    db.add(AuditLog(actor_id=current_user.id, action="agent.approve", resource=run.id))
    db.commit()
    db.refresh(run)
    return AgentRunResponse.model_validate(run)


@router.post("/agents/runs/{run_id}/cancel", response_model=AgentRunResponse, tags=["agents"])
def cancel_agent_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AgentRunResponse:
    run = db.scalar(select(AgentRun).where(AgentRun.id == run_id, AgentRun.owner_id == current_user.id))
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent run not found")
    run.status = "CANCELLED"
    run.logs = [*run.logs, "Cancelled by user."]
    db.commit()
    db.refresh(run)
    return AgentRunResponse.model_validate(run)


# --- Phase 8: Automation Workflows ---

@router.get("/workflows", response_model=list[WorkflowResponse], tags=["workflows"])
def list_workflows(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkflowResponse]:
    rows = db.scalars(
        select(AutomationWorkflow)
        .where(AutomationWorkflow.owner_id == current_user.id)
        .order_by(AutomationWorkflow.updated_at.desc())
    ).all()
    return [WorkflowResponse.model_validate(r) for r in rows]


@router.post("/workflows", response_model=WorkflowResponse, status_code=status.HTTP_201_CREATED, tags=["workflows"])
def create_workflow(
    payload: WorkflowCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    wf = AutomationWorkflow(
        owner_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        nodes=payload.nodes,
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)
    return WorkflowResponse.model_validate(wf)


@router.post("/workflows/{workflow_id}/execute", response_model=WorkflowResponse, tags=["workflows"])
async def execute_workflow(
    workflow_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    wf = db.scalar(
        select(AutomationWorkflow).where(
            AutomationWorkflow.id == workflow_id,
            AutomationWorkflow.owner_id == current_user.id,
        )
    )
    if wf is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")

    trace: list[dict] = []
    current_text = "Welcome to DigiX AI Studio automated pipeline."
    for idx, node in enumerate(wf.nodes, start=1):
        node_type = node.get("type", "step")
        if node_type == "translate":
            chosen = _pick_llm_provider(db, current_user.id)
            translated, _ = await translate_with_provider(
                chosen,
                node.get("text") or current_text,
                "auto",
                node.get("target_language", "km"),
            )
            current_text = translated
            trace.append({"step": idx, "type": node_type, "status": "COMPLETED", "preview": current_text[:120]})
        elif node_type == "tts":
            out_id = str(uuid.uuid4())
            storage_key = f"{current_user.id}/voiceovers/{out_id}.mp3"
            out_path = Path(settings.storage_dir).resolve() / storage_key
            await synthesize_speech(current_text, node.get("voice", "km-KH-SreymomNeural"), out_path)
            asset = MediaAsset(
                id=out_id,
                owner_id=current_user.id,
                name=f"workflow-{wf.name}.mp3",
                category="voiceover",
                mime_type="audio/mpeg",
                size_bytes=out_path.stat().st_size,
                storage_key=storage_key,
            )
            db.add(asset)
            trace.append({"step": idx, "type": node_type, "status": "COMPLETED", "asset_id": out_id})
        else:
            trace.append({"step": idx, "type": node_type, "status": "COMPLETED"})

    wf.last_status = "COMPLETED"
    wf.last_output = {"trace": trace}
    db.commit()
    db.refresh(wf)
    return WorkflowResponse.model_validate(wf)


@router.delete("/workflows/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["workflows"])
def delete_workflow(
    workflow_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    wf = db.scalar(
        select(AutomationWorkflow).where(
            AutomationWorkflow.id == workflow_id,
            AutomationWorkflow.owner_id == current_user.id,
        )
    )
    if wf is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")
    db.delete(wf)
    db.commit()


# --- Phase 9 & 10: Admin Overview (RBAC enforced on backend) ---

@router.get("/admin/overview", response_model=AdminOverviewResponse, tags=["admin"])
def admin_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AdminOverviewResponse:
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return AdminOverviewResponse(
        total_users=len(users),
        total_projects=int(db.scalar(select(func.count(Project.id))) or 0),
        total_jobs=int(db.scalar(select(func.count(ProcessingJob.id))) or 0),
        failed_jobs=int(db.scalar(select(func.count(ProcessingJob.id)).where(ProcessingJob.status == "FAILED")) or 0),
        total_media_bytes=int(db.scalar(select(func.coalesce(func.sum(MediaAsset.size_bytes), 0))) or 0),
        users=[UserProfile.model_validate(u) for u in users],
    )


# --- AI Voice Changer Module ---

VOICE_CHANGER_MAX_UPLOAD_BYTES = 1024 * 1024 * 1024  # 1 GB
VOICE_CHANGER_ALLOWED_EXTS = {".mp3", ".wav", ".mp4"}
VOICE_CHANGER_DAILY_LIMITS = {"free": 15, "pro": 100, "business": 500}
_voice_changer_job_states: dict[str, dict] = {}


def _voice_changer_daily_used(db: Session, user_id: str) -> int:
    start_of_day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(
        db.scalar(
            select(func.count(ProcessingJob.id)).where(
                ProcessingJob.owner_id == user_id,
                ProcessingJob.job_type == "voice_change",
                ProcessingJob.created_at >= start_of_day,
            )
        )
        or 0
    )


def _get_voice_changer_provider_secrets(db: Session, user_id: str, provider_id: str) -> tuple[str | None, str | None, str | None]:
    """Return (api_key, base_url, model_id) from backend AIProvider config without exposing secrets."""
    key_map = {"local_rvc": "rvc", "elevenlabs_sts": "elevenlabs"}
    provider_key = key_map.get(provider_id)
    if not provider_key:
        return None, None, None
    row = db.scalar(
        select(AIProvider).where(
            AIProvider.owner_id == user_id,
            AIProvider.provider_key == provider_key,
            AIProvider.is_enabled.is_(True),
        )
    )
    if not row:
        return None, None, None
    api_key = decrypt_secret(row.encrypted_api_key) if row.encrypted_api_key else None
    return api_key, row.base_url, row.default_model


@router.get("/voice-changer/capabilities", response_model=VoiceChangerCapabilitiesResponse, tags=["voice-changer"])
def get_voice_changer_capabilities(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VoiceChangerCapabilitiesResponse:
    limit = VOICE_CHANGER_DAILY_LIMITS.get(current_user.plan_code, 15)
    used = _voice_changer_daily_used(db, current_user.id)

    caps: list[VoiceChangerProviderCapabilityResponse] = []
    for provider in voice_changer_registry.list_providers():
        api_key, base_url, _ = _get_voice_changer_provider_secrets(db, current_user.id, provider.provider_id)
        cap = provider.capability(has_api_key=bool(api_key), base_url=base_url)
        caps.append(
            VoiceChangerProviderCapabilityResponse(
                provider_id=cap.provider_id,
                display_name=cap.display_name,
                is_available=cap.is_available,
                unavailable_reason=cap.unavailable_reason,
                supported_languages=cap.supported_languages,
                supported_presets=cap.supported_presets,
                supports_speed=cap.supports_speed,
                supports_pitch=cap.supports_pitch,
                supports_emotion=cap.supports_emotion,
                requires_api_key=cap.requires_api_key,
                notes=cap.notes,
            )
        )

    return VoiceChangerCapabilitiesResponse(
        max_upload_bytes=VOICE_CHANGER_MAX_UPLOAD_BYTES,
        daily_limit_conversions=limit,
        daily_used_conversions=used,
        allowed_extensions=sorted(VOICE_CHANGER_ALLOWED_EXTS),
        presets=[
            VoicePresetResponse(id=p.id, label=p.label, description=p.description)
            for p in VOICE_PRESETS
        ],
        providers=caps,
    )


@router.post("/voice-changer/upload", response_model=VoiceChangerUploadResponse, status_code=status.HTTP_201_CREATED, tags=["voice-changer"])
async def upload_voice_changer_media(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VoiceChangerUploadResponse:
    original_name = Path(file.filename or "voice_input.mp3").name
    ext = Path(original_name).suffix.lower()
    if ext not in VOICE_CHANGER_ALLOWED_EXTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Only MP3, WAV, and MP4 files are supported.",
        )

    category = "video" if ext == ".mp4" else "audio"
    mime_map = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".mp4": "video/mp4"}
    asset_id = str(uuid.uuid4())
    storage_key = f"{current_user.id}/{category}/{asset_id}{ext}"
    dest = Path(settings.storage_dir).resolve() / storage_key
    dest.parent.mkdir(parents=True, exist_ok=True)

    size_bytes = 0
    with dest.open("wb") as fh:
        while chunk := await file.read(1024 * 1024):
            size_bytes += len(chunk)
            if size_bytes > VOICE_CHANGER_MAX_UPLOAD_BYTES:
                fh.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="File exceeds the 1 GB limit for Voice Changer.",
                )
            fh.write(chunk)

    if size_bytes == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    source_asset = MediaAsset(
        id=asset_id,
        owner_id=current_user.id,
        name=original_name,
        category=category,
        mime_type=mime_map[ext],
        size_bytes=size_bytes,
        storage_key=storage_key,
        duration_secs=probe_media_duration(dest),
    )
    db.add(source_asset)

    preview_asset = source_asset
    if ext == ".mp4":
        extracted_id = str(uuid.uuid4())
        extracted_key = f"{current_user.id}/audio/{extracted_id}.wav"
        extracted_dest = Path(settings.storage_dir).resolve() / extracted_key
        try:
            await extract_audio_for_voice_changer(dest, extracted_dest)
        except VoiceChangerError as exc:
            dest.unlink(missing_ok=True)
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

        preview_asset = MediaAsset(
            id=extracted_id,
            owner_id=current_user.id,
            name=f"{Path(original_name).stem}_extracted.wav",
            category="audio",
            mime_type="audio/wav",
            size_bytes=extracted_dest.stat().st_size,
            storage_key=extracted_key,
            duration_secs=probe_media_duration(extracted_dest),
        )
        db.add(preview_asset)

    db.commit()
    db.refresh(source_asset)
    db.refresh(preview_asset)
    return VoiceChangerUploadResponse(
        source_asset=MediaAssetResponse.model_validate(source_asset),
        preview_audio_asset=MediaAssetResponse.model_validate(preview_asset),
    )


@router.post("/voice-changer/detect-speakers", response_model=DetectSpeakersResponse, tags=["voice-changer"])
async def detect_voice_changer_speakers(
    payload: DetectSpeakersRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DetectSpeakersResponse:
    source_asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == payload.source_asset_id, MediaAsset.owner_id == current_user.id)
    )
    if not source_asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source media asset not found.")
    source_path = Path(settings.storage_dir).resolve() / source_asset.storage_key
    if not source_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source media file is missing from storage.")

    work_dir = Path(settings.storage_dir).resolve() / current_user.id / "_diarize"
    try:
        summaries, segments = await detect_speakers_in_media(source_path, work_dir)
    except VoiceChangerError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return DetectSpeakersResponse(
        speakers=[
            DetectedSpeakerSummaryResponse(
                speaker_id=s.speaker_id,
                speaker_label=s.speaker_label,
                suggested_gender=s.suggested_gender,
                suggested_preset=s.suggested_preset,
                avg_pitch_hz=s.avg_pitch_hz,
                segment_count=s.segment_count,
                total_duration_secs=s.total_duration_secs,
            )
            for s in summaries
        ],
        segments=[
            DetectedSpeakerSegmentResponse(
                id=seg.id,
                speaker_id=seg.speaker_id,
                speaker_label=seg.speaker_label,
                suggested_gender=seg.suggested_gender,
                suggested_preset=seg.suggested_preset,
                estimated_pitch_hz=seg.estimated_pitch_hz,
                start_secs=seg.start_secs,
                end_secs=seg.end_secs,
            )
            for seg in segments
        ],
    )


async def _run_voice_change_job(
    job_id: str,
    user_id: str,
    payload: VoiceChangerConvertRequest,
) -> None:
    db = SessionLocal()
    try:
        job = db.get(ProcessingJob, job_id)
        if not job:
            return
        source_asset = db.get(MediaAsset, payload.source_asset_id)
        if not source_asset or source_asset.owner_id != user_id:
            raise VoiceChangerError("Source media asset not found.", status_code=404)

        source_path = Path(settings.storage_dir).resolve() / source_asset.storage_key
        if not source_path.exists():
            raise VoiceChangerError("Source media file is missing from storage.", status_code=404)

        state = _voice_changer_job_states[job_id]

        async def _set_progress(pct: int, stage: str) -> None:
            state["progress"] = pct
            state["stage"] = stage
            j = db.get(ProcessingJob, job_id)
            if j:
                j.status = "RUNNING"
                j.progress = pct
                db.commit()
                await job_hub.broadcast_job(user_id, JobResponse.model_validate(j).model_dump(mode="json"))

        await _set_progress(10, "preparing_audio")

        input_audio_path = source_path
        orig_audio_asset_id = source_asset.id
        temp_wav: Path | None = None

        if source_asset.category == "video" or source_path.suffix.lower() == ".mp4":
            await _set_progress(20, "extracting_audio")
            extracted_id = str(uuid.uuid4())
            extracted_key = f"{user_id}/audio/{extracted_id}.wav"
            extracted_path = Path(settings.storage_dir).resolve() / extracted_key
            await extract_audio_for_voice_changer(source_path, extracted_path)
            orig_audio = MediaAsset(
                id=extracted_id,
                owner_id=user_id,
                name=f"{Path(source_asset.name).stem}_original.wav",
                category="audio",
                mime_type="audio/wav",
                size_bytes=extracted_path.stat().st_size,
                storage_key=extracted_key,
                duration_secs=probe_media_duration(extracted_path),
            )
            db.add(orig_audio)
            db.commit()
            orig_audio_asset_id = orig_audio.id
            input_audio_path = extracted_path

        state["original_audio_asset_id"] = orig_audio_asset_id

        await _set_progress(45, "converting_voice")
        provider = voice_changer_registry.get(payload.provider_id)
        api_key, base_url, model_id = _get_voice_changer_provider_secrets(db, user_id, payload.provider_id)

        audio_target_format = "wav" if payload.output_format == "mp4" else payload.output_format
        out_audio_id = str(uuid.uuid4())
        out_ext = f".{audio_target_format}"
        out_audio_key = f"{user_id}/audio/{out_audio_id}{out_ext}"
        out_audio_path = Path(settings.storage_dir).resolve() / out_audio_key

        if payload.speaker_segments:
            multi_work = Path(settings.storage_dir).resolve() / user_id / "_multi_vc" / job_id
            try:
                await convert_multi_speaker_segments(
                    provider=provider,
                    input_audio_path=input_audio_path,
                    output_audio_path=out_audio_path,
                    output_format=audio_target_format,
                    segments=[s.model_dump() for s in payload.speaker_segments],
                    language=payload.language,
                    speed=payload.speed,
                    pitch_semitones=payload.pitch_semitones,
                    emotion=payload.emotion,
                    api_key=api_key,
                    base_url=base_url,
                    model_id=model_id,
                    work_dir=multi_work,
                )
            finally:
                shutil.rmtree(multi_work, ignore_errors=True)
        else:
            await provider.convert(
                VoiceChangeRequest(
                    input_audio_path=input_audio_path,
                    output_audio_path=out_audio_path,
                    output_format=audio_target_format,
                    preset=payload.preset,
                    language=payload.language,
                    speed=payload.speed,
                    pitch_semitones=payload.pitch_semitones,
                    emotion=payload.emotion,
                    api_key=api_key,
                    base_url=base_url,
                    model_id=model_id,
                )
            )

        converted_audio = MediaAsset(
            id=out_audio_id,
            owner_id=user_id,
            name=f"{Path(source_asset.name).stem}_{payload.preset}{out_ext}",
            category="audio",
            mime_type="audio/mpeg" if audio_target_format == "mp3" else "audio/wav",
            size_bytes=out_audio_path.stat().st_size,
            storage_key=out_audio_key,
            duration_secs=probe_media_duration(out_audio_path),
        )
        db.add(converted_audio)
        db.commit()
        state["converted_audio_asset_id"] = converted_audio.id

        final_output_key = out_audio_key
        is_video_source = source_asset.category == "video" or source_path.suffix.lower() == ".mp4"
        if payload.output_format == "mp4" or (payload.replace_video_audio and is_video_source):
            await _set_progress(80, "rendering_mp4" if not is_video_source else "replacing_video_audio")
            out_video_id = str(uuid.uuid4())
            out_video_key = f"{user_id}/export/{out_video_id}.mp4"
            out_video_path = Path(settings.storage_dir).resolve() / out_video_key
            if is_video_source:
                await replace_video_audio_preserve_stream(source_path, out_audio_path, out_video_path)
            else:
                await render_audio_to_mp4(out_audio_path, out_video_path)
            out_video = MediaAsset(
                id=out_video_id,
                owner_id=user_id,
                name=f"{Path(source_asset.name).stem}_{payload.preset}.mp4",
                category="export",
                mime_type="video/mp4",
                size_bytes=out_video_path.stat().st_size,
                storage_key=out_video_key,
                duration_secs=probe_media_duration(out_video_path),
            )
            db.add(out_video)
            db.commit()
            state["output_video_asset_id"] = out_video.id
            final_output_key = out_video_key

        if temp_wav:
            temp_wav.unlink(missing_ok=True)

        job = db.get(ProcessingJob, job_id)
        if job:
            job.status = "COMPLETED"
            job.progress = 100
            job.output_path = final_output_key
            db.commit()
            state["status"] = "COMPLETED"
            state["progress"] = 100
            state["stage"] = "completed"
            await job_hub.broadcast_job(user_id, JobResponse.model_validate(job).model_dump(mode="json"))
    except VoiceChangerError as exc:
        job = db.get(ProcessingJob, job_id)
        if job:
            job.status = "FAILED"
            job.error_message = exc.message[:500]
            db.commit()
            state = _voice_changer_job_states.get(job_id)
            if state is not None:
                state["status"] = "FAILED"
                state["stage"] = "failed"
                state["error_message"] = exc.message
            await job_hub.broadcast_job(user_id, JobResponse.model_validate(job).model_dump(mode="json"))
    except Exception as exc:
        job = db.get(ProcessingJob, job_id)
        if job:
            job.status = "FAILED"
            job.error_message = str(exc)[:500]
            db.commit()
            state = _voice_changer_job_states.get(job_id)
            if state is not None:
                state["status"] = "FAILED"
                state["stage"] = "failed"
                state["error_message"] = str(exc)[:500]
            await job_hub.broadcast_job(user_id, JobResponse.model_validate(job).model_dump(mode="json"))
    finally:
        db.close()


@router.post("/voice-changer/convert", response_model=VoiceChangerJobStatusResponse, status_code=status.HTTP_202_ACCEPTED, tags=["voice-changer"])
async def start_voice_change(
    payload: VoiceChangerConvertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VoiceChangerJobStatusResponse:
    if not payload.authorization_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must confirm voice authorization and agree not to use voice conversion for deceptive impersonation.",
        )

    limit = VOICE_CHANGER_DAILY_LIMITS.get(current_user.plan_code, 15)
    used = _voice_changer_daily_used(db, current_user.id)
    if used >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily Voice Changer limit reached ({used}/{limit} conversions for your '{current_user.plan_code}' plan).",
        )

    source_asset = db.scalar(
        select(MediaAsset).where(MediaAsset.id == payload.source_asset_id, MediaAsset.owner_id == current_user.id)
    )
    if not source_asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source media asset not found.")
    if source_asset.size_bytes > VOICE_CHANGER_MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Source file exceeds the 1 GB Voice Changer limit.",
        )

    try:
        provider = voice_changer_registry.get(payload.provider_id)
    except VoiceChangerError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    api_key, base_url, _ = _get_voice_changer_provider_secrets(db, current_user.id, payload.provider_id)
    cap = provider.capability(has_api_key=bool(api_key), base_url=base_url)
    if not cap.is_available:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=cap.unavailable_reason or "Provider unavailable.")
    if payload.language not in cap.supported_languages:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Language '{payload.language}' is not supported by {cap.display_name}.",
        )
    if payload.preset not in cap.supported_presets:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Preset '{payload.preset}' is not supported by {cap.display_name}.",
        )

    job = ProcessingJob(
        owner_id=current_user.id,
        job_type="voice_change",
        status="PENDING",
        progress=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    _voice_changer_job_states[job.id] = {
        "job_id": job.id,
        "owner_id": current_user.id,
        "status": "PENDING",
        "progress": 0,
        "stage": "queued",
        "error_message": None,
        "original_audio_asset_id": None,
        "converted_audio_asset_id": None,
        "output_video_asset_id": None,
    }

    asyncio.create_task(_run_voice_change_job(job.id, current_user.id, payload))

    return VoiceChangerJobStatusResponse(
        job_id=job.id,
        status="PENDING",
        progress=0,
        stage="queued",
    )


@router.get("/voice-changer/jobs/{job_id}", response_model=VoiceChangerJobStatusResponse, tags=["voice-changer"])
def get_voice_changer_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VoiceChangerJobStatusResponse:
    job = db.get(ProcessingJob, job_id)
    if not job or job.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice changer job not found")

    state = _voice_changer_job_states.get(job_id, {})

    def _load_asset(aid: str | None) -> MediaAssetResponse | None:
        if not aid:
            return None
        row = db.get(MediaAsset, aid)
        if row and row.owner_id == current_user.id:
            return MediaAssetResponse.model_validate(row)
        return None

    return VoiceChangerJobStatusResponse(
        job_id=job.id,
        status=job.status,
        progress=job.progress,
        stage=state.get("stage", job.status.lower()),
        error_message=job.error_message or state.get("error_message"),
        original_audio_asset=_load_asset(state.get("original_audio_asset_id")),
        converted_audio_asset=_load_asset(state.get("converted_audio_asset_id")),
        output_video_asset=_load_asset(state.get("output_video_asset_id")),
    )
