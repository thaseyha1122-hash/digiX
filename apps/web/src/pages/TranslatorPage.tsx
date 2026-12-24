import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BookOpen,
  Download,
  Film,
  Languages,
  Mic,
  Plus,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { SUPPORTED_LANGUAGES } from '@digix/shared';
import { api } from '../lib/api';

interface EditorSegment {
  id: number;
  start: number;
  end: number;
  original: string;
  translated: string;
  voice: string;
  rate: string;
}

export function TranslatorPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<'pipeline' | 'text' | 'glossary'>('pipeline');

  // Shared language & provider state
  const [sourceLang, setSourceLang] = useState('auto');
  const [targetLang, setTargetLang] = useState('km');
  const [providerKey, setProviderKey] = useState('');

  // Pipeline state
  const [selectedAssetId, setSelectedAssetId] = useState('');
  const [segments, setSegments] = useState<EditorSegment[]>([]);
  const [pipelineMsg, setPipelineMsg] = useState<string | null>(null);
  const [pipelineErr, setPipelineErr] = useState<string | null>(null);
  const [dubAudioId, setDubAudioId] = useState<string | null>(null);
  const [dubSrtId, setDubSrtId] = useState<string | null>(null);

  // Quick Text state
  const [inputText, setInputText] = useState(
    '1\n00:00:01,000 --> 00:00:04,500\nWelcome to DigiX AI Studio. Let us translate your video into natural Khmer.',
  );
  const [outputText, setOutputText] = useState('');
  const [meta, setMeta] = useState<string | null>(null);

  // Glossary state
  const [srcTerm, setSrcTerm] = useState('');
  const [tgtTerm, setTgtTerm] = useState('');
  const [termNotes, setTermNotes] = useState('');

  const { data: providers } = useQuery({
    queryKey: ['providers'],
    queryFn: () => api.listProviders(),
  });
  const { data: media } = useQuery({
    queryKey: ['media'],
    queryFn: () => api.listMedia(),
  });
  const { data: voices } = useQuery({
    queryKey: ['voices'],
    queryFn: () => api.listVoices(),
  });
  const { data: glossary } = useQuery({
    queryKey: ['glossary'],
    queryFn: () => api.listGlossary(),
  });

  const mediaAssets = media?.filter((m) => ['video', 'audio', 'export'].includes(m.category)) ?? [];
  const llmProviders =
    providers?.filter(
      (p) =>
        ['gemini', 'groq', 'openai', 'openrouter', 'ollama'].includes(p.provider_key) &&
        (p.has_api_key || p.provider_key === 'ollama'),
    ) ?? [];

  const glossaryText = (glossary ?? [])
    .map((g) => `${g.source_term} = ${g.target_term}`)
    .join('\n');

  const transcribeMutation = useMutation({
    mutationFn: () =>
      api.transcribeAsset({
        asset_id: selectedAssetId,
        source_language: sourceLang,
        provider_key: providerKey || undefined,
      }),
    onSuccess: (res) => {
      setPipelineErr(null);
      setPipelineMsg(`Transcribed ${res.segments.length} segments using ${res.provider_key} (${res.model_used}).`);
      setSegments(
        res.segments.map((s, idx) => ({
          id: idx + 1,
          start: s.start,
          end: s.end,
          original: s.text,
          translated: '',
          voice: targetLang === 'km' ? 'km-KH-SreymomNeural' : 'en-US-JennyNeural',
          rate: '+0%',
        })),
      );
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    },
    onError: (err) => setPipelineErr(err instanceof Error ? err.message : 'Transcription failed'),
  });

  const translateSegmentsMutation = useMutation({
    mutationFn: async () => {
      const payload = segments
        .map((s) => `[${s.id}] ${s.original}`)
        .join('\n');
      return api.translateText({
        text: payload,
        source_language: sourceLang,
        target_language: targetLang,
        provider_key: providerKey || undefined,
        glossary: glossaryText || undefined,
      });
    },
    onSuccess: (res) => {
      setPipelineErr(null);
      const lines = res.translated_text.split(/\r?\n/).filter((l) => l.trim());
      const map = new Map<number, string>();
      for (const line of lines) {
        const m = line.match(/^\[(\d+)\]\s*(.+)$/);
        if (m) map.set(Number(m[1]), m[2].trim());
      }
      setSegments((prev) =>
        prev.map((s, idx) => ({
          ...s,
          translated: map.get(s.id) ?? lines[idx]?.replace(/^\[\d+\]\s*/, '') ?? s.translated,
        })),
      );
      setPipelineMsg(`Translated segments with ${res.provider_key} (${res.model_used}).`);
    },
    onError: (err) => setPipelineErr(err instanceof Error ? err.message : 'Segment translation failed'),
  });

  const dubMutation = useMutation({
    mutationFn: () =>
      api.dubSegments({
        segments: segments
          .filter((s) => (s.translated || s.original).trim())
          .map((s) => ({
            start: s.start,
            end: s.end,
            text: (s.translated || s.original).trim(),
            voice: s.voice,
            rate: s.rate,
          })),
      }),
    onSuccess: (res) => {
      setPipelineErr(null);
      setDubAudioId(res.audio_asset.id);
      setDubSrtId(res.subtitle_asset.id);
      setPipelineMsg(`Generated dubbed track (${res.audio_asset.name}) & subtitles (${res.subtitle_asset.name}).`);
      queryClient.invalidateQueries({ queryKey: ['media'] });
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    },
    onError: (err) => setPipelineErr(err instanceof Error ? err.message : 'Dubbing failed'),
  });

  const renderFinalMutation = useMutation({
    mutationFn: () =>
      api.startRenderDub({
        video_asset_id: selectedAssetId,
        audio_asset_id: dubAudioId,
        subtitle_asset_id: dubSrtId,
        keep_original_audio: true,
        original_volume: 0.15,
      }),
    onSuccess: () => {
      setPipelineErr(null);
      setPipelineMsg('Queued final FFmpeg dubbed video render! Check Render Queue or Media Library.');
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    },
    onError: (err) => setPipelineErr(err instanceof Error ? err.message : 'Render failed'),
  });

  const translateTextMutation = useMutation({
    mutationFn: () =>
      api.translateText({
        text: inputText,
        source_language: sourceLang,
        target_language: targetLang,
        provider_key: providerKey || undefined,
        glossary: glossaryText || undefined,
      }),
    onSuccess: (res) => {
      setOutputText(res.translated_text);
      setMeta(`Translated with ${res.provider_key} (${res.model_used})`);
    },
  });

  const addGlossaryMutation = useMutation({
    mutationFn: () =>
      api.createGlossaryTerm({
        source_term: srcTerm,
        target_term: tgtTerm,
        notes: termNotes || undefined,
      }),
    onSuccess: () => {
      setSrcTerm('');
      setTgtTerm('');
      setTermNotes('');
      queryClient.invalidateQueries({ queryKey: ['glossary'] });
    },
  });

  const deleteGlossaryMutation = useMutation({
    mutationFn: (id: string) => api.deleteGlossaryTerm(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['glossary'] }),
  });

  function handleQuickTranslate(e: FormEvent) {
    e.preventDefault();
    if (!inputText.trim()) return;
    translateTextMutation.mutate();
  }

  function downloadSrt() {
    if (!outputText) return;
    const blob = new Blob([outputText], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `translated-${targetLang}.srt`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">AI Video Translator</h1>
          <p className="text-sm text-[var(--dx-muted)]">
            Transcribe, translate with custom glossary, dub with free Edge TTS, and render final video.
          </p>
        </div>
        <div className="flex gap-1.5 rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-1">
          {(['pipeline', 'text', 'glossary'] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition ${
                tab === t
                  ? 'bg-[var(--dx-primary)] text-white'
                  : 'text-[var(--dx-muted)] hover:text-[var(--dx-text)]'
              }`}
            >
              {t === 'pipeline' ? 'Video Pipeline' : t === 'text' ? 'Quick Text / SRT' : `Glossary (${glossary?.length ?? 0})`}
            </button>
          ))}
        </div>
      </div>

      {llmProviders.length === 0 && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 flex items-center justify-between gap-3 text-xs text-amber-300">
          <span>Add a free Google Gemini or Groq API key (or local Ollama) to enable AI transcription & translation.</span>
          <Link to="/models" className="rounded-lg bg-[var(--dx-primary)] px-3 py-1.5 text-white font-medium shrink-0">
            AI Models
          </Link>
        </div>
      )}

      {tab === 'pipeline' && (
        <div className="space-y-4">
          {/* Step 1: Source & Languages */}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-4 rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4">
            <div className="md:col-span-2">
              <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Video / Audio Asset (from Media Library)</label>
              <select
                value={selectedAssetId}
                onChange={(e) => setSelectedAssetId(e.target.value)}
                className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none"
              >
                <option value="">Select media asset...</option>
                {mediaAssets.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name} ({m.category})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Source Language</label>
              <select
                value={sourceLang}
                onChange={(e) => setSourceLang(e.target.value)}
                className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none"
              >
                <option value="auto">Auto-detect</option>
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Target Language</label>
              <select
                value={targetLang}
                onChange={(e) => setTargetLang(e.target.value)}
                className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none"
              >
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label} ({l.nativeLabel})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Pipeline Action Bar */}
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!selectedAssetId || transcribeMutation.isPending}
              onClick={() => transcribeMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
            >
              <Languages className="h-3.5 w-3.5" />
              {transcribeMutation.isPending ? 'Transcribing...' : '1. Transcribe Audio'}
            </button>
            <button
              type="button"
              disabled={segments.length === 0 || translateSegmentsMutation.isPending}
              onClick={() => translateSegmentsMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-surface)] px-4 py-2 text-xs font-medium hover:bg-[var(--dx-surface-hover)] disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5 text-[var(--dx-secondary)]" />
              {translateSegmentsMutation.isPending ? 'Translating...' : '2. Translate Segments'}
            </button>
            <button
              type="button"
              disabled={segments.length === 0 || dubMutation.isPending}
              onClick={() => dubMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-surface)] px-4 py-2 text-xs font-medium hover:bg-[var(--dx-surface-hover)] disabled:opacity-50"
            >
              <Mic className="h-3.5 w-3.5 text-emerald-400" />
              {dubMutation.isPending ? 'Generating Dub...' : '3. Generate Dub Track (Edge TTS)'}
            </button>
            {dubAudioId && selectedAssetId && (
              <button
                type="button"
                disabled={renderFinalMutation.isPending}
                onClick={() => renderFinalMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
              >
                <Film className="h-3.5 w-3.5" />
                {renderFinalMutation.isPending ? 'Queuing...' : '4. Render Final Video'}
              </button>
            )}
          </div>

          {pipelineMsg && (
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-400">
              {pipelineMsg}
            </div>
          )}
          {pipelineErr && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2 text-xs text-red-400">
              {pipelineErr}
            </div>
          )}

          {/* Segment Editor */}
          <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Timeline Translation Editor ({segments.length} segments)</h2>
              <button
                type="button"
                onClick={() =>
                  setSegments((prev) => [
                    ...prev,
                    {
                      id: prev.length + 1,
                      start: prev.length ? prev[prev.length - 1].end : 0,
                      end: (prev.length ? prev[prev.length - 1].end : 0) + 3,
                      original: '',
                      translated: '',
                      voice: targetLang === 'km' ? 'km-KH-SreymomNeural' : 'en-US-JennyNeural',
                      rate: '+0%',
                    },
                  ])
                }
                className="inline-flex items-center gap-1 rounded-lg border border-[var(--dx-border-strong)] px-2.5 py-1 text-xs hover:bg-[var(--dx-surface-hover)]"
              >
                <Plus className="h-3.5 w-3.5" /> Add Segment
              </button>
            </div>

            {segments.length === 0 ? (
              <p className="py-8 text-center text-xs text-[var(--dx-muted)]">
                Select a video/audio from Media Library and click &ldquo;1. Transcribe Audio&rdquo; (or click &ldquo;Add Segment&rdquo; manually).
              </p>
            ) : (
              <div className="space-y-2.5">
                {segments.map((seg, idx) => (
                  <div key={seg.id} className="grid grid-cols-1 gap-2 rounded-lg border border-[var(--dx-border)] bg-[var(--dx-bg)] p-3 lg:grid-cols-12">
                    <div className="lg:col-span-2 flex gap-1.5">
                      <input
                        type="number"
                        step="0.1"
                        value={seg.start}
                        onChange={(e) => {
                          const next = [...segments];
                          next[idx] = { ...seg, start: Number(e.target.value) };
                          setSegments(next);
                        }}
                        className="w-1/2 rounded border border-[var(--dx-border-strong)] bg-[var(--dx-surface)] px-2 py-1 text-xs font-mono"
                      />
                      <input
                        type="number"
                        step="0.1"
                        value={seg.end}
                        onChange={(e) => {
                          const next = [...segments];
                          next[idx] = { ...seg, end: Number(e.target.value) };
                          setSegments(next);
                        }}
                        className="w-1/2 rounded border border-[var(--dx-border-strong)] bg-[var(--dx-surface)] px-2 py-1 text-xs font-mono"
                      />
                    </div>
                    <input
                      type="text"
                      placeholder="Original text"
                      value={seg.original}
                      onChange={(e) => {
                        const next = [...segments];
                        next[idx] = { ...seg, original: e.target.value };
                        setSegments(next);
                      }}
                      className="lg:col-span-4 rounded border border-[var(--dx-border-strong)] bg-[var(--dx-surface)] px-2.5 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      placeholder="Translated text"
                      value={seg.translated}
                      onChange={(e) => {
                        const next = [...segments];
                        next[idx] = { ...seg, translated: e.target.value };
                        setSegments(next);
                      }}
                      className="lg:col-span-4 rounded border border-[var(--dx-border-strong)] bg-[var(--dx-surface)] px-2.5 py-1.5 text-xs"
                    />
                    <select
                      value={seg.voice}
                      onChange={(e) => {
                        const next = [...segments];
                        next[idx] = { ...seg, voice: e.target.value };
                        setSegments(next);
                      }}
                      className="lg:col-span-2 rounded border border-[var(--dx-border-strong)] bg-[var(--dx-surface)] px-2 py-1 text-xs"
                    >
                      {(voices ?? []).map((v) => (
                        <option key={v.short_name} value={v.short_name}>
                          {v.label}
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'text' && (
        <form onSubmit={handleQuickTranslate} className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4">
            <div>
              <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Source Language</label>
              <select
                value={sourceLang}
                onChange={(e) => setSourceLang(e.target.value)}
                className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none"
              >
                <option value="auto">Auto-detect</option>
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label} ({l.nativeLabel})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Target Language</label>
              <select
                value={targetLang}
                onChange={(e) => setTargetLang(e.target.value)}
                className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none"
              >
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label} ({l.nativeLabel})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-[var(--dx-muted)] mb-1">AI Provider</label>
              <select
                value={providerKey}
                onChange={(e) => setProviderKey(e.target.value)}
                className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none"
              >
                <option value="">Auto (First Configured)</option>
                {llmProviders.map((p) => (
                  <option key={p.id} value={p.provider_key}>
                    {p.display_name} ({p.default_model})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 space-y-2">
              <label className="text-xs font-medium text-[var(--dx-muted)]">Original Dialogue or SRT/VTT</label>
              <textarea
                rows={10}
                required
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] p-3 text-sm font-mono outline-none"
              />
            </div>

            <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-xs font-medium text-[var(--dx-muted)]">
                  Translated Output {meta ? `· ${meta}` : ''}
                </label>
                {outputText && (
                  <button
                    type="button"
                    onClick={downloadSrt}
                    className="inline-flex items-center gap-1 text-xs text-[var(--dx-secondary)] hover:underline"
                  >
                    <Download className="h-3.5 w-3.5" /> Download .srt
                  </button>
                )}
              </div>
              <textarea
                rows={10}
                readOnly
                value={outputText}
                placeholder="Translated output will appear here..."
                className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] p-3 text-sm outline-none"
              />
            </div>
          </div>

          {translateTextMutation.isError && (
            <p className="text-xs text-red-400">
              {translateTextMutation.error instanceof Error ? translateTextMutation.error.message : 'Translation failed'}
            </p>
          )}
          <button
            type="submit"
            disabled={translateTextMutation.isPending}
            className="inline-flex items-center gap-2 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-60"
          >
            <Sparkles className="h-4 w-4" />
            {translateTextMutation.isPending ? 'Translating...' : 'Translate Now'}
          </button>
        </form>
      )}

      {tab === 'glossary' && (
        <div className="space-y-4 max-w-3xl">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (srcTerm.trim() && tgtTerm.trim()) addGlossaryMutation.mutate();
            }}
            className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 grid grid-cols-1 gap-3 sm:grid-cols-4"
          >
            <input
              type="text"
              required
              placeholder="Source term (e.g. Studio)"
              value={srcTerm}
              onChange={(e) => setSrcTerm(e.target.value)}
              className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs"
            />
            <input
              type="text"
              required
              placeholder="Target term (e.g. ស្ទូឌីយោ)"
              value={tgtTerm}
              onChange={(e) => setTgtTerm(e.target.value)}
              className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs"
            />
            <input
              type="text"
              placeholder="Notes (optional)"
              value={termNotes}
              onChange={(e) => setTermNotes(e.target.value)}
              className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs"
            />
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1 rounded-lg bg-[var(--dx-primary)] px-3 py-2 text-xs font-medium text-white"
            >
              <BookOpen className="h-3.5 w-3.5" /> Add Term
            </button>
          </form>

          <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] divide-y divide-[var(--dx-border)]">
            {glossary && glossary.length > 0 ? (
              glossary.map((g) => (
                <div key={g.id} className="flex items-center justify-between px-4 py-3 text-sm">
                  <div>
                    <span className="font-medium">{g.source_term}</span> →{' '}
                    <span className="text-[var(--dx-secondary)]">{g.target_term}</span>
                    {g.notes && <span className="ml-2 text-xs text-[var(--dx-muted)]">({g.notes})</span>}
                  </div>
                  <button
                    type="button"
                    onClick={() => deleteGlossaryMutation.mutate(g.id)}
                    className="rounded p-1 text-[var(--dx-muted)] hover:text-red-400"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))
            ) : (
              <div className="p-6 text-center text-xs text-[var(--dx-muted)]">
                No glossary terms saved yet. Terms added here are automatically applied during translation.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
