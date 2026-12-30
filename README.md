# WatchAI - Privacy-First Multi-Hazard CCTV Intelligence Backend (v2.0)

WatchAI is a local-first, privacy-first **FastAPI + Computer Vision** backend that analyzes both **uploaded CCTV videos** and **24/7 live IP/RTSP/HLS/webcam feeds** to detect hazards, crowd-crush risks, violence, panic scatter, weapons, waterlogging, and unattended/lost goods.

It outputs:
- **Browser-playable H.264 annotated videos** (side-by-side compatible with the original source)
- **On-demand combined side-by-side comparison MP4** (`Original | Annotated AI`)
- **20-second pre/post incident video clips** (`10s before + 10s after` every confirmed hazard)
- **Time-series metrics & graphs** (CPI, people count, density, turbulence, risk bands)
- **Deduplicated hazard events** with exact video timestamps, severity levels (`INFO / WARN / HIGH / CRITICAL`), numeric severity score (`0 - 100`), confidence, and `first / peak / last` redacted evidence photos
- **Tamper-evident SHA-256 forensic audit vault** + downloadable **PDF, CSV, and JSON** audit reports
- **Automated webhook alerts + MP4 clip uploads** (Telegram, Discord, Slack)
- **Multilingual emergency playbooks** (`English / Hindi / Tamil`) - works 100% offline or with optional Groq/Gemini VLM

> **Experimental / Local Demo Notice:** Model outputs and hazard warnings are experimental and should not be used as the sole basis for life-safety or law-enforcement decisions. Always verify alerts visually.

---

## Table of Contents

