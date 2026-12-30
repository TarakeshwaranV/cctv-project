"""SHA-256 Forensic Evidence Vault (Exact Gate G1 Contract).

Chain formula:
    H_n = SHA-256(H_{n-1} || SHA-256(frame_red_bytes) || canonical_json(meta) || UTC_ISO)
    Genesis hash H_0 = "0" * 64
    canonical_json = json.dumps(meta, sort_keys=True, separators=(",", ":"))
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from pathlib import Path
from typing import List, Optional

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.database import AuditRecordRow, get_session
from backend.core.schemas import (
    AlertEvent,
    AuditRecord,
    AuditVerifyResponse,
    HazardType,
    Severity,
    utc_now_iso,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SNAPSHOT_DIR = _REPO_ROOT / "data" / "forensics" / "snapshots"


def canonical_json(meta: dict) -> str:
    return json.dumps(meta, sort_keys=True, separators=(",", ":"), default=str)


def compute_record_hash(prev_hash: str, frame_digest_sha256: str, metadata_json: str, timestamp_utc: str) -> str:
    payload = f"{prev_hash}{frame_digest_sha256}{metadata_json}{timestamp_utc}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class ForensicVault:
    """Thread-safe SQLite-backed SHA-256 hash-chained evidence vault."""

    def __init__(self, snapshot_dir: Optional[Path] = None):
        self.snapshot_dir = snapshot_dir or _SNAPSHOT_DIR
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self.genesis_hash = get_settings().genesis_hash
        self._lock = threading.Lock()

    def append(self, event: AlertEvent, frame_red: Optional[np.ndarray] = None) -> AuditRecord:
        with self._lock:
            ts = event.timestamp_utc or utc_now_iso()
            record_id = f"rec-{uuid.uuid4().hex[:12]}"

            snap_path_rel: Optional[str] = None
            frame_bytes = b""
            if frame_red is not None and frame_red.size > 0:
                ok, buf = cv2.imencode(".jpg", frame_red, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if ok:
                    frame_bytes = buf.tobytes()
                    snap_file = self.snapshot_dir / f"{record_id}.jpg"
                    snap_file.write_bytes(frame_bytes)
                    snap_path_rel = f"/api/forensics/snapshots/{record_id}"
            frame_digest = hashlib.sha256(frame_bytes).hexdigest()

            meta = {
                "alert_id": event.alert_id,
                "camera_id": event.camera_id,
                "hazard_type": event.hazard_type.value,
                "severity": event.severity.value,
                "confidence": round(float(event.confidence), 4),
                "cpi_score": round(float(event.cpi_score), 2),
                "zone_id": event.zone_id,
                "summary": event.summary,
            }
            meta_json = canonical_json(meta)

            with get_session() as session:
                last = (
                    session.query(AuditRecordRow)
                    .order_by(AuditRecordRow.index.desc())
                    .first()
                )
                next_idx = (last.index + 1) if last else 0
                prev_hash = last.record_hash if last else self.genesis_hash
                rec_hash = compute_record_hash(prev_hash, frame_digest, meta_json, ts)

                row = AuditRecordRow(
                    index=next_idx,
                    record_id=record_id,
                    alert_id=event.alert_id,
                    camera_id=event.camera_id,
                    hazard_type=event.hazard_type.value,
                    severity=event.severity.value,
                    timestamp_utc=ts,
                    prev_hash=prev_hash,
                    frame_digest_sha256=frame_digest,
                    metadata_json=meta_json,
                    record_hash=rec_hash,
                    redacted_snapshot_path=snap_path_rel,
                )
                session.add(row)
                session.commit()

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

    def list_records(self, limit: int = 50, camera_id: Optional[str] = None) -> List[AuditRecord]:
        with get_session() as session:
            q = session.query(AuditRecordRow)
            if camera_id:
                q = q.filter(AuditRecordRow.camera_id == camera_id)
            rows = q.order_by(AuditRecordRow.index.desc()).limit(limit).all()
            return [
                AuditRecord(
                    index=r.index,
                    record_id=r.record_id,
                    alert_id=r.alert_id,
                    camera_id=r.camera_id,
                    hazard_type=HazardType(r.hazard_type),
                    severity=Severity(r.severity),
                    timestamp_utc=r.timestamp_utc,
                    prev_hash=r.prev_hash,
                    frame_digest_sha256=r.frame_digest_sha256,
                    metadata_json=r.metadata_json,
                    record_hash=r.record_hash,
                    redacted_snapshot_path=r.redacted_snapshot_path,
                )
                for r in rows
            ]

    def get_record(self, record_id_or_alert_id: str) -> Optional[AuditRecordRow]:
        with get_session() as session:
            row = (
                session.query(AuditRecordRow)
                .filter(
                    (AuditRecordRow.record_id == record_id_or_alert_id)
                    | (AuditRecordRow.alert_id == record_id_or_alert_id)
                )
                .first()
            )
            return row

    def get_snapshot_file(self, record_id: str) -> Optional[Path]:
        if not record_id or "/" in record_id or "\\" in record_id or ".." in record_id:
            return None
        p = self.snapshot_dir / f"{record_id}.jpg"
        return p if p.is_file() else None

    def verify_chain(self) -> AuditVerifyResponse:
        with self._lock:
            with get_session() as session:
                rows = session.query(AuditRecordRow).order_by(AuditRecordRow.index.asc()).all()
                expected_prev = self.genesis_hash
                for r in rows:
                    if r.prev_hash != expected_prev:
                        return AuditVerifyResponse(
                            valid=False,
                            checked_records=len(rows),
                            broken_index=r.index,
                            broken_record_id=r.record_id,
                            message=f"Hash chain link broken at index {r.index} ({r.record_id}).",
                        )
                    recomputed = compute_record_hash(
                        r.prev_hash, r.frame_digest_sha256, r.metadata_json, r.timestamp_utc
                    )
                    if recomputed != r.record_hash:
                        return AuditVerifyResponse(
                            valid=False,
                            checked_records=len(rows),
                            broken_index=r.index,
                            broken_record_id=r.record_id,
                            message=f"Record digest mismatch at index {r.index} ({r.record_id}).",
                        )
                    expected_prev = r.record_hash

                return AuditVerifyResponse(
                    valid=True,
                    checked_records=len(rows),
                    message=(
                        f"SHA-256 hash chain verified across {len(rows)} record(s)."
                        if rows
                        else "Audit chain is empty (genesis state verified)."
                    ),
                )


forensic_vault = ForensicVault()
