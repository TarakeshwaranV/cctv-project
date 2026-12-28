import { useEffect, useRef, useState } from "react";
import { Check, Plus, Save, Trash2, Undo2 } from "lucide-react";
import type { CameraStatusResponse, ZonePolygon, ZoneType } from "../types/schemas";
import { api } from "../api/client";
import { ZONE_COLORS } from "../lib/format";

interface ZoneDrawerPageProps {
  cameras: CameraStatusResponse[];
  zonesMap: Record<string, ZonePolygon[]>;
  useMock: boolean;
  onSaveZones: (cameraId: string, zones: ZonePolygon[]) => Promise<void>;
}

const ZONE_TYPES: ZoneType[] = ["exit", "choke_point", "restricted", "flood_zone", "roi"];

export function ZoneDrawerPage({
  cameras,
  zonesMap,
  useMock,
  onSaveZones,
}: ZoneDrawerPageProps) {
  const [selectedCamId, setSelectedCamId] = useState(cameras[0]?.camera_id ?? "");
  const [draftPoints, setDraftPoints] = useState<[number, number][]>([]);
  const [zoneName, setZoneName] = useState("New Exit Zone");
  const [zoneType, setZoneType] = useState<ZoneType>("exit");
  const [areaM2, setAreaM2] = useState("25");
  const [maxCap, setMaxCap] = useState("20");
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const zones = zonesMap[selectedCamId] ?? [];

  useEffect(() => {
    if (!cameras.some((c) => c.camera_id === selectedCamId) && cameras[0]) {
      setSelectedCamId(cameras[0].camera_id);
    }
  }, [cameras, selectedCamId]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    // Subtle blueprint grid in mock mode
    if (useMock) {
      const grad = ctx.createLinearGradient(0, 0, 0, h);
      grad.addColorStop(0, "#0b1220");
      grad.addColorStop(1, "#0f1b2d");
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, w, h);

      ctx.strokeStyle = "rgba(56, 189, 248, 0.12)";
      ctx.lineWidth = 1;
      for (let i = 1; i < 8; i++) {
        ctx.beginPath();
        ctx.moveTo((w * i) / 8, 0);
        ctx.lineTo((w * i) / 8, h);
        ctx.stroke();
      }
      for (let i = 1; i < 5; i++) {
        ctx.beginPath();
        ctx.moveTo(0, (h * i) / 5);
        ctx.lineTo(w, (h * i) / 5);
        ctx.stroke();
      }
      ctx.fillStyle = "rgba(148,163,184,0.4)";
      ctx.font = "11px monospace";
      ctx.fillText(`CAMERA REFERENCE GRID — ${selectedCamId}`, 14, 22);
    }

    // Existing saved polygons
    zones.forEach((z) => {
      if (z.points.length < 3) return;
      const zc = ZONE_COLORS[z.zone_type];
      ctx.beginPath();
      z.points.forEach(([px, py], i) => {
        if (i === 0) ctx.moveTo(px * w, py * h);
        else ctx.lineTo(px * w, py * h);
      });
      ctx.closePath();
      ctx.fillStyle = zc.fill;
      ctx.fill();
      ctx.strokeStyle = zc.stroke;
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.fillStyle = zc.stroke;
      ctx.font = "bold 12px monospace";
      ctx.fillText(`${z.name} (${z.area_m2}m²)`, z.points[0][0] * w + 6, z.points[0][1] * h + 16);
    });

    // Draft polygon
    if (draftPoints.length > 0) {
      const dc = ZONE_COLORS[zoneType];
      ctx.beginPath();
      draftPoints.forEach(([px, py], i) => {
        if (i === 0) ctx.moveTo(px * w, py * h);
        else ctx.lineTo(px * w, py * h);
      });
      if (draftPoints.length >= 3) {
        ctx.closePath();
        ctx.fillStyle = dc.fill;
        ctx.fill();
      }
      ctx.setLineDash([6, 4]);
      ctx.strokeStyle = dc.stroke;
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.setLineDash([]);

      draftPoints.forEach(([px, py], idx) => {
        ctx.fillStyle = "#f8fafc";
        ctx.beginPath();
        ctx.arc(px * w, py * h, 5, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = dc.stroke;
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.fillStyle = dc.stroke;
        ctx.font = "bold 10px monospace";
        ctx.fillText(String(idx + 1), px * w + 7, py * h - 6);
      });
    }
  }, [zones, draftPoints, zoneType, useMock, selectedCamId]);

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = Number(Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width)).toFixed(3));
    const y = Number(Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height)).toFixed(3));
    setDraftPoints((prev) => [...prev, [x, y]]);
  };

  const commitDraft = async () => {
    if (draftPoints.length < 3 || !selectedCamId) return;
    const newZone: ZonePolygon = {
      zone_id: `zone-${Math.random().toString(16).slice(2, 7)}`,
      name: zoneName.trim() || "Unnamed Zone",
      zone_type: zoneType,
      points: draftPoints,
      area_m2: Math.max(1, Number(areaM2) || 25),
      max_capacity: maxCap ? Math.max(1, Number(maxCap)) : null,
    };
    const next = [...zones, newZone];
    setSaving(true);
    try {
      await onSaveZones(selectedCamId, next);
      setDraftPoints([]);
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 1800);
    } finally {
      setSaving(false);
    }
  };

  const deleteZone = async (zoneId: string) => {
    if (!selectedCamId) return;
    const next = zones.filter((z) => z.zone_id !== zoneId);
    await onSaveZones(selectedCamId, next);
  };

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      {/* Canvas panel */}
      <div className="space-y-3 rounded-2xl border border-ops-border bg-ops-panel p-4 xl:col-span-8">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-ops-muted">
              Interactive Polygon Zone Drawer
            </h2>
            <p className="text-[11px] text-ops-subtle">
              Click on the canvas to place normalized [0..1] vertices, then save to{" "}
              <code className="font-mono text-cyan-300">PUT /api/cameras/{selectedCamId || "{id}"}/zones</code>
            </p>
          </div>
          <select
            value={selectedCamId}
            onChange={(e) => {
              setSelectedCamId(e.target.value);
              setDraftPoints([]);
            }}
            className="rounded-lg border border-ops-border bg-ops-card px-3 py-1.5 font-mono text-xs text-ops-text outline-none focus:border-cyan-500"
          >
            {cameras.map((c) => (
              <option key={c.camera_id} value={c.camera_id}>
                {c.name} ({c.camera_id})
              </option>
            ))}
          </select>
        </div>

        <div className="relative aspect-video w-full overflow-hidden rounded-xl border border-ops-border bg-slate-950">
          {!useMock && selectedCamId && (
            <img
              src={api.streamUrl(selectedCamId, true, false)}
              alt="Camera live reference"
              className="pointer-events-none absolute inset-0 h-full w-full object-cover"
            />
          )}
          <canvas
            ref={canvasRef}
            width={800}
            height={450}
            onClick={handleCanvasClick}
            className="relative z-10 h-full w-full cursor-crosshair"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="font-mono text-[11px] text-ops-muted">
            Draft vertices:{" "}
            <span className="font-semibold text-cyan-300">{draftPoints.length}</span>{" "}
            {draftPoints.length < 3 ? "(click at least 3 points)" : "(ready to commit)"}
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setDraftPoints((p) => p.slice(0, -1))}
              disabled={draftPoints.length === 0}
              className="inline-flex items-center gap-1.5 rounded-lg border border-ops-border bg-ops-card px-3 py-1.5 text-xs text-ops-muted hover:bg-ops-hover disabled:opacity-40"
            >
              <Undo2 className="h-3.5 w-3.5" />
              Undo
            </button>
            <button
              onClick={() => setDraftPoints([])}
              disabled={draftPoints.length === 0}
              className="rounded-lg border border-ops-border bg-ops-card px-3 py-1.5 text-xs text-ops-muted hover:bg-ops-hover disabled:opacity-40"
            >
              Clear
            </button>
            <button
              onClick={commitDraft}
              disabled={draftPoints.length < 3 || saving}
              className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-40"
            >
              {savedNotice ? <Check className="h-3.5 w-3.5" /> : <Save className="h-3.5 w-3.5" />}
              {savedNotice ? "Saved" : saving ? "Saving…" : "Save Polygon"}
            </button>
          </div>
        </div>
      </div>

      {/* Config & existing zones */}
      <div className="space-y-4 xl:col-span-4">
        <div className="rounded-2xl border border-ops-border bg-ops-panel p-4">
          <h3 className="mb-3 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ops-muted">
            <Plus className="h-3.5 w-3.5 text-cyan-400" />
            New Zone Properties
          </h3>
          <div className="space-y-3">
            <label className="block">
              <span className="mb-1 block text-[11px] text-ops-muted">Zone Name</span>
              <input
                value={zoneName}
                onChange={(e) => setZoneName(e.target.value)}
                className="w-full rounded-lg border border-ops-border bg-ops-card px-3 py-2 text-xs text-ops-text outline-none focus:border-cyan-500"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[11px] text-ops-muted">Zone Type</span>
              <div className="grid grid-cols-2 gap-1.5">
                {ZONE_TYPES.map((t) => {
                  const zc = ZONE_COLORS[t];
                  const active = zoneType === t;
                  return (
                    <button
                      key={t}
                      type="button"
                      onClick={() => setZoneType(t)}
                      className={`flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition ${
                        active
                          ? "border-cyan-500/50 bg-cyan-500/15 text-ops-text"
                          : "border-ops-border bg-ops-card text-ops-muted hover:text-ops-text"
                      }`}
                    >
                      <span
                        className="h-2.5 w-2.5 rounded-sm"
                        style={{ backgroundColor: zc.stroke }}
                      />
                      {zc.label}
                    </button>
                  );
                })}
              </div>
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="block">
                <span className="mb-1 block text-[11px] text-ops-muted">Area (m²)</span>
                <input
                  type="number"
                  min="1"
                  value={areaM2}
                  onChange={(e) => setAreaM2(e.target.value)}
                  className="w-full rounded-lg border border-ops-border bg-ops-card px-3 py-2 font-mono text-xs text-ops-text outline-none focus:border-cyan-500"
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-[11px] text-ops-muted">Max Capacity</span>
                <input
                  type="number"
                  min="1"
                  value={maxCap}
                  onChange={(e) => setMaxCap(e.target.value)}
                  className="w-full rounded-lg border border-ops-border bg-ops-card px-3 py-2 font-mono text-xs text-ops-text outline-none focus:border-cyan-500"
                />
              </label>
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-ops-border bg-ops-panel p-4">
          <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-ops-muted">
            Saved Zones ({zones.length})
          </h3>
          <div className="space-y-2">
            {zones.length === 0 ? (
              <div className="rounded-xl border border-dashed border-ops-border py-6 text-center text-xs text-ops-subtle">
                No polygon zones defined for {selectedCamId}.
              </div>
            ) : (
              zones.map((z) => {
                const zc = ZONE_COLORS[z.zone_type];
                return (
                  <div
                    key={z.zone_id}
                    className="flex items-center justify-between rounded-xl border border-ops-border bg-ops-card/80 px-3 py-2.5"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span
                          className="h-2.5 w-2.5 rounded-sm"
                          style={{ backgroundColor: zc.stroke }}
                        />
                        <span className="truncate text-xs font-semibold text-ops-text">
                          {z.name}
                        </span>
                      </div>
                      <p className="font-mono text-[10px] text-ops-muted">
                        {zc.label} · {z.area_m2}m² · {z.points.length} pts
                        {z.max_capacity ? ` · cap ${z.max_capacity}` : ""}
                      </p>
                    </div>
                    <button
                      onClick={() => deleteZone(z.zone_id)}
                      className="rounded-lg p-1.5 text-ops-subtle hover:bg-red-500/15 hover:text-red-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
