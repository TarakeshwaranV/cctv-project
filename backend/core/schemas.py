"""
FROZEN GATE G1 DATA CONTRACTS (Owner: TarakeshwaranV - Member A)
================================================================
Shared Pydantic v2 schemas used across:
  - Member A (TarakeshwaranV): 75% Backend (Core CV, Physics, Hazards, Multi-Cam, VLM Router)
  - Member B (Prem):           25% Backend (Forensics, Alerts, Playbooks, PDF, Simulator, Telemetry)
  - Member C (Harsha):         100% Frontend (React + Vite + TypeScript Dashboard)

Do NOT rename fields without team agreement.
"""
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------------------
# ENUMS
# ------------------------------------------------------------------------------
class CameraSourceType(str, Enum):
    UPLOAD = "upload"
    WEBCAM = "webcam"
    RTSP = "rtsp"
    HLS = "hls"
    SIMULATOR = "simulator"


class ZoneType(str, Enum):
    EXIT = "exit"
    CHOKE_POINT = "choke_point"
    RESTRICTED = "restricted"
    FLOOD_ZONE = "flood_zone"
    ROI = "roi"


class HazardType(str, Enum):
    CROWD_CRUSH = "crowd_crush"
    CROWD_SURGE = "crowd_surge"
    FIRE = "fire"
    SMOKE = "smoke"
    FALL = "fall"
    BLOCKED_EXIT = "blocked_exit"
    RESTRICTED_ENTRY = "restricted_entry"
    WATERLOGGING = "waterlogging"
    UNATTENDED_ITEM = "unattended_item"
    SPILLOVER = "spillover"
    VIOLENCE = "violence"
    STAMPEDE_PANIC = "stampede_panic"
    WEAPON = "weapon"


class Severity(str, Enum):
    INFO = "INFO"
    WARN = "WARN"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class LLMProviderUsed(str, Enum):
    GROQ = "groq"
    GEMINI = "gemini"
    LOCAL_OFFLINE = "local_offline"


class PlaybookLanguage(str, Enum):
    EN = "en"
    HI = "hi"
    TA = "ta"


class SimulatorEventType(str, Enum):
    NORMAL = "normal"
    SURGE = "surge"
    BLOCK_EXIT = "block_exit"
    FIRE = "fire"
    RESET = "reset"


# ------------------------------------------------------------------------------
# CAMERA & ZONE CONTRACTS
# ------------------------------------------------------------------------------
class ZonePolygon(BaseModel):
    zone_id: str
    name: str
    zone_type: ZoneType
    points: List[Tuple[float, float]] = Field(..., description="Normalized [0..1] (x, y) polygon vertices")
    area_m2: float = Field(default=25.0, gt=0, description="Calibrated real-world ROI area in m^2 for density rho(t)")
    max_capacity: Optional[int] = Field(default=None, ge=1)


class CameraConfig(BaseModel):
    camera_id: str
    name: str
    source_type: CameraSourceType
    source_uri: str = Field(..., description="File path, webcam index ('0'), RTSP/HTTP URL, HLS URL, or 'sim'")
    location_label: str = "Main Zone"
    linked_camera_ids: List[str] = Field(default_factory=list, description="Downstream cameras for spillover correlation")
    privacy_blur_enabled: bool = True
    plate_mask_enabled: bool = True
    flood_mode_enabled: bool = False
    roi_area_m2: float = Field(default=40.0, gt=0)
    zones: List[ZonePolygon] = Field(default_factory=list)
    active: bool = True


class CameraRegisterRequest(BaseModel):
    name: str
    source_type: CameraSourceType
    source_uri: str
    location_label: str = "Main Zone"
    linked_camera_ids: List[str] = Field(default_factory=list)
    roi_area_m2: float = Field(default=40.0, gt=0)
    privacy_blur_enabled: bool = True
    plate_mask_enabled: bool = True


class CameraStatusResponse(BaseModel):
    camera_id: str
    name: str
    source_type: CameraSourceType
    location_label: str
    online: bool
    fps: float = 0.0
    stream_url: str
    privacy_blur_enabled: bool = True
    active_hazards: List[HazardType] = Field(default_factory=list)
    latest_cpi: float = 0.0


# ------------------------------------------------------------------------------
# CROWD PHYSICS METRICS (MOD 1)
# CPI(t) = clip(w1*rho + w2*tau_flow + w3*Var(v) + w4*S_hat(t+dt), 0, 100)
# ------------------------------------------------------------------------------
class CrowdMetrics(BaseModel):
    timestamp_utc: str = Field(default_factory=utc_now_iso)
    camera_id: str
    people_count: int = 0
    density_rho_per_m2: float = 0.0
    density_norm: float = Field(default=0.0, ge=0.0, le=1.0)
    turbulence_tau_flow: float = Field(default=0.0, ge=0.0, le=1.0)
    velocity_var_norm: float = Field(default=0.0, ge=0.0, le=1.0)
    surge_forecast_norm: float = Field(default=0.0, ge=0.0, le=1.0)
    forecast_horizon_min: int = 5
    eta_to_critical_min: Optional[float] = None
    inflow_rate_per_min: float = 0.0
    outflow_rate_per_min: float = 0.0
    cpi_score: float = Field(default=0.0, ge=0.0, le=100.0)
    risk_level: Severity = Severity.INFO


