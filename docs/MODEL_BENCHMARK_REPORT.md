# Verified Model Training & End-to-End Benchmark Report

**Project:** Privacy-First Multi-Hazard Disaster and Crowd Crush Early-Warning System Using CCTV Footage  
**Hardware:** NVIDIA GeForce RTX 2050 Laptop GPU (4,096 MiB VRAM) - CUDA 12.4 (`torch-2.6.0+cu124`) - Ultralytics `8.4.253` - FastAPI `0.168.4`
**Owner:** TarakeshwaranV (75% Backend) - **Branch:** `backend-v1` - **Location:** `D:\AI_CCTV_Intelligence_System`

> All numbers below are **real, directly measured outputs** from training and benchmark scripts - zero estimates or fabricated metrics.

---

## 1. Custom Fine-Tuned Fire & Early Smoke Model (`data/models/fire_smoke_yolov8n.pt`)

- **Dataset:** `ISFire-4` (Zenodo DOI `10.5281/zenodo.23597694`, CC BY 4.0) + **504** real non-fire CCTV background frames (empty YOLO labels)
- **Splits:** `3,493 train` (403 backgrounds) - `1,364 val` (102 backgrounds) - `648 test` (`5,505` images total, `7,507` bounding boxes)
- **Training Config:** `yolov8n.pt` base - `epochs=25` - `imgsz=640` - `batch=8` - `amp=True` (FP16) - `workers=0`

| Class | Val Images | Val Instances | Precision | Recall | **mAP@50** | mAP@50-95 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **All Classes** | **1,364** | **1,734** | **0.799** | **0.694** | **0.755** | **0.478** |
| **`white_gray_smoke` *(early smoke)*** | 513 | 535 | **0.932** | **0.871** | **0.917** | **0.699** |
| `blue_fire` | 284 | 414 | 0.786 | 0.764 | **0.839** | 0.561 |
| `yellow_orange_fire` | 375 | 528 | 0.736 | 0.606 | 0.689 | 0.354 |
| `black_smoke` | 182 | 257 | 0.741 | 0.537 | 0.574 | 0.299 |

- **Pure GPU Model Speed:** `2.2 ms` preprocess - **`10.4 ms` inference** - `1.9 ms` postprocess (`~69 FPS` throughput)

---

## 2. Ablation Benchmark: Heuristic Baseline vs. Fine-Tuned YOLOv8n (`k=4, N=6`)

Script: `scripts/eval_fire_smoke_ablation.py` (350 frames per clip)

| Video Clip | Expected | Heuristic Confirmed Hits (Fire / Smoke) | **Trained YOLOv8n Confirmed Hits (Fire / Smoke)** | Heuristic FPS | Trained YOLO FPS |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `fire_smoke_demo.mp4` (1080p) | Fire/Smoke (+) | 280 / 10 *(first 0.1 s)* | **159 / 0** *(first 0.1 s, **10.7%** jitter cut)* | 39.71 | 12.24 |
| `intel_calm_control.mp4` | Control (−) | 0 / **18** *(false)* | **0 / 0 (100% clean)** | 66.22 | **26.11** |
| `dry_road_negative_control.mp4` | Control (−) | 0 / **82** *(false)* | **0 / 0 (100% clean)** | 66.48 | **27.84** |

> **Transparency Note (Data Leakage):** `intel_calm_control.mp4` and `dry_road_negative_control.mp4` contributed 84 negative frames each to `train/val`. Adding fresh unseen non-fire videos in Prem's final `B16` benchmark will further validate out-of-distribution false-alarm rates.

---

## 3. End-to-End Multi-Module Benchmark (Before vs. After 640px Haar Speedup)

Script: `scripts/run_e2e_benchmark.py` (Privacy Blur + Farnebäck Optical Flow + `YOLOv8n`/ByteTrack + `CPI(t)` + Trained `fire_smoke_yolov8n.pt` + `YOLOv8n-pose` Fall Detection + Polygon Zone Monitor + Semantic Search - **all 3 YOLO models loaded simultaneously!**)

