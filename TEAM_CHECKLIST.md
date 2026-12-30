# Team Partition, Checklists & Data Collection Plan (4 Weeks)

**Project Title:** Privacy-First Multi-Hazard Disaster and Crowd Crush Early-Warning System Using CCTV Footage  
**Base Repo:** `RonitARK/AI_CCTV_Intelligence_System`  
**Target GPU:** NVIDIA RTX 2050 (4 GB VRAM)  
**Full Printable 7-Page PDF:** [`docs/Team_Partition_Checklist_and_Schedule.pdf`](docs/Team_Partition_Checklist_and_Schedule.pdf)  
**Full Data Collection Guide (DO NOT PUSH DATASETS):** [`data/DATA_COLLECTION_GUIDE.md`](data/DATA_COLLECTION_GUIDE.md)

---

## Team Roles & Branches

| Member | Share | Branch | When to Start |
| :--- | :--- | :--- | :--- |
| **TarakeshwaranV (You)** | **75% Backend** | `feat/backend-core` | **Day 1** (Gate G1 scaffold complete!) |
| **Prem** | **25% Backend** | `feat/backend-forensics` | **Day 3 - NOW READY (after G1)** (Zero GPU needed!) |
| **Harsha** | **100% Frontend** | `feat/frontend` | **Day 3 - NOW READY (after G1)** (Mock-first against `sample_events.json`) |

---

## 1. TarakeshwaranV (75% Backend) - `backend-v1` / `feat/backend-core` *(20/21 Done - Only Final Team Demo Left!)*
- [x] **A01** Set up `.gitignore` (datasets blocked), `.env.example`, folder scaffold & branches
- [x] **A02** Freeze shared Pydantic v2 models (`backend/core/schemas.py`, `backend/core/config.py` w/ auto `cuda->cpu` fallback)
- [x] **A03** Publish `docs/api_contract.md` + `docs/mock_payloads/sample_events.json`
- [x] **A04** Upgrade `requirements.txt` (`fastapi>=0.168.0`, PyTorch CUDA `cu124`, Ultralytics, Shapely, lapx)
- [x] **A05** Collect verified datasets into `data/datasets/01 - 08/` (17 videos + 5,505 ISFire-4 images; optional 2-phone spillover clip anytime)
- [x] **A06** Build unified `CameraManager` (MP4 loop, Webcam, RTSP/IP phone cam, HLS, Simulator)
- [x] **A07** Edge Privacy Gate (`backend/privacy/pii_redactor.py`: Haar cascades + 640px speedup; **100% detection retention verified!**)
- [x] **A08** YOLOv8n (FP16) + ByteTrack persistent tracking (`backend/detection/yolo_tracker.py`)
- [x] **A09** Expose `/api/cameras/*` MJPEG stream + `/ws/events` + privacy/flood toggles (verified via `test_api_contract.py`!)
- [x] **A10** Mod 1: Farnebäck optical flow + turbulence `tau_flow` (`optical_flow.py`)
- [x] **A11** Mod 1: `CPI(t)` engine + surge forecast `S_hat(t+dt)` + heatmap (`cpi_engine.py`)
- [x] **A12** Mod 2: Fire & early smoke + `k`-of-`N` filter + **custom `fire_smoke_yolov8n.pt` (`0.755` mAP@50, `0.917` early smoke!)**
- [x] **A13** Mod 2: Fall & immobility via YOLO-Pose + torso angle + aspect ratio + `T_fall` (verified on UR Fall!)
- [x] **A14** Mod 2: Polygon blocked-exit & restricted-entry monitor (`blocked_exit.py`)
- [x] **A15** Mod 2: Toggleable waterlogging & unattended item detector (`flood_bag.py`)
- [x] **A16** Mod 4: Cross-camera spillover & anonymous color/body correlation (`spillover.py`)
- [x] **A17** Mod 5: Event-triggered VLM router: Groq -> Gemini -> Offline (`vlm_router.py`)
- [x] **A18** Mod 5: Semantic timeline search (`semantic_search.py` - sklearn `"fire"` stopword bug fixed!)
- [x] **A19** Background `AdaptivePipelineRunner` + Prem auto-router mounting & callback hooks (`pipeline_runner.py`)
- [x] **A20** RTX 2050 optimization (7.6x 1080p Haar speedup, 2-cam **917.8 MB VRAM**, `cuda->cpu` fallback, `docs/MODEL_BENCHMARK_REPORT.md`)
- [ ] **A21** Final 3-person end-to-end demo check (after Prem & Harsha finish), tag `v1.0` & merge `dev -> main`

