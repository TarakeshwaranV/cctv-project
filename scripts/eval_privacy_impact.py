"""
Privacy Anonymization Impact Benchmark (Raw vs. Redacted Frame Analytics)
=========================================================================
Measures whether local irreversible face/plate blurring hurts downstream
YOLOv8n person detection or trained fire/smoke detection accuracy.
Great quantitative table for viva & capstone report!
"""
import json
import os
import sys
import cv2

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.detection.yolo_tracker import YOLOByteTracker
from backend.hazards.fire_smoke import FireSmokeDetector
from backend.privacy.pii_redactor import PIIRedactor

CLIPS = [
    ("intel_faces_walking_pause.mp4", "data/datasets/08_privacy_raw_test/intel_faces_walking_pause.mp4"),
    ("intel_people_detection.mp4", "data/datasets/01_crowd_crush/intel_people_detection.mp4"),
    ("fire_smoke_demo.mp4", "data/datasets/02_fire_smoke/fire_smoke_demo.mp4"),
]


def main():
    red = PIIRedactor()
    trk_raw = YOLOByteTracker()
    trk_blur = YOLOByteTracker()
    fire = FireSmokeDetector(model_path="data/models/fire_smoke_yolov8n.pt")

    rows = []
    for name, path in CLIPS:
        if not os.path.exists(path):
            continue
        cap = cv2.VideoCapture(path)
        n_frames = 0
        faces_blurred = 0
        raw_people = 0
        blur_people = 0
        raw_fire = 0
        blur_fire = 0
        while n_frames < 60:
            ok, frm = cap.read()
            if not ok or frm is None:
                break
            rr = red.redact(frm, enabled=True)
            faces_blurred += rr.faces_blurred

            dr = trk_raw.track(frm, compute_cues=False)
            db = trk_blur.track(rr.frame_red, compute_cues=False)
            raw_people += len(dr.people)
            blur_people += len(db.people)

            fr_raw = fire.detect(frm, camera_id=f"{name}_r", use_persistence=False)
            fr_blur = fire.detect(rr.frame_red, camera_id=f"{name}_b", use_persistence=False)
            raw_fire += int(fr_raw.fire_raw_hit or fr_raw.smoke_raw_hit)
            blur_fire += int(fr_blur.fire_raw_hit or fr_blur.smoke_raw_hit)
            n_frames += 1
        cap.release()

        retention_pct = round((blur_people / raw_people) * 100.0, 1) if raw_people > 0 else 100.0
        rows.append({
            "clip": name,
            "frames": n_frames,
            "faces_blurred": faces_blurred,
            "raw_person_detections": raw_people,
            "blurred_person_detections": blur_people,
            "person_detection_retention_pct": retention_pct,
            "raw_fire_smoke_hits": raw_fire,
            "blurred_fire_smoke_hits": blur_fire,
        })

    os.makedirs("data/reports", exist_ok=True)
    out = "data/reports/privacy_impact_ablation.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2)
    print(json.dumps(rows, indent=2))
    print(f"Saved -> {out}")


if __name__ == "__main__":
    main()
