import type {
  AlertEvent,
  AuditRecord,
  AuditVerifyResponse,
  CameraConfig,
  CameraRegisterRequest,
  CameraStatusResponse,
  CommanderSearchRequest,
  CommanderSearchResponse,
  HealthResponse,
  PlaybookRequest,
  PlaybookResponse,
  SimulatorInjectRequest,
  TelemetrySnapshot,
  ZonePolygon,
} from "../types/schemas";
import {
  buildMockPlaybook,
  INITIAL_MOCK_ALERTS,
  INITIAL_MOCK_AUDIT,
  INITIAL_MOCK_CAMERAS,
  INITIAL_MOCK_TELEMETRY,
  MOCK_AUDIT_VERIFY_OK,
} from "../data/mockData";

import { loadSettings } from "../lib/settings";

export const getApiBaseUrl = (): string => loadSettings().apiBaseUrl;
export const getWsUrl = (): string => loadSettings().wsUrl;

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"
).replace(/\/$/, "");

export const WS_URL =
  import.meta.env.VITE_WS_URL ||
  API_BASE_URL.replace(/^http/, "ws") + "/ws/events";

export function getInitialMockMode(): boolean {
  const saved = localStorage.getItem("sentinel_use_mock");
  if (saved === "true") return true;
  if (saved === "false") return false;
  return String(import.meta.env.VITE_USE_MOCK ?? "true").toLowerCase() !== "false";
}

export function saveMockMode(useMock: boolean): void {
  localStorage.setItem("sentinel_use_mock", useMock ? "true" : "false");
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${getApiBaseUrl()}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new Error(`HTTP ${res.status}: ${detail || res.statusText}`);
  }
  return (await res.json()) as T;
}

const SEV_RANK = { INFO: 0, WARN: 1, HIGH: 2, CRITICAL: 3 } as const;

