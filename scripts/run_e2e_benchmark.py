"""
End-to-End RTX 2050 Multi-Module Verification & Benchmark Runner
================================================================
Tests ALL core backend modules (TarakeshwaranV, 75% Backend) against our verified
local CCTV clips and reports REAL measured FPS, VRAM MB, CPI scores, detections,
faces blurred, and API calls saved %.

Usage:
  py -3.11 scripts/run_e2e_benchmark.py
"""
import json
import os
import sys
import time
import cv2

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.commander.semantic_search import SemanticTimelineSearch
from backend.commander.vlm_router import VLMRouter
from backend.core.schemas import CommanderSearchRequest, PlaybookLanguage, PlaybookRequest, ZonePolygon, ZoneType
from backend.crowd_physics.cpi_engine import CPIEngine
from backend.crowd_physics.optical_flow import OpticalFlowAnalyzer
from backend.detection.yolo_tracker import YOLOByteTracker
from backend.hazards.blocked_exit import ZoneMonitor
from backend.hazards.fall_detector import FallDetector
from backend.hazards.fire_smoke import FireSmokeDetector
from backend.privacy.pii_redactor import PIIRedactor


def get_vram_mb():
    try:
        import torch
        if torch.cuda.is_available():
            free, total = torch.cuda.mem_get_info()
            return round((total - free) / (1024 * 1024), 1), round(total / (1024 * 1024), 1)
    except Exception:
        pass
    return 0.0, 0.0


def run_clip(label, path, max_frames=90, run_pose=False, run_fire=True, zones=None, roi_m2=40.0,
             redactor=None, tracker=None, flow=None, cpi=None, fire=None, fall=None, zmon=None, vlm=None, sidx=None):
    if not os.path.exists(path):
        return {"label": label, "error": f"missing {path}"}
    cap = cv2.VideoCapture(path)
    frames = 0
    faces_total = 0
    max_people = 0
    peak_cpi = 0.0
    max_tau = 0.0
    fire_conf = 0
    smoke_conf = 0
    fall_alerts = 0
    zone_alerts = 0
    t0 = time.perf_counter()

    while frames < max_frames:
        ok, frm = cap.read()
        if not ok or frm is None:
            break
        # 1. Privacy blur
        r_res = redactor.redact(frm, enabled=True)
        faces_total += r_res.faces_blurred
        f_red = r_res.frame_red

        # 2. Optical flow
        fl = flow.compute(f_red, camera_id=label)
        max_tau = max(max_tau, fl.turbulence_tau_flow)

        # 3. YOLOv8n + ByteTrack
        det = tracker.track(f_red, compute_cues=False)
        max_people = max(max_people, len(det.people))

        # 4. CPI
        m, cpi_ev = cpi.update(label, len(det.people), roi_m2, fl)
        peak_cpi = max(peak_cpi, m.cpi_score)

        emitted = []
        if cpi_ev:
            emitted.append(cpi_ev)

        # 5. Fire/smoke
        if run_fire:
            fr = fire.detect(f_red, camera_id=label, cpi_score=m.cpi_score)
            if fr.fire_confirmed:
                fire_conf += 1
            if fr.smoke_confirmed:
                smoke_conf += 1
            emitted.extend(fr.alerts)

        # 6. Fall (only on fall clip to mirror real selective stride)
        if run_pose:
            _, fal = fall.detect(f_red, camera_id=label, cpi_score=m.cpi_score)
            fall_alerts += len(fal)
            emitted.extend(fal)

        # 7. Zones
        if zones:
            za = zmon.evaluate(label, zones, f_red.shape[:2], det.people, det.vehicles, det.bags, cpi_score=m.cpi_score)
            zone_alerts += len(za)
            emitted.extend(za)

        if emitted:
            for e in emitted:
                sidx.index(e)
        else:
            vlm.record_local_only_frame()

        frames += 1

    elapsed = max(1e-6, time.perf_counter() - t0)
    cap.release()
    vram_used, vram_total = get_vram_mb()
    return {
        "label": label,
        "clip": os.path.basename(path),
        "frames": frames,
        "e2e_fps": round(frames / elapsed, 2),
        "avg_latency_ms": round((elapsed / max(1, frames)) * 1000.0, 1),
        "vram_used_mb": vram_used,
        "vram_total_mb": vram_total,
        "faces_blurred": faces_total,
        "max_people_detected": max_people,
        "peak_cpi": peak_cpi,
        "max_turbulence_tau": max_tau,
        "fire_confirmed_frames": fire_conf,
        "smoke_confirmed_frames": smoke_conf,
        "fall_alerts": fall_alerts,
        "zone_alerts": zone_alerts,
    }


def main():
    os.environ.setdefault("FIRE_MODEL_PATH", "data/models/fire_smoke_yolov8n.pt")
    redactor = PIIRedactor()
    tracker = YOLOByteTracker()
    flow = OpticalFlowAnalyzer()
    cpi = CPIEngine()
    fire = FireSmokeDetector(model_path="data/models/fire_smoke_yolov8n.pt")
    fall = FallDetector()
    zmon = ZoneMonitor(block_dwell_sec=2.0)
    vlm = VLMRouter()
    sidx = SemanticTimelineSearch()

    print(f"Fire detector mode: {fire.mode}")
    zones = [ZonePolygon(zone_id="z1", name="Restricted Zone", zone_type=ZoneType.RESTRICTED, points=[(0.0, 0.0), (0.55, 0.0), (0.55, 1.0), (0.0, 1.0)])]

    results = [
        run_clip("crowd_people", "data/datasets/01_crowd_crush/intel_people_detection.mp4", 90, False, True, None, 20.0, redactor, tracker, flow, cpi, fire, fall, zmon, vlm, sidx),
        run_clip("fire_smoke", "data/datasets/02_fire_smoke/fire_smoke_demo.mp4", 90, False, True, None, 40.0, redactor, tracker, flow, cpi, fire, fall, zmon, vlm, sidx),
        run_clip("fall_ur", "data/datasets/03_fall_collapse/ur_fall_02_cam0.mp4", 90, True, False, None, 15.0, redactor, tracker, flow, cpi, fire, fall, zmon, vlm, sidx),
        run_clip("privacy_faces", "data/datasets/08_privacy_raw_test/intel_faces_walking_pause.mp4", 90, False, False, zones, 20.0, redactor, tracker, flow, cpi, fire, fall, zmon, vlm, sidx),
    ]

    # Verify offline search works over emitted alerts
    search_res = sidx.search(CommanderSearchRequest(query="fire smoke"))
    report = {
        "fire_detector_mode": fire.mode,
        "api_calls_made": vlm.calls_made,
        "api_calls_avoided": vlm.calls_avoided,
        "api_calls_saved_percent": vlm.api_saved_percent,
        "search_hits_for_fire_smoke": search_res.total_hits,
        "clips": results,
    }
    os.makedirs("data/reports", exist_ok=True)
    with open("data/reports/e2e_benchmark.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
