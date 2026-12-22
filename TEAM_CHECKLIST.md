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
| **Prem** | **25% Backend** | `feat/backend-forensics` | **Day 3 — NOW READY (after G1)** (Zero GPU needed!) |
| **Harsha** | **100% Frontend** | `feat/frontend` | **Day 3 — NOW READY (after G1)** (Mock-first against `sample_events.json`) |

---

## 1. TarakeshwaranV (75% Backend) — `feat/backend-core`
- [x] **A01** Set up `.gitignore` (datasets blocked), `.env.example`, folder scaffold & branches
- [x] **A02** Freeze shared Pydantic v2 models (`backend/core/schemas.py`, `backend/core/config.py`)
- [x] **A03** Publish `docs/api_contract.md` + `docs/mock_payloads/sample_events.json`
- [x] **A04** Upgrade `requirements.txt` for RTX 2050 FP16 stack
- [ ] **A05** Collect videos into `data/datasets/01–08/` (see `data/DATA_COLLECTION_GUIDE.md`)
- [ ] **A06** Build unified `CameraManager` (MP4 loop, Webcam, RTSP/IP phone cam, HLS, Simulator)
- [ ] **A07** Edge Privacy Gate (`backend/privacy/pii_redactor.py`: face & plate blur pre-storage/pre-API)
- [ ] **A08** YOLOv8n (FP16) + ByteTrack persistent tracking (`backend/detection/yolo_tracker.py`)
- [ ] **A09** Expose `/api/cameras/*` MJPEG stream + `/ws/events` broadcaster (Gate G2)
- [ ] **A10** Mod 1: Farnebäck optical flow + turbulence `tau_flow` (`optical_flow.py`)
- [ ] **A11** Mod 1: `CPI(t)` engine + surge forecast `S_hat(t+dt)` + heatmap (`cpi_engine.py`, `surge_forecast.py`)
- [ ] **A12** Mod 2: Fire & early smoke + `k`-of-`N` persistence filter (`fire_smoke.py`)
- [ ] **A13** Mod 2: Fall & immobility via YOLO-Pose + torso angle + aspect ratio + `T_fall` (`fall_detector.py`)
- [ ] **A14** Mod 2: Polygon blocked-exit & restricted-entry monitor (`blocked_exit.py`)
- [ ] **A15** Mod 2: Toggleable waterlogging & unattended item detector (`flood_bag.py`)
- [ ] **A16** Mod 4: Cross-camera spillover & anonymous color/body correlation (`spillover.py`)
- [ ] **A17** Mod 5: Event-triggered VLM router: Groq -> Gemini -> Offline (`vlm_router.py`)
- [ ] **A18** Mod 5: Semantic timeline search (`semantic_search.py`)
- [ ] **A19** Wire Prem's DB, SHA-256 chain, AlertManager, Playbooks, Simulator & Telemetry
- [ ] **A20** RTX 2050 FP16 adaptive frame-skip tuning & 2-camera VRAM benchmark
- [ ] **A21** End-to-end demo check, tag `v1.0` & merge `dev -> main`

## 2. Prem (25% Backend) — `feat/backend-forensics`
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

## 3. Harsha (100% Frontend) — `feat/frontend`
- [ ] **C01** Scaffold React 18 + Vite + TypeScript + Tailwind CSS dark ops dashboard in `frontend/`
- [ ] **C02** Typed API client (`client.ts`) + `VITE_USE_MOCK=true` reading `docs/mock_payloads/sample_events.json`
- [ ] **C03** App Shell: sidebar nav, top status bar (GPU / WS / API provider pill)
- [ ] **C04** Camera Manager modal (MP4, Webcam, Phone RTSP/IP, HLS, Simulator)
- [ ] **C05** Multi-Camera Live Grid (1/2/4 tiles) + privacy blur toggle
- [ ] **C06** WebSocket `/ws/events` live alert feed + audio toggle (connect at Gate G2)
- [ ] **C07** CPI gauge + turbulence/variance cards + 5–10 min Surge Forecast chart (Recharts)
- [ ] **C08** Multi-Hazard filter chips & severity badges
- [ ] **C09** Interactive HTML5 Canvas Polygon Zone Drawer (`PUT /api/cameras/{id}/zones`)
- [ ] **C10** Simulator Control Panel (`Inject Surge`, `Block Exit`, `Start Fire`, `Reset`)
- [ ] **C11** Incident Timeline & Semantic Search page with redacted snapshots
- [ ] **C12** Incident Commander drawer (VLM summary, provider badge, EN/HI/TA playbook)
- [ ] **C13** Forensics & Reports page (SHA-256 table, `Verify Integrity`, PDF download)
- [ ] **C14** System Telemetry panel (FPS, RTX 2050 VRAM bar, latency ms, API Calls Saved %)
- [ ] **C15** UI polish, loading skeletons, error boundaries, disable mock mode
- [ ] **C16** Dashboard screenshots (`docs/screenshots/`) & 2-min demo walkthrough video
