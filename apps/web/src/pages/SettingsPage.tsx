import { useQuery } from '@tanstack/react-query';
import { CheckCircle2, Moon, Sun } from 'lucide-react';
import { APP_INFO } from '@digix/shared';
import { api } from '../lib/api';
import { useAppStore } from '../stores/useAppStore';

export function SettingsPage() {
  const { user, theme, toggleTheme } = useAppStore();
  const { data: health, isError } = useQuery({
    queryKey: ['health'],
    queryFn: () => api.health(),
  });

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-[var(--dx-muted)]">
          Appearance, account details, and backend connection status.
        </p>
      </div>

      <section className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold">Appearance</h2>
          <p className="text-xs text-[var(--dx-muted)]">
            Switch between dark charcoal creative studio and light mode.
          </p>
        </div>
        <button
          type="button"
          onClick={toggleTheme}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--dx-border-strong)] px-3.5 py-2 text-xs font-medium hover:bg-[var(--dx-surface-hover)]"
        >
          {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          {theme === 'dark' ? 'Switch to Light' : 'Switch to Dark'}
        </button>
      </section>

      <section className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-2">
        <h2 className="text-sm font-semibold">Account</h2>
        <div className="text-sm text-[var(--dx-muted)]">
          <div>Name: <span className="text-[var(--dx-text)]">{user?.full_name}</span></div>
          <div>Email: <span className="text-[var(--dx-text)]">{user?.email}</span></div>
          <div>Plan: <span className="text-[var(--dx-secondary)] uppercase font-medium">{user?.plan_code}</span></div>
        </div>
      </section>

      <section className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-2">
        <h2 className="text-sm font-semibold">Backend API Status</h2>
        {isError ? (
          <p className="text-xs text-red-400">Unable to reach FastAPI backend.</p>
        ) : health ? (
          <div className="flex items-center gap-2 text-xs text-emerald-400">
            <CheckCircle2 className="h-4 w-4" />
            <span>
              Connected · {health.service} v{health.version} ({health.environment}, db: {health.database})
            </span>
          </div>
        ) : (
          <p className="text-xs text-[var(--dx-muted)]">Checking...</p>
        )}
        <p className="text-[11px] text-[var(--dx-muted)] pt-2">
          {APP_INFO.name} v{APP_INFO.version} — {APP_INFO.company}
        </p>
      </section>
    </div>
  );
}
