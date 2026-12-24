import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  AudioWaveform,
  CheckCircle2,
  Download,
  Film,
  Loader2,
  ShieldCheck,
  Upload,
  Users,
  Volume2,
  Wand2,
} from 'lucide-react';
import type {
  DetectedSpeakerSegment,
  DetectedSpeakerSummary,
  MediaAsset,
  SpeakerPresetChoice,
  VoiceChangerJobStatus,
  VoiceEmotionId,
  VoicePresetId,
} from '@digix/types';
import { api } from '../lib/api';
import { useAppStore } from '../stores/useAppStore';

const EMOTIONS: Array<{ id: VoiceEmotionId; label: string }> = [
  { id: 'neutral', label: 'Neutral' },
  { id: 'calm', label: 'Calm' },
  { id: 'energetic', label: 'Energetic' },
  { id: 'dramatic', label: 'Dramatic' },
];

export function VoiceChangerPage() {
  const queryClient = useQueryClient();
  const token = useAppStore((s) => s.token);

  const [sourceAsset, setSourceAsset] = useState<MediaAsset | null>(null);
  const [beforeAudioAsset, setBeforeAudioAsset] = useState<MediaAsset | null>(null);
  const [beforeAudioUrl, setBeforeAudioUrl] = useState<string | null>(null);
  const [beforeVideoUrl, setBeforeVideoUrl] = useState<string | null>(null);
  const [afterAudioUrl, setAfterAudioUrl] = useState<string | null>(null);
  const [outputVideoUrl, setOutputVideoUrl] = useState<string | null>(null);

  const [providerId, setProviderId] = useState<string>('local_ffmpeg');
  const [preset, setPreset] = useState<VoicePresetId>('narrator');
  const [language, setLanguage] = useState<'en' | 'km'>('en');
  const [speed, setSpeed] = useState<number>(1.0);
  const [pitch, setPitch] = useState<number>(0);
  const [emotion, setEmotion] = useState<VoiceEmotionId>('neutral');
  const [outputFormat, setOutputFormat] = useState<'mp3' | 'wav' | 'mp4'>('mp3');
  const [replaceVideoAudio, setReplaceVideoAudio] = useState<boolean>(true);
  const [authorizationConfirmed, setAuthorizationConfirmed] = useState<boolean>(false);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [voiceMode, setVoiceMode] = useState<'single' | 'multi'>('single');
  const [detectedSpeakers, setDetectedSpeakers] = useState<DetectedSpeakerSummary[]>([]);
  const [speakerSegments, setSpeakerSegments] = useState<
    Array<DetectedSpeakerSegment & { assigned_preset: SpeakerPresetChoice }>
  >([]);
  const [speakerPresetOverrides, setSpeakerPresetOverrides] = useState<Record<string, SpeakerPresetChoice>>({});

  const { data: capabilities } = useQuery({
    queryKey: ['voice-changer-capabilities'],
    queryFn: () => api.getVoiceChangerCapabilities(),
  });

  const { data: libraryMedia } = useQuery({
    queryKey: ['media'],
    queryFn: () => api.listMedia(),
  });

  const compatibleLibraryAssets = useMemo(
    () =>
      (libraryMedia ?? []).filter((m) => {
        const lower = m.name.toLowerCase();
        return lower.endsWith('.mp3') || lower.endsWith('.wav') || lower.endsWith('.mp4');
      }),
    [libraryMedia],
  );

  const selectedProvider = useMemo(
    () => capabilities?.providers.find((p) => p.provider_id === providerId) ?? capabilities?.providers[0],
    [capabilities, providerId],
  );

  useEffect(() => {
    if (selectedProvider && !selectedProvider.supported_languages.includes(language)) {
      const fallback = selectedProvider.supported_languages[0];
      if (fallback === 'en' || fallback === 'km') {
        setLanguage(fallback);
      }
    }
  }, [selectedProvider, language]);

  useEffect(() => {
    return () => {
      if (beforeAudioUrl) URL.revokeObjectURL(beforeAudioUrl);
      if (beforeVideoUrl) URL.revokeObjectURL(beforeVideoUrl);
      if (afterAudioUrl) URL.revokeObjectURL(afterAudioUrl);
      if (outputVideoUrl) URL.revokeObjectURL(outputVideoUrl);
    };
  }, [beforeAudioUrl, beforeVideoUrl, afterAudioUrl, outputVideoUrl]);

  const uploadMutation = useMutation({
    mutationFn: (file: File) => api.uploadVoiceChangerMedia(file),
    onSuccess: async (res) => {
      setUploadError(null);
      setSourceAsset(res.source_asset);
      setBeforeAudioAsset(res.preview_audio_asset);
      setActiveJobId(null);
      setDetectedSpeakers([]);
      setSpeakerSegments([]);
      setSpeakerPresetOverrides({});
      if (afterAudioUrl) URL.revokeObjectURL(afterAudioUrl);
      if (outputVideoUrl) URL.revokeObjectURL(outputVideoUrl);
      setAfterAudioUrl(null);
      setOutputVideoUrl(null);

      if (beforeAudioUrl) URL.revokeObjectURL(beforeAudioUrl);
      if (beforeVideoUrl) URL.revokeObjectURL(beforeVideoUrl);
      const audioBlobUrl = await api.fetchMediaBlobUrl(res.preview_audio_asset.id);
      setBeforeAudioUrl(audioBlobUrl);
      if (res.source_asset.category === 'video') {
        const videoBlobUrl = await api.fetchMediaBlobUrl(res.source_asset.id);
        setBeforeVideoUrl(videoBlobUrl);
      } else {
        setBeforeVideoUrl(null);
      }
      queryClient.invalidateQueries({ queryKey: ['media'] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : 'Upload failed');
    },
  });

  const detectSpeakersMutation = useMutation({
    mutationFn: () => api.detectVoiceChangerSpeakers(sourceAsset!.id),
    onSuccess: (res) => {
      setDetectedSpeakers(res.speakers);
      const initialOverrides: Record<string, SpeakerPresetChoice> = {};
      for (const spk of res.speakers) {
        initialOverrides[spk.speaker_id] = spk.suggested_preset;
      }
      setSpeakerPresetOverrides(initialOverrides);
      setSpeakerSegments(
        res.segments.map((seg) => ({
          ...seg,
          assigned_preset: seg.suggested_preset,
        })),
      );
    },
  });

  const convertMutation = useMutation({
    mutationFn: () =>
      api.startVoiceChange({
        source_asset_id: sourceAsset!.id,
        provider_id: providerId,
        preset,
        language,
        speed,
        pitch_semitones: pitch,
        emotion,
        output_format: outputFormat,
        replace_video_audio: Boolean(sourceAsset?.category === 'video' && replaceVideoAudio),
        authorization_confirmed: authorizationConfirmed,
        speaker_segments:
          voiceMode === 'multi' && speakerSegments.length > 0
            ? speakerSegments.map((s) => ({
                start_secs: s.start_secs,
                end_secs: s.end_secs,
                preset: s.assigned_preset,
              }))
            : undefined,
      }),
    onSuccess: (job) => {
      setActiveJobId(job.job_id);
      if (afterAudioUrl) URL.revokeObjectURL(afterAudioUrl);
      if (outputVideoUrl) URL.revokeObjectURL(outputVideoUrl);
      setAfterAudioUrl(null);
      setOutputVideoUrl(null);
    },
  });

  const { data: jobStatus } = useQuery<VoiceChangerJobStatus>({
    queryKey: ['voice-changer-job', activeJobId],
    queryFn: () => api.getVoiceChangerJob(activeJobId!),
    enabled: Boolean(activeJobId),
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      if (s === 'COMPLETED' || s === 'FAILED' || s === 'CANCELLED') return false;
      return 1000;
    },
  });

  useEffect(() => {
    if (!token || !activeJobId) return;
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${proto}//127.0.0.1:8000/api/v1/ws/jobs?token=${encodeURIComponent(token)}`;
    const ws = new WebSocket(wsUrl);
    ws.onmessage = () => {
      queryClient.invalidateQueries({ queryKey: ['voice-changer-job', activeJobId] });
    };
    return () => ws.close();
  }, [token, activeJobId, queryClient]);

  useEffect(() => {
    if (jobStatus?.status !== 'COMPLETED') return;
    queryClient.invalidateQueries({ queryKey: ['media'] });
    queryClient.invalidateQueries({ queryKey: ['voice-changer-capabilities'] });

    let cancelled = false;
    (async () => {
      if (jobStatus.original_audio_asset && !beforeAudioUrl) {
        const u = await api.fetchMediaBlobUrl(jobStatus.original_audio_asset.id);
        if (!cancelled) setBeforeAudioUrl(u);
      }
      if (jobStatus.converted_audio_asset && !afterAudioUrl) {
        const u = await api.fetchMediaBlobUrl(jobStatus.converted_audio_asset.id);
        if (!cancelled) setAfterAudioUrl(u);
      }
      if (jobStatus.output_video_asset && !outputVideoUrl) {
        const u = await api.fetchMediaBlobUrl(jobStatus.output_video_asset.id);
        if (!cancelled) setOutputVideoUrl(u);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [jobStatus, beforeAudioUrl, afterAudioUrl, outputVideoUrl, queryClient]);

  async function handleSelectExistingAsset(assetId: string) {
    const chosen = compatibleLibraryAssets.find((a) => a.id === assetId);
    if (!chosen) return;
    setUploadError(null);
    setSourceAsset(chosen);
    setActiveJobId(null);
    setDetectedSpeakers([]);
    setSpeakerSegments([]);
    setSpeakerPresetOverrides({});
    if (afterAudioUrl) URL.revokeObjectURL(afterAudioUrl);
    if (outputVideoUrl) URL.revokeObjectURL(outputVideoUrl);
    setAfterAudioUrl(null);
    setOutputVideoUrl(null);
    if (beforeAudioUrl) URL.revokeObjectURL(beforeAudioUrl);
    if (beforeVideoUrl) URL.revokeObjectURL(beforeVideoUrl);
    if (chosen.category === 'audio' || chosen.category === 'voiceover') {
      setBeforeAudioAsset(chosen);
      setBeforeVideoUrl(null);
      const u = await api.fetchMediaBlobUrl(chosen.id);
      setBeforeAudioUrl(u);
    } else {
      setBeforeAudioAsset(null);
      setBeforeAudioUrl(null);
      const v = await api.fetchMediaBlobUrl(chosen.id);
      setBeforeVideoUrl(v);
    }
  }

  function handleFileChange(file: File | undefined) {
    if (!file) return;
    const maxBytes = capabilities?.max_upload_bytes ?? 1024 * 1024 * 1024;
    if (file.size > maxBytes) {
      setUploadError('File exceeds the 1 GB maximum upload limit.');
      return;
    }
    uploadMutation.mutate(file);
  }

  function triggerDownload(blobUrl: string, filename: string) {
    const a = document.createElement('a');
    a.href = blobUrl;
    a.download = filename;
    a.click();
  }

  const isProcessing =
    convertMutation.isPending ||
    (jobStatus !== undefined && (jobStatus.status === 'PENDING' || jobStatus.status === 'RUNNING'));

  const errorMessage =
    uploadError ||
    (convertMutation.isError &&
      (convertMutation.error instanceof Error ? convertMutation.error.message : 'Conversion failed')) ||
    (jobStatus?.status === 'FAILED' ? jobStatus.error_message || 'Voice conversion failed.' : null);

  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">AI Voice Changer</h1>
          <p className="text-sm text-[var(--dx-muted)]">
            Convert speech in MP3, WAV, or MP4 files using local presets, RVC, or configured speech-to-speech providers.
          </p>
        </div>
        {capabilities && (
          <div className="rounded-lg border border-[var(--dx-border)] bg-[var(--dx-surface)] px-3 py-1.5 text-xs text-[var(--dx-muted)]">
            Daily usage: <span className="font-semibold text-[var(--dx-text)]">{capabilities.daily_used_conversions}</span> /{' '}
            {capabilities.daily_limit_conversions}
          </div>
        )}
      </div>

      <div className="flex items-start gap-2.5 rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] px-4 py-3 text-xs text-[var(--dx-muted)]">
        <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-400 mt-0.5" />
        <span>
          Voice conversion requires your authorization over the source voice/content and must never be used for deceptive impersonation.
        </span>
      </div>

      {/* Step 1: Source Media */}
      <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4">
        <h2 className="text-sm font-semibold">1. Upload or Select Media (MP3, WAV, MP4 · Max 1 GB)</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <label className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-[var(--dx-border-strong)] bg-[var(--dx-bg)] p-5 text-center hover:border-[var(--dx-primary)]">
            {uploadMutation.isPending ? (
              <Loader2 className="h-6 w-6 animate-spin text-[var(--dx-primary)]" />
            ) : (
              <Upload className="h-6 w-6 text-[var(--dx-primary)]" />
            )}
            <span className="text-xs font-medium">
              {uploadMutation.isPending ? 'Uploading & extracting audio...' : 'Click to upload MP3, WAV, or MP4'}
            </span>
            <input
              type="file"
              accept=".mp3,.wav,.mp4,audio/mpeg,audio/wav,video/mp4"
              className="hidden"
              onChange={(e) => handleFileChange(e.target.files?.[0])}
            />
          </label>

          <div className="space-y-2">
            <label className="block text-[11px] text-[var(--dx-muted)]">Or choose from Media Library</label>
            <select
              value={sourceAsset?.id ?? ''}
              onChange={(e) => handleSelectExistingAsset(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            >
              <option value="">Select an existing MP3, WAV, or MP4...</option>
              {compatibleLibraryAssets.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({a.category})
                </option>
              ))}
            </select>
            {sourceAsset && (
              <p className="text-xs text-[var(--dx-muted)]">
                Selected: <span className="text-[var(--dx-text)] font-medium">{sourceAsset.name}</span>{' '}
                ({(sourceAsset.size_bytes / (1024 * 1024)).toFixed(2)} MB)
              </p>
            )}
          </div>
        </div>

        {beforeVideoUrl && (
          <div className="rounded-lg border border-[var(--dx-border)] bg-[var(--dx-bg)] p-3 space-y-1.5">
            <div className="flex items-center gap-2 text-xs font-medium text-[var(--dx-muted)]">
              <Film className="h-3.5 w-3.5" />
              Before Video Preview ({sourceAsset?.name})
            </div>
            <video controls src={beforeVideoUrl} className="w-full max-h-64 rounded-lg bg-black" />
          </div>
        )}

        {beforeAudioUrl && (
          <div className="rounded-lg border border-[var(--dx-border)] bg-[var(--dx-bg)] p-3 space-y-1.5">
            <div className="flex items-center gap-2 text-xs font-medium text-[var(--dx-muted)]">
              <Volume2 className="h-3.5 w-3.5" />
              Before Preview ({beforeAudioAsset?.name ?? 'Original Audio'})
            </div>
            <audio controls src={beforeAudioUrl} className="w-full h-9" />
          </div>
        )}
      </div>

      {/* Step 2: Provider, Preset & Controls */}
      <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-5">
        <h2 className="text-sm font-semibold">2. Voice Model & Conversion Controls</h2>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          {capabilities?.providers.map((p) => {
            const active = p.provider_id === providerId;
            return (
              <button
                key={p.provider_id}
                type="button"
                disabled={!p.is_available}
                onClick={() => setProviderId(p.provider_id)}
                className={`rounded-lg border p-3 text-left transition ${
                  active
                    ? 'border-[var(--dx-primary)] bg-[var(--dx-primary)]/10'
                    : 'border-[var(--dx-border-strong)] bg-[var(--dx-bg)]'
                } ${!p.is_available ? 'opacity-50 cursor-not-allowed' : 'hover:border-[var(--dx-primary)]/60'}`}
              >
                <div className="text-xs font-semibold">{p.display_name}</div>
                <div className="mt-1 text-[11px] text-[var(--dx-muted)]">
                  {p.is_available
                    ? `Languages: ${p.supported_languages.map((l) => l.toUpperCase()).join(', ')}`
                    : p.unavailable_reason}
                </div>
              </button>
            );
          })}
        </div>

        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="block text-[11px] text-[var(--dx-muted)]">Voice Mode</label>
            <div className="inline-flex rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setVoiceMode('single')}
                className={`rounded-md px-3 py-1 font-medium transition ${
                  voiceMode === 'single' ? 'bg-[var(--dx-primary)] text-white' : 'text-[var(--dx-muted)]'
                }`}
              >
                Single Voice (Whole Track)
              </button>
              <button
                type="button"
                onClick={() => setVoiceMode('multi')}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1 font-medium transition ${
                  voiceMode === 'multi' ? 'bg-[var(--dx-primary)] text-white' : 'text-[var(--dx-muted)]'
                }`}
              >
                <Users className="h-3.5 w-3.5" />
                Multi-Speaker (Per Speaker)
              </button>
            </div>
          </div>

          {voiceMode === 'single' ? (
            <div className="space-y-2">
              <label className="block text-[11px] text-[var(--dx-muted)]">Voice Preset</label>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {capabilities?.presets.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => setPreset(p.id)}
                    className={`rounded-lg border p-3 text-left transition ${
                      preset === p.id
                        ? 'border-[var(--dx-primary)] bg-[var(--dx-primary)]/10'
                        : 'border-[var(--dx-border-strong)] bg-[var(--dx-bg)] hover:border-[var(--dx-primary)]/50'
                    }`}
                  >
                    <div className="text-xs font-semibold">{p.label}</div>
                    <div className="mt-0.5 text-[11px] text-[var(--dx-muted)] line-clamp-2">{p.description}</div>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] p-4 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-semibold">Speaker Detection & Per-Speaker Voices</div>
                  <div className="text-[11px] text-[var(--dx-muted)]">
                    Detects speech segments by pause and pitch range so you can assign Male, Female, Deep, Narrator, or Keep Original per speaker.
                  </div>
                </div>
                <button
                  type="button"
                  disabled={!sourceAsset || detectSpeakersMutation.isPending}
                  onClick={() => detectSpeakersMutation.mutate()}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                >
                  {detectSpeakersMutation.isPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Users className="h-3.5 w-3.5" />
                  )}
                  {detectSpeakersMutation.isPending ? 'Detecting...' : 'Detect Speakers'}
                </button>
              </div>

              {detectSpeakersMutation.isError && (
                <div className="text-xs text-red-400">
                  {detectSpeakersMutation.error instanceof Error
                    ? detectSpeakersMutation.error.message
                    : 'Speaker detection failed'}
                </div>
              )}

              {detectedSpeakers.length > 0 && (
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {detectedSpeakers.map((spk) => (
                    <div
                      key={spk.speaker_id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-[var(--dx-border)] bg-[var(--dx-surface)] px-3 py-2"
                    >
                      <div className="min-w-0">
                        <div className="text-xs font-semibold truncate">{spk.speaker_label}</div>
                        <div className="text-[11px] text-[var(--dx-muted)]">
                          {spk.segment_count} segments · {spk.total_duration_secs}s
                          {spk.avg_pitch_hz ? ` · ~${spk.avg_pitch_hz} Hz` : ''}
                        </div>
                      </div>
                      <select
                        value={speakerPresetOverrides[spk.speaker_id] ?? spk.suggested_preset}
                        onChange={(e) => {
                          const choice = e.target.value as SpeakerPresetChoice;
                          setSpeakerPresetOverrides((prev) => ({ ...prev, [spk.speaker_id]: choice }));
                          setSpeakerSegments((prev) =>
                            prev.map((seg) =>
                              seg.speaker_id === spk.speaker_id ? { ...seg, assigned_preset: choice } : seg,
                            ),
                          );
                        }}
                        className="rounded-md border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-2 py-1 text-xs"
                      >
                        <option value="male">Male</option>
                        <option value="female">Female</option>
                        <option value="deep">Deep</option>
                        <option value="narrator">Narrator</option>
                        <option value="keep_original">Keep Original</option>
                      </select>
                    </div>
                  ))}
                </div>
              )}

              {speakerSegments.length > 0 && (
                <div className="max-h-48 overflow-y-auto space-y-1.5 pr-1">
                  {speakerSegments.map((seg, idx) => (
                    <div
                      key={seg.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[var(--dx-border)] bg-[var(--dx-surface)] px-3 py-1.5 text-xs"
                    >
                      <span className="font-mono text-[11px] text-[var(--dx-muted)]">
                        #{idx + 1} · {seg.start_secs.toFixed(2)}s – {seg.end_secs.toFixed(2)}s
                      </span>
                      <span className="text-[11px]">
                        {seg.speaker_label}
                        {seg.estimated_pitch_hz ? ` (${seg.estimated_pitch_hz} Hz)` : ''}
                      </span>
                      <select
                        value={seg.assigned_preset}
                        onChange={(e) => {
                          const choice = e.target.value as SpeakerPresetChoice;
                          setSpeakerSegments((prev) =>
                            prev.map((item) => (item.id === seg.id ? { ...item, assigned_preset: choice } : item)),
                          );
                        }}
                        className="rounded border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-2 py-0.5 text-[11px]"
                      >
                        <option value="male">Male</option>
                        <option value="female">Female</option>
                        <option value="deep">Deep</option>
                        <option value="narrator">Narrator</option>
                        <option value="keep_original">Keep Original</option>
                      </select>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Language</label>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value as 'en' | 'km')}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            >
              <option value="en" disabled={!selectedProvider?.supported_languages.includes('en')}>
                English {selectedProvider?.supported_languages.includes('en') ? '' : '(Unsupported)'}
              </option>
              <option value="km" disabled={!selectedProvider?.supported_languages.includes('km')}>
                Khmer {selectedProvider?.supported_languages.includes('km') ? '' : '(Unsupported)'}
              </option>
            </select>
          </div>

          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">
              Speed ({speed.toFixed(2)}x) {!selectedProvider?.supports_speed && '· N/A'}
            </label>
            <input
              type="range"
              min="0.75"
              max="1.5"
              step="0.05"
              disabled={!selectedProvider?.supports_speed}
              value={speed}
              onChange={(e) => setSpeed(Number(e.target.value))}
              className="w-full accent-[var(--dx-primary)] disabled:opacity-40"
            />
          </div>

          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">
              Pitch ({pitch > 0 ? `+${pitch}` : pitch} st) {!selectedProvider?.supports_pitch && '· N/A'}
            </label>
            <input
              type="range"
              min="-12"
              max="12"
              step="1"
              disabled={!selectedProvider?.supports_pitch}
              value={pitch}
              onChange={(e) => setPitch(Number(e.target.value))}
              className="w-full accent-[var(--dx-primary)] disabled:opacity-40"
            />
          </div>

          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">
              Emotion {!selectedProvider?.supports_emotion && '· N/A'}
            </label>
            <select
              value={emotion}
              disabled={!selectedProvider?.supports_emotion}
              onChange={(e) => setEmotion(e.target.value as VoiceEmotionId)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm disabled:opacity-40"
            >
              {EMOTIONS.map((em) => (
                <option key={em.id} value={em.id}>
                  {em.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Output Format</label>
            <div className="flex gap-2">
              {(['mp3', 'wav', 'mp4'] as const).map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  onClick={() => setOutputFormat(fmt)}
                  className={`flex-1 rounded-lg border px-3 py-2 text-xs font-medium uppercase ${
                    outputFormat === fmt
                      ? 'border-[var(--dx-primary)] bg-[var(--dx-primary)]/10'
                      : 'border-[var(--dx-border-strong)] bg-[var(--dx-bg)]'
                  }`}
                >
                  {fmt}
                </button>
              ))}
            </div>
          </div>

          {sourceAsset?.category === 'video' && outputFormat !== 'mp4' && (
            <label className="flex items-center gap-2.5 rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs cursor-pointer">
              <input
                type="checkbox"
                checked={replaceVideoAudio}
                onChange={(e) => setReplaceVideoAudio(e.target.checked)}
                className="accent-[var(--dx-primary)]"
              />
              <span>Also export MP4 with replaced voice (preserves resolution, FPS, and duration)</span>
            </label>
          )}
        </div>

        <label className="flex items-start gap-2.5 text-xs text-[var(--dx-muted)] cursor-pointer">
          <input
            type="checkbox"
            checked={authorizationConfirmed}
            onChange={(e) => setAuthorizationConfirmed(e.target.checked)}
            className="mt-0.5 accent-[var(--dx-primary)]"
          />
          <span>
            I confirm I have authorization to process this voice/media and will not use it for deceptive impersonation.
          </span>
        </label>

        {errorMessage && (
          <div className="flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2.5 text-xs text-red-300">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{errorMessage}</span>
          </div>
        )}

        <button
          type="button"
          onClick={() => convertMutation.mutate()}
          disabled={
            !sourceAsset ||
            !authorizationConfirmed ||
            isProcessing ||
            !selectedProvider?.is_available ||
            (voiceMode === 'multi' && speakerSegments.length === 0)
          }
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-50"
        >
          {isProcessing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wand2 className="h-4 w-4" />}
          {isProcessing ? 'Converting Voice...' : 'Convert Voice'}
        </button>
      </div>

      {/* Step 3: Progress & Before/After Results */}
      {jobStatus && (
        <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium capitalize">
              Stage: {jobStatus.stage.replace(/_/g, ' ')} ({jobStatus.status.toLowerCase()})
            </span>
            <span className="font-mono">{jobStatus.progress}%</span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-white/10">
            <div
              className={`h-full transition-all duration-300 ${
                jobStatus.status === 'FAILED'
                  ? 'bg-red-500'
                  : jobStatus.status === 'COMPLETED'
                    ? 'bg-emerald-500'
                    : 'bg-[var(--dx-primary)]'
              }`}
              style={{ width: `${Math.max(2, jobStatus.progress)}%` }}
            />
          </div>

          {jobStatus.status === 'COMPLETED' && (
            <div className="space-y-4 pt-2">
              <div className="flex items-center gap-2 text-xs text-emerald-400">
                <CheckCircle2 className="h-4 w-4" />
                <span>Voice conversion complete! Compare before & after below.</span>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {beforeVideoUrl && (
          <div className="rounded-lg border border-[var(--dx-border)] bg-[var(--dx-bg)] p-3 space-y-1.5">
            <div className="flex items-center gap-2 text-xs font-medium text-[var(--dx-muted)]">
              <Film className="h-3.5 w-3.5" />
              Before Video Preview ({sourceAsset?.name})
            </div>
            <video controls src={beforeVideoUrl} className="w-full max-h-64 rounded-lg bg-black" />
          </div>
        )}

        {beforeAudioUrl && (
                  <div className="rounded-lg border border-[var(--dx-border)] bg-[var(--dx-bg)] p-3 space-y-2">
                    <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--dx-muted)]">
                      <AudioWaveform className="h-3.5 w-3.5" />
                      Before (Original)
                    </div>
                    <audio controls src={beforeAudioUrl} className="w-full h-9" />
                  </div>
                )}

                {afterAudioUrl && jobStatus.converted_audio_asset && (
                  <div className="rounded-lg border border-[var(--dx-primary)]/40 bg-[var(--dx-bg)] p-3 space-y-2">
                    <div className="flex items-center justify-between text-xs font-medium">
                      <span className="inline-flex items-center gap-1.5 text-[var(--dx-primary)]">
                        <AudioWaveform className="h-3.5 w-3.5" />
                        After ({preset})
                      </span>
                      <button
                        type="button"
                        onClick={() => triggerDownload(afterAudioUrl, jobStatus.converted_audio_asset!.name)}
                        className="inline-flex items-center gap-1 text-[var(--dx-text)] hover:underline"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Download {outputFormat === 'mp4' ? 'WAV' : outputFormat.toUpperCase()}
                      </button>
                    </div>
                    <audio controls src={afterAudioUrl} className="w-full h-9" />
                  </div>
                )}
              </div>

              {outputVideoUrl && jobStatus.output_video_asset && (
                <div className="rounded-lg border border-[var(--dx-border)] bg-[var(--dx-bg)] p-4 space-y-2">
                  <div className="flex items-center justify-between text-xs font-medium">
                    <span className="inline-flex items-center gap-1.5">
                      <Film className="h-4 w-4 text-[var(--dx-primary)]" />
                      Video with Replaced Voice ({jobStatus.output_video_asset.name})
                    </span>
                    <button
                      type="button"
                      onClick={() => triggerDownload(outputVideoUrl, jobStatus.output_video_asset!.name)}
                      className="inline-flex items-center gap-1 text-[var(--dx-primary)] hover:underline"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download MP4
                    </button>
                  </div>
                  <video controls src={outputVideoUrl} className="w-full max-h-72 rounded-lg bg-black" />
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
