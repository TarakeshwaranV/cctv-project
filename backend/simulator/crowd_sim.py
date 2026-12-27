"""
Synthetic Crowd Crush & Disaster Simulator (Task B12)
Owner: Prem (Member B, 25% Backend)

Renders 640x480 BGR frames with moving agents across 4 repeatable presets:
  - normal             : Calm low-density two-way corridor flow
  - surge              : Gradual crowd surge converging on bottleneck exit
  - block_exit         : Blocked emergency exit causing high-density crush buildup
  - fire               : Fire & smoke hazard with panic evacuation away from flames
  - reset              : Resets scenario cleanly back to normal
"""
from __future__ import annotations

import math
import threading
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

from backend.core.schemas import SimulatorEventType

FRAME_W = 640
FRAME_H = 480


@dataclass
class _SimState:
    event_type: SimulatorEventType = SimulatorEventType.NORMAL
    intensity: float = 0.5
    tick: int = 0
    positions: np.ndarray = field(default_factory=lambda: np.zeros((0, 2), dtype=np.float32))
    velocities: np.ndarray = field(default_factory=lambda: np.zeros((0, 2), dtype=np.float32))
    colors: np.ndarray = field(default_factory=lambda: np.zeros((0, 3), dtype=np.uint8))


def _target_agent_count(event_type: SimulatorEventType, intensity: float) -> int:
    k = max(0.1, min(1.0, intensity))
    if event_type in (SimulatorEventType.NORMAL, SimulatorEventType.RESET):
        return 18
    if event_type == SimulatorEventType.SURGE:
        return int(45 + 55 * k)
    if event_type == SimulatorEventType.BLOCK_EXIT:
        return int(40 + 50 * k)
    if event_type == SimulatorEventType.FIRE:
        return int(35 + 45 * k)
    return 18