export const api = {
  async health(useMock: boolean): Promise<HealthResponse> {
    if (useMock) {
      return {
        status: "ok",
        device: "cpu (mock)",
        fp16_active: false,
        fire_detector_mode: "yolo_finetuned",
        adaptive_frame_skip: true,
        prem_routers_mounted: [],
        active_cameras: INITIAL_MOCK_CAMERAS.length,
      };
    }
    return fetchJson<HealthResponse>("/health");
  },

  async listCameras(useMock: boolean): Promise<CameraStatusResponse[]> {
    if (useMock) return structuredClone(INITIAL_MOCK_CAMERAS);
    return fetchJson<CameraStatusResponse[]>("/api/cameras");
  },

  async registerCamera(
    useMock: boolean,
    req: CameraRegisterRequest
  ): Promise<CameraStatusResponse> {
    if (useMock) {
      const id = `cam-${Math.random().toString(16).slice(2, 6)}`;
      return {
        camera_id: id,
        name: req.name,
        source_type: req.source_type,
        location_label: req.location_label || "Main Zone",
        online: true,
        fps: req.source_type === "simulator" ? 20 : 15,
        stream_url: `${API_BASE_URL}/api/cameras/${id}/stream`,
        privacy_blur_enabled: req.privacy_blur_enabled ?? true,
        active_hazards: [],
        latest_cpi: 18.4,
        flood_mode_enabled: false,
        zones: [],
      };
    }
    return fetchJson<CameraStatusResponse>("/api/cameras/register", {
      method: "POST",
      body: JSON.stringify(req),
    });
  },

  async deleteCamera(useMock: boolean, cameraId: string): Promise<void> {
    if (useMock) return;
    await fetchJson(`/api/cameras/${encodeURIComponent(cameraId)}`, {
      method: "DELETE",
    });
  },

  async togglePrivacy(
    useMock: boolean,
    cameraId: string,
    blurEnabled: boolean
  ): Promise<Partial<CameraConfig>> {
    if (useMock) return { camera_id: cameraId, privacy_blur_enabled: blurEnabled };
    return fetchJson<CameraConfig>(
      `/api/cameras/${encodeURIComponent(cameraId)}/privacy?blur_enabled=${blurEnabled}`,
      { method: "PUT" }
    );
  },

  async toggleFloodMode(
    useMock: boolean,
    cameraId: string,
    enabled: boolean
  ): Promise<Partial<CameraConfig>> {
    if (useMock) return { camera_id: cameraId, flood_mode_enabled: enabled };
    return fetchJson<CameraConfig>(
      `/api/cameras/${encodeURIComponent(cameraId)}/flood_mode?enabled=${enabled}`,
      { method: "PUT" }
    );
  },

  async saveZones(
    useMock: boolean,
    cameraId: string,
    zones: ZonePolygon[]
  ): Promise<Partial<CameraConfig>> {
    if (useMock) return { camera_id: cameraId, zones };
    return fetchJson<CameraConfig>(
      `/api/cameras/${encodeURIComponent(cameraId)}/zones`,
      {
        method: "PUT",
        body: JSON.stringify(zones),
      }
    );
  },

  async listAlerts(useMock: boolean, limit = 50): Promise<AlertEvent[]> {
    if (useMock) return structuredClone(INITIAL_MOCK_ALERTS.slice(0, limit));
    return fetchJson<AlertEvent[]>(`/api/alerts?limit=${limit}`);
  },

  async searchTimeline(
    useMock: boolean,
    req: CommanderSearchRequest,
    localAlerts: AlertEvent[] = INITIAL_MOCK_ALERTS
  ): Promise<CommanderSearchResponse> {
    if (useMock) {
      const q = req.query.trim().toLowerCase();
      const tokens = q.split(/\s+/).filter(Boolean);
      const filtered = localAlerts.filter((e) => {
        if (req.camera_id && e.camera_id !== req.camera_id) return false;
        if (req.hazard_type && e.hazard_type !== req.hazard_type) return false;
        if (req.min_severity && SEV_RANK[e.severity] < SEV_RANK[req.min_severity]) {
          return false;
        }
        return true;
      });
      const scored = filtered
        .map((e) => {
          const hay = `${e.hazard_type} ${e.summary} ${e.camera_id} ${e.severity}`.toLowerCase();
          if (tokens.length === 0) return { e, score: 0.5 + e.confidence * 0.4 };
          const matches = tokens.filter((t) => hay.includes(t)).length;
          return { e, score: matches / tokens.length };
        })
        .filter((item) => tokens.length === 0 || item.score > 0)
        .sort((a, b) => b.score - a.score)
        .slice(0, req.limit ?? 20);

      return {
        query: req.query,
        total_hits: scored.length,
        hits: scored.map(({ e, score }) => ({
          alert_id: e.alert_id,
          camera_id: e.camera_id,
          hazard_type: e.hazard_type,
          severity: e.severity,
          timestamp_utc: e.timestamp_utc,
          score: Number(score.toFixed(2)),
          summary: e.summary,
          redacted_snapshot_url: null,
        })),
        answer:
          scored.length > 0
            ? `Found ${scored.length} matching incident${scored.length === 1 ? "" : "s"} in local offline timeline index.`
            : "No matching events found for your query and filters.",
        provider_used: "local_offline",
      };
    }
    return fetchJson<CommanderSearchResponse>("/api/commander/search", {
      method: "POST",
      body: JSON.stringify(req),
    });
  },

  async generatePlaybook(
    useMock: boolean,
    req: PlaybookRequest
  ): Promise<PlaybookResponse> {
    if (useMock) {
      await new Promise((r) => setTimeout(r, 220));
      return buildMockPlaybook(req);
    }
    return fetchJson<PlaybookResponse>("/api/commander/playbook", {
      method: "POST",
      body: JSON.stringify(req),
    });
  },

  async getTelemetry(useMock: boolean): Promise<TelemetrySnapshot> {
    if (useMock) return structuredClone(INITIAL_MOCK_TELEMETRY);
    return fetchJson<TelemetrySnapshot>("/api/telemetry");
  },

  async getAuditRecords(
    useMock: boolean,
    limit = 50,
    cameraId?: string
  ): Promise<{ records: AuditRecord[]; fallback: boolean }> {
    if (useMock) {
      const list = cameraId
        ? INITIAL_MOCK_AUDIT.filter((r) => r.camera_id === cameraId)
        : INITIAL_MOCK_AUDIT;
      return { records: list.slice(0, limit), fallback: false };
    }
    try {
      const qs = new URLSearchParams({ limit: String(limit) });
      if (cameraId) qs.set("camera_id", cameraId);
      const records = await fetchJson<AuditRecord[]>(`/api/forensics/audit?${qs.toString()}`);
      return { records, fallback: false };
    } catch {
      return { records: [], fallback: true };
    }
  },

  async verifyAudit(useMock: boolean): Promise<AuditVerifyResponse> {
    if (useMock) {
      await new Promise((r) => setTimeout(r, 350));
      return { ...MOCK_AUDIT_VERIFY_OK, verified_at_utc: new Date().toISOString() };
    }
    return fetchJson<AuditVerifyResponse>("/api/forensics/verify", {
      method: "POST",
    });
  },

  async injectSimulator(useMock: boolean, req: SimulatorInjectRequest): Promise<void> {
    if (useMock) return;
    await fetchJson("/api/simulator/inject", {
      method: "POST",
      body: JSON.stringify(req),
    });
  },

  streamUrl(cameraId: string, blur: boolean, overlays = true): string {
    return `${getApiBaseUrl()}/api/cameras/${encodeURIComponent(cameraId)}/stream?blur=${blur}&overlays=${overlays}`;
  },

  reportPdfUrl(incidentId: string): string {
    return `${getApiBaseUrl()}/api/reports/${encodeURIComponent(incidentId)}/pdf`;
  },

  snapshotUrl(recordId: string): string {
    return `${getApiBaseUrl()}/api/forensics/snapshots/${encodeURIComponent(recordId)}`;
  },
};
