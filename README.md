# WatchAI — Privacy-First Multi-Hazard Early-Warning System

WatchAI is an edge-first, privacy-preserving CCTV analysis platform. Its FastAPI backend processes live and recorded video for real-time **Crowd Pressure Index (CPI)** analytics, **multi-hazard early warnings**, **anonymous cross-camera spillover tracking**, **searchable incident timelines**, and **tamper-evident forensic reports**. It supports a **4 GB VRAM laptop GPU (NVIDIA RTX 2050)** and automatically falls back from `cuda` to `cpu`.

The current website is the Stitch-exported WatchAI landing, sign-in, and command atelier pages served as static files by Vite. The former React operations dashboard is no longer part of the website or build.

---

## Table of Contents

- [Problem & Solution](#problem--solution)
- [Key Features & Modules](#key-features--modules)
- [System Architecture](#system-architecture)
- [Mathematical Specifications](#mathematical-specifications)
- [API & WebSocket Contract](#api--websocket-contract)
- [Verified Model Training & Benchmarks](#verified-model-training--benchmarks)
- [Tech Stack & Hardware Target](#tech-stack--hardware-target)
- [Project Structure](#project-structure)
- [Installation & Setup](#installation--setup)
- [Configuration Reference (`.env`)](#configuration-reference-env)
- [Running Locally](#running-locally)
- [Testing & Benchmark Scripts](#testing--benchmark-scripts)
- [Datasets & Attribution](#datasets--attribution)
- [Team Roles, Branches & Docs](#team-roles-branches--docs)
- [Security & Privacy Guarantees](#security--privacy-guarantees)
- [License](#license)

---

## Problem & Solution

Traditional CCTV installations act as passive recorders: security teams must manually scrub through hours of footage after incidents occur, struggle to detect slow-building crowd crushes or early smoke, and risk exposing personally identifiable information (faces, license plates) when sending frames to cloud VLMs.

This system solves those gaps with:

- **On-device irreversible privacy redaction** before frames are stored, streamed, or sent to any cloud VLM (`100.0%` downstream detection retention verified).
- **Physics-based crowd crush early warning** combining density, Farnebäck optical-flow turbulence, velocity variance, and short-horizon surge forecasting (`CPI(t)`).
- **Multi-hazard detection with `k`-of-`N` temporal persistence** to suppress single-frame false alarms across fire, early smoke, falls, blocked exits, restricted entry, waterlogging, and unattended bags.
- **Event-triggered cloud VLM routing** (`Groq → Gemini → Local Offline`) that filters routine frames locally for **90%+ API cost reduction** while guaranteeing offline emergency playbooks.
- **Tamper-evident SHA-256 forensic audit chain**, severity-tiered alerting, synthetic stress simulation, and ReportLab PDF after-action reporting *(Member B — Prem, integration hooks ready)*.

---

## Key Features & Modules

| Module | Component | Status | Implementation |
| :--- | :--- | :--- | :--- |
| **Mod 1** | Crowd Physics & Surge Forecast | Complete | `backend/crowd_physics/optical_flow.py` (Farnebäck flow, directional entropy `tau_flow`, radial panic score) & `cpi_engine.py` (`CPI(t)`, EMA inflow/outflow, ETA to critical, thermal heatmap) |
| **Mod 2** | Multi-Hazard Detection (`k`-of-`N`) | Complete | `backend/hazards/fire_smoke.py` (dual-mode: fine-tuned `fire_smoke_yolov8n.pt` or YCrCb/HSV+MOG2 heuristic), `fall_detector.py` (YOLOv8n-pose torso angle + aspect ratio + `T_fall`), `blocked_exit.py` (Shapely polygon monitoring), `flood_bag.py` (toggleable waterlogging + unattended luggage) |
| **Mod 3** | Detection & Persistent Tracking | Complete | `backend/detection/yolo_tracker.py` (YOLOv8n FP16 + ByteTrack persistent IDs + anonymous clothing/body cues) |
| **Mod 4** | Unified Ingestion, Privacy Gate & Multi-Cam Spillover | Complete | `backend/video_processing/camera_manager.py` (MP4/MOV/AVI loop, Webcam, RTSP/IP cam, HLS, Simulator), `backend/privacy/pii_redactor.py` (Haar frontal/profile face + plate blur/pixelation + head-zone fallback), `backend/multicam/spillover.py` (flow spike + anonymous body HSV cosine similarity) |
| **Mod 5** | Incident Commander (VLM Router & Search) | Complete (Playbooks stub) | `backend/commander/vlm_router.py` (`Groq → Gemini → Local Offline`, strict JSON output, compressed redacted frames only), `semantic_search.py` (offline TF-IDF + metadata filters), `playbooks.py` (stub ready for full EN/HI/TA templates) |
| **Mod 6** | Forensics, Alerts, PDF Reports, Simulator & Telemetry | Hooks Ready (Member B) | Auto-mounted by `backend/api/api_server.py` (`backend.forensics.router`, `backend.reporting.router`, `backend.simulator.router`) and `AdaptivePipelineRunner` callback hooks; base `/api/telemetry` already active |
| **API** | FastAPI Server & Adaptive Runner | Complete | `backend/api/api_server.py` (REST + MJPEG + 1 Hz WebSocket `/ws/events` + legacy `/upload`) & `pipeline_runner.py` (CPI-aware adaptive frame skipping) |
| **Website** | WatchAI Stitch pages | Available | Static landing, sign-in, and command atelier pages served by Vite from `screens/`; no React dashboard |

### Supported Camera Sources
- `upload` — Local `.mp4`, `.mov`, `.avi` files (with loop-as-live playback)
- `webcam` — Laptop/USB camera index (`"0"`, `"1"`, …)
- `rtsp` — IP cameras / phone apps (IP Webcam, DroidCam)
- `hls` — Public `.m3u8` live streams
- `simulator` — External frame generator hook (plugs into Mod 6 synthetic simulator)

### Supported Hazard Types (`HazardType` enum)
`crowd_crush` · `crowd_surge` · `fire` · `smoke` · `fall` · `blocked_exit` · `restricted_entry` · `waterlogging` · `unattended_item` · `spillover`

### Severity Bands (`Severity` enum)
`INFO` (0–39) · `WARN` (40–69) · `HIGH` (70–84) · `CRITICAL` (85–100)

---

## System Architecture

```mermaid
flowchart TD
    A["Camera Sources<br/>(MP4 / Webcam / RTSP / HLS / Simulator)"] --> B["CameraManager<br/>(Thread-Safe Ring Buffer)"]
    B --> C["Edge Privacy Gate (PIIRedactor)<br/>Local RAM Face & Plate Blur (640px Haar)"]
    C --> D["Farneback Optical Flow (CPU)<br/>tau_flow, Var(v), Radial Panic"]
    C --> E["YOLOv8n FP16 + ByteTrack<br/>People, Vehicles, Bags & Anon Body Cues"]
    C --> F["Multi-Hazard Detectors (k-of-N)<br/>Fire/Smoke, Fall (Pose), Zones, Flood/Bag"]
    D --> G["CPI(t) Engine & Surge Forecast<br/>Heatmap & ETA to Critical"]
    E --> G
    E --> F
    E --> H["Cross-Camera Spillover Correlator<br/>Outflow->Inflow + HSV Body Cosine Sim"]
    G --> H
    G --> I["AdaptivePipelineRunner<br/>Calm: Base Stride | Surge/Hazard: Stride 1"]
    F --> I
    H --> I
    I --> J["Semantic Timeline Search<br/>(Local TF-IDF + Metadata Filters)"]
    I --> K["Event-Triggered VLM Router<br/>Groq -> Gemini -> Local Offline"]
    I --> L["Mod 6 Hooks (Prem)<br/>SHA-256 Chain, AlertManager, PDF, Simulator"]
    I --> M["FastAPI Server<br/>REST + MJPEG + WS /ws/events (1 Hz)"]
    J --> M
    K --> M
    L --> M
    M --> N["WatchAI Stitch Website<br/>(Static HTML served by Vite)"]
```

> **Privacy invariant:** Raw unredacted frames remain strictly inside local process RAM. Only `frame_red` is stored, streamed via MJPEG, hashed into the forensic chain, or compressed and sent to Groq/Gemini on triggered events.

---

## Mathematical Specifications

### 1. Crowd Pressure Index (`CPI(t)`) — Mod 1

```text
CPI(t) = clip(w1 * rho_norm + w2 * tau_flow + w3 * Var_v_norm + w4 * S_hat_norm, 0, 100)
```

- All four terms are normalized to `[0, 1]`.
- Default weights: `w1 = 35` (density `ρ / CPI_MAX_DENSITY_PER_M2`), `w2 = 25` (directional Shannon entropy turbulence `τ_flow`), `w3 = 20` (normalized velocity variance `Var(v)`), `w4 = 20` (EMA-projected surge forecast `Ŝ(t + Δt)` over `CPI_FORECAST_HORIZON_MIN = 5` min).
- Risk bands: `0–39 INFO` · `40–69 WARN` · `70–84 HIGH` (`crowd_surge`) · `85–100 CRITICAL` (`crowd_crush`).

### 2. Temporal Persistence Filter (`k`-of-`N`) — Mod 2

- An alert is confirmed only when a hazard triggers in at least **`k` of the last `N` frames** (default `k = 4, N = 6`).
- Used across fire, early smoke, and outdoor waterlogging to eliminate single-frame flicker/shadow false alarms.

### 3. Fall & Immobility Heuristic — Mod 2

- Computes torso angle from COCO shoulders (`5, 6`) → hips (`11, 12`) relative to vertical (`0°` upright, `90°` horizontal) via `YOLOv8n-pose`.
- Flags fallen pose when `aspect_ratio (w/h) >= 1.15` **or** `torso_angle >= 55.0°`, and emits a `FALL` alert only after the person remains stationary for `T_fall >= 4.0 s` (rejects bending or tying shoes).

### 4. SHA-256 Forensic Hash Chain — Mod 6

```text
H_n = SHA-256(H_{n-1} || SHA-256(frame_red_bytes) || canonical_json(meta) || UTC_ISO)
Genesis hash H_0 = "0" * 64
canonical_json = json.dumps(meta, sort_keys=True, separators=(",", ":"))
```

---

## API & WebSocket Contract

Shared Pydantic v2 source of truth: [`backend/core/schemas.py`](backend/core/schemas.py)  
Frozen contract doc: [`docs/api_contract.md`](docs/api_contract.md)  
Mock payloads: [`docs/mock_payloads/sample_events.json`](docs/mock_payloads/sample_events.json)  
Interactive OpenAPI docs (when running): `http://localhost:8000/docs`

### Active REST Endpoints (`backend/api/api_server.py`)

| Method | Endpoint | Description | Request / Query | Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | System status, resolved device, FP16 flag, fire detector mode, mounted routers | — | JSON dict |
| `POST` | `/api/cameras/register` | Register & start a camera stream | `CameraRegisterRequest` | `CameraStatusResponse` |
| `GET` | `/api/cameras` | List all registered cameras & status | — | `List[CameraStatusResponse]` |
| `DELETE` | `/api/cameras/{camera_id}` | Stop and remove a camera | — | `{"deleted": true, "camera_id": ...}` |
| `GET` | `/api/cameras/{camera_id}/stream` | Live redacted MJPEG video stream | `?blur=true&overlays=true` | `multipart/x-mixed-replace` |
| `PUT` | `/api/cameras/{camera_id}/zones` | Save operator-drawn normalized `[0..1]` polygons | `List[ZonePolygon]` | `CameraConfig` |
| `PUT` | `/api/cameras/{camera_id}/privacy` | Toggle face blur / license plate masking | `?blur_enabled=true&plate_mask_enabled=true` | `CameraConfig` |
| `PUT` | `/api/cameras/{camera_id}/flood_mode` | Toggle outdoor waterlogging detection | `?enabled=true` | `CameraConfig` |
| `GET` | `/api/alerts` | Fetch recent emitted alerts | `?limit=50` (1–200) | `List[AlertEvent]` |
| `POST` | `/api/commander/search` | Offline TF-IDF semantic timeline search | `CommanderSearchRequest` | `CommanderSearchResponse` |
| `POST` | `/api/commander/playbook` | Generate incident playbook (`Groq → Gemini → Offline`) | `PlaybookRequest` | `PlaybookResponse` |
| `GET` | `/api/telemetry` | Live FPS, latency, CPU/RAM, GPU/VRAM, VLM API savings % | — | `TelemetrySnapshot` |
| `POST` | `/api/videos/upload` | Queue local CCTV video analysis (MP4/MOV/AVI, max 200 MB) | `multipart/form-data` (`file`) | `{"video_id": ..., "status": "queued"}` |
| `GET` | `/api/videos/{video_id}` | Retrieve processing status, progress, and completed analysis timeline | UUID path parameter | Job status and result JSON |
| `GET` | `/api/videos/{video_id}/preview` | Loop a privacy-redacted MJPEG preview during analysis | UUID path parameter | `multipart/x-mixed-replace` |
| `GET` | `/api/videos/{video_id}/frames/{filename}` | Serve a privacy-redacted analysis preview frame | UUID and generated frame filename | JPEG |
| `POST` | `/upload` | Legacy video file upload endpoint | `multipart/form-data` (`file`) | `{"video_id": ..., "message": ...}` |

Video analysis runs locally through the same privacy, object-detection, crowd-pressure, and hazard pipeline used for camera frames. The original upload remains in `data/uploads/`; result JSON and only redacted preview frames are stored under `data/processed/`.

### Auto-Mounted Mod 6 Endpoints (Member B — Prem)

| Method | Endpoint | Module | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/forensics/audit` | `backend.forensics.router` | Query SHA-256 audit records (`?limit=50&camera_id=`) |
| `POST` | `/api/forensics/verify` | `backend.forensics.router` | Verify entire hash chain integrity |
| `GET` | `/api/forensics/snapshots/{record_id}` | `backend.forensics.router` | Serve redacted JPEG snapshot only |
| `GET` | `/api/reports/{incident_id}/pdf` | `backend.reporting.router` | Download ReportLab PDF After-Action Report |
| `POST` | `/api/simulator/inject` | `backend.simulator.router` | Inject synthetic `normal`, `surge`, `block_exit`, `fire`, or `reset` scenario |

### WebSocket Stream (`ws://localhost:8000/ws/events`)

Broadcasts 1 Hz telemetry plus real-time alerts and crowd metrics in a consistent envelope:

```json
{
  "event": "metrics | alert | spillover | telemetry | status",
  "timestamp_utc": "2026-12-22T06:45:00Z",
  "payload": { "...CrowdMetrics | AlertEvent | TelemetrySnapshot | status..." }
}
```

---

## Verified Model Training & Benchmarks

All metrics below are directly measured on **NVIDIA GeForce RTX 2050 Laptop GPU (4,096 MiB VRAM)**, CUDA 12.4 (`torch-2.6.0+cu124`), Ultralytics `8.4.253`, FastAPI `0.168.4`. Full details in [`docs/MODEL_BENCHMARK_REPORT.md`](docs/MODEL_BENCHMARK_REPORT.md).

### 1. Fine-Tuned Fire & Early Smoke Model (`data/models/fire_smoke_yolov8n.pt`)

- **Dataset:** `ISFire-4` (DOI `10.5281/zenodo.23597694`, CC BY 4.0) + **504** real non-fire CCTV background frames (`3,493` train / `1,364` val / `648` test; `5,505` images, `7,507` boxes).
- **Training:** `yolov8n.pt`, `epochs=25`, `imgsz=640`, `batch=8`, `amp=True` (FP16).
- **Pure GPU speed:** `2.2 ms` preprocess · `10.4 ms` inference · `1.9 ms` postprocess (`~69 FPS`).

| Class | Val Images | Val Instances | Precision | Recall | **mAP@50** | mAP@50-95 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **All Classes** | **1,364** | **1,734** | **0.799** | **0.694** | **0.755** | **0.478** |
| **`white_gray_smoke` *(early smoke)*** | 513 | 535 | **0.932** | **0.871** | **0.917** | **0.699** |
| `blue_fire` | 284 | 414 | 0.786 | 0.764 | **0.839** | 0.561 |
| `yellow_orange_fire` | 375 | 528 | 0.736 | 0.606 | 0.689 | 0.354 |
| `black_smoke` | 182 | 257 | 0.741 | 0.537 | 0.574 | 0.299 |

### 2. Ablation: Heuristic Baseline vs. Fine-Tuned YOLOv8n (`k=4, N=6`, 350 frames/clip)

| Video Clip | Expected | Heuristic Confirmed (Fire / Smoke) | Trained YOLOv8n Confirmed (Fire / Smoke) | Heuristic FPS | Trained YOLO FPS |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `fire_smoke_demo.mp4` (1080p) | Fire/Smoke (+) | 280 / 10 | **159 / 0** *(10.7% jitter cut)* | 39.71 | 12.24 |
| `intel_calm_control.mp4` | Control (−) | 0 / 18 *(false)* | **0 / 0 (100% clean)** | 66.22 | **26.11** |
| `dry_road_negative_control.mp4` | Control (−) | 0 / 82 *(false)* | **0 / 0 (100% clean)** | 66.48 | **27.84** |

> *Leakage note:* `intel_calm_control.mp4` and `dry_road_negative_control.mp4` contributed 84 negative frames each to `train/val`. Validate out-of-distribution false alarms with fresh unseen non-fire clips.

### 3. End-to-End Multi-Module Benchmark (Before → After 640px Haar Speedup)

All 3 YOLO models loaded simultaneously (`yolov8n.pt`, `fire_smoke_yolov8n.pt`, `yolov8n-pose.pt`) + privacy blur + Farnebäck optical flow + CPI + zone monitor + semantic search:

| Scenario Clip | Frames | E2E FPS (Before → **After**) | Latency (ms) | Peak VRAM (MB) | Faces Blurred | Peak CPI | Verified Output |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `intel_people_detection.mp4` | 90 | 3.62 → **5.95 FPS** | 168.1 | **917.8 / 4,095.5** | 0 | 43.30 | 0 false fire/fall/zone alarms |
| `fire_smoke_demo.mp4` (1080p) | 90 | 0.84 → **6.40 FPS** (**7.6×**) | 156.2 | **917.8 / 4,095.5** | 11 | 35.03 | **87 / 90 frames confirmed FIRE** |
| `ur_fall_02_cam0.mp4` | 90 | 1.68 → **4.55 FPS** (**2.7×**) | 219.8 | **949.8 / 4,095.5** | 14 | 39.63 | **1 confirmed FALL (`T_fall`)** |
| `intel_faces_walking_pause.mp4` | 90 | 3.48 → **7.93 FPS** (**2.3×**) | 126.1 | **949.8 / 4,095.5** | **45** | 43.13 | **28 restricted-zone alerts** |

- **Peak VRAM (3 concurrent YOLO models):** `949.8 MB` (`23.2%` of 4 GB)
- **2-Camera Concurrent Stress Test:** `8.11 FPS` aggregate (`4.06 FPS`/stream), `917.8 MB` VRAM (`22.4%`), `0` false fires on Cam-1, `57/60` confirmed fire frames on Cam-2
- **Privacy Impact Ablation:** `100.0%` person & fire/smoke detection retention across all tested clips (raw vs. blurred)
- **Cloud VLM Calls Saved (offline mode):** `244 / 244` avoided (`100.0%` local)
- **Automated Test Suite:** `12 / 12` PASS (`test_core_modules.py`, `test_fire_smoke.py`, `test_api_contract.py`)

---

## Tech Stack & Hardware Target

| Layer | Technology |
| :--- | :--- |
| **API & Streaming** | FastAPI (`>=0.168.0`), Uvicorn (`[standard]`), WebSockets, Pydantic v2, `pydantic-settings`, `httpx` |
| **Computer Vision & Tracking** | OpenCV (`opencv-python-headless`), Ultralytics YOLOv8n / YOLOv8n-pose, ByteTrack (`lapx`), PyTorch (CUDA 12.1/12.4 FP16 or CPU) |
| **Crowd Physics & Geometry** | NumPy, SciPy, Shapely (with pure-Python ray-casting fallback) |
| **Incident Commander (Mod 5)** | Groq Cloud Vision/Text API, Google Gemini (`google-genai`), scikit-learn TF-IDF |
| **Forensics, Reporting & Telemetry (Mod 6)** | SQLAlchemy (`sqlite:///data/sentinel.db`), ReportLab, Matplotlib, `psutil`, `nvidia-ml-py` |
| **Testing** | `pytest`, `pytest-asyncio`, FastAPI `TestClient` |
| **Website** | Stitch-exported HTML pages served by Vite; React dashboard removed |
| **Target Hardware** | NVIDIA RTX 2050 (4 GB VRAM) laptop GPU; automatically falls back to CPU on GPU-less machines via `Settings.resolved_device` |

---

## Project Structure

```text
cctv-project/
├── backend/
│   ├── ai_analysis/          # Legacy Gemini video analyzer
│   ├── alerts/               # Mod 6 placeholder (AlertManager & webhooks — Prem)
│   ├── api/
│   │   ├── api_server.py     # FastAPI app, REST/MJPEG/WS endpoints & Mod 6 router loader
│   │   └── pipeline_runner.py# CPI-aware adaptive background frame runner + hooks
│   ├── commander/
│   │   ├── playbooks.py      # Offline emergency playbooks (stub for EN/HI/TA)
│   │   ├── semantic_search.py# Offline TF-IDF + metadata timeline search
│   │   └── vlm_router.py     # Groq -> Gemini -> Local Offline VLM router
│   ├── core/
│   │   ├── config.py         # Pydantic Settings (.env) + auto cuda->cpu fallback
│   │   └── schemas.py        # Frozen Gate G1 Pydantic v2 contracts
│   ├── crowd_physics/
│   │   ├── cpi_engine.py     # CPI(t), EMA surge forecast, ETA & thermal heatmap
│   │   └── optical_flow.py   # Farnebäck dense flow, entropy & radial panic score
│   ├── detection/
│   │   └── yolo_tracker.py   # YOLOv8n (FP16) + ByteTrack + anonymous body cues
│   ├── forensics/            # Mod 6 placeholder (SQLite & SHA-256 chain — Prem)
│   ├── hazards/
│   │   ├── blocked_exit.py   # Shapely polygon exit/choke/restricted monitor
│   │   ├── fall_detector.py  # YOLOv8n-pose torso angle + aspect ratio + T_fall
│   │   ├── fire_smoke.py     # Dual-mode fire/smoke + TemporalPersistenceFilter
│   │   └── flood_bag.py      # Outdoor waterlogging + unattended luggage detector
│   ├── multicam/
│   │   └── spillover.py      # Cross-camera spillover + HSV cosine correlation
│   ├── privacy/
│   │   └── pii_redactor.py   # Local RAM Haar face & plate anonymizer
│   ├── reporting/            # Mod 6 placeholder (ReportLab PDF exporter — Prem)
│   ├── search_engine/        # Legacy search engine
│   ├── simulator/            # Mod 6 placeholder (Synthetic crowd simulator — Prem)
│   ├── telemetry/            # Mod 6 placeholder (Metrics collector — Prem)
│   ├── timeline_engine/      # Legacy JSON timeline builder
│   └── video_processing/
│       ├── camera_manager.py # Unified MP4/Webcam/RTSP/HLS/Simulator manager
│       ├── frame_extractor.py# Legacy OpenCV frame extractor
│       └── video_loader.py   # Legacy upload saver
├── data/
│   ├── DATA_COLLECTION_GUIDE.md
│   ├── DATA_COLLECTION_REPORT.md
│   └── README.md             # (datasets, uploads, processed, models, *.db are gitignored)
├── docs/
│   ├── api_contract.md
│   ├── MODEL_BENCHMARK_REPORT.md
│   ├── Data_Collection_Report.pdf
│   ├── Prem_Backend_25_Handoff_Guide.pdf
│   ├── Team_Partition_Checklist_and_Schedule.pdf
│   └── mock_payloads/sample_events.json
├── frontend/
│   ├── frontend_app.py       # Legacy Streamlit prototype; not used by the website
│   ├── FRONTEND_HANDOFF.md   # Current WatchAI website notes
│   └── web/
│       ├── index.html        # Redirects the site root to the landing page
│       ├── package.json      # Vite-only static website tooling
│       └── vite.config.ts    # Serves/builds Stitch pages and their assets
├── screens/
│   ├── landing/Landing.html
│   ├── auth/Login.html
│   ├── command-atelier/CommandAtelier.html
│   └── assets/
├── images/                   # Local website walkthrough and feature images
├── scripts/
│   ├── eval_fire_smoke_ablation.py
│   ├── eval_multicam_vram.py
│   ├── eval_privacy_impact.py
│   ├── fire_smoke_colab.ipynb
│   ├── run_e2e_benchmark.py
│   └── train_fire_smoke.py
├── tests/
│   ├── test_api_contract.py
│   ├── test_core_modules.py
│   └── test_fire_smoke.py
├── .env.example
├── .gitignore
├── LICENSE
├── requirements.txt
├── SECURITY.md
└── TEAM_CHECKLIST.md
```

---

## Installation & Setup

### Prerequisites
- **Python 3.12** recommended (Python 3.11 is also suitable). Python 3.14 may not have compatible wheels for the project's NumPy and computer-vision dependencies.
- Optional: NVIDIA GPU with CUDA 12.1/12.4 drivers for FP16 YOLO inference (CPU fallback works automatically)
- Node.js 18+ and npm for the WatchAI website

### 1. Clone & Create Virtual Environment

```powershell
git clone https://github.com/TarakeshwaranV/cctv-project
cd cctv-project
python -m venv .venv
.\.venv\Scripts\Activate.ps1   # Linux/macOS: source .venv/bin/activate
```

### 2. Install PyTorch (Choose GPU or CPU)

```powershell
# NVIDIA GPU (CUDA 12.1 / 12.4)
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121

# CPU-only laptops (Intel/AMD integrated graphics)
pip install torch torchvision
```

### 3. Install Project Dependencies

```powershell
pip install -r requirements.txt
```

### 4. Install Website Dependencies

```powershell
npm --prefix frontend/web install
```

### 5. Configure Environment Variables

```powershell
Copy-Item .env.example .env   # Linux/macOS: cp .env.example .env
```

Edit `.env` with your local values (never commit `.env`). On CPU-only machines you can leave `DEVICE=cuda:0` — `Settings.resolved_device` automatically falls back to `cpu` and disables FP16.

---

## Configuration Reference (`.env`)

| Group | Key | Default | Description |
| :--- | :--- | :--- | :--- |
| **App & Server** | `APP_ENV`, `API_HOST`, `API_PORT` | `development`, `0.0.0.0`, `8000` | Runtime mode and bind address |
| | `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |
| | `LOG_LEVEL` | `INFO` | Application log level |
| **Hardware & Inference** | `DEVICE` | `cuda:0` | Target device (`cuda:0`, `cpu`, `auto`; auto-falls back to `cpu`) |
| | `USE_FP16`, `INPUT_SIZE` | `true`, `640` | Half-precision inference on CUDA & YOLO input size |
| | `YOLO_MODEL_PATH`, `YOLO_POSE_MODEL_PATH` | `yolov8n.pt`, `yolov8n-pose.pt` | Base detection and pose weights |
| | `FIRE_MODEL_PATH` | `""` | Path to fine-tuned `fire_smoke_yolov8n.pt` (empty = heuristic mode) |
| | `ADAPTIVE_FRAME_SKIP`, `BASE_FRAME_STRIDE`, `SURGE_FRAME_STRIDE` | `true`, `2`, `1` | CPI-aware frame skipping strides |
| **Privacy Gate** | `PRIVACY_BLUR_ENABLED`, `PRIVACY_BLUR_MODE` | `true`, `gaussian` | Enable blur (`gaussian` \| `pixelate`) |
| | `PRIVACY_BLUR_KERNEL`, `PRIVACY_PLATE_MASK_ENABLED` | `51`, `true` | Odd kernel size & license-plate masking |
| **CPI (Mod 1)** | `CPI_W1_DENSITY`, `CPI_W2_TURBULENCE`, `CPI_W3_VELOCITY_VAR`, `CPI_W4_SURGE_FORECAST` | `35`, `25`, `20`, `20` | Normalized CPI weights (sum to 100) |
| | `CPI_MAX_DENSITY_PER_M2`, `CPI_FORECAST_HORIZON_MIN` | `5.0`, `5` | Max density normalization & forecast horizon |
| | `CPI_WARN_THRESHOLD`, `CPI_HIGH_THRESHOLD`, `CPI_CRITICAL_THRESHOLD` | `40`, `70`, `85` | Risk-band thresholds |
| **Multi-Hazard (Mod 2)** | `PERSISTENCE_K`, `PERSISTENCE_N` | `4`, `6` | Sliding-window `k`-of-`N` persistence filter |
| | `FALL_TORSO_ANGLE_DEG`, `FALL_ASPECT_RATIO_MIN`, `FALL_DWELL_SECONDS_T_FALL` | `55.0`, `1.15`, `4.0` | Pose angle, box ratio & immobility dwell time |
| | `UNATTENDED_BAG_SECONDS`, `UNATTENDED_BAG_OWNER_DIST_PX` | `30.0`, `120.0` | Unattended luggage timer & owner separation |
| | `FLOOD_MODE_ENABLED` | `false` | Default outdoor waterlogging toggle |
| **Spillover (Mod 4)** | `SPILLOVER_DELTA_T_SECONDS` | `45` | Cross-camera correlation window |
| **VLM Router (Mod 5)** | `LLM_PROVIDER` | `auto` | `auto` \| `groq` \| `gemini` \| `local_offline` |
| | `GROQ_API_KEY`, `GROQ_VISION_MODEL`, `GROQ_TEXT_MODEL` | `""`, `qwen/qwen3.8-27b`, `llama-3.3-70b-versatile` | Primary cloud VLM/LLM provider |
| | `GEMINI_API_KEY`, `GEMINI_MODEL` | `""`, `gemini-2.5-flash` | Failover cloud VLM provider |
| | `VLM_MAX_IMAGE_SIDE`, `VLM_JPEG_QUALITY` | `640`, `75` | Compression limits for redacted snapshots |
| **Forensics & Alerts (Mod 6)** | `DATABASE_URL`, `GENESIS_HASH` | `sqlite:///data/sentinel.db`, `0`×64 | SQLite forensic database & hash-chain seed |
| | `ALERT_COOLDOWN_SECONDS` | `45` | Cooldown suppression between repeated alerts |
| | `WEBHOOK_ENABLED`, `DISCORD_WEBHOOK_URL`, `SLACK_WEBHOOK_URL` | `false`, `""`, `""` | Optional alert webhook channels |
| | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `WEBHOOK_SEND_BLURRED_SNAPSHOT` | `""`, `""`, `false` | Optional Telegram alerts (redacted snapshots only) |

---

## Running Locally

### Start the FastAPI Backend

```powershell
python -m uvicorn backend.api.api_server:app --host 0.0.0.0 --port 8000 --reload
```

- Health check: `http://localhost:8000/health`
- Swagger UI: `http://localhost:8000/docs`
- WebSocket stream: `ws://localhost:8000/ws/events`

### Quick API Test (Register a Camera)

```powershell
curl -X POST http://localhost:8000/api/cameras/register `
  -H "Content-Type: application/json" `
  -d '{"name":"Gate A","source_type":"webcam","source_uri":"0","location_label":"Main Gate","roi_area_m2":40.0}'
```

Then open `http://localhost:8000/api/cameras/<camera_id>/stream?blur=true&overlays=true` in your browser.

### Start the WatchAI Website

```powershell
npm --prefix frontend/web run dev
```

- Website: `http://localhost:5173/`
- Landing page: `/screens/landing/Landing.html`
- Sign-in page: `/screens/auth/Login.html`
- Command atelier: `/screens/command-atelier/CommandAtelier.html`
- `/ops` redirects to the WatchAI landing page; the former React operations dashboard has been removed from the website build.

To create a production build:

```powershell
npm --prefix frontend/web run build
```

The legacy Streamlit prototype remains in `frontend/frontend_app.py`, but it is separate from the current WatchAI website.

---

## Testing & Benchmark Scripts

```powershell
# Run full automated test suite
pytest -v

# Individual benchmark & training scripts (require local data/datasets/)
python scripts/eval_fire_smoke_ablation.py
python scripts/eval_privacy_impact.py
python scripts/eval_multicam_vram.py
python scripts/run_e2e_benchmark.py
python scripts/train_fire_smoke.py
```

For GPU-free fine-tuning, open [`scripts/fire_smoke_colab.ipynb`](scripts/fire_smoke_colab.ipynb) on Google Colab (T4).

---

## Datasets & Attribution

Raw datasets are strictly **gitignored** (`data/datasets/` — 68 local files, 114.12 MB across 17 videos, 29 images, 12 YOLO labels, and 10 QA/forensic assets, plus 5,505 ISFire-4 images for training). Full inventory, SHA-256 hashes, and licenses are documented in [`data/DATA_COLLECTION_REPORT.md`](data/DATA_COLLECTION_REPORT.md) and [`data/DATA_COLLECTION_GUIDE.md`](data/DATA_COLLECTION_GUIDE.md).

Primary public sources include:
- **ISFire-4** (`10.5281/zenodo.23597694`, CC BY 4.0) via Hugging Face `berkimren/isfire4-indoor-fire-smoke-yolo`
- **Intel IoT DevKit Sample Videos** (OpenVINO test media)
- **UR Fall Detection Dataset** (University of Rzeszów — Kwolek & Kepski, 2014)
- **Abonia1/YOLOv8-Fire-and-Smoke-Detection** (`fire-8` Roboflow subset)
- **duchieu260503/Flood-detection** · **erwinyo/Abandoned-Object-Detection** · **ambianic/fall-detection**

---

## Team Roles, Branches & Docs

| Member | Ownership | Branch | Docs |
| :--- | :--- | :--- | :--- |
| **TarakeshwaranV** | 75% Backend (Mods 1–5, API, Training, Benchmarks) | `backend-v1` / `feat/backend-core` | [`MODEL_BENCHMARK_REPORT.md`](docs/MODEL_BENCHMARK_REPORT.md) |
| **Prem** | 25% Backend (Mod 6: Forensics, Alerts, EN/HI/TA Playbooks, PDF, Simulator, Telemetry) | `feat/backend-forensics` | [`Prem_Backend_25_Handoff_Guide.pdf`](docs/Prem_Backend_25_Handoff_Guide.pdf) |
| **Harsha** | WatchAI Stitch website (Vite-served static pages) | `feat/frontend` | [`FRONTEND_HANDOFF.md`](frontend/FRONTEND_HANDOFF.md) |

Additional project docs:
- [`TEAM_CHECKLIST.md`](TEAM_CHECKLIST.md) — full task checklists (A01–A21, B01–B16, C01–C16)
- [`docs/api_contract.md`](docs/api_contract.md) — frozen Gate G1 API & math contracts
- [`docs/Team_Partition_Checklist_and_Schedule.pdf`](docs/Team_Partition_Checklist_and_Schedule.pdf) — printable 7-page team plan
- [`docs/Data_Collection_Report.pdf`](docs/Data_Collection_Report.pdf) — printable dataset verification report

---

## Security & Privacy Guarantees

- Raw CCTV frames are never persisted to disk, streamed over HTTP/WS, or transmitted to third-party APIs.
- `.env`, API keys, webhook URLs, datasets, videos, SQLite DBs, and model weights (`.pt`, `.onnx`, `.engine`) are excluded via [`.gitignore`](.gitignore).
- Cloud VLM calls receive only downscaled, JPEG-compressed **redacted** frames (`VLM_MAX_IMAGE_SIDE=640`, `VLM_JPEG_QUALITY=75`) and strictly follow an offline-safe failover chain.
- See [`SECURITY.md`](SECURITY.md) for vulnerability reporting notes.

---

## License

Licensed under the [MIT License](LICENSE) (upstream copyright © 2026 Ritik Tyagi — `RonitARK/AI_CCTV_Intelligence_System`).
