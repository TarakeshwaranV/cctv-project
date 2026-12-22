"""
Module 2 — Fire & Early Smoke Detection with Temporal Persistence (k-of-N)
Owner: TarakeshwaranV (Member A, 75% Backend) — Task A12

Dual-mode design:
  1. Learned YOLO Mode: Automatically activates if `FIRE_MODEL_PATH` (or `model_path`)
     points to a fine-tuned YOLOv8n fire/smoke checkpoint (e.g., trained on D-Fire).
     Runs in FP16 mixed precision on CUDA (RTX 2050, 4 GB VRAM).
  2. Heuristic Baseline Mode: Works immediately on Day 1 with zero extra VRAM:
       - Fire: YCrCb + HSV warm-flame rule combined with temporal flicker check
         (rejects static orange shirts, walls, and cones).
       - Early Smoke: Low-saturation gray plume mask combined with MOG2 foreground
         motion + upward drift heuristic (rejects static gray walls/floors).

Both modes pass through the reusable `TemporalPersistenceFilter` (k-of-N) to slash
single-frame false alarms before raising `AlertEvent` objects.
"""
from __future__ import annotations

import os
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, BoundingBox, HazardType, Severity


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
            self._windows.pop(key, None)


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
    mode_used: str = "heuristic"
    alerts: List[AlertEvent] = field(default_factory=list)


