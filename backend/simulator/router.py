"""Live synthetic CCTV scenario simulator (Gate G1 contract)."""
from __future__ import annotations

import math
import threading
import time
from typing import Dict, Optional

import cv2
import numpy as np
from fastapi import APIRouter

from backend.core.schemas import SimulatorEventType, SimulatorInjectRequest

router = APIRouter(prefix="/api/simulator", tags=["simulator"])


class ScenarioSimulator:
    """Generates animated synthetic CCTV frames for demo/testing without physical cameras."""

    def __init__(self):
        self._state: Dict[str, tuple[SimulatorEventType, float]] = {}
        self._lock = threading.Lock()
        self._t0 = time.monotonic()

    def inject(self, camera_id: str, event_type: SimulatorEventType, intensity: float = 0.8) -> None:
        with self._lock:
            if event_type == SimulatorEventType.RESET:
                self._state[camera_id] = (SimulatorEventType.NORMAL, 0.3)
            else:
                self._state[camera_id] = (event_type, intensity)

    def render_frame(self, camera_id: str) -> Optional[np.ndarray]:
        with self._lock:
            event_type, intensity = self._state.get(camera_id, (SimulatorEventType.NORMAL, 0.3))
        t = time.monotonic() - self._t0
        w, h = 640, 360
        frame = np.full((h, w, 3), (38, 42, 48), dtype=np.uint8)

        # Draw floor grid
        for x in range(0, w, 64):
            cv2.line(frame, (x, 120), (x, h), (52, 58, 66), 1)
        for y in range(120, h, 48):
            cv2.line(frame, (0, y), (w, y), (52, 58, 66), 1)

        # Exit marker
        cv2.rectangle(frame, (500, 140), (610, 310), (0, 160, 90), 2)
        cv2.putText(frame, "EXIT A", (522, 168), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 220, 120), 2)

        # Moving crowd dots
        n_dots = int(8 + intensity * 38) if event_type == SimulatorEventType.SURGE else 10
        for i in range(n_dots):
            px = int((w * 0.12) + ((t * (55 if event_type == SimulatorEventType.SURGE else 25) + i * 53) % int(w * 0.72)))
            py = int(170 + 80 * math.sin(t * 1.4 + i * 0.9))
            cv2.circle(frame, (px, py), 10, (190, 200, 210), -1)
            cv2.circle(frame, (px, py - 12), 5, (215, 220, 228), -1)

        if event_type == SimulatorEventType.FIRE:
            flicker = int(12 * math.sin(t * 14.0))
            cx, cy = 230, 240
            cv2.ellipse(frame, (cx, cy), (42 + flicker // 2, 62 + flicker), 0, 0, 360, (0, 80, 255), -1)
            cv2.ellipse(frame, (cx, cy + 12), (24, 38 + flicker // 2), 0, 0, 360, (0, 200, 255), -1)
        elif event_type == SimulatorEventType.BLOCK_EXIT:
            cv2.rectangle(frame, (505, 200), (605, 305), (40, 120, 230), -1)
            cv2.putText(frame, "BLOCKED", (510, 260), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)

        cv2.putText(
            frame,
            f"SIM [{camera_id}] {event_type.value.upper()} ({intensity:.1f})",
            (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 220, 255), 2,
        )
        return frame


simulator = ScenarioSimulator()


@router.post("/inject")
async def inject_event(req: SimulatorInjectRequest):
    simulator.inject(req.camera_id, req.event_type, req.intensity)
    return {
        "status": "ok",
        "camera_id": req.camera_id,
        "event_type": req.event_type.value,
        "intensity": req.intensity,
    }
