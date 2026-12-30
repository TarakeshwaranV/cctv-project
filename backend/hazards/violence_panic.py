"""
Module 2 (Part E) - Violence / Fight & Stampede-Panic Detector (Zero Extra Neural Models!)

Reuses:
  1. `yolo26n-pose` 17-keypoint poses already computed by `FallDetector`:
     - Tracks normalized wrist/elbow velocity (torso-heights/sec) per tracked person.
     - Detects **close-proximity pairs** with rapid limb velocity spikes + either
       mutual agitation OR fast wrist intrusion inside the other person's bounding box.
     - Verified with k-of-N persistence (3-of-5 frames) to suppress waving/handshakes.
  2. `OpticalFlowStats` already computed by `OpticalFlowAnalyzer`:
     - Detects **sudden radial outward scatter** (panic flight from a center point)
       OR extreme chaotic turbulence + sudden speed jump vs rolling baseline.
     - Verified with k-of-N persistence (3-of-6 frames).
"""
from __future__ import annotations

import math
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, BoundingBox, HazardType, Severity
from backend.crowd_physics.optical_flow import OpticalFlowStats
from backend.hazards.fire_smoke import TemporalPersistenceFilter

# COCO pose keypoint indices
L_SHOULDER, R_SHOULDER = 5, 6
L_ELBOW, R_ELBOW = 7, 8
L_WRIST, R_WRIST = 9, 10
L_HIP, R_HIP = 11, 12


@dataclass
class PoseObservation:
    """Lightweight pose snapshot passed from FallDetector (avoids running pose model twice!)."""
    track_id: int
    xyxy: Tuple[float, float, float, float]
    conf: float
    kpts_xy: np.ndarray     # (17, 2)
    kpts_conf: np.ndarray   # (17,)


@dataclass
class _LimbHistory:
    ts: float
    kpts_xy: np.ndarray
    kpts_conf: np.ndarray
    torso_h: float
    last_speed: float = 0.0


@dataclass
class _FlowBaseline:
    ema_speed: float = 0.0
    samples: int = 0


@dataclass
class ViolencePanicResult:
    violence_boxes: List[BoundingBox] = field(default_factory=list)
    panic_active: bool = False
    max_limb_speed: float = 0.0
    radial_panic_score: float = 0.0
    alerts: List[AlertEvent] = field(default_factory=list)


def _point_in_box(px: float, py: float, box: Tuple[float, float, float, float], pad: float = 8.0) -> bool:
    return (box[0] - pad) <= px <= (box[2] + pad) and (box[1] - pad) <= py <= (box[3] + pad)


def _torso_height(kpts_xy: np.ndarray, kpts_conf: np.ndarray, box: Tuple[float, float, float, float]) -> float:
    """Estimate torso scale in pixels for perspective-invariant limb velocity."""
    if (
        kpts_xy.shape[0] >= 13
        and min(kpts_conf[L_SHOULDER], kpts_conf[R_SHOULDER], kpts_conf[L_HIP], kpts_conf[R_HIP]) >= 0.25
    ):
        sh = (kpts_xy[L_SHOULDER] + kpts_xy[R_SHOULDER]) * 0.5
        hp = (kpts_xy[L_HIP] + kpts_xy[R_HIP]) * 0.5
        d = math.hypot(float(hp[0] - sh[0]), float(hp[1] - sh[1]))
        if d >= 12.0:
            return d
    return max(24.0, (box[3] - box[1]) * 0.35)


