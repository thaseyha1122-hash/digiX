import { useEffect, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Mic, ShieldCheck, Trash2, Volume2 } from 'lucide-react';
import { api } from '../lib/api';

export function VoiceStudioPage() {
  const queryClient = useQueryClient();
  const [text, setText] = useState('សួស្តី! ស្វាគមន៍មកកាន់ DigiX AI Studio។');
  const [voice, setVoice] = useState('km-KH-SreymomNeural');
  const [rate, setRate] = useState('+0%');
  const [pitch, setPitch] = useState('+0Hz');
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [lastFilename, setLastFilename] = useState('voiceover.mp3');
  const [profileName, setProfileName] = useState('');
  const [ownerName, setOwnerName] = useState('');
  const [consentChecked, setConsentChecked] = useState(false);

  const { data: voices } = useQuery({
    queryKey: ['voices'],
    queryFn: () => api.listVoices(),
  });
  const { data: profiles } = useQuery({
    queryKey: ['voice-profiles'],
    queryFn: () => api.listVoiceProfiles(),
  });

  const createProfileMutation = useMutation({
    mutationFn: () =>
      api.createVoiceProfile({
        name: profileName,
        language: 'km',
        consent_confirmed: consentChecked,
        consent_owner_name: ownerName,
      }),
    onSuccess: () => {
      setProfileName('');
      setOwnerName('');
      setConsentChecked(false);
      queryClient.invalidateQueries({ queryKey: ['voice-profiles'] });
    },
  });

  const deleteProfileMutation = useMutation({
    mutationFn: (id: string) => api.deleteVoiceProfile(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['voice-profiles'] }),
  });

  useEffect(() => {
    return () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  const synthMutation = useMutation({
    mutationFn: () => api.synthesizeVoice({ text, voice, rate, pitch }),
    onSuccess: async (res) => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      const blobUrl = await api.fetchMediaBlobUrl(res.asset.id);
      setAudioUrl(blobUrl);
      setLastFilename(res.asset.name);
      queryClient.invalidateQueries({ queryKey: ['media'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!text.trim()) return;
    synthMutation.mutate();
  }

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">AI Voice Studio</h1>
        <p className="text-sm text-[var(--dx-muted)]">
          100% free neural text-to-speech powered by Edge TTS — no API key required. Supports Khmer, English, and more.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4"
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="sm:col-span-1">
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Voice</label>
            <select
              value={voice}
              onChange={(e) => setVoice(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none focus:border-[var(--dx-primary)]"
            >
              {(voices ?? []).map((v) => (
                <option key={v.short_name} value={v.short_name}>
                  {v.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Speed</label>
            <select
              value={rate}
              onChange={(e) => setRate(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none focus:border-[var(--dx-primary)]"
            >
              <option value="-20%">-20% (Slower)</option>
              <option value="-10%">-10%</option>
              <option value="+0%">Normal (+0%)</option>
              <option value="+10%">+10%</option>
              <option value="+20%">+20% (Faster)</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Pitch</label>
            <select
              value={pitch}
              onChange={(e) => setPitch(e.target.value)}
              className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-sm outline-none focus:border-[var(--dx-primary)]"
            >
              <option value="-10Hz">-10Hz (Deeper)</option>
              <option value="+0Hz">Normal (+0Hz)</option>
              <option value="+10Hz">+10Hz (Higher)</option>
            </select>
          </div>
        </div>

        <div>
          <label className="block text-[11px] text-[var(--dx-muted)] mb-1">Script / Voiceover Text</label>
          <textarea
            rows={5}
            required
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Enter Khmer or English text to synthesize..."
            className="w-full rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] p-3 text-sm outline-none focus:border-[var(--dx-primary)]"
          />
        </div>

        {synthMutation.isError && (
          <p className="text-xs text-red-400">
            {synthMutation.error instanceof Error ? synthMutation.error.message : 'Synthesis failed'}
          </p>
        )}

        <button
          type="submit"
          disabled={synthMutation.isPending}
          className="inline-flex items-center gap-2 rounded-lg bg-[var(--dx-primary)] hover:bg-[var(--dx-primary-hover)] px-5 py-2.5 text-sm font-medium text-white transition disabled:opacity-60"
        >
          <Mic className="h-4 w-4" />
          {synthMutation.isPending ? 'Generating Voiceover...' : 'Generate Voiceover (Free)'}
        </button>
      </form>

      {audioUrl && (
        <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-medium">
              <Volume2 className="h-4 w-4 text-[var(--dx-secondary)]" />
              Generated Audio Preview
            </div>
            <a
              href={audioUrl}
              download={lastFilename}
              className="inline-flex items-center gap-1.5 text-xs text-[var(--dx-secondary)] hover:underline"
            >
              <Download className="h-3.5 w-3.5" /> Download MP3
            </a>
          </div>
          <audio controls src={audioUrl} className="w-full" />
        </div>
      )}

      {/* Authorized Voice Profiles & Consent Registry */}
      <div className="rounded-xl border border-[var(--dx-border)] bg-[var(--dx-surface)] p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
          Authorized Voice Profiles (Consent-Gated)
        </div>
        <p className="text-xs text-[var(--dx-muted)]">
          Voice cloning requires explicit permission from the voice owner. Consent records are stored with deletion controls.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (profileName.trim() && ownerName.trim() && consentChecked) createProfileMutation.mutate();
          }}
          className="grid grid-cols-1 gap-3 sm:grid-cols-2"
        >
          <input
            type="text"
            required
            placeholder="Profile name (e.g. Studio Narrator)"
            value={profileName}
            onChange={(e) => setProfileName(e.target.value)}
            className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs"
          />
          <input
            type="text"
            required
            placeholder="Voice owner full name"
            value={ownerName}
            onChange={(e) => setOwnerName(e.target.value)}
            className="rounded-lg border border-[var(--dx-border-strong)] bg-[var(--dx-bg)] px-3 py-2 text-xs"
          />
          <label className="sm:col-span-2 flex items-center gap-2 text-xs text-[var(--dx-muted)]">
            <input
              type="checkbox"
              required
              checked={consentChecked}
              onChange={(e) => setConsentChecked(e.target.checked)}
              className="accent-[var(--dx-primary)]"
            />
            I confirm explicit written permission from the voice owner to use this voice profile.
          </label>
          <button
            type="submit"
            disabled={!consentChecked || createProfileMutation.isPending}
            className="sm:col-span-2 justify-self-start rounded-lg border border-[var(--dx-border-strong)] px-4 py-2 text-xs font-medium hover:bg-[var(--dx-surface-hover)] disabled:opacity-50"
          >
            Register Authorized Voice Profile
          </button>
        </form>

        {profiles && profiles.length > 0 && (
          <div className="divide-y divide-[var(--dx-border)] pt-2">
            {profiles.map((p) => (
              <div key={p.id} className="flex items-center justify-between py-2.5 text-xs">
                <div>
                  <span className="font-medium text-[var(--dx-text)]">{p.name}</span>
                  <span className="ml-2 text-[var(--dx-muted)]">Owner: {p.consent_owner_name} · Consent verified</span>
                </div>
                <button
                  type="button"
                  onClick={() => deleteProfileMutation.mutate(p.id)}
                  className="rounded p-1 text-[var(--dx-muted)] hover:text-red-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
