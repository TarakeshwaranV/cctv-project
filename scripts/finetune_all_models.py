"""Unified Fine-Tuning Pipeline for ALL WatchAI CCTV Hazard Models.

Runs transfer-learning fine-tuning for any subset of models whose YOLO `data.yaml` exists:
  1. `weapons`      — Gun / Knife / Sword / Rifle / Grenade / Explosive (base: weapon_gun_knife_yolo11n.pt)
  2. `fire_smoke`   — Fire & Early Smoke + negative CCTV backgrounds (base: fire_smoke_yolov8n.pt)
  3. `waterlogging` — Standing water / flooded road segmentation or detection (base: yolo11n-seg.pt or yolo11n.pt)
  4. `crowd_person` — High-density CCTV person & lost-goods detector (base: yolo26n.pt)

Automatically evaluates real validation metrics (mAP@50, mAP@50-95, Precision, Recall),
exports ONNX @480 for fast CPU inference, and writes `data/reports/finetune_all_summary.json`.

Usage:
    python scripts/finetune_all_models.py --epochs 40 --batch 16 --export-onnx
    python scripts/finetune_all_models.py --only weapons fire_smoke --epochs 30
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Dict, List

DEFAULT_JOBS: Dict[str, Dict] = {
    "weapons": {
        "data": "data/datasets/weapons/data.yaml",
        "base": "data/models/weapon_gun_knife_yolo11n.pt",
        "out": "data/models/weapon_custom_best.pt",
        "lr0": 0.004,
        "task": "detect",
    },
    "fire_smoke": {
        "data": "data/datasets/fire_smoke/data.yaml",
        "base": "data/models/fire_smoke_yolov8n.pt",
        "out": "data/models/fire_smoke_custom_best.pt",
        "lr0": 0.004,
        "task": "detect",
    },
    "waterlogging": {
        "data": "data/datasets/waterlogging/data.yaml",
        "base": "yolo11n.pt",
        "out": "data/models/waterlogging_best.pt",
        "lr0": 0.008,
        "task": "detect",
    },
    "crowd_person": {
        "data": "data/datasets/crowd_person/data.yaml",
        "base": "data/models/yolo26n.pt",
        "out": "data/models/crowd_person_custom_best.pt",
        "lr0": 0.003,
        "task": "detect",
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune all WatchAI CCTV models")
    parser.add_argument("--only", nargs="*", choices=list(DEFAULT_JOBS.keys()), help="Subset of models to train")
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--export-onnx", action="store_true")
    parser.add_argument("--onnx-imgsz", type=int, default=480)
    parser.add_argument("--report-out", default="data/reports/finetune_all_summary.json")
    args = parser.parse_args()

    import torch
    from ultralytics import YOLO

    use_cuda = torch.cuda.is_available()
    device = 0 if use_cuda else "cpu"
    print(f"Hardware: {torch.cuda.get_device_name(0) if use_cuda else 'CPU (slow — prefer Colab T4 GPU)'}")

    selected: List[str] = args.only if args.only else list(DEFAULT_JOBS.keys())
    report: Dict[str, Dict] = {}

    for name in selected:
        cfg = DEFAULT_JOBS[name]
        data_yaml = Path(cfg["data"])
        if not data_yaml.is_file():
            print(f"[SKIP] {name}: dataset not found at {data_yaml}")
            report[name] = {"status": "skipped", "reason": f"Missing {data_yaml}"}
            continue

        print(f"\n=== Fine-tuning {name} (base={cfg['base']}, data={data_yaml}) ===")
        model = YOLO(cfg["base"])
        res = model.train(
            data=str(data_yaml),
            epochs=args.epochs,
            imgsz=args.imgsz,
            batch=args.batch,
            device=device,
            workers=args.workers,
            amp=use_cuda,
            lr0=cfg["lr0"],
            cos_lr=True,
            patience=12,
            project="runs/finetune_all",
            name=name,
            exist_ok=True,
        )
        best_pt = Path(str(res.save_dir)) / "weights" / "best.pt"
        out_pt = Path(cfg["out"])
        out_pt.parent.mkdir(parents=True, exist_ok=True)
        if best_pt.is_file():
            shutil.copy2(best_pt, out_pt)

        val_res = model.val(data=str(data_yaml), imgsz=args.imgsz, batch=args.batch, device=device)
        entry = {
            "status": "completed",
            "weights": str(out_pt),
            "classes": dict(model.names or {}),
            "mAP50": round(float(val_res.box.map50), 4),
            "mAP50_95": round(float(val_res.box.map), 4),
            "precision": round(float(val_res.box.mp), 4),
            "recall": round(float(val_res.box.mr), 4),
            "epochs": args.epochs,
        }
        if args.export_onnx and out_pt.is_file():
            onnx_path = YOLO(str(out_pt)).export(format="onnx", imgsz=args.onnx_imgsz, dynamic=False)
            entry["onnx_path"] = str(onnx_path)
        report[name] = entry

    out_report = Path(args.report_out)
    out_report.parent.mkdir(parents=True, exist_ok=True)
    out_report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\n=== SUMMARY ===")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
