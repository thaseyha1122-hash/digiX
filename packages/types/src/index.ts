export type UserRole = 'user' | 'admin';
export type PlanCode = 'free' | 'pro' | 'business';

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  plan_code: PlanCode;
  is_active: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: 'bearer';
  user: UserProfile;
}

export type ProjectType =
  | 'translation'
  | 'generation'
  | 'voiceover'
  | 'subtitles'
  | 'editor';

export type ProjectStatus = 'draft' | 'processing' | 'completed' | 'failed';

export interface Project {
  id: string;
  owner_id: string;
  title: string;
  description: string | null;
  project_type: ProjectType;
  source_language: string;
  target_language: string;
  status: ProjectStatus;
  thumbnail_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreateProjectInput {
  title: string;
  description?: string;
  project_type: ProjectType;
  source_language?: string;
  target_language?: string;
}

export interface UpdateProjectInput {
  title?: string;
  description?: string;
  source_language?: string;
  target_language?: string;
  status?: ProjectStatus;
}

export type JobStatus =
  | 'PENDING'
  | 'RUNNING'
  | 'WAITING_FOR_APPROVAL'
  | 'COMPLETED'
  | 'FAILED'
  | 'CANCELLED';

export type JobType =
  | 'transcribe'
  | 'translate'
  | 'tts'
  | 'render'
  | 'separate'
  | 'generate'
  | 'download'
  | 'voice_change';

export interface ProcessingJob {
  id: string;
  owner_id: string;
  project_id: string | null;
  job_type: JobType;
  status: JobStatus;
  progress: number;
  output_path: string | null;
  error_message: string | null;
  ai_minutes_used: number;
  created_at: string;
  updated_at: string;
}

export interface DashboardSummary {
  total_projects: number;
  completed_renders: number;
  processing_jobs: number;
  failed_jobs: number;
  ai_minutes_used: number;
  storage_used_bytes: number;
  recent_projects: Project[];
  recent_jobs: ProcessingJob[];
}

export type ProviderKey =
  | 'openai'
  | 'gemini'
  | 'groq'
  | 'openrouter'
  | 'ollama'
  | 'comfyui'
  | 'edge_tts';

export interface AIProviderConfig {
  id: string;
  provider_key: ProviderKey;
  display_name: string;
  default_model: string | null;
  base_url: string | null;
  is_enabled: boolean;
  has_api_key: boolean;
  capabilities: string[];
  updated_at: string;
}

export interface UpdateAIProviderInput {
  default_model?: string | null;
  base_url?: string | null;
  is_enabled?: boolean;
  api_key?: string | null;
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  database: string;
}

export interface ProviderTestResponse {
  ok: boolean;
  provider_key: string;
  message: string;
}

export interface TranslateTextInput {
  text: string;
  source_language?: string;
  target_language?: string;
  provider_key?: string;
  glossary?: string;
  project_id?: string;
}

export interface TranslateTextResponse {
  translated_text: string;
  provider_key: string;
  model_used: string;
  job_id: string;
}

export interface VoiceOption {
  short_name: string;
  locale: string;
  gender: string;
  label: string;
}

export interface SynthesizeVoiceInput {
  text: string;
  voice: string;
  rate?: string;
  pitch?: string;
  project_id?: string;
}

export type MediaCategory =
  | 'video'
  | 'image'
  | 'audio'
  | 'voiceover'
  | 'subtitle'
  | 'generated'
  | 'export';

export interface MediaAsset {
  id: string;
  owner_id: string;
  project_id: string | null;
  name: string;
  category: MediaCategory;
  mime_type: string;
  size_bytes: number;
  storage_key: string;
  duration_secs: number | null;
  created_at: string;
}

export interface SynthesizeVoiceResponse {
  asset: MediaAsset;
  job_id: string;
  audio_url: string;
}

export interface SystemCapabilities {
  ffmpeg_available: boolean;
  ffprobe_available: boolean;
  edge_tts_available: boolean;
  ollama_reachable: boolean;
  free_stack_ready: boolean;
}

export interface RenderDubInput {
  video_asset_id: string;
  audio_asset_id?: string | null;
  subtitle_asset_id?: string | null;
  keep_original_audio?: boolean;
  original_volume?: number;
  project_id?: string | null;
}

export interface GlossaryTerm {
  id: string;
  source_term: string;
  target_term: string;
  notes: string | null;
  created_at: string;
}

export interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
}

export interface TranscribeAssetResponse {
  segments: TranscriptSegment[];
  provider_key: string;
  model_used: string;
  job_id: string;
}

export interface DubSegmentInput {
  start: number;
  end: number;
  text: string;
  voice: string;
  rate: string;
}

export interface DubSegmentsResponse {
  audio_asset: MediaAsset;
  subtitle_asset: MediaAsset;
  job_id: string;
}

