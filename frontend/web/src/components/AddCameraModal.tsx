import { useState } from "react";
import { X } from "lucide-react";
import type { CameraRegisterRequest, CameraSourceType } from "../types/schemas";

interface AddCameraModalProps {
  open: boolean;
  onClose: () => void;
  onSubmit: (req: CameraRegisterRequest) => Promise<void>;
}

const SOURCE_OPTIONS: { value: CameraSourceType; label: string; placeholder: string }[] = [
  { value: "upload", label: "Local Video File (MP4/MOV/AVI)", placeholder: "data/datasets/01_crowd_crush/intel_people_detection.mp4" },
  { value: "webcam", label: "Laptop / USB Webcam", placeholder: "0" },
  { value: "rtsp", label: "RTSP / Phone IP Camera", placeholder: "rtsp://192.168.1.10:8080/h264_ulaw.sdp" },
  { value: "hls", label: "HLS Live Stream (.m3u8)", placeholder: "https://example.com/stream.m3u8" },
  { value: "simulator", label: "Synthetic Stress Simulator", placeholder: "sim" },
];

export function AddCameraModal({ open, onClose, onSubmit }: AddCameraModalProps) {
  const [name, setName] = useState("");
  const [sourceType, setSourceType] = useState<CameraSourceType>("webcam");
  const [sourceUri, setSourceUri] = useState("0");
  const [locationLabel, setLocationLabel] = useState("Main Gate");
  const [roiArea, setRoiArea] = useState("40");
  const [privacyBlur, setPrivacyBlur] = useState(true);
  const [plateMask, setPlateMask] = useState(true);
  const [linked, setLinked] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!open) return null;

  const currentSource = SOURCE_OPTIONS.find((s) => s.value === sourceType)!;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !sourceUri.trim()) {
      setError("Camera name and source URI are required.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await onSubmit({
        name: name.trim(),
        source_type: sourceType,
        source_uri: sourceUri.trim(),
        location_label: locationLabel.trim() || "Main Zone",
        roi_area_m2: Math.max(1, Number(roiArea) || 40),
        privacy_blur_enabled: privacyBlur,
        plate_mask_enabled: plateMask,
        linked_camera_ids: linked
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setName("");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to register camera.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-2xl border border-ops-border bg-ops-panel shadow-2xl">
        <div className="flex items-center justify-between border-b border-ops-border px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-ops-text">Register Camera Stream</h2>
            <p className="text-[11px] text-ops-muted">
              Connects to POST <code className="font-mono text-cyan-300">/api/cameras/register</code>
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-ops-muted hover:bg-ops-hover hover:text-ops-text"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-5">
          {error && (
            <div className="rounded-lg border border-red-500/40 bg-red-500/15 px-3 py-2 text-xs text-red-200">
              {error}
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ops-muted">Camera Name</span>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="West Exit Gate"
                className="w-full rounded-lg border border-ops-border bg-ops-card px-3 py-2 text-xs text-ops-text outline-none focus:border-cyan-500"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ops-muted">Location Label</span>
              <input
                value={locationLabel}
                onChange={(e) => setLocationLabel(e.target.value)}
                placeholder="North Concourse"
                className="w-full rounded-lg border border-ops-border bg-ops-card px-3 py-2 text-xs text-ops-text outline-none focus:border-cyan-500"
              />
            </label>
          </div>

          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ops-muted">Source Type</span>
            <select
              value={sourceType}
              onChange={(e) => {
                const next = e.target.value as CameraSourceType;
                setSourceType(next);
                setSourceUri(next === "webcam" ? "0" : next === "simulator" ? "sim" : "");
              }}
              className="w-full rounded-lg border border-ops-border bg-ops-card px-3 py-2 text-xs text-ops-text outline-none focus:border-cyan-500"
            >
              {SOURCE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="mb-1 block text-[11px] font-medium text-ops-muted">Source URI / Index</span>
            <input
              value={sourceUri}
              onChange={(e) => setSourceUri(e.target.value)}
              placeholder={currentSource.placeholder}
              className="w-full rounded-lg border border-ops-border bg-ops-card px-3 py-2 font-mono text-xs text-ops-text outline-none focus:border-cyan-500"
            />
          </label>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ops-muted">
                ROI Area (m²) for ρ(t)
              </span>
              <input
                type="number"
                min="1"
                step="1"
                value={roiArea}
                onChange={(e) => setRoiArea(e.target.value)}
                className="w-full rounded-lg border border-ops-border bg-ops-card px-3 py-2 font-mono text-xs text-ops-text outline-none focus:border-cyan-500"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium text-ops-muted">
                Linked Spillover Cams
              </span>
              <input
                value={linked}
                onChange={(e) => setLinked(e.target.value)}
                placeholder="cam-02, cam-03"
                className="w-full rounded-lg border border-ops-border bg-ops-card px-3 py-2 font-mono text-xs text-ops-text outline-none focus:border-cyan-500"
              />
            </label>
          </div>

          <div className="flex flex-wrap gap-4 rounded-xl border border-ops-border bg-ops-card/60 px-3.5 py-2.5">
            <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-ops-muted">
              <input
                type="checkbox"
                checked={privacyBlur}
                onChange={(e) => setPrivacyBlur(e.target.checked)}
                className="accent-cyan-500"
              />
              Edge Face Blur
            </label>
            <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-ops-muted">
              <input
                type="checkbox"
                checked={plateMask}
                onChange={(e) => setPlateMask(e.target.checked)}
                className="accent-cyan-500"
              />
              License Plate Masking
            </label>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-ops-border px-4 py-2 text-xs text-ops-muted hover:bg-ops-hover"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-60"
            >
              {busy ? "Registering…" : "Register & Start Stream"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
