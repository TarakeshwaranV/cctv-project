"""
Local RTX 2050 (4 GB VRAM) Fine-Tuning Script — YOLOv8n Fire & Early Smoke (D-Fire)
===================================================================================
Usage:
  1. Download D-Fire (or Roboflow YOLO-format fire+smoke dataset) into a local folder:
       data/datasets/02_fire_smoke/dfire/
         ├── data.yaml
         ├── train/images, train/labels
         ├── valid/images, valid/labels
         └── test/images,  test/labels   (optional)
  2. Install PyTorch CUDA + Ultralytics:
       pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
       pip install ultralytics
  3. Run training:
       py -3.11 scripts/train_fire_smoke.py --data data/datasets/02_fire_smoke/dfire/data.yaml --epochs 40 --batch 8
  4. Copy/point `.env`:
       FIRE_MODEL_PATH=data/models/fire_smoke_yolov8n.pt

Note: Outputs real mAP@50, mAP@50-95, Precision, and Recall to `data/reports/fire_smoke_train_summary.json`.
"""
import argparse
import json
import os
import shutil
import sys


def main():
    parser = argparse.ArgumentParser(description="Fine-tune YOLOv8n on D-Fire (RTX 2050 FP16)")
    parser.add_argument("--data", required=True, help="Path to YOLO data.yaml (e.g., D-Fire)")
    parser.add_argument("--base-model", default="yolov8n.pt", help="Pretrained checkpoint")
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8, help="8 is safe on RTX 2050 4 GB VRAM")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--out-weights", default="data/models/fire_smoke_yolov8n.pt")
    parser.add_argument("--report-out", default="data/reports/fire_smoke_train_summary.json")
    args = parser.parse_args()

    if not os.path.exists(args.data):
        sys.exit(f"ERROR: data.yaml not found at {args.data}")

    try:
        import torch
        from ultralytics import YOLO
    except ImportError as exc:
        sys.exit(
            f"ERROR: Missing dependency ({exc}). Install with:\n"
            "  pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121\n"
            "  pip install ultralytics"
        )

    use_cuda = torch.cuda.is_available()
    device = 0 if use_cuda else "cpu"
    print(f"CUDA available: {use_cuda} | Device: {torch.cuda.get_device_name(0) if use_cuda else 'CPU'}")
    if not use_cuda:
        print("WARNING: Training on CPU will be slow. Consider using scripts/fire_smoke_colab.ipynb on a free T4 GPU.")

    model = YOLO(args.base_model)
    results = model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        workers=args.workers,
        amp=use_cuda,          # FP16 mixed precision for RTX 2050
        patience=12,
        cos_lr=True,
        project="runs/fire_smoke",
        name="yolov8n_dfire",
        exist_ok=True,
    )

    best_pt = os.path.join(str(results.save_dir), "weights", "best.pt")
    if os.path.exists(best_pt):
        os.makedirs(os.path.dirname(args.out_weights), exist_ok=True)
        shutil.copy2(best_pt, args.out_weights)
        print(f"Saved best checkpoint -> {args.out_weights}")

    metrics = {}
    try:
        val_res = model.val(data=args.data, imgsz=args.imgsz, batch=args.batch, device=device)
        metrics = {
            "mAP50": round(float(val_res.box.map50), 4),
            "mAP50_95": round(float(val_res.box.map), 4),
            "precision": round(float(val_res.box.mp), 4),
            "recall": round(float(val_res.box.mr), 4),
            "epochs": args.epochs,
            "imgsz": args.imgsz,
            "batch": args.batch,
            "device": str(torch.cuda.get_device_name(0) if use_cuda else "CPU"),
            "weights_path": args.out_weights,
        }
    except Exception as exc:
        metrics = {"warning": f"Validation metric extraction failed: {exc}"}

    os.makedirs(os.path.dirname(args.report_out), exist_ok=True)
    with open(args.report_out, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    print("Training summary:", json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
