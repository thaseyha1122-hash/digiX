import { useEffect, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Film } from 'lucide-react';
import { api } from '../lib/api';

export function VideoEditorPage() {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState('');
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [trimStart, setTrimStart] = useState(0);
  const [trimDuration, setTrimDuration] = useState('');
  const [aspectRatio, setAspectRatio] = useState<'original' | '16:9' | '9:16' | '1:1'>('original');
  const [speed, setSpeed] = useState(1.0);
  const [format, setFormat] = useState<'mp4' | 'mov'>('mp4');
  const [resultMsg, setResultMsg] = useState<string | null>(null);

  const { data: media } = useQuery({
    queryKey: ['media'],
    queryFn: () => api.listMedia(),
  });
  const videos = media?.filter((m) => m.category === 'video' || m.category === 'export') ?? [];

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  async function selectVideo(id: string) {
    setSelectedId(id);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    if (!id) {
      setPreviewUrl(null);
      return;
    }
    const url = await api.fetchMediaBlobUrl(id);
    setPreviewUrl(url);
  }

  const exportMutation = useMutation({
    mutationFn: () =>
      api.exportEditedVideo({
        asset_id: selectedId,
        trim_start: trimStart,
        trim_duration: trimDuration ? Number(trimDuration) : undefined,
        aspect_ratio: aspectRatio,
        speed,
        output_format: format,
      }),
    onSuccess: (asset) => {
      setResultMsg(`Exported "${asset.name}" to Media Library.`);
      queryClient.invalidateQueries({ queryKey: ['media'] });
    },
  });

  function handleExport(e: FormEvent) {
    e.preventDefault();
    if (!selectedId) return;
    exportMutation.mutate();
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Video Editor</h1>
        <p className="text-sm text-[var(--dx-muted)]">
          Trim, adjust playback speed, convert aspect ratio (16:9 / 9:16 / 1:1), and export via FFmpeg.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left: Media Library */}
        <div className="lg:col-span-3 rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 space-y-2">
          <div className="text-xs font-semibold text-[var(--dx-muted)] uppercase">Media Clips</div>
          {videos.length === 0 ? (
            <p className="text-xs text-[var(--dx-muted)]">Upload a video in Media Library first.</p>
          ) : (
            <div className="space-y-1.5">
              {videos.map((v) => (
                <button
                  key={v.id}
                  type="button"
                  onClick={() => selectVideo(v.id)}
                  className={`w-full text-left rounded-lg px-3 py-2 text-xs transition ${
                    selectedId === v.id
                      ? 'bg-[var(--dx-primary)] text-white'
                      : 'bg-[var(--dx-bg)] hover:bg-[var(--dx-surface-hover)]'
                  }`}
                >
                  <div className="truncate font-medium">{v.name}</div>
                  {v.duration_secs !== null && (
                    <div className="text-[10px] opacity-75">{v.duration_secs}s</div>
                  )}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Center: Preview */}
        <div className="lg:col-span-6 rounded-xl border border-[var(--dx-border)] bg-black/80 flex items-center justify-center min-h-72 p-4">
          {previewUrl ? (
            <video controls src={previewUrl} className="max-h-80 w-full rounded-lg" />
          ) : (
            <div className="text-center text-xs text-[var(--dx-muted)]">
              <Film className="h-8 w-8 mx-auto mb-2 opacity-40" />
              Select a video clip on the left to preview and edit.
            </div>
          )}
        </div>

        {/* Right: Properties Inspector */}
        <form
          onSubmit={handleExport}
          className="lg:col-span-3 rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 space-y-3"
        >
          <div className="text-xs font-semibold text-[var(--dx-muted)] uppercase">Export Properties</div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Trim Start (sec)</label>
            <input
              type="number"
              min={0}
              step="0.1"
              value={trimStart}
              onChange={(e) => setTrimStart(Number(e.target.value))}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Duration (sec, optional)</label>
            <input
              type="number"
              min={0.5}
              step="0.1"
              placeholder="Full length"
              value={trimDuration}
              onChange={(e) => setTrimDuration(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Aspect Ratio</label>
            <select
              value={aspectRatio}
              onChange={(e) => setAspectRatio(e.target.value as 'original' | '16:9' | '9:16' | '1:1')}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-1.5 text-xs"
            >
              <option value="original">Original</option>
              <option value="16:9">16:9 (1280x720)</option>
              <option value="9:16">9:16 (720x1280)</option>
              <option value="1:1">1:1 (720x720)</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Speed ({speed}x)</label>
            <input
              type="range"
              min={0.5}
              max={2.0}
              step={0.1}
              value={speed}
              onChange={(e) => setSpeed(Number(e.target.value))}
              className="w-full accent-[var(--dx-primary)]"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Format</label>
            <select
              value={format}
              onChange={(e) => setFormat(e.target.value as 'mp4' | 'mov')}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-1.5 text-xs"
            >
              <option value="mp4">MP4 (H.264)</option>
              <option value="mov">MOV</option>
            </select>
          </div>

          {exportMutation.isError && (
            <p className="text-xs text-red-400">
              {exportMutation.error instanceof Error ? exportMutation.error.message : 'Export failed'}
            </p>
          )}
          {resultMsg && <p className="text-xs text-emerald-400">{resultMsg}</p>}

          <button
            type="submit"
            disabled={!selectedId || exportMutation.isPending}
            className="w-full rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] py-2 text-xs font-medium text-white disabled:opacity-50"
          >
            {exportMutation.isPending ? 'Rendering...' : 'Export Video (FFmpeg)'}
          </button>
        </form>
      </div>
    </div>
  );
}
