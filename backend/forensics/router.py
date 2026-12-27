"""
Auto-Mounted Forensics Router (Task B06)
Owner: Prem (Member B, 25% Backend)

Auto-discovered by backend/api/api_server.py via `router = APIRouter(...)`.
Endpoints:
  - GET  /api/forensics/audit?limit=50&camera_id=
  - POST /api/forensics/verify
  - GET  /api/forensics/snapshots/{record_id}
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.alerts.alert_manager import AlertManager
from backend.core.schemas import AuditRecord, AuditVerifyResponse
from backend.forensics.db import AuditLogRow, get_db
from backend.forensics.hash_chain import row_to_audit_record
from backend.forensics.verifier import verify_chain
from backend.telemetry.metrics import MetricsCollector

router = APIRouter(prefix="/api/forensics", tags=["forensics"])

default_alert_manager = AlertManager()
default_metrics_collector = MetricsCollector(persist_every_n=5)
_wired_runner_ids: set[int] = set()


def attach_pipeline_hooks(pipeline_runner: Any) -> None:
    """Idempotently attach AlertManager and MetricsCollector to AdaptivePipelineRunner."""
    rid = id(pipeline_runner)
    if rid in _wired_runner_ids:
        return
    pipeline_runner.register_alert_hook(default_alert_manager.handle_alert_hook)
    pipeline_runner.register_metrics_hook(default_metrics_collector.handle_metrics_hook)
    _wired_runner_ids.add(rid)


def _wire_if_server_loaded() -> None:
    mod = sys.modules.get("backend.api.api_server")
    if mod is not None and hasattr(mod, "pipeline_runner"):
        attach_pipeline_hooks(mod.pipeline_runner)


@router.get("/audit", response_model=List[AuditRecord])
def get_audit_log(
    limit: int = Query(50, ge=1, le=500),
    camera_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
) -> List[AuditRecord]:
    """Return SHA-256 audit log entries ordered newest first."""
    _wire_if_server_loaded()
    q = db.query(AuditLogRow)
    if camera_id:
        q = q.filter(AuditLogRow.camera_id == camera_id)
    rows = q.order_by(AuditLogRow.index.desc()).limit(limit).all()
    return [row_to_audit_record(r) for r in rows]


@router.post("/verify", response_model=AuditVerifyResponse)
def post_verify_chain(db: Session = Depends(get_db)) -> AuditVerifyResponse:
    """Verify full SHA-256 forensic hash chain integrity and snapshot digests."""
    _wire_if_server_loaded()
    return verify_chain(db)


@router.get("/snapshots/{record_id}")
def get_redacted_snapshot(record_id: str, db: Session = Depends(get_db)) -> FileResponse:
    """Serve ONLY the redacted (blurred) JPEG snapshot linked to an audit record."""
    row = db.query(AuditLogRow).filter(AuditLogRow.record_id == record_id).first()
    if row is None or not row.redacted_snapshot_path:
        raise HTTPException(status_code=404, detail="Snapshot not found")

    snap_path = Path(row.redacted_snapshot_path).resolve()
    if snap_path.suffix.lower() not in (".jpg", ".jpeg") or not snap_path.is_file():
        raise HTTPException(status_code=404, detail="Snapshot image unavailable")

    return FileResponse(path=str(snap_path), media_type="image/jpeg", filename=snap_path.name)
