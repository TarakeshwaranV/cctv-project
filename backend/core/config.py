"""Centralized application settings loaded from `.env`."""
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]
_MODELS_DIR = _REPO_ROOT / "data" / "models"


def _first_existing(*candidates: str | Path) -> str:
    for c in candidates:
        p = Path(c)
        if not p.is_absolute():
            p = _REPO_ROOT / p
        if p.is_file():
            return str(p)
    return str(candidates[-1])


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App & Server
    app_env: str = "development"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    # Hardware & Inference (auto CUDA FP16 -> CPU / ONNX fallback)
    device: str = "cuda:0"
    use_fp16: bool = True
    use_onnx_on_cpu: bool = True
    input_size: int = 640
    cpu_input_size: int = 480
    yolo_model_path: str = "yolov8n.pt"
    yolo_pose_model_path: str = "yolov8n-pose.pt"
    fire_model_path: str = ""
    adaptive_frame_skip: bool = True
    base_frame_stride: int = 2
    surge_frame_stride: int = 1

    # Uploaded Video Analysis
    video_analysis_mode: str = "balanced"  # fast | balanced | full
    video_enable_fall_detection: bool = True
    video_enable_waterlogging: bool = True
    video_enable_unattended_items: bool = True
    video_enable_violence_panic: bool = True
    video_enable_weapons: bool = True
    video_unattended_seconds: float = 8.0
    video_max_evidence_frames: int = 60

    # Live 10s Pre / 10s Post Incident Video Clip Ring Buffer
    clip_recorder_enabled: bool = True
    clip_pre_seconds: float = 10.0
    clip_post_seconds: float = 10.0
    clip_buffer_fps: float = 8.0
    clip_max_width: int = 960
    clip_jpeg_quality: int = 72
    clip_cooldown_seconds: float = 30.0

    # Weapon / Threat Detection (gun, knife, sword/blade, grenade, explosive)
    weapon_model_path: str = ""
    weapon_conf_threshold: float = 0.45
    weapon_enabled: bool = True
    weapon_persistence_k: int = 3
    weapon_persistence_n: int = 5

    # Violence / Fight / Stampede-Panic Detection
    violence_enabled: bool = True
    violence_limb_speed_thresh: float = 1.8     # torso heights per second
    violence_pair_dist_ratio: float = 1.35      # max center dist / avg person height
    panic_radial_thresh: float = 0.42
    panic_turbulence_thresh: float = 0.72
    panic_speed_jump_ratio: float = 1.9

    # Privacy Gate (Mod 4)
    privacy_blur_enabled: bool = True
    privacy_blur_mode: str = "gaussian"  # gaussian | pixelate
    privacy_blur_kernel: int = 51
    privacy_plate_mask_enabled: bool = True

    # Crowd Pressure Index (Mod 1) — weights sum to 100
    cpi_w1_density: float = 35.0
    cpi_w2_turbulence: float = 25.0
    cpi_w3_velocity_var: float = 20.0
    cpi_w4_surge_forecast: float = 20.0
    cpi_max_density_per_m2: float = 5.0
    cpi_forecast_horizon_min: int = 5
    cpi_warn_threshold: float = 40.0
    cpi_high_threshold: float = 70.0
    cpi_critical_threshold: float = 85.0

    # Multi-Hazard & Temporal Persistence (Mod 2)
    persistence_k: int = 4
    persistence_n: int = 6
    fire_conf_threshold: float = 0.38
    fall_torso_angle_deg: float = 55.0
    fall_aspect_ratio_min: float = 1.15
    fall_dwell_seconds_t_fall: float = 3.0
    unattended_bag_seconds: float = 30.0
    unattended_bag_owner_dist_px: float = 120.0
    flood_mode_enabled: bool = False

    # Multi-Camera Spillover (Mod 4)
    spillover_delta_t_seconds: float = 45.0

    # VLM Router (Mod 5)
    llm_provider: str = "auto"  # auto | groq | gemini | local_offline
    groq_api_key: str = ""
    groq_vision_model: str = "qwen/qwen3.8-27b"
    groq_text_model: str = "llama-3.3-70b-versatile"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    vlm_max_image_side: int = 640
    vlm_jpeg_quality: int = 75

    # Forensics, Alerts & Webhooks (Mod 6)
    database_url: str = "sqlite:///data/sentinel.db"
    genesis_hash: str = "0" * 64
    alert_cooldown_seconds: int = 45
    webhook_enabled: bool = False
    discord_webhook_url: str = ""
    slack_webhook_url: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    webhook_send_blurred_snapshot: bool = False

    # Live Camera Persistence & Safety
    camera_persist_enabled: bool = True
    rtsp_transport: str = "tcp"
    rtsp_reconnect_max_sec: float = 15.0

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_device(self) -> str:
        """Auto-detect CUDA and fall back cleanly to 'cpu' on GPU-less laptops/PCs."""
        req = (self.device or "auto").strip().lower()
        if req == "cpu":
            return "cpu"
        try:
            import torch
            if torch.cuda.is_available():
                return self.device if req.startswith("cuda") else "cuda:0"
        except Exception:
            pass
        return "cpu"

    @property
    def resolved_fp16(self) -> bool:
        return bool(self.use_fp16 and "cuda" in self.resolved_device)

    @property
    def is_cpu(self) -> bool:
        return self.resolved_device == "cpu"

    @property
    def resolved_input_size(self) -> int:
        return self.cpu_input_size if self.is_cpu else self.input_size

    @property
    def resolved_yolo_model(self) -> str:
        """Pick fastest/most-accurate available general detector (ONNX on CPU if present)."""
        candidates: List[Path] = []
        if self.is_cpu and self.use_onnx_on_cpu:
            candidates.extend([
                _MODELS_DIR / "yolo26n.onnx",
                _MODELS_DIR / "yolo11n.onnx",
                _MODELS_DIR / "yolov8n.onnx",
            ])
        candidates.extend([
            _MODELS_DIR / "yolo26n.pt",
            _MODELS_DIR / "yolo11n.pt",
            Path(self.yolo_model_path),
            _REPO_ROOT / "yolov8n.pt",
        ])
        for c in candidates:
            p = c if c.is_absolute() else _REPO_ROOT / c
            if p.is_file():
                return str(p)
        return self.yolo_model_path

    @property
    def resolved_pose_model(self) -> str:
        """Pick fastest/most-accurate available pose detector."""
        candidates: List[Path] = []
        if self.is_cpu and self.use_onnx_on_cpu:
            candidates.extend([
                _MODELS_DIR / "yolo26n-pose.onnx",
                _MODELS_DIR / "yolo11n-pose.onnx",
                _MODELS_DIR / "yolov8n-pose.onnx",
            ])
        candidates.extend([
            _MODELS_DIR / "yolo26n-pose.pt",
            _MODELS_DIR / "yolo11n-pose.pt",
            Path(self.yolo_pose_model_path),
            _REPO_ROOT / "yolov8n-pose.pt",
        ])
        for c in candidates:
            p = c if c.is_absolute() else _REPO_ROOT / c
            if p.is_file():
                return str(p)
        return self.yolo_pose_model_path

    @property
    def resolved_fire_model(self) -> str:
        """Auto-discover fine-tuned fire/smoke weights if FIRE_MODEL_PATH is unset."""
        if self.fire_model_path:
            p = Path(self.fire_model_path)
            if not p.is_absolute():
                p = _REPO_ROOT / p
            if p.is_file():
                return str(p)
            return self.fire_model_path
        candidates: List[Path] = []
        if self.is_cpu and self.use_onnx_on_cpu:
            candidates.extend([
                _MODELS_DIR / "fire_smoke_yolov8n.onnx",
                _MODELS_DIR / "fire_smoke_yolo11n.onnx",
            ])
        candidates.extend([
            _MODELS_DIR / "fire_smoke_yolo11n.pt",
            _MODELS_DIR / "fire_smoke_yolov8n.pt",
            _MODELS_DIR / "fire_smoke.pt",
        ])
        for c in candidates:
            if c.is_file():
                return str(c)
        return ""

    @property
    def resolved_weapon_model(self) -> str:
        """Auto-discover fine-tuned weapon/threat weights (gun, knife, grenade, explosive)."""
        if self.weapon_model_path:
            p = Path(self.weapon_model_path)
            if not p.is_absolute():
                p = _REPO_ROOT / p
            if p.is_file():
                return str(p)
            return self.weapon_model_path
        candidates: List[Path] = []
        if self.is_cpu and self.use_onnx_on_cpu:
            candidates.extend([
                _MODELS_DIR / "weapon_gun_knife_yolo11n.onnx",
                _MODELS_DIR / "threat_detection_yolov8n.onnx",
            ])
        candidates.extend([
            _MODELS_DIR / "weapon_gun_knife_yolo11n.pt",
            _MODELS_DIR / "threat_detection_yolov8n.pt",
            _MODELS_DIR / "weapon_detector.pt",
        ])
        for c in candidates:
            if c.is_file():
                return str(c)
        return ""

    @property
    def resolved_database_path(self) -> Path:
        url = self.database_url
        if url.startswith("sqlite:///"):
            rel = url[len("sqlite:///"):]
            p = Path(rel)
            if not p.is_absolute():
                p = _REPO_ROOT / p
            return p
        return _REPO_ROOT / "data" / "sentinel.db"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
