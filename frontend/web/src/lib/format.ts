import type { HazardType, LLMProviderUsed, Severity, ZoneType } from "../types/schemas";

export const ALL_HAZARDS: HazardType[] = [
  "crowd_crush",
  "crowd_surge",
  "fire",
  "smoke",
  "fall",
  "blocked_exit",
  "restricted_entry",
  "waterlogging",
  "unattended_item",
  "spillover",
];

export const HAZARD_META: Record<HazardType, { label: string; short: string; color: string }> = {
  crowd_crush: { label: "Crowd Crush", short: "Crush", color: "#ef4444" },
  crowd_surge: { label: "Crowd Surge", short: "Surge", color: "#f97316" },
  fire: { label: "Fire / Flame", short: "Fire", color: "#f43f5e" },
  smoke: { label: "Early Smoke", short: "Smoke", color: "#a855f7" },
  fall: { label: "Human Fall", short: "Fall", color: "#fb923c" },
  blocked_exit: { label: "Blocked Exit", short: "Exit Block", color: "#eab308" },
  restricted_entry: { label: "Restricted Entry", short: "Restricted", color: "#facc15" },
  waterlogging: { label: "Waterlogging", short: "Flood", color: "#38bdf8" },
  unattended_item: { label: "Unattended Item", short: "Bag", color: "#c084fc" },
  spillover: { label: "Cross-Cam Spillover", short: "Spillover", color: "#06b6d4" },
};

export const SEVERITY_STYLES: Record<
  Severity,
  { badge: string; dot: string; ring: string; text: string; hex: string }
> = {
  INFO: {
    badge: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    dot: "bg-emerald-400",
    ring: "ring-emerald-500/30",
    text: "text-emerald-300",
    hex: "#10b981",
  },
  WARN: {
    badge: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    dot: "bg-amber-400",
    ring: "ring-amber-500/30",
    text: "text-amber-300",
    hex: "#f59e0b",
  },
  HIGH: {
    badge: "bg-orange-500/15 text-orange-300 border-orange-500/35",
    dot: "bg-orange-400",
    ring: "ring-orange-500/35",
    text: "text-orange-300",
    hex: "#f97316",
  },
  CRITICAL: {
    badge: "bg-red-500/20 text-red-200 border-red-500/50",
    dot: "bg-red-500 animate-pulse",
    ring: "ring-red-500/50",
    text: "text-red-300",
    hex: "#ef4444",
  },
};

export const ZONE_COLORS: Record<ZoneType, { stroke: string; fill: string; label: string }> = {
  exit: { stroke: "#10b981", fill: "rgba(16, 185, 129, 0.16)", label: "Exit Gate" },
  choke_point: { stroke: "#f59e0b", fill: "rgba(245, 158, 11, 0.18)", label: "Choke Point" },
  restricted: { stroke: "#ef4444", fill: "rgba(239, 68, 68, 0.18)", label: "Restricted" },
  flood_zone: { stroke: "#38bdf8", fill: "rgba(56, 189, 248, 0.18)", label: "Flood Zone" },
  roi: { stroke: "#06b6d4", fill: "rgba(6, 182, 212, 0.12)", label: "ROI Area" },
};

export const PROVIDER_META: Record<LLMProviderUsed, { label: string; style: string }> = {
  groq: {
    label: "GROQ VLM",
    style: "bg-cyan-500/15 text-cyan-200 border-cyan-500/35",
  },
  gemini: {
    label: "GEMINI 2.5",
    style: "bg-indigo-500/15 text-indigo-200 border-indigo-500/35",
  },
  local_offline: {
    label: "LOCAL OFFLINE",
    style: "bg-emerald-500/15 text-emerald-200 border-emerald-500/30",
  },
};

export function cpiSeverity(
  cpi: number,
  thresholds?: { warn?: number; high?: number; critical?: number }
): Severity {
  const warn = thresholds?.warn ?? 40;
  const high = thresholds?.high ?? 70;
  const crit = thresholds?.critical ?? 85;
  if (cpi >= crit) return "CRITICAL";
  if (cpi >= high) return "HIGH";
  if (cpi >= warn) return "WARN";
  return "INFO";
}

export function formatUtcTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().slice(11, 19) + " UTC";
}

export function formatUtcDateTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().replace("T", " ").slice(0, 19);
}

export function shortHash(h: string, len = 10): string {
  if (!h) return "—";
  if (h.length <= len * 2) return h;
  return `${h.slice(0, len)}…${h.slice(-6)}`;
}

let audioCtx: AudioContext | null = null;

export function playAlertChime(severity: Severity): void {
  try {
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    if (!audioCtx) audioCtx = new AudioCtx();
    if (audioCtx.state === "suspended") {
      void audioCtx.resume();
    }
    const now = audioCtx.currentTime;
    const tones =
      severity === "CRITICAL" ? [880, 660, 880] : severity === "HIGH" ? [740, 587] : [523];
    tones.forEach((freq, idx) => {
      if (!audioCtx) return;
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.type = severity === "CRITICAL" ? "sawtooth" : "sine";
      osc.frequency.setValueAtTime(freq, now + idx * 0.14);
      gain.gain.setValueAtTime(0.001, now + idx * 0.14);
      gain.gain.exponentialRampToValueAtTime(0.06, now + idx * 0.14 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + idx * 0.14 + 0.12);
      osc.connect(gain);
      gain.connect(audioCtx.destination);
      osc.start(now + idx * 0.14);
      osc.stop(now + idx * 0.14 + 0.13);
    });
  } catch {
    // Ignore autoplay errors until user interacts
  }
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}
