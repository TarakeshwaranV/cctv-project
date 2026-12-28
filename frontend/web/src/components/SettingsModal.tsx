import { useState } from "react";
import { Moon, RotateCcw, Save, Sliders, Sun, X } from "lucide-react";
import { DEFAULT_SETTINGS, type AppSettings } from "../lib/settings";

interface SettingsModalProps {
  open: boolean;
  settings: AppSettings;
  onSave: (next: AppSettings) => void;
  onClose: () => void;
}

export function SettingsModal({ open, settings, onSave, onClose }: SettingsModalProps) {
  const [draft, setDraft] = useState<AppSettings>(settings);

  if (!open) return null;

  const update = <K extends keyof AppSettings>(key: K, val: AppSettings[K]) =>
    setDraft((prev) => ({ ...prev, [key]: val }));

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    onSave({
      ...draft,
      apiBaseUrl: draft.apiBaseUrl.trim().replace(/\/$/, "") || DEFAULT_SETTINGS.apiBaseUrl,
      wsUrl: draft.wsUrl.trim() || DEFAULT_SETTINGS.wsUrl,
    });
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-2xl border border-ops-border bg-ops-panel shadow-2xl">
        <div className="flex items-center justify-between border-b border-ops-border px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-ops-accent" />
            <div>
              <h2 className="text-sm font-semibold text-ops-text">
                Console Settings & Thresholds
              </h2>
              <p className="text-[10px] text-ops-subtle">
                Saved locally in browser · applies live to UI
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-ops-muted hover:bg-ops-hover hover:text-ops-text"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSave} className="space-y-4 p-5 text-xs">
          {/* Theme & Density */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <span className="mb-1.5 block text-[11px] font-medium text-ops-muted">
                Theme
              </span>
              <div className="grid grid-cols-2 gap-1.5">
                <button
                  type="button"
                  onClick={() => update("theme", "dark")}
                  className={`inline-flex items-center justify-center gap-1.5 rounded-lg border px-2.5 py-2 font-medium transition ${
                    draft.theme === "dark"
                      ? "border-cyan-500/50 bg-cyan-500/15 text-ops-text"
                      : "border-ops-border bg-ops-card text-ops-muted"
                  }`}
                >
                  <Moon className="h-3.5 w-3.5" />
                  Dark Ops
                </button>
                <button
                  type="button"
                  onClick={() => update("theme", "light")}
                  className={`inline-flex items-center justify-center gap-1.5 rounded-lg border px-2.5 py-2 font-medium transition ${
                    draft.theme === "light"
                      ? "border-cyan-500/50 bg-cyan-500/15 text-ops-text"
                      : "border-ops-border bg-ops-card text-ops-muted"
                  }`}
                >
                  <Sun className="h-3.5 w-3.5" />
                  Slate Light
                </button>
              </div>
            </div>

            <div>
              <span className="mb-1.5 block text-[11px] font-medium text-ops-muted">
                Layout Density
              </span>
              <div className="grid grid-cols-2 gap-1.5">
                {(["compact", "comfortable"] as const).map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => update("density", d)}
                    className={`rounded-lg border px-2.5 py-2 capitalize font-medium transition ${
                      draft.density === d
                        ? "border-cyan-500/50 bg-cyan-500/15 text-ops-text"
                        : "border-ops-border bg-ops-card text-ops-muted"
                    }`}
                  >
                    {d}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* API Endpoints */}
          <div className="space-y-2.5 rounded-xl border border-ops-border bg-ops-card p-3.5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted">
              Backend Endpoints (Live Mode)
            </div>
            <label className="block">
              <span className="mb-1 block text-[10px] text-ops-subtle">REST API Base URL</span>
              <input
                value={draft.apiBaseUrl}
                onChange={(e) => update("apiBaseUrl", e.target.value)}
                className="w-full rounded-lg border border-ops-border bg-ops-panel px-3 py-1.5 font-mono text-[11px] text-ops-text outline-none focus:border-cyan-500"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[10px] text-ops-subtle">WebSocket URL</span>
              <input
                value={draft.wsUrl}
                onChange={(e) => update("wsUrl", e.target.value)}
                className="w-full rounded-lg border border-ops-border bg-ops-panel px-3 py-1.5 font-mono text-[11px] text-ops-text outline-none focus:border-cyan-500"
              />
            </label>
          </div>

          {/* CPI Thresholds */}
          <div className="space-y-2.5 rounded-xl border border-ops-border bg-ops-card p-3.5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-ops-muted">
              CPI Risk Band Thresholds
            </div>
            <div className="grid grid-cols-3 gap-2.5">
              <label className="block">
                <span className="mb-1 block text-[10px] text-amber-400">WARN ≥</span>
                <input
                  type="number"
                  min={10}
                  max={60}
                  value={draft.cpiWarn}
                  onChange={(e) => update("cpiWarn", Number(e.target.value))}
                  className="w-full rounded-lg border border-ops-border bg-ops-panel px-2.5 py-1.5 font-mono text-xs text-ops-text outline-none focus:border-amber-500"
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-[10px] text-orange-400">HIGH ≥</span>
                <input
                  type="number"
                  min={40}
                  max={85}
                  value={draft.cpiHigh}
                  onChange={(e) => update("cpiHigh", Number(e.target.value))}
                  className="w-full rounded-lg border border-ops-border bg-ops-panel px-2.5 py-1.5 font-mono text-xs text-ops-text outline-none focus:border-orange-500"
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-[10px] text-red-400">CRITICAL ≥</span>
                <input
                  type="number"
                  min={60}
                  max={99}
                  value={draft.cpiCritical}
                  onChange={(e) => update("cpiCritical", Number(e.target.value))}
                  className="w-full rounded-lg border border-ops-border bg-ops-panel px-2.5 py-1.5 font-mono text-xs text-ops-text outline-none focus:border-red-500"
                />
              </label>
            </div>
          </div>

          {/* Toggles */}
          <div className="flex flex-wrap gap-4 px-1">
            <label className="inline-flex cursor-pointer items-center gap-2 text-ops-muted">
              <input
                type="checkbox"
                checked={draft.autoDismissToasts}
                onChange={(e) => update("autoDismissToasts", e.target.checked)}
                className="accent-cyan-500"
              />
              Auto-dismiss alert toasts
            </label>
            <label className="inline-flex cursor-pointer items-center gap-2 text-ops-muted">
              <input
                type="checkbox"
                checked={draft.showSpilloverMap}
                onChange={(e) => update("showSpilloverMap", e.target.checked)}
                className="accent-cyan-500"
              />
              Show spillover topology map
            </label>
          </div>

          <div className="flex items-center justify-between pt-2">
            <button
              type="button"
              onClick={() => setDraft(DEFAULT_SETTINGS)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-ops-border px-3 py-1.5 text-ops-muted hover:bg-ops-hover hover:text-ops-text"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Defaults
            </button>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-ops-border px-3.5 py-1.5 text-ops-muted hover:bg-ops-hover"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-4 py-1.5 font-semibold text-slate-950 hover:bg-cyan-400"
              >
                <Save className="h-3.5 w-3.5" />
                Save Changes
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
