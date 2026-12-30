"""
Module 2 (Part F) - Harmful Weapon & Threat Detector (Gun / Knife / Sword / Grenade / Explosive)

Uses fine-tuned YOLO checkpoints auto-discovered from `data/models/`:
  1. `weapon_gun_knife_yolo11n.{onnx,pt}` - YOLO11n fine-tuned on 36,808 gun/knife images
     (reported mAP@50: 0.964 overall | 0.984 gun | 0.944 knife)
  2. `threat_detection_yolov8n.{onnx,pt}` - YOLOv8n fine-tuned for 4 threat classes:
     Gun, Explosive, Grenade, Knife (reported mAP@50: 0.811)

Both models support custom re-training/fine-tuning via `scripts/train_weapons.py` to add
custom classes such as `sword`, `machete`, `bat`, `rifle`, or local CCTV angles!

Passes detections through `TemporalPersistenceFilter` (default 3-of-5 frames) to suppress
single-frame false alarms (phones/umbrellas/shadows) before raising a `CRITICAL` alert.
"""
from __future__ import annotations

import logging
import os
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, BoundingBox, HazardType, Severity
from backend.hazards.fire_smoke import TemporalPersistenceFilter

logger = logging.getLogger(__name__)

_CRITICAL_CLASSES = {"gun", "pistol", "rifle", "firearm", "shotgun", "grenade", "explosive", "bomb"}
_HIGH_CLASSES = {"knife", "sword", "dagger", "machete", "blade", "axe", "weapon"}


@dataclass
class WeaponDetectionResult:
    boxes: List[BoundingBox] = field(default_factory=list)
    raw_hit: bool = False
    confirmed: bool = False
    hits_in_window: int = 0
    window_size: int = 5
    mode_used: str = "disabled"
    alerts: List[AlertEvent] = field(default_factory=list)


