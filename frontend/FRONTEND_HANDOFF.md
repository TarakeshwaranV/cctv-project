# Frontend Handoff — Harsha (100% Frontend)

**Branch:** `feat/frontend`  
**When to Start:** Immediately after **Gate G1** (now! `backend/core/schemas.py`, `docs/api_contract.md`, and `docs/mock_payloads/sample_events.json` are ready).

## Stack
- React 18 + Vite + TypeScript + Tailwind CSS
- Recharts (CPI gauge & 5–10 min Surge Forecast line chart)
- Lucide Icons + HTML5 Canvas (interactive polygon zone drawer)

## Setup Note
- The legacy Streamlit prototype (`frontend/frontend_app.py`) is kept only as reference from `upstream`.
- Scaffold your Vite app inside `frontend/` (or `frontend/web/` if keeping `frontend_app.py` untouched) using mock mode (`VITE_USE_MOCK=true`) against `docs/mock_payloads/sample_events.json`.
- At **Gate G2 (Day 10)**, flip `VITE_USE_MOCK=false` and connect to `http://localhost:8000` + `ws://localhost:8000/ws/events`.

## Stitch Screens
- Run the web app with `npm --prefix frontend/web run dev`.
- `/` opens the exported landing screen; `/screens/auth/Login.html` and `/screens/command-atelier/CommandAtelier.html` open the other Stitch screens.
- The boxed unattended-object and crowd-spillover images are served from `/images/`.
- All six interactive walkthrough stage images are served locally from `/images/`.
- Landing-page login actions open the operator login screen.
- The existing React operations dashboard remains available at `/ops`.
