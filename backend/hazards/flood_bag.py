"""
Module 2 (Part D) — Waterlogging Anomaly & Unattended Item Detector (Task A15)
Owner: TarakeshwaranV (Member A, 75% Backend)

  - Waterlogging (toggleable outdoor mode): detects abnormal low-saturation reflective
    standing-water patches across road/underpass ROIs, verified with k-of-N persistence.
  - Unattended Item: flags tracked bags (`backpack`, `handbag`, `suitcase`) that stay
    stationary and separated from every tracked person beyond threshold for >= T_bag.
"""
from __future__ import annotations

import math
import time
import uuid
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, BoundingBox, HazardType, Severity
from backend.hazards.fire_smoke import TemporalPersistenceFilter


@dataclass
class _BagState:
    first_unattended_ts: float
    anchor_center: Tuple[float, float]
    alerted: bool = False


class FloodAndBagDetector:
    """Outdoor waterlogging anomaly + ByteTrack unattended-luggage detector."""

    def __init__(self):
        s = get_settings()
        self.bag_seconds = s.unattended_bag_seconds
        self.owner_dist_px = s.unattended_bag_owner_dist_px
        self.filter = TemporalPersistenceFilter(k=s.persistence_k, n=s.persistence_n)
        self._bags: Dict[str, _BagState] = {}

    def detect_waterlogging(
        self, frame: np.ndarray, camera_id: str = "cam-01", enabled: bool = False, cpi_score: float = 0.0
    ) -> Optional[AlertEvent]:
        if not enabled:
            return None
        h, w = frame.shape[:2]
        # Focus on lower 60% ground/road plane
        roi = frame[int(h * 0.40) :, :]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        s_ch, v_ch = hsv[..., 1], hsv[..., 2]

        # Standing water: relatively smooth texture + low saturation + mid/high reflectance
        edges = cv2.Canny(gray, 50, 150)
        smooth = (cv2.GaussianBlur(edges.astype(np.float32), (15, 15), 0) < 12.0)
        water_mask = (s_ch < 65) & (v_ch > 75) & (v_ch < 235) & smooth
        water_ratio = float(np.count_nonzero(water_mask)) / max(1.0, float(water_mask.size))
        hit = water_ratio >= 0.38

        confirmed, hits, win = self.filter.update(f"{camera_id}:flood", hit)
        if not confirmed:
            return None
        return AlertEvent(
            alert_id=f"alt-{uuid.uuid4().hex[:8]}",
            camera_id=camera_id,
            hazard_type=HazardType.WATERLOGGING,
            severity=Severity.WARN,
            confidence=round(min(0.92, 0.45 + water_ratio * 0.7), 3),
            cpi_score=cpi_score,
            persistence_hits=hits,
            persistence_window=win,
            summary=f"Possible waterlogging / standing water ({water_ratio*100:.1f}% ground plane).",
            metadata={"water_ratio": round(water_ratio, 3)},
        )

    def detect_unattended_bags(
        self,
        camera_id: str,
        bags: List[BoundingBox],
        people: List[BoundingBox],
        cpi_score: float = 0.0,
        now_sec: Optional[float] = None,
    ) -> List[AlertEvent]:
        now = now_sec if now_sec is not None else time.monotonic()
        alerts: List[AlertEvent] = []
        active_keys = set()

        for idx, b in enumerate(bags):
            bcx, bcy = (b.x1 + b.x2) * 0.5, (b.y1 + b.y2) * 0.5
            tid = b.track_id if b.track_id is not None else idx
            key = f"{camera_id}:bag:{tid}"
            active_keys.add(key)

            # Check nearest person distance
            min_dist = float("inf")
            for p in people:
                pcx, pcy = (p.x1 + p.x2) * 0.5, (p.y1 + p.y2) * 0.5
                min_dist = min(min_dist, math.hypot(bcx - pcx, bcy - pcy))

            if min_dist > self.owner_dist_px:
                st = self._bags.get(key)
                if st is None:
                    self._bags[key] = _BagState(first_unattended_ts=now, anchor_center=(bcx, bcy))
                else:
                    moved = math.hypot(bcx - st.anchor_center[0], bcy - st.anchor_center[1])
                    if moved > 30.0:
                        st.first_unattended_ts = now
                        st.anchor_center = (bcx, bcy)
                    dwell = now - st.first_unattended_ts
                    if dwell >= self.bag_seconds and not st.alerted:
                        st.alerted = True
                        alerts.append(AlertEvent(
                            alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                            camera_id=camera_id,
                            hazard_type=HazardType.UNATTENDED_ITEM,
                            severity=Severity.WARN,
                            confidence=round(b.confidence, 3),
                            cpi_score=cpi_score,
                            summary=f"Unattended {b.label} (#{tid}) stationary & isolated for {dwell:.0f}s.",
                            boxes=[b],
                            metadata={"track_id": tid, "dwell_sec": round(dwell, 1), "min_person_dist_px": round(min_dist, 1)},
                        ))
            else:
                self._bags.pop(key, None)

        # Clean up gone bags
        for k in list(self._bags.keys()):
            if k.startswith(f"{camera_id}:bag:") and k not in active_keys:
                self._bags.pop(k, None)

        return alerts
