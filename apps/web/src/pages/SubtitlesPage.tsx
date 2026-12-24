import { useState, type ChangeEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Captions, Download, Plus, Sparkles, Trash2, Upload } from 'lucide-react';
import { api } from '../lib/api';

interface SubtitleCue {
  id: number;
  start: string;
  end: string;
  text: string;
}

const KHMER_FONTS = ['Noto Sans Khmer', 'Kantumruy Pro', 'Battambang', 'Hanuman', 'Inter'];

function parseSrt(raw: string): SubtitleCue[] {
  const blocks = raw.trim().replace(/\r\n/g, '\n').split(/\n\n+/);
  const cues: SubtitleCue[] = [];
  blocks.forEach((b, idx) => {
    const lines = b.split('\n');
    const timeLineIdx = lines.findIndex((l) => l.includes('-->'));
    if (timeLineIdx === -1) return;
    const [start, end] = lines[timeLineIdx].split('-->').map((s) => s.trim().replace('.', ','));
    const text = lines.slice(timeLineIdx + 1).join('\n').trim();
    cues.push({ id: idx + 1, start, end, text });
  });
  return cues;
}

function toSrt(cues: SubtitleCue[]): string {
  return cues
    .map((c, i) => `${i + 1}\n${c.start} --> ${c.end}\n${c.text}`)
    .join('\n\n') + '\n';
}

function toVtt(cues: SubtitleCue[]): string {
  const body = cues
    .map((c) => `${c.start.replace(',', '.')} --> ${c.end.replace(',', '.')}\n${c.text}`)
    .join('\n\n');
  return `WEBVTT\n\n${body}\n`;
}