## 2. Prem (25% Backend) - `feat/backend-forensics`
- [ ] **B01** Clone repo, Python 3.11 venv, checkout `feat/backend-forensics`
- [ ] **B02** Collect QA assets into `data/datasets/09_prem_qa_benchmarks/` (`gt_labels.csv`, sample blurred JPGs, EN/HI/TA copy, Discord/Telegram test webhook)
- [ ] **B03** SQLite schema & repo layer (`backend/forensics/db.py`)
- [ ] **B04** SHA-256 hash chain `H_n = SHA-256(H_{n-1} || digest(frame_red) || canonical_json(meta) || UTC)` (`hash_chain.py`)
- [ ] **B05** Chain tamper verifier (`backend/forensics/verifier.py`)
- [ ] **B06** Forensics APIRouter (`GET /api/forensics/audit`, `POST /api/forensics/verify`) (Gate G2)
- [ ] **B07** Severity-tiered `AlertManager` with cooldown suppression (`backend/alerts/alert_manager.py`)
- [ ] **B08** Optional Discord / Slack / Telegram webhook dispatcher (`backend/alerts/webhooks.py`)
- [ ] **B09** Full EN / HI / TA emergency playbooks (`backend/commander/playbooks.py`)
- [ ] **B10** ReportLab PDF After-Action Report exporter (`backend/reporting/pdf_report.py`)
- [ ] **B11** Expose `GET /api/reports/{incident_id}/pdf` (`backend/reporting/router.py`)
- [ ] **B12** Synthetic Crowd Crush & Disaster Simulator (`backend/simulator/crowd_sim.py`)
- [ ] **B13** Expose `POST /api/simulator/inject` (`backend/simulator/router.py`)
- [ ] **B14** Telemetry collector: FPS, RAM/CPU, VRAM (`pynvml`), API calls saved % (`backend/telemetry/metrics.py`)
- [ ] **B15** `pytest` unit tests (`tests/test_forensics_alerts.py`)
- [ ] **B16** Benchmark runner CSV across clips (`tests/benchmark_runner.py`) & README updates

## 3. Harsha (100% Frontend) - `feat/frontend`
- [ ] **C01** Scaffold React 18 + Vite + TypeScript + Tailwind CSS dark ops dashboard in `frontend/`
- [ ] **C02** Typed API client (`client.ts`) + `VITE_USE_MOCK=true` reading `docs/mock_payloads/sample_events.json`
- [ ] **C03** App Shell: sidebar nav, top status bar (GPU / WS / API provider pill)
- [ ] **C04** Camera Manager modal (MP4, Webcam, Phone RTSP/IP, HLS, Simulator)
- [ ] **C05** Multi-Camera Live Grid (1/2/4 tiles) + privacy blur toggle
- [ ] **C06** WebSocket `/ws/events` live alert feed + audio toggle (connect at Gate G2)
- [ ] **C07** CPI gauge + turbulence/variance cards + 5 - 10 min Surge Forecast chart (Recharts)
- [ ] **C08** Multi-Hazard filter chips & severity badges
- [ ] **C09** Interactive HTML5 Canvas Polygon Zone Drawer (`PUT /api/cameras/{id}/zones`)
- [ ] **C10** Simulator Control Panel (`Inject Surge`, `Block Exit`, `Start Fire`, `Reset`)
- [ ] **C11** Incident Timeline & Semantic Search page with redacted snapshots
- [ ] **C12** Incident Commander drawer (VLM summary, provider badge, EN/HI/TA playbook)
- [ ] **C13** Forensics & Reports page (SHA-256 table, `Verify Integrity`, PDF download)
- [ ] **C14** System Telemetry panel (FPS, RTX 2050 VRAM bar, latency ms, API Calls Saved %)
- [ ] **C15** UI polish, loading skeletons, error boundaries, disable mock mode
- [ ] **C16** Dashboard screenshots (`docs/screenshots/`) & 2-min demo walkthrough video
