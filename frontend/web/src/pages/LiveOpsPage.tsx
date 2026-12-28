import { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertOctagon,
  Camera,
  Droplets,
  Eye,
  EyeOff,
  Gauge,
  Grid2x2,
  Image as ImageIcon,
  Layers,
  Maximize2,
  ShieldAlert,
  Sparkles,
  Trash2,
} from "lucide-react";
import type {
  AlertEvent,
  CameraStatusResponse,
  CrowdMetrics,
  HazardType,
  TelemetrySnapshot,
  ZonePolygon,
} from "../types/schemas";
import type { AppSettings } from "../lib/settings";
import { api } from "../api/client";
import {
  ALL_HAZARDS,
  cpiSeverity,
  formatUtcTime,
  HAZARD_META,
  SEVERITY_STYLES,
} from "../lib/format";
import { CPIGauge } from "../components/CPIGauge";
import { SimulatedFeed } from "../components/SimulatedFeed";
import { SpilloverMap } from "../components/SpilloverMap";
import type { SnapshotModalData } from "../components/SnapshotModal";

interface LiveOpsPageProps {
  cameras: CameraStatusResponse[];
  zonesMap: Record<string, ZonePolygon[]>;
  metrics: CrowdMetrics;
  telemetry: TelemetrySnapshot;
  forecastHistory: { time: string; cpi: number; projected: number }[];
  alerts: AlertEvent[];
  settings: AppSettings;
  useMock: boolean;
  onTogglePrivacy: (cameraId: string) => void;
  onToggleFlood: (cameraId: string) => void;
  onDeleteCamera: (cameraId: string) => void;
  onSelectAlert: (alert: AlertEvent) => void;
  onPreviewSnapshot: (snap: SnapshotModalData) => void;
}

