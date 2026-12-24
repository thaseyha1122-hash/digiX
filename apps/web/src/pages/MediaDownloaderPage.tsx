import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  Film,
  Globe,
  Loader2,
  Music,
  Search,
  ShieldCheck,
} from 'lucide-react';
import type { InspectMediaUrlResponse, MediaDownloadJobStatus, MediaFormatOption } from '@digix/types';
import { api } from '../lib/api';
import { useAppStore } from '../stores/useAppStore';

const SUPPORTED_PLATFORMS = [
  { id: 'youtube', label: 'YouTube', hosts: ['youtube.com', 'youtu.be', 'youtube-nocookie.com'] },
  { id: 'tiktok', label: 'TikTok', hosts: ['tiktok.com'] },
  { id: 'facebook', label: 'Facebook', hosts: ['facebook.com', 'fb.watch', 'fb.com'] },
  { id: 'instagram', label: 'Instagram', hosts: ['instagram.com', 'instagr.am'] },
  { id: 'x', label: 'X (Twitter)', hosts: ['x.com', 'twitter.com', 't.co'] },
  { id: 'vimeo', label: 'Vimeo', hosts: ['vimeo.com'] },
] as const;

const DIRECT_EXTS = ['.mp4', '.mov', '.mkv', '.webm', '.mp3', '.wav', '.flac', '.m4a', '.png', '.jpg', '.jpeg', '.webp'];

function detectPlatformPreview(rawUrl: string): { id: string; label: string } | null {
  const trimmed = rawUrl.trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== 'https:') return { id: 'invalid', label: 'Requires HTTPS URL' };
    const host = parsed.hostname.toLowerCase();
    for (const p of SUPPORTED_PLATFORMS) {
      if (p.hosts.some((d) => host === d || host.endsWith(`.${d}`))) {
        return { id: p.id, label: p.label };
      }
    }
    const lowerPath = parsed.pathname.toLowerCase();
    if (DIRECT_EXTS.some((ext) => lowerPath.endsWith(ext))) {
      return { id: 'direct', label: 'Direct Media URL' };
    }
    return { id: 'unsupported', label: 'Unsupported Website' };
  } catch {
    return null;
  }
}

