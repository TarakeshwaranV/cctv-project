import { useEffect, useRef, useState } from "react";
import { Download, EyeOff, ShieldCheck, X } from "lucide-react";
import { formatUtcDateTime, shortHash } from "../lib/format";

export interface SnapshotModalData {
  title: string;
  subtitle: string;
  cameraId: string;
  timestampUtc: string;
  hash?: string;
  imageUrl?: string | null;
  hazardLabel?: string;
}

interface SnapshotModalProps {
  data: SnapshotModalData | null;
  useMock: boolean;
  onClose: () => void;
}

export function SnapshotModal({ data, useMock, onClose }: SnapshotModalProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    setImgFailed(false);
  }, [data]);

  useEffect(() => {
    if (!data || (!useMock && data.imageUrl && !imgFailed)) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = canvas.width;
    const h = canvas.height;
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, "#0b1323");
    grad.addColorStop(0.55, "#152238");
    grad.addColorStop(1, "#0a101d");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);

    // Subtle corridor grid
    ctx.strokeStyle = "rgba(56, 189, 248, 0.12)";
    ctx.lineWidth = 1;
    for (let i = 1; i < 10; i++) {
      ctx.beginPath();
      ctx.moveTo((w * i) / 10, 0);
      ctx.lineTo((w * i) / 10, h);
      ctx.stroke();
    }
    for (let i = 1; i < 6; i++) {
      ctx.beginPath();
      ctx.moveTo(0, (h * i) / 6);
      ctx.lineTo(w, (h * i) / 6);
      ctx.stroke();
    }

    // Draw blurred anonymized people silhouettes
    const subjects = [
      [0.24, 0.56, 36, 98],
      [0.34, 0.59, 32, 90],
      [0.45, 0.54, 38, 102],
      [0.64, 0.58, 36, 96],
      [0.72, 0.61, 30, 86],
    ];
    subjects.forEach(([sx, sy, bw, bh], i) => {
      const x = sx * w;
      const y = sy * h;
      // Torso
      ctx.fillStyle = "#334155";
      ctx.fillRect(x - bw * 0.4, y - bh * 0.2, bw * 0.8, bh * 0.62);
      // Redacted face mosaic circle
      const hx = x;
      const hy = y - bh * 0.36;
      ctx.fillStyle = "rgba(148, 163, 184, 0.48)";
      ctx.beginPath();
      ctx.arc(hx, hy, 14, 0, Math.PI * 2);
      ctx.fill();
      // Pixelation hint
      ctx.fillStyle = "rgba(15, 23, 42, 0.38)";
      ctx.fillRect(hx - 8, hy - 8, 7, 7);
      ctx.fillRect(hx + 1, hy - 1, 7, 7);
      ctx.strokeStyle = "rgba(6, 182, 212, 0.65)";
      ctx.lineWidth = 1.2;
      ctx.strokeRect(x - bw / 2, y - bh / 2 - 8, bw, bh);
      ctx.fillStyle = "#67e8f9";
      ctx.font = "600 10px monospace";
      ctx.fillText(`ID#${12 + i} BLURRED`, x - bw / 2, y - bh / 2 - 14);
    });

    // Optional hazard highlight
    if (data.hazardLabel) {
      ctx.strokeStyle = "#ef4444";
      ctx.lineWidth = 2.4;
      ctx.strokeRect(w * 0.56, h * 0.32, 130, 120);
      ctx.fillStyle = "rgba(239,68,68,0.16)";
      ctx.fillRect(w * 0.56, h * 0.32, 130, 120);
      ctx.fillStyle = "#fca5a5";
      ctx.font = "bold 12px monospace";
      ctx.fillText(data.hazardLabel.toUpperCase(), w * 0.56 + 6, h * 0.32 - 8);
    }

    // Watermark header & footer
    ctx.fillStyle = "rgba(5, 9, 18, 0.8)";
    ctx.fillRect(0, 0, w, 34);
    ctx.fillRect(0, h - 32, w, 32);

    ctx.fillStyle = "#22d3ee";
    ctx.font = "bold 12px monospace";
    ctx.fillText(`PRIVACY-REDACTED SNAPSHOT · ${data.cameraId}`, 14, 21);

    ctx.fillStyle = "#94a3b8";
    ctx.font = "11px monospace";
    ctx.fillText(
      `${formatUtcDateTime(data.timestampUtc)} UTC  |  EDGE HAAR BLUR IRREVERSIBLE`,
      14,
      h - 11
    );
  }, [data, useMock, imgFailed]);

  if (!data) return null;

  const showImg = !useMock && Boolean(data.imageUrl) && !imgFailed;

  const handleDownloadCanvas = () => {
    if (!canvasRef.current) return;
    const link = document.createElement("a");
    link.download = `${data.cameraId}_redacted.png`;
    link.href = canvasRef.current.toDataURL("image/png");
    link.click();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-2xl overflow-hidden rounded-2xl border border-ops-border bg-ops-panel shadow-2xl">
        <div className="flex items-center justify-between border-b border-ops-border px-4 py-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <EyeOff className="h-4 w-4 text-ops-accent" />
              <h2 className="truncate text-sm font-semibold text-ops-text">{data.title}</h2>
            </div>
            <p className="truncate font-mono text-[10px] text-ops-subtle">{data.subtitle}</p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-ops-muted hover:bg-ops-hover hover:text-ops-text"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="relative aspect-video w-full bg-slate-950">
          {showImg ? (
            <img
              src={data.imageUrl!}
              alt={data.title}
              onError={() => setImgFailed(true)}
              className="h-full w-full object-contain"
            />
          ) : (
            <canvas
              ref={canvasRef}
              width={720}
              height={405}
              className="h-full w-full object-cover"
            />
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-ops-border bg-ops-card px-4 py-2.5 text-[11px]">
          <div className="flex items-center gap-2 font-mono text-ops-muted">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
            {data.hash ? `SHA-256: ${shortHash(data.hash, 10)}` : "Edge-redacted (no raw PII stored)"}
          </div>
          {showImg ? (
            <a
              href={data.imageUrl!}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
            >
              <Download className="h-3.5 w-3.5" />
              Open Image
            </a>
          ) : (
            <button
              onClick={handleDownloadCanvas}
              className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
            >
              <Download className="h-3.5 w-3.5" />
              Save Redacted PNG
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
