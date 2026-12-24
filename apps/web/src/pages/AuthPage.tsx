import { useState, type FormEvent } from 'react';
import { Sparkles } from 'lucide-react';
import { APP_INFO } from '@digix/shared';
import { api } from '../lib/api';
import { useAppStore } from '../stores/useAppStore';

export function AuthPage() {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const setAuth = useAppStore((s) => s.setAuth);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === 'login'
          ? await api.login({ email, password })
          : await api.register({ email, password, full_name: fullName });
      setAuth(res.access_token, res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--dx-bg)] px-4">
      <div className="w-full max-w-md rounded-2xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-8 shadow-2xl">
        <div className="flex items-center gap-3 mb-6">
          <div className="h-10 w-10 rounded-xl bg-[var(--dx-primary)] flex items-center justify-center text-white">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-[var(--dx-text)]">
              {APP_INFO.name}
            </h1>
            <p className="text-xs text-[var(--dx-muted)]">{APP_INFO.tagline}</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-1 rounded-lg bg-[var(--dx-bg)] p-1 mb-6">
          <button
            type="button"
            onClick={() => {
              setMode('login');
              setError(null);
            }}
            className={`rounded-md py-2 text-sm font-medium transition ${
              mode === 'login'
                ? 'bg-[var(--dx-surface)] text-[var(--dx-text)] shadow'
                : 'text-[var(--dx-muted)] hover:text-[var(--dx-text)]'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('register');
              setError(null);
            }}
            className={`rounded-md py-2 text-sm font-medium transition ${
              mode === 'register'
                ? 'bg-[var(--dx-surface)] text-[var(--dx-text)] shadow'
                : 'text-[var(--dx-muted)] hover:text-[var(--dx-text)]'
            }`}
          >
            Create Account
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === 'register' && (
            <div>
              <label className="block text-xs font-medium text-[var(--dx-muted)] mb-1.5">
                Full Name
              </label>
              <input
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Your name"
                className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2.5 text-sm text-[var(--dx-text)] outline-none focus:border-[var(--dx-primary)]"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-[var(--dx-muted)] mb-1.5">
              Email
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2.5 text-sm text-[var(--dx-text)] outline-none focus:border-[var(--dx-primary)]"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--dx-muted)] mb-1.5">
              Password
            </label>
            <input
              type="password"
              required
              minLength={mode === 'register' ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === 'register' ? 'At least 8 characters' : 'Enter your password'}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2.5 text-sm text-[var(--dx-text)] outline-none focus:border-[var(--dx-primary)]"
            />
          </div>

          {error && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-400">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] py-2.5 text-sm font-medium text-white transition disabled:opacity-60"
          >
            {loading
              ? 'Please wait...'
              : mode === 'login'
                ? 'Sign In to Studio'
                : 'Create Free Account'}
          </button>
        </form>

        <p className="mt-6 text-center text-[11px] text-[var(--dx-muted)]">
          {APP_INFO.company} · v{APP_INFO.version} · Phase 1 Foundation
        </p>
      </div>
    </div>
  );
}
