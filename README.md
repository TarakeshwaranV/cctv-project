# WatchAI CCTV Demo

WatchAI is a local CCTV video-analysis demo. Upload a recorded video from the
Watch operations console and the FastAPI backend analyzes every readable frame.
The result includes an annotated MP4, a frame-by-frame people/density/CPI
timeline, peak metrics, and any detected hazard warnings.

This project is intended for local demos, not production deployment. Model
outputs and hazard warnings are experimental and should not be used as the sole
basis for safety decisions.

## What works

- The static WatchAI website is served by Vite. Its current entry pages are the
  landing page, sign-in page, Watch — Minimal Operations Console, and the
  Analysis Audit Report.
- The console accepts local MP4, MOV, and AVI videos up to 200 MB.
- Uploads are queued and processed locally by the FastAPI backend. The backend
  writes an annotated MP4 and a JSON result with a timeline entry for each
  processed frame.
- The console shows analysis status, processed-frame progress, peak people
  count, peak density, maximum CPI, hazard warnings, a CPI curve, and annotated
  video playback/download.
- Zones, live-camera, pressure, and incident views remain in the console.
  Camera and zone content is still demo UI; the video-upload analysis flow is
  the currently wired end-to-end feature.

## Requirements

- Windows 10/11
- Python 3.12 recommended (OpenCV and NumPy wheels may not be available for
  every newer Python version)
- Node.js 18+ and npm
- Optional NVIDIA GPU and compatible CUDA setup for GPU inference

## Setup

From the repository root, create and activate a virtual environment and install
the Python dependencies:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Install the website dependencies:

```powershell
npm --prefix frontend/web install
```

The backend reads optional settings from `.env`. To start with the checked-in
example:

```powershell
Copy-Item .env.example .env
```

Keep real API keys and local credentials in `.env`; do not commit them.

## Run locally

Open two PowerShell terminals at the repository root.

Terminal 1 — API:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.api.api_server:app --host 127.0.0.1 --port 8000 --reload
```

Terminal 2 — website:

```powershell
npm --prefix frontend/web run dev
```

Open the Watch console:

```text
http://localhost:5173/screens/command-atelier/CommandAtelier.html
```

The audit report screen is at
`http://localhost:5173/screens/audit-report/AuditReport.html`; the console's
Audit tab and Audit Report button open this screen. After an upload is queued,
the console remembers its ID and the report loads that video's persisted
analysis result. While processing, the report shows progress and refreshes
until frame metrics and hazard events are ready.

The report's PDF action opens the browser print dialog, Spreadsheet exports the
per-frame timeline as CSV, and Annotated Video downloads the processed MP4.
The demo has no cryptographic audit-signature service, so the report explicitly
labels its output as unsigned.

The root website URL redirects to the landing page. The `/screens/command-atelier/CommandAtelier.html` path is an alias for the imported
`screens/command-minimal/CommandMinimal.html` screen.

Check backend readiness at `http://localhost:8000/health`. Interactive API
documentation is at `http://localhost:8000/docs`.

## Video demo flow

1. In the Watch console, choose a local video in the upload control.
2. The browser uploads it to `POST /api/videos/upload`.
3. The console polls `GET /api/videos/{video_id}` for status and progress.
4. On completion, it displays the summary, hazard list, CPI curve, and
   annotated video. Use the export control to download the MP4.

Useful API routes:

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Backend health and runtime status |
| `POST` | `/api/videos/upload` | Queue a video (`multipart/form-data`, field `file`) |
| `GET` | `/api/videos/{video_id}` | Read queued/running/completed/error status and result |
| `GET` | `/api/videos/{video_id}/annotated` | Download the annotated MP4 |
| `GET` | `/api/videos/{video_id}/preview` | Stream a redacted preview while processing |
| `GET` | `/api/videos/{video_id}/frames/{filename}` | Fetch an available annotated preview frame |

Completed results include `processed_frames`, `total_frames`, `timeline`,
`alerts`, `annotated_video_url`, and `summary_metrics` (peak people count,
maximum CPI, peak density, alert count, and hazard types). The uploaded source
is stored under `data/uploads/`; processed results are stored under
`data/processed/<video_id>/`, including `annotated.mp4` and `result.json`.
These local demo files are not meant to be public-hosted.

Other API features, including camera registration and stream endpoints, are
available in the OpenAPI docs. The camera and zone panels in the current
console have not been integrated into the upload workflow.

## Build and tests

Create a static production build:

```powershell
npm --prefix frontend/web run build
```

Run the focused video-upload tests:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_video_upload.py -q
```

## Project map

```text
backend/
  api/api_server.py              FastAPI routes and per-frame video analysis
  video_processing/video_loader.py  Upload storage and size validation
frontend/web/
  package.json                   Vite scripts and dependency manifest
  vite.config.ts                 Static screen and asset routes
screens/
  landing/Landing.html           WatchAI landing page
  auth/Login.html                Sign-in page
  audit-report/AuditReport.html  Stitch analysis audit report screen
  command-minimal/
    CommandMinimal.html          Watch operations console
    demo.js                      Video upload, status, metrics, and playback UI
tests/
  test_video_upload.py           Upload, processing, and annotated download tests
data/
  uploads/                       Local uploaded demo videos (generated)
  processed/                     Per-video output and result JSON (generated)
```

The former React dashboard is not used by the current website. The separate
legacy Streamlit prototype, if present, is also not part of the Vite website.
