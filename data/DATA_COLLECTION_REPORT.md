# Data Collection & Verification Report

**Project:** Privacy-First Multi-Hazard Disaster and Crowd Crush Early-Warning System Using CCTV Footage  
**Collected At (UTC):** `2026-12-22T07:10:21Z`  
**Total Verified Local Files:** **68** (`17` videos, `29` images, `12` YOLO labels, `10` Prem QA/forensic assets)  
**Total Dataset Size:** **114.12 MB** (`data/datasets/` - **100% gitignored, NOT pushed to GitHub**)
**Total Verified Video Footage:** **955.6 seconds**

## 1. Verified Video Inventory (TarakeshwaranV - 75% Backend)

| Local Path (`data/datasets/...`) | Module / Label | Size | Resolution | FPS | Frames | Duration | SHA-256 (12) | Source |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `01_crowd_crush/intel_people_detection.mp4` | `crowd_surge` | 5.23 MB | 768x432 | 12.0 | 596 | 49.67 s | `18ffe8672d74` | [Intel IoT DevKit](https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/people-detection.mp4) |
| `01_crowd_crush/intel_store_aisle_detection.mp4` | `crowd_surge` | 8.79 MB | 720x404 | 59.94 | 3921 | 65.42 s | `3526fee39cac` | [Intel IoT DevKit](https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/store-aisle-detection.mp4) |
| `01_crowd_crush/intel_classroom_dense.mp4` | `crowd_crush` | 12.92 MB | 1920x1080 | 30.0 | 984 | 32.8 s | `a69bd5e39ff0` | [Intel IoT DevKit](https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/classroom.mp4) |
| `01_crowd_crush/intel_calm_control.mp4` | `normal` (neg) | 3.14 MB | 768x432 | 10.0 | 1394 | 139.4 s | `a5964aa25909` | [Intel IoT DevKit](https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/one-by-one-person-detection.mp4) |
| `02_fire_smoke/fire_smoke_demo.mp4` | `fire` | 19.96 MB | 1920x1080 | 30.0 | 515 | 17.17 s | `d0d594adfa97` | [Abonia1/YOLOv8-Fire-and-Smoke-Detection](https://raw.githubusercontent.com/Abonia1/YOLOv8-Fire-and-Smoke-Detection/main/demo.mp4) |
| `04_blocked_exit/intel_worker_zone_detection.mp4` | `restricted_entry` | 12.01 MB | 1920x1080 | 59.94 | 4548 | 75.88 s | `b8b58b8100a8` | [Intel IoT DevKit](https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/worker-zone-detection.mp4) |
| `04_blocked_exit/intel_person_bicycle_car.mp4` | `blocked_exit` | 5.75 MB | 768x432 | 12.0 | 647 | 53.92 s | `452b11b7e0ef` | [Intel IoT DevKit](https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/person-bicycle-car-detection.mp4) |
| `05_waterlogging/flood_hikuwai_stream.mp4` | `waterlogging` | 6.00 MB | 1280x720 | 10.0 | 123 | 12.3 s | `11b64079d628` | [duchieu260503/Flood-detection](https://raw.githubusercontent.com/duchieu260503/Flood-detection/main/media/Fixed%20Hikuwai.mp4) |
| `05_waterlogging/dry_road_negative_control.mp4` | `normal` (neg) | 2.68 MB | 768x432 | 12.5 | 377 | 30.16 s | `d31e0ebf194c` | [Intel IoT DevKit](https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/car-detection.mp4) |
| `06_unattended_bag/abandoned_video1.avi` | `unattended_item` | 4.24 MB | 640x480 | 29.97 | 2189 | 73.04 s | `a4b089eddc52` | [erwinyo/Abandoned-Object-Detection](https://raw.githubusercontent.com/erwinyo/Abandoned-Object-Detection/main/videos/video1.avi) |
| `06_unattended_bag/abandoned_video2.avi` | `unattended_item` | 5.54 MB | 720x480 | 29.97 | 2818 | 94.03 s | `f14a4e2ae4f0` | [erwinyo/Abandoned-Object-Detection](https://raw.githubusercontent.com/erwinyo/Abandoned-Object-Detection/main/videos/video2.avi) |
| `06_unattended_bag/abandoned_video3.avi` | `unattended_item` | 4.20 MB | 720x480 | 29.97 | 2608 | 87.02 s | `359b79b1a889` | [erwinyo/Abandoned-Object-Detection](https://raw.githubusercontent.com/erwinyo/Abandoned-Object-Detection/main/videos/video3.avi) |
| `06_unattended_bag/abandoned_video4.avi` | `unattended_item` | 1.84 MB | 720x480 | 29.97 | 1169 | 39.01 s | `5978c4f3dc36` | [erwinyo/Abandoned-Object-Detection](https://raw.githubusercontent.com/erwinyo/Abandoned-Object-Detection/main/videos/video4.avi) |
| `08_privacy_raw_test/intel_faces_walking.mp4` | `privacy_face_test` (neg) | 6.11 MB | 768x432 | 12.0 | 732 | 61.0 s | `91af68da819a` | [Intel IoT DevKit](https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/face-demographics-walking.mp4) |
| `08_privacy_raw_test/intel_faces_walking_pause.mp4` | `privacy_face_test` (neg) | 8.97 MB | 768x432 | 12.0 | 1091 | 90.92 s | `d88ab9aa0363` | [Intel IoT DevKit](https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/face-demographics-walking-and-pause.mp4) |
| `08_privacy_raw_test/intel_vehicles_plates.mp4` | `privacy_plate_test` (neg) | 2.68 MB | 768x432 | 12.5 | 377 | 30.16 s | `d31e0ebf194c` | [Intel IoT DevKit](https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/car-detection.mp4) |
| `03_fall_collapse/ur_fall_02_cam0.mp4` | `fall` | 1.49 MB | 640x480 | 30.0 | 110 | 3.67 s | `659eaaf4061e` | [UR Fall Detection Dataset (University of Rzeszów)](https://fenix.ur.edu.pl/~mkepski/ds/data/fall-02-cam0-rgb.zip) |

## 2. Image & Label Subsets Collected

| Folder | Count | Description | Source |
| :--- | :---: | :--- | :--- |
| `02_fire_smoke/fire8_images/` | 12 JPG | Real fire & smoke test frames | [Abonia1 / fire-8 (Roboflow)](https://github.com/Abonia1/YOLOv8-Fire-and-Smoke-Detection) |
| `02_fire_smoke/fire8_labels/` | 12 TXT | Matching YOLO bounding-box annotations | [Abonia1 / fire-8 (Roboflow)](https://github.com/Abonia1/YOLOv8-Fire-and-Smoke-Detection) |
| `03_fall_collapse/ambianic_fall_imgs/` | 8 JPG | Positive human fall static frames | [ambianic/fall-detection](https://github.com/ambianic/fall-detection) |
| `03_fall_collapse/ambianic_not_fall_imgs/` | 8 JPG | Negative ADL / sitting control frames | [ambianic/fall-detection](https://github.com/ambianic/fall-detection) |
| `05_waterlogging/flood_reference_frame.jpg` | 1 JPG | Floodwater detection reference frame | [duchieu260503/Flood-detection](https://github.com/duchieu260503/Flood-detection) |

## 3. Prem's QA, Forensics, Playbook & Benchmark Pack (`09_prem_qa_benchmarks/`)

| File | Purpose |
| :--- | :--- |
| `gt_labels.csv` | Ground-truth manifest auto-built from all verified video specs |
| `alert_fixtures.json` | 10 realistic `AlertEvent` fixtures covering ALL 10 `HazardType` values & 4 severities |
| `en_hi_ta_copy.json` | Natural English, Hindi & Tamil PA announcements & SMS dispatch texts |
| `sim_scenarios.json` | 4 repeatable stress-simulator presets (`normal`, `gradual_surge`, `blocked_exit_crush`, `fire_panic`) |
| `sample_blurred_*.jpg` (6 files) | Real redacted/blurred snapshots extracted from Modules 1 - 6 videos for SHA-256 chain & PDF tests |

## 4. Exact Source Attribution & Licenses

- **Intel IoT DevKit** - Intel IoT DevKit Sample Videos (OpenVINO test media) (e.g., https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/car-detection.mp4)
- **Abonia1/YOLOv8-Fire-and-Smoke-Detection** - GitHub public demo (e.g., https://raw.githubusercontent.com/Abonia1/YOLOv8-Fire-and-Smoke-Detection/main/demo.mp4)
- **duchieu260503/Flood-detection** - GitHub public sample (e.g., https://raw.githubusercontent.com/duchieu260503/Flood-detection/main/media/result.JPG)
- **erwinyo/Abandoned-Object-Detection** - GitHub public sample (erwinyo/Abandoned-Object-Detection) (e.g., https://raw.githubusercontent.com/erwinyo/Abandoned-Object-Detection/main/videos/video4.avi)
- **Abonia1/fire-8 (Roboflow)** - Public Roboflow fire-8 subset (e.g., https://raw.githubusercontent.com/Abonia1/YOLOv8-Fire-and-Smoke-Detection/main/datasets/fire-8/test/images/img_104_jpg.rf.0c7f5cd544d243395eb5f6979b5bb34b.jpg)
- **UR Fall Detection Dataset (University of Rzeszów)** - Academic research dataset (Kwolek & Kepski, 2014) (e.g., https://fenix.ur.edu.pl/~mkepski/ds/data/fall-02-cam0-rgb.zip)
- **ambianic/fall-detection** - Apache-2.0 / GitHub open sample (e.g., https://raw.githubusercontent.com/ambianic/fall-detection/main/fall_dataset/not-fall/1_Elderly-man-sitting-alone-at-home.jpg)

## 5. Remaining Manual Items (Cannot Be Auto-Downloaded)

1. **`07_multicam_spillover/` (Mod 4):** Record **2 short paired clips** using 2 phones side-by-side (group exits Cam A, enters Cam B 5 - 15 s later) - *OR* register on the PETS 2009 / EPFL academic portals.
2. **Optional `D-Fire` Training Subset (Resume Booster):** Download full D-Fire zip via [DFireDataset](https://github.com/gaia-solutions-on-demand/DFireDataset) or Roboflow/Kaggle if you want to fine-tune a custom `yolov8n` fire/smoke checkpoint (~25 min on RTX 2050).
3. **Prem's Private Webhook URL:** Create a local Discord test-server webhook (or Telegram test bot) and paste into local `.env` (never commit!).
4. **Optional Extra Hard Negatives:** Quick 10s phone clips of orange shirts / bending to tie shoes / holding a stationary backpack.

> **Git Safety Note:** Verified that `data/datasets/` is strictly ignored by `.gitignore`. Share heavy files with Prem & Harsha via Google Drive, OneDrive, or USB.

---

## 6. Fire & Early Smoke Training Dataset Ready (`ISFire-4` + CCTV Negatives)

- **Location (gitignored):** `data/datasets/02_fire_smoke/isfire4_yolo/`
- **Source:** [berkimren/isfire4-indoor-fire-smoke-yolo](https://huggingface.co/datasets/berkimren/isfire4-indoor-fire-smoke-yolo) (`ISFire4_EVREN_YOLO.zip`, 154.15 MB, zip deleted after extraction)
- **Original DOI & License:** `10.5281/zenodo.23597694` - **CC BY 4.0**
- **Classes (4):** `0: black_smoke`, `1: blue_fire`, `2: white_gray_smoke` *(early smoke!)*, `3: yellow_orange_fire`

| Split | Total Images | Positive Boxes | Empty Negatives | `black_smoke` | `blue_fire` | `white_gray_smoke` | `yellow_orange_fire` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`train`** | **3,493** | 4,798 | 403 *(1 orig + 402 CCTV)* | 550 | 1,487 | 947 | 1,814 |
| **`val`** | **1,364** | 1,734 | 102 *(CCTV)* | 257 | 414 | 535 | 528 |
| **`test`** | **648** | 975 | 0 | 179 | 270 | 265 | 261 |
| **Total** | **5,505** | **7,507** | **505** | **986** | **2,171** | **1,747** | **2,603** |

> **Data-Leakage Note:** `fire_smoke_demo.mp4` and the `test` split (648 images) are strictly unseen during training. Because `intel_calm_control.mp4` and `dry_road_negative_control.mp4` contributed 84 negative frames each to `train/val`, use a fresh unseen non-fire clip for final post-training false-alarm benchmarking.

### Real Heuristic Baseline Ablation (`scripts/eval_fire_smoke_ablation.py`, `k=4, N=6`)

| Clip | Expected | Runtime FPS | Raw Fire to Confirmed | Raw Smoke to Confirmed | Single-Frame Suppression |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `fire_smoke_demo.mp4` | Fire/Smoke (+) | **39.71 FPS** | 286 to **280** *(first at 0.1 s)* | 13 to **10** *(first at 9.03 s)* | 3.0% |
| `intel_calm_control.mp4` | Control (−) | **66.22 FPS** | 2 to **0** *(100% eliminated)* | 28 to **18** | **40.0%** |
| `dry_road_negative_control.mp4` | Control (−) | **66.48 FPS** | 0 to **0** | 92 to **82** | 10.9% |

*Key engineering takeaway:* The heuristic fire detector works cleanly, and `k`-of-`N` removes isolated fire false alarms - **but** heuristic gray-smoke detection still confuses moving cars/shadows (`82` hits), directly justifying fine-tuning **YOLOv8n** on `ISFire-4 + 505 negatives` using `scripts/train_fire_smoke.py` (RTX 2050) or `scripts/fire_smoke_colab.ipynb` (Colab T4)!
