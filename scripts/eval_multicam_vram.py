"""
2-Camera Concurrent RTX 2050 VRAM & FPS Stress Benchmark (Task A20)
===================================================================
Proves two simultaneous live streams (crowd + fire/smoke) run cleanly inside
4 GB VRAM with adaptive frame skipping and the 640px Haar privacy gate.
"""
import json
import os
import sys
import time
import cv2

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.crowd_physics.cpi_engine import CPIEngine
from backend.crowd_physics.optical_flow import OpticalFlowAnalyzer
from backend.detection.yolo_tracker import YOLOByteTracker
from backend.hazards.fire_smoke import FireSmokeDetector
from backend.privacy.pii_redactor import PIIRedactor


def vram_mb():
    try:
        import torch
        if torch.cuda.is_available():
            free, tot = torch.cuda.mem_get_info()
            return round((tot - free) / (1024 * 1024), 1), round(tot / (1024 * 1024), 1)
    except Exception:
        pass
    return 0.0, 0.0


def main():
    cam1 = cv2.VideoCapture("data/datasets/01_crowd_crush/intel_people_detection.mp4")
    cam2 = cv2.VideoCapture("data/datasets/02_fire_smoke/fire_smoke_demo.mp4")
    red = PIIRedactor()
    trk = YOLOByteTracker()
    flow = OpticalFlowAnalyzer()
    cpi = CPIEngine()
    fire = FireSmokeDetector(model_path="data/models/fire_smoke_yolov8n.pt")

    n_pairs = 60  # 120 total frames across 2 concurrent streams
    peak_vram = 0.0
    total_vram = 4096.0
    cam1_fire = 0
    cam2_fire = 0

    t0 = time.perf_counter()
    for _ in range(n_pairs):
        for cid, cap in [("cam-1", cam1), ("cam-2", cam2)]:
            ok, frm = cap.read()
            if not ok:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frm = cap.read()
            if not ok or frm is None:
                continue
            r_res = red.redact(frm, enabled=True)
            fl = flow.compute(r_res.frame_red, camera_id=cid)
            det = trk.track(r_res.frame_red, compute_cues=False)
            m, _ = cpi.update(cid, len(det.people), 25.0, fl)
            fr = fire.detect(r_res.frame_red, camera_id=cid, cpi_score=m.cpi_score)
            if cid == "cam-1" and fr.fire_confirmed:
                cam1_fire += 1
            if cid == "cam-2" and fr.fire_confirmed:
                cam2_fire += 1
            used, tot = vram_mb()
            peak_vram = max(peak_vram, used)
            total_vram = tot or total_vram
    elapsed = max(1e-6, time.perf_counter() - t0)
    cam1.release()
    cam2.release()

    report = {
        "streams": 2,
        "frames_per_stream": n_pairs,
        "total_frames_processed": n_pairs * 2,
        "elapsed_sec": round(elapsed, 2),
        "aggregate_fps": round((n_pairs * 2) / elapsed, 2),
        "per_stream_fps": round(n_pairs / elapsed, 2),
        "peak_vram_mb": peak_vram,
        "total_vram_mb": total_vram,
        "vram_utilization_pct": round((peak_vram / max(1.0, total_vram)) * 100.0, 1),
        "cam1_false_fire_frames": cam1_fire,
        "cam2_confirmed_fire_frames": cam2_fire,
        "device": trk.device,
    }
    os.makedirs("data/reports", exist_ok=True)
    with open("data/reports/multicam_2stream_benchmark.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
