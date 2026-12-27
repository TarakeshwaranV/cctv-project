"""
Auto-Mounted Reporting Router (Task B11)
Owner: Prem (Member B, 25% Backend)

Auto-discovered by backend/api/api_server.py via `router = APIRouter(...)`.
Endpoint:
  - GET /api/reports/{incident_id}/pdf -> downloadable application/pdf bytes
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from backend.forensics.db import get_db
from backend.reporting.pdf_report import generate_incident_pdf

router = APIRouter(prefix="/api/reports", tags=["reporting"])


@router.get("/{incident_id}/pdf")
def download_incident_pdf(incident_id: str, db: Session = Depends(get_db)) -> Response:
    """Generate and stream a downloadable After-Action Incident PDF report."""
    pdf_bytes = generate_incident_pdf(db, incident_id)
    safe_name = "".join(ch for ch in incident_id if ch.isalnum() or ch in ("-", "_")) or "incident"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="report_{safe_name}.pdf"'},
    )
