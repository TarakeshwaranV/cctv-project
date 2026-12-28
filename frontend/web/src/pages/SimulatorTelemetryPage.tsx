import { useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  Ban,
  Cpu,
  Flame,
  Gauge,
  RotateCcw,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import type { SimulatorEventType, TelemetrySnapshot } from "../types/schemas";
import { PROVIDER_META } from "../lib/format";

interface SimulatorTelemetryPageProps {
  telemetry: TelemetrySnapshot;
  telemetryHistory: { time: string; fps: number; vramPct: number }[];
  useMock: boolean;
  onInjectEvent: (eventType: SimulatorEventType, intensity: number) => Promise<void>;
}

const SCENARIOS: {
  id: SimulatorEventType;
  label: string;
  desc: string;
  icon: typeof Flame;
  style: string;
}[] = [
  {
    id: "surge",
    label: "Inject Crowd Surge",
    desc: "Spike density ρ & turbulence τ_flow above CPI 80",
    icon: TrendingUp,
    style: "border-orange-500/40 bg-orange-500/15 text-orange-200 hover:bg-orange-500/25",
  },
  {
    id: "block_exit",
    label: "Block Exit Gate",
    desc: "Trigger exit bottleneck & dwell timer alert",
    icon: Ban,
    style: "border-amber-500/40 bg-amber-500/15 text-amber-200 hover:bg-amber-500/25",
  },
  {
    id: "fire",
    label: "Start Fire & Smoke",
    desc: "Emit k-of-N confirmed flame + early smoke event",
    icon: Flame,
    style: "border-red-500/45 bg-red-500/15 text-red-200 hover:bg-red-500/25",
  },
  {
    id: "reset",
    label: "Reset to Normal",
    desc: "Clear simulated hazards and stabilize CPI baseline",
    icon: RotateCcw,
    style: "border-emerald-500/40 bg-emerald-500/15 text-emerald-200 hover:bg-emerald-500/25",
  },
];

export function SimulatorTelemetryPage({
  telemetry,
  telemetryHistory,
  useMock,
  onInjectEvent,
}: SimulatorTelemetryPageProps) {
  const [intensity, setIntensity] = useState(0.8);
  const [lastTriggered, setLastTriggered] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const vramPct =
    telemetry.vram_total_mb > 0
      ? Math.min(100, (telemetry.vram_used_mb / telemetry.vram_total_mb) * 100)
      : 0;

  const trigger = async (eventType: SimulatorEventType) => {
    setBusy(true);
    try {
      await onInjectEvent(eventType, intensity);
      setLastTriggered(
        `${eventType.toUpperCase()} injected @ ${(intensity * 100).toFixed(0)}% (${
          useMock ? "simulated locally" : "POST /api/simulator/inject"
        })`
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* KPI telemetry strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-2xl border border-ops-border bg-ops-panel p-4">
          <div className="mb-1 flex items-center gap-1.5 text-[11px] text-ops-muted">
            <Gauge className="h-3.5 w-3.5 text-cyan-400" />
            Throughput
          </div>
          <div className="font-mono text-2xl font-bold text-ops-text">
            {telemetry.avg_fps.toFixed(1)}{" "}
            <span className="text-xs font-normal text-ops-muted">FPS</span>
          </div>
          <div className="mt-1 font-mono text-[10px] text-ops-subtle">
            Latency: {telemetry.avg_latency_ms.toFixed(1)} ms
          </div>
        </div>

        <div className="rounded-2xl border border-ops-border bg-ops-panel p-4">
          <div className="mb-1 flex items-center gap-1.5 text-[11px] text-ops-muted">
            <Cpu className="h-3.5 w-3.5 text-indigo-400" />
            GPU VRAM Usage
          </div>
          <div className="font-mono text-2xl font-bold text-ops-text">
            {telemetry.vram_used_mb.toFixed(0)}{" "}
            <span className="text-xs font-normal text-ops-muted">MB</span>
          </div>
          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-ops-border/70">
            <div
              className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-indigo-500 transition-all duration-500"
              style={{ width: `${vramPct}%` }}
            />
          </div>
          <div className="mt-1 font-mono text-[10px] text-ops-subtle">
            {vramPct.toFixed(1)}% of {telemetry.vram_total_mb.toFixed(0)} MB
          </div>
        </div>

        <div className="rounded-2xl border border-ops-border bg-ops-panel p-4">
          <div className="mb-1 flex items-center gap-1.5 text-[11px] text-ops-muted">
            <Activity className="h-3.5 w-3.5 text-amber-400" />
            Host Compute
          </div>
          <div className="font-mono text-2xl font-bold text-ops-text">
            {telemetry.cpu_percent.toFixed(1)}
            <span className="text-xs font-normal text-ops-muted">% CPU</span>
          </div>
          <div className="mt-1 font-mono text-[10px] text-ops-subtle">
            RAM: {telemetry.ram_used_mb.toFixed(0)} MB ·{" "}
            {telemetry.total_frames_processed.toLocaleString()} frames
          </div>
        </div>

        <div className="rounded-2xl border border-emerald-500/35 bg-gradient-to-br from-emerald-500/10 to-ops-panel p-4">
          <div className="mb-1 flex items-center justify-between text-[11px] text-emerald-300">
            <span className="inline-flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5" />
              API Calls Saved
            </span>
            <span
              className={`rounded-full border px-1.5 py-0.5 font-mono text-[9px] font-semibold ${
                PROVIDER_META[telemetry.active_provider].style
              }`}
            >
              {PROVIDER_META[telemetry.active_provider].label}
            </span>
          </div>
          <div className="font-mono text-2xl font-bold text-emerald-300">
            {telemetry.api_calls_saved_percent.toFixed(1)}%
          </div>
          <div className="mt-1 font-mono text-[10px] text-emerald-200/70">
            {telemetry.cloud_vlm_calls_avoided.toLocaleString()} local ·{" "}
            {telemetry.cloud_vlm_calls_made} cloud
          </div>
        </div>
      </div>

      {/* Simulator control panel */}
      <div className="rounded-2xl border border-ops-border bg-ops-panel p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-ops-muted">
              Synthetic Disaster & Crowd Crush Simulator
            </h2>
            <p className="text-[11px] text-ops-subtle">
              Trigger live scenarios on <code className="font-mono text-cyan-300">sim-01</code> to
              stress-test CPI thresholds, alert feeds, and playbooks.
            </p>
          </div>
          <label className="flex items-center gap-3 rounded-xl border border-ops-border bg-ops-card px-3.5 py-2 text-xs text-ops-muted">
            <span>Intensity</span>
            <input
              type="range"
              min="0.1"
              max="1.0"
              step="0.1"
              value={intensity}
              onChange={(e) => setIntensity(Number(e.target.value))}
              className="w-28 accent-cyan-500"
            />
            <span className="w-9 font-mono text-cyan-300">
              {(intensity * 100).toFixed(0)}%
            </span>
          </label>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {SCENARIOS.map(({ id, label, desc, icon: Icon, style }) => (
            <button
              key={id}
              disabled={busy}
              onClick={() => void trigger(id)}
              className={`rounded-xl border p-4 text-left transition disabled:opacity-50 ${style}`}
            >
              <Icon className="mb-2 h-5 w-5" />
              <div className="text-xs font-semibold">{label}</div>
              <p className="mt-1 text-[11px] opacity-80">{desc}</p>
            </button>
          ))}
        </div>

        {lastTriggered && (
          <div className="mt-3 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-2 font-mono text-[11px] text-cyan-200">
            {lastTriggered}
          </div>
        )}
      </div>

      {/* Live rolling chart */}
      <div className="rounded-2xl border border-ops-border bg-ops-panel p-5">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-ops-muted">
              Live Pipeline Telemetry ({telemetry.gpu_name})
            </h3>
            <p className="text-[11px] text-ops-subtle">Rolling FPS & VRAM utilization %</p>
          </div>
        </div>
        <div className="h-56 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={telemetryHistory}
              margin={{ top: 8, right: 12, left: -20, bottom: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#1d2c47" />
              <XAxis
                dataKey="time"
                tick={{ fill: "#64748b", fontSize: 10 }}
                axisLine={{ stroke: "#1d2c47" }}
              />
              <YAxis
                tick={{ fill: "#64748b", fontSize: 10 }}
                axisLine={{ stroke: "#1d2c47" }}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0c1322",
                  borderColor: "#1d2c47",
                  borderRadius: "10px",
                  fontSize: "11px",
                }}
              />
              <Line
                type="monotone"
                dataKey="fps"
                name="Avg FPS"
                stroke="#06b6d4"
                strokeWidth={2}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey="vramPct"
                name="VRAM %"
                stroke="#a855f7"
                strokeWidth={2}
                dot={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