function formatDuration(secs: number | null): string {
  if (secs === null || !Number.isFinite(secs)) return 'Unknown';
  const total = Math.round(secs);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function formatBytes(bytes: number | null): string {
  if (!bytes || bytes <= 0) return '';
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function MediaDownloaderPage() {
  const queryClient = useQueryClient();
  const token = useAppStore((s) => s.token);

  const [url, setUrl] = useState('');
  const [mediaInfo, setMediaInfo] = useState<InspectMediaUrlResponse | null>(null);
  const [selectedFormatId, setSelectedFormatId] = useState<string>('');
  const [filename, setFilename] = useState('');
  const [activeJobId, setActiveJobId] = useState<string | null>(null);

  const detectedPreview = useMemo(() => detectPlatformPreview(url), [url]);

  const inspectMutation = useMutation({
    mutationFn: (targetUrl: string) => api.inspectMediaUrl(targetUrl.trim()),
    onSuccess: (info) => {
      setMediaInfo(info);
      setActiveJobId(null);
      if (info.formats.length > 0) {
        setSelectedFormatId(info.formats[0].format_id);
      } else {
        setSelectedFormatId('');
      }
    },
  });

  const downloadMutation = useMutation({
    mutationFn: () =>
      api.startMediaDownload({
        url: mediaInfo?.url ?? url.trim(),
        format_id: selectedFormatId,
        filename: filename.trim() || undefined,
      }),
    onSuccess: (job) => {
      setActiveJobId(job.job_id);
    },
  });

  const { data: jobStatus } = useQuery<MediaDownloadJobStatus>({
    queryKey: ['media-download-job', activeJobId],
    queryFn: () => api.getMediaDownloadJob(activeJobId!),
    enabled: Boolean(activeJobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === 'COMPLETED' || status === 'FAILED' || status === 'CANCELLED') {
        return false;
      }
      return 1000;
    },
  });

  useEffect(() => {
    if (!token || !activeJobId) return;
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${proto}//127.0.0.1:8000/api/v1/ws/jobs?token=${encodeURIComponent(token)}`;
    const ws = new WebSocket(wsUrl);
    ws.onmessage = () => {
      queryClient.invalidateQueries({ queryKey: ['media-download-job', activeJobId] });
      queryClient.invalidateQueries({ queryKey: ['media'] });
    };
    return () => ws.close();
  }, [token, activeJobId, queryClient]);

  useEffect(() => {
    if (jobStatus?.status === 'COMPLETED') {
      queryClient.invalidateQueries({ queryKey: ['media'] });
    }
  }, [jobStatus?.status, queryClient]);

  function handleInspect(e: FormEvent) {
    e.preventDefault();
    if (!url.trim()) return;
    setMediaInfo(null);
    setActiveJobId(null);
    downloadMutation.reset();
    inspectMutation.mutate(url);
  }

  function handleDownload() {
    if (!mediaInfo || !selectedFormatId) return;
    downloadMutation.mutate();
  }

  const isDownloading =
    downloadMutation.isPending ||
    (jobStatus !== undefined && (jobStatus.status === 'PENDING' || jobStatus.status === 'RUNNING'));

  const errorMessage =
    (inspectMutation.isError &&
      (inspectMutation.error instanceof Error ? inspectMutation.error.message : 'Failed to inspect URL')) ||
    (downloadMutation.isError &&
      (downloadMutation.error instanceof Error ? downloadMutation.error.message : 'Failed to start download')) ||
    (jobStatus?.status === 'FAILED' ? jobStatus.error_message || 'Download failed.' : null);

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Media Downloader</h1>
        <p className="text-sm text-[var(--dx-muted)]">
          Paste a URL from YouTube, TikTok, Facebook, Instagram, X, Vimeo, or a direct HTTPS media link. Platform detection is automatic.
        </p>
      </div>

      <div className="flex items-start gap-2.5 rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] px-4 py-3 text-xs text-[var(--dx-muted)]">
        <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-400 mt-0.5" />
        <span>
          Respects copyright, platform terms, and access restrictions. Private, DRM-protected, or login-gated content is blocked and browser cookies are never extracted.
        </span>
      </div>

      <form
        onSubmit={handleInspect}
        className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4"
      >
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label className="block text-[11px] font-medium text-[var(--dx-muted)]">Media URL</label>
            {detectedPreview && (
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                  detectedPreview.id === 'unsupported' || detectedPreview.id === 'invalid'
                    ? 'bg-amber-500/15 text-amber-300'
                    : 'bg-[var(--dx-primary)]/15 text-[var(--dx-primary)]'
                }`}
              >
                <Globe className="h-3 w-3" />
                {detectedPreview.label}
              </span>
            )}
          </div>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              type="url"
              required
              placeholder="https://www.youtube.com/watch?v=... or https://example.com/video.mp4"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              className="flex-1 rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            />
            <button
              type="submit"
              disabled={inspectMutation.isPending || !url.trim()}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {inspectMutation.isPending ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Analyzing...
                </>
              ) : (
                <>
                  <Search className="h-4 w-4" />
                  Analyze URL
                </>
              )}
            </button>
          </div>
        </div>

        {errorMessage && (
          <div className="flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2.5 text-xs text-red-300">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{errorMessage}</span>
          </div>
        )}
      </form>

      {mediaInfo && (
        <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-5">
          <div className="flex flex-col gap-4 sm:flex-row">
            <div className="h-32 w-full sm:w-52 shrink-0 overflow-hidden rounded-lg border border-[var(--dx-border)] bg-[var(--dx-bg)] flex items-center justify-center">
              {mediaInfo.thumbnail_url ? (
                <img
                  src={mediaInfo.thumbnail_url}
                  alt={mediaInfo.title}
                  className="h-full w-full object-cover"
                />
              ) : (
                <Film className="h-8 w-8 text-[var(--dx-muted)]" />
              )}
            </div>
            <div className="flex-1 min-w-0 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-[var(--dx-primary)]/15 px-2.5 py-0.5 text-[11px] font-medium text-[var(--dx-primary)]">
                  {mediaInfo.platform_label}
                </span>
                {mediaInfo.duration_secs !== null && (
                  <span className="inline-flex items-center gap-1 text-xs text-[var(--dx-muted)]">
                    <Clock className="h-3.5 w-3.5" />
                    {formatDuration(mediaInfo.duration_secs)}
                  </span>
                )}
              </div>
              <h2 className="text-base font-semibold leading-snug break-words">{mediaInfo.title}</h2>
              {mediaInfo.uploader && (
                <p className="text-xs text-[var(--dx-muted)]">Source: {mediaInfo.uploader}</p>
              )}
            </div>
          </div>

          <div className="space-y-2">
            <label className="block text-[11px] font-medium text-[var(--dx-muted)]">
              Select Format & Quality
            </label>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {mediaInfo.formats.map((fmt: MediaFormatOption) => {
                const selected = fmt.format_id === selectedFormatId;
                return (
                  <button
                    key={fmt.format_id}
                    type="button"
                    onClick={() => setSelectedFormatId(fmt.format_id)}
                    className={`flex items-center justify-between rounded-lg border px-3 py-2.5 text-left text-sm transition ${
                      selected
                        ? 'border-[var(--dx-primary)] bg-[var(--dx-primary)]/10 text-white'
                        : 'border-[var(--dx-border-strong)] bg-[var(--dx-bg)] hover:border-[var(--dx-primary)]/50'
                    }`}
                  >
                    <span className="inline-flex items-center gap-2 font-medium">
                      {fmt.media_type === 'audio' ? (
                        <Music className="h-4 w-4 text-emerald-400" />
                      ) : (
                        <Film className="h-4 w-4 text-[var(--dx-primary)]" />
                      )}
                      {fmt.label}
                    </span>
                    <span className="text-xs text-[var(--dx-muted)]">
                      {formatBytes(fmt.filesize_bytes) || fmt.container.toUpperCase()}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">
              Custom Filename (Optional)
            </label>
            <input
              type="text"
              placeholder="Leave blank to use extracted title"
              value={filename}
              onChange={(e) => setFilename(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            />
          </div>

          {jobStatus && (
            <div className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] p-4 space-y-2.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium capitalize">
                  {jobStatus.stage} ({jobStatus.status.toLowerCase()})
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
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--dx-muted)]">
                <span>
                  {jobStatus.downloaded_bytes ? formatBytes(jobStatus.downloaded_bytes) : '0 KB'}
                  {jobStatus.total_bytes ? ` / ${formatBytes(jobStatus.total_bytes)}` : ''}
                </span>
                <span>
                  {jobStatus.speed_bytes_per_sec
                    ? `${formatBytes(jobStatus.speed_bytes_per_sec)}/s`
                    : ''}
                  {jobStatus.eta_seconds !== null && jobStatus.eta_seconds !== undefined
                    ? ` · ETA ${jobStatus.eta_seconds}s`
                    : ''}
                </span>
              </div>
              {jobStatus.status === 'COMPLETED' && jobStatus.asset && (
                <div className="flex items-center gap-2 pt-1 text-xs text-emerald-400">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  <span>Saved "{jobStatus.asset.name}" to your Media Library.</span>
                </div>
              )}
            </div>
          )}

          <button
            type="button"
            onClick={handleDownload}
            disabled={isDownloading || !selectedFormatId}
            className="inline-flex items-center gap-2 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-50"
          >
            {isDownloading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Downloading...
              </>
            ) : (
              <>
                <Download className="h-4 w-4" />
                Download to Media Library
              </>
            )}
          </button>
        </div>
      )}
    </div>
  );
}