export function SubtitlesPage() {
  const queryClient = useQueryClient();
  const [cues, setCues] = useState<SubtitleCue[]>([
    { id: 1, start: '00:00:00,500', end: '00:00:03,500', text: 'សួស្តី! ស្វាគមន៍មកកាន់ DigiX AI Studio។' },
    { id: 2, start: '00:00:04,000', end: '00:00:07,500', text: 'Create. Translate. Automate.' },
  ]);
  const [fontFamily, setFontFamily] = useState('Noto Sans Khmer');
  const [fontSize, setFontSize] = useState(22);
  const [textColor, setTextColor] = useState('#FFFFFF');
  const [saveMsg, setSaveMsg] = useState<string | null>(null);

  const translateMutation = useMutation({
    mutationFn: () =>
      api.translateText({
        text: toSrt(cues),
        source_language: 'auto',
        target_language: 'km',
      }),
    onSuccess: (res) => {
      const parsed = parseSrt(res.translated_text);
      if (parsed.length > 0) setCues(parsed);
    },
  });

  const saveLibraryMutation = useMutation({
    mutationFn: () => {
      const file = new File([toSrt(cues)], 'subtitles.srt', { type: 'text/plain' });
      return api.uploadMedia(file, 'subtitle');
    },
    onSuccess: (asset) => {
      setSaveMsg(`Saved "${asset.name}" to Media Library (ready for Render Queue burn-in).`);
      queryClient.invalidateQueries({ queryKey: ['media'] });
    },
  });

  function handleImport(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    file.text().then((txt) => {
      const parsed = parseSrt(txt);
      if (parsed.length > 0) setCues(parsed);
    });
    e.target.value = '';
  }

  function downloadFile(content: string, filename: string) {
    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">AI Subtitle Studio</h1>
          <p className="text-sm text-[var(--dx-muted)]">
            Edit SRT/VTT subtitles, preview Khmer typography, AI-translate cues, and save to Media Library for FFmpeg burn-in.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--dx-border-strong)] px-3 py-2 text-xs font-medium hover:bg-[var(--dx-surface-hover)]">
            <Upload className="h-3.5 w-3.5" /> Import SRT/VTT
            <input type="file" accept=".srt,.vtt" className="hidden" onChange={handleImport} />
          </label>
          <button
            type="button"
            onClick={() => translateMutation.mutate()}
            disabled={translateMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--dx-border-strong)] px-3 py-2 text-xs font-medium hover:bg-[var(--dx-surface-hover)]"
          >
            <Sparkles className="h-3.5 w-3.5 text-[var(--dx-secondary)]" />
            {translateMutation.isPending ? 'Translating...' : 'AI Translate to Khmer'}
          </button>
          <button
            type="button"
            onClick={() => saveLibraryMutation.mutate()}
            disabled={saveLibraryMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-3.5 py-2 text-xs font-medium text-white"
          >
            <Captions className="h-3.5 w-3.5" />
            Save to Media Library
          </button>
        </div>
      </div>

      {saveMsg && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-400">
          {saveMsg}
        </div>
      )}

      {/* Style & Preview */}
      <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 space-y-3">
        <div className="flex flex-wrap items-center gap-4">
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Khmer / UI Font</label>
            <select
              value={fontFamily}
              onChange={(e) => setFontFamily(e.target.value)}
              className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-1.5 text-xs"
            >
              {KHMER_FONTS.map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Size ({fontSize}px)</label>
            <input
              type="range"
              min={14}
              max={36}
              value={fontSize}
              onChange={(e) => setFontSize(Number(e.target.value))}
              className="accent-[var(--dx-primary)]"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Color</label>
            <input
              type="color"
              value={textColor}
              onChange={(e) => setTextColor(e.target.value)}
              className="h-8 w-10 rounded border border-[var(--dx-border-strong)] bg-transparent"
            />
          </div>
          <div className="ml-auto flex gap-2">
            <button
              type="button"
              onClick={() => downloadFile(toSrt(cues), 'subtitles.srt')}
              className="inline-flex items-center gap-1 rounded-lg border border-[var(--dx-border-strong)] px-3 py-1.5 text-xs hover:bg-[var(--dx-surface-hover)]"
            >
              <Download className="h-3.5 w-3.5" /> .SRT
            </button>
            <button
              type="button"
              onClick={() => downloadFile(toVtt(cues), 'subtitles.vtt')}
              className="inline-flex items-center gap-1 rounded-lg border border-[var(--dx-border-strong)] px-3 py-1.5 text-xs hover:bg-[var(--dx-surface-hover)]"
            >
              <Download className="h-3.5 w-3.5" /> .VTT
            </button>
          </div>
        </div>
        <div className="rounded-lg bg-black/85 p-6 text-center">
          <span
            style={{
              fontFamily,
              fontSize: `${fontSize}px`,
              color: textColor,
              textShadow: '0 2px 6px rgba(0,0,0,0.9)',
            }}
          >
            {cues[0]?.text || 'Subtitle preview'}
          </span>
        </div>
      </div>

      {/* Cue Editor */}
      <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 space-y-3">
        {cues.map((cue, idx) => (
          <div key={cue.id} className="grid grid-cols-1 gap-2 md:grid-cols-12 items-center">
            <input
              type="text"
              value={cue.start}
              onChange={(e) => {
                const next = [...cues];
                next[idx] = { ...cue, start: e.target.value };
                setCues(next);
              }}
              className="md:col-span-2 rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-2.5 py-2 text-xs font-mono"
            />
            <input
              type="text"
              value={cue.end}
              onChange={(e) => {
                const next = [...cues];
                next[idx] = { ...cue, end: e.target.value };
                setCues(next);
              }}
              className="md:col-span-2 rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-2.5 py-2 text-xs font-mono"
            />
            <input
              type="text"
              value={cue.text}
              onChange={(e) => {
                const next = [...cues];
                next[idx] = { ...cue, text: e.target.value };
                setCues(next);
              }}
              className="md:col-span-7 rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            />
            <button
              type="button"
              onClick={() => setCues(cues.filter((_, i) => i !== idx))}
              className="md:col-span-1 justify-self-end rounded-md p-2 text-[var(--dx-muted)] hover:text-red-400"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
        ))}
        <button
          type="button"
          onClick={() =>
            setCues([
              ...cues,
              { id: Date.now(), start: '00:00:08,000', end: '00:00:11,000', text: '' },
            ])
          }
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--dx-border-strong)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--dx-surface-hover)]"
        >
          <Plus className="h-3.5 w-3.5" /> Add Cue
        </button>
      </div>
    </div>
  );
}