class CrowdSimulator:
    """Thread-safe synthetic crowd & disaster frame generator (640x480 BGR)."""

    def __init__(self, width: int = FRAME_W, height: int = FRAME_H, seed: int = 42):
        self.width = width
        self.height = height
        self._rng = np.random.default_rng(seed)
        self._states: Dict[str, _SimState] = {}
        self._lock = threading.Lock()

    def _init_agents(self, state: _SimState, count: int) -> None:
        pos = np.column_stack(
            [
                self._rng.uniform(40, self.width - 120, size=count),
                self._rng.uniform(75, self.height - 45, size=count),
            ]
        ).astype(np.float32)
        vel = self._rng.uniform(-1.5, 1.5, size=(count, 2)).astype(np.float32)
        palette = np.array(
            [
                [210, 140, 90],
                [100, 190, 140],
                [160, 160, 230],
                [90, 200, 230],
                [180, 130, 200],
            ],
            dtype=np.uint8,
        )
        cols = palette[self._rng.integers(0, len(palette), size=count)]
        state.positions = pos
        state.velocities = vel
        state.colors = cols

    def _get_or_create(self, camera_id: str) -> _SimState:
        st = self._states.get(camera_id)
        if st is None:
            st = _SimState(event_type=SimulatorEventType.NORMAL, intensity=0.5)
            self._init_agents(st, _target_agent_count(st.event_type, st.intensity))
            self._states[camera_id] = st
        return st

    def inject(
        self,
        camera_id: str,
        event_type: SimulatorEventType,
        intensity: float = 0.8,
    ) -> Dict[str, object]:
        """Switch simulation preset for camera_id."""
        with self._lock:
            st = self._get_or_create(camera_id)
            effective = SimulatorEventType.NORMAL if event_type == SimulatorEventType.RESET else event_type
            st.event_type = effective
            st.intensity = float(max(0.1, min(1.0, intensity)))
            st.tick = 0
            self._init_agents(st, _target_agent_count(effective, st.intensity))
            return {
                "camera_id": camera_id,
                "event_type": event_type.value,
                "active_mode": effective.value,
                "intensity": st.intensity,
                "agent_count": int(len(st.positions)),
            }

    def get_state(self, camera_id: str) -> Tuple[SimulatorEventType, float, int]:
        with self._lock:
            st = self._get_or_create(camera_id)
            return st.event_type, st.intensity, int(len(st.positions))

    def _step(self, st: _SimState) -> None:
        st.tick += 1
        n = len(st.positions)
        if n == 0:
            return
        k = st.intensity
        noise = self._rng.normal(0.0, 0.35 + 0.9 * k, size=(n, 2)).astype(np.float32)

        if st.event_type == SimulatorEventType.NORMAL:
            # Gentle bidirectional corridor flow
            drift = np.zeros_like(st.velocities)
            drift[:, 0] = np.where((np.arange(n) % 2) == 0, 1.4, -1.4)
            st.velocities = 0.85 * st.velocities + 0.15 * drift + noise * 0.3
            st.positions += st.velocities
            # Wrap horizontally
            st.positions[:, 0] = np.where(st.positions[:, 0] > self.width - 35, 35, st.positions[:, 0])
            st.positions[:, 0] = np.where(st.positions[:, 0] < 35, self.width - 35, st.positions[:, 0])

        elif st.event_type == SimulatorEventType.SURGE:
            # Converging surge toward right exit bottleneck
            target = np.array([self.width - 55.0, self.height * 0.5], dtype=np.float32)
            diff = target - st.positions
            dist = np.maximum(np.linalg.norm(diff, axis=1, keepdims=True), 1.0)
            pull = (diff / dist) * (2.6 + 3.0 * k)
            st.velocities = 0.65 * st.velocities + 0.35 * pull + noise * 0.8
            st.positions += st.velocities
            close = dist[:, 0] < 48.0
            if np.any(close):
                st.positions[close, 0] = self._rng.uniform(35, 130, size=int(np.sum(close)))
                st.positions[close, 1] = self._rng.uniform(80, self.height - 45, size=int(np.sum(close)))

        elif st.event_type == SimulatorEventType.BLOCK_EXIT:
            # Crowd pushes against blocked right exit gate
            target = np.array([self.width - 95.0, self.height * 0.5], dtype=np.float32)
            diff = target - st.positions
            dist = np.maximum(np.linalg.norm(diff, axis=1, keepdims=True), 1.0)
            pull = (diff / dist) * (2.2 + 2.4 * k)
            st.velocities = 0.6 * st.velocities + 0.4 * pull + noise * 1.1
            st.positions += st.velocities
            # Hard barrier at x = width - 90
            st.positions[:, 0] = np.minimum(st.positions[:, 0], self.width - 92.0)

        elif st.event_type == SimulatorEventType.FIRE:
            # Panic evacuation away from fire origin on left side
            origin = np.array([110.0, self.height * 0.5], dtype=np.float32)
            diff = st.positions - origin
            dist = np.maximum(np.linalg.norm(diff, axis=1, keepdims=True), 1.0)
            flee = (diff / dist) * (3.5 + 3.5 * k)
            flee[:, 0] = np.maximum(flee[:, 0], 2.5 + 2.0 * k)
            st.velocities = 0.55 * st.velocities + 0.45 * flee + noise * 1.2
            st.positions += st.velocities
            escaped = st.positions[:, 0] > self.width - 30
            if np.any(escaped):
                st.positions[escaped, 0] = self._rng.uniform(160, 260, size=int(np.sum(escaped)))
                st.positions[escaped, 1] = self._rng.uniform(85, self.height - 50, size=int(np.sum(escaped)))

        # Clamp vertical bounds
        st.positions[:, 1] = np.clip(st.positions[:, 1], 72.0, self.height - 32.0)
        st.positions[:, 0] = np.clip(st.positions[:, 0], 24.0, self.width - 24.0)

    def _draw_background(self, frame: np.ndarray, st: _SimState) -> None:
        # Clean synthetic corridor floor
        frame[:] = (36, 41, 48)
        cv2.rectangle(frame, (18, 56), (self.width - 18, self.height - 18), (52, 58, 66), -1)
        for x in range(60, self.width - 20, 60):
            cv2.line(frame, (x, 56), (x, self.height - 18), (62, 69, 79), 1)
        for y in range(100, self.height - 18, 60):
            cv2.line(frame, (18, y), (self.width - 18, y), (62, 69, 79), 1)

        # Exit gate zone (right wall)
        exit_color = (40, 40, 220) if st.event_type == SimulatorEventType.BLOCK_EXIT else (50, 185, 80)
        cv2.rectangle(frame, (self.width - 42, 165), (self.width - 18, 315), exit_color, -1)
        cv2.putText(frame, "EXIT", (self.width - 78, 155), cv2.FONT_HERSHEY_SIMPLEX, 0.52, exit_color, 2)

        if st.event_type == SimulatorEventType.BLOCK_EXIT:
            # Red/yellow obstruction barrier blocking the exit
            cv2.rectangle(frame, (self.width - 88, 155), (self.width - 46, 325), (25, 35, 215), -1)
            for y in range(160, 320, 26):
                cv2.line(frame, (self.width - 88, y), (self.width - 46, y + 18), (0, 220, 255), 4)
            cv2.putText(frame, "BLOCKED", (self.width - 140, 352), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 180, 255), 2)

    def _draw_fire_and_smoke(self, frame: np.ndarray, st: _SimState) -> None:
        t = st.tick * 0.25
        overlay = frame.copy()
        # Rising white/gray smoke plumes
        for idx in range(7):
            cx = int(125 + idx * 14 + 12 * math.sin(t + idx))
            cy = int(220 - idx * 18 - (st.tick * 2) % 35)
            rad = int(26 + idx * 6 + 4 * st.intensity)
            cv2.circle(overlay, (cx, max(85, cy)), rad, (195, 195, 200), -1)
        cv2.addWeighted(overlay, 0.42, frame, 0.58, 0, frame)

        # Animated flickering orange/red flame core
        base_x, base_y = 105, int(self.height * 0.5)
        for i, (rad, col) in enumerate([(48, (0, 70, 235)), (34, (0, 140, 255)), (20, (25, 235, 255))]):
            jitter_x = int(7 * math.sin(t * (1.8 + i * 0.4)))
            jitter_y = int(5 * math.cos(t * (2.2 + i * 0.3)))
            r_eff = max(8, int(rad * (0.8 + 0.35 * st.intensity)))
            cv2.circle(frame, (base_x + jitter_x, base_y + jitter_y), r_eff, col, -1)

    def render_frame(self, camera_id: str) -> np.ndarray:
        """Render the next 640x480 BGR synthetic frame for camera_id."""
        with self._lock:
            st = self._get_or_create(camera_id)
            self._step(st)
            frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)
            self._draw_background(frame, st)

            # Draw privacy-safe silhouette agents (no faces)
            for i in range(len(st.positions)):
                x, y = int(st.positions[i, 0]), int(st.positions[i, 1])
                c = tuple(int(v) for v in st.colors[i])
                cv2.ellipse(frame, (x, y + 6), (8, 12), 0, 0, 360, c, -1)
                cv2.circle(frame, (x, y - 8), 5, (150, 150, 155), -1)  # blurred/neutral head silhouette

            if st.event_type == SimulatorEventType.FIRE:
                self._draw_fire_and_smoke(frame, st)

            mode_label = st.event_type.value.upper()
            badge_col = {
                SimulatorEventType.NORMAL: (90, 220, 130),
                SimulatorEventType.SURGE: (0, 190, 255),
                SimulatorEventType.BLOCK_EXIT: (0, 120, 255),
                SimulatorEventType.FIRE: (40, 60, 255),
            }.get(st.event_type, (200, 200, 200))

            cv2.rectangle(frame, (0, 0), (self.width, 40), (18, 22, 28), -1)
            cv2.putText(
                frame,
                f"SIM [{camera_id}]  MODE: {mode_label}  AGENTS: {len(st.positions)}  INT: {st.intensity:.1f}",
                (14, 26),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.56,
                badge_col,
                2,
            )
            return frame


default_simulator = CrowdSimulator()
