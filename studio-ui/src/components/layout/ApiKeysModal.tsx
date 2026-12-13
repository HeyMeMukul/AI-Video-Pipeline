import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { useStudioStore } from '../../store/useStudioStore';
import { KeyRound, X, Check, Eye, EyeOff, ShieldCheck, AlertTriangle, Trash2 } from 'lucide-react';
import { cn } from '../ui/cn';

interface KeyMeta {
  env_var: string;
  label: string;
  category: 'video' | 'llm';
  note: string;
  placeholder: string;
  configured: boolean;
  masked: string;
}

export const ApiKeysModal: React.FC = () => {
  const isOpen = useStudioStore((s) => s.apiKeysModalOpen);
  const setOpen = useStudioStore((s) => s.setApiKeysModalOpen);
  const demoMode = useStudioStore((s) => s.demoMode);
  const fetchSystemStatus = useStudioStore((s) => s.fetchSystemStatus);

  const [keys, setKeys] = useState<KeyMeta[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setNotice(null);
    setDrafts({});
    if (demoMode) return;
    setLoading(true);
    fetch('/api/system/keys')
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((data) => {
        setKeys(Array.isArray(data?.keys) ? data.keys : []);
        setLoading(false);
      })
      .catch((err) => {
        setNotice({ kind: 'err', text: `Could not load key status: ${err}` });
        setLoading(false);
      });
  }, [isOpen, demoMode]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (demoMode) return;
    const updates: Record<string, string> = {};
    for (const [k, v] of Object.entries(drafts)) {
      if (v !== undefined) updates[k] = v;
    }
    if (Object.keys(updates).length === 0) {
      setOpen(false);
      return;
    }
    setSaving(true);
    setNotice(null);
    try {
      const res = await fetch('/api/system/keys', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ keys: updates }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err?.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setKeys(Array.isArray(data?.keys) ? data.keys : []);
      setDrafts({});
      await fetchSystemStatus();
      setNotice({ kind: 'ok', text: 'Saved to local .env and activated immediately (never committed).' });
    } catch (err) {
      setNotice({ kind: 'err', text: `Failed to save keys: ${err}` });
    } finally {
      setSaving(false);
    }
  };

  const handleClearKey = async (envVar: string) => {
    if (demoMode) return;
    setSaving(true);
    setNotice(null);
    try {
      const res = await fetch('/api/system/keys', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ keys: { [envVar]: '' } }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setKeys(Array.isArray(data?.keys) ? data.keys : []);
      setDrafts((d) => {
        const next = { ...d };
        delete next[envVar];
        return next;
      });
      await fetchSystemStatus();
      setNotice({ kind: 'ok', text: `Cleared ${envVar} from .env.` });
    } catch (err) {
      setNotice({ kind: 'err', text: `Could not clear ${envVar}: ${err}` });
    } finally {
      setSaving(false);
    }
  };

  const videoKeys = keys.filter((k) => k.category === 'video');
  const llmKeys = keys.filter((k) => k.category === 'llm');

  const renderGroup = (title: string, subtitle: string, group: KeyMeta[]) => (
    <div className="space-y-2.5">
      <div>
        <h3 className="text-[13px] font-semibold text-cinema-paper">{title}</h3>
        <p className="text-[12px] text-cinema-faint">{subtitle}</p>
      </div>
      <div className="space-y-2">
        {group.map((item) => {
          const val = drafts[item.env_var] ?? '';
          const show = Boolean(revealed[item.env_var]);
          return (
            <div key={item.env_var} className="p-3 rounded-xl bg-cinema-surface border border-white/[0.08] space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-[13px] font-medium text-cinema-paper">{item.label}</span>
                    <code className="text-[11px] font-mono text-cinema-gold/90 bg-cinema-gold/10 px-1.5 py-0.5 rounded">
                      {item.env_var}
                    </code>
                  </div>
                  <p className="text-[11.5px] text-cinema-faint mt-0.5">{item.note}</p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <span
                    className={cn(
                      'text-[11px] font-mono px-2 py-0.5 rounded-full border',
                      item.configured
                        ? 'bg-emerald-500/15 border-emerald-500/35 text-emerald-400'
                        : 'bg-white/[0.04] border-white/10 text-cinema-faint'
                    )}
                  >
                    {item.configured ? `Set · ${item.masked}` : 'Not set'}
                  </span>
                  {item.configured && (
                    <button
                      type="button"
                      onClick={() => handleClearKey(item.env_var)}
                      disabled={saving}
                      title={`Remove ${item.env_var}`}
                      className="p-1 rounded text-cinema-faint hover:text-cinema-error hover:bg-white/[0.05] transition-colors"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>

              <div className="relative flex items-center">
                <input
                  type={show ? 'text' : 'password'}
                  autoComplete="off"
                  spellCheck={false}
                  value={val}
                  onChange={(e) => setDrafts((d) => ({ ...d, [item.env_var]: e.target.value }))}
                  placeholder={item.configured ? `Leave blank to keep ${item.masked}, or paste new key…` : item.placeholder}
                  className="surface-input w-full px-3 py-1.5 pr-9 text-[12.5px] font-mono"
                />
                <button
                  type="button"
                  onClick={() => setRevealed((r) => ({ ...r, [item.env_var]: !show }))}
                  className="absolute right-2.5 text-cinema-faint hover:text-cinema-paper"
                  aria-label={show ? 'Hide key' : 'Show key'}
                >
                  {show ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-[100] bg-black/75 backdrop-blur-md flex items-center justify-center p-4"
          onClick={() => setOpen(false)}
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: 10 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: 10 }}
            transition={{ duration: 0.16 }}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-2xl max-h-[85vh] bg-cinema-base border border-white/15 rounded-2xl shadow-2xl flex flex-col overflow-hidden"
          >
            <div className="px-5 py-4 border-b border-white/[0.08] flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <span className="w-8 h-8 rounded-lg bg-cinema-gold/15 border border-cinema-gold/35 flex items-center justify-center text-cinema-gold">
                  <KeyRound className="w-4 h-4" />
                </span>
                <div>
                  <h2 className="text-[16px] font-playfair font-bold text-cinema-paper">Provider API Keys</h2>
                  <p className="text-[12px] text-cinema-faint">Stored locally in gitignored .env — never exposed or committed</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="p-1.5 rounded-lg text-cinema-faint hover:text-cinema-paper hover:bg-white/[0.06]"
                aria-label="Close API Keys dialog"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSave} className="flex-1 overflow-y-auto p-5 space-y-5">
              {demoMode ? (
                <div className="p-4 rounded-xl bg-amber-950/35 border border-amber-500/35 space-y-2 text-[13px]">
                  <div className="flex items-center gap-2 font-semibold text-amber-300">
                    <AlertTriangle className="w-4 h-4 shrink-0" />
                    <span>Static GitHub Pages Preview</span>
                  </div>
                  <p className="text-cinema-mist leading-relaxed">
                    GitHub Pages hosts the frontend only — there is no backend server here to hold secrets or run FFmpeg/agents.
                    Clone the repo and start the local studio to save keys into <code className="text-cinema-gold">.env</code> and render real films:
                  </p>
                  <pre className="p-2.5 rounded-lg bg-black/60 border border-white/10 font-mono text-[11.5px] text-cinema-gold overflow-x-auto">
                    python3 scripts/agy.py serve --port 8002
                  </pre>
                </div>
              ) : loading ? (
                <p className="text-[13px] text-cinema-faint py-8 text-center">Reading local .env configuration…</p>
              ) : (
                <>
                  {notice && (
                    <div
                      className={cn(
                        'p-3 rounded-xl border text-[12.5px] flex items-center gap-2',
                        notice.kind === 'ok'
                          ? 'bg-emerald-950/35 border-emerald-500/35 text-emerald-300'
                          : 'bg-red-950/35 border-cinema-error/40 text-cinema-error'
                      )}
                    >
                      {notice.kind === 'ok' ? <ShieldCheck className="w-4 h-4 shrink-0" /> : <AlertTriangle className="w-4 h-4 shrink-0" />}
                      <span>{notice.text}</span>
                    </div>
                  )}

                  {renderGroup(
                    'Paid Video Providers (required for video clips)',
                    'Paid only by design — add at least one active provider key to render MP4 clips.',
                    videoKeys
                  )}

                  {renderGroup(
                    'LLM Routing Providers (story, bibles & prompts)',
                    'Auto-detected in priority order alongside GOOGLE_API_KEY.',
                    llmKeys
                  )}
                </>
              )}

              <div className="pt-2 border-t border-white/[0.08] flex items-center justify-between gap-3">
                <span className="text-[11.5px] text-cinema-faint flex items-center gap-1.5">
                  <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
                  Masked in UI · written only to local .env
                </span>
                <div className="flex items-center gap-2">
                  <button type="button" onClick={() => setOpen(false)} className="btn-ghost px-3.5 py-1.5 text-[13px]">
                    Close
                  </button>
                  {!demoMode && (
                    <button type="submit" disabled={saving || loading} className="btn-gold px-4 py-1.5 text-[13px]">
                      <Check className="w-3.5 h-3.5" />
                      <span>{saving ? 'Saving…' : 'Save to .env'}</span>
                    </button>
                  )}
                </div>
              </div>
            </form>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
