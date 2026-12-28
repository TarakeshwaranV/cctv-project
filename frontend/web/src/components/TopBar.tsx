import {
  Cpu,
  Moon,
  Plus,
  Radio,
  Settings,
  Sun,
  Volume2,
  VolumeX,
  Wifi,
  WifiOff,
} from "lucide-react";
import type { LLMProviderUsed, TelemetrySnapshot } from "../types/schemas";
import type { ThemeMode } from "../lib/settings";
import { PROVIDER_META } from "../lib/format";

interface TopBarProps {
  title: string;
  useMock: boolean;
  onToggleMock: () => void;
  wsConnected: boolean;
  audioEnabled: boolean;
  onToggleAudio: () => void;
  theme: ThemeMode;
  onToggleTheme: () => void;
  onOpenSettings: () => void;
  telemetry: TelemetrySnapshot;
  provider: LLMProviderUsed;
  onOpenAddCamera: () => void;
  apiError?: string | null;
}

export function TopBar({
  title,
  useMock,
  onToggleMock,
  wsConnected,
  audioEnabled,
  onToggleAudio,
  theme,
  onToggleTheme,
  onOpenSettings,
  telemetry,
  provider,
  onOpenAddCamera,
  apiError,
}: TopBarProps) {
  const pMeta = PROVIDER_META[provider] ?? PROVIDER_META.local_offline;
  const vramPct =
    telemetry.vram_total_mb > 0
      ? Math.min(100, (telemetry.vram_used_mb / telemetry.vram_total_mb) * 100)
      : 0;

  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-2 border-b border-ops-border bg-ops-panel/90 glass-panel px-3 lg:px-4">
      <div className="flex min-w-0 items-center gap-2.5">
        <h1 className="truncate text-sm font-bold tracking-tight text-ops-text sm:text-[15px]">
          {title}
        </h1>
        {apiError && !useMock && (
          <span
            title={apiError}
            className="hidden truncate rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-medium text-amber-400 xl:inline-flex"
          >
            Backend offline
          </span>
        )}
      </div>

      <div className="flex items-center gap-1.5">
        {/* Mock / Live mode toggle */}
        <button
          onClick={onToggleMock}
          title="Toggle between Mock dataset and live FastAPI backend"
          className={`inline-flex items-center gap-1 rounded-full border px-2 py-1 font-mono text-[10px] font-bold transition ${
            useMock
              ? "border-amber-500/45 bg-amber-500/15 text-amber-400 hover:bg-amber-500/25"
              : "border-emerald-500/45 bg-emerald-500/15 text-emerald-400 hover:bg-emerald-500/25"
          }`}
        >
          <Radio className="h-3 w-3" />
          {useMock ? "MOCK" : "LIVE"}
        </button>

        {/* WS status pill */}
        <div
          className={`hidden items-center gap-1 rounded-full border px-2 py-1 font-mono text-[10px] font-semibold sm:inline-flex ${
            useMock
              ? "border-ops-border bg-ops-card text-ops-muted"
              : wsConnected
                ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-400"
                : "border-red-500/40 bg-red-500/15 text-red-400"
          }`}
        >
          {wsConnected || useMock ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
          {useMock ? "SIM" : wsConnected ? "1Hz" : "OFF"}
        </div>

        {/* Active VLM Provider */}
        <div
          className={`hidden items-center rounded-full border px-2 py-1 font-mono text-[10px] font-bold md:inline-flex ${pMeta.style}`}
        >
          {pMeta.label}
        </div>

        {/* VRAM pill */}
        <div className="hidden items-center gap-1.5 rounded-full border border-ops-border bg-ops-card px-2 py-1 font-mono text-[10px] text-ops-muted xl:inline-flex">
          <Cpu className="h-3 w-3 text-ops-accent" />
          <span className="text-ops-text">{telemetry.vram_used_mb.toFixed(0)}</span>
          <span>/ {telemetry.vram_total_mb.toFixed(0)}MB ({vramPct.toFixed(0)}%)</span>
        </div>

        {/* Theme switcher */}
        <button
          onClick={onToggleTheme}
          title={theme === "dark" ? "Switch to Slate Light theme" : "Switch to Dark Ops theme"}
          className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-ops-border bg-ops-card text-ops-muted transition hover:border-cyan-500/40 hover:text-ops-text"
        >
          {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
        </button>

        {/* Audio alert toggle */}
        <button
          onClick={onToggleAudio}
          title={audioEnabled ? "Mute alert chimes" : "Enable alert chimes"}
          className={`inline-flex h-8 w-8 items-center justify-center rounded-lg border transition ${
            audioEnabled
              ? "border-cyan-500/45 bg-cyan-500/15 text-ops-accent"
              : "border-ops-border bg-ops-card text-ops-muted hover:text-ops-text"
          }`}
        >
          {audioEnabled ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
        </button>

        {/* Settings button */}
        <button
          onClick={onOpenSettings}
          title="Console settings & thresholds"
          className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-ops-border bg-ops-card text-ops-muted transition hover:border-cyan-500/40 hover:text-ops-text"
        >
          <Settings className="h-3.5 w-3.5" />
        </button>

        {/* Add Camera CTA */}
        <button
          onClick={onOpenAddCamera}
          className="inline-flex h-8 items-center gap-1 rounded-lg bg-cyan-500 px-2.5 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400"
        >
          <Plus className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Add Cam</span>
        </button>
      </div>
    </header>
  );
}