# ------------------------------------------------------------------------------
# ALERTS & EVENTS (MOD 2, MOD 4, MOD 6)
# ------------------------------------------------------------------------------
class BoundingBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    track_id: Optional[int] = None


class AlertEvent(BaseModel):
    alert_id: str
    incident_id: Optional[str] = None
    camera_id: str
    linked_camera_id: Optional[str] = None
    hazard_type: HazardType
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    timestamp_utc: str = Field(default_factory=utc_now_iso)
    cpi_score: float = Field(default=0.0, ge=0.0, le=100.0)
    persistence_hits: int = Field(default=1, description="k hits inside window N")
    persistence_window: int = Field(default=6, description="window size N")
    zone_id: Optional[str] = None
    summary: str
    boxes: List[BoundingBox] = Field(default_factory=list)
    redacted_snapshot_path: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


# ------------------------------------------------------------------------------
# INCIDENT COMMANDER (MOD 5)
# ------------------------------------------------------------------------------
class CommanderSearchRequest(BaseModel):
    query: str
    camera_id: Optional[str] = None
    hazard_type: Optional[HazardType] = None
    min_severity: Optional[Severity] = None
    limit: int = Field(default=10, ge=1, le=50)


class CommanderSearchHit(BaseModel):
    alert_id: str
    camera_id: str
    hazard_type: HazardType
    severity: Severity
    timestamp_utc: str
    score: float
    summary: str
    redacted_snapshot_url: Optional[str] = None


class CommanderSearchResponse(BaseModel):
    query: str
    total_hits: int
    hits: List[CommanderSearchHit]
    answer: str
    provider_used: LLMProviderUsed


class PlaybookRequest(BaseModel):
    alert_id: Optional[str] = None
    hazard_type: HazardType
    severity: Severity
    camera_id: str
    location_label: str = "Main Zone"
    cpi_score: float = 0.0
    language: PlaybookLanguage = PlaybookLanguage.EN
    extra_context: str = ""


class PlaybookResponse(BaseModel):
    hazard_type: HazardType
    severity: Severity
    language: PlaybookLanguage
    provider_used: LLMProviderUsed
    situation_summary: str
    immediate_actions: List[str]
    pa_announcement: str
    sms_dispatch: str
    generated_at_utc: str = Field(default_factory=utc_now_iso)


# ------------------------------------------------------------------------------
# FORENSIC SHA-256 HASH CHAIN (MOD 6 - PREM)
# H_n = SHA-256(H_{n-1} || digest(frame_red) || canonical_json(meta) || UTC)
# ------------------------------------------------------------------------------
class AuditRecord(BaseModel):
    index: int
    record_id: str
    alert_id: str
    camera_id: str
    hazard_type: HazardType
    severity: Severity
    timestamp_utc: str
    prev_hash: str
    frame_digest_sha256: str
    metadata_json: str
    record_hash: str
    redacted_snapshot_path: Optional[str] = None


class AuditVerifyResponse(BaseModel):
    valid: bool
    checked_records: int
    broken_index: Optional[int] = None
    broken_record_id: Optional[str] = None
    message: str
    verified_at_utc: str = Field(default_factory=utc_now_iso)


# ------------------------------------------------------------------------------
# SIMULATOR & TELEMETRY (MOD 6 - PREM)
# ------------------------------------------------------------------------------
class SimulatorInjectRequest(BaseModel):
    camera_id: str = "sim-01"
    event_type: SimulatorEventType
    intensity: float = Field(default=0.8, ge=0.1, le=1.0)


class TelemetrySnapshot(BaseModel):
    timestamp_utc: str = Field(default_factory=utc_now_iso)
    active_cameras: int = 0
    avg_fps: float = 0.0
    avg_latency_ms: float = 0.0
    cpu_percent: float = 0.0
    ram_used_mb: float = 0.0
    gpu_name: str = "NVIDIA GeForce RTX 2050"
    vram_used_mb: float = 0.0
    vram_total_mb: float = 4096.0
    total_frames_processed: int = 0
    cloud_vlm_calls_made: int = 0
    cloud_vlm_calls_avoided: int = 0
    api_calls_saved_percent: float = 100.0
    active_provider: LLMProviderUsed = LLMProviderUsed.LOCAL_OFFLINE


# ------------------------------------------------------------------------------
# WEBSOCKET ENVELOPE (/ws/events)
# ------------------------------------------------------------------------------
class WebSocketEvent(BaseModel):
    event: str = Field(..., description="metrics | alert | telemetry | spillover | status")
    timestamp_utc: str = Field(default_factory=utc_now_iso)
    payload: Dict[str, Any]