export function LiveOpsPage({
  cameras,
  zonesMap,
  metrics,
  telemetry,
  forecastHistory,
  alerts,
  settings,
  useMock,
  onTogglePrivacy,
  onToggleFlood,
  onDeleteCamera,
  onSelectAlert,
  onPreviewSnapshot,
}: LiveOpsPageProps) {
  const [gridLayout, setGridLayout] = useState<1 | 2 | 4>(4);
  const [showOverlays, setShowOverlays] = useState(true);
  const [hazardFilter, setHazardFilter] = useState<HazardType | "all">("all");
  const [focusedCamId, setFocusedCamId] = useState<string | null>(null);

  const isCompact = settings.density === "compact";
  const thresholds = {
    warn: settings.cpiWarn,
    high: settings.cpiHigh,
    critical: settings.cpiCritical,
  };

  const visibleCams = useMemo(() => {
    if (gridLayout === 1 && focusedCamId) {
      return cameras.filter((c) => c.camera_id === focusedCamId);
    }
    return cameras.slice(0, gridLayout);
  }, [cameras, gridLayout, focusedCamId]);

  const filteredAlerts = useMemo(() => {
    if (hazardFilter === "all") return alerts;
    return alerts.filter((a) => a.hazard_type === hazardFilter);
  }, [alerts, hazardFilter]);

  const peakCpi = useMemo(
    () => cameras.reduce((max, c) => Math.max(max, c.latest_cpi), metrics.cpi_score),
    [cameras, metrics.cpi_score]
  );
  const criticalAlerts = useMemo(
    () => alerts.filter((a) => a.severity === "CRITICAL").length,
    [alerts]
  );
  const peakSev = cpiSeverity(peakCpi, thresholds);

  const gridColsClass =
    gridLayout === 1
      ? "grid-cols-1"
      : gridLayout === 2
        ? "grid-cols-1 xl:grid-cols-2"
        : "grid-cols-1 sm:grid-cols-2";

  const focusCamera = (cameraId: string) => {
    setFocusedCamId(cameraId);
    setGridLayout(1);
  };

  return (
    <div className={isCompact ? "space-y-3" : "space-y-4"}>
      {/* Top KPI Summary Strip */}
      <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-5">
        <div className="rounded-xl border border-ops-border bg-ops-panel/90 glass-panel px-3 py-2 shadow-glass">
          <div className="flex items-center justify-between text-[10px] text-ops-subtle">
            <span className="uppercase tracking-wider">Active Streams</span>
            <Camera className="h-3.5 w-3.5 text-ops-accent" />
          </div>
          <div className="mt-0.5 flex items-baseline gap-1.5 font-mono">
            <span className="text-lg font-bold text-ops-text">{cameras.length}</span>
            <span className="text-[10px] text-emerald-400">
              {cameras.filter((c) => c.online).length} online
            </span>
          </div>
        </div>

        <div className="rounded-xl border border-ops-border bg-ops-panel/90 glass-panel px-3 py-2 shadow-glass">
          <div className="flex items-center justify-between text-[10px] text-ops-subtle">
            <span className="uppercase tracking-wider">Peak CPI</span>
            <Gauge className="h-3.5 w-3.5 text-orange-400" />
          </div>
          <div className="mt-0.5 flex items-baseline gap-1.5 font-mono">
            <span className={`text-lg font-bold ${SEVERITY_STYLES[peakSev].text}`}>
              {peakCpi.toFixed(1)}
            </span>
            <span className="text-[10px] text-ops-subtle">/ 100 ({peakSev})</span>
          </div>
        </div>

        <div className="rounded-xl border border-ops-border bg-ops-panel/90 glass-panel px-3 py-2 shadow-glass">
          <div className="flex items-center justify-between text-[10px] text-ops-subtle">
            <span className="uppercase tracking-wider">Critical Alerts</span>
            <AlertOctagon className="h-3.5 w-3.5 text-red-400" />
          </div>
          <div className="mt-0.5 flex items-baseline gap-1.5 font-mono">
            <span className={`text-lg font-bold ${criticalAlerts > 0 ? "text-red-400" : "text-ops-text"}`}>
              {criticalAlerts}
            </span>
            <span className="text-[10px] text-ops-subtle">{alerts.length} total</span>
          </div>
        </div>

        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 shadow-glass">
          <div className="flex items-center justify-between text-[10px] text-emerald-400">
            <span className="uppercase tracking-wider">API Saved</span>
            <Sparkles className="h-3.5 w-3.5" />
          </div>
          <div className="mt-0.5 flex items-baseline gap-1.5 font-mono">
            <span className="text-lg font-bold text-emerald-400">
              {telemetry.api_calls_saved_percent.toFixed(1)}%
            </span>
            <span className="text-[10px] text-ops-muted">
              {telemetry.cloud_vlm_calls_made} cloud
            </span>
          </div>
        </div>

        <div className="col-span-2 rounded-xl border border-ops-border bg-ops-panel/90 glass-panel px-3 py-2 shadow-glass lg:col-span-1">
          <div className="flex items-center justify-between text-[10px] text-ops-subtle">
            <span className="uppercase tracking-wider">Pipeline Speed</span>
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
          </div>
          <div className="mt-0.5 flex items-baseline gap-1.5 font-mono">
            <span className="text-lg font-bold text-ops-text">
              {telemetry.avg_fps.toFixed(1)}
            </span>
            <span className="text-[10px] text-ops-subtle">
              FPS · {telemetry.avg_latency_ms.toFixed(0)}ms
            </span>
          </div>
        </div>
      </div>

      {/* Main war-room grid */}
      <div className={`grid grid-cols-1 xl:grid-cols-12 ${isCompact ? "gap-3" : "gap-4"}`}>
        {/* Left: Camera Matrix + Alert Feed */}
        <section className={`xl:col-span-8 ${isCompact ? "space-y-3" : "space-y-4"}`}>
          {/* Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
              <h2 className="text-[11px] font-bold uppercase tracking-wider text-ops-text">
                Live Camera Matrix ({visibleCams.length}/{cameras.length})
              </h2>
            </div>

            <div className="flex items-center gap-1.5">
              <button
                onClick={() => setShowOverlays((v) => !v)}
                className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[10px] font-semibold transition ${
                  showOverlays
                    ? "border-cyan-500/45 bg-cyan-500/15 text-ops-accent"
                    : "border-ops-border bg-ops-card text-ops-muted"
                }`}
              >
                <Layers className="h-3 w-3" />
                Overlays
              </button>

              <div className="inline-flex rounded-lg border border-ops-border bg-ops-card p-0.5">
                {([1, 2, 4] as const).map((n) => (
                  <button
                    key={n}
                    onClick={() => {
                      setGridLayout(n);
                      if (n === 1 && !focusedCamId && cameras[0]) {
                        setFocusedCamId(cameras[0].camera_id);
                      }
                    }}
                    className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 font-mono text-[10px] font-semibold transition ${
                      gridLayout === n
                        ? "bg-cyan-500/20 text-ops-accent"
                        : "text-ops-muted hover:text-ops-text"
                    }`}
                  >
                    {n === 1 ? <Maximize2 className="h-2.5 w-2.5" /> : <Grid2x2 className="h-2.5 w-2.5" />}
                    {n}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Video tiles */}
          <div className={`grid ${isCompact ? "gap-2.5" : "gap-3"} ${gridColsClass}`}>
            {visibleCams.map((cam) => {
              const isHigh =
                cam.latest_cpi >= thresholds.high || cam.active_hazards.includes("fire");
              return (
                <div
                  key={cam.camera_id}
                  className={`overflow-hidden rounded-xl border bg-ops-panel/95 shadow-glass transition ${
                    isHigh ? "border-orange-500/55 shadow-crit" : "border-ops-border"
                  }`}
                >
                  <div className="relative aspect-video w-full overflow-hidden bg-slate-950">
                    {useMock ? (
                      <SimulatedFeed
                        camera={cam}
                        blurEnabled={cam.privacy_blur_enabled}
                        overlaysEnabled={showOverlays}
                        zones={zonesMap[cam.camera_id] ?? []}
                      />
                    ) : (
                      <img
                        src={api.streamUrl(
                          cam.camera_id,
                          cam.privacy_blur_enabled,
                          showOverlays
                        )}
                        alt={cam.name}
                        className="h-full w-full object-cover"
                      />
                    )}

                    <div className="absolute right-1.5 top-7 flex flex-wrap justify-end gap-1">
                      {cam.active_hazards.map((h) => (
                        <span
                          key={h}
                          className="rounded bg-red-600/90 px-1.5 py-0.5 font-mono text-[9px] font-bold uppercase text-white shadow"
                        >
                          {HAZARD_META[h]?.short ?? h}
                        </span>
                      ))}
                    </div>
                  </div>

                  {/* Compact tile footer */}
                  <div className={`flex items-center justify-between gap-2 ${isCompact ? "px-2.5 py-1.5" : "px-3 py-2"}`}>
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className={`h-1.5 w-1.5 rounded-full ${cam.online ? "bg-emerald-400" : "bg-red-500"}`} />
                        <span className="truncate text-[11px] font-semibold text-ops-text">
                          {cam.name}
                        </span>
                        <span className="rounded bg-ops-card px-1 py-0.5 font-mono text-[8.5px] uppercase text-ops-subtle ring-1 ring-ops-border">
                          {cam.source_type}
                        </span>
                      </div>
                      <p className="truncate font-mono text-[9.5px] text-ops-subtle">
                        {cam.camera_id} · {cam.location_label} · CPI{" "}
                        <span className="font-semibold text-ops-text">
                          {cam.latest_cpi.toFixed(1)}
                        </span>
                      </p>
                    </div>

                    <div className="flex items-center gap-0.5">
                      <button
                        onClick={() => onTogglePrivacy(cam.camera_id)}
                        title="Toggle privacy blur"
                        className={`rounded-md border p-1 transition ${
                          cam.privacy_blur_enabled
                            ? "border-cyan-500/40 bg-cyan-500/15 text-ops-accent"
                            : "border-ops-border bg-ops-card text-ops-subtle hover:text-ops-text"
                        }`}
                      >
                        {cam.privacy_blur_enabled ? (
                          <EyeOff className="h-3 w-3" />
                        ) : (
                          <Eye className="h-3 w-3" />
                        )}
                      </button>
                      <button
                        onClick={() => onToggleFlood(cam.camera_id)}
                        title="Toggle waterlogging mode"
                        className={`rounded-md border p-1 transition ${
                          cam.flood_mode_enabled
                            ? "border-sky-500/40 bg-sky-500/15 text-sky-400"
                            : "border-ops-border bg-ops-card text-ops-subtle hover:text-ops-text"
                        }`}
                      >
                        <Droplets className="h-3 w-3" />
                      </button>
                      <button
                        onClick={() =>
                          onPreviewSnapshot({
                            title: `${cam.name} — Redacted Frame`,
                            subtitle: `${cam.camera_id} · ${cam.location_label} · CPI ${cam.latest_cpi.toFixed(1)}`,
                            cameraId: cam.camera_id,
                            timestampUtc: new Date().toISOString(),
                            hazardLabel: cam.active_hazards[0]
                              ? HAZARD_META[cam.active_hazards[0]].label
                              : undefined,
                          })
                        }
                        title="Preview redacted snapshot"
                        className="rounded-md border border-ops-border bg-ops-card p-1 text-ops-muted hover:border-cyan-500/40 hover:text-ops-text"
                      >
                        <ImageIcon className="h-3 w-3" />
                      </button>
                      <button
                        onClick={() => focusCamera(cam.camera_id)}
                        title="Focus stream"
                        className="rounded-md border border-ops-border bg-ops-card p-1 text-ops-muted hover:text-ops-text"
                      >
                        <Maximize2 className="h-3 w-3" />
                      </button>
                      <button
                        onClick={() => onDeleteCamera(cam.camera_id)}
                        title="Remove camera"
                        className="rounded-md border border-ops-border bg-ops-card p-1 text-ops-subtle hover:border-red-500/40 hover:text-red-400"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Dense Live Alert Feed */}
          <div className={`rounded-2xl border border-ops-border bg-ops-panel/90 glass-panel shadow-glass ${isCompact ? "p-3" : "p-4"}`}>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <ShieldAlert className="h-3.5 w-3.5 text-ops-accent" />
                <h2 className="text-[11px] font-bold uppercase tracking-wider text-ops-text">
                  Live Alert Feed ({filteredAlerts.length})
                </h2>
              </div>
              <div className="flex flex-wrap gap-1">
                <button
                  onClick={() => setHazardFilter("all")}
                  className={`rounded-full border px-2 py-0.5 text-[10px] font-medium transition ${
                    hazardFilter === "all"
                      ? "border-cyan-500/50 bg-cyan-500/15 text-ops-accent"
                      : "border-ops-border bg-ops-card text-ops-muted hover:text-ops-text"
                  }`}
                >
                  All
                </button>
                {ALL_HAZARDS.map((h) => {
                  const cnt = alerts.filter((a) => a.hazard_type === h).length;
                  if (cnt === 0 && hazardFilter !== h) return null;
                  return (
                    <button
                      key={h}
                      onClick={() => setHazardFilter(h)}
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-medium transition ${
                        hazardFilter === h
                          ? "border-cyan-500/50 bg-cyan-500/15 text-ops-accent"
                          : "border-ops-border bg-ops-card text-ops-muted hover:text-ops-text"
                      }`}
                    >
                      {HAZARD_META[h].short} ({cnt})
                    </button>
                  );
                })}
              </div>
            </div>

            <div className={`${isCompact ? "max-h-56" : "max-h-72"} space-y-1.5 overflow-y-auto pr-1`}>
              {filteredAlerts.length === 0 ? (
                <div className="rounded-xl border border-dashed border-ops-border py-6 text-center text-xs text-ops-subtle">
                  No alerts match the selected filter.
                </div>
              ) : (
                filteredAlerts.map((ev) => {
                  const sev = SEVERITY_STYLES[ev.severity];
                  return (
                    <div
                      key={ev.alert_id}
                      onClick={() => onSelectAlert(ev)}
                      className={`flex cursor-pointer items-center justify-between gap-2 rounded-xl border border-ops-border bg-ops-card/80 transition hover:border-cyan-500/40 hover:bg-ops-hover ${
                        isCompact ? "px-2.5 py-1.5" : "px-3 py-2"
                      }`}
                    >
                      <div className="flex min-w-0 items-center gap-2.5">
                        <span
                          className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-1.5 py-0.5 font-mono text-[9px] font-bold ${sev.badge}`}
                        >
                          <span className={`h-1.5 w-1.5 rounded-full ${sev.dot}`} />
                          {ev.severity}
                        </span>
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="text-[11px] font-semibold text-ops-text">
                              {HAZARD_META[ev.hazard_type].label}
                            </span>
                            <span className="font-mono text-[10px] text-ops-accent">
                              {ev.camera_id}
                            </span>
                            <span className="hidden font-mono text-[9px] text-ops-subtle sm:inline">
                              {ev.persistence_hits}/{ev.persistence_window} hits
                            </span>
                          </div>
                          <p className="truncate text-[10.5px] text-ops-muted">{ev.summary}</p>
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            onPreviewSnapshot({
                              title: `${HAZARD_META[ev.hazard_type].label} — ${ev.alert_id}`,
                              subtitle: `${ev.camera_id} · CPI ${ev.cpi_score.toFixed(1)} · ${ev.persistence_hits}/${ev.persistence_window} persistence`,
                              cameraId: ev.camera_id,
                              timestampUtc: ev.timestamp_utc,
                              hazardLabel: HAZARD_META[ev.hazard_type].label,
                            });
                          }}
                          title="Preview redacted snapshot"
                          className="rounded-md border border-ops-border bg-ops-panel p-1 text-ops-muted hover:border-cyan-500/40 hover:text-ops-accent"
                        >
                          <ImageIcon className="h-3 w-3" />
                        </button>
                        <div className="hidden text-right font-mono text-[9.5px] text-ops-subtle md:block">
                          <div className="text-ops-text">CPI {ev.cpi_score.toFixed(1)}</div>
                          <div>{formatUtcTime(ev.timestamp_utc)}</div>
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </section>

        {/* Right rail: CPI gauge + Surge Forecast + Spillover Map */}
        <aside className={`xl:col-span-4 ${isCompact ? "space-y-3" : "space-y-4"}`}>
          <CPIGauge metrics={metrics} compact={isCompact} thresholds={thresholds} />

          <div className={`rounded-2xl border border-ops-border bg-ops-panel/90 glass-panel shadow-glass ${isCompact ? "p-3" : "p-4"}`}>
            <div className="mb-2 flex items-center justify-between">
              <div>
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-text">
                  5-Min Surge Forecast Ŝ(t+Δt)
                </h3>
                <p className="font-mono text-[9.5px] text-ops-subtle">
                  Actual vs. EMA projection
                </p>
              </div>
              <span className="font-mono text-[9.5px] text-orange-400">
                ≥{thresholds.high} / ≥{thresholds.critical}
              </span>
            </div>

            <div className={isCompact ? "h-36 w-full" : "h-44 w-full"}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={forecastHistory}
                  margin={{ top: 4, right: 4, left: -26, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id="cpiArea" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#06b6d4" stopOpacity={0.02} />
                    </linearGradient>
                    <linearGradient id="projArea" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#f97316" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#f97316" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgb(var(--ops-border))" />
                  <XAxis
                    dataKey="time"
                    tick={{ fill: "rgb(var(--ops-subtle))", fontSize: 9 }}
                    axisLine={{ stroke: "rgb(var(--ops-border))" }}
                  />
                  <YAxis
                    domain={[0, 100]}
                    tick={{ fill: "rgb(var(--ops-subtle))", fontSize: 9 }}
                    axisLine={{ stroke: "rgb(var(--ops-border))" }}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "rgb(var(--ops-panel))",
                      borderColor: "rgb(var(--ops-border))",
                      borderRadius: "10px",
                      fontSize: "11px",
                      color: "rgb(var(--ops-text))",
                    }}
                  />
                  <ReferenceLine y={thresholds.high} stroke="#f97316" strokeDasharray="4 4" />
                  <ReferenceLine y={thresholds.critical} stroke="#ef4444" strokeDasharray="4 4" />
                  <Area
                    type="monotone"
                    dataKey="cpi"
                    name="CPI(t)"
                    stroke="#06b6d4"
                    strokeWidth={2}
                    fill="url(#cpiArea)"
                  />
                  <Area
                    type="monotone"
                    dataKey="projected"
                    name="Forecast"
                    stroke="#f97316"
                    strokeWidth={1.6}
                    strokeDasharray="4 3"
                    fill="url(#projArea)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {settings.showSpilloverMap && (
            <SpilloverMap
              cameras={cameras}
              alerts={alerts}
              cpiThresholds={thresholds}
              onSelectCamera={focusCamera}
            />
          )}
        </aside>
      </div>
    </div>
  );
}
