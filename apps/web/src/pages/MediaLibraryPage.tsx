import { useEffect, useState, type ChangeEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AudioLines, Download, Eye, Trash2, Upload, X } from 'lucide-react';
import { formatBytes, formatRelativeTime } from '@digix/shared';
import type { MediaAsset, MediaCategory } from '@digix/types';
import { api } from '../lib/api';

const CATEGORIES: Array<{ value: '' | MediaCategory; label: string }> = [
  { value: '', label: 'All Categories' },
  { value: 'video', label: 'Videos' },
  { value: 'audio', label: 'Audio' },
  { value: 'voiceover', label: 'Voiceovers' },
  { value: 'image', label: 'Images' },
  { value: 'subtitle', label: 'Subtitles' },
  { value: 'export', label: 'Exports' },
];

export function MediaLibraryPage() {
  const queryClient = useQueryClient();
  const [categoryFilter, setCategoryFilter] = useState<'' | MediaCategory>('');
  const [uploadCategory, setUploadCategory] = useState<MediaCategory>('video');
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [previewAsset, setPreviewAsset] = useState<MediaAsset | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const { data: assets, isLoading } = useQuery({
    queryKey: ['media', categoryFilter],
    queryFn: () => api.listMedia(categoryFilter || undefined),
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => api.uploadMedia(file, uploadCategory),
    onSuccess: () => {
      setErrorMsg(null);
      setActionMsg('File uploaded successfully.');
      queryClient.invalidateQueries({ queryKey: ['media'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Upload failed'),
  });

  const extractMutation = useMutation({
    mutationFn: (assetId: string) => api.extractAudio(assetId, 'mp3'),
    onSuccess: (audio) => {
      setErrorMsg(null);
      setActionMsg(`Extracted audio: ${audio.name}`);
      queryClient.invalidateQueries({ queryKey: ['media'] });
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    },
    onError: (err) => setErrorMsg(err instanceof Error ? err.message : 'Audio extraction failed'),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteMedia(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['media'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
  });

  function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) uploadMutation.mutate(file);
    e.target.value = '';
  }

  async function handleDownload(id: string, name: string) {
    const url = await api.fetchMediaBlobUrl(id);
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handlePreview(asset: MediaAsset) {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    const url = await api.fetchMediaBlobUrl(asset.id);
    setPreviewUrl(url);
    setPreviewAsset(asset);
  }

  function closePreview() {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    setPreviewAsset(null);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Media Library</h1>
          <p className="text-sm text-[var(--dx-muted)]">
            Upload videos, extract audio with FFmpeg, preview assets, and manage exports.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={uploadCategory}
            onChange={(e) => setUploadCategory(e.target.value as MediaCategory)}
            className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-surface)] px-3 py-2 text-xs outline-none"
          >
            {CATEGORIES.filter((c) => c.value).map((c) => (
              <option key={c.value} value={c.value}>
                Upload as: {c.label}
              </option>
            ))}
          </select>
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-4 py-2 text-xs font-medium text-white transition">
            <Upload className="h-3.5 w-3.5" />
            {uploadMutation.isPending ? 'Uploading...' : 'Upload File'}
            <input type="file" className="hidden" onChange={handleFileChange} />
          </label>
        </div>
      </div>

      {actionMsg && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-400">
          {actionMsg}
        </div>
      )}
      {errorMsg && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2 text-xs text-red-400">
          {errorMsg}
        </div>
      )}

      {previewAsset && previewUrl && (
        <div className="rounded-xl border border-[var(--dx-border-strong)] bg-[var(--dx-surface)] p-4 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium">{previewAsset.name}</span>
            <button type="button" onClick={closePreview} className="rounded-md p-1 hover:bg-[var(--dx-surface-hover)]">
              <X className="h-4 w-4" />
            </button>
          </div>
          {previewAsset.mime_type.startsWith('video/') || previewAsset.category === 'video' || previewAsset.category === 'export' ? (
            <video controls src={previewUrl} className="max-h-80 w-full rounded-lg bg-black" />
          ) : previewAsset.mime_type.startsWith('audio/') || previewAsset.category === 'audio' || previewAsset.category === 'voiceover' ? (
            <audio controls src={previewUrl} className="w-full" />
          ) : previewAsset.mime_type.startsWith('image/') || previewAsset.category === 'image' ? (
            <img src={previewUrl} alt={previewAsset.name} className="max-h-80 rounded-lg object-contain" />
          ) : (
            <p className="text-xs text-[var(--dx-muted)]">Preview not available for this file type. Use Download instead.</p>
          )}
        </div>
      )}

      <div className="flex gap-2 overflow-x-auto pb-1">
        {CATEGORIES.map((c) => (
          <button
            key={c.label}
            type="button"
            onClick={() => setCategoryFilter(c.value)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              categoryFilter === c.value
                ? 'bg-[var(--dx-primary)] text-white'
                : 'border border-[var(--dx-border-strong)] text-[var(--dx-muted)] hover:text-[var(--dx-text)]'
            }`}
          >
            {c.label}
          </button>
        ))}
      </div>

      <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] overflow-hidden">
        {isLoading ? (
          <div className="p-6 text-sm text-[var(--dx-muted)]">Loading media...</div>
        ) : assets && assets.length > 0 ? (
          <div className="divide-y divide-[var(--dx-border)]">
            {assets.map((a) => (
              <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                <div className="min-w-0">
                  <div className="text-sm font-medium truncate">{a.name}</div>
                  <div className="text-xs text-[var(--dx-muted)]">
                    <span className="capitalize">{a.category}</span> · {formatBytes(a.size_bytes)}
                    {a.duration_secs !== null && ` · ${a.duration_secs}s`} · {formatRelativeTime(a.created_at)}
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  {(a.category === 'video' || a.category === 'export') && (
                    <button
                      type="button"
                      onClick={() => extractMutation.mutate(a.id)}
                      disabled={extractMutation.isPending}
                      title="Extract MP3 Audio"
                      className="inline-flex items-center gap-1 rounded-md border border-[var(--dx-border-strong)] px-2.5 py-1 text-xs hover:bg-[var(--dx-surface-hover)]"
                    >
                      <AudioLines className="h-3.5 w-3.5" />
                      Extract Audio
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handlePreview(a)}
                    title="Preview"
                    className="rounded-md p-1.5 text-[var(--dx-muted)] hover:bg-[var(--dx-surface-hover)] hover:text-[var(--dx-text)]"
                  >
                    <Eye className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDownload(a.id, a.name)}
                    title="Download"
                    className="rounded-md p-1.5 text-[var(--dx-muted)] hover:bg-[var(--dx-surface-hover)] hover:text-[var(--dx-text)]"
                  >
                    <Download className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteMutation.mutate(a.id)}
                    title="Delete"
                    className="rounded-md p-1.5 text-[var(--dx-muted)] hover:bg-red-500/10 hover:text-red-400"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="p-10 text-center text-sm text-[var(--dx-muted)]">
            No media assets yet. Upload a video, audio, image, or subtitle file — or generate a voiceover in AI Voice Studio.
          </div>
        )}
      </div>
    </div>
  );
}
