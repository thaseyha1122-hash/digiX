import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Play, Plus, Trash2, Workflow } from 'lucide-react';
import { api } from '../lib/api';

const NODE_TEMPLATES = [
  { type: 'translate', label: 'AI Translate (to Khmer)', target_language: 'km' },
  { type: 'tts', label: 'Edge TTS Voiceover (Khmer)', voice: 'km-KH-SreymomNeural' },
  { type: 'request_approval', label: 'Human Approval Gate' },
];

export function AutomationPage() {
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [nodes, setNodes] = useState<Array<Record<string, unknown>>>([
    NODE_TEMPLATES[0],
    NODE_TEMPLATES[1],
  ]);

  const { data: workflows } = useQuery({
    queryKey: ['workflows'],
    queryFn: () => api.listWorkflows(),
  });

  const createMutation = useMutation({
    mutationFn: () => api.createWorkflow({ name, nodes }),
    onSuccess: () => {
      setName('');
      queryClient.invalidateQueries({ queryKey: ['workflows'] });
    },
  });

  const execMutation = useMutation({
    mutationFn: (id: string) => api.executeWorkflow(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workflows'] });
      queryClient.invalidateQueries({ queryKey: ['media'] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteWorkflow(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['workflows'] }),
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!name.trim() || nodes.length === 0) return;
    createMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Automation Builder</h1>
        <p className="text-sm text-[var(--dx-muted)]">
          Chain translation, Edge TTS voiceover, and approval nodes into executable backend workflows.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4"
      >
        <div className="flex flex-col gap-3 sm:flex-row">
          <input
            type="text"
            required
            placeholder="Workflow name (e.g. Khmer Daily Dub Pipeline)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="flex-1 rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={createMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-4 py-2 text-xs font-medium text-white"
          >
            <Workflow className="h-3.5 w-3.5" />
            Save Workflow
          </button>
        </div>

        <div className="flex flex-wrap gap-2">
          {NODE_TEMPLATES.map((tpl) => (
            <button
              key={tpl.type}
              type="button"
              onClick={() => setNodes((prev) => [...prev, { ...tpl }])}
              className="inline-flex items-center gap-1 rounded-lg border border-[var(--dx-border-strong)] px-2.5 py-1.5 text-xs hover:bg-[var(--dx-surface-hover)]"
            >
              <Plus className="h-3 w-3" /> {tpl.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {nodes.map((n, idx) => (
            <div
              key={idx}
              className="flex items-center gap-2 rounded-lg border border-[var(--dx-primary)]/40 bg-[var(--dx-bg)] px-3 py-1.5 text-xs"
            >
              <span>{idx + 1}. {String(n.label ?? n.type)}</span>
              <button
                type="button"
                onClick={() => setNodes(nodes.filter((_, i) => i !== idx))}
                className="text-[var(--dx-muted)] hover:text-red-400"
              >
                ×
              </button>
            </div>
          ))}
        </div>
      </form>

      <div className="space-y-3">
        {(workflows ?? []).map((wf) => (
          <div key={wf.id} className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 space-y-2">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-sm font-semibold">{wf.name}</div>
                <div className="text-xs text-[var(--dx-muted)]">
                  {wf.nodes.length} steps · Status: {wf.last_status}
                </div>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => execMutation.mutate(wf.id)}
                  disabled={execMutation.isPending}
                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-medium text-white"
                >
                  <Play className="h-3.5 w-3.5" /> Execute
                </button>
                <button
                  type="button"
                  onClick={() => deleteMutation.mutate(wf.id)}
                  className="rounded-lg p-1.5 text-[var(--dx-muted)] hover:text-red-400"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
            {wf.last_output && (
              <pre className="rounded-lg bg-[var(--dx-bg)] p-3 text-xs overflow-x-auto">
                {JSON.stringify(wf.last_output, null, 2)}
              </pre>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
