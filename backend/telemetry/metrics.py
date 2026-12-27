"""
Telemetry & Rolling Metrics Collector (Task B14)
Owner: Prem (Member B, 25% Backend)

Records rolling FPS, latency ms, CPU/RAM (psutil), VRAM (nvidia-ml-py with safe
0 fallback on CPU-only PCs), and API calls saved %, persisting CrowdMetrics
snapshots into SQLite for ReportLab PDF CPI trend charts.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import Deque, Optional, Tuple

from backend.core.schemas import CrowdMetrics, LLMProviderUsed, Severity, TelemetrySnapshot
from backend.forensics.db import MetricsRow, session_scope


def read_gpu_vram_mb() -> Tuple[str, float, float]:
    """Return (gpu_name, vram_used_mb, vram_total_mb) with safe CPU-only fallback."""
    try:
        import pynvml

        pynvml.nvmlInit()
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        info = pynvml.nvmlDeviceGetMemoryInfo(handle)
        name = pynvml.nvmlDeviceGetName(handle)
        if isinstance(name, bytes):
            name = name.decode("utf-8", errors="ignore")
        return str(name), round(info.used / (1024 * 1024), 1), round(info.total / (1024 * 1024), 1)
    except Exception:
        return "CPU-Only (No CUDA GPU)", 0.0, 0.0


def read_cpu_ram() -> Tuple[float, float]:
    """Return (cpu_percent, ram_used_mb) via psutil with safe fallback."""
    try:
        import psutil

        cpu_pct = round(float(psutil.cpu_percent(interval=None)), 1)
        ram_mb = round(float(psutil.Process().memory_info().rss) / (1024 * 1024), 1)
        return cpu_pct, ram_mb
    except Exception:
        return 0.0, 0.0


class MetricsCollector:
    """Collects rolling performance metrics & persists CrowdMetrics to SQLite."""

    def __init__(
        self,
        window_size: int = 120,
        persist_every_n: int = 1,
        database_url: Optional[str] = None,
    ):
        self.window_size = max(5, window_size)
        self.persist_every_n = max(1, persist_every_n)
        self.database_url = database_url

        self._latencies_ms: Deque[float] = deque(maxlen=self.window_size)
        self._frame_times: Deque[float] = deque(maxlen=self.window_size)
        self._total_frames = 0
        self._metrics_seen = 0
        self._lock = threading.Lock()

    def record_frame(self, latency_ms: float, timestamp_sec: Optional[float] = None) -> None:
        now = time.monotonic() if timestamp_sec is None else float(timestamp_sec)
        with self._lock:
            self._latencies_ms.append(float(latency_ms))
            self._frame_times.append(now)
            self._total_frames += 1

    @property
    def avg_latency_ms(self) -> float:
        with self._lock:
            if not self._latencies_ms:
                return 0.0
            return round(sum(self._latencies_ms) / len(self._latencies_ms), 2)

    @property
    def rolling_fps(self) -> float:
        with self._lock:
            if len(self._frame_times) < 2:
                return 0.0
            span = self._frame_times[-1] - self._frame_times[0]
            if span <= 1e-6:
                return 0.0
            return round((len(self._frame_times) - 1) / span, 2)

    def persist_crowd_metrics(
        self,
        metrics: CrowdMetrics,
        fps: Optional[float] = None,
        latency_ms: Optional[float] = None,
        api_calls_saved_percent: float = 100.0,
    ) -> None:
        """Persist a CrowdMetrics snapshot into SQLite `metrics` table."""
        cpu_pct, ram_mb = read_cpu_ram()
        _, vram_used, _ = read_gpu_vram_mb()
        risk_val = metrics.risk_level.value if isinstance(metrics.risk_level, Severity) else str(metrics.risk_level)

        row = MetricsRow(
            timestamp_utc=metrics.timestamp_utc,
            camera_id=metrics.camera_id,
            people_count=int(metrics.people_count),
            density_rho_per_m2=float(metrics.density_rho_per_m2),
            density_norm=float(metrics.density_norm),
            turbulence_tau_flow=float(metrics.turbulence_tau_flow),
            velocity_var_norm=float(metrics.velocity_var_norm),
            surge_forecast_norm=float(metrics.surge_forecast_norm),
            forecast_horizon_min=int(metrics.forecast_horizon_min),
            eta_to_critical_min=metrics.eta_to_critical_min,
            inflow_rate_per_min=float(metrics.inflow_rate_per_min),
            outflow_rate_per_min=float(metrics.outflow_rate_per_min),
            cpi_score=float(metrics.cpi_score),
            risk_level=risk_val,
            fps=self.rolling_fps if fps is None else float(fps),
            latency_ms=self.avg_latency_ms if latency_ms is None else float(latency_ms),
            cpu_percent=cpu_pct,
            ram_used_mb=ram_mb,
            vram_used_mb=vram_used,
            api_calls_saved_percent=float(api_calls_saved_percent),
        )
        with session_scope(self.database_url) as db:
            db.add(row)

    def handle_metrics_hook(self, metrics: CrowdMetrics) -> None:
        """Callback matching AdaptivePipelineRunner.register_metrics_hook(fn)."""
        with self._lock:
            self._metrics_seen += 1
            should_save = (self._metrics_seen % self.persist_every_n) == 0
        if should_save:
            self.persist_crowd_metrics(metrics)

    def build_snapshot(
        self,
        active_cameras: int = 0,
        cloud_vlm_calls_made: int = 0,
        cloud_vlm_calls_avoided: int = 0,
        active_provider: LLMProviderUsed = LLMProviderUsed.LOCAL_OFFLINE,
    ) -> TelemetrySnapshot:
        """Return a TelemetrySnapshot matching backend/core/schemas.py."""
        cpu_pct, ram_mb = read_cpu_ram()
        gpu_name, vram_used, vram_total = read_gpu_vram_mb()
        total_vlm = cloud_vlm_calls_made + cloud_vlm_calls_avoided
        saved_pct = round((cloud_vlm_calls_avoided / total_vlm) * 100.0, 2) if total_vlm > 0 else 100.0

        with self._lock:
            frames = self._total_frames

        return TelemetrySnapshot(
            active_cameras=active_cameras,
            avg_fps=self.rolling_fps,
            avg_latency_ms=self.avg_latency_ms,
            cpu_percent=cpu_pct,
            ram_used_mb=ram_mb,
            gpu_name=gpu_name,
            vram_used_mb=vram_used,
            vram_total_mb=vram_total,
            total_frames_processed=frames,
            cloud_vlm_calls_made=cloud_vlm_calls_made,
            cloud_vlm_calls_avoided=cloud_vlm_calls_avoided,
            api_calls_saved_percent=saved_pct,
            active_provider=active_provider,
        )