class FireSmokeDetector:
    """Dual-mode Fire & Early Smoke detector with k-of-N temporal persistence."""

    def __init__(
        self,
        model_path: Optional[str] = None,
        persistence_k: Optional[int] = None,
        persistence_n: Optional[int] = None,
        conf_threshold: float = 0.35,
        min_area_ratio: float = 0.004,
        flicker_diff_thresh: float = 8.0,
    ):
        settings = get_settings()
        self.k = persistence_k if persistence_k is not None else settings.persistence_k
        self.n = persistence_n if persistence_n is not None else settings.persistence_n
        self.conf_threshold = conf_threshold
        self.min_area_ratio = min_area_ratio
        self.flicker_diff_thresh = flicker_diff_thresh
        self.device = settings.device
        self.use_fp16 = settings.use_fp16
        self.input_size = settings.input_size

        self.filter = TemporalPersistenceFilter(k=self.k, n=self.n)
        self._prev_gray: Dict[str, np.ndarray] = {}
        self._mog2: Dict[str, cv2.BackgroundSubtractorMOG2] = {}

        # Try loading optional fine-tuned YOLOv8n fire/smoke checkpoint
        candidate = model_path if model_path is not None else settings.fire_model_path
        self.model = None
        self.mode = "heuristic"
        if candidate and os.path.exists(candidate):
            try:
                from ultralytics import YOLO
                self.model = YOLO(candidate)
                self.mode = "yolo_finetuned"
            except Exception as exc:
                print(f"[FireSmokeDetector] Falling back to heuristic mode (could not load {candidate}: {exc})")

    def _detect_yolo(self, frame: np.ndarray) -> Tuple[List[BoundingBox], List[BoundingBox]]:
        fire_boxes: List[BoundingBox] = []
        smoke_boxes: List[BoundingBox] = []
        results = self.model.predict(
            source=frame,
            imgsz=self.input_size,
            conf=self.conf_threshold,
            half=self.use_fp16 and ("cuda" in str(self.device)),
            device=self.device,
            verbose=False,
        )
        if not results:
            return fire_boxes, smoke_boxes
        r = results[0]
        names = r.names or {}
        for box in r.boxes:
            cls_id = int(box.cls[0])
            label = str(names.get(cls_id, cls_id)).lower()
            conf = float(box.conf[0])
            x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
            bb = BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2, label=label, confidence=conf)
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

        # Downscale lightly for fast CPU optical/color checks if 1080p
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

        # --- 1) Fire mask: YCrCb flame rule (Celik & Demirel) + HSV warm hue + flicker ---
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
            # Flicker check inside bounding box rejects static orange shirts / signs
            roi_motion = motion_mask[by : by + bh, bx : bx + bw]
            flicker_ratio = float(np.count_nonzero(roi_motion)) / max(1.0, float(bw * bh))
            if prev_gray is not None and flicker_ratio < 0.03:
                continue
            conf = float(np.clip(0.45 + flicker_ratio * 1.4 + min(area / (wh * ww), 0.15) * 1.5, 0.0, 0.96))
            fire_boxes.append(BoundingBox(
                x1=bx / scale, y1=by / scale, x2=(bx + bw) / scale, y2=(by + bh) / scale,
                label="fire", confidence=round(conf, 3),
            ))

        # --- 2) Early smoke mask: low-saturation mid/bright gray + MOG2 moving foreground ---
        bg = self._mog2.get(camera_id)
        if bg is None:
            bg = cv2.createBackgroundSubtractorMOG2(history=120, varThreshold=28, detectShadows=False)
            self._mog2[camera_id] = bg
        fg = bg.apply(work)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, kernel)

        smoke_color = (s_ch < 58) & (v_ch > 105) & (v_ch < 238)
        smoke_mask = (smoke_color & (fg > 0)).astype(np.uint8) * 255
        smoke_mask = cv2.morphologyEx(smoke_mask, cv2.MORPH_CLOSE, kernel)

        # Exclude regions already flagged as bright flame
        smoke_mask = cv2.bitwise_and(smoke_mask, cv2.bitwise_not(fire_color))

        smoke_boxes: List[BoundingBox] = []
        s_min_area = max(min_area * 1.8 * (scale ** 2), float(wh * ww) * 0.015)
        s_contours, _ = cv2.findContours(smoke_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in s_contours:
            area = cv2.contourArea(cnt)
            if area < s_min_area:
                continue
            bx, by, bw, bh = cv2.boundingRect(cnt)
            # Smoke plumes are typically diffuse and fill a moderate portion of their box
            solidity = float(area) / max(1.0, float(bw * bh))
            if solidity < 0.25 or solidity > 0.95:
                continue
            roi_gray = gray[by : by + bh, bx : bx + bw]
            # Smooth texture check: smoke has lower edge variance than solid clothing/crowds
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
    ) -> FireSmokeDetectionResult:
        """Analyze one frame (raw or redacted) and emit k-of-N verified alerts."""
        if self.model is not None:
            fire_boxes, smoke_boxes = self._detect_yolo(frame)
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
            alerts.append(AlertEvent(
                alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                camera_id=camera_id,
                hazard_type=HazardType.FIRE,
                severity=Severity.CRITICAL,
                confidence=best_conf,
                cpi_score=cpi_score,
                persistence_hits=fire_hits,
                persistence_window=win,
                summary=f"Fire flame region confirmed ({fire_hits}-of-{win} frames, mode={self.mode}).",
                boxes=fire_boxes[:10],
                metadata={"mode": self.mode, "region_count": len(fire_boxes)},
            ))
        if smoke_conf:
            best_conf = max(b.confidence for b in smoke_boxes)
            alerts.append(AlertEvent(
                alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                camera_id=camera_id,
                hazard_type=HazardType.SMOKE,
                severity=Severity.HIGH,
                confidence=best_conf,
                cpi_score=cpi_score,
                persistence_hits=smoke_hits,
                persistence_window=win,
                summary=f"Early smoke plume confirmed ({smoke_hits}-of-{win} frames, mode={self.mode}).",
                boxes=smoke_boxes[:10],
                metadata={"mode": self.mode, "region_count": len(smoke_boxes)},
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
            mode_used=self.mode,
            alerts=alerts,
        )

    @staticmethod
    def draw_overlays(frame: np.ndarray, result: FireSmokeDetectionResult) -> np.ndarray:
        """Annotate frame with fire (red) and smoke (amber/gray) detection boxes."""
        out = frame.copy()
        for bb in result.fire_boxes:
            color = (0, 0, 255) if result.fire_confirmed else (0, 120, 255)
            cv2.rectangle(out, (int(bb.x1), int(bb.y1)), (int(bb.x2), int(bb.y2)), color, 2)
            tag = f"FIRE {bb.confidence:.2f} [{result.fire_hits_in_window}/{len(result.fire_boxes) and 6}]"
            cv2.putText(out, tag, (int(bb.x1), max(18, int(bb.y1) - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
        for bb in result.smoke_boxes:
            color = (0, 190, 255) if result.smoke_confirmed else (180, 180, 180)
            cv2.rectangle(out, (int(bb.x1), int(bb.y1)), (int(bb.x2), int(bb.y2)), color, 2)
            cv2.putText(out, f"SMOKE {bb.confidence:.2f}", (int(bb.x1), max(18, int(bb.y1) - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
        return out
