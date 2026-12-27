"""
CPU Benchmark Runner — Exports benchmark_results.csv (Task B16)
Owner: Prem (Member B, 25% Backend)

Reads data/datasets/09_prem_qa_benchmarks/gt_labels.csv if available on disk.
When the external Drive/USB benchmark clips are not present locally, runs a
deterministic synthetic benchmark using CrowdSimulator across all presets so
the runner always executes cleanly on any CPU laptop.

Usage:
    py -3.11 tests/benchmark_runner.py
    py -3.11 tests/benchmark_runner.py --output data/benchmark_results.csv --frames 15
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path
from typing import Dict, List

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.core.schemas import SimulatorEventType
from backend.crowd_physics.cpi_engine import CPIEngine
from backend.crowd_physics.optical_flow import OpticalFlowAnalyzer
from backend.hazards.fire_smoke import FireSmokeDetector
from backend.privacy.pii_redactor import PIIRedactor
from backend.simulator.crowd_sim import CrowdSimulator

DEFAULT_GT_CSV = ROOT / "data" / "datasets" / "09_prem_qa_benchmarks" / "gt_labels.csv"
DEFAULT_OUT_CSV = ROOT / "data" / "benchmark_results.csv"


def _evaluate_frames(frames: List[np.ndarray], label: str, is_negative: bool) -> Dict[str, object]:
    redactor = PIIRedactor()
    flow = OpticalFlowAnalyzer()
    cpi = CPIEngine()
    fire = FireSmokeDetector(model_path="", persistence_k=4, persistence_n=6)

    t0 = time.perf_counter()
    detected_any = False
    peak_cpi = 0.0

    for i, frame in enumerate(frames):
        red = redactor.redact(frame, enabled=True, mask_plates=True)
        fstats = flow.compute(red.frame_red, camera_id=label)
        metrics, cpi_alert = cpi.update(
            camera_id=label,
            people_count=0,
            roi_area_m2=40.0,
            flow_stats=fstats,
            now_sec=float(i) * 0.2,
        )
        peak_cpi = max(peak_cpi, float(metrics.cpi_score))
        fire_res = fire.detect(red.frame_red, camera_id=label, cpi_score=metrics.cpi_score)
        if fire_res.alerts or cpi_alert:
            detected_any = True

    elapsed = max(1e-6, time.perf_counter() - t0)
    n = len(frames)
    fps = round(n / elapsed, 2)
    avg_ms = round((elapsed / max(1, n)) * 1000.0, 2)

    tp = int(detected_any and not is_negative)
    fp = int(detected_any and is_negative)
    fn = int((not detected_any) and (not is_negative))
    tn = int((not detected_any) and is_negative)

    return {
        "clip": label,
        "frames": n,
        "is_negative": is_negative,
        "detected": detected_any,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "peak_cpi": round(peak_cpi, 2),
        "fps": fps,
        "avg_latency_ms": avg_ms,
    }


def _load_video_frames(path: Path, max_frames: int) -> List[np.ndarray]:
    cap = cv2.VideoCapture(str(path))
    frames: List[np.ndarray] = []
    try:
        while len(frames) < max_frames:
            ok, frm = cap.read()
            if not ok or frm is None:
                break
            frames.append(frm)
    finally:
        cap.release()
    return frames


def run_benchmark(gt_csv: Path, out_csv: Path, max_frames: int = 12) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []

    if gt_csv.is_file():
        with gt_csv.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for item in reader:
                rel_or_abs = item.get("file") or item.get("path") or item.get("filename") or ""
                vid_path = Path(rel_or_abs) if Path(rel_or_abs).is_absolute() else gt_csv.parent / rel_or_abs
                if not vid_path.is_file():
                    continue
                frames = _load_video_frames(vid_path, max_frames=max_frames)
                if not frames:
                    continue
                is_neg = str(item.get("is_negative", "false")).strip().lower() in ("true", "1", "yes")
                label = item.get("label") or vid_path.name
                rows.append(_evaluate_frames(frames, label=f"{vid_path.name}:{label}", is_negative=is_neg))

    if not rows:
        sim = CrowdSimulator(seed=42)
        presets = [
            (SimulatorEventType.NORMAL, "sim_normal", True),
            (SimulatorEventType.SURGE, "sim_gradual_surge", False),
            (SimulatorEventType.BLOCK_EXIT, "sim_blocked_exit_crush", False),
            (SimulatorEventType.FIRE, "sim_fire_panic", False),
        ]
        for ev, name, is_neg in presets:
            sim.inject(name, ev, intensity=0.9)
            frames = [sim.render_frame(name) for _ in range(max_frames)]
            rows.append(_evaluate_frames(frames, label=name, is_negative=is_neg))

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["clip", "frames", "is_negative", "detected", "tp", "fp", "fn", "tn", "peak_cpi", "fps", "avg_latency_ms"]
    with out_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CPU backend benchmark and export CSV.")
    parser.add_argument("--gt-csv", type=Path, default=DEFAULT_GT_CSV)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT_CSV)
    parser.add_argument("--frames", type=int, default=12)
    args = parser.parse_args()

    results = run_benchmark(args.gt_csv, args.output, max_frames=args.frames)
    print(f"Wrote {len(results)} benchmark row(s) to {args.output}")
    for r in results:
        print(f"  {r['clip']:<28} FPS={r['fps']:>6.2f}  lat={r['avg_latency_ms']:>6.2f}ms  TP={r['tp']} FP={r['fp']} peakCPI={r['peak_cpi']}")


if __name__ == "__main__":
    main()
