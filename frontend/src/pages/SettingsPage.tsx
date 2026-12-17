import { KeyRound, Moon, Save, ShieldCheck, Sun, Trash2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api, ApiError } from '../api/client';
import { useThemeStore } from '../store/themeStore';
import type { ProviderConfig } from '../types';

export function SettingsPage() {
  const { theme, setTheme } = useThemeStore();
  const [providers, setProviders] = useState<ProviderConfig[]>([]);
  const [apiKeys, setApiKeys] = useState<Record<string, string>>({ gemini: '', openai: '' });
  const [models, setModels] = useState<Record<string, string>>({
    gemini: 'gemini-2.5-flash',
    openai: 'gpt-4o-mini',
  });
  const [baseUrl, setBaseUrl] = useState('');
  const [saving, setSaving] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  const load = async () => {
    const list = await api.settings.listProviders();
    setProviders(list);
    const nextModels: Record<string, string> = {};
    for (const p of list) {
      nextModels[p.provider] = p.model_name;
      if (p.provider === 'openai') setBaseUrl(p.base_url || '');
    }
    setModels(nextModels);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const handleSaveProvider = async (provider: 'gemini' | 'openai', makeDefault: boolean) => {
    setSaving(provider);
    setNotice('');
    setError('');
    try {
      await api.settings.upsertProvider({
        provider,
        model_name: models[provider] || (provider === 'gemini' ? 'gemini-2.5-flash' : 'gpt-4o-mini'),
        api_key: apiKeys[provider] ? apiKeys[provider] : undefined,
        base_url: provider === 'openai' ? baseUrl : '',
        is_default: makeDefault,
      });
      setApiKeys((prev) => ({ ...prev, [provider]: '' }));
      setNotice(`Saved encrypted configuration for ${provider.toUpperCase()}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to save provider settings');
    } finally {
      setSaving(null);
    }
  };

  const handleRemoveKey = async (provider: 'gemini' | 'openai') => {
    await api.settings.deleteProviderKey(provider);
    setNotice(`Removed stored key for ${provider.toUpperCase()}.`);
    await load();
  };

  return (
    <div className="space-y-8 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
          Workspace Settings
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Manage LLM provider adapters, encrypted API credentials, and interface preferences.
        </p>
      </div>

      {notice && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-500">
          {notice}
        </div>
      )}
      {error && (
        <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-xs text-rose-500">
          {error}
        </div>
      )}

      {/* LLM Providers */}
      <section className="space-y-4">
        <div className="flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-indigo-500" />
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500">
            LLM Provider Adapters
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {providers.map((cfg) => (
            <div
              key={cfg.provider}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-4"
            >
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-base font-semibold uppercase">{cfg.provider}</h3>
                  <p className="text-xs text-slate-500">
                    {cfg.has_api_key
                      ? cfg.using_server_env
                        ? `Using server .env key (${cfg.key_hint})`
                        : `Stored key: ${cfg.key_hint}`
                      : 'No API key configured'}
                  </p>
                </div>
                {cfg.is_default && (
                  <span className="px-2 py-0.5 rounded-full bg-indigo-500/10 text-indigo-500 border border-indigo-500/20 text-[11px] font-medium">
                    Default
                  </span>
                )}
              </div>

              <div>
                <label className="block text-xs font-medium mb-1">Model Name</label>
                <input
                  type="text"
                  value={models[cfg.provider] || ''}
                  onChange={(e) =>
                    setModels((prev) => ({ ...prev, [cfg.provider]: e.target.value }))
                  }
                  className="w-full text-xs font-mono rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2"
                />
              </div>

              <div>
                <label className="block text-xs font-medium mb-1">
                  API Key {cfg.has_api_key ? '(leave blank to keep existing)' : ''}
                </label>
                <input
                  type="password"
                  value={apiKeys[cfg.provider] || ''}
                  onChange={(e) =>
                    setApiKeys((prev) => ({ ...prev, [cfg.provider]: e.target.value }))
                  }
                  placeholder={cfg.provider === 'gemini' ? 'AIza...' : 'sk-...'}
                  className="w-full text-xs font-mono rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2"
                />
              </div>

              {cfg.provider === 'openai' && (
                <div>
                  <label className="block text-xs font-medium mb-1">
                    Custom Base URL (optional, for OpenAI-compatible endpoints)
                  </label>
                  <input
                    type="text"
                    value={baseUrl}
                    onChange={(e) => setBaseUrl(e.target.value)}
                    placeholder="https://api.openai.com/v1"
                    className="w-full text-xs font-mono rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2"
                  />
                </div>
              )}

              <div className="flex items-center justify-between gap-2 pt-2">
                <button
                  onClick={() => handleSaveProvider(cfg.provider, true)}
                  disabled={saving === cfg.provider}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium"
                >
                  <Save className="w-3.5 h-3.5" />
                  Save & Set Default
                </button>
                {cfg.has_api_key && !cfg.using_server_env && (
                  <button
                    onClick={() => handleRemoveKey(cfg.provider)}
                    className="inline-flex items-center gap-1 px-2.5 py-2 rounded-lg text-xs text-rose-500 hover:bg-rose-500/10"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    Clear Key
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Theme & Security */}
      <section className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-3">
          <h3 className="text-sm font-semibold">Appearance</h3>
          <p className="text-xs text-slate-500">Switch between dark and light developer themes.</p>
          <div className="flex gap-2">
            <button
              onClick={() => setTheme('dark')}
              className={`flex-1 flex items-center justify-center gap-2 py-2.5 rounded-lg border text-xs font-medium ${
                theme === 'dark'
                  ? 'border-indigo-500 bg-indigo-500/10 text-indigo-400'
                  : 'border-slate-200 dark:border-slate-700'
              }`}
            >
              <Moon className="w-4 h-4" /> Dark
            </button>
            <button
              onClick={() => setTheme('light')}
              className={`flex-1 flex items-center justify-center gap-2 py-2.5 rounded-lg border text-xs font-medium ${
                theme === 'light'
                  ? 'border-indigo-500 bg-indigo-500/10 text-indigo-600'
                  : 'border-slate-200 dark:border-slate-700'
              }`}
            >
              <Sun className="w-4 h-4" /> Light
            </button>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-5 space-y-2">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-emerald-500" />
            <h3 className="text-sm font-semibold">Security Posture</h3>
          </div>
          <ul className="text-xs text-slate-500 dark:text-slate-400 space-y-1.5 list-disc pl-4">
            <li>API keys are Fernet-encrypted at rest and never returned to browser clients.</li>
            <li>JWT bearer tokens support server-side revocation on logout.</li>
            <li>Web fetch tools enforce SSRF blocking against private and loopback networks.</li>
          </ul>
        </div>
      </section>
    </div>
  );
}
