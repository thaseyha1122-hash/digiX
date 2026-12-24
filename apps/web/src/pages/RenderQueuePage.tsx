import { useEffect, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Film, RotateCcw, XCircle } from 'lucide-react';
import { formatRelativeTime } from '@digix/shared';
import { api } from '../lib/api';
import { useAppStore } from '../stores/useAppStore';

const STATUS_FILTERS = ['', 'PENDING', 'RUNNING', 'WAITING_FOR_APPROVAL', 'COMPLETED', 'FAILED', 'CANCELLED'];

export function RenderQueuePage() {
  const queryClient = useQueryClient();
  const token = useAppStore((s) => s.token);
  const [statusFilter, setStatusFilter] = useState('');
  const [videoId, setVideoId] = useState('');
  const [audioId, setAudioId] = useState('');
  const [subtitleId, setSubtitleId] = useState('');
  const [keepOriginal, setKeepOriginal] = useState(false);

  const { data: jobs, isLoading } = useQuery({
    queryKey: ['jobs', statusFilter],
    queryFn: () => api.listJobs(statusFilter || undefined),
  });

  const { data: media } = useQuery({
    queryKey: ['media'],
    queryFn: () => api.listMedia(),
  });

  const videos = media?.filter((m) => m.category === 'video' || m.category === 'export') ?? [];
  const audios = media?.filter((m) => m.category === 'voiceover' || m.category === 'audio') ?? [];
  const subtitles = media?.filter((m) => m.category === 'subtitle') ?? [];

  useEffect(() => {
    if (!token) return;
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${proto}//127.0.0.1:8000/api/v1/ws/jobs?token=${encodeURIComponent(token)}`;
    const ws = new WebSocket(wsUrl);
    ws.onmessage = () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
      queryClient.invalidateQueries({ queryKey: ['media'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    };
    return () => ws.close();
  }, [token, queryClient]);

  const renderMutation = useMutation({
    mutationFn: () =>
      api.startRenderDub({
        video_asset_id: videoId,
        audio_asset_id: audioId || null,
        subtitle_asset_id: subtitleId || null,
        keep_original_audio: keepOriginal,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) => api.cancelJob(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['jobs'] }),
  });

  const retryMutation = useMutation({
    mutationFn: (id: string) => api.retryJob(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['jobs'] }),
  });

  function handleRenderSubmit(e: FormEvent) {
    e.preventDefault();
    if (!videoId) return;
    renderMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Render Queue</h1>
          <p className="text-sm text-[var(--dx-muted)]">
            Render dubbed videos with FFmpeg and monitor live job progress via WebSockets.
          </p>
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-surface)] px-3 py-2 text-sm outline-none focus:border-[var(--dx-primary)]"
        >
          <option value="">All Statuses</option>
          {STATUS_FILTERS.filter(Boolean).map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </div>

      {/* Render / Mux Dub Panel */}
      <form
        onSubmit={handleRenderSubmit}
        className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4"
      >
        <div className="flex items-center gap-2 text-sm font-semibold">
          <Film className="h-4 w-4 text-[var(--dx-secondary)]" />
          New FFmpeg Render / Dub Job
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Source Video</label>
            <select
              required
              value={videoId}
              onChange={(e) => setVideoId(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs outline-none"
            >
              <option value="">Select video from Media Library...</option>
              {videos.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Dub / Voiceover Audio (Optional)</label>
            <select
              value={audioId}
              onChange={(e) => setAudioId(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs outline-none"
            >
              <option value="">Keep existing audio</option>
              {audios.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Burn-in Subtitles (Optional)</label>
            <select
              value={subtitleId}
              onChange={(e) => setSubtitleId(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs outline-none"
            >
              <option value="">No burned-in subtitles</option>
              {subtitles.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="inline-flex items-center gap-2 text-xs text-[var(--dx-muted)]">
            <input
              type="checkbox"
              checked={keepOriginal}
              onChange={(e) => setKeepOriginal(e.target.checked)}
              className="accent-[var(--dx-primary)]"
            />
            Mix original background audio at 20% volume
          </label>
          <button
            type="submit"
            disabled={renderMutation.isPending || !videoId}
            className="rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-4 py-2 text-xs font-medium text-white transition disabled:opacity-50"
          >
            {renderMutation.isPending ? 'Queuing...' : 'Start Render Job'}
          </button>
        </div>
      </form>

      <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] overflow-hidden">
        {isLoading ? (
          <div className="p-6 text-sm text-[var(--dx-muted)]">Loading queue...</div>
        ) : jobs && jobs.length > 0 ? (
          <div className="divide-y divide-[var(--dx-border)]">
            {jobs.map((j) => (
              <div key={j.id} className="flex items-center justify-between gap-4 p-4">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium capitalize">{j.job_type}</span>
                    <span className="rounded-full border border-[var(--dx-border-strong)] px-2 py-0.5 text-[10px] font-medium">
                      {j.status}
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 w-full max-w-sm rounded-full bg-[var(--dx-bg)] overflow-hidden">
                    <div
                      className="h-full bg-[var(--dx-primary)] transition-all"
                      style={{ width: `${j.progress}%` }}
                    />
                  </div>
                  <div className="mt-1 text-xs text-[var(--dx-muted)]">
                    {j.progress}% · {formatRelativeTime(j.updated_at)}
                    {j.error_message && <span className="ml-2 text-red-400">{j.error_message}</span>}
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  {(j.status === 'PENDING' || j.status === 'RUNNING' || j.status === 'WAITING_FOR_APPROVAL') && (
                    <button
                      type="button"
                      onClick={() => cancelMutation.mutate(j.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[var(--dx-border-strong)] px-2.5 py-1.5 text-xs hover:bg-[var(--dx-surface-hover)]"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Cancel
                    </button>
                  )}
                  {(j.status === 'FAILED' || j.status === 'CANCELLED') && (
                    <button
                      type="button"
                      onClick={() => retryMutation.mutate(j.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[var(--dx-border-strong)] px-2.5 py-1.5 text-xs hover:bg-[var(--dx-surface-hover)]"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      Retry
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="p-10 text-center text-sm text-[var(--dx-muted)]">
            Queue is empty. Upload a video in Media Library and start a render job above.
          </div>
        )}
      </div>
    </div>
  );
}
