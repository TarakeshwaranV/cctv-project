"""FastAPI router for PDF/CSV/JSON Audit Reports & Video History."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response

from backend.core.database import VideoAnalysisRow, get_session
from backend.forensics.vault import forensic_vault
from backend.reporting.pdf_generator import generate_incident_pdf, generate_video_audit_pdf
from backend.video_processing.clip_recorder import extract_event_clip_from_video

router = APIRouter(tags=["reporting"])

_PROCESSED_DIR = Path(__file__).resolve().parents[2] / "data" / "processed"


def _load_video_result(video_id: str) -> tuple[str, Dict[str, Any]]:
    try:
        cid = str(uuid.UUID(video_id))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=404, detail="Video not found")
    p = _PROCESSED_DIR / cid / "result.json"
    if not p.is_file():
        raise HTTPException(status_code=404, detail="Video analysis result not found")
    with p.open("r", encoding="utf-8") as f:
        return cid, json.load(f)


@router.get("/api/reports/{incident_id}/pdf")
async def get_incident_report_pdf(incident_id: str) -> Response:
    row = forensic_vault.get_record(incident_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Incident record not found")
    snap = forensic_vault.get_snapshot_file(row.record_id)
    rec = {
        "record_id": row.record_id,
        "alert_id": row.alert_id,
        "camera_id": row.camera_id,
        "hazard_type": row.hazard_type,
        "severity": row.severity,
        "timestamp_utc": row.timestamp_utc,
        "record_hash": row.record_hash,
        "prev_hash": row.prev_hash,
        "frame_digest_sha256": row.frame_digest_sha256,
        "metadata_json": row.metadata_json,
    }
    pdf = generate_incident_pdf(rec, snapshot_path=snap)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{row.record_id}-report.pdf"'},
    )


@router.get("/api/videos")
async def list_video_analyses(limit: int = Query(50, ge=1, le=200)) -> List[Dict[str, Any]]:
    """List analyzed video history (newest first)."""
    items: List[Dict[str, Any]] = []
    try:
        with get_session() as session:
            rows = (
                session.query(VideoAnalysisRow)
                .order_by(VideoAnalysisRow.created_at_utc.desc())
                .limit(limit)
                .all()
            )
            for r in rows:
                items.append({
                    "video_id": r.video_id,
                    "filename": r.filename,
                    "status": r.status,
                    "duration_seconds": r.duration_seconds,
                    "fps": r.fps,
                    "processed_frames": r.processed_frames,
                    "total_frames": r.total_frames,
                    "peak_people_count": r.peak_people_count,
                    "peak_density_per_m2": r.peak_density_per_m2,
                    "max_cpi": r.max_cpi,
                    "event_count": r.event_count,
                    "alert_count": r.alert_count,
                    "hazard_types": json.loads(r.hazard_types_json or "[]"),
                    "analysis_mode": r.analysis_mode,
                    "created_at_utc": r.created_at_utc,
                    "annotated_video_url": f"/api/videos/{r.video_id}/annotated",
                    "source_video_url": f"/api/videos/{r.video_id}/source",
                    "report_pdf_url": f"/api/videos/{r.video_id}/report/pdf",
                    "report_csv_url": f"/api/videos/{r.video_id}/report/csv",
                    "report_json_url": f"/api/videos/{r.video_id}/report/json",
                })
    except Exception:
        pass
    if not items and _PROCESSED_DIR.is_dir():
        for d in sorted(_PROCESSED_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
            rp = d / "result.json"
            if not rp.is_file():
                continue
            try:
                data = json.loads(rp.read_text(encoding="utf-8"))
                sm = data.get("summary_metrics") or {}
                items.append({
                    "video_id": data.get("video_id", d.name),
                    "filename": data.get("filename", d.name),
                    "status": data.get("status", "completed"),
                    "duration_seconds": data.get("duration_seconds", 0.0),
                    "max_cpi": sm.get("max_cpi", 0.0),
                    "peak_people_count": sm.get("peak_people_count", 0),
                    "event_count": len(data.get("events", [])),
                    "alert_count": sm.get("alert_count", 0),
                    "hazard_types": sm.get("hazard_types", []),
                    "annotated_video_url": f"/api/videos/{d.name}/annotated",
                    "source_video_url": f"/api/videos/{d.name}/source",
                    "report_pdf_url": f"/api/videos/{d.name}/report/pdf",
                })
            except Exception:
                continue
    return items


@router.get("/api/videos/{video_id}/events")
async def get_video_events(video_id: str) -> Dict[str, Any]:
    cid, data = _load_video_result(video_id)
    events = data.get("events", [])
    return {
        "video_id": cid,
        "filename": data.get("filename"),
        "event_count": len(events),
        "events": events,
    }


@router.get("/api/videos/{video_id}/events/{event_id}/clip")
async def get_video_event_clip(
    video_id: str,
    event_id: str,
    pre_seconds: float = Query(10.0, ge=1.0, le=60.0),
    post_seconds: float = Query(10.0, ge=1.0, le=60.0),
) -> FileResponse:
    """Extract (on demand) & stream a 20s H.264 clip (10s pre + 10s post) around an audit event."""
    cid, data = _load_video_result(video_id)
    ev = next((e for e in (data.get("events") or []) if e.get("event_id") == event_id), None)
    if ev is None:
        raise HTTPException(status_code=404, detail="Event not found")

    ann_path = _PROCESSED_DIR / cid / "annotated.mp4"
    if not ann_path.is_file():
        raise HTTPException(status_code=404, detail="Annotated video not available")

    safe_eid = "".join(ch for ch in event_id if ch.isalnum() or ch in ("-", "_"))
    clip_path = _PROCESSED_DIR / cid / "clips" / f"{safe_eid}.mp4"
    if not clip_path.is_file():
        center = float(ev.get("peak_at_sec", ev.get("first_indication_sec", 0.0)))
        ok = await asyncio.to_thread(
            extract_event_clip_from_video,
            str(ann_path),
            str(clip_path),
            center,
            pre_seconds,
            post_seconds,
        )
        if not ok:
            raise HTTPException(status_code=500, detail="Could not extract event video clip")

    return FileResponse(str(clip_path), media_type="video/mp4", filename=f"{cid[:8]}-{safe_eid}.mp4")


@router.get("/api/videos/{video_id}/report/pdf")
async def get_video_report_pdf(video_id: str) -> Response:
    cid, data = _load_video_result(video_id)
    frames_dir = _PROCESSED_DIR / cid / "frames"
    pdf_bytes = generate_video_audit_pdf(data, frames_dir)
    safe_name = f"audit-{cid[:8]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.get("/api/videos/{video_id}/report/csv")
async def get_video_report_csv(
    video_id: str,
    table: str = Query("frames", pattern="^(frames|events)$"),
) -> Response:
    cid, data = _load_video_result(video_id)
    buf = io.StringIO()
    writer = csv.writer(buf)

    if table == "events":
        writer.writerow([
            "analysis_id", "event_id", "hazard_type", "status",
            "first_indication_time", "first_indication_sec", "peak_at_sec", "ended_at_sec",
            "duration_sec", "frame_hits", "severity", "severity_score", "confidence",
            "cpi_at_peak", "people_count_at_peak", "evidence_urls", "summary",
        ])
        for ev in data.get("events", []):
            ev_urls = "|".join((ev.get("evidence") or {}).get("all_urls", []))
            writer.writerow([
                cid, ev.get("event_id"), ev.get("hazard_type"), ev.get("status"),
                ev.get("first_indication_time"), ev.get("first_indication_sec"),
                ev.get("peak_at_sec"), ev.get("ended_at_sec"),
                ev.get("duration_sec"), ev.get("frame_hits"),
                ev.get("severity"), ev.get("severity_score"), ev.get("confidence"),
                ev.get("cpi_at_peak"), ev.get("people_count_at_peak"),
                ev_urls, ev.get("summary"),
            ])
        fname = f"audit-{cid[:8]}-events.csv"
    else:
        writer.writerow([
            "analysis_id", "frame_index", "video_time_ms", "timestamp",
            "people_count_estimate", "bag_count", "vehicle_count",
            "density_estimate_per_m2", "cpi_score", "cpi_severity",
            "analyzed", "hazards", "evidence_frame_url",
        ])
        for fr in data.get("timeline", []):
            hazards = "|".join(str(a.get("hazard_type", "")) for a in (fr.get("alerts") or []))
            writer.writerow([
                cid,
                fr.get("frame_index"),
                int(round(float(fr.get("timestamp_sec", 0.0)) * 1000)),
                fr.get("timestamp"),
                fr.get("people_count"),
                fr.get("bag_count"),
                fr.get("vehicle_count"),
                fr.get("density_rho_per_m2"),
                fr.get("cpi_score"),
                fr.get("risk_level"),
                fr.get("analyzed", True),
                hazards,
                fr.get("frame_url", ""),
            ])
        fname = f"audit-{cid[:8]}-frames.csv"

    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/api/videos/{video_id}/report/json")
async def get_video_report_json(video_id: str) -> JSONResponse:
    cid, data = _load_video_result(video_id)
    return JSONResponse(
        content=data,
        headers={"Content-Disposition": f'attachment; filename="audit-{cid[:8]}.json"'},
    )
