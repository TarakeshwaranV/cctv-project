"""
Module 4 (Part D) — Cross-Camera Spillover & Anonymous Appearance Correlation (Task A16)
Owner: TarakeshwaranV (Member A, 75% Backend)

Links crowd surges across connected cameras (`linked_camera_ids`) within window `Delta_t`
using TWO privacy-safe signals (ZERO facial biometrics):
  1. Flow surge spike: high outflow leaving Cam A followed by high inflow arriving at Cam B
  2. Anonymous body/clothing HSV color-distribution cosine similarity (excludes head/face)
"""
from __future__ import annotations

import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional

import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, CrowdMetrics, HazardType, Severity


@dataclass
class _SurgeRecord:
    ts: float
    camera_id: str
    cpi_score: float
    outflow_rate: float
    mean_body_hist: Optional[np.ndarray] = None


class SpilloverCorrelator:
    """Detects cross-camera crowd surge propagation using anonymous cues."""

    def __init__(self, delta_t_sec: Optional[float] = None, cpi_trigger: float = 55.0):
        s = get_settings()
        self.delta_t_sec = delta_t_sec if delta_t_sec is not None else s.spillover_delta_t_seconds
        self.cpi_trigger = cpi_trigger
        self._recent_outflows: Deque[_SurgeRecord] = deque(maxlen=200)
        self._last_alert: Dict[str, float] = {}

    @staticmethod
    def aggregate_body_histogram(cues: Dict[int, np.ndarray]) -> Optional[np.ndarray]:
        if not cues:
            return None
        arr = np.stack(list(cues.values()), axis=0)
        mean_h = np.mean(arr, axis=0)
        n = np.linalg.norm(mean_h)
        return mean_h / n if n > 1e-6 else None

    @staticmethod
    def cosine_sim(a: Optional[np.ndarray], b: Optional[np.ndarray]) -> float:
        if a is None or b is None or a.shape != b.shape:
            return 0.0
        na, nb = np.linalg.norm(a), np.linalg.norm(b)
        if na < 1e-6 or nb < 1e-6:
            return 0.0
        return float(np.clip(np.dot(a, b) / (na * nb), 0.0, 1.0))

    def update(
        self,
        metrics: CrowdMetrics,
        linked_camera_ids: List[str],
        appearance_cues: Dict[int, np.ndarray],
        all_links: Dict[str, List[str]],
        now_sec: Optional[float] = None,
    ) -> List[AlertEvent]:
        now = now_sec if now_sec is not None else time.monotonic()
        body_hist = self.aggregate_body_histogram(appearance_cues)

        # Record outbound surge from this camera
        if linked_camera_ids and (metrics.cpi_score >= self.cpi_trigger or metrics.outflow_rate_per_min >= 8.0):
            self._recent_outflows.append(_SurgeRecord(
                ts=now,
                camera_id=metrics.camera_id,
                cpi_score=metrics.cpi_score,
                outflow_rate=metrics.outflow_rate_per_min,
                mean_body_hist=body_hist,
            ))

        # Prune expired events
        while self._recent_outflows and (now - self._recent_outflows[0].ts) > self.delta_t_sec:
            self._recent_outflows.popleft()

        alerts: List[AlertEvent] = []
        # Check if any upstream camera pointing to THIS camera had a surge recently
        if metrics.inflow_rate_per_min >= 5.0 or metrics.cpi_score >= self.cpi_trigger:
            for rec in reversed(self._recent_outflows):
                if rec.camera_id == metrics.camera_id:
                    continue
                if metrics.camera_id not in all_links.get(rec.camera_id, []):
                    continue
                pair_key = f"{rec.camera_id}->{metrics.camera_id}"
                if (now - self._last_alert.get(pair_key, -999.0)) < 30.0:
                    continue
                sim = self.cosine_sim(rec.mean_body_hist, body_hist)
                dt = round(now - rec.ts, 1)
                if sim >= 0.35 or (metrics.cpi_score >= self.cpi_trigger and rec.cpi_score >= self.cpi_trigger):
                    self._last_alert[pair_key] = now
                    conf = float(np.clip(0.55 + 0.35 * sim, 0.0, 0.95))
                    alerts.append(AlertEvent(
                        alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                        camera_id=metrics.camera_id,
                        linked_camera_id=rec.camera_id,
                        hazard_type=HazardType.SPILLOVER,
                        severity=Severity.HIGH if metrics.cpi_score >= 70 else Severity.WARN,
                        confidence=round(conf, 2),
                        cpi_score=metrics.cpi_score,
                        summary=(
                            f"Cross-camera spillover: surge from {rec.camera_id} reached "
                            f"{metrics.camera_id} in {dt:.1f}s (anon body-cue sim={sim:.2f})."
                        ),
                        metadata={
                            "source_camera": rec.camera_id,
                            "target_camera": metrics.camera_id,
                            "elapsed_sec": dt,
                            "anonymous_cue_similarity": round(sim, 3),
                        },
                    ))
        return alerts
