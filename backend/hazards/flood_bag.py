"""
Module 2 (Part D) — Waterlogging Anomaly & Unattended / Lost Goods Detector

  - Waterlogging: detects abnormal low-saturation reflective standing-water patches
    across the lower ground plane (color + smoothness + specular reflection pockets),
    verified with k-of-N persistence and annotated with bounding boxes.
  - Unattended / Lost Goods: flags tracked bags & personal items (`backpack`, `handbag`,
    `suitcase`, `umbrella`, `laptop`, `cell phone`) that stay stationary and isolated from
    every tracked person beyond distance threshold for >= T_bag (supports exact video timestamps!).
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
    escalated_high: bool = False


class FloodAndBagDetector:
    """Outdoor waterlogging anomaly + ByteTrack unattended/lost-goods detector."""

    def __init__(self):
        s = get_settings()
        self.bag_seconds = s.unattended_bag_seconds
        self.owner_dist_px = s.unattended_bag_owner_dist_px
        self.filter = TemporalPersistenceFilter(k=s.persistence_k, n=s.persistence_n)
        self._bags: Dict[str, _BagState] = {}

    def reset_camera(self, camera_id: str) -> None:
        self.filter.reset(camera_id)
        prefix = f"{camera_id}:bag:"
        for k in list(self._bags.keys()):
            if k.startswith(prefix):
                self._bags.pop(k, None)

    def detect_waterlogging(
        self,
        frame: np.ndarray,
        camera_id: str = "cam-01",
        enabled: bool = False,
        cpi_score: float = 0.0,
        video_time_sec: Optional[float] = None,
    ) -> Optional[AlertEvent]:
        if not enabled:
            return None
        h, w = frame.shape[:2]
        y_off = int(h * 0.42)
        roi = frame[y_off:, :]
        if roi.size == 0:
            return None

        # Downscale for fast CPU water analysis
        scale = 1.0
        if roi.shape[1] > 480:
            scale = 480.0 / float(roi.shape[1])
            work = cv2.resize(roi, (480, max(32, int(roi.shape[0] * scale))))
        else:
            work = roi

        hsv = cv2.cvtColor(work, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
        h_ch, s_ch, v_ch = hsv[..., 0], hsv[..., 1], hsv[..., 2]

        # Standing water: smooth surface + low saturation + mid/high reflectance
        # OR bluish/cool murky reflection tint; reject plain flat dark shadow/wall
        edges = cv2.Canny(gray, 45, 130)
        edge_density = cv2.GaussianBlur(edges.astype(np.float32), (17, 17), 0)
        smooth = edge_density < 10.5

        low_sat_reflective = (s_ch < 55) & (v_ch > 95) & (v_ch < 238)
        cool_water_tint = (h_ch >= 82) & (h_ch <= 135) & (s_ch >= 18) & (s_ch < 130) & (v_ch > 55)
        water_mask = (smooth & (low_sat_reflective | cool_water_tint)).astype(np.uint8) * 255

        # Specular highlight gate: real standing water exhibits brightness variance
        # from sky/light reflections (helps suppress plain dry gray concrete/asphalt).
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        water_mask = cv2.morphologyEx(water_mask, cv2.MORPH_OPEN, kernel)
        water_mask = cv2.morphologyEx(water_mask, cv2.MORPH_CLOSE, kernel)

        water_ratio = float(np.count_nonzero(water_mask)) / max(1.0, float(water_mask.size))
        w_pixels = v_ch[water_mask > 0]
        reflect_std = float(np.std(w_pixels)) if w_pixels.size > 200 else 0.0
        specular_ratio = float(np.count_nonzero(w_pixels > 205)) / max(1.0, float(w_pixels.size)) if w_pixels.size > 0 else 0.0

        # Require either large smooth cool-tinted area OR clear reflective shimmer
        has_water_signature = (reflect_std >= 16.0 and specular_ratio >= 0.015) or (
            float(np.count_nonzero(cool_water_tint & smooth)) / max(1.0, float(water_mask.size)) >= 0.22
        )
        hit = (water_ratio >= 0.26) and has_water_signature

        confirmed, hits, win = self.filter.update(f"{camera_id}:flood", hit)
        if not confirmed:
            return None

        # Extract bounding boxes around largest water regions
        boxes: List[BoundingBox] = []
        contours, _ = cv2.findContours(water_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        min_cnt_area = max(300.0, water_mask.size * 0.05)
        for cnt in sorted(contours, key=cv2.contourArea, reverse=True)[:4]:
            if cv2.contourArea(cnt) < min_cnt_area:
                continue
            bx, by, bw, bh = cv2.boundingRect(cnt)
            boxes.append(BoundingBox(
                x1=round(bx / scale, 1),
                y1=round(y_off + by / scale, 1),
                x2=round((bx + bw) / scale, 1),
                y2=round(y_off + (by + bh) / scale, 1),
                label="waterlogging",
                confidence=round(min(0.94, 0.45 + water_ratio * 0.75), 3),
            ))

        if water_ratio >= 0.55:
            sev = Severity.CRITICAL
        elif water_ratio >= 0.38:
            sev = Severity.HIGH
        else:
            sev = Severity.WARN

        meta = {
            "water_ratio": round(water_ratio, 3),
            "reflect_std": round(reflect_std, 1),
            "specular_ratio": round(specular_ratio, 4),
        }
        if video_time_sec is not None:
            meta["video_time_sec"] = round(video_time_sec, 3)

        return AlertEvent(
            alert_id=f"alt-{uuid.uuid4().hex[:8]}",
            camera_id=camera_id,
            hazard_type=HazardType.WATERLOGGING,
            severity=sev,
            confidence=round(min(0.94, 0.48 + water_ratio * 0.65), 3),
            cpi_score=cpi_score,
            persistence_hits=hits,
            persistence_window=win,
            summary=f"Possible waterlogging / standing water ({water_ratio*100:.1f}% ground plane, {sev.value}).",
            boxes=boxes,
            metadata=meta,
        )

    def detect_unattended_bags(
        self,
        camera_id: str,
        bags: List[BoundingBox],
        people: List[BoundingBox],
        cpi_score: float = 0.0,
        now_sec: Optional[float] = None,
        dwell_threshold_sec: Optional[float] = None,
    ) -> List[AlertEvent]:
        now = now_sec if now_sec is not None else time.monotonic()
        thresh = dwell_threshold_sec if dwell_threshold_sec is not None else self.bag_seconds
        alerts: List[AlertEvent] = []
        active_keys = set()

        for idx, b in enumerate(bags):
            bcx, bcy = (b.x1 + b.x2) * 0.5, (b.y1 + b.y2) * 0.5
            tid = b.track_id if b.track_id is not None else idx
            key = f"{camera_id}:bag:{tid}"
            active_keys.add(key)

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
                        st.alerted = False
                        st.escalated_high = False
                    dwell = now - st.first_unattended_ts
                    if dwell >= thresh and not st.alerted:
                        st.alerted = True
                        dist_label = "no person in frame" if not math.isfinite(min_dist) else f"nearest person {min_dist:.0f}px"
                        alerts.append(AlertEvent(
                            alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                            camera_id=camera_id,
                            hazard_type=HazardType.UNATTENDED_ITEM,
                            severity=Severity.WARN,
                            confidence=round(b.confidence, 3),
                            cpi_score=cpi_score,
                            summary=f"Unattended {b.label} (#{tid}) stationary & isolated for {dwell:.0f}s ({dist_label}).",
                            boxes=[BoundingBox(
                                x1=b.x1, y1=b.y1, x2=b.x2, y2=b.y2,
                                label=f"unattended_{b.label}", confidence=round(b.confidence, 3), track_id=b.track_id,
                            )],
                            metadata={
                                "track_id": tid,
                                "item_type": b.label,
                                "dwell_sec": round(dwell, 1),
                                "min_person_dist_px": None if not math.isfinite(min_dist) else round(min_dist, 1),
                            },
                        ))
                    elif dwell >= thresh * 2.5 and st.alerted and not st.escalated_high:
                        st.escalated_high = True
                        alerts.append(AlertEvent(
                            alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                            camera_id=camera_id,
                            hazard_type=HazardType.UNATTENDED_ITEM,
                            severity=Severity.HIGH,
                            confidence=round(b.confidence, 3),
                            cpi_score=cpi_score,
                            summary=f"Escalated: lost/unattended {b.label} (#{tid}) untouched for {dwell:.0f}s.",
                            boxes=[BoundingBox(
                                x1=b.x1, y1=b.y1, x2=b.x2, y2=b.y2,
                                label=f"lost_{b.label}", confidence=round(b.confidence, 3), track_id=b.track_id,
                            )],
                            metadata={
                                "track_id": tid,
                                "item_type": b.label,
                                "dwell_sec": round(dwell, 1),
                                "escalated": True,
                            },
                        ))
            else:
                self._bags.pop(key, None)

        for k in list(self._bags.keys()):
            if k.startswith(f"{camera_id}:bag:") and k not in active_keys:
                self._bags.pop(k, None)

        return alerts

    @staticmethod
    def draw_overlays(frame: np.ndarray, alerts: List[AlertEvent]) -> np.ndarray:
        out = frame.copy()
        for ev in alerts:
            if ev.hazard_type == HazardType.WATERLOGGING:
                color = (255, 165, 0)
                for bb in ev.boxes:
                    overlay = out.copy()
                    cv2.rectangle(overlay, (int(bb.x1), int(bb.y1)), (int(bb.x2), int(bb.y2)), color, -1)
                    out = cv2.addWeighted(overlay, 0.20, out, 0.80, 0)
                    cv2.rectangle(out, (int(bb.x1), int(bb.y1)), (int(bb.x2), int(bb.y2)), color, 2)
                    cv2.putText(out, f"WATER {ev.confidence:.0%}", (int(bb.x1) + 4, max(20, int(bb.y1) + 20)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2, cv2.LINE_AA)
            elif ev.hazard_type == HazardType.UNATTENDED_ITEM:
                color = (0, 69, 255) if ev.severity == Severity.HIGH else (0, 180, 255)
                for bb in ev.boxes:
                    x1, y1, x2, y2 = int(bb.x1), int(bb.y1), int(bb.x2), int(bb.y2)
                    cv2.rectangle(out, (x1, y1), (x2, y2), color, 3)
                    tag = f"UNATTENDED {bb.label.upper()}"
                    cv2.putText(out, tag, (x1, max(18, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2, cv2.LINE_AA)
        return out
