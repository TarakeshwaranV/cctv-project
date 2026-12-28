import type { CrowdMetrics } from "../types/schemas";
import { cpiSeverity, SEVERITY_STYLES } from "../lib/format";

interface CPIGaugeProps {
  metrics: CrowdMetrics;
  compact?: boolean;
  thresholds?: { warn: number; high: number; critical: number };
}

export function CPIGauge({ metrics, compact = false, thresholds }: CPIGaugeProps) {
  const score = Math.max(0, Math.min(100, metrics.cpi_score));
  const risk = cpiSeverity(score, thresholds);
  const sev = SEVERITY_STYLES[risk];

  const radius = 78;
  const circumference = Math.PI * radius;
  const dashOffset = circumference * (1 - score / 100);

  const terms = [
    {
      label: "Density (ρ)",
      weight: "35",
      value: metrics.density_norm,
      detail: `${metrics.density_rho_per_m2.toFixed(2)} p/m²`,
      color: "bg-cyan-400",
    },
    {
      label: "Turbulence (τ)",
      weight: "25",
      value: metrics.turbulence_tau_flow,
      detail: `${(metrics.turbulence_tau_flow * 100).toFixed(0)}%`,
      color: "bg-amber-400",
    },
    {
      label: "Vel. Var",
      weight: "20",
      value: metrics.velocity_var_norm,
      detail: `${(metrics.velocity_var_norm * 100).toFixed(0)}%`,
      color: "bg-orange-400",
    },
    {
      label: "Surge Ŝ",
      weight: "20",
      value: metrics.surge_forecast_norm,
      detail: `t+${metrics.forecast_horizon_min}m`,
      color: "bg-rose-400",
    },
  ];

  return (
    <div
      className={`flex flex-col rounded-2xl border border-ops-border bg-ops-panel/90 glass-panel shadow-glass ${
        compact ? "p-3" : "p-4"
      }`}
    >
      <div className="mb-1 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ops-text">
            Crowd Pressure Index
          </h3>
          <p className="font-mono text-[10px] text-ops-subtle">
            {metrics.camera_id} · {metrics.people_count} tracked
          </p>
        </div>
        <span
          className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[9px] font-bold ${sev.badge}`}
        >
          <span className={`h-1.5 w-1.5 rounded-full ${sev.dot}`} />
          {risk}
        </span>
      </div>

      {/* Semi-circular gauge */}
      <div
        className={`relative mx-auto flex items-end justify-center ${
          compact ? "my-1 h-[96px] w-[170px]" : "my-2 h-[116px] w-[200px]"
        }`}
      >
        <svg viewBox="0 0 200 115" className="h-full w-full overflow-visible">
          <defs>
            <linearGradient id="cpiGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#10b981" />
              <stop offset="45%" stopColor="#f59e0b" />
              <stop offset="75%" stopColor="#f97316" />
              <stop offset="100%" stopColor="#ef4444" />
            </linearGradient>
          </defs>
          <path
            d="M 22 100 A 78 78 0 0 1 178 100"
            fill="none"
            stroke="rgb(var(--ops-border))"
            strokeWidth="14"
            strokeLinecap="round"
          />
          <path
            d="M 22 100 A 78 78 0 0 1 178 100"
            fill="none"
            stroke="url(#cpiGrad)"
            strokeWidth="14"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={dashOffset}
            className="transition-all duration-500 ease-out"
          />
          <text x="16" y="114" fill="rgb(var(--ops-subtle))" fontSize="9" fontFamily="monospace">
            0
          </text>
          <text x="94" y="13" fill="rgb(var(--ops-subtle))" fontSize="9" fontFamily="monospace">
            50
          </text>
          <text x="171" y="114" fill="rgb(var(--ops-subtle))" fontSize="9" fontFamily="monospace">
            100
          </text>
        </svg>

        <div className="pointer-events-none absolute bottom-0.5 text-center">
          <div className={`font-mono font-bold leading-none text-ops-text ${compact ? "text-2xl" : "text-3xl"}`}>
            {score.toFixed(1)}
          </div>
          <div className="mt-0.5 font-mono text-[9px] text-ops-muted">
            {metrics.eta_to_critical_min !== null
              ? `ETA Crit ${metrics.eta_to_critical_min.toFixed(1)}m`
              : "Stable flow"}
          </div>
        </div>
      </div>

      {/* Inflow / Outflow chips */}
      <div className={`grid grid-cols-2 gap-1.5 ${compact ? "mb-2" : "mb-3"}`}>
        <div className="rounded-lg border border-ops-border bg-ops-card px-2 py-1">
          <div className="text-[9px] uppercase text-ops-subtle">Inflow/min</div>
          <div className="font-mono text-xs font-bold text-orange-400">
            +{metrics.inflow_rate_per_min.toFixed(1)}
          </div>
        </div>
        <div className="rounded-lg border border-ops-border bg-ops-card px-2 py-1">
          <div className="text-[9px] uppercase text-ops-subtle">Outflow/min</div>
          <div className="font-mono text-xs font-bold text-ops-accent">
            −{metrics.outflow_rate_per_min.toFixed(1)}
          </div>
        </div>
      </div>

      {/* 4 normalized term bars */}
      <div className={compact ? "space-y-1.5" : "space-y-2"}>
        {terms.map((t) => (
          <div key={t.label}>
            <div className="mb-0.5 flex items-center justify-between text-[10px]">
              <span className="text-ops-text/90">
                {t.label}{" "}
                <span className="font-mono text-[9px] text-ops-subtle">w{t.weight}</span>
              </span>
              <span className="font-mono text-[10px] text-ops-muted">{t.detail}</span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-ops-border/70">
              <div
                className={`h-full rounded-full transition-all duration-500 ${t.color}`}
                style={{ width: `${Math.round(Math.max(0, Math.min(1, t.value)) * 100)}%` }}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
