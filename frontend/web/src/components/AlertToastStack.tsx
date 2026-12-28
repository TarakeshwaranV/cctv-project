import { useEffect } from "react";
import { AlertOctagon, ArrowRight, X } from "lucide-react";
import type { AlertEvent } from "../types/schemas";
import { formatUtcTime, HAZARD_META } from "../lib/format";

interface AlertToastStackProps {
  toasts: AlertEvent[];
  autoDismiss: boolean;
  onDismiss: (alertId: string) => void;
  onOpenPlaybook: (alert: AlertEvent) => void;
}

export function AlertToastStack({
  toasts,
  autoDismiss,
  onDismiss,
  onOpenPlaybook,
}: AlertToastStackProps) {
  useEffect(() => {
    if (!autoDismiss || toasts.length === 0) return;
    const timers = toasts.map((t) =>
      window.setTimeout(() => onDismiss(t.alert_id), t.severity === "CRITICAL" ? 11000 : 7000)
    );
    return () => {
      timers.forEach((id) => window.clearTimeout(id));
    };
  }, [toasts, autoDismiss, onDismiss]);

  if (toasts.length === 0) return null;

  return (
    <div className="pointer-events-none fixed right-4 top-16 z-50 flex w-[340px] max-w-[calc(100vw-2rem)] flex-col gap-2">
      {toasts.slice(0, 3).map((ev) => {
        const isCrit = ev.severity === "CRITICAL";
        return (
          <div
            key={ev.alert_id}
            className={`pointer-events-auto animate-slideIn overflow-hidden rounded-xl border glass-panel shadow-2xl ${
              isCrit
                ? "border-red-500/60 shadow-crit"
                : "border-orange-500/45 shadow-glass"
            }`}
          >
            <div className="flex items-start gap-2.5 p-3">
              <div
                className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${
                  isCrit
                    ? "bg-red-500/20 text-red-400"
                    : "bg-orange-500/20 text-orange-400"
                }`}
              >
                <AlertOctagon className={`h-4 w-4 ${isCrit ? "animate-pulse" : ""}`} />
              </div>

              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`font-mono text-[10px] font-bold uppercase tracking-wider ${
                      isCrit ? "text-red-400" : "text-orange-400"
                    }`}
                  >
                    {ev.severity} · {HAZARD_META[ev.hazard_type].label}
                  </span>
                  <button
                    onClick={() => onDismiss(ev.alert_id)}
                    className="rounded p-0.5 text-ops-subtle hover:bg-ops-hover hover:text-ops-text"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <p className="mt-0.5 line-clamp-2 text-[11px] text-ops-text/90">
                  {ev.summary}
                </p>
                <div className="mt-2 flex items-center justify-between">
                  <span className="font-mono text-[10px] text-ops-subtle">
                    {ev.camera_id} · CPI {ev.cpi_score.toFixed(1)} · {formatUtcTime(ev.timestamp_utc)}
                  </span>
                  <button
                    onClick={() => {
                      onOpenPlaybook(ev);
                      onDismiss(ev.alert_id);
                    }}
                    className="inline-flex items-center gap-1 rounded-md bg-cyan-500/20 px-2 py-0.5 text-[10px] font-semibold text-cyan-400 hover:bg-cyan-500/30"
                  >
                    Playbook
                    <ArrowRight className="h-2.5 w-2.5" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
