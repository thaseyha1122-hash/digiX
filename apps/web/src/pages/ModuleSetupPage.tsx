import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { CheckCircle2, Wrench } from 'lucide-react';
import { api } from '../lib/api';

interface ModuleSetupPageProps {
  title: string;
  phase: string;
  description: string;
  plannedCapabilities: string[];
}

export function ModuleSetupPage({
  title,
  phase,
  description,
  plannedCapabilities,
}: ModuleSetupPageProps) {
  const { data: providers } = useQuery({
    queryKey: ['providers'],
    queryFn: () => api.listProviders(),
  });

  const readyProviders =
    providers?.filter(
      (p) => p.is_enabled && (p.has_api_key || p.provider_key === 'edge_tts' || p.provider_key === 'ollama' || p.provider_key === 'comfyui'),
    ) ?? [];

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <span className="inline-block rounded-full bg-[var(--dx-primary)]/15 px-3 py-1 text-[11px] font-medium text-[var(--dx-secondary)] mb-3">
          Scheduled for {phase}
        </span>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="mt-1 text-sm text-[var(--dx-muted)]">{description}</p>
      </div>

      {readyProviders.length > 0 && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 flex flex-wrap items-center gap-2 text-xs text-emerald-400">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>Ready providers detected:</span>
          {readyProviders.map((p) => (
            <span key={p.id} className="rounded-md bg-emerald-500/20 px-2 py-0.5 font-medium">
              {p.display_name}
            </span>
          ))}
        </div>
      )}

      <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-6 space-y-4">
        <div className="flex items-center gap-2 text-sm font-medium">
          <Wrench className="h-4 w-4 text-[var(--dx-secondary)]" />
          Planned Architecture & Capabilities
        </div>
        <ul className="space-y-2 text-sm text-[var(--dx-muted)] list-disc list-inside">
          {plannedCapabilities.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
        <p className="text-xs text-[var(--dx-muted)] pt-2 border-t border-[var(--dx-border)]">
          This workspace avoids mock/fake AI buttons. Active working studios right now include{' '}
          <Link to="/translator" className="text-[var(--dx-secondary)] hover:underline">AI Video Translator</Link>,{' '}
          <Link to="/voice" className="text-[var(--dx-secondary)] hover:underline">AI Voice Studio</Link>, and{' '}
          <Link to="/library" className="text-[var(--dx-secondary)] hover:underline">Media Library</Link>.
        </p>
        <div className="flex gap-3">
          <Link
            to="/models"
            className="rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-4 py-2 text-xs font-medium text-white transition"
          >
            Manage AI Providers
          </Link>
          <Link
            to="/projects"
            className="rounded-lg border border-[var(--dx-border-strong)] px-4 py-2 text-xs font-medium hover:bg-[var(--dx-surface-hover)] transition"
          >
            Open Projects
          </Link>
        </div>
      </div>
    </div>
  );
}