class WeaponDetector:
    """Fine-tuned YOLO weapon/threat detector with k-of-N temporal persistence."""

    def __init__(
        self,
        model_path: Optional[str] = None,
        conf_threshold: Optional[float] = None,
        persistence_k: Optional[int] = None,
        persistence_n: Optional[int] = None,
        enabled: Optional[bool] = None,
    ):
        s = get_settings()
        self.enabled = s.weapon_enabled if enabled is None else enabled
        self.conf_threshold = float(conf_threshold if conf_threshold is not None else s.weapon_conf_threshold)
        self.k = int(persistence_k if persistence_k is not None else s.weapon_persistence_k)
        self.n = int(persistence_n if persistence_n is not None else s.weapon_persistence_n)
        self.device = s.resolved_device
        self.imgsz = s.resolved_input_size
        self.filter = TemporalPersistenceFilter(k=self.k, n=self.n)

        candidate = model_path if model_path is not None else s.resolved_weapon_model
        self.model = None
        self.loaded_model_path = ""
        self.runtime = "disabled"
        self.mode = "disabled"
        self.classes: List[str] = []

        if self.enabled and candidate and os.path.exists(candidate):
            try:
                from ultralytics import YOLO
                is_onnx = str(candidate).lower().endswith(".onnx")
                self.model = YOLO(candidate, task="detect") if is_onnx else YOLO(candidate)
                self.loaded_model_path = str(candidate)
                self.runtime = "onnx" if is_onnx else "pytorch"
                self.mode = "yolo_finetuned"
                if getattr(self.model, "names", None):
                    self.classes = [str(v) for v in self.model.names.values()]
                logger.info("WeaponDetector loaded %s (%s, classes=%s)", candidate, self.runtime, self.classes)
            except Exception as exc:
                logger.warning("WeaponDetector could not load %s: %s", candidate, exc)

    def reset_camera(self, camera_id: str) -> None:
        self.filter.reset(camera_id)

    @staticmethod
    def _classify_severity(labels: List[str], best_conf: float) -> Severity:
        lower = {l.lower() for l in labels}
        if any(any(c in l for c in _CRITICAL_CLASSES) for l in lower):
            return Severity.CRITICAL
        if best_conf >= 0.72:
            return Severity.CRITICAL
        return Severity.HIGH

    def detect(
        self,
        frame: np.ndarray,
        camera_id: str = "cam-01",
        cpi_score: float = 0.0,
        use_persistence: bool = True,
        imgsz: Optional[int] = None,
        video_time_sec: Optional[float] = None,
    ) -> WeaponDetectionResult:
        if not self.enabled or self.model is None:
            return WeaponDetectionResult(window_size=self.n, mode_used=self.mode)

        size = imgsz or self.imgsz
        results = self.model.predict(
            source=frame,
            imgsz=size,
            conf=self.conf_threshold,
            device=self.device,
            verbose=False,
        )

        boxes: List[BoundingBox] = []
        if results and results[0].boxes is not None:
            r = results[0]
            names = r.names or {}
            for box in r.boxes:
                cls_id = int(box.cls[0])
                label = str(names.get(cls_id, f"weapon_{cls_id}")).strip().lower()
                conf = float(box.conf[0])
                x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
                boxes.append(BoundingBox(
                    x1=round(x1, 1), y1=round(y1, 1), x2=round(x2, 1), y2=round(y2, 1),
                    label=label, confidence=round(conf, 3),
                ))

        raw_hit = len(boxes) > 0
        if use_persistence:
            confirmed, hits, win = self.filter.update(f"{camera_id}:weapon", raw_hit)
        else:
            confirmed, hits, win = raw_hit, int(raw_hit), 1

        alerts: List[AlertEvent] = []
        if confirmed:
            best_conf = max(b.confidence for b in boxes)
            labels = sorted({b.label for b in boxes})
            sev = self._classify_severity(labels, best_conf)
            meta: Dict = {
                "weapon_types": labels,
                "count": len(boxes),
                "mode": self.mode,
                "runtime": self.runtime,
                "model": os.path.basename(self.loaded_model_path),
            }
            if video_time_sec is not None:
                meta["video_time_sec"] = round(video_time_sec, 3)

            alerts.append(AlertEvent(
                alert_id=f"alt-{uuid.uuid4().hex[:8]}",
                camera_id=camera_id,
                hazard_type=HazardType.WEAPON,
                severity=sev,
                confidence=round(best_conf, 3),
                cpi_score=cpi_score,
                persistence_hits=hits,
                persistence_window=win,
                summary=(
                    f"Potential weapon detected: {', '.join(labels).upper()} "
                    f"({hits}-of-{win} frames, conf {best_conf:.0%})."
                ),
                boxes=boxes[:10],
                metadata=meta,
            ))

        return WeaponDetectionResult(
            boxes=boxes,
            raw_hit=raw_hit,
            confirmed=confirmed,
            hits_in_window=hits,
            window_size=win,
            mode_used=self.mode,
            alerts=alerts,
        )

    @staticmethod
    def draw_overlays(frame: np.ndarray, result: WeaponDetectionResult) -> np.ndarray:
        if not result.boxes:
            return frame
        out = frame.copy()
        win = max(1, result.window_size)
        for bb in result.boxes:
            color = (0, 0, 255) if result.confirmed else (0, 100, 255)
            x1, y1, x2, y2 = int(bb.x1), int(bb.y1), int(bb.x2), int(bb.y2)
            cv2.rectangle(out, (x1, y1), (x2, y2), color, 3)
            tag = f"WEAPON: {bb.label.upper()} {bb.confidence:.0%} [{result.hits_in_window}/{win}]"
            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.52, 2)
            ly = max(th + 8, y1)
            cv2.rectangle(out, (x1, ly - th - 8), (x1 + tw + 8, ly), color, -1)
            cv2.putText(out, tag, (x1 + 4, ly - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 1, cv2.LINE_AA)
        return out
