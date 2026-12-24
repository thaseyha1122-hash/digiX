import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Clapperboard, Mic, Sparkles } from 'lucide-react';
import { SUPPORTED_LANGUAGES } from '@digix/shared';
import type { StoryboardResponse } from '@digix/types';
import { api } from '../lib/api';

export function VideoGeneratorPage() {
  const queryClient = useQueryClient();
  const [topic, setTopic] = useState('');
  const [targetLang, setTargetLang] = useState('km');
  const [sceneCount, setSceneCount] = useState(4);
  const [aspectRatio, setAspectRatio] = useState<'16:9' | '9:16' | '1:1'>('16:9');
  const [storyboard, setStoryboard] = useState<StoryboardResponse | null>(null);
  const [voiceMsg, setVoiceMsg] = useState<string | null>(null);

  const genMutation = useMutation({
    mutationFn: () =>
      api.generateStoryboard({
        topic,
        target_language: targetLang,
        scene_count: sceneCount,
        aspect_ratio: aspectRatio,
      }),
    onSuccess: (res) => {
      setStoryboard(res);
      setVoiceMsg(null);
    },
  });

  const voiceAllMutation = useMutation({
    mutationFn: async () => {
      if (!storyboard) return;
      const fullNarration = storyboard.scenes.map((s) => s.narration).join(' ');
      return api.synthesizeVoice({
        text: fullNarration,
        voice: targetLang === 'km' ? 'km-KH-SreymomNeural' : 'en-US-JennyNeural',
      });
    },
    onSuccess: (res) => {
      if (res) {
        setVoiceMsg(`Generated full storyboard voiceover: ${res.asset.name} (saved to Media Library).`);
        queryClient.invalidateQueries({ queryKey: ['media'] });
      }
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!topic.trim()) return;
    genMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">AI Video Generator</h1>
        <p className="text-sm text-[var(--dx-muted)]">
          Generate structured script-to-video storyboards with visual prompts and narration, then synthesize free Edge TTS voiceovers.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4"
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Narration Language</label>
            <select
              value={targetLang}
              onChange={(e) => setTargetLang(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            >
              {SUPPORTED_LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label} ({l.nativeLabel})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Scenes</label>
            <input
              type="number"
              min={2}
              max={10}
              value={sceneCount}
              onChange={(e) => setSceneCount(Number(e.target.value))}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Aspect Ratio</label>
            <select
              value={aspectRatio}
              onChange={(e) => setAspectRatio(e.target.value as '16:9' | '9:16' | '1:1')}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            >
              <option value="16:9">16:9 (YouTube / Landscape)</option>
              <option value="9:16">9:16 (Reels / TikTok / Shorts)</option>
              <option value="1:1">1:1 (Square)</option>
            </select>
          </div>
        </div>

        <div>
          <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Topic or Script</label>
          <textarea
            rows={4}
            required
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="Describe your video topic or paste a script..."
            className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] p-3 text-sm outline-none focus:border-[var(--dx-primary)]"
          />
        </div>

        {genMutation.isError && (
          <p className="text-xs text-red-400">
            {genMutation.error instanceof Error ? genMutation.error.message : 'Storyboard generation failed'}
          </p>
        )}

        <button
          type="submit"
          disabled={genMutation.isPending}
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-60"
        >
          <Sparkles className="h-4 w-4" />
          {genMutation.isPending ? 'Generating Storyboard...' : 'Generate Storyboard'}
        </button>
      </form>

      {storyboard && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold flex items-center gap-2">
                <Clapperboard className="h-4 w-4 text-[var(--dx-secondary)]" />
                {storyboard.title}
              </h2>
              <p className="text-xs text-[var(--dx-muted)]">
                Generated with {storyboard.provider_key} ({storyboard.model_used})
              </p>
            </div>
            <button
              type="button"
              onClick={() => voiceAllMutation.mutate()}
              disabled={voiceAllMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-xs font-medium text-white"
            >
              <Mic className="h-3.5 w-3.5" />
              {voiceAllMutation.isPending ? 'Synthesizing...' : 'Generate Full Voiceover (Free)'}
            </button>
          </div>

          {voiceMsg && (
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-400">
              {voiceMsg}
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {storyboard.scenes.map((scene) => (
              <div
                key={scene.scene_number}
                className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 space-y-2"
              >
                <div className="flex items-center justify-between text-xs font-semibold text-[var(--dx-secondary)]">
                  <span>Scene {scene.scene_number}</span>
                  <span>{scene.duration_secs}s</span>
                </div>
                <p className="text-xs text-[var(--dx-muted)]">
                  <strong className="text-[var(--dx-text)]">Visual:</strong> {scene.visual_prompt}
                </p>
                <p className="text-sm">{scene.narration}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
