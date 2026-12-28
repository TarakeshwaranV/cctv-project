import { useEffect, useState } from "react";
import {
  Check,
  CheckCircle2,
  Copy,
  Languages,
  Loader2,
  Megaphone,
  MessageSquare,
  ShieldAlert,
  X,
} from "lucide-react";
import type {
  AlertEvent,
  PlaybookLanguage,
  PlaybookResponse,
} from "../types/schemas";
import { api } from "../api/client";
import {
  copyText,
  formatUtcDateTime,
  HAZARD_META,
  PROVIDER_META,
  SEVERITY_STYLES,
} from "../lib/format";

interface IncidentCommanderDrawerProps {
  alert: AlertEvent | null;
  locationLabel: string;
  useMock: boolean;
  onClose: () => void;
}

const LANGS: { id: PlaybookLanguage; label: string }[] = [
  { id: "en", label: "English" },
  { id: "hi", label: "हिन्दी (HI)" },
  { id: "ta", label: "தமிழ் (TA)" },
];

export function IncidentCommanderDrawer({
  alert,
  locationLabel,
  useMock,
  onClose,
}: IncidentCommanderDrawerProps) {
  const [lang, setLang] = useState<PlaybookLanguage>("en");
  const [playbook, setPlaybook] = useState<PlaybookResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [doneSteps, setDoneSteps] = useState<Record<number, boolean>>({});

  useEffect(() => {
    if (!alert) return;
    setDoneSteps({});
    let cancelled = false;
    setLoading(true);
    setError("");
    api
      .generatePlaybook(useMock, {
        alert_id: alert.alert_id,
        hazard_type: alert.hazard_type,
        severity: alert.severity,
        camera_id: alert.camera_id,
        location_label: locationLabel,
        cpi_score: alert.cpi_score,
        language: lang,
        extra_context: alert.summary,
      })
      .then((res) => {
        if (!cancelled) setPlaybook(res);
      })
      .catch((err) => {
        if (!cancelled)
          setError(err instanceof Error ? err.message : "Failed to load playbook.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [alert, lang, locationLabel, useMock]);

  if (!alert) return null;

  const sev = SEVERITY_STYLES[alert.severity];
  const haz = HAZARD_META[alert.hazard_type];

  const handleCopy = async (key: string, text: string) => {
    const ok = await copyText(text);
    if (ok) {
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 1600);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs">
      <div className="flex h-full w-full max-w-lg flex-col border-l border-ops-border bg-ops-panel shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-ops-border p-5">
          <div className="min-w-0">
            <div className="mb-1.5 flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${sev.badge}`}
              >
                <span className={`h-1.5 w-1.5 rounded-full ${sev.dot}`} />
                {alert.severity}
              </span>
              <span className="rounded-full border border-ops-border bg-ops-card px-2 py-0.5 text-[10px] font-medium text-ops-text">
                {haz.label}
              </span>
              {playbook && (
                <span
                  className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                    PROVIDER_META[playbook.provider_used].style
                  }`}
                >
                  {PROVIDER_META[playbook.provider_used].label}
                </span>
              )}
            </div>
            <h2 className="text-sm font-semibold text-ops-text">
              Incident Commander Playbook
            </h2>
            <p className="mt-0.5 font-mono text-[11px] text-ops-muted">
              {alert.alert_id} · {alert.camera_id} ({locationLabel}) ·{" "}
              {formatUtcDateTime(alert.timestamp_utc)}
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-ops-muted hover:bg-ops-hover hover:text-ops-text"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {/* Trigger details */}
          <div className="rounded-xl border border-ops-border bg-ops-card/80 p-3.5">
            <div className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-ops-muted">
              <ShieldAlert className="h-3.5 w-3.5 text-cyan-400" />
              Trigger Evidence (Privacy-Redacted)
            </div>
            <p className="text-xs leading-relaxed text-ops-text">{alert.summary}</p>
            <div className="mt-2.5 flex flex-wrap gap-3 font-mono text-[10px] text-ops-muted">
              <span>CPI: {alert.cpi_score.toFixed(1)}/100</span>
              <span>Conf: {(alert.confidence * 100).toFixed(0)}%</span>
              <span>
                Persistence: {alert.persistence_hits}/{alert.persistence_window}
              </span>
            </div>
          </div>

          {/* Language selector */}
          <div>
            <div className="mb-2 flex items-center gap-1.5 text-[11px] font-medium text-ops-muted">
              <Languages className="h-3.5 w-3.5 text-cyan-400" />
              Playbook Language (Groq → Gemini → Offline)
            </div>
            <div className="grid grid-cols-3 gap-2">
              {LANGS.map((l) => (
                <button
                  key={l.id}
                  onClick={() => setLang(l.id)}
                  className={`rounded-lg border px-2.5 py-2 text-xs font-medium transition ${
                    lang === l.id
                      ? "border-cyan-500/50 bg-cyan-500/15 text-cyan-200"
                      : "border-ops-border bg-ops-card text-ops-muted hover:text-ops-text"
                  }`}
                >
                  {l.label}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <div className="flex items-center justify-center gap-2 rounded-xl border border-ops-border bg-ops-card/50 py-10 text-xs text-ops-muted">
              <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />
              Generating response playbook…
            </div>
          ) : error ? (
            <div className="rounded-xl border border-red-500/40 bg-red-500/15 p-3 text-xs text-red-200">
              {error}
            </div>
          ) : (
            playbook && (
              <>
                <div>
                  <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-ops-muted">
                    Situation Summary
                  </h3>
                  <p className="rounded-xl border border-ops-border bg-ops-card/60 p-3 text-xs leading-relaxed text-ops-text">
                    {playbook.situation_summary}
                  </p>
                </div>

                <div>
                  <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ops-muted">
                    Immediate Responder Actions
                  </h3>
                  <div className="space-y-2">
                    {playbook.immediate_actions.map((step, idx) => {
                      const checked = Boolean(doneSteps[idx]);
                      return (
                        <button
                          key={idx}
                          onClick={() =>
                            setDoneSteps((prev) => ({ ...prev, [idx]: !prev[idx] }))
                          }
                          className={`flex w-full items-start gap-2.5 rounded-xl border p-3 text-left text-xs transition ${
                            checked
                              ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-200"
                              : "border-ops-border bg-ops-card text-ops-text hover:border-cyan-500/35"
                          }`}
                        >
                          <CheckCircle2
                            className={`mt-0.5 h-4 w-4 shrink-0 ${
                              checked ? "text-emerald-400" : "text-slate-600"
                            }`}
                          />
                          <span className={checked ? "line-through opacity-80" : ""}>
                            {step}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* PA announcement */}
                <div className="rounded-xl border border-ops-border bg-ops-card/70 p-3.5">
                  <div className="mb-1.5 flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-amber-300">
                      <Megaphone className="h-3.5 w-3.5" />
                      PA Announcement
                    </span>
                    <button
                      onClick={() => handleCopy("pa", playbook.pa_announcement)}
                      className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-[10px] text-ops-muted hover:bg-ops-hover"
                    >
                      {copiedKey === "pa" ? (
                        <Check className="h-3 w-3 text-emerald-400" />
                      ) : (
                        <Copy className="h-3 w-3" />
                      )}
                      {copiedKey === "pa" ? "Copied" : "Copy"}
                    </button>
                  </div>
                  <p className="text-xs leading-relaxed text-ops-text">
                    “{playbook.pa_announcement}”
                  </p>
                </div>

                {/* SMS Dispatch */}
                <div className="rounded-xl border border-ops-border bg-ops-card/70 p-3.5">
                  <div className="mb-1.5 flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                      <MessageSquare className="h-3.5 w-3.5" />
                      SMS Responder Dispatch
                    </span>
                    <button
                      onClick={() => handleCopy("sms", playbook.sms_dispatch)}
                      className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-[10px] text-ops-muted hover:bg-ops-hover"
                    >
                      {copiedKey === "sms" ? (
                        <Check className="h-3 w-3 text-emerald-400" />
                      ) : (
                        <Copy className="h-3 w-3" />
                      )}
                      {copiedKey === "sms" ? "Copied" : "Copy"}
                    </button>
                  </div>
                  <p className="font-mono text-[11px] text-ops-text">
                    {playbook.sms_dispatch}
                  </p>
                </div>
              </>
            )
          )}
        </div>
      </div>
    </div>
  );
}
