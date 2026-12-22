"""
Module 1 (Part B) — Crowd Pressure Index (CPI) & Surge Forecast Engine (Task A11)
Owner: TarakeshwaranV (Member A, 75% Backend)

Exact Locked Formula (all 4 terms normalized to [0, 1]; default w1+w2+w3+w4 = 100):
    CPI(t) = clip(w1 * rho_norm + w2 * tau_flow + w3 * Var(v)_norm + w4 * S_hat(t+dt)_norm, 0, 100)

Also computes:
  - EMA inflow/outflow trend -> short-horizon surge forecast S_hat(t + Delta_t)
  - Estimated minutes to CRITICAL threshold (ETA)
  - Thermal density heatmap overlay from tracked person bottom-center coordinates
"""
from __future__ import annotations

import time
import uuid
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, BoundingBox, CrowdMetrics, HazardType, Severity
from backend.crowd_physics.optical_flow import OpticalFlowStats


@dataclass
class _CamHistory:
    samples: Deque[Tuple[float, int]]  # (monotonic_sec, people_count)
    ema_rate_per_min: float = 0.0
    prev_count: int = 0
    prev_ts: float = 0.0


class CPIEngine:
    """Computes real-time Crowd Pressure Index, surge forecast, ETA & heatmaps."""

    def __init__(self, history_window_sec: float = 90.0):
        s = get_settings()
        self.w1 = s.cpi_w1_density
        self.w2 = s.cpi_w2_turbulence
        self.w3 = s.cpi_w3_velocity_var
        self.w4 = s.cpi_w4_surge_forecast
        self.max_density = s.cpi_max_density_per_m2
        self.horizon_min = s.cpi_forecast_horizon_min
        self.warn_t = s.cpi_warn_threshold
        self.high_t = s.cpi_high_threshold
        self.crit_t = s.cpi_critical_threshold
        self.history_window_sec = history_window_sec
        self._histories: Dict[str, _CamHistory] = {}

    def _classify(self, cpi: float) -> Severity:
        if cpi >= self.crit_t:
            return Severity.CRITICAL
        if cpi >= self.high_t:
            return Severity.HIGH
        if cpi >= self.warn_t:
            return Severity.WARN
        return Severity.INFO

    def update(
        self,
        camera_id: str,
        people_count: int,
        roi_area_m2: float,
        flow_stats: OpticalFlowStats,
        now_sec: Optional[float] = None,
    ) -> Tuple[CrowdMetrics, Optional[AlertEvent]]:
        now = now_sec if now_sec is not None else time.monotonic()
        area = max(1.0, float(roi_area_m2))
        rho = people_count / area
        rho_norm = float(np.clip(rho / max(0.5, self.max_density), 0.0, 1.0))

        hist = self._histories.get(camera_id)
        if hist is None:
            hist = _CamHistory(samples=deque(maxlen=600), prev_count=people_count, prev_ts=now)
            self._histories[camera_id] = hist

        hist.samples.append((now, people_count))
        while hist.samples and (now - hist.samples[0][0]) > self.history_window_sec:
            hist.samples.popleft()

        # Inflow / outflow EMA trend (people per minute)
        dt = now - hist.prev_ts
        inflow_pm = 0.0
        outflow_pm = 0.0
        if dt >= 0.4:
            delta_pm = ((people_count - hist.prev_count) / dt) * 60.0
            alpha = 0.25
            hist.ema_rate_per_min = alpha * delta_pm + (1.0 - alpha) * hist.ema_rate_per_min
            hist.prev_count = people_count
            hist.prev_ts = now
            if delta_pm > 0:
                inflow_pm = delta_pm
            else:
                outflow_pm = abs(delta_pm)

        # Projected density at t + horizon_min
        projected_count = max(0.0, people_count + hist.ema_rate_per_min * self.horizon_min)
        projected_rho = projected_count / area
        s_hat_norm = float(np.clip(projected_rho / max(0.5, self.max_density), 0.0, 1.0))

        # Exact locked CPI formula
        cpi_raw = (
            self.w1 * rho_norm
            + self.w2 * flow_stats.turbulence_tau_flow
            + self.w3 * flow_stats.velocity_var_norm
            + self.w4 * s_hat_norm
        )
        cpi_score = round(float(np.clip(cpi_raw, 0.0, 100.0)), 2)
        risk = self._classify(cpi_score)

        # ETA to critical density (if actively growing)
        eta_min: Optional[float] = None
        crit_people = self.max_density * area * 0.85
        if hist.ema_rate_per_min > 0.5 and people_count < crit_people:
            eta_min = round((crit_people - people_count) / hist.ema_rate_per_min, 1)
        elif people_count >= crit_people:
            eta_min = 0.0

        metrics = CrowdMetrics(
            camera_id=camera_id,
            people_count=people_count,
            density_rho_per_m2=round(rho, 3),
            density_norm=round(rho_norm, 3),
            turbulence_tau_flow=round(flow_stats.turbulence_tau_flow, 3),
            velocity_var_norm=round(flow_stats.velocity_var_norm, 3),
            surge_forecast_norm=round(s_hat_norm, 3),
            forecast_horizon_min=self.horizon_min,
            eta_to_critical_min=eta_min,
            inflow_rate_per_min=round(inflow_pm, 1),
            outflow_rate_per_min=round(outflow_pm, 1),
            cpi_score=cpi_score,
            risk_level=risk,
        )

        alert: Optional[AlertEvent] = None
        if risk in (Severity.HIGH, Severity.CRITICAL):
            htype = HazardType.CROWD_CRUSH if risk == Severity.CRITICAL else HazardType.CROWD_SURGE
            alert = AlertEvent(
                alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                camera_id=camera_id,
                hazard_type=htype,
                severity=risk,
                confidence=round(min(0.99, cpi_score / 100.0), 2),
                cpi_score=cpi_score,
                summary=(
                    f"{htype.value.replace('_', ' ').title()} risk (CPI {cpi_score:.1f}) — "
                    f"{people_count} people ({rho:.2f}/m²), turbulence {flow_stats.turbulence_tau_flow:.2f}"
                    + (f", ETA critical {eta_min:.1f} min." if eta_min is not None else ".")
                ),
                metadata={
                    "rho_per_m2": round(rho, 3),
                    "turbulence_tau_flow": round(flow_stats.turbulence_tau_flow, 3),
                    "velocity_var_norm": round(flow_stats.velocity_var_norm, 3),
                    "surge_forecast_norm": round(s_hat_norm, 3),
                    "eta_to_critical_min": eta_min,
                },
            )
        return metrics, alert

    @staticmethod
    def draw_heatmap(frame: np.ndarray, person_boxes: List[BoundingBox], alpha: float = 0.35) -> np.ndarray:
        """Render smooth Gaussian thermal crowd-density overlay from bottom-center points."""
        if not person_boxes:
            return frame
        h, w = frame.shape[:2]
        acc = np.zeros((h, w), dtype=np.float32)
        for bb in person_boxes:
            cx = int(np.clip((bb.x1 + bb.x2) * 0.5, 0, w - 1))
            cy = int(np.clip(bb.y2, 0, h - 1))
            cv2.circle(acc, (cx, cy), max(16, int(w * 0.045)), 1.0, -1)
        acc = cv2.GaussianBlur(acc, (0, 0), sigmaX=max(12, w * 0.03), sigmaY=max(12, h * 0.03))
        if acc.max() > 0:
            norm = np.clip((acc / max(1.5, float(acc.max()))) * 255.0, 0, 255).astype(np.uint8)
            color_map = cv2.applyColorMap(norm, cv2.COLORMAP_JET)
            mask = (norm > 25)[..., None]
            blended = cv2.addWeighted(frame, 1.0 - alpha, color_map, alpha, 0)
            return np.where(mask, blended, frame)
        return frame
