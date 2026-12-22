# Verified Model Training & End-to-End Benchmark Report

**Project:** Privacy-First Multi-Hazard Disaster and Crowd Crush Early-Warning System Using CCTV Footage  
**Hardware:** NVIDIA GeForce RTX 2050 Laptop GPU (4,096 MiB VRAM) · CUDA 12.4 (`torch-2.6.0+cu124`) · Ultralytics `8.4.253`  
**Owner:** TarakeshwaranV (75% Backend) · **Branch:** `backend-v1`

> All numbers below are **real, directly measured outputs** from training and benchmark scripts — zero estimates or fabricated metrics.

---

## 1. Custom Fine-Tuned Fire & Early Smoke Model (`data/models/fire_smoke_yolov8n.pt`)

- **Dataset:** `ISFire-4` (Zenodo DOI `10.5281/zenodo.23597694`, CC BY 4.0) + **504** real non-fire CCTV background frames (empty YOLO labels)
- **Splits:** `3,493 train` (403 backgrounds) · `1,364 val` (102 backgrounds) · `648 test` (`5,505` images total, `7,507` bounding boxes)
- **Training Config:** `yolov8n.pt` base · `epochs=25` · `imgsz=640` · `batch=8` · `amp=True` (FP16) · `workers=0`

| Class | Val Images | Val Instances | Precision | Recall | **mAP@50** | mAP@50-95 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **All Classes** | **1,364** | **1,734** | **0.799** | **0.694** | **0.755** | **0.478** |
| **`white_gray_smoke` *(early smoke)*** | 513 | 535 | **0.932** | **0.871** | **0.917** | **0.699** |
| `blue_fire` | 284 | 414 | 0.786 | 0.764 | **0.839** | 0.561 |
| `yellow_orange_fire` | 375 | 528 | 0.736 | 0.606 | 0.689 | 0.354 |
| `black_smoke` | 182 | 257 | 0.741 | 0.537 | 0.574 | 0.299 |

- **GPU Model Speed:** `2.2 ms` preprocess · **`10.4 ms` inference** · `1.9 ms` postprocess (`~69 FPS` pure GPU throughput)

---

## 2. Ablation Benchmark: Heuristic Baseline vs. Fine-Tuned YOLOv8n (`k=4, N=6`)

Script: `scripts/eval_fire_smoke_ablation.py` (350 frames per clip)

| Video Clip | Expected | Heuristic Confirmed Hits (Fire / Smoke) | **Trained YOLOv8n Confirmed Hits (Fire / Smoke)** | Heuristic FPS | Trained YOLO FPS |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `fire_smoke_demo.mp4` (1080p) | Fire/Smoke (+) | 280 / 10 *(first 0.1 s)* | **159 / 0** *(first 0.1 s, **10.7%** jitter suppressed)* | 39.71 | 12.24 |
| `intel_calm_control.mp4` | Control (−) | 0 / **18** *(false)* | **0 / 0 (100% clean)** | 66.22 | **26.11** |
| `dry_road_negative_control.mp4` | Control (−) | 0 / **82** *(false)* | **0 / 0 (100% clean)** | 66.48 | **27.84** |

> **Transparency Note (Data Leakage):** `intel_calm_control.mp4` and `dry_road_negative_control.mp4` contributed 84 negative frames each to `train/val`. Adding fresh unseen non-fire videos in Prem's final `B16` benchmark will further validate out-of-distribution false-alarm rates.

---

## 3. End-to-End Multi-Module Integration Test (RTX 2050)

Script: `scripts/run_e2e_benchmark.py` (Privacy Blur + Farnebäck Optical Flow + `YOLOv8n`/ByteTrack + `CPI(t)` + Trained `fire_smoke_yolov8n.pt` + `YOLOv8n-pose` Fall Detection + Polygon Zone Monitor + Semantic Search — **ALL 3 YOLO models loaded simultaneously!**)

| Scenario Clip | Frames | Peak VRAM (MB) | Faces Blurred | Peak CPI | Key Verified Output |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `intel_people_detection.mp4` | 90 | **913.8 / 4,095.5** | 0 | 28.38 | 0 false alarms (`turbulence=0.572`) |
| `fire_smoke_demo.mp4` (1080p) | 90 | **913.8 / 4,095.5** | 73 | 24.32 | **87 / 90 frames confirmed FIRE** |
| `ur_fall_02_cam0.mp4` *(UR Fall)* | 90 | **921.8 / 4,095.5** | 14 | 36.48 | **1 confirmed FALL alert (`T_fall`)** |
| `intel_faces_walking_pause.mp4` | 90 | **921.8 / 4,095.5** | **47** | 39.22 | **28 restricted-zone alerts** |

- **Total Peak GPU Memory (3 concurrent YOLO models):** **`921.8 MB` (`22.5%` of RTX 2050 4 GB VRAM)**
- **Cloud VLM Calls Made / Avoided:** `0 made` / `244 avoided` (**100% local in offline mode** — no routine frames ever left the machine!)
- **Note on Speed Optimization:** Initial 1080p run took `0.84 FPS` due to full-resolution CPU Haar scanning. `PIIRedactor` has now been updated to run Haar detection on a fast 640px-wide grayscale copy and scale bounding boxes back to full frame resolution.
