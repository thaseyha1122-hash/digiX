import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, KeyRound, PlugZap, Save } from 'lucide-react';
import type { AIProviderConfig, ProviderTestResponse } from '@digix/types';
import { api } from '../lib/api';

function ProviderCard({ provider }: { provider: AIProviderConfig }) {
  const queryClient = useQueryClient();
  const [defaultModel, setDefaultModel] = useState(provider.default_model ?? '');
  const [baseUrl, setBaseUrl] = useState(provider.base_url ?? '');
  const [apiKey, setApiKey] = useState('');
  const [isEnabled, setIsEnabled] = useState(provider.is_enabled);
  const [saved, setSaved] = useState(false);
  const [testResult, setTestResult] = useState<ProviderTestResponse | null>(null);

  const isFreeNoKey = provider.provider_key === 'edge_tts' || provider.provider_key === 'ollama' || provider.provider_key === 'comfyui';

  const mutation = useMutation({
    mutationFn: () =>
      api.updateProvider(provider.provider_key, {
        default_model: defaultModel || null,
        base_url: baseUrl || null,
        is_enabled: isEnabled,
        ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
      }),
    onSuccess: (updated) => {
      setIsEnabled(updated.is_enabled);
      setApiKey('');
      setSaved(true);
      setTestResult(null);
      setTimeout(() => setSaved(false), 2000);
      queryClient.invalidateQueries({ queryKey: ['providers'] });
    },
  });

  const testMutation = useMutation({
    mutationFn: () => api.testProvider(provider.provider_key),
    onSuccess: (res) => setTestResult(res),
    onError: (err) =>
      setTestResult({
        ok: false,
        provider_key: provider.provider_key,
        message: err instanceof Error ? err.message : 'Test failed',
      }),
  });

  return (
    <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold">{provider.display_name}</h3>
          <div className="mt-1 flex flex-wrap gap-1">
            {provider.capabilities.map((cap) => (
              <span
                key={cap}
                className="rounded-md bg-[var(--dx-bg)] px-2 py-0.5 text-[10px] font-medium text-[var(--dx-muted)]"
              >
                {cap}
              </span>
            ))}
          </div>
        </div>
        <label className="inline-flex cursor-pointer items-center gap-2 text-xs">
          <input
            type="checkbox"
            checked={isEnabled}
            onChange={(e) => setIsEnabled(e.target.checked)}
            className="accent-[var(--dx-primary)]"
          />
          {isEnabled ? 'Enabled' : 'Disabled'}
        </label>
      </div>

      <div className="space-y-3">
        <div>
          <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Default Model</label>
          <input
            type="text"
            value={defaultModel}
            onChange={(e) => setDefaultModel(e.target.value)}
            placeholder="Optional model identifier"
            className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs outline-none focus:border-[var(--dx-primary)]"
          />
        </div>
        {provider.provider_key !== 'edge_tts' && (
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Base URL</label>
            <input
              type="text"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs outline-none focus:border-[var(--dx-primary)]"
            />
          </div>
        )}
        {!isFreeNoKey && (
          <div>
            <label className="flex items-center justify-between text-[11px] text-[var(--dx-muted)] mb-1">
              <span>API Key (encrypted at rest)</span>
              {provider.has_api_key && (
                <span className="inline-flex items-center gap-1 text-emerald-400">
                  <KeyRound className="h-3 w-3" /> Configured
                </span>
              )}
            </label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={provider.has_api_key ? 'Enter new key to replace' : 'Paste API key (optional)'}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs outline-none focus:border-[var(--dx-primary)]"
            />
          </div>
        )}
      </div>

      {testResult && (
        <div
          className={`rounded-lg border px-3 py-2 text-xs ${
            testResult.ok
              ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
              : 'border-red-500/30 bg-red-500/10 text-red-400'
          }`}
        >
          {testResult.message}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => mutation.mutate()}
          disabled={mutation.isPending}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-3.5 py-2 text-xs font-medium text-white transition disabled:opacity-60"
        >
          {saved ? <Check className="h-3.5 w-3.5" /> : <Save className="h-3.5 w-3.5" />}
          {saved ? 'Saved' : mutation.isPending ? 'Saving...' : 'Save Configuration'}
        </button>
        <button
          type="button"
          onClick={() => testMutation.mutate()}
          disabled={testMutation.isPending}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--dx-border-strong)] px-3 py-2 text-xs font-medium hover:bg-[var(--dx-surface-hover)] transition disabled:opacity-60"
        >
          <PlugZap className="h-3.5 w-3.5" />
          {testMutation.isPending ? 'Testing...' : 'Test Connection'}
        </button>
      </div>
    </div>
  );
}

export function ModelsPage() {
  const { data: providers, isLoading } = useQuery({
    queryKey: ['providers'],
    queryFn: () => api.listProviders(),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">AI Models & Providers</h1>
        <p className="text-sm text-[var(--dx-muted)]">
          Each provider is optional. Free options include Google Gemini (free tier), Edge TTS (built-in), Groq, OpenRouter, and local Ollama/ComfyUI.
        </p>
      </div>
      {isLoading ? (
        <div className="text-sm text-[var(--dx-muted)]">Loading providers...</div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {providers?.map((p) => (
            <ProviderCard key={p.id} provider={p} />
          ))}
        </div>
      )}
    </div>
  );
}
