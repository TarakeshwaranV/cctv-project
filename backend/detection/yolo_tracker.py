"""
Module 4 (Part C) — YOLOv8n (FP16 CUDA) + ByteTrack Multi-Object Tracker (Task A08)
Owner: TarakeshwaranV (Member A, 75% Backend)

Detects and tracks people, bags/luggage, and vehicles with persistent IDs under occlusion.
Extracts lightweight anonymous upper/lower-body HSV color histograms (NO facial biometrics)
for cross-camera spillover correlation.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import BoundingBox

# COCO class IDs we care about
COCO_PERSON = 0
COCO_VEHICLES = {1, 2, 3, 5, 7}       # bicycle, car, motorcycle, bus, truck
COCO_BAGS = {24, 26, 28}              # backpack, handbag, suitcase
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
    """FP16 YOLOv8n + ByteTrack wrapper optimized for RTX 2050 (4 GB VRAM)."""

    def __init__(self, model_path: Optional[str] = None, conf: float = 0.28):
        s = get_settings()
        self.model_path = model_path or s.yolo_model_path
        self.conf = conf
        self.imgsz = s.input_size
        self.use_fp16 = s.use_fp16
        self.device = s.device
        self._model = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        from ultralytics import YOLO
        self._model = YOLO(self.model_path)

    @staticmethod
    def _extract_body_color_cue(frame: np.ndarray, bb: BoundingBox) -> Optional[np.ndarray]:
        """Compute anonymous HSV histogram of torso/lower body ONLY (excludes head/face top 22%)."""
        h, w = frame.shape[:2]
        x1, x2 = int(np.clip(bb.x1, 0, w - 1)), int(np.clip(bb.x2, 0, w - 1))
        # Start below head/face zone so zero facial data enters the appearance cue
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

    def track(self, frame: np.ndarray, compute_cues: bool = True) -> DetectionFrame:
        self._ensure_loaded()
        out = DetectionFrame()
        results = self._model.track(
            source=frame,
            persist=True,
            tracker="bytetrack.yaml",
            classes=TRACK_CLASSES,
            imgsz=self.imgsz,
            conf=self.conf,
            half=self.use_fp16 and ("cuda" in str(self.device)),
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
        palette = {"person": (0, 220, 120), "bag": (0, 180, 255), "veh": (255, 160, 0)}
        for group, key in [(det.people, "person"), (det.bags, "bag"), (det.vehicles, "veh")]:
            col = palette[key]
            for bb in group:
                cv2.rectangle(out, (int(bb.x1), int(bb.y1)), (int(bb.x2), int(bb.y2)), col, 2)
                tag = f"{bb.label} #{bb.track_id}" if bb.track_id is not None else bb.label
                cv2.putText(out, tag, (int(bb.x1), max(16, int(bb.y1) - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.48, col, 1)
        return out