class ViolencePanicDetector:
    """Lightweight pose-velocity fight detector + optical-flow stampede-panic detector."""

    def __init__(
        self,
        limb_speed_thresh: Optional[float] = None,
        pair_dist_ratio: Optional[float] = None,
        panic_radial_thresh: Optional[float] = None,
        panic_turbulence_thresh: Optional[float] = None,
        panic_speed_jump_ratio: Optional[float] = None,
        enabled: Optional[bool] = None,
    ):
        s = get_settings()
        self.enabled = s.violence_enabled if enabled is None else enabled
        self.limb_speed_thresh = float(limb_speed_thresh if limb_speed_thresh is not None else s.violence_limb_speed_thresh)
        self.pair_dist_ratio = float(pair_dist_ratio if pair_dist_ratio is not None else s.violence_pair_dist_ratio)
        self.panic_radial_thresh = float(panic_radial_thresh if panic_radial_thresh is not None else s.panic_radial_thresh)
        self.panic_turbulence_thresh = float(panic_turbulence_thresh if panic_turbulence_thresh is not None else s.panic_turbulence_thresh)
        self.panic_speed_jump_ratio = float(panic_speed_jump_ratio if panic_speed_jump_ratio is not None else s.panic_speed_jump_ratio)

        self._limb_hist: Dict[str, _LimbHistory] = {}
        self._flow_base: Dict[str, _FlowBaseline] = {}
        self._fight_filter = TemporalPersistenceFilter(k=3, n=5)
        self._panic_filter = TemporalPersistenceFilter(k=3, n=6)

    def reset_camera(self, camera_id: str) -> None:
        prefix = f"{camera_id}:"
        for k in list(self._limb_hist.keys()):
            if k.startswith(prefix):
                self._limb_hist.pop(k, None)
        self._flow_base.pop(camera_id, None)
        self._fight_filter.reset(camera_id)
        self._panic_filter.reset(camera_id)

    def detect(
        self,
        camera_id: str,
        poses: List[PoseObservation],
        flow_stats: OpticalFlowStats,
        people_count: int = 0,
        cpi_score: float = 0.0,
        now_sec: Optional[float] = None,
    ) -> ViolencePanicResult:
        out = ViolencePanicResult(radial_panic_score=flow_stats.radial_panic_score)
        if not self.enabled:
            return out

        now = float(now_sec if now_sec is not None else time.monotonic())

        # ------------------------------------------------------------------
        # 1) Fight / Violence check from pose limb velocity spikes
        # ------------------------------------------------------------------
        person_limb_speed: Dict[int, float] = {}
        person_wrists: Dict[int, List[Tuple[float, float]]] = {}

        for obs in poses:
            key = f"{camera_id}:{obs.track_id}"
            th = _torso_height(obs.kpts_xy, obs.kpts_conf, obs.xyxy)
            prev = self._limb_hist.get(key)
            max_spd = 0.0
            wrist_pts: List[Tuple[float, float]] = []

            for idx in (L_WRIST, R_WRIST):
                if obs.kpts_xy.shape[0] > idx and obs.kpts_conf[idx] >= 0.25:
                    wrist_pts.append((float(obs.kpts_xy[idx][0]), float(obs.kpts_xy[idx][1])))

            if prev is not None:
                dt = now - prev.ts
                if 0.02 <= dt <= 1.5:
                    scale = max(18.0, 0.5 * (th + prev.torso_h))
                    for idx in (L_WRIST, R_WRIST, L_ELBOW, R_ELBOW):
                        if (
                            obs.kpts_xy.shape[0] > idx
                            and prev.kpts_xy.shape[0] > idx
                            and obs.kpts_conf[idx] >= 0.28
                            and prev.kpts_conf[idx] >= 0.28
                        ):
                            disp = math.hypot(
                                float(obs.kpts_xy[idx][0] - prev.kpts_xy[idx][0]),
                                float(obs.kpts_xy[idx][1] - prev.kpts_xy[idx][1]),
                            )
                            norm_spd = (disp / scale) / dt
                            # Elbows weighted slightly less than fast punching/swinging wrists
                            if idx in (L_ELBOW, R_ELBOW):
                                norm_spd *= 0.85
                            if norm_spd > max_spd:
                                max_spd = norm_spd

            self._limb_hist[key] = _LimbHistory(
                ts=now,
                kpts_xy=obs.kpts_xy.copy(),
                kpts_conf=obs.kpts_conf.copy(),
                torso_h=th,
                last_speed=max_spd,
            )
            person_limb_speed[obs.track_id] = max_spd
            person_wrists[obs.track_id] = wrist_pts
            out.max_limb_speed = max(out.max_limb_speed, max_spd)

        # Clean stale tracks (> 8s)
        stale_keys = [
            k for k, v in self._limb_hist.items()
            if k.startswith(f"{camera_id}:") and (now - v.ts) > 8.0
        ]
        for k in stale_keys:
            self._limb_hist.pop(k, None)

        # Pairwise proximity + strike/mutual-agitation evaluation
        fight_boxes: List[BoundingBox] = []
        best_fight_speed = 0.0
        for i in range(len(poses)):
            a = poses[i]
            acx, acy = (a.xyxy[0] + a.xyxy[2]) * 0.5, (a.xyxy[1] + a.xyxy[3]) * 0.5
            ah = max(20.0, a.xyxy[3] - a.xyxy[1])
            spd_a = person_limb_speed.get(a.track_id, 0.0)
            for j in range(i + 1, len(poses)):
                b = poses[j]
                bcx, bcy = (b.xyxy[0] + b.xyxy[2]) * 0.5, (b.xyxy[1] + b.xyxy[3]) * 0.5
                bh = max(20.0, b.xyxy[3] - b.xyxy[1])
                avg_h = 0.5 * (ah + bh)
                dist = math.hypot(acx - bcx, acy - bcy)
                if dist > avg_h * self.pair_dist_ratio:
                    continue

                spd_b = person_limb_speed.get(b.track_id, 0.0)
                peak_pair = max(spd_a, spd_b)
                if peak_pair < self.limb_speed_thresh:
                    continue

                mutual_agitation = (spd_a >= self.limb_speed_thresh * 0.72) and (spd_b >= self.limb_speed_thresh * 0.72)
                wrist_intrusion = any(
                    _point_in_box(wx, wy, b.xyxy) for (wx, wy) in person_wrists.get(a.track_id, [])
                ) or any(
                    _point_in_box(wx, wy, a.xyxy) for (wx, wy) in person_wrists.get(b.track_id, [])
                )

                if mutual_agitation or wrist_intrusion:
                    conf = float(np.clip(0.45 + (peak_pair / (self.limb_speed_thresh * 2.5)) * 0.48, 0.45, 0.96))
                    ux1 = min(a.xyxy[0], b.xyxy[0])
                    uy1 = min(a.xyxy[1], b.xyxy[1])
                    ux2 = max(a.xyxy[2], b.xyxy[2])
                    uy2 = max(a.xyxy[3], b.xyxy[3])
                    fight_boxes.append(BoundingBox(
                        x1=round(ux1, 1), y1=round(uy1, 1), x2=round(ux2, 1), y2=round(uy2, 1),
                        label=f"fight:{a.track_id}-{b.track_id}",
                        confidence=round(conf, 3),
                        track_id=a.track_id,
                    ))
                    best_fight_speed = max(best_fight_speed, peak_pair)

        fight_raw = len(fight_boxes) > 0
        fight_conf, fight_hits, fight_win = self._fight_filter.update(f"{camera_id}:violence", fight_raw)
        out.violence_boxes = fight_boxes
        if fight_conf:
            best_conf = max(bb.confidence for bb in fight_boxes)
            sev = Severity.CRITICAL if (best_fight_speed >= self.limb_speed_thresh * 2.0 or len(fight_boxes) >= 2) else Severity.HIGH
            out.alerts.append(AlertEvent(
                alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                camera_id=camera_id,
                hazard_type=HazardType.VIOLENCE,
                severity=sev,
                confidence=round(best_conf, 3),
                cpi_score=cpi_score,
                persistence_hits=fight_hits,
                persistence_window=fight_win,
                summary=(
                    f"Possible fight / physical altercation ({fight_hits}-of-{fight_win} frames, "
                    f"limb speed {best_fight_speed:.1f}x torso/s, {len(fight_boxes)} pair(s))."
                ),
                boxes=fight_boxes[:6],
                metadata={
                    "peak_limb_speed_tps": round(best_fight_speed, 2),
                    "altercation_pairs": len(fight_boxes),
                    "video_time_sec": round(now, 3) if now_sec is not None else None,
                },
            ))

        # ------------------------------------------------------------------
        # 2) Stampede-Panic / Sudden Outward Scatter from Optical Flow
        # ------------------------------------------------------------------
        fb = self._flow_base.get(camera_id)
        if fb is None:
            fb = _FlowBaseline(ema_speed=flow_stats.mean_speed, samples=1)
            self._flow_base[camera_id] = fb

        baseline_spd = max(0.8, fb.ema_speed)
        speed_ratio = flow_stats.mean_speed / baseline_spd if baseline_spd > 0 else 1.0
        enough_motion = flow_stats.active_pixel_ratio >= 0.08
        crowd_ok = people_count >= 4 or flow_stats.active_pixel_ratio >= 0.18

        radial_panic_hit = (
            enough_motion
            and crowd_ok
            and flow_stats.radial_panic_score >= self.panic_radial_thresh
            and flow_stats.mean_speed >= max(2.2, baseline_spd * 1.45)
        )
        chaos_surge_hit = (
            enough_motion
            and crowd_ok
            and flow_stats.turbulence_tau_flow >= self.panic_turbulence_thresh
            and flow_stats.mean_speed >= max(2.8, baseline_spd * self.panic_speed_jump_ratio)
        )
        panic_raw = bool(radial_panic_hit or chaos_surge_hit)

        # Only update rolling baseline on calm frames so a real panic doesn't normalize itself!
        if not panic_raw and flow_stats.mean_speed > 0:
            alpha = 0.08 if fb.samples >= 10 else 0.25
            fb.ema_speed = alpha * flow_stats.mean_speed + (1.0 - alpha) * fb.ema_speed
            fb.samples += 1

        panic_conf, panic_hits, panic_win = self._panic_filter.update(f"{camera_id}:panic", panic_raw)
        out.panic_active = panic_conf
        if panic_conf:
            reason = "sudden radial outward scatter" if radial_panic_hit else "chaotic high-speed crowd surge"
            conf = float(np.clip(
                0.50 + 0.30 * flow_stats.radial_panic_score + 0.20 * min(1.0, (speed_ratio - 1.0) / 2.0),
                0.50, 0.96,
            ))
            sev = Severity.CRITICAL if (people_count >= 8 or cpi_score >= 65 or flow_stats.radial_panic_score >= 0.58) else Severity.HIGH
            out.alerts.append(AlertEvent(
                alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                camera_id=camera_id,
                hazard_type=HazardType.STAMPEDE_PANIC,
                severity=sev,
                confidence=round(conf, 3),
                cpi_score=cpi_score,
                persistence_hits=panic_hits,
                persistence_window=panic_win,
                summary=(
                    f"Stampede-panic alert ({reason}, {panic_hits}-of-{panic_win} frames, "
                    f"radial {flow_stats.radial_panic_score:.2f}, speed {speed_ratio:.1f}x baseline)."
                ),
                metadata={
                    "trigger_reason": reason,
                    "radial_panic_score": round(flow_stats.radial_panic_score, 3),
                    "turbulence_tau_flow": round(flow_stats.turbulence_tau_flow, 3),
                    "mean_speed": round(flow_stats.mean_speed, 2),
                    "speed_ratio": round(speed_ratio, 2),
                    "people_count": people_count,
                    "video_time_sec": round(now, 3) if now_sec is not None else None,
                },
            ))

        return out

    @staticmethod
    def draw_overlays(frame: np.ndarray, result: ViolencePanicResult) -> np.ndarray:
        out = frame.copy()
        for bb in result.violence_boxes:
            x1, y1, x2, y2 = int(bb.x1), int(bb.y1), int(bb.x2), int(bb.y2)
            color = (180, 0, 255)  # vivid magenta for altercation/fight
            cv2.rectangle(out, (x1, y1), (x2, y2), color, 3)
            tag = f"FIGHT / VIOLENCE {bb.confidence:.0%}"
            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.52, 2)
            ly = max(th + 8, y1)
            cv2.rectangle(out, (x1, ly - th - 8), (x1 + tw + 8, ly), color, -1)
            cv2.putText(out, tag, (x1 + 4, ly - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 1, cv2.LINE_AA)
        if result.panic_active:
            h, w = out.shape[:2]
            overlay = out.copy()
            cv2.rectangle(overlay, (0, h - 42), (w, h), (0, 0, 220), -1)
            out = cv2.addWeighted(overlay, 0.72, out, 0.28, 0)
            cv2.putText(
                out,
                f"STAMPEDE / PANIC SCATTER DETECTED (radial={result.radial_panic_score:.2f})",
                (16, h - 14),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
        return out
