"""
Module 2 (Part C) - Polygon Blocked-Exit & Restricted-Entry Monitor

Uses Shapely point-in-polygon tests on each object's bottom-center ground coordinate
(cx, y2) inside operator-drawn normalized [0..1] polygons:
  - `restricted`: alerts immediately if any person enters
  - `exit` / `choke_point`: alerts if occupancy exceeds capacity or dwell time flags obstruction
"""
from __future__ import annotations

import time
import uuid
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.schemas import AlertEvent, BoundingBox, HazardType, Severity, ZonePolygon, ZoneType


def _point_in_poly(pt: Tuple[float, float], poly_pts: List[Tuple[float, float]]) -> bool:
    """Fast Shapely test with pure-Python ray-casting fallback if Shapely is missing."""
    try:
        from shapely.geometry import Point, Polygon
        return Polygon(poly_pts).contains(Point(pt))
    except ImportError:
        x, y = pt
        inside = False
        n = len(poly_pts)
        for i in range(n):
            x1, y1 = poly_pts[i]
            x2, y2 = poly_pts[(i + 1) % n]
            if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / ((y2 - y1) + 1e-12) + x1):
                inside = not inside
        return inside


class ZoneMonitor:
    """Monitors exit blockages, choke-point queues, and restricted-zone entries."""

    def __init__(self, block_dwell_sec: float = 10.0):
        self.block_dwell_sec = block_dwell_sec
        self._dwell_start: Dict[str, float] = {}

    def reset_camera(self, camera_id: str) -> None:
        prefix = f"{camera_id}:"
        for k in list(self._dwell_start.keys()):
            if k.startswith(prefix):
                self._dwell_start.pop(k, None)

    def evaluate(
        self,
        camera_id: str,
        zones: List[ZonePolygon],
        frame_shape: Tuple[int, int],
        people: List[BoundingBox],
        vehicles: List[BoundingBox],
        bags: List[BoundingBox],
        cpi_score: float = 0.0,
        now_sec: Optional[float] = None,
    ) -> List[AlertEvent]:
        if not zones:
            return []
        now = now_sec if now_sec is not None else time.monotonic()
        fh, fw = frame_shape[:2]
        alerts: List[AlertEvent] = []

        for zone in zones:
            if len(zone.points) < 3:
                continue
            occ_people: List[BoundingBox] = []
            occ_blockers: List[BoundingBox] = []

            for bb in people:
                nx = ((bb.x1 + bb.x2) * 0.5) / max(1.0, float(fw))
                ny = bb.y2 / max(1.0, float(fh))
                if _point_in_poly((nx, ny), zone.points):
                    occ_people.append(bb)

            for bb in [*vehicles, *bags]:
                nx = ((bb.x1 + bb.x2) * 0.5) / max(1.0, float(fw))
                ny = bb.y2 / max(1.0, float(fh))
                if _point_in_poly((nx, ny), zone.points):
                    occ_blockers.append(bb)

            zkey = f"{camera_id}:{zone.zone_id}"

            if zone.zone_type == ZoneType.RESTRICTED and occ_people:
                alerts.append(AlertEvent(
                    alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                    camera_id=camera_id,
                    hazard_type=HazardType.RESTRICTED_ENTRY,
                    severity=Severity.HIGH,
                    confidence=0.90,
                    cpi_score=cpi_score,
                    zone_id=zone.zone_id,
                    summary=f"Restricted zone '{zone.name}' breached by {len(occ_people)} person(s).",
                    boxes=occ_people[:8],
                    metadata={"zone_name": zone.name, "count": len(occ_people)},
                ))

            elif zone.zone_type in (ZoneType.EXIT, ZoneType.CHOKE_POINT):
                overloaded = (zone.max_capacity is not None and len(occ_people) >= zone.max_capacity)
                obstructed = len(occ_blockers) > 0 or overloaded
                if obstructed:
                    start = self._dwell_start.setdefault(zkey, now)
                    dwell = now - start
                    if dwell >= self.block_dwell_sec:
                        alerts.append(AlertEvent(
                            alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                            camera_id=camera_id,
                            hazard_type=HazardType.BLOCKED_EXIT,
                            severity=Severity.HIGH if not overloaded else Severity.CRITICAL,
                            confidence=0.88,
                            cpi_score=cpi_score,
                            zone_id=zone.zone_id,
                            summary=(
                                f"Exit/choke point '{zone.name}' obstructed for {dwell:.1f}s "
                                f"({len(occ_people)} people, {len(occ_blockers)} blocking objects)."
                            ),
                            boxes=(occ_blockers + occ_people)[:8],
                            metadata={"zone_name": zone.name, "dwell_sec": round(dwell, 1), "blockers": len(occ_blockers)},
                        ))
                else:
                    self._dwell_start.pop(zkey, None)

        return alerts

    @staticmethod
    def draw_zones(frame: np.ndarray, zones: List[ZonePolygon]) -> np.ndarray:
        out = frame.copy()
        h, w = out.shape[:2]
        colors = {
            ZoneType.EXIT: (0, 220, 120),
            ZoneType.CHOKE_POINT: (0, 165, 255),
            ZoneType.RESTRICTED: (0, 0, 255),
            ZoneType.FLOOD_ZONE: (255, 160, 0),
            ZoneType.ROI: (220, 220, 0),
        }
        for z in zones:
            if len(z.points) < 3:
                continue
            pts = np.array([[int(px * w), int(py * h)] for px, py in z.points], dtype=np.int32)
            col = colors.get(z.zone_type, (200, 200, 200))
            cv2.polylines(out, [pts], isClosed=True, color=col, thickness=2)
            cv2.putText(out, z.name, tuple(pts[0]), cv2.FONT_HERSHEY_SIMPLEX, 0.52, col, 2)
        return out