export interface VoiceProfile {
  id: string;
  name: string;
  language: string;
  provider: string;
  sample_asset_id: string | null;
  consent_confirmed: boolean;
  consent_owner_name: string;
  consent_recorded_at: string;
}

export interface StoryboardScene {
  scene_number: number;
  visual_prompt: string;
  narration: string;
  duration_secs: number;
}

export interface StoryboardResponse {
  title: string;
  scenes: StoryboardScene[];
  provider_key: string;
  model_used: string;
}

export interface AgentRun {
  id: string;
  agent_type: string;
  title: string;
  status: JobStatus;
  input_payload: Record<string, unknown>;
  output_payload: Record<string, unknown> | null;
  logs: string[];
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface AutomationWorkflow {
  id: string;
  name: string;
  description: string | null;
  nodes: Array<Record<string, unknown>>;
  last_status: string;
  last_output: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface AdminOverview {
  total_users: number;
  total_projects: number;
  total_jobs: number;
  failed_jobs: number;
  total_media_bytes: number;
  users: UserProfile[];
}

export interface MediaFormatOption {
  format_id: string;
  label: string;
  container: string;
  media_type: 'video' | 'audio' | 'image';
  quality: string;
  height: number | null;
  filesize_bytes: number | null;
  has_audio: boolean;
  requires_ffmpeg: boolean;
}

export interface InspectMediaUrlResponse {
  url: string;
  platform: string;
  platform_label: string;
  title: string;
  thumbnail_url: string | null;
  duration_secs: number | null;
  uploader: string | null;
  formats: MediaFormatOption[];
}

export interface StartMediaDownloadInput {
  url: string;
  format_id: string;
  filename?: string;
}

export interface MediaDownloadJobStatus {
  job_id: string;
  status: JobStatus;
  progress: number;
  stage: string;
  platform: string;
  platform_label: string;
  title: string | null;
  downloaded_bytes: number | null;
  total_bytes: number | null;
  speed_bytes_per_sec: number | null;
  eta_seconds: number | null;
  error_message: string | null;
  asset: MediaAsset | null;
}

export type VoicePresetId = 'male' | 'female' | 'deep' | 'narrator';
export type VoiceEmotionId = 'neutral' | 'calm' | 'energetic' | 'dramatic';

export interface VoicePresetInfo {
  id: VoicePresetId;
  label: string;
  description: string;
}

export interface VoiceChangerProviderCapability {
  provider_id: string;
  display_name: string;
  is_available: boolean;
  unavailable_reason: string | null;
  supported_languages: string[];
  supported_presets: VoicePresetId[];
  supports_speed: boolean;
  supports_pitch: boolean;
  supports_emotion: boolean;
  requires_api_key: boolean;
  notes: string | null;
}

export interface VoiceChangerCapabilities {
  max_upload_bytes: number;
  daily_limit_conversions: number;
  daily_used_conversions: number;
  allowed_extensions: string[];
  presets: VoicePresetInfo[];
  providers: VoiceChangerProviderCapability[];
}

export interface VoiceChangerUploadResponse {
  source_asset: MediaAsset;
  preview_audio_asset: MediaAsset;
}

export type SpeakerPresetChoice = VoicePresetId | 'keep_original';

export interface DetectedSpeakerSummary {
  speaker_id: string;
  speaker_label: string;
  suggested_gender: string;
  suggested_preset: VoicePresetId;
  avg_pitch_hz: number | null;
  segment_count: number;
  total_duration_secs: number;
}

export interface DetectedSpeakerSegment {
  id: string;
  speaker_id: string;
  speaker_label: string;
  suggested_gender: string;
  suggested_preset: VoicePresetId;
  estimated_pitch_hz: number | null;
  start_secs: number;
  end_secs: number;
}

export interface DetectSpeakersResponse {
  speakers: DetectedSpeakerSummary[];
  segments: DetectedSpeakerSegment[];
}

export interface SpeakerVoiceSegmentInput {
  start_secs: number;
  end_secs: number;
  preset: SpeakerPresetChoice;
}

export interface VoiceChangerConvertInput {
  source_asset_id: string;
  provider_id: string;
  preset: VoicePresetId;
  language: 'en' | 'km';
  speed: number;
  pitch_semitones: number;
  emotion: VoiceEmotionId;
  output_format: 'mp3' | 'wav' | 'mp4';
  replace_video_audio: boolean;
  authorization_confirmed: boolean;
  speaker_segments?: SpeakerVoiceSegmentInput[];
}

export interface VoiceChangerJobStatus {
  job_id: string;
  status: JobStatus;
  progress: number;
  stage: string;
  error_message: string | null;
  original_audio_asset: MediaAsset | null;
  converted_audio_asset: MediaAsset | null;
  output_video_asset: MediaAsset | null;
}
