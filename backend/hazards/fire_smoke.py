"""
Module 2 - Fire & Early Smoke Detection with Temporal Persistence (k-of-N)

Dual-mode design:
  1. Learned YOLO Mode: Automatically activates when `FIRE_MODEL_PATH` (or auto-discovered
     `data/models/fire_smoke_yolov8n.{onnx,pt}`) exists. Supports both PyTorch and ONNX Runtime.
  2. Heuristic Baseline Mode: Fallback when no fine-tuned checkpoint is provided (or `model_path=""`).
       - Fire: YCrCb + HSV warm-flame rule combined with temporal flicker check.
       - Early Smoke: Low-saturation gray plume mask combined with MOG2 foreground motion.

Both modes pass through the reusable `TemporalPersistenceFilter` (k-of-N) to slash
single-frame false alarms before raising `AlertEvent` objects.
"""
from __future__ import annotations

import logging
import os
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, BoundingBox, HazardType, Severity

logger = logging.getLogger(__name__)


class TemporalPersistenceFilter:
    """Sliding-window k-of-N persistence filter shared across Module 2 hazards."""

    def __init__(self, k: int = 4, n: int = 6):
        if k < 1 or n < 1 or k > n:
            raise ValueError(f"Invalid k-of-N window: k={k}, n={n} (require 1 <= k <= n)")
        self.k = k
        self.n = n
        self._windows: Dict[str, Deque[bool]] = {}
        self.raw_positive_frames: Dict[str, int] = {}
        self.confirmed_alerts: Dict[str, int] = {}

    def update(self, key: str, hit: bool) -> Tuple[bool, int, int]:
        """Record a frame hit for `key`. Returns (confirmed, hits_in_window, window_len)."""
        win = self._windows.setdefault(key, deque(maxlen=self.n))
        win.append(bool(hit))
        if hit:
            self.raw_positive_frames[key] = self.raw_positive_frames.get(key, 0) + 1
        hits = sum(win)
        confirmed = bool(hit and hits >= self.k)
        if confirmed:
            self.confirmed_alerts[key] = self.confirmed_alerts.get(key, 0) + 1
        return confirmed, hits, self.n

    def reset(self, key: Optional[str] = None) -> None:
        if key is None:
            self._windows.clear()
            self.raw_positive_frames.clear()
            self.confirmed_alerts.clear()
        else:
            prefix = f"{key}:"
            for k_name in list(self._windows.keys()):
                if k_name == key or k_name.startswith(prefix):
                    self._windows.pop(k_name, None)


@dataclass
class FireSmokeDetectionResult:
    fire_boxes: List[BoundingBox] = field(default_factory=list)
    smoke_boxes: List[BoundingBox] = field(default_factory=list)
    fire_raw_hit: bool = False
    smoke_raw_hit: bool = False
    fire_confirmed: bool = False
    smoke_confirmed: bool = False
    fire_hits_in_window: int = 0
    smoke_hits_in_window: int = 0
    window_size: int = 6
    mode_used: str = "heuristic"
    alerts: List[AlertEvent] = field(default_factory=list)


