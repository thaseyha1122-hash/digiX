import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AudioLines } from 'lucide-react';
import { api } from '../lib/api';

export function AudioStudioPage() {
  const queryClient = useQueryClient();
  const [assetId, setAssetId] = useState('');
  const [operation, setOperation] = useState<'normalize' | 'trim' | 'convert' | 'karaoke_reduce'>('normalize');
  const [outputFormat, setOutputFormat] = useState<'mp3' | 'wav' | 'flac'>('mp3');
  const [trimStart, setTrimStart] = useState(0);
  const [trimDuration, setTrimDuration] = useState('');
  const [msg, setMsg] = useState<string | null>(null);

  const { data: media } = useQuery({
    queryKey: ['media'],
    queryFn: () => api.listMedia(),
  });
  const audios = media?.filter((m) => ['audio', 'voiceover', 'video', 'export'].includes(m.category)) ?? [];

  const processMutation = useMutation({
    mutationFn: () =>
      api.processAudio({
        asset_id: assetId,
        operation,
        output_format: outputFormat,
        trim_start: trimStart,
        trim_duration: trimDuration ? Number(trimDuration) : undefined,
      }),
    onSuccess: (res) => {
      setMsg(`Created "${res.name}" in Media Library.`);
      queryClient.invalidateQueries({ queryKey: ['media'] });
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!assetId) return;
    processMutation.mutate();
  }

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Audio Studio</h1>
        <p className="text-sm text-[var(--dx-muted)]">
          Normalize loudness, trim audio, convert between MP3/WAV/FLAC, or attenuate center vocals via FFmpeg.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4"
      >
        <div>
          <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Source Audio / Video</label>
          <select
            required
            value={assetId}
            onChange={(e) => setAssetId(e.target.value)}
            className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
          >
            <option value="">Select media asset...</option>
            {audios.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name} ({a.category})
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Operation</label>
            <select
              value={operation}
              onChange={(e) => setOperation(e.target.value as typeof operation)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            >
              <option value="normalize">Normalize Loudness (EBU R128)</option>
              <option value="trim">Trim Audio</option>
              <option value="convert">Convert Format</option>
              <option value="karaoke_reduce">Reduce Center Vocals (Instrumental)</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Output Format</label>
            <select
              value={outputFormat}
              onChange={(e) => setOutputFormat(e.target.value as typeof outputFormat)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            >
              <option value="mp3">MP3</option>
              <option value="wav">WAV (PCM 16-bit)</option>
              <option value="flac">FLAC (Lossless)</option>
            </select>
          </div>
        </div>

        {operation === 'trim' && (
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Start (sec)</label>
              <input
                type="number"
                min={0}
                step="0.1"
                value={trimStart}
                onChange={(e) => setTrimStart(Number(e.target.value))}
                className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Duration (sec)</label>
              <input
                type="number"
                min={0.5}
                step="0.1"
                value={trimDuration}
                onChange={(e) => setTrimDuration(e.target.value)}
                className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
              />
            </div>
          </div>
        )}

        {processMutation.isError && (
          <p className="text-xs text-red-400">
            {processMutation.error instanceof Error ? processMutation.error.message : 'Processing failed'}
          </p>
        )}
        {msg && <p className="text-xs text-emerald-400">{msg}</p>}

        <button
          type="submit"
          disabled={!assetId || processMutation.isPending}
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-50"
        >
          <AudioLines className="h-4 w-4" />
          {processMutation.isPending ? 'Processing...' : 'Process Audio'}
        </button>
      </form>
    </div>
  );
}
