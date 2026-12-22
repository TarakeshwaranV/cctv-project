"""
Module 1 (Part A) — Farnebäck Dense Optical Flow & Crowd Turbulence Engine (Task A10)
Owner: TarakeshwaranV (Member A, 75% Backend)

Computes on CPU (zero extra GPU VRAM):
  - Speed magnitude stats (mean, max, velocity variance Var(v))
  - Directional Shannon Entropy (turbulence tau_flow in [0, 1])
  - Radial panic divergence (sudden outward scattering from a point)
  - Optional motion vector field overlay for live dashboard visualization
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

import cv2
import numpy as np


@dataclass
class OpticalFlowStats:
    mean_speed: float = 0.0
    max_speed: float = 0.0
    velocity_var: float = 0.0
    velocity_var_norm: float = 0.0
    turbulence_tau_flow: float = 0.0
    radial_panic_score: float = 0.0
    active_pixel_ratio: float = 0.0
    flow_field: Optional[np.ndarray] = None  # small (h, w, 2) array for overlay


class OpticalFlowAnalyzer:
    """Farnebäck dense optical flow analyzer optimized for real-time CPU execution."""

    def __init__(self, work_width: int = 320, motion_thresh: float = 0.8, var_ref: float = 12.0, n_bins: int = 8):
        self.work_width = work_width
        self.motion_thresh = motion_thresh
        self.var_ref = var_ref
        self.n_bins = n_bins
        self._prev_gray: Dict[str, np.ndarray] = {}

    def compute(self, frame: np.ndarray, camera_id: str = "cam-01") -> OpticalFlowStats:
        h, w = frame.shape[:2]
        scale = self.work_width / float(max(1, w))
        sw, sh = max(64, self.work_width), max(48, int(h * scale))
        small = cv2.resize(frame, (sw, sh))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

        prev = self._prev_gray.get(camera_id)
        self._prev_gray[camera_id] = gray
        if prev is None or prev.shape != gray.shape:
            return OpticalFlowStats()

        flow = cv2.calcOpticalFlowFarneback(
            prev, gray, None,
            pyr_scale=0.5, levels=3, winsize=15,
            iterations=3, poly_n=5, poly_sigma=1.2, flags=0,
        )
        fx, fy = flow[..., 0], flow[..., 1]
        mag, ang = cv2.cartToPolar(fx, fy, angleInDegrees=False)

        active = mag > self.motion_thresh
        active_count = int(np.count_nonzero(active))
        active_ratio = active_count / float(mag.size)
        if active_count < 25:
            return OpticalFlowStats(active_pixel_ratio=round(active_ratio, 4), flow_field=flow)

        m_act = mag[active]
        a_act = ang[active]

        mean_spd = float(np.mean(m_act))
        max_spd = float(np.percentile(m_act, 98))
        vel_var = float(np.var(m_act))
        vel_var_norm = float(np.clip(vel_var / max(1e-3, self.var_ref), 0.0, 1.0))

        # Directional Shannon entropy normalized to [0, 1] => turbulence tau_flow
        hist, _ = np.histogram(a_act, bins=self.n_bins, range=(0.0, 2.0 * np.pi))
        probs = hist.astype(np.float64)
        s = probs.sum()
        if s > 0:
            probs /= s
            nz = probs[probs > 0]
            entropy = -float(np.sum(nz * np.log2(nz)))
            tau_flow = float(np.clip(entropy / np.log2(self.n_bins), 0.0, 1.0))
        else:
            tau_flow = 0.0

        # Radial outward divergence score (panic scatter away from motion centroid)
        ys, xs = np.nonzero(active)
        cx, cy = float(np.mean(xs)), float(np.mean(ys))
        rx, ry = xs - cx, ys - cy
        r_norm = np.sqrt(rx * rx + ry * ry) + 1e-5
        dot = (fx[active] * rx + fy[active] * ry) / (r_norm * (m_act + 1e-5))
        radial_panic = float(np.clip(np.mean(dot), 0.0, 1.0))

        # Blend chaos + outward scatter mildly into effective turbulence
        tau_effective = float(np.clip(0.8 * tau_flow + 0.2 * radial_panic, 0.0, 1.0))

        return OpticalFlowStats(
            mean_speed=round(mean_spd, 3),
            max_speed=round(max_spd, 3),
            velocity_var=round(vel_var, 3),
            velocity_var_norm=round(vel_var_norm, 3),
            turbulence_tau_flow=round(tau_effective, 3),
            radial_panic_score=round(radial_panic, 3),
            active_pixel_ratio=round(active_ratio, 4),
            flow_field=flow,
        )

    @staticmethod
    def draw_vectors(frame: np.ndarray, stats: OpticalFlowStats, step: int = 18) -> np.ndarray:
        """Overlay clean green/red optical-flow arrows onto frame."""
        if stats.flow_field is None:
            return frame
        out = frame.copy()
        fh, fw = stats.flow_field.shape[:2]
        h, w = out.shape[:2]
        sx, sy = w / float(fw), h / float(fh)
        for y in range(step // 2, fh, step):
            for x in range(step // 2, fw, step):
                dx, dy = stats.flow_field[y, x]
                mag = float(np.hypot(dx, dy))
                if mag < 1.2:
                    continue
                x1, y1 = int(x * sx), int(y * sy)
                x2 = int(x1 + np.clip(dx * sx * 2.2, -28, 28))
                y2 = int(y1 + np.clip(dy * sy * 2.2, -28, 28))
                col = (0, 0, 255) if mag > 5.0 else (0, 220, 120)
                cv2.arrowedLine(out, (x1, y1), (x2, y2), col, 1, tipLength=0.35)
        return out
