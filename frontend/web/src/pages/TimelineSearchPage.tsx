import { useState } from "react";
import { Loader2, Search, Sparkles } from "lucide-react";
import type {
  AlertEvent,
  CameraStatusResponse,
  CommanderSearchResponse,
  HazardType,
  Severity,
} from "../types/schemas";
import { api } from "../api/client";
import {
  ALL_HAZARDS,
  formatUtcDateTime,
  HAZARD_META,
  PROVIDER_META,
  SEVERITY_STYLES,
} from "../lib/format";

interface TimelineSearchPageProps {
  cameras: CameraStatusResponse[];
  alerts: AlertEvent[];
  useMock: boolean;
  onSelectAlert: (alert: AlertEvent) => void;
}

const SAMPLE_QUERIES = [
  "fire smoke corridor",
  "crowd surge exit",
  "human fall collapse",
  "unattended backpack",
  "cross-camera spillover",
];

export function TimelineSearchPage({
  cameras,
  alerts,
  useMock,
  onSelectAlert,
}: TimelineSearchPageProps) {
  const [query, setQuery] = useState("");
  const [cameraFilter, setCameraFilter] = useState("");
  const [hazardFilter, setHazardFilter] = useState<HazardType | "">("");
  const [minSev, setMinSev] = useState<Severity | "">("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<CommanderSearchResponse | null>(null);
  const [error, setError] = useState("");

  const runSearch = async (overrideQuery?: string) => {
    const q = overrideQuery !== undefined ? overrideQuery : query;
    setLoading(true);
    setError("");
    try {
      const res = await api.searchTimeline(
        useMock,
        {
          query: q,
          camera_id: cameraFilter || null,
          hazard_type: hazardFilter || null,
          min_severity: minSev || null,
          limit: 25,
        },
        alerts
      );
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-ops-border bg-ops-panel p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-ops-muted">
              Semantic Incident Timeline Search
            </h2>
            <p className="text-[11px] text-ops-subtle">
              Sub-second offline TF-IDF cosine similarity + metadata filters (
              <code className="font-mono text-cyan-300">POST /api/commander/search</code>)
            </p>
          </div>
          {result && (
            <span
              className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold ${
                PROVIDER_META[result.provider_used].style
              }`}
            >
              {PROVIDER_META[result.provider_used].label}
            </span>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void runSearch();
          }}
          className="space-y-3"
        >
          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ops-subtle" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder='Search e.g. "fire smoke near east corridor" or "crowd surge exit"...'
                className="w-full rounded-xl border border-ops-border bg-ops-card py-2.5 pl-9 pr-3 text-xs text-ops-text outline-none focus:border-cyan-500"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-cyan-500 px-5 py-2.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-60"
            >
              {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              Search Timeline
            </button>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <select
              value={cameraFilter}
              onChange={(e) => setCameraFilter(e.target.value)}
              className="rounded-lg border border-ops-border bg-ops-card px-3 py-2 text-xs text-ops-text outline-none focus:border-cyan-500"
            >
              <option value="">All Cameras</option>
              {cameras.map((c) => (
                <option key={c.camera_id} value={c.camera_id}>
                  {c.name} ({c.camera_id})
                </option>
              ))}
            </select>
            <select
              value={hazardFilter}
              onChange={(e) => setHazardFilter(e.target.value as HazardType | "")}
              className="rounded-lg border border-ops-border bg-ops-card px-3 py-2 text-xs text-ops-text outline-none focus:border-cyan-500"
            >
              <option value="">All Hazard Types</option>
              {ALL_HAZARDS.map((h) => (
                <option key={h} value={h}>
                  {HAZARD_META[h].label}
                </option>
              ))}
            </select>
            <select
              value={minSev}
              onChange={(e) => setMinSev(e.target.value as Severity | "")}
              className="rounded-lg border border-ops-border bg-ops-card px-3 py-2 text-xs text-ops-text outline-none focus:border-cyan-500"
            >
              <option value="">Any Severity</option>
              <option value="INFO">INFO+</option>
              <option value="WARN">WARN+</option>
              <option value="HIGH">HIGH+</option>
              <option value="CRITICAL">CRITICAL only</option>
            </select>
          </div>
        </form>

        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <span className="text-[10px] text-ops-subtle">Quick queries:</span>
          {SAMPLE_QUERIES.map((sq) => (
            <button
              key={sq}
              onClick={() => {
                setQuery(sq);
                void runSearch(sq);
              }}
              className="rounded-full border border-ops-border bg-ops-card px-2.5 py-0.5 text-[10px] text-ops-muted hover:border-cyan-500/40 hover:text-cyan-200"
            >
              {sq}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/15 p-3 text-xs text-red-200">
          {error}
        </div>
      )}

      {result && (
        <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-3 text-xs text-cyan-100">
          <span className="font-semibold">{result.total_hits} hits</span> — {result.answer}
        </div>
      )}

      {/* Results / Full chronological timeline */}
      <div className="rounded-2xl border border-ops-border bg-ops-panel p-4">
        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-ops-muted">
          {result ? `Search Results (${result.hits.length})` : `Recent Timeline (${alerts.length})`}
        </h3>
        <div className="space-y-2.5">
          {(result
            ? result.hits.map((h) => ({
                id: h.alert_id,
                camera: h.camera_id,
                hazard: h.hazard_type,
                severity: h.severity,
                ts: h.timestamp_utc,
                summary: h.summary,
                score: h.score,
                raw: alerts.find((a) => a.alert_id === h.alert_id) ?? null,
              }))
            : alerts.map((a) => ({
                id: a.alert_id,
                camera: a.camera_id,
                hazard: a.hazard_type,
                severity: a.severity,
                ts: a.timestamp_utc,
                summary: a.summary,
                score: a.confidence,
                raw: a,
              }))
          ).map((item) => {
            const sev = SEVERITY_STYLES[item.severity];
            return (
              <div
                key={item.id}
                onClick={() => item.raw && onSelectAlert(item.raw)}
                className="flex cursor-pointer flex-col gap-2 rounded-xl border border-ops-border bg-ops-card/75 p-3.5 transition hover:border-cyan-500/40 hover:bg-ops-hover sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${sev.badge}`}
                    >
                      {item.severity}
                    </span>
                    <span className="text-xs font-semibold text-ops-text">
                      {HAZARD_META[item.hazard].label}
                    </span>
                    <span className="font-mono text-[10px] text-cyan-400">
                      {item.camera}
                    </span>
                    <span className="font-mono text-[10px] text-ops-subtle">
                      {formatUtcDateTime(item.ts)}
                    </span>
                  </div>
                  <p className="text-xs text-ops-muted">{item.summary}</p>
                </div>
                <div className="shrink-0 rounded-lg border border-ops-border bg-ops-panel px-2.5 py-1.5 text-center font-mono">
                  <div className="text-[9px] uppercase text-ops-subtle">
                    {result ? "Score" : "Conf"}
                  </div>
                  <div className="text-xs font-semibold text-cyan-300">
                    {(item.score * 100).toFixed(0)}%
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
