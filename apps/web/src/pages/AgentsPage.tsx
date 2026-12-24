import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bot, CheckCircle2, XCircle } from 'lucide-react';
import { SUPPORTED_LANGUAGES, formatRelativeTime } from '@digix/shared';
import { api } from '../lib/api';

const AGENT_TYPES = [
  { key: 'youtube_content', label: 'YouTube Content Agent', desc: 'Researches topic, drafts script, title & description' },
  { key: 'facebook_content', label: 'Facebook Content Agent', desc: 'Creates short-form captions, hashtags & hook' },
  { key: 'video_translation', label: 'Video Translation Agent', desc: 'Plans end-to-end multilingual dubbing workflow' },
  { key: 'social_repurpose', label: 'Social Media Repurposing Agent', desc: 'Splits long videos into short clips & captions' },
  { key: 'content_research', label: 'Content Research Agent', desc: 'Summarizes topic & produces structured outline' },
];

export function AgentsPage() {
  const queryClient = useQueryClient();
  const [agentType, setAgentType] = useState('youtube_content');
  const [title, setTitle] = useState('');
  const [prompt, setPrompt] = useState('');
  const [targetLang, setTargetLang] = useState('km');

  const { data: runs } = useQuery({
    queryKey: ['agent-runs'],
    queryFn: () => api.listAgentRuns(),
  });

  const runMutation = useMutation({
    mutationFn: () =>
      api.runAgent(agentType, {
        title,
        topic_or_prompt: prompt,
        target_language: targetLang,
      }),
    onSuccess: () => {
      setTitle('');
      setPrompt('');
      queryClient.invalidateQueries({ queryKey: ['agent-runs'] });
    },
  });

  const approveMutation = useMutation({
    mutationFn: (id: string) => api.approveAgentRun(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['agent-runs'] }),
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) => api.cancelAgentRun(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['agent-runs'] }),
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!title.trim() || !prompt.trim()) return;
    runMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">AI Agents</h1>
        <p className="text-sm text-[var(--dx-muted)]">
          Modular production agents with explicit state machines and human-in-the-loop approval before publishing.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4"
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Agent</label>
            <select
              value={agentType}
              onChange={(e) => setAgentType(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            >
              {AGENT_TYPES.map((a) => (
                <option key={a.key} value={a.key}>
                  {a.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Run Title</label>
            <input
              type="text"
              required
              placeholder="e.g. Khmer Tech News Ep 1"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Target Language</label>
            <select
              value={targetLang}
              onChange={(e) => setTargetLang(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
            >
              {SUPPORTED_LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div>
          <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Topic / Instructions</label>
          <textarea
            rows={3}
            required
            placeholder="Describe what the agent should produce..."
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] p-3 text-sm"
          />
        </div>
        {runMutation.isError && (
          <p className="text-xs text-red-400">
            {runMutation.error instanceof Error ? runMutation.error.message : 'Agent run failed'}
          </p>
        )}
        <button
          type="submit"
          disabled={runMutation.isPending}
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-50"
        >
          <Bot className="h-4 w-4" />
          {runMutation.isPending ? 'Running Agent...' : 'Run Agent'}
        </button>
      </form>

      <div className="space-y-3">
        {(runs ?? []).map((r) => (
          <div key={r.id} className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="text-sm font-semibold">{r.title}</div>
                <div className="text-xs text-[var(--dx-muted)]">
                  {r.agent_type} · {formatRelativeTime(r.updated_at)}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <span className="rounded-full border border-[var(--dx-border-strong)] px-2.5 py-0.5 text-[11px] font-medium">
                  {r.status}
                </span>
                {r.status === 'WAITING_FOR_APPROVAL' && (
                  <>
                    <button
                      type="button"
                      onClick={() => approveMutation.mutate(r.id)}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1 text-xs font-medium text-white"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                    </button>
                    <button
                      type="button"
                      onClick={() => cancelMutation.mutate(r.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[var(--dx-border-strong)] px-3 py-1 text-xs"
                    >
                      <XCircle className="h-3.5 w-3.5" /> Cancel
                    </button>
                  </>
                )}
              </div>
            </div>
            {r.output_payload && (
              <pre className="rounded-lg bg-[var(--dx-bg)] p-3 text-xs overflow-x-auto whitespace-pre-wrap">
                {JSON.stringify(r.output_payload, null, 2)}
              </pre>
            )}
            {r.error_message && <p className="text-xs text-red-400">{r.error_message}</p>}
          </div>
        ))}
      </div>
    </div>
  );
}
