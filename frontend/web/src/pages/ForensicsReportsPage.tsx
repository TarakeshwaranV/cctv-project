import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Download,
  FileCheck2,
  Image as ImageIcon,
  Loader2,
  ShieldCheck,
} from "lucide-react";
import type { AuditRecord, AuditVerifyResponse } from "../types/schemas";
import type { SnapshotModalData } from "../components/SnapshotModal";
import { api } from "../api/client";
import {
  formatUtcDateTime,
  HAZARD_META,
  SEVERITY_STYLES,
  shortHash,
} from "../lib/format";

interface ForensicsReportsPageProps {
  useMock: boolean;
  onPreviewSnapshot: (snap: SnapshotModalData) => void;
}

export function ForensicsReportsPage({
  useMock,
  onPreviewSnapshot,
}: ForensicsReportsPageProps) {
  const [records, setRecords] = useState<AuditRecord[]>([]);
  const [fallbackMode, setFallbackMode] = useState(false);
  const [loading, setLoading] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [verifyRes, setVerifyRes] = useState<AuditVerifyResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    api
      .getAuditRecords(useMock, 50)
      .then(({ records: list, fallback }) => {
        if (!cancelled) {
          setRecords(list);
          setFallbackMode(fallback);
        }
      })
      .catch((err) => {
        if (!cancelled)
          setError(err instanceof Error ? err.message : "Failed to load audit chain.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [useMock]);

  const handleVerify = async () => {
    setVerifying(true);
    setError("");
    try {
      const res = await api.verifyAudit(useMock);
      setVerifyRes(res);
    } catch (err) {
      setError(
        err instanceof Error
          ? `${err.message} (Mod 6 forensics router may not be mounted yet.)`
          : "Verification failed."
      );
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-ops-border bg-ops-panel/90 glass-panel p-4 shadow-glass">
        <div>
          <h2 className="text-xs font-semibold uppercase tracking-wider text-ops-text">
            Tamper-Evident SHA-256 Forensic Vault
          </h2>
          <p className="mt-0.5 font-mono text-[11px] text-ops-subtle">
            Hₙ = SHA-256(Hₙ₋₁ ‖ SHA-256(frame_red) ‖ canonical_json(meta) ‖ UTC)
          </p>
        </div>

        <button
          onClick={handleVerify}
          disabled={verifying || fallbackMode}
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
        >
          {verifying ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <ShieldCheck className="h-3.5 w-3.5" />
          )}
          Verify Chain Integrity
        </button>
      </div>

      {fallbackMode && !useMock && (
        <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/40 bg-amber-500/15 p-3.5 text-xs text-amber-400">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            The Mod 6 forensics router (<code className="font-mono">backend.forensics.router</code>) is
            not yet mounted on the running backend. Switch to <strong>MOCK</strong> mode in the top bar
            to preview the full SHA-256 ledger and snapshot viewer.
          </div>
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/15 p-3 text-xs text-red-400">
          {error}
        </div>
      )}

      {verifyRes && (
        <div
          className={`flex items-center justify-between gap-3 rounded-xl border p-3.5 text-xs ${
            verifyRes.valid
              ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-400"
              : "border-red-500/50 bg-red-500/15 text-red-400"
          }`}
        >
          <div className="flex items-center gap-2.5">
            {verifyRes.valid ? (
              <FileCheck2 className="h-5 w-5" />
            ) : (
              <AlertTriangle className="h-5 w-5" />
            )}
            <div>
              <div className="font-semibold">
                {verifyRes.valid ? "Integrity Verified" : "Chain Tamper Detected!"}
              </div>
              <div className="text-[11px] opacity-90">{verifyRes.message}</div>
            </div>
          </div>
          <span className="font-mono text-[10px] opacity-80">
            {formatUtcDateTime(verifyRes.verified_at_utc)}
          </span>
        </div>
      )}

      <div className="overflow-hidden rounded-2xl border border-ops-border bg-ops-panel/90 glass-panel shadow-glass">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-left text-xs">
            <thead className="border-b border-ops-border bg-ops-card text-[10px] uppercase tracking-wider text-ops-subtle">
              <tr>
                <th className="px-4 py-2.5">#</th>
                <th className="px-4 py-2.5">Record / Alert</th>
                <th className="px-4 py-2.5">Hazard</th>
                <th className="px-4 py-2.5">Prev Hash</th>
                <th className="px-4 py-2.5">Record Hash</th>
                <th className="px-4 py-2.5">UTC Timestamp</th>
                <th className="px-4 py-2.5 text-right">Evidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ops-border/70">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-ops-muted">
                    Loading audit chain…
                  </td>
                </tr>
              ) : records.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-ops-subtle">
                    No forensic audit records available.
                  </td>
                </tr>
              ) : (
                records.map((r) => {
                  const sev = SEVERITY_STYLES[r.severity];
                  return (
                    <tr key={r.record_id} className="hover:bg-ops-hover/60">
                      <td className="px-4 py-2.5 font-mono text-ops-subtle">{r.index}</td>
                      <td className="px-4 py-2.5">
                        <div className="font-mono text-[11px] font-semibold text-ops-text">
                          {r.record_id}
                        </div>
                        <div className="font-mono text-[10px] text-ops-accent">
                          {r.alert_id} · {r.camera_id}
                        </div>
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`rounded-full border px-1.5 py-0.5 font-mono text-[9px] font-semibold ${sev.badge}`}
                          >
                            {r.severity}
                          </span>
                          <span className="text-ops-text">
                            {HAZARD_META[r.hazard_type].short}
                          </span>
                        </div>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[10px] text-ops-subtle">
                        {shortHash(r.prev_hash, 8)}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[10px] text-emerald-400">
                        {shortHash(r.record_hash, 8)}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[10px] text-ops-muted">
                        {formatUtcDateTime(r.timestamp_utc)}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            onClick={() =>
                              onPreviewSnapshot({
                                title: `Audit Snapshot — ${r.record_id}`,
                                subtitle: `${r.alert_id} · ${r.camera_id} · ${HAZARD_META[r.hazard_type].label}`,
                                cameraId: r.camera_id,
                                timestampUtc: r.timestamp_utc,
                                hash: r.record_hash,
                                imageUrl: useMock ? null : api.snapshotUrl(r.record_id),
                                hazardLabel: HAZARD_META[r.hazard_type].label,
                              })
                            }
                            className="inline-flex items-center gap-1 rounded-lg border border-ops-border bg-ops-card px-2 py-1 text-[10px] text-ops-text hover:border-cyan-500/40"
                          >
                            <ImageIcon className="h-3 w-3 text-ops-accent" />
                            View
                          </button>
                          {useMock ? (
                            <button
                              onClick={() =>
                                onPreviewSnapshot({
                                  title: `After-Action Report Source — ${r.alert_id}`,
                                  subtitle: `Live PDF downloads from GET ${api.reportPdfUrl(r.alert_id)}`,
                                  cameraId: r.camera_id,
                                  timestampUtc: r.timestamp_utc,
                                  hash: r.record_hash,
                                  hazardLabel: HAZARD_META[r.hazard_type].label,
                                })
                              }
                              className="inline-flex items-center gap-1 rounded-lg border border-ops-border bg-ops-card px-2 py-1 text-[10px] text-ops-text hover:border-cyan-500/40"
                            >
                              <Download className="h-3 w-3" />
                              PDF
                            </button>
                          ) : (
                            <a
                              href={api.reportPdfUrl(r.alert_id)}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 rounded-lg border border-ops-border bg-ops-card px-2 py-1 text-[10px] text-ops-text hover:border-cyan-500/40"
                            >
                              <Download className="h-3 w-3" />
                              PDF
                            </a>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
