import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Trash2 } from 'lucide-react';
import { SUPPORTED_LANGUAGES, formatRelativeTime } from '@digix/shared';
import type { ProjectType } from '@digix/types';
import { api } from '../lib/api';

export function ProjectsPage() {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [projectType, setProjectType] = useState<ProjectType>('translation');
  const [sourceLang, setSourceLang] = useState('en');
  const [targetLang, setTargetLang] = useState('km');
  const [formError, setFormError] = useState<string | null>(null);

  const { data: projects, isLoading } = useQuery({
    queryKey: ['projects'],
    queryFn: () => api.listProjects(),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      api.createProject({
        title,
        description: description || undefined,
        project_type: projectType,
        source_language: sourceLang,
        target_language: targetLang,
      }),
    onSuccess: () => {
      setTitle('');
      setDescription('');
      setFormError(null);
      queryClient.invalidateQueries({ queryKey: ['projects'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
    onError: (err) => setFormError(err instanceof Error ? err.message : 'Failed to create project'),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteProject(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['projects'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!title.trim()) return;
    createMutation.mutate();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Projects</h1>
        <p className="text-sm text-[var(--dx-muted)]">
          Manage your translation, generation, voiceover, subtitle, and editing workspaces.
        </p>
      </div>

      {/* Create form */}
      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4"
      >
        <div className="text-sm font-semibold">Create New Project</div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4">
          <input
            type="text"
            required
            placeholder="Project title (e.g. Ep 01 Khmer Dub)"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none focus:border-[var(--dx-primary)] lg:col-span-2"
          />
          <select
            value={projectType}
            onChange={(e) => setProjectType(e.target.value as ProjectType)}
            className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none focus:border-[var(--dx-primary)]"
          >
            <option value="translation">Video Translation</option>
            <option value="generation">Video Generation</option>
            <option value="voiceover">AI Voiceover</option>
            <option value="subtitles">Subtitles</option>
            <option value="editor">Video Editor</option>
          </select>
          <div className="grid grid-cols-2 gap-2">
            <select
              value={sourceLang}
              onChange={(e) => setSourceLang(e.target.value)}
              className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-2 py-2 text-sm outline-none focus:border-[var(--dx-primary)]"
            >
              <option value="auto">Auto</option>
              {SUPPORTED_LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
            <select
              value={targetLang}
              onChange={(e) => setTargetLang(e.target.value)}
              className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-2 py-2 text-sm outline-none focus:border-[var(--dx-primary)]"
            >
              {SUPPORTED_LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <input
            type="text"
            placeholder="Optional description or notes"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="flex-1 rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none focus:border-[var(--dx-primary)]"
          />
          <button
            type="submit"
            disabled={createMutation.isPending}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-4 py-2 text-sm font-medium text-white transition disabled:opacity-60"
          >
            <Plus className="h-4 w-4" />
            {createMutation.isPending ? 'Creating...' : 'Create Project'}
          </button>
        </div>
        {formError && <p className="text-xs text-red-400">{formError}</p>}
      </form>

      {/* Project list */}
      <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] overflow-hidden">
        {isLoading ? (
          <div className="p-6 text-sm text-[var(--dx-muted)]">Loading projects...</div>
        ) : projects && projects.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[var(--dx-border)] text-xs text-[var(--dx-muted)]">
                <tr>
                  <th className="px-4 py-3 font-medium">Title</th>
                  <th className="px-4 py-3 font-medium">Type</th>
                  <th className="px-4 py-3 font-medium">Languages</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Updated</th>
                  <th className="px-4 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--dx-border)]">
                {projects.map((p) => (
                  <tr key={p.id} className="hover:bg-[var(--dx-surface-hover)]/50">
                    <td className="px-4 py-3">
                      <div className="font-medium">{p.title}</div>
                      {p.description && (
                        <div className="text-xs text-[var(--dx-muted)] truncate max-w-xs">
                          {p.description}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 capitalize text-[var(--dx-muted)]">{p.project_type}</td>
                    <td className="px-4 py-3 text-[var(--dx-muted)]">
                      {p.source_language} → {p.target_language}
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded-full bg-[var(--dx-primary)]/15 px-2.5 py-0.5 text-[11px] font-medium capitalize text-[var(--dx-secondary)]">
                        {p.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs text-[var(--dx-muted)]">
                      {formatRelativeTime(p.updated_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => deleteMutation.mutate(p.id)}
                        title="Delete project"
                        className="rounded-md p-1.5 text-[var(--dx-muted)] hover:bg-red-500/10 hover:text-red-400 transition"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-10 text-center text-sm text-[var(--dx-muted)]">
            No projects created yet. Use the form above to create your first project.
          </div>
        )}
      </div>
    </div>
  );
}
