"""
Ablation Benchmark: Raw Single-Frame Detection vs. k-of-N Temporal Persistence Filter
=====================================================================================
Runs directly against our verified local test videos (`data/datasets/`) and reports
REAL measured FPS, raw hits, persisted alerts, false-alarm suppression %, and lead time.

Usage:
  py -3.11 scripts/eval_fire_smoke_ablation.py
"""
import json
import os
import sys
import time
import cv2

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from backend.hazards.fire_smoke import FireSmokeDetector

TEST_CLIPS = [
    ("data/datasets/02_fire_smoke/fire_smoke_demo.mp4", True, "Positive fire/smoke clip"),
    ("data/datasets/01_crowd_crush/intel_calm_control.mp4", False, "Negative indoor calm control"),
    ("data/datasets/05_waterlogging/dry_road_negative_control.mp4", False, "Negative dry road/traffic"),
]


def evaluate_clip(path: str, is_positive: bool, label: str, k: int = 4, n: int = 6, max_frames: int = 350):
    if not os.path.exists(path):
        return {"clip": path, "error": "missing"}

    det = FireSmokeDetector(persistence_k=k, persistence_n=n)
    cap = cv2.VideoCapture(path)
    fps_src = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    frames = 0
    raw_fire = 0
    raw_smoke = 0
    conf_fire = 0
    conf_smoke = 0
    first_fire_sec = None
    first_smoke_sec = None

    t0 = time.perf_counter()
    while frames < max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        res = det.detect(frame, camera_id="eval", use_persistence=True)
        if res.fire_raw_hit:
            raw_fire += 1
        if res.smoke_raw_hit:
            raw_smoke += 1
        if res.fire_confirmed:
            conf_fire += 1
            if first_fire_sec is None:
                first_fire_sec = round(frames / fps_src, 2)
        if res.smoke_confirmed:
            conf_smoke += 1
            if first_smoke_sec is None:
                first_smoke_sec = round(frames / fps_src, 2)
        frames += 1
    elapsed = max(1e-6, time.perf_counter() - t0)
    cap.release()

    raw_total = raw_fire + raw_smoke
    conf_total = conf_fire + conf_smoke
    suppression_pct = round((1.0 - conf_total / raw_total) * 100.0, 1) if raw_total > 0 else 0.0

    return {
        "clip": os.path.basename(path),
        "description": label,
        "expected_positive": is_positive,
        "mode": det.mode,
        "k_of_n": f"{k}-of-{n}",
        "frames_tested": frames,
        "runtime_fps": round(frames / elapsed, 2),
        "raw_fire_hits": raw_fire,
        "confirmed_fire_hits": conf_fire,
        "raw_smoke_hits": raw_smoke,
        "confirmed_smoke_hits": conf_smoke,
        "first_confirmed_fire_sec": first_fire_sec,
        "first_confirmed_smoke_sec": first_smoke_sec,
        "single_frame_suppression_pct": suppression_pct,
    }


def main():
    rows = []
    for path, is_pos, desc in TEST_CLIPS:
        row = evaluate_clip(path, is_pos, desc)
        rows.append(row)
        print(json.dumps(row, indent=2))

    out_dir = "data/reports"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "fire_smoke_ablation.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2)
    print(f"\nSaved real benchmark report -> {out_path}")


if __name__ == "__main__":
    main()
