"""Fine-tune YOLO11n / YOLOv8n Weapon & Threat Detector (Gun, Knife, Sword, Rifle, Grenade, Explosive).

Usage (RTX GPU or Google Colab T4/L4):
    python scripts/train_weapons.py \
        --data data/datasets/weapons/data.yaml \
        --base-model data/models/weapon_gun_knife_yolo11n.pt \
        --epochs 40 \
        --imgsz 640 \
        --batch 16 \
        --export-onnx

Output:
  - Saves best checkpoint to `data/models/weapon_custom_best.pt`
  - Optionally exports `data/models/weapon_custom_best.onnx` @480 for fast CPU inference
  - Saves real validation metrics to `data/reports/weapon_train_summary.json`
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune YOLO weapon/threat detector")
    parser.add_argument("--data", required=True, help="Path to YOLO-format data.yaml (gun, knife, sword, rifle, etc.)")
    parser.add_argument(
        "--base-model",
        default="data/models/weapon_gun_knife_yolo11n.pt",
        help="Starting checkpoint for transfer learning (or yolo11n.pt / yolov8n.pt)",
    )
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--lr0", type=float, default=0.005, help="Lower LR preserves pretrained features")
    parser.add_argument("--freeze", type=int, default=0, help="Optionally freeze backbone layers (e.g. 10) for tiny datasets")
    parser.add_argument("--out-weights", default="data/models/weapon_custom_best.pt")
    parser.add_argument("--report-out", default="data/reports/weapon_train_summary.json")
    parser.add_argument("--export-onnx", action="store_true", help="Also export ONNX @480 for fast CPU deployment")
    parser.add_argument("--onnx-imgsz", type=int, default=480)
    args = parser.parse_args()

    if not os.path.exists(args.data):
        sys.exit(f"ERROR: Dataset YAML not found: {args.data}")

    import torch
    from ultralytics import YOLO

    use_cuda = torch.cuda.is_available()
    device = 0 if use_cuda else "cpu"
    print(f"Device: {torch.cuda.get_device_name(0) if use_cuda else 'CPU'} | Base: {args.base_model}")
    if not use_cuda:
        print("WARNING: No CUDA GPU detected. Fine-tuning on CPU will be slow; use scripts/colab_finetune_all.ipynb on a free T4 GPU.")

    model = YOLO(args.base_model)
    results = model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        workers=args.workers,
        amp=use_cuda,
        lr0=args.lr0,
        cos_lr=True,
        patience=12,
        freeze=args.freeze,
        mosaic=1.0,
        mixup=0.1,
        degrees=12.0,
        scale=0.5,
        fliplr=0.5,
        project="runs/weapons",
        name="custom_weapon_yolo",
        exist_ok=True,
    )

    best_pt = Path(str(results.save_dir)) / "weights" / "best.pt"
    out_pt = Path(args.out_weights)
    out_pt.parent.mkdir(parents=True, exist_ok=True)
    if best_pt.is_file():
        shutil.copy2(best_pt, out_pt)
        print(f"Saved fine-tuned weights -> {out_pt}")

    val_res = model.val(data=args.data, imgsz=args.imgsz, batch=args.batch, device=device)
    summary = {
        "model": str(out_pt),
        "base_model": args.base_model,
        "classes": dict(model.names or {}),
        "mAP50": round(float(val_res.box.map50), 4),
        "mAP50_95": round(float(val_res.box.map), 4),
        "precision": round(float(val_res.box.mp), 4),
        "recall": round(float(val_res.box.mr), 4),
        "epochs": args.epochs,
        "imgsz": args.imgsz,
        "device": torch.cuda.get_device_name(0) if use_cuda else "CPU",
    }

    if args.export_onnx and out_pt.is_file():
        onnx_path = YOLO(str(out_pt)).export(format="onnx", imgsz=args.onnx_imgsz, dynamic=False)
        summary["onnx_path"] = str(onnx_path)
        print(f"Exported ONNX -> {onnx_path}")

    report_path = Path(args.report_out)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
