import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  ArrowRight,
  Captions,
  CheckCircle2,
  Clock,
  Film,
  FolderKanban,
  HardDrive,
  Languages,
  Mic,
  Video,
  Workflow,
} from 'lucide-react';
import { formatBytes, formatRelativeTime } from '@digix/shared';
import { api } from '../lib/api';

const QUICK_ACTIONS = [
  { to: '/translator', label: 'Translate a Video', desc: 'Khmer, English & 8+ languages', icon: Languages },
  { to: '/generator', label: 'Generate a Video', desc: 'Text, image & script-to-video', icon: Video },
  { to: '/voice', label: 'Create a Voiceover', desc: 'Multilingual TTS & voice studio', icon: Mic },
  { to: '/subtitles', label: 'Generate Subtitles', desc: 'SRT, VTT & ASS styling', icon: Captions },
  { to: '/editor', label: 'Open Video Editor', desc: 'Multitrack timeline editing', icon: Film },
  { to: '/automation', label: 'Create Automation', desc: 'Visual workflow builder', icon: Workflow },
];

export function HomePage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: () => api.dashboardSummary(),
  });

  const stats = [
    { label: 'Total Projects', value: data?.total_projects ?? 0, icon: FolderKanban, color: 'text-[var(--dx-secondary)]' },
    { label: 'Completed Renders', value: data?.completed_renders ?? 0, icon: CheckCircle2, color: 'text-emerald-400' },
    { label: 'Processing Jobs', value: data?.processing_jobs ?? 0, icon: Activity, color: 'text-sky-400' },
    { label: 'Failed Jobs', value: data?.failed_jobs ?? 0, icon: AlertCircle, color: 'text-red-400' },
    { label: 'AI Minutes Used', value: data?.ai_minutes_used ?? 0, icon: Clock, color: 'text-amber-400' },
    { label: 'Storage Usage', value: formatBytes(data?.storage_used_bytes ?? 0), icon: HardDrive, color: 'text-violet-400' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Studio Dashboard</h1>
          <p className="text-sm text-[var(--dx-muted)]">
            Create. Translate. Automate. Monitor your projects, renders, and AI usage.
          </p>
        </div>
        <Link
          to="/projects"
          className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-4 py-2 text-sm font-medium text-white transition self-start sm:self-auto"
        >
          New Project
          <ArrowRight className="h-4 w-4" />
        </Link>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400">
          Failed to load dashboard metrics: {error instanceof Error ? error.message : 'Unknown error'}
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-6">
        {stats.map((s) => {
          const Icon = s.icon;
          return (
            <div
              key={s.label}
              className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4"
            >
              <div className="flex items-center justify-between mb-3">
                <span className="text-xs font-medium text-[var(--dx-muted)]">{s.label}</span>
                <Icon className={`h-4 w-4 ${s.color}`} />
              </div>
              <div className="text-xl font-semibold tracking-tight">
                {isLoading ? '—' : s.value}
              </div>
            </div>
          );
        })}
      </div>

      {/* Quick Actions */}
      <section>
        <h2 className="text-sm font-semibold text-[var(--dx-text)] mb-3">Quick Actions</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {QUICK_ACTIONS.map((action) => {
            const Icon = action.icon;
            return (
              <Link
                key={action.to}
                to={action.to}
                className="group flex items-center gap-3.5 rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-4 hover:border-[var(--dx-primary)]/60 hover:bg-[var(--dx-surface-hover)] transition"
              >
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[var(--dx-primary)]/15 text-[var(--dx-secondary)]">
                  <Icon className="h-5 w-5" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-[var(--dx-text)]">{action.label}</div>
                  <div className="text-xs text-[var(--dx-muted)] truncate">{action.desc}</div>
                </div>
                <ArrowRight className="h-4 w-4 text-[var(--dx-muted)] group-hover:text-[var(--dx-secondary)] transition" />
              </Link>
            );
          })}
        </div>
      </section>

      {/* Recent Projects & Activity */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold">Recent Projects</h2>
            <Link to="/projects" className="text-xs text-[var(--dx-secondary)] hover:underline">
              View all
            </Link>
          </div>
          {isLoading ? (
            <p className="text-sm text-[var(--dx-muted)]">Loading projects...</p>
          ) : data && data.recent_projects.length > 0 ? (
            <div className="divide-y divide-[var(--dx-border)]">
              {data.recent_projects.map((p) => (
                <div key={p.id} className="flex items-center justify-between py-3 first:pt-0 last:pb-0">
                  <div className="min-w-0">
                    <div className="text-sm font-medium truncate">{p.title}</div>
                    <div className="text-xs text-[var(--dx-muted)] capitalize">
                      {p.project_type} · {p.source_language} → {p.target_language} ·{' '}
                      {formatRelativeTime(p.updated_at)}
                    </div>
                  </div>
                  <span className="shrink-0 rounded-full bg-[var(--dx-primary)]/15 px-2.5 py-0.5 text-[11px] font-medium capitalize text-[var(--dx-secondary)]">
                    {p.status}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-[var(--dx-border-strong)] p-6 text-center">
              <p className="text-sm text-[var(--dx-muted)] mb-2">No projects yet.</p>
              <Link
                to="/projects"
                className="text-xs font-medium text-[var(--dx-secondary)] hover:underline"
              >
                Create your first project →
              </Link>
            </div>
          )}
        </section>

        <section className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold">Recent Activity & Jobs</h2>
            <Link to="/queue" className="text-xs text-[var(--dx-secondary)] hover:underline">
              Render queue
            </Link>
          </div>
          {isLoading ? (
            <p className="text-sm text-[var(--dx-muted)]">Loading activity...</p>
          ) : data && data.recent_jobs.length > 0 ? (
            <div className="divide-y divide-[var(--dx-border)]">
              {data.recent_jobs.map((j) => (
                <div key={j.id} className="flex items-center justify-between py-3 first:pt-0 last:pb-0">
                  <div className="min-w-0">
                    <div className="text-sm font-medium capitalize">{j.job_type} job</div>
                    <div className="text-xs text-[var(--dx-muted)]">
                      {j.progress}% · {formatRelativeTime(j.updated_at)}
                    </div>
                  </div>
                  <span className="shrink-0 rounded-full border border-[var(--dx-border-strong)] px-2.5 py-0.5 text-[11px] font-medium">
                    {j.status}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-[var(--dx-border-strong)] p-6 text-center">
              <p className="text-sm text-[var(--dx-muted)]">
                No background processing jobs yet. Jobs appear here once the media & AI workers are connected in Phase 2.
              </p>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
