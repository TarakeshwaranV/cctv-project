/**
 * Strict TypeScript mirror of `backend/core/schemas.py` (Frozen Gate G1 Contract).
 */

export type CameraSourceType = "upload" | "webcam" | "rtsp" | "hls" | "simulator";

export type ZoneType = "exit" | "choke_point" | "restricted" | "flood_zone" | "roi";

export type HazardType =
  | "crowd_crush"
  | "crowd_surge"
  | "fire"
  | "smoke"
  | "fall"
  | "blocked_exit"
  | "restricted_entry"
  | "waterlogging"
  | "unattended_item"
  | "spillover";

export type Severity = "INFO" | "WARN" | "HIGH" | "CRITICAL";

export type LLMProviderUsed = "groq" | "gemini" | "local_offline";

export type PlaybookLanguage = "en" | "hi" | "ta";

export type SimulatorEventType = "normal" | "surge" | "block_exit" | "fire" | "reset";

export interface ZonePolygon {
  zone_id: string;
  name: string;
  zone_type: ZoneType;
  points: [number, number][];
  area_m2: number;
  max_capacity?: number | null;
}

export interface CameraConfig {
  camera_id: string;
  name: string;
  source_type: CameraSourceType;
  source_uri: string;
  location_label: string;
  linked_camera_ids: string[];
  privacy_blur_enabled: boolean;
  plate_mask_enabled: boolean;
  flood_mode_enabled: boolean;
  roi_area_m2: number;
  zones: ZonePolygon[];
  active: boolean;
}

export interface CameraRegisterRequest {
  name: string;
  source_type: CameraSourceType;
  source_uri: string;
  location_label?: string;
  linked_camera_ids?: string[];
  roi_area_m2?: number;
  privacy_blur_enabled?: boolean;
  plate_mask_enabled?: boolean;
}

export interface CameraStatusResponse {
  camera_id: string;
  name: string;
  source_type: CameraSourceType;
  location_label: string;
  online: boolean;
  fps: number;
  stream_url: string;
  privacy_blur_enabled: boolean;
  active_hazards: HazardType[];
  latest_cpi: number;
  flood_mode_enabled?: boolean;
  zones?: ZonePolygon[];
}

export interface CrowdMetrics {
  timestamp_utc: string;
  camera_id: string;
  people_count: number;
  density_rho_per_m2: number;
  density_norm: number;
  turbulence_tau_flow: number;
  velocity_var_norm: number;
  surge_forecast_norm: number;
  forecast_horizon_min: number;
  eta_to_critical_min: number | null;
  inflow_rate_per_min: number;
  outflow_rate_per_min: number;
  cpi_score: number;
  risk_level: Severity;
}

export interface BoundingBox {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  label: string;
  confidence: number;
  track_id?: number | null;
}

export interface AlertEvent {
  alert_id: string;
  incident_id?: string | null;
  camera_id: string;
  linked_camera_id?: string | null;
  hazard_type: HazardType;
  severity: Severity;
  confidence: number;
  timestamp_utc: string;
  cpi_score: number;
  persistence_hits: number;
  persistence_window: number;
  zone_id?: string | null;
  summary: string;
  boxes: BoundingBox[];
  redacted_snapshot_path?: string | null;
  metadata: Record<string, unknown>;
}

export interface CommanderSearchRequest {
  query: string;
  camera_id?: string | null;
  hazard_type?: HazardType | null;
  min_severity?: Severity | null;
  limit?: number;
}

export interface CommanderSearchHit {
  alert_id: string;
  camera_id: string;
  hazard_type: HazardType;
  severity: Severity;
  timestamp_utc: string;
  score: number;
  summary: string;
  redacted_snapshot_url?: string | null;
}

export interface CommanderSearchResponse {
  query: string;
  total_hits: number;
  hits: CommanderSearchHit[];
  answer: string;
  provider_used: LLMProviderUsed;
}

export interface PlaybookRequest {
  alert_id?: string | null;
  hazard_type: HazardType;
  severity: Severity;
  camera_id: string;
  location_label: string;
  cpi_score: number;
  language: PlaybookLanguage;
  extra_context?: string;
}

export interface PlaybookResponse {
  hazard_type: HazardType;
  severity: Severity;
  language: PlaybookLanguage;
  provider_used: LLMProviderUsed;
  situation_summary: string;
  immediate_actions: string[];
  pa_announcement: string;
  sms_dispatch: string;
  generated_at_utc: string;
}

export interface AuditRecord {
  index: number;
  record_id: string;
  alert_id: string;
  camera_id: string;
  hazard_type: HazardType;
  severity: Severity;
  timestamp_utc: string;
  prev_hash: string;
  frame_digest_sha256: string;
  metadata_json: string;
  record_hash: string;
  redacted_snapshot_path?: string | null;
}

export interface AuditVerifyResponse {
  valid: boolean;
  checked_records: number;
  broken_index: number | null;
  broken_record_id: string | null;
  message: string;
  verified_at_utc: string;
}

export interface SimulatorInjectRequest {
  camera_id: string;
  event_type: SimulatorEventType;
  intensity: number;
}

export interface TelemetrySnapshot {
  timestamp_utc: string;
  active_cameras: number;
  avg_fps: number;
  avg_latency_ms: number;
  cpu_percent: number;
  ram_used_mb: number;
  gpu_name: string;
  vram_used_mb: number;
  vram_total_mb: number;
  total_frames_processed: number;
  cloud_vlm_calls_made: number;
  cloud_vlm_calls_avoided: number;
  api_calls_saved_percent: number;
  active_provider: LLMProviderUsed;
}

export interface HealthResponse {
  status: string;
  device: string;
  fp16_active: boolean;
  fire_detector_mode: string;
  adaptive_frame_skip: boolean;
  prem_routers_mounted: string[];
  active_cameras: number;
}

export interface WebSocketEvent {
  event: "metrics" | "alert" | "telemetry" | "spillover" | "status";
  timestamp_utc: string;
  payload: Record<string, unknown>;
}

export type NavTab = "live" | "zones" | "timeline" | "forensics" | "simulator";
