"""FastAPI router for SHA-256 forensic audit vault & 20s pre/post incident video clips."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from backend.core.schemas import AuditRecord, AuditVerifyResponse
from backend.forensics.vault import forensic_vault
from backend.video_processing.clip_recorder import clip_recorder

router = APIRouter(prefix="/api/forensics", tags=["forensics"])


@router.get("/audit", response_model=List[AuditRecord])
async def list_audit_records(
    limit: int = Query(50, ge=1, le=500),
    camera_id: Optional[str] = Query(None),
) -> List[AuditRecord]:
    return forensic_vault.list_records(limit=limit, camera_id=camera_id)


@router.post("/verify", response_model=AuditVerifyResponse)
async def verify_audit_chain() -> AuditVerifyResponse:
    return forensic_vault.verify_chain()


@router.get("/snapshots/{record_id}")
async def get_redacted_snapshot(record_id: str) -> FileResponse:
    snap = forensic_vault.get_snapshot_file(record_id)
    if snap is None:
        raise HTTPException(status_code=404, detail="Redacted snapshot not found")
    return FileResponse(str(snap), media_type="image/jpeg")


@router.get("/clips")
async def list_incident_clips(
    limit: int = Query(50, ge=1, le=200),
    camera_id: Optional[str] = Query(None),
) -> List[Dict[str, Any]]:
    """List recorded 20s (10s pre / 10s post) H.264 incident video clips."""
    return clip_recorder.list_clips(camera_id=camera_id, limit=limit)


@router.get("/clips/{clip_id}")
async def get_incident_clip_metadata(clip_id: str) -> Dict[str, Any]:
    row = clip_recorder.get_clip_row(clip_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Incident clip not found")
    return row


@router.get("/clips/{clip_id}/video")
async def get_incident_clip_video(clip_id: str) -> FileResponse:
    """Stream or download the browser-playable H.264 pre/post incident video clip."""
    clip_file = clip_recorder.get_clip_file(clip_id)
    if clip_file is None:
        row = clip_recorder.get_clip_row(clip_id)
        if row is not None and row.get("status") in ("recording", "encoding"):
            raise HTTPException(status_code=202, detail=f"Clip is still {row['status']}; retry shortly")
        raise HTTPException(status_code=404, detail="Incident clip video not found")
    return FileResponse(str(clip_file), media_type="video/mp4", filename=f"{clip_id}.mp4")