1. [What's Implemented (All Features)](#1-whats-implemented-all-features)
2. [AI Models & Hardware Benchmarks](#2-ai-models--hardware-benchmarks)
3. [Quick Start (Run Backend Locally)](#3-quick-start-run-backend-locally)
4. [Frontend Screens & Blueprint](#4-frontend-screens--blueprint)
5. [Complete REST API Reference](#5-complete-rest-api-reference)
6. [WebSocket Real-Time Stream](#6-websocket-real-time-stream)
7. [Sample JSON Payloads](#7-sample-json-payloads)
8. [Fine-Tuning All Models (Custom Weapons, Swords, Fire, Flood)](#8-fine-tuning-all-models-custom-weapons-swords-fire-flood)
9. [Environment Configuration (`.env`)](#9-environment-configuration-env)
10. [Project Map & Testing](#10-project-map--testing)

---

## 1. What's Implemented (All Features)

### Multi-Hazard Detection Suite
| Hazard Type (`hazard_type`) | Method | Default Severity | Key Logic |
| :--- | :--- | :--- | :--- |
| **`fire`** | Fine-tuned YOLOv8n (`D-Fire`) | `HIGH` to `CRITICAL` | `k-of-N` persistence (4-of-6) + flame area & confidence grading |
| **`smoke`** | Fine-tuned YOLOv8n (`D-Fire`) | `WARN` to `HIGH` to `CRITICAL` | Early smoke plume detection + `k-of-N` persistence |
| **`weapon`** | Fine-tuned YOLO11n (`gun`, `knife`) | `HIGH` to `CRITICAL` | `3-of-5` persistence; alt 4-class model includes `grenade`, `explosion` |
| **`fall`** | `yolo26n-pose.onnx` (17 keypoints) | `HIGH` to `CRITICAL` | Torso angle + box aspect ratio + immobility dwell timer (`T_fall`) |
| **`violence`** | Reuses `yolo26n-pose` keypoints | `HIGH` to `CRITICAL` | Close-proximity pairs + rapid limb velocity spike + mutual agitation / wrist intrusion (`3-of-5`) |
| **`stampede_panic`** | Reuses Farnebäck optical flow | `HIGH` to `CRITICAL` | Sudden radial outward scatter or chaotic high-speed surge vs calm baseline (`3-of-6`) |
| **`crowd_surge` / `crowd_crush`** | Crowd Physics Engine (`CPI`) | `WARN` / `HIGH` / `CRITICAL` | Exact formula: `clip(35*ρ + 25*τ_flow + 20*Var(v) + 20*Ŝ(t+Δt), 0, 100)` |
| **`waterlogging`** | HSV + smoothness + specular gate | `WARN` to `HIGH` to `CRITICAL` | Ground-plane standing water patches with bounding boxes & `k-of-N` |
| **`unattended_item`** | YOLO + ByteTrack distance/dwell | `WARN` to `HIGH` | Tracks `backpack`, `handbag`, `suitcase`, `umbrella`, `laptop`, `cell phone` isolated from people for `>= T_bag` |
| **`blocked_exit` / `restricted_entry`** | Shapely polygon zones | `HIGH` to `CRITICAL` | Bottom-center ground coordinate `(cx, y2)` inside operator-drawn `[0..1]` polygons |
| **`spillover`** | Cross-camera correlator | `WARN` / `HIGH` | Outflow to inflow surge timing + anonymous HSV body-color similarity (no face biometrics!) |

### Privacy, Evidence & Forensics
- **Edge Privacy Gate:** Irreversible on-device face blur & license-plate masking (only runs plate cascade when vehicles exist; cached boxes on skipped frames for **8.6x - 611x faster CPU speed**).
- **10s Pre / 10s Post Incident Video Clips:**
  - Live 24/7 cameras keep a rolling **10-second compressed redacted ring buffer** in RAM (`8 FPS`, max width `960px`). Every confirmed alert automatically saves a **20-second H.264 MP4 clip (`10s before + 10s after`)**, hashes it with SHA-256, stores metadata in SQLite, and uploads the clip directly to **Telegram (`sendVideo`)**, **Discord (file attachment)**, or **Slack** if webhooks are enabled.
  - Uploaded videos also expose an on-demand **20s H.264 event clip** for every confirmed hazard event (`GET /api/videos/{video_id}/events/{event_id}/clip`).
- **SHA-256 Forensic Hash Chain:** `H_n = SHA-256(H_{n-1} || SHA-256(frame_red_bytes) || canonical_json(meta) || UTC_ISO)` with tamper verification (`POST /api/forensics/verify`).
- **Audit Export Bundle:** Pure ReportLab **PDF report** (native vector charts, KPI grid, event timeline, embedded redacted snapshots, clip links, model provenance & SHA-256 hashes), **CSV exports** (`frames` & `events`), and **JSON audit record**.
- **24/7 Live CCTV Persistence:** Registered RTSP/HLS/webcam/simulator cameras are persisted in SQLite (`data/sentinel.db`) and automatically reconnect on restart with TCP transport, low buffer, exponential backoff, and **masked credentials** in API responses (`rtsp://***:***@...`).
- **Side-by-Side Playback:** Annotated MP4s encode natively as **H.264 (`avc1`, `yuv420p`, `+faststart`)** so they play and scrub smoothly in every browser alongside `GET /api/videos/{id}/source` (or download a single stitched `GET /api/videos/{id}/comparison` MP4).

---

## 2. AI Models & Hardware Benchmarks

Measured on a CPU-only laptop (**Intel Core i5-10210U, 4 cores, 7.8 GB RAM, no NVIDIA GPU**). GPU deployments automatically switch to CUDA (`DEVICE=cuda:0`, `USE_FP16=true`).

| # | Active Model (`data/models/`) | Type | Pretrained / Fine-Tuned | Measured CPU Speed (@480) | Purpose |
| :---: | :--- | :--- | :--- | :---: | :--- |
| **1** | `yolo26n.onnx` | Object Detector (YOLO26n, NMS-free) | **Pretrained** (COCO 80 classes) | **33.4 ms** (29.9 FPS) | People, vehicles, lost goods + ByteTrack |
| **2** | `yolo26n-pose.onnx` | Pose Estimation (17 keypoints) | **Pretrained** (COCO Pose) | **41.4 ms** (24.1 FPS) | Falls + Violence/Fight limb velocity *(runs only when people detected)* |
| **3** | `fire_smoke_yolov8n.pt` | Object Detector (YOLOv8n) | **Fine-tuned** (`D-Fire`, mAP@50 = `0.754`) | **39.9 ms** (25.0 FPS) | Fire & early smoke |
| **4** | `weapon_gun_knife_yolo11n.onnx` | Object Detector (YOLO11n) | **Fine-tuned** (36,808 images, mAP@50 = **`0.964`**) | **38.1 ms** (26.2 FPS) | `gun` (`0.984`) & `knife` (`0.944`) |
| **5** | OpenCV Haar Cascades | Classical ML | **Pretrained** (OpenCV) | **64.0 ms** detect / **0.9 ms** cached | Face & license-plate privacy blur |

> **Alternative 4-class weapon checkpoint included:** `data/models/threat_detection_yolov8n.pt` (`Gun`, `explosion`, `grenade`, `knife`, mAP@50 = `0.811`). Activate by setting `WEAPON_MODEL_PATH=data/models/threat_detection_yolov8n.pt` in `.env`.
>
> **Unused source/fallback files on disk:** `yolo11n.pt`, `yolo11n-pose.pt`, `yolo26n.pt`, `yolo26n-pose.pt`, `fire_smoke_yolov8n.onnx`, `weapon_gun_knife_yolo11n.pt`, and root `yolov8n.pt`.

### End-to-End Speed (Real 3s 720p CCTV Clip, `mode=balanced`, H.264)
- **Before optimization:** `83.05s` (`mp4v` bloated `28.7 MB to 222.6 MB`, unplayable in browsers)
- **After optimization:** **`28.9s` (2.87x faster)**, browser-native **`h264_libx264` (`915 KB` vs `917 KB` source)**
- **On an NVIDIA RTX GPU:** Runs comfortably at 6 - 15+ FPS with all models loaded simultaneously.

---

## 3. Quick Start (Run Backend Locally)

```powershell
# 1. Open terminal in D:\cctv-project
cd D:\cctv-project

# 2. (First time only) Create venv and install deps
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Start the FastAPI server (auto-loads models + SQLite DB + 24/7 cameras)
.\.venv\Scripts\python.exe -m uvicorn backend.api.api_server:app --host 127.0.0.1 --port 8000 --reload
```

Verify everything is ready:
- Health check: `http://localhost:8000/health`
- Loaded models & detectors: `http://localhost:8000/api/models/status`
- Interactive Swagger docs: `http://localhost:8000/docs`
- WebSocket stream: `ws://localhost:8000/ws/events`

> Note: Set `CORS_ORIGINS=http://localhost:5173,http://localhost:3000` in `.env` to match whichever frontend dev server port you choose (Vite, Next.js, React, Vue, etc.).

---

## 4. Frontend Screens & Blueprint

The Vite frontend serves the current Stitch-exported WatchAI screens:

- Landing: `/screens/landing/Landing.html`
- Operator sign-in: `/screens/auth/Login.html`
- Operations console: `/screens/command-minimal/CommandMinimal.html`
- Analysis audit report: `/screens/audit-report/AuditReport.html`
- Quick-start tutorial: `/screens/tutorial/TutorialModal.html`

After the sign-in screen navigates to the operations console, the tutorial is shown once for that session. It can be dismissed with the close button, **Got It, Continue**, or `Escape`. The sign-in screen is a frontend demo and does not provide production authentication.

Start the frontend from the repository root with `npm --prefix frontend/web run dev`.

For teams building a separate production UI, the following blueprint remains a recommended structure:

### Screen 1: Upload & Side-by-Side Analyzer *(Main Demo View)*
- **Controls:**
  - Drag-and-drop MP4/MOV/AVI upload (≤ 200 MB)
  - Speed selector: `Fast` (`stride=3`) / `Balanced` (`stride=2`, recommended) / `Full` (`stride=1`)
  - Checkboxes for detectors: `Fire & Smoke`, `Weapons`, `Fall`, `Violence & Panic`, `Waterlogging`, `Lost Goods` (+ threshold slider `unattended_seconds`)
  - Live progress bar polling `GET /api/videos/{video_id}` every 1s
- **Side-by-Side Synced Video Player:**
  - Left `<video>`: `http://localhost:8000/api/videos/{video_id}/source` (Original)
  - Right `<video>`: `http://localhost:8000/api/videos/{video_id}/annotated` (Annotated AI)
  - Sync `play()`, `pause()`, `currentTime`, and `playbackRate` across both `<video>` elements with a single shared timeline scrubber!
  - Highlight hazard time ranges directly on the scrubber bar using `result.events[].first_indication_sec` to `ended_at_sec` (color-coded by severity: amber `WARN`, orange `HIGH`, red `CRITICAL`).
  - One-click button to download stitched comparison MP4 (`GET /api/videos/{video_id}/comparison`).
- **Interactive Graphs (powered by `result.timeline`):**
  - Line/area chart: **CPI Score (0 - 100)** with dashed threshold lines at `40 (WARN)`, `70 (HIGH)`, `85 (CRITICAL)`
  - Dual-axis chart: **People Count** & **Density (`/m²`)**
  - Bar/donut chart: **Confirmed Hazard Events by Type & Severity**
- **Event Cards Strip:**
  - Render `result.events[]` with thumbnail (`evidence.peak_frame_url`), badge (`CRITICAL 92/100`), exact time (`00:01:12 - 00:01:28`), confidence %, **Jump to Video** button, and **Play 20s Clip** modal (`event.clip_url`).

### Screen 2: 24/7 Live CCTV Monitor & Camera Setup Wizard
- **"Add Camera" Modal:**
  - Fields: `Name`, `Location`, `Source Type` (`rtsp | hls | webcam | upload | simulator`), `Stream URL / Index`, `ROI Area (m²)`, `Linked Downstream Cameras`
  - **"Test Connection" button** to `POST /api/cameras/test` (displays green checkmark + resolution/FPS or exact error *before* saving!)
  - **"Save & Start 24/7 Monitoring" button** to `POST /api/cameras/register`
- **Live Camera Grid:**
  - Display live redacted MJPEG streams: `<img src="http://localhost:8000/api/cameras/{id}/stream?blur=true&overlays=true" />`
  - Live per-camera status pills: online/offline, FPS, reconnect count, latest CPI, active hazard badges
  - Per-camera toggles (`PUT /api/cameras/{id}/detectors`): Privacy Blur, Fire/Smoke, Fall, Waterlogging, Unattended Items
  - Live rolling chart per camera polling `GET /api/cameras/{id}/history` or consuming `ws://localhost:8000/ws/events`
  - Optional **Simulator Panel** (`POST /api/simulator/inject`) to demo `surge`, `block_exit`, `fire`, and `reset` without a physical camera!

### Screen 3: Zone Drawer (Exit / Restricted / Flood Polygons)
- Show `GET /api/cameras/{id}/snapshot` on an HTML5 `<canvas>`
- Let user click points to draw normalized `[0..1]` polygons for `exit`, `choke_point`, `restricted`, `flood_zone`, or `roi` with optional `max_capacity`
- Save via `PUT /api/cameras/{id}/zones`

### Screen 4: Detailed Audit Report & Evidence Gallery
- Switch between past uploaded videos via `GET /api/videos`
- **Executive KPI Banner:** Peak People (est.), Peak Density (`/m²`), Max CPI & Band, Total Events, Frames Analyzed, Device/Models Used, Processing FPS
- **Event Timeline Table:** One row per `EV-001` showing Hazard, Time Window, Duration, Severity Level + Score (`0 - 100`), Confidence %, Peak CPI, and **Evidence Strip** (`first` / `peak` / `last` thumbnails + **20s Clip player** modal)
- **Export Buttons:**
  - Download PDF Audit Report to `GET /api/videos/{id}/report/pdf`
  - Download Frame CSV to `GET /api/videos/{id}/report/csv?table=frames`
  - Download Events CSV to `GET /api/videos/{id}/report/csv?table=events`
  - Download Full JSON Audit to `GET /api/videos/{id}/report/json`
  - Display `integrity.source_sha256` & `integrity.annotated_sha256` verification badges

### Screen 5: Incident Clips Vault & Forensic Hash Chain
- **20s Pre/Post Incident Clip Gallery** to `GET /api/forensics/clips` (video cards playing `clip_url` inline, showing SHA-256 hash, hazard badge, duration, file size, camera name, `recording / encoding / ready` status)
- **Tamper-Evident Audit Ledger** to `GET /api/forensics/audit` (chained hashes `prev_hash to record_hash`, redacted snapshot modal `GET /api/forensics/snapshots/{record_id}`, per-incident PDF `GET /api/reports/{incident_id}/pdf`)
- **"Verify Integrity Chain" button** to `POST /api/forensics/verify` (shows green `VERIFIED` or red `TAMPERED AT INDEX #`)

### Screen 6: Incident Commander (Search, Playbooks & Telemetry)
- Natural-language alert search to `POST /api/commander/search`
- Instant **EN / HI / TA** emergency response playbook drawer (checklist + PA announcement + responder SMS) to `POST /api/commander/playbook`
- System Health & Models panel to `GET /api/telemetry`, `GET /api/models/status`, `GET /health`

### Suggested Color Palette for Hazard Severity Badges
- `INFO` (CPI 0 - 39): Emerald `#10B981`
- `WARN` (CPI 40 - 69): Amber `#F59E0B`
- `HIGH` (CPI 70 - 84): Orange `#F97316`
- `CRITICAL` (CPI 85 - 100 / Fire / Gun / Panic): Red `#EF4444`
- `VIOLENCE / FIGHT`: Magenta `#C026D3`
- `WATERLOGGING`: Cyan/Blue `#0EA5E9`

---

## 5. Complete REST API Reference

Base URL: `http://localhost:8000`

### System & Models
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Server health, device, active models, ffmpeg availability, active camera count |
| `GET` | `/api/models/status` | Full breakdown of loaded detectors, runtimes (`onnx`/`pytorch`), classes, thresholds, clip recorder & violence/panic config |
| `GET` | `/api/telemetry` | Live FPS, latency, CPU%, RAM MB, GPU/VRAM (if CUDA), VLM calls saved % |

### Uploaded Video Analysis & Reports
| Method | Endpoint | Query / Body | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/videos/upload` | `multipart/form-data` (`file`) + optional query: `mode=fast\|balanced\|full`, `enable_waterlogging`, `enable_fall`, `enable_unattended`, `enable_violence_panic`, `enable_weapons`, `unattended_seconds` | Queues async analysis (`202 Accepted` to `{ video_id, status, status_url }`) |
| `GET` | `/api/videos` | `?limit=50` | Lists past analyzed video history (newest first) |
| `GET` | `/api/videos/{video_id}` | - | Job status, progress (0 - 100), and full completed `result` object |
| `GET` | `/api/videos/{video_id}/source` | - | Streams original uploaded video (for side-by-side player) |
| `GET` | `/api/videos/{video_id}/annotated` | - | Streams/downloads H.264 annotated MP4 (`Range` seek supported) |
| `GET` | `/api/videos/{video_id}/comparison` | - | Builds (on demand) & streams single stitched H.264 `Original \| Annotated` MP4 |
| `GET` | `/api/videos/{video_id}/preview` | - | Live redacted MJPEG preview stream |
| `GET` | `/api/videos/{video_id}/events` | - | Deduplicated hazard events with timestamps, severity & evidence/clip URLs |
| `GET` | `/api/videos/{video_id}/events/{event_id}/clip` | `?pre_seconds=10&post_seconds=10` | Extracts & streams a 20s H.264 clip around the event peak |
| `GET` | `/api/videos/{video_id}/frames/{filename}` | `frame_00000.jpg` | Fetches redacted annotated evidence snapshot |
| `GET` | `/api/videos/{video_id}/report/pdf` | - | Downloads complete ReportLab PDF Audit Report |
| `GET` | `/api/videos/{video_id}/report/csv` | `?table=frames\|events` | Downloads frame measurements or events table as CSV |
| `GET` | `/api/videos/{video_id}/report/json` | - | Downloads full structured JSON audit bundle |

### 24/7 Live CCTV Cameras
| Method | Endpoint | Query / Body | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/cameras/test` | `CameraRegisterRequest` | Tests RTSP/HLS/webcam connectivity (returns `reachable`, `width`, `height`, `fps`, `message`) |
| `POST` | `/api/cameras/register` | `CameraRegisterRequest` | Saves camera to SQLite & starts 24/7 monitoring thread |
| `GET` | `/api/cameras` | - | Lists all registered cameras with online status, FPS, CPI, active hazards |
| `GET` | `/api/cameras/{id}` | - | Detailed config with **masked credentials**, zones, detector toggles, errors, reconnect count |
| `GET` | `/api/cameras/{id}/stream` | `?blur=true&overlays=true` | Live redacted MJPEG stream (`multipart/x-mixed-replace`) |
| `GET` | `/api/cameras/{id}/snapshot` | - | Latest redacted annotated JPEG frame |
| `GET` | `/api/cameras/{id}/history` | `?limit=120` | Rolling time-series metrics for live charts |
| `PUT` | `/api/cameras/{id}/zones` | `List[ZonePolygon]` | Saves normalized `[0..1]` exit/restricted/flood/ROI polygons |
| `PUT` | `/api/cameras/{id}/privacy` | `?blur_enabled=true&plate_mask_enabled=true` | Toggles face & plate redaction |
| `PUT` | `/api/cameras/{id}/flood_mode` | `?enabled=true` | Toggles waterlogging detection |
| `PUT` | `/api/cameras/{id}/detectors` | `?flood_mode_enabled=&fall_detection_enabled=&fire_detection_enabled=&unattended_detection_enabled=&privacy_blur_enabled=` | Bulk-update per-camera toggles |
| `DELETE` | `/api/cameras/{id}` | - | Stops worker & removes camera from SQLite |

### Forensics, Clips, Commander, Alerts & Simulator
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/forensics/audit?limit=50&camera_id=` | SHA-256 hash-chained audit records |
| `POST` | `/api/forensics/verify` | Verifies full hash chain integrity (`valid`, `checked_records`, `broken_index`) |
| `GET` | `/api/forensics/snapshots/{record_id}` | Fetches redacted JPEG snapshot for a forensic record |
| `GET` | `/api/forensics/clips?camera_id=&limit=50` | Lists recorded 20s pre/post H.264 incident clips |
| `GET` | `/api/forensics/clips/{clip_id}` | Clip metadata, duration, size, SHA-256, status |
| `GET` | `/api/forensics/clips/{clip_id}/video` | Streams/downloads the H.264 20s MP4 clip (`202` while still encoding) |
| `GET` | `/api/reports/{incident_id}/pdf` | Downloads single-incident forensic PDF |
| `GET` | `/api/alerts?limit=50` | Recent live & analyzed alerts (newest first) |
| `POST` | `/api/commander/search` | Offline TF-IDF semantic search across alert timeline |
| `POST` | `/api/commander/playbook` | Generates EN/HI/TA playbook (Groq to Gemini to Local Offline) |
| `POST` | `/api/simulator/inject` | Injects `normal \| surge \| block_exit \| fire \| reset` into simulator camera |

---

## 6. WebSocket Real-Time Stream

Connect to `ws://localhost:8000/ws/events`. Envelopes arrive at 1 Hz (plus instant alerts):

```json
{
  "event": "status | telemetry | metrics | alert",
  "timestamp_utc": "2026-12-30T08:15:00Z",
  "payload": { "..." : "matches TelemetrySnapshot | CrowdMetrics | AlertEvent" }
}
```

---

## 7. Sample JSON Payloads

### Completed Video Event (`result.events[i]`)
```json
{
  "event_id": "EV-001",
  "hazard_type": "weapon",
  "status": "resolved",
  "first_indication_sec": 12.4,
  "first_indication_time": "00:00:12.400",
  "peak_at_sec": 14.1,
  "ended_at_sec": 17.8,
  "duration_sec": 5.4,
  "frame_hits": 9,
  "severity": "CRITICAL",
  "severity_score": 96,
  "confidence": 0.91,
  "cpi_at_peak": 58.2,
  "people_count_at_peak": 11,
  "summary": "Potential weapon detected: GUN (3-of-5 frames, conf 91%).",
  "evidence": {
    "first_frame_url": "/api/videos/<id>/frames/frame_00372.jpg",
    "peak_frame_url": "/api/videos/<id>/frames/frame_00423.jpg",
    "last_frame_url": "/api/videos/<id>/frames/frame_00534.jpg",
    "all_urls": ["..."]
  },
  "clip_url": "/api/videos/<id>/events/EV-001/clip"
}
```

### Completed Video Result Root (`GET /api/videos/{video_id}`)
```json
{
  "video_id": "...",
  "status": "completed",
  "progress": 100,
  "result": {
    "video_id": "...",
    "filename": "gate_cam.mp4",
    "duration_seconds": 30.0,
    "fps": 29.97,
    "processed_frames": 900,
    "analyzed_frames": 450,
    "total_frames": 900,
    "annotated_video_url": "/api/videos/<id>/annotated",
    "source_video_url": "/api/videos/<id>/source",
    "comparison_video_url": "/api/videos/<id>/comparison",
    "report_pdf_url": "/api/videos/<id>/report/pdf",
    "report_csv_url": "/api/videos/<id>/report/csv",
    "report_json_url": "/api/videos/<id>/report/json",
    "summary_metrics": {
      "max_cpi": 62.4,
      "peak_density_per_m2": 1.85,
      "peak_people_count": 24,
      "event_count": 2,
      "alert_count": 2,
      "hazard_types": ["smoke", "weapon"]
    },
    "events": [ ... ],
    "timeline": [ ... ],
    "alerts": [ ... ],
    "provenance": { "device": "cpu", "yolo_model": "yolo26n.onnx", "fire_model": "fire_smoke_yolov8n.pt", "weapon_model": "weapon_gun_knife_yolo11n.onnx", "video_codec": "h264_libx264", "analysis_fps": 3.1 },
    "integrity": { "algorithm": "SHA-256", "source_sha256": "...", "annotated_sha256": "...", "signed": false }
  }
}
```

---

## 8. Fine-Tuning All Models (Custom Weapons, Swords, Fire, Flood)

Want to add custom classes (like **`sword`**, **`machete`**, **`rifle`**) or tune accuracy for your own CCTV camera angles? Three scripts are ready under `scripts/`:

- **One-click free GPU (recommended):** Upload [colab_finetune_all.ipynb](scripts/colab_finetune_all.ipynb) to Google Colab (T4/L4 GPU). It trains **Weapons**, **Fire/Smoke**, and **Waterlogging** with mixed precision (`amp=True`), exports ONNX @480, and zips all weights to drop straight into `D:\cctv-project\data\models\`.
- **Fine-tune weapons locally/GPU:**
  ```powershell
  python scripts/train_weapons.py --data data/datasets/weapons/data.yaml --epochs 40 --batch 16 --export-onnx
  ```
- **Fine-tune all domains in one command:**
  ```powershell
  python scripts/finetune_all_models.py --epochs 40 --batch 16 --export-onnx
  ```
  `config.py` auto-discovers newly placed `.onnx`/`.pt` weights in `data/models/` - no code changes required.

---

## 9. Environment Configuration (`.env`)

Key toggles in `D:\cctv-project\.env`:
```env
# Server & CORS (add your new frontend URL here!)
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000

# Compute & Model Selection
DEVICE=cpu                  # auto-falls back cuda:0 -> cpu
USE_FP16=false              # auto-enabled when CUDA is available
USE_ONNX_ON_CPU=true
CPU_INPUT_SIZE=480
FIRE_MODEL_PATH=data/models/fire_smoke_yolov8n.pt
WEAPON_MODEL_PATH=          # blank = auto-picks weapon_gun_knife_yolo11n.onnx (or set threat_detection_yolov8n.pt)

# Upload Defaults
VIDEO_ANALYSIS_MODE=balanced   # fast | balanced | full
VIDEO_ENABLE_FALL_DETECTION=true
VIDEO_ENABLE_WATERLOGGING=true
VIDEO_ENABLE_UNATTENDED_ITEMS=true
VIDEO_ENABLE_VIOLENCE_PANIC=true
VIDEO_ENABLE_WEAPONS=true
VIDEO_UNATTENDED_SECONDS=8.0

# 10s Pre / 10s Post Incident Video Clips
CLIP_RECORDER_ENABLED=true
CLIP_PRE_SECONDS=10.0
CLIP_POST_SECONDS=10.0
CLIP_BUFFER_FPS=8.0

# Webhooks (sends alerts + 20s MP4 clip automatically!)
WEBHOOK_ENABLED=false
DISCORD_WEBHOOK_URL=
SLACK_WEBHOOK_URL=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# Optional Cloud VLM (leave local_offline for 100% offline playbooks)
LLM_PROVIDER=local_offline
GROQ_API_KEY=
GEMINI_API_KEY=
```

---

## 10. Project Map & Testing

```text
backend/
  api/
    api_server.py            # FastAPI server, live & upload orchestration, REST + WS routes
    pipeline_runner.py       # Adaptive background runner for 24/7 cameras
  alerts/manager.py          # Cooldown alert manager + SHA-256 vault + Telegram/Discord/Slack clip uploads
  commander/
    playbooks.py             # EN / HI / TA emergency playbooks (all 12 hazard types)
    semantic_search.py       # Local TF-IDF timeline search
    vlm_router.py            # Groq -> Gemini -> Offline failover router
  core/
    config.py                # Pydantic settings + auto ONNX/CUDA model discovery
    database.py              # SQLite ORM (cameras, audit_records, incident_clips, video_analyses)
    schemas.py               # Frozen Gate G1 Pydantic v2 contracts
  crowd_physics/             # Farnebäck optical flow + CPI engine & thermal heatmaps
  detection/yolo_tracker.py  # YOLO26n ONNX + ByteTrack (people, vehicles, lost goods)
  forensics/                 # SHA-256 hash chain vault + clips & snapshots router
  hazards/
    fire_smoke.py            # Fine-tuned D-Fire YOLOv8n + k-of-N
    weapon_detector.py       # Fine-tuned gun/knife YOLO11n ONNX + k-of-N
    fall_detector.py         # YOLO26n-pose ONNX fall/immobility detector
    violence_panic.py        # Pose limb-velocity fight + optical-flow stampede-panic detector
    flood_bag.py             # Waterlogging + unattended/lost-goods detector
    blocked_exit.py          # Shapely polygon exit/restricted monitor
    event_aggregator.py      # Deduplicates frame alerts into EV-001..N with severity score & evidence
  multicam/spillover.py      # Cross-camera surge spillover correlator
  privacy/pii_redactor.py    # Fast cached Haar face & plate anonymizer
  reporting/                 # Pure ReportLab PDF generator + PDF/CSV/JSON/clip router
  simulator/router.py        # Live synthetic CCTV scenario generator
  video_processing/
    camera_manager.py        # 24/7 RTSP/HLS/webcam/simulator workers + SQLite persistence + probe
    clip_recorder.py         # Compressed 10s pre/10s post H.264 ring buffer + ffmpeg cutter
    video_encoder.py         # Browser-native H.264 (yuv420p, +faststart) encoder + side-by-side stitcher
scripts/
  train_weapons.py           # Fine-tune custom weapon models (gun, knife, sword, rifle, ...)
  finetune_all_models.py     # Unified fine-tuning pipeline for all domains
  colab_finetune_all.ipynb   # One-click Google Colab T4/L4 GPU training notebook
data/models/                 # Active & backup .pt / .onnx weights
tests/                       # 29 automated pytest checks
```

### Run Automated Tests
```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```
Current status: **29 / 29 passing** (API contract, video upload, H.264 encoding, SHA-256 tamper detection, event deduplication, PDF/CSV/JSON exports, 20s pre/post clip ring buffer, webhook payloads, violence/fight & stampede-panic detectors, weapon detector, and multilingual playbooks).
