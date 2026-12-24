import type {
  AIProviderConfig,
  AdminOverview,
  AgentRun,
  AuthResponse,
  AutomationWorkflow,
  CreateProjectInput,
  DashboardSummary,
  DetectSpeakersResponse,
  DubSegmentInput,
  DubSegmentsResponse,
  GlossaryTerm,
  HealthResponse,
  InspectMediaUrlResponse,
  MediaAsset,
  MediaDownloadJobStatus,
  ProcessingJob,
  Project,
  ProviderTestResponse,
  RenderDubInput,
  StartMediaDownloadInput,
  StoryboardResponse,
  SynthesizeVoiceInput,
  SynthesizeVoiceResponse,
  SystemCapabilities,
  TranscribeAssetResponse,
  TranslateTextInput,
  TranslateTextResponse,
  UpdateAIProviderInput,
  UpdateProjectInput,
  UserProfile,
  VoiceChangerCapabilities,
  VoiceChangerConvertInput,
  VoiceChangerJobStatus,
  VoiceChangerUploadResponse,
  VoiceOption,
  VoiceProfile,
} from '@digix/types';

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export interface ApiClientOptions {
  baseUrl: string;
  getToken: () => string | null;
}

export class DigiXApiClient {
  constructor(private readonly options: ApiClientOptions) {}

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    if (!headers.has('Content-Type') && init.body) {
      headers.set('Content-Type', 'application/json');
    }
    const token = this.options.getToken();
    if (token) {
      headers.set('Authorization', `Bearer ${token}`);
    }

    const res = await fetch(`${this.options.baseUrl}${path}`, {
      ...init,
      headers,
    });

    if (!res.ok) {
      let detail = `Request failed (${res.status})`;
      try {
        const body = (await res.json()) as { detail?: string };
        if (body?.detail) detail = body.detail;
      } catch {
        // ignore JSON parse errors
      }
      throw new ApiError(res.status, detail);
    }

