"""
Module 4 (Part C) - YOLO (YOLO26n / YOLO11n / YOLOv8n + ONNX CPU) + ByteTrack Tracker
Detects and tracks people, bags/lost goods, and vehicles with persistent anonymous IDs.
Extracts lightweight anonymous upper/lower-body HSV color histograms (NO facial biometrics)
for cross-camera spillover correlation.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import BoundingBox

logger = logging.getLogger(__name__)

# COCO class IDs we care about
COCO_PERSON = 0
COCO_VEHICLES = {1, 2, 3, 5, 7}                 # bicycle, car, motorcycle, bus, truck
COCO_BAGS = {24, 25, 26, 28, 63, 67}            # backpack, umbrella, handbag, suitcase, laptop, cell phone
TRACK_CLASSES = [COCO_PERSON, *sorted(COCO_VEHICLES), *sorted(COCO_BAGS)]


@dataclass
class DetectionFrame:
    people: List[BoundingBox] = field(default_factory=list)
    bags: List[BoundingBox] = field(default_factory=list)
    vehicles: List[BoundingBox] = field(default_factory=list)
    appearance_cues: Dict[int, np.ndarray] = field(default_factory=dict)  # track_id -> HSV hist (no face!)

    @property
    def all_boxes(self) -> List[BoundingBox]:
        return [*self.people, *self.bags, *self.vehicles]

    @property
    def person_xyxy(self) -> List[Tuple[float, float, float, float]]:
        return [(b.x1, b.y1, b.x2, b.y2) for b in self.people]


class YOLOByteTracker:
    """YOLO26n/11n/8n + ByteTrack wrapper (auto ONNX on CPU, FP16 on CUDA)."""

    def __init__(self, model_path: Optional[str] = None, conf: float = 0.28):
        s = get_settings()
        self.model_path = model_path if model_path is not None else s.resolved_yolo_model
        self.conf = conf
        self.imgsz = s.resolved_input_size
        self.device = s.resolved_device
        self.use_fp16 = s.resolved_fp16
        self._model = None
        self.runtime = "onnx" if str(self.model_path).lower().endswith(".onnx") else "pytorch"
        self.loaded_model_path = self.model_path

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        from ultralytics import YOLO
        candidates = [self.model_path]
        for fb in ("yolov8n.pt",):
            if fb not in candidates:
                candidates.append(fb)
        last_err = None
        for path in candidates:
            try:
                is_onnx = str(path).lower().endswith(".onnx")
                self._model = YOLO(path, task="detect") if is_onnx else YOLO(path)
                self.loaded_model_path = str(path)
                self.runtime = "onnx" if is_onnx else "pytorch"
                logger.info("YOLOByteTracker loaded %s (%s, imgsz=%d)", path, self.runtime, self.imgsz)
                return
            except Exception as exc:
                last_err = exc
                logger.warning("Failed to load YOLO model %s: %s", path, exc)
        raise RuntimeError(f"Could not load any YOLO detection model: {last_err}")

    def reset_tracker(self) -> None:
        """Reset ByteTrack internal state so separate uploaded videos never share IDs."""
        if self._model is None:
            return
        predictor = getattr(self._model, "predictor", None)
        if predictor is not None and hasattr(predictor, "trackers"):
            for tr in getattr(predictor, "trackers", []) or []:
                if hasattr(tr, "reset"):
                    try:
                        tr.reset()
                    except Exception:
                        pass

    @staticmethod
    def _extract_body_color_cue(frame: np.ndarray, bb: BoundingBox) -> Optional[np.ndarray]:
        """Compute anonymous HSV histogram of torso/lower body ONLY (excludes head/face top 25%)."""
        h, w = frame.shape[:2]
        x1, x2 = int(np.clip(bb.x1, 0, w - 1)), int(np.clip(bb.x2, 0, w - 1))
        bh = bb.y2 - bb.y1
        y1 = int(np.clip(bb.y1 + 0.25 * bh, 0, h - 1))
        y2 = int(np.clip(bb.y2, 0, h - 1))
        if x2 - x1 < 8 or y2 - y1 < 12:
            return None
        crop = frame[y1:y2, x1:x2]
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [12, 8], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        return hist.flatten()

    def track(self, frame: np.ndarray, compute_cues: bool = True, imgsz: Optional[int] = None) -> DetectionFrame:
        self._ensure_loaded()
        out = DetectionFrame()
        size = imgsz or self.imgsz
        results = self._model.track(
            source=frame,
            persist=True,
            tracker="bytetrack.yaml",
            classes=TRACK_CLASSES,
            imgsz=size,
            conf=self.conf,
            device=self.device,
            verbose=False,
        )
        if not results or results[0].boxes is None:
            return out

        r = results[0]
        names = r.names or {}
        ids = r.boxes.id
        for i in range(len(r.boxes)):
            cls_id = int(r.boxes.cls[i])
            conf = float(r.boxes.conf[i])
            x1, y1, x2, y2 = [float(v) for v in r.boxes.xyxy[i].tolist()]
            tid = int(ids[i]) if ids is not None else None
            label = str(names.get(cls_id, cls_id))
            bb = BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2, label=label, confidence=round(conf, 3), track_id=tid)
            if cls_id == COCO_PERSON:
                out.people.append(bb)
                if compute_cues and tid is not None:
                    cue = self._extract_body_color_cue(frame, bb)
                    if cue is not None:
                        out.appearance_cues[tid] = cue
            elif cls_id in COCO_BAGS:
                out.bags.append(bb)
            elif cls_id in COCO_VEHICLES:
                out.vehicles.append(bb)
        return out

    @staticmethod
    def draw_tracks(frame: np.ndarray, det: DetectionFrame) -> np.ndarray:
        out = frame.copy()
        palette = {"person": (80, 220, 120), "bag": (0, 190, 255), "veh": (255, 160, 40)}
        for group, key in [(det.people, "person"), (det.bags, "bag"), (det.vehicles, "veh")]:
            col = palette[key]
            for bb in group:
                x1, y1, x2, y2 = int(bb.x1), int(bb.y1), int(bb.x2), int(bb.y2)
                cv2.rectangle(out, (x1, y1), (x2, y2), col, 2)
                tag = f"{bb.label} #{bb.track_id}" if bb.track_id is not None else bb.label
                if key != "person":
                    tag = f"{tag} {bb.confidence:.0%}"
                (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.44, 1)
                ly = max(th + 6, y1)
                cv2.rectangle(out, (x1, ly - th - 6), (x1 + tw + 6, ly), col, -1)
                cv2.putText(out, tag, (x1 + 3, ly - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (15, 15, 15), 1, cv2.LINE_AA)
        return out
