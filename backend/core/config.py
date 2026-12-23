"""Centralized application settings loaded from `.env`."""
from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App & Server
    app_env: str = "development"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    # Hardware & Inference (RTX 2050 4 GB VRAM)
    device: str = "cuda:0"
    use_fp16: bool = True
    input_size: int = 640
    yolo_model_path: str = "yolov8n.pt"
    yolo_pose_model_path: str = "yolov8n-pose.pt"
    fire_model_path: str = ""
    adaptive_frame_skip: bool = True
    base_frame_stride: int = 2
    surge_frame_stride: int = 1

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
    fall_torso_angle_deg: float = 55.0
    fall_aspect_ratio_min: float = 1.15
    fall_dwell_seconds_t_fall: float = 4.0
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

    # Forensics, Alerts & Webhooks (Mod 6 - Prem)
    database_url: str = "sqlite:///data/sentinel.db"
    genesis_hash: str = "0" * 64
    alert_cooldown_seconds: int = 45
    webhook_enabled: bool = False
    discord_webhook_url: str = ""
    slack_webhook_url: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    webhook_send_blurred_snapshot: bool = False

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


@lru_cache()
def get_settings() -> Settings:
    return Settings()
