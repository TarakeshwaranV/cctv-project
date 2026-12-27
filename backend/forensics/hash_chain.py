"""
SHA-256 Forensic Hash Chain (Task B04)
Owner: Prem (Member B, 25% Backend)

Locked Canonical Formula (matches docs/api_contract.md & Handoff Guide Page 2):
    H_0 = '0' * 64  (Settings.genesis_hash)
    frame_digest = sha256(redacted_jpg_bytes) or '' if no snapshot
    canonical_meta = json.dumps(meta_dict, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    H_n = sha256(f"{H_prev}|{frame_digest}|{canonical_meta}|{timestamp_utc}".encode("utf-8")).hexdigest()
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

import cv2
import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, AuditRecord, HazardType, Severity, utc_now_iso
from backend.forensics.db import AlertRow, AuditLogRow, IncidentRow

_append_lock = threading.Lock()
DEFAULT_SNAPSHOTS_DIR = Path("data") / "snapshots"


def compute_file_sha256(path: Optional[str | Path]) -> str:
    """Return hex SHA-256 digest of a file's raw bytes, or '' if no path given."""
    if not path:
        return ""
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest()


def canonicalize_meta(meta_dict: Dict[str, Any]) -> str:
    """Deterministic compact JSON serialization used inside the hash formula."""
    return json.dumps(meta_dict, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_record_hash(
    prev_hash: str,
    frame_digest_sha256: str,
    canonical_meta: str,
    timestamp_utc: str,
) -> str:
    """Compute H_n using the locked SHA-256 chain formula."""
    payload = f"{prev_hash}|{frame_digest_sha256}|{canonical_meta}|{timestamp_utc}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_meta_dict(event: AlertEvent) -> Dict[str, Any]:
    """Extract immutable event metadata included in the canonical hash."""
    return {
        "alert_id": event.alert_id,
        "incident_id": event.incident_id,
        "camera_id": event.camera_id,
        "linked_camera_id": event.linked_camera_id,
        "hazard_type": event.hazard_type.value if isinstance(event.hazard_type, HazardType) else str(event.hazard_type),
        "severity": event.severity.value if isinstance(event.severity, Severity) else str(event.severity),
        "confidence": round(float(event.confidence), 6),
        "cpi_score": round(float(event.cpi_score), 4),
        "persistence_hits": int(event.persistence_hits),
        "persistence_window": int(event.persistence_window),
        "zone_id": event.zone_id,
        "summary": event.summary,
        "metadata": event.metadata or {},
    }


def save_redacted_snapshot(
    frame_red: np.ndarray,
    alert_id: str,
    snapshots_dir: Optional[Path] = None,
    quality: int = 85,
) -> str:
    """Persist an already-blurred/redacted frame as a JPEG under data/snapshots/."""
    target_dir = Path(snapshots_dir) if snapshots_dir is not None else DEFAULT_SNAPSHOTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_id = "".join(ch for ch in alert_id if ch.isalnum() or ch in ("-", "_")) or uuid.uuid4().hex[:12]
    out_path = target_dir / f"{safe_id}_red.jpg"
    ok, buf = cv2.imencode(".jpg", frame_red, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError(f"Failed to JPEG-encode redacted snapshot for alert {alert_id}")
    out_path.write_bytes(buf.tobytes())
    return str(out_path).replace("\\", "/")


def row_to_audit_record(row: AuditLogRow) -> AuditRecord:
    return AuditRecord(
        index=row.index,
        record_id=row.record_id,
        alert_id=row.alert_id,
        camera_id=row.camera_id,
        hazard_type=HazardType(row.hazard_type),
        severity=Severity(row.severity),
        timestamp_utc=row.timestamp_utc,
        prev_hash=row.prev_hash,
        frame_digest_sha256=row.frame_digest_sha256,
        metadata_json=row.metadata_json,
        record_hash=row.record_hash,
        redacted_snapshot_path=row.redacted_snapshot_path,
    )


def _upsert_incident_and_alert(db: Session, event: AlertEvent, snapshot_path: Optional[str]) -> None:
    """Keep alerts & incidents tables in sync so PDF reports can query them."""
    hz_val = event.hazard_type.value if isinstance(event.hazard_type, HazardType) else str(event.hazard_type)
    sev_val = event.severity.value if isinstance(event.severity, Severity) else str(event.severity)

    if event.incident_id:
        inc = db.get(IncidentRow, event.incident_id)
        if inc is None:
            inc = IncidentRow(
                incident_id=event.incident_id,
                camera_id=event.camera_id,
                title=f"{hz_val.replace('_', ' ').title()} at {event.camera_id}",
                hazard_type=hz_val,
                severity=sev_val,
                status="open",
                started_at_utc=event.timestamp_utc,
                ended_at_utc=event.timestamp_utc,
                peak_cpi=float(event.cpi_score),
                summary=event.summary,
            )
            db.add(inc)
        else:
            inc.ended_at_utc = max(inc.ended_at_utc or event.timestamp_utc, event.timestamp_utc)
            inc.peak_cpi = max(float(inc.peak_cpi or 0.0), float(event.cpi_score))
            sev_rank = {"INFO": 0, "WARN": 1, "HIGH": 2, "CRITICAL": 3}
            if sev_rank.get(sev_val, 0) > sev_rank.get(inc.severity, 0):
                inc.severity = sev_val

    existing_alert = db.get(AlertRow, event.alert_id)
    if existing_alert is None:
        alert_row = AlertRow(
            alert_id=event.alert_id,
            incident_id=event.incident_id,
            camera_id=event.camera_id,
            linked_camera_id=event.linked_camera_id,
            hazard_type=hz_val,
            severity=sev_val,
            confidence=float(event.confidence),
            timestamp_utc=event.timestamp_utc,
            cpi_score=float(event.cpi_score),
            persistence_hits=int(event.persistence_hits),
            persistence_window=int(event.persistence_window),
            zone_id=event.zone_id,
            summary=event.summary,
            boxes_json=json.dumps([b.model_dump() for b in event.boxes], separators=(",", ":")),
            redacted_snapshot_path=snapshot_path,
            metadata_json=canonicalize_meta(event.metadata or {}),
        )
        db.add(alert_row)
    elif snapshot_path and not existing_alert.redacted_snapshot_path:
        existing_alert.redacted_snapshot_path = snapshot_path


def append_audit_record(
    db: Session,
    event: AlertEvent,
    redacted_snapshot_path: Optional[str] = None,
    record_id: Optional[str] = None,
    genesis_hash: Optional[str] = None,
) -> AuditRecord:
    """Append a tamper-evident SHA-256 record to audit_log and persist the alert."""
    settings = get_settings()
    g_hash = genesis_hash or settings.genesis_hash
    snap_path = redacted_snapshot_path if redacted_snapshot_path is not None else event.redacted_snapshot_path
    if snap_path:
        snap_path = str(snap_path).replace("\\", "/")

    frame_digest = compute_file_sha256(snap_path) if snap_path else ""
    meta_dict = build_meta_dict(event)
    canonical_meta = canonicalize_meta(meta_dict)
    timestamp_utc = event.timestamp_utc or utc_now_iso()
    rec_id = record_id or f"aud-{uuid.uuid4().hex[:12]}"

    with _append_lock:
        max_idx = db.query(func.max(AuditLogRow.index)).scalar()
        if max_idx is None:
            next_idx = 0
            prev_hash = g_hash
        else:
            last_row = db.get(AuditLogRow, int(max_idx))
            next_idx = int(max_idx) + 1
            prev_hash = last_row.record_hash if last_row is not None else g_hash

        record_hash = compute_record_hash(prev_hash, frame_digest, canonical_meta, timestamp_utc)

        _upsert_incident_and_alert(db, event, snap_path)

        row = AuditLogRow(
            index=next_idx,
            record_id=rec_id,
            alert_id=event.alert_id,
            camera_id=event.camera_id,
            hazard_type=event.hazard_type.value if isinstance(event.hazard_type, HazardType) else str(event.hazard_type),
            severity=event.severity.value if isinstance(event.severity, Severity) else str(event.severity),
            timestamp_utc=timestamp_utc,
            prev_hash=prev_hash,
            frame_digest_sha256=frame_digest,
            metadata_json=canonical_meta,
            record_hash=record_hash,
            redacted_snapshot_path=snap_path,
        )
        db.add(row)
        db.commit()
        db.refresh(row)

    return row_to_audit_record(row)