| Scenario Clip | Frames | E2E FPS (Before to **After**) | Latency (ms) | Peak VRAM (MB) | Faces Blurred | Peak CPI | Verified Output |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `intel_people_detection.mp4` | 90 | 3.62 to **5.95 FPS** | 168.1 | **917.8 / 4,095.5** | 0 | 43.30 | 0 false fire/fall/zone alarms |
| `fire_smoke_demo.mp4` (1080p) | 90 | 0.84 to **6.40 FPS** (**7.6x!**) | 156.2 | **917.8 / 4,095.5** | 11 | 35.03 | **87 / 90 frames confirmed FIRE** |
| `ur_fall_02_cam0.mp4` *(UR Fall)* | 90 | 1.68 to **4.55 FPS** (**2.7x!**) | 219.8 | **949.8 / 4,095.5** | 14 | 39.63 | **1 confirmed FALL alert (`T_fall`)** |
| `intel_faces_walking_pause.mp4` | 90 | 3.48 to **7.93 FPS** (**2.3x!**) | 126.1 | **949.8 / 4,095.5** | **45** | 43.13 | **28 restricted-zone alerts** |

- **Peak GPU Memory (3 concurrent YOLO models):** **`949.8 MB` (`23.2%` of RTX 2050 4 GB VRAM)**
- **Semantic Timeline Search (`"fire smoke"`):** **`10 / 10` hits** *(fixed sklearn `"fire"` stopword bug)*
- **Cloud VLM Calls Made / Avoided:** `0 made` / `244 avoided` (**100.0% local in offline mode**)

---

## 4. Privacy Anonymization Impact Ablation (Raw vs. Redacted Analytics)

Script: `scripts/eval_privacy_impact.py` (60 frames per clip)

| Clip | Faces Blurred | Raw Person Detections | Blurred Person Detections | **Person Retention** | Raw to Blurred Fire/Smoke Hits |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `intel_faces_walking_pause.mp4` | **13** | 17 | **17** | **100.0%** | 0 to 0 |
| `intel_people_detection.mp4` | 0 | 40 | **40** | **100.0%** | 0 to 0 |
| `fire_smoke_demo.mp4` | **8** | 18 | **18** | **100.0%** | **60 to 60 (100.0%)** |

*Result:* On-device irreversible face/plate blurring preserves **100.0%** of downstream person and fire/smoke detections across all tested sequences.

---

## 5. 2-Camera Concurrent Stress Test (`scripts/eval_multicam_vram.py`)

Simultaneously runs **Stream 1** (`intel_people_detection.mp4`) and **Stream 2** (`fire_smoke_demo.mp4`, 1080p) through full privacy blur, optical flow, `YOLOv8n`/ByteTrack, `CPI(t)`, and trained `fire_smoke_yolov8n.pt` (60 frames per stream = 120 frames, without adaptive skipping).

| Metric | Measured Value |
| :--- | :---: |
| **Aggregate Throughput** | **`8.11 FPS`** (`4.06 FPS` / stream, every frame processed) |
| **Total Elapsed Time** | `14.79 s` for `120` frames |
| **Peak VRAM Usage** | **`917.8 MB / 4,095.5 MB` (`22.4%` utilization)** |
| **Cam-1 False Fire Frames** | **`0`** |
| **Cam-2 Confirmed Fire Frames** | **`57 / 60`** |
| **Device** | `cuda:0` *(with auto `cuda to cpu` fallback via `Settings.resolved_device`)* |

---

## 6. Automated Test Suite Status (`12 / 12` PASS)
- `tests/test_core_modules.py`: **8 / 8 PASS** (CameraManager, PIIRedactor, OpticalFlow, CPI, Fall angle, ZoneMonitor, UnattendedBag, Spillover, VLMRouter offline, SemanticSearch)
- `tests/test_fire_smoke.py`: **3 / 3 PASS** (`k`-of-`N` spike suppression, confirmation, blank-frame safety)
- `tests/test_api_contract.py`: **1 / 1 PASS** (Full FastAPI TestClient check: `/health`, register, list, zones, privacy toggle, flood toggle, search, playbook, telemetry, WebSocket `/ws/events`, delete)
- Auto `cuda to cpu` fallback check: **PASS** (`Settings(device="cpu", use_fp16=True)` to `cpu`, `fp16=False`)