    if (res.status === 204) return undefined as T;
    return (await res.json()) as T;
  }

  health(): Promise<HealthResponse> {
    return this.request<HealthResponse>('/health');
  }

  register(input: { email: string; password: string; full_name: string }): Promise<AuthResponse> {
    return this.request<AuthResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  login(input: { email: string; password: string }): Promise<AuthResponse> {
    return this.request<AuthResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  me(): Promise<UserProfile> {
    return this.request<UserProfile>('/auth/me');
  }

  dashboardSummary(): Promise<DashboardSummary> {
    return this.request<DashboardSummary>('/dashboard/summary');
  }

  listProjects(): Promise<Project[]> {
    return this.request<Project[]>('/projects');
  }

  createProject(input: CreateProjectInput): Promise<Project> {
    return this.request<Project>('/projects', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  updateProject(id: string, input: UpdateProjectInput): Promise<Project> {
    return this.request<Project>(`/projects/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(input),
    });
  }

  deleteProject(id: string): Promise<void> {
    return this.request<void>(`/projects/${id}`, { method: 'DELETE' });
  }

  listJobs(status?: string): Promise<ProcessingJob[]> {
    const query = status ? `?status=${encodeURIComponent(status)}` : '';
    return this.request<ProcessingJob[]>(`/jobs${query}`);
  }

  cancelJob(id: string): Promise<ProcessingJob> {
    return this.request<ProcessingJob>(`/jobs/${id}/cancel`, { method: 'POST' });
  }

  retryJob(id: string): Promise<ProcessingJob> {
    return this.request<ProcessingJob>(`/jobs/${id}/retry`, { method: 'POST' });
  }

  listProviders(): Promise<AIProviderConfig[]> {
    return this.request<AIProviderConfig[]>('/providers');
  }

  updateProvider(providerKey: string, input: UpdateAIProviderInput): Promise<AIProviderConfig> {
    return this.request<AIProviderConfig>(`/providers/${providerKey}`, {
      method: 'PUT',
      body: JSON.stringify(input),
    });
  }

  testProvider(providerKey: string): Promise<ProviderTestResponse> {
    return this.request<ProviderTestResponse>(`/providers/${providerKey}/test`, {
      method: 'POST',
    });
  }

  translateText(input: TranslateTextInput): Promise<TranslateTextResponse> {
    return this.request<TranslateTextResponse>('/translate/text', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  listVoices(): Promise<VoiceOption[]> {
    return this.request<VoiceOption[]>('/voice/voices');
  }

  synthesizeVoice(input: SynthesizeVoiceInput): Promise<SynthesizeVoiceResponse> {
    return this.request<SynthesizeVoiceResponse>('/voice/synthesize', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  listMedia(category?: string): Promise<MediaAsset[]> {
    const query = category ? `?category=${encodeURIComponent(category)}` : '';
    return this.request<MediaAsset[]>(`/media${query}`);
  }

  async uploadMedia(file: File, category = 'video', projectId?: string): Promise<MediaAsset> {
    const form = new FormData();
    form.append('file', file);
    form.append('category', category);
    if (projectId) form.append('project_id', projectId);

    const headers = new Headers();
    const token = this.options.getToken();
    if (token) headers.set('Authorization', `Bearer ${token}`);

    const res = await fetch(`${this.options.baseUrl}/media/upload`, {
      method: 'POST',
      headers,
      body: form,
    });
    if (!res.ok) {
      let detail = `Upload failed (${res.status})`;
      try {
        const body = (await res.json()) as { detail?: string };
        if (body?.detail) detail = body.detail;
      } catch {
        // ignore
      }
      throw new ApiError(res.status, detail);
    }
    return (await res.json()) as MediaAsset;
  }

  async fetchMediaBlobUrl(assetId: string): Promise<string> {
    const headers = new Headers();
    const token = this.options.getToken();
    if (token) headers.set('Authorization', `Bearer ${token}`);
    const res = await fetch(`${this.options.baseUrl}/media/${assetId}/file`, { headers });
    if (!res.ok) throw new ApiError(res.status, `Failed to load media (${res.status})`);
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  }

  deleteMedia(assetId: string): Promise<void> {
    return this.request<void>(`/media/${assetId}`, { method: 'DELETE' });
  }

  systemCapabilities(): Promise<SystemCapabilities> {
    return this.request<SystemCapabilities>('/system/capabilities');
  }

  extractAudio(assetId: string, audioFormat: 'mp3' | 'wav' = 'mp3'): Promise<MediaAsset> {
    return this.request<MediaAsset>(`/media/${assetId}/extract-audio`, {
      method: 'POST',
      body: JSON.stringify({ audio_format: audioFormat }),
    });
  }

  startRenderDub(input: RenderDubInput): Promise<ProcessingJob> {
    return this.request<ProcessingJob>('/media/render-dub', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  listGlossary(): Promise<GlossaryTerm[]> {
    return this.request<GlossaryTerm[]>('/glossary');
  }

  createGlossaryTerm(input: { source_term: string; target_term: string; notes?: string }): Promise<GlossaryTerm> {
    return this.request<GlossaryTerm>('/glossary', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  deleteGlossaryTerm(termId: string): Promise<void> {
    return this.request<void>(`/glossary/${termId}`, { method: 'DELETE' });
  }

  transcribeAsset(input: {
    asset_id: string;
    source_language?: string;
    provider_key?: string;
  }): Promise<TranscribeAssetResponse> {
    return this.request<TranscribeAssetResponse>('/translate/transcribe', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  dubSegments(input: { segments: DubSegmentInput[]; project_id?: string | null }): Promise<DubSegmentsResponse> {
    return this.request<DubSegmentsResponse>('/translate/dub-segments', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  listVoiceProfiles(): Promise<VoiceProfile[]> {
    return this.request<VoiceProfile[]>('/voice/profiles');
  }

  createVoiceProfile(input: {
    name: string;
    language: string;
    consent_confirmed: boolean;
    consent_owner_name: string;
    sample_asset_id?: string | null;
  }): Promise<VoiceProfile> {
    return this.request<VoiceProfile>('/voice/profiles', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  deleteVoiceProfile(id: string): Promise<void> {
    return this.request<void>(`/voice/profiles/${id}`, { method: 'DELETE' });
  }

  generateStoryboard(input: {
    topic: string;
    target_language?: string;
    scene_count?: number;
    aspect_ratio?: '16:9' | '9:16' | '1:1';
    provider_key?: string;
  }): Promise<StoryboardResponse> {
    return this.request<StoryboardResponse>('/generate/storyboard', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  processAudio(input: {
    asset_id: string;
    operation: 'trim' | 'normalize' | 'convert' | 'karaoke_reduce';
    output_format: 'mp3' | 'wav' | 'flac';
    trim_start?: number;
    trim_duration?: number;
  }): Promise<MediaAsset> {
    return this.request<MediaAsset>('/audio/process', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  exportEditedVideo(input: {
    asset_id: string;
    trim_start?: number;
    trim_duration?: number;
    aspect_ratio?: 'original' | '16:9' | '9:16' | '1:1';
    speed?: number;
    output_format?: 'mp4' | 'mov';
  }): Promise<MediaAsset> {
    return this.request<MediaAsset>('/editor/export', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  importAuthorizedUrl(input: {
    url: string;
    category: 'video' | 'audio' | 'image' | 'subtitle';
    filename?: string;
  }): Promise<MediaAsset> {
    return this.request<MediaAsset>('/media/import-url', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  inspectMediaUrl(url: string): Promise<InspectMediaUrlResponse> {
    return this.request<InspectMediaUrlResponse>('/media/inspect-url', {
      method: 'POST',
      body: JSON.stringify({ url }),
    });
  }

  startMediaDownload(input: StartMediaDownloadInput): Promise<MediaDownloadJobStatus> {
    return this.request<MediaDownloadJobStatus>('/media/download-url', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  getMediaDownloadJob(jobId: string): Promise<MediaDownloadJobStatus> {
    return this.request<MediaDownloadJobStatus>(`/media/download-jobs/${jobId}`);
  }

  getVoiceChangerCapabilities(): Promise<VoiceChangerCapabilities> {
    return this.request<VoiceChangerCapabilities>('/voice-changer/capabilities');
  }

  async uploadVoiceChangerMedia(file: File): Promise<VoiceChangerUploadResponse> {
    const form = new FormData();
    form.append('file', file);

    const headers = new Headers();
    const token = this.options.getToken();
    if (token) headers.set('Authorization', `Bearer ${token}`);

    const res = await fetch(`${this.options.baseUrl}/voice-changer/upload`, {
      method: 'POST',
      headers,
      body: form,
    });
    if (!res.ok) {
      let detail = `Upload failed (${res.status})`;
      try {
        const body = (await res.json()) as { detail?: string };
        if (body?.detail) detail = body.detail;
      } catch {
        // ignore
      }
      throw new ApiError(res.status, detail);
    }
    return (await res.json()) as VoiceChangerUploadResponse;
  }

  startVoiceChange(input: VoiceChangerConvertInput): Promise<VoiceChangerJobStatus> {
    return this.request<VoiceChangerJobStatus>('/voice-changer/convert', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  getVoiceChangerJob(jobId: string): Promise<VoiceChangerJobStatus> {
    return this.request<VoiceChangerJobStatus>(`/voice-changer/jobs/${jobId}`);
  }

  detectVoiceChangerSpeakers(sourceAssetId: string): Promise<DetectSpeakersResponse> {
    return this.request<DetectSpeakersResponse>('/voice-changer/detect-speakers', {
      method: 'POST',
      body: JSON.stringify({ source_asset_id: sourceAssetId }),
    });
  }

  listAgentRuns(): Promise<AgentRun[]> {
    return this.request<AgentRun[]>('/agents/runs');
  }

  runAgent(
    agentType: string,
    input: { title: string; topic_or_prompt: string; target_language?: string; asset_id?: string },
  ): Promise<AgentRun> {
    return this.request<AgentRun>(`/agents/${agentType}/run`, {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  approveAgentRun(runId: string): Promise<AgentRun> {
    return this.request<AgentRun>(`/agents/runs/${runId}/approve`, { method: 'POST' });
  }

  cancelAgentRun(runId: string): Promise<AgentRun> {
    return this.request<AgentRun>(`/agents/runs/${runId}/cancel`, { method: 'POST' });
  }

  listWorkflows(): Promise<AutomationWorkflow[]> {
    return this.request<AutomationWorkflow[]>('/workflows');
  }

  createWorkflow(input: {
    name: string;
    description?: string;
    nodes: Array<Record<string, unknown>>;
  }): Promise<AutomationWorkflow> {
    return this.request<AutomationWorkflow>('/workflows', {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  executeWorkflow(id: string): Promise<AutomationWorkflow> {
    return this.request<AutomationWorkflow>(`/workflows/${id}/execute`, { method: 'POST' });
  }

  deleteWorkflow(id: string): Promise<void> {
    return this.request<void>(`/workflows/${id}`, { method: 'DELETE' });
  }

  adminOverview(): Promise<AdminOverview> {
    return this.request<AdminOverview>('/admin/overview');
  }
}