class FireSmokeDetector:
    """Dual-mode Fire & Early Smoke detector with k-of-N temporal persistence."""

    def __init__(
        self,
        model_path: Optional[str] = None,
        persistence_k: Optional[int] = None,
        persistence_n: Optional[int] = None,
        conf_threshold: Optional[float] = None,
        min_area_ratio: float = 0.004,
        flicker_diff_thresh: float = 8.0,
    ):
        settings = get_settings()
        self.k = persistence_k if persistence_k is not None else settings.persistence_k
        self.n = persistence_n if persistence_n is not None else settings.persistence_n
        self.conf_threshold = conf_threshold if conf_threshold is not None else settings.fire_conf_threshold
        self.min_area_ratio = min_area_ratio
        self.flicker_diff_thresh = flicker_diff_thresh
        self.device = settings.resolved_device
        self.use_fp16 = settings.resolved_fp16
        self.input_size = settings.resolved_input_size

        self.filter = TemporalPersistenceFilter(k=self.k, n=self.n)
        self._prev_gray: Dict[str, np.ndarray] = {}
        self._mog2: Dict[str, cv2.BackgroundSubtractorMOG2] = {}

        # Explicit model_path="" forces heuristic mode (used by unit tests).
        candidate = model_path if model_path is not None else settings.resolved_fire_model
        self.model = None
        self.mode = "heuristic"
        self.loaded_model_path = ""
        self.runtime = "heuristic"
        if candidate and os.path.exists(candidate):
            try:
                from ultralytics import YOLO
                is_onnx = str(candidate).lower().endswith(".onnx")
                self.model = YOLO(candidate, task="detect") if is_onnx else YOLO(candidate)
                self.mode = "yolo_finetuned"
                self.runtime = "onnx" if is_onnx else "pytorch"
                self.loaded_model_path = str(candidate)
                logger.info("FireSmokeDetector loaded %s (%s, imgsz=%d)", candidate, self.runtime, self.input_size)
            except Exception as exc:
                logger.warning("FireSmokeDetector falling back to heuristic (%s: %s)", candidate, exc)

    def reset_camera(self, camera_id: str) -> None:
        self.filter.reset(camera_id)
        self._prev_gray.pop(camera_id, None)
        self._mog2.pop(camera_id, None)

    @staticmethod
    def _coverage_ratio(boxes: List[BoundingBox], frame_shape: Tuple[int, int]) -> float:
        h, w = frame_shape[:2]
        frame_area = max(1.0, float(h * w))
        total = sum(max(0.0, b.x2 - b.x1) * max(0.0, b.y2 - b.y1) for b in boxes)
        return min(1.0, total / frame_area)

    def _detect_yolo(self, frame: np.ndarray, imgsz: Optional[int] = None) -> Tuple[List[BoundingBox], List[BoundingBox]]:
        fire_boxes: List[BoundingBox] = []
        smoke_boxes: List[BoundingBox] = []
        size = imgsz or self.input_size
        results = self.model.predict(
            source=frame,
            imgsz=size,
            conf=self.conf_threshold,
            device=self.device,
            verbose=False,
        )
        if not results or results[0].boxes is None:
            return fire_boxes, smoke_boxes
        r = results[0]
        names = r.names or {}
        for box in r.boxes:
            cls_id = int(box.cls[0])
            label = str(names.get(cls_id, cls_id)).lower()
            conf = float(box.conf[0])
            x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
            bb = BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2, label=label, confidence=round(conf, 3))
            if "fire" in label or "flame" in label:
                fire_boxes.append(bb)
            elif "smoke" in label:
                smoke_boxes.append(bb)
        return fire_boxes, smoke_boxes

    def _detect_heuristic(
        self, frame: np.ndarray, camera_id: str
    ) -> Tuple[List[BoundingBox], List[BoundingBox]]:
        h, w = frame.shape[:2]
        frame_area = float(h * w)
        min_area = max(350.0, frame_area * self.min_area_ratio)

        scale = 1.0
        if max(h, w) > 960:
            scale = 640.0 / float(max(h, w))
            work = cv2.resize(frame, (int(w * scale), int(h * scale)))
        else:
            work = frame

        wh, ww = work.shape[:2]
        w_min_area = max(180.0, float(wh * ww) * self.min_area_ratio)

        gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
        prev_gray = self._prev_gray.get(camera_id)
        if prev_gray is None or prev_gray.shape != gray.shape:
            motion_mask = np.zeros_like(gray)
        else:
            diff = cv2.absdiff(gray, prev_gray)
            _, motion_mask = cv2.threshold(diff, self.flicker_diff_thresh, 255, cv2.THRESH_BINARY)
        self._prev_gray[camera_id] = gray

        # --- 1) Fire mask: YCrCb flame rule + HSV warm hue + flicker ---
        ycrcb = cv2.cvtColor(work, cv2.COLOR_BGR2YCrCb)
        y_ch, cr_ch, cb_ch = cv2.split(ycrcb)
        hsv = cv2.cvtColor(work, cv2.COLOR_BGR2HSV)
        h_ch, s_ch, v_ch = cv2.split(hsv)

        ycrcb_fire = (y_ch > 155) & (cr_ch > 148) & (cb_ch < 120) & (cr_ch > cb_ch + 28)
        hsv_fire = ((h_ch <= 32) | (h_ch >= 170)) & (s_ch >= 115) & (v_ch >= 185)
        fire_color = (ycrcb_fire & hsv_fire).astype(np.uint8) * 255

        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        fire_color = cv2.morphologyEx(fire_color, cv2.MORPH_OPEN, kernel)
        fire_color = cv2.morphologyEx(fire_color, cv2.MORPH_DILATE, kernel)

        fire_boxes: List[BoundingBox] = []
        contours, _ = cv2.findContours(fire_color, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < w_min_area:
                continue
            bx, by, bw, bh = cv2.boundingRect(cnt)
            roi_motion = motion_mask[by : by + bh, bx : bx + bw]
            flicker_ratio = float(np.count_nonzero(roi_motion)) / max(1.0, float(bw * bh))
            if prev_gray is not None and flicker_ratio < 0.03:
                continue
            conf = float(np.clip(0.45 + flicker_ratio * 1.4 + min(area / (wh * ww), 0.15) * 1.5, 0.0, 0.96))
            fire_boxes.append(BoundingBox(
                x1=bx / scale, y1=by / scale, x2=(bx + bw) / scale, y2=(by + bh) / scale,
                label="fire", confidence=round(conf, 3),
            ))

        # --- 2) Early smoke mask: low-saturation gray + MOG2 moving foreground ---
        bg = self._mog2.get(camera_id)
        if bg is None:
            bg = cv2.createBackgroundSubtractorMOG2(history=120, varThreshold=28, detectShadows=False)
            self._mog2[camera_id] = bg
        fg = bg.apply(work)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, kernel)

        smoke_color = (s_ch < 58) & (v_ch > 105) & (v_ch < 238)
        smoke_mask = (smoke_color & (fg > 0)).astype(np.uint8) * 255
        smoke_mask = cv2.morphologyEx(smoke_mask, cv2.MORPH_CLOSE, kernel)
        smoke_mask = cv2.bitwise_and(smoke_mask, cv2.bitwise_not(fire_color))

        smoke_boxes: List[BoundingBox] = []
        s_min_area = max(min_area * 1.8 * (scale ** 2), float(wh * ww) * 0.015)
        s_contours, _ = cv2.findContours(smoke_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in s_contours:
            area = cv2.contourArea(cnt)
            if area < s_min_area:
                continue
            bx, by, bw, bh = cv2.boundingRect(cnt)
            solidity = float(area) / max(1.0, float(bw * bh))
            if solidity < 0.25 or solidity > 0.95:
                continue
            roi_gray = gray[by : by + bh, bx : bx + bw]
            lap_var = float(cv2.Laplacian(roi_gray, cv2.CV_64F).var())
            if lap_var > 450.0:
                continue
            conf = float(np.clip(0.38 + min(area / (wh * ww), 0.25) * 1.2 + (1.0 - min(lap_var / 450.0, 1.0)) * 0.2, 0.0, 0.90))
            smoke_boxes.append(BoundingBox(
                x1=bx / scale, y1=by / scale, x2=(bx + bw) / scale, y2=(by + bh) / scale,
                label="smoke", confidence=round(conf, 3),
            ))

        return fire_boxes, smoke_boxes

    def detect(
        self,
        frame: np.ndarray,
        camera_id: str = "cam-01",
        cpi_score: float = 0.0,
        use_persistence: bool = True,
        imgsz: Optional[int] = None,
        video_time_sec: Optional[float] = None,
    ) -> FireSmokeDetectionResult:
        """Analyze one frame (raw or redacted) and emit k-of-N verified alerts."""
        if self.model is not None:
            fire_boxes, smoke_boxes = self._detect_yolo(frame, imgsz=imgsz)
        else:
            fire_boxes, smoke_boxes = self._detect_heuristic(frame, camera_id)

        fire_raw = len(fire_boxes) > 0
        smoke_raw = len(smoke_boxes) > 0

        if use_persistence:
            fire_conf, fire_hits, win = self.filter.update(f"{camera_id}:fire", fire_raw)
            smoke_conf, smoke_hits, _ = self.filter.update(f"{camera_id}:smoke", smoke_raw)
        else:
            fire_conf, fire_hits, win = fire_raw, int(fire_raw), 1
            smoke_conf, smoke_hits = smoke_raw, int(smoke_raw)

        alerts: List[AlertEvent] = []
        if fire_conf:
            best_conf = max(b.confidence for b in fire_boxes)
            cov = self._coverage_ratio(fire_boxes, frame.shape[:2])
            sev = Severity.CRITICAL if (cov >= 0.02 or best_conf >= 0.65) else Severity.HIGH
            meta = {
                "mode": self.mode,
                "runtime": self.runtime,
                "region_count": len(fire_boxes),
                "coverage_ratio": round(cov, 4),
            }
            if video_time_sec is not None:
                meta["video_time_sec"] = round(video_time_sec, 3)
            alerts.append(AlertEvent(
                alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                camera_id=camera_id,
                hazard_type=HazardType.FIRE,
                severity=sev,
                confidence=round(best_conf, 3),
                cpi_score=cpi_score,
                persistence_hits=fire_hits,
                persistence_window=win,
                summary=(
                    f"Fire flame confirmed ({fire_hits}-of-{win} frames, "
                    f"conf {best_conf:.0%}, area {cov*100:.1f}%, {self.mode})."
                ),
                boxes=fire_boxes[:10],
                metadata=meta,
            ))
        if smoke_conf:
            best_conf = max(b.confidence for b in smoke_boxes)
            cov = self._coverage_ratio(smoke_boxes, frame.shape[:2])
            if cov >= 0.12 or (cov >= 0.06 and best_conf >= 0.65):
                sev = Severity.CRITICAL
            elif cov >= 0.035 or best_conf >= 0.55:
                sev = Severity.HIGH
            else:
                sev = Severity.WARN
            meta = {
                "mode": self.mode,
                "runtime": self.runtime,
                "region_count": len(smoke_boxes),
                "coverage_ratio": round(cov, 4),
            }
            if video_time_sec is not None:
                meta["video_time_sec"] = round(video_time_sec, 3)
            alerts.append(AlertEvent(
                alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                camera_id=camera_id,
                hazard_type=HazardType.SMOKE,
                severity=sev,
                confidence=round(best_conf, 3),
                cpi_score=cpi_score,
                persistence_hits=smoke_hits,
                persistence_window=win,
                summary=(
                    f"Smoke plume confirmed ({smoke_hits}-of-{win} frames, "
                    f"conf {best_conf:.0%}, area {cov*100:.1f}%, {self.mode})."
                ),
                boxes=smoke_boxes[:10],
                metadata=meta,
            ))

        return FireSmokeDetectionResult(
            fire_boxes=fire_boxes,
            smoke_boxes=smoke_boxes,
            fire_raw_hit=fire_raw,
            smoke_raw_hit=smoke_raw,
            fire_confirmed=fire_conf,
            smoke_confirmed=smoke_conf,
            fire_hits_in_window=fire_hits,
            smoke_hits_in_window=smoke_hits,
            window_size=win,
            mode_used=self.mode,
            alerts=alerts,
        )

    @staticmethod
    def draw_overlays(frame: np.ndarray, result: FireSmokeDetectionResult) -> np.ndarray:
        """Annotate frame with fire (red) and smoke (amber) detection boxes."""
        out = frame.copy()
        win = max(1, result.window_size)
        for bb in result.fire_boxes:
            color = (0, 0, 255) if result.fire_confirmed else (0, 110, 255)
            x1, y1, x2, y2 = int(bb.x1), int(bb.y1), int(bb.x2), int(bb.y2)
            cv2.rectangle(out, (x1, y1), (x2, y2), color, 3 if result.fire_confirmed else 2)
            tag = f"FIRE {bb.confidence:.0%} [{result.fire_hits_in_window}/{win}]"
            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.52, 2)
            ly = max(th + 8, y1)
            cv2.rectangle(out, (x1, ly - th - 8), (x1 + tw + 8, ly), color, -1)
            cv2.putText(out, tag, (x1 + 4, ly - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 1, cv2.LINE_AA)
        for bb in result.smoke_boxes:
            color = (0, 180, 255) if result.smoke_confirmed else (175, 175, 175)
            x1, y1, x2, y2 = int(bb.x1), int(bb.y1), int(bb.x2), int(bb.y2)
            cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
            tag = f"SMOKE {bb.confidence:.0%} [{result.smoke_hits_in_window}/{win}]"
            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.50, 2)
            ly = max(th + 8, y1)
            cv2.rectangle(out, (x1, ly - th - 8), (x1 + tw + 8, ly), color, -1)
            cv2.putText(out, tag, (x1 + 4, ly - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (15, 15, 15), 1, cv2.LINE_AA)
        return out
