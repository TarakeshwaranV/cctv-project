"""
Module 2 (Part B) - Human Fall & Prolonged Immobility Detector

Combines:
  1. YOLO26n-pose / YOLO11n-pose / YOLOv8n-pose 17-keypoint torso angle
  2. Bounding-box aspect ratio (width / height >= threshold)
  3. Dwell / immobility timer `T_fall` (uses video timestamps for uploaded files!)
"""
from __future__ import annotations

import logging
import math
import time
import uuid
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, BoundingBox, HazardType, Severity
from backend.hazards.violence_panic import PoseObservation

logger = logging.getLogger(__name__)

# COCO keypoint indices
L_SHOULDER, R_SHOULDER, L_HIP, R_HIP = 5, 6, 11, 12


@dataclass
class _FallState:
    first_down_ts: float
    last_center: Tuple[float, float]
    last_seen_ts: float
    alerted: bool = False


class FallDetector:
    """YOLO-Pose torso angle + aspect ratio + T_fall dwell timer detector."""

    def __init__(self, model_path: Optional[str] = None):
        s = get_settings()
        self.model_path = model_path if model_path is not None else s.resolved_pose_model
        self.torso_angle_thresh = s.fall_torso_angle_deg
        self.aspect_ratio_thresh = s.fall_aspect_ratio_min
        self.t_fall_sec = s.fall_dwell_seconds_t_fall
        self.device = s.resolved_device
        self.use_fp16 = s.resolved_fp16
        self.imgsz = s.resolved_input_size
        self.runtime = "onnx" if str(self.model_path).lower().endswith(".onnx") else "pytorch"
        self.loaded_model_path = self.model_path
        self._model = None
        self._states: Dict[str, _FallState] = {}
        self.last_poses: List[PoseObservation] = []

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        from ultralytics import YOLO
        candidates = [self.model_path]
        for fb in ("yolov8n-pose.pt",):
            if fb not in candidates:
                candidates.append(fb)
        last_err = None
        for path in candidates:
            try:
                is_onnx = str(path).lower().endswith(".onnx")
                self._model = YOLO(path, task="pose") if is_onnx else YOLO(path)
                self.runtime = "onnx" if is_onnx else "pytorch"
                self.loaded_model_path = str(path)
                logger.info("FallDetector loaded %s (%s, imgsz=%d)", path, self.runtime, self.imgsz)
                return
            except Exception as exc:
                last_err = exc
                logger.warning("Failed to load pose model %s: %s", path, exc)
        raise RuntimeError(f"Could not load any YOLO pose model: {last_err}")

    def reset_camera(self, camera_id: str) -> None:
        prefix = f"{camera_id}:"
        for k in list(self._states.keys()):
            if k.startswith(prefix):
                self._states.pop(k, None)

    @staticmethod
    def compute_torso_angle_deg(kpts_xy: np.ndarray, kpts_conf: np.ndarray, min_conf: float = 0.25) -> Optional[float]:
        """Return angle (degrees) between torso vector and vertical axis. 0=upright, 90=horizontal."""
        if kpts_xy.shape[0] < 13:
            return None
        if min(kpts_conf[L_SHOULDER], kpts_conf[R_SHOULDER], kpts_conf[L_HIP], kpts_conf[R_HIP]) < min_conf:
            return None
        sh = (kpts_xy[L_SHOULDER] + kpts_xy[R_SHOULDER]) * 0.5
        hp = (kpts_xy[L_HIP] + kpts_xy[R_HIP]) * 0.5
        dx = float(hp[0] - sh[0])
        dy = float(hp[1] - sh[1])
        if abs(dx) < 1e-3 and abs(dy) < 1e-3:
            return None
        return round(math.degrees(math.atan2(abs(dx), max(1e-3, abs(dy)))), 1)

    def detect(
        self,
        frame: np.ndarray,
        camera_id: str = "cam-01",
        cpi_score: float = 0.0,
        now_sec: Optional[float] = None,
        imgsz: Optional[int] = None,
    ) -> Tuple[List[BoundingBox], List[AlertEvent]]:
        self._ensure_loaded()
        now = now_sec if now_sec is not None else time.monotonic()
        size = imgsz or self.imgsz
        results = self._model.track(
            source=frame,
            persist=True,
            tracker="bytetrack.yaml",
            imgsz=size,
            conf=0.30,
            device=self.device,
            verbose=False,
        )
        fallen_boxes: List[BoundingBox] = []
        alerts: List[AlertEvent] = []
        poses_out: List[PoseObservation] = []
        self.last_poses = poses_out
        if not results or results[0].boxes is None or results[0].keypoints is None:
            return fallen_boxes, alerts

        r = results[0]
        ids = r.boxes.id
        kpts_all = r.keypoints.xy.cpu().numpy()
        confs_all = r.keypoints.conf.cpu().numpy() if r.keypoints.conf is not None else np.ones((len(r.boxes), 17))

        for i in range(len(r.boxes)):
            x1, y1, x2, y2 = [float(v) for v in r.boxes.xyxy[i].tolist()]
            bw, bh = max(1.0, x2 - x1), max(1.0, y2 - y1)
            aspect = bw / bh
            angle = self.compute_torso_angle_deg(kpts_all[i], confs_all[i])
            tid = int(ids[i]) if ids is not None else i
            box_conf = float(r.boxes.conf[i])
            poses_out.append(PoseObservation(
                track_id=tid,
                xyxy=(x1, y1, x2, y2),
                conf=box_conf,
                kpts_xy=kpts_all[i],
                kpts_conf=confs_all[i],
            ))
            key = f"{camera_id}:{tid}"
            cx, cy = (x1 + x2) * 0.5, (y1 + y2) * 0.5

            is_fallen_pose = (aspect >= self.aspect_ratio_thresh) or (angle is not None and angle >= self.torso_angle_thresh)
            if is_fallen_pose:
                st = self._states.get(key)
                if st is None:
                    st = _FallState(first_down_ts=now, last_center=(cx, cy), last_seen_ts=now)
                    self._states[key] = st
                else:
                    disp = math.hypot(cx - st.last_center[0], cy - st.last_center[1])
                    if disp > max(28.0, bh * 0.45):
                        st.first_down_ts = now
                    st.last_center = (cx, cy)
                    st.last_seen_ts = now

                dwell = now - st.first_down_ts
                bb = BoundingBox(
                    x1=x1, y1=y1, x2=x2, y2=y2,
                    label=f"fall:{dwell:.1f}s", confidence=round(float(r.boxes.conf[i]), 3), track_id=tid,
                )
                fallen_boxes.append(bb)

                if dwell >= self.t_fall_sec and not st.alerted:
                    st.alerted = True
                    alerts.append(AlertEvent(
                        alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                        camera_id=camera_id,
                        hazard_type=HazardType.FALL,
                        severity=Severity.CRITICAL if dwell >= self.t_fall_sec * 2.5 else Severity.HIGH,
                        confidence=round(float(r.boxes.conf[i]), 3),
                        cpi_score=cpi_score,
                        summary=(
                            f"Possible human collapse (track #{tid}): immobile {dwell:.1f}s "
                            f"(aspect {aspect:.2f}, torso angle {angle if angle is not None else 'N/A'} deg)."
                        ),
                        boxes=[bb],
                        metadata={
                            "track_id": tid,
                            "dwell_sec": round(dwell, 2),
                            "torso_angle_deg": angle,
                            "aspect_ratio": round(aspect, 2),
                        },
                    ))
            else:
                self._states.pop(key, None)

        stale = [k for k, v in self._states.items() if (now - v.last_seen_ts) > 15.0]
        for k in stale:
            self._states.pop(k, None)

        return fallen_boxes, alerts

    @staticmethod
    def draw_overlays(frame: np.ndarray, fallen_boxes: List[BoundingBox]) -> np.ndarray:
        out = frame.copy()
        for bb in fallen_boxes:
            x1, y1, x2, y2 = int(bb.x1), int(bb.y1), int(bb.x2), int(bb.y2)
            color = (0, 0, 255)
            cv2.rectangle(out, (x1, y1), (x2, y2), color, 3)
            tag = f"FALL {bb.label.upper()}"
            cv2.putText(out, tag, (x1, max(18, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.52, color, 2, cv2.LINE_AA)
        return out
