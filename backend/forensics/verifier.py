"""
SHA-256 Forensic Chain Verifier (Task B05)
Owner: Prem (Member B, 25% Backend)

Walks audit_log ordered by index ASC and confirms:
  1. Sequential index integrity and record.prev_hash == expected_prev
  2. Snapshot file bytes still match record.frame_digest_sha256
  3. Recomputed H_n == record.record_hash (plus metadata consistency)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.core.schemas import AuditVerifyResponse
from backend.forensics.db import AuditLogRow
from backend.forensics.hash_chain import compute_file_sha256, compute_record_hash


def verify_chain(db: Session, genesis_hash: Optional[str] = None) -> AuditVerifyResponse:
    """Verify the entire SHA-256 audit chain and pinpoint the first tampered record."""
    expected_prev = genesis_hash or get_settings().genesis_hash
    rows = db.query(AuditLogRow).order_by(AuditLogRow.index.asc()).all()

    if not rows:
        return AuditVerifyResponse(
            valid=True,
            checked_records=0,
            broken_index=None,
            broken_record_id=None,
            message="Audit chain is empty (0 records).",
        )

    for i, r in enumerate(rows):
        # 1a. Sequential index check (catches deleted/inserted rows)
        if r.index != i:
            return AuditVerifyResponse(
                valid=False,
                checked_records=i + 1,
                broken_index=r.index,
                broken_record_id=r.record_id,
                message=f"Chain index gap detected: expected index {i}, found {r.index} ({r.record_id}).",
            )

        # 1b. Previous hash linkage check
        if r.prev_hash != expected_prev:
            return AuditVerifyResponse(
                valid=False,
                checked_records=i + 1,
                broken_index=r.index,
                broken_record_id=r.record_id,
                message=f"prev_hash mismatch at index {r.index} ({r.record_id}).",
            )

        # 2. Snapshot file digest check (catches 1-byte image tamper or deletion)
        if r.redacted_snapshot_path:
            snap_path = Path(r.redacted_snapshot_path)
            if not snap_path.is_file():
                return AuditVerifyResponse(
                    valid=False,
                    checked_records=i + 1,
                    broken_index=r.index,
                    broken_record_id=r.record_id,
                    message=f"Snapshot file missing for index {r.index} ({r.record_id}): {r.redacted_snapshot_path}",
                )
            actual_digest = compute_file_sha256(snap_path)
            if actual_digest != r.frame_digest_sha256:
                return AuditVerifyResponse(
                    valid=False,
                    checked_records=i + 1,
                    broken_index=r.index,
                    broken_record_id=r.record_id,
                    message=(
                        f"Snapshot SHA-256 mismatch at index {r.index} ({r.record_id}): "
                        "redacted evidence bytes were modified."
                    ),
                )
        else:
            if r.frame_digest_sha256 != "":
                return AuditVerifyResponse(
                    valid=False,
                    checked_records=i + 1,
                    broken_index=r.index,
                    broken_record_id=r.record_id,
                    message=f"Snapshot path removed at index {r.index} ({r.record_id}) despite non-empty digest.",
                )
            actual_digest = ""

        # 3. Recompute canonical record hash H_n
        recomputed = compute_record_hash(
            prev_hash=r.prev_hash,
            frame_digest_sha256=actual_digest,
            canonical_meta=r.metadata_json,
            timestamp_utc=r.timestamp_utc,
        )
        if recomputed != r.record_hash:
            return AuditVerifyResponse(
                valid=False,
                checked_records=i + 1,
                broken_index=r.index,
                broken_record_id=r.record_id,
                message=f"Record hash mismatch at index {r.index} ({r.record_id}): metadata or hash altered.",
            )

        # 4. Cross-check indexed SQL columns against hashed metadata_json
        try:
            meta = json.loads(r.metadata_json)
            for col_name, col_val in (
                ("alert_id", r.alert_id),
                ("camera_id", r.camera_id),
                ("hazard_type", r.hazard_type),
                ("severity", r.severity),
            ):
                if col_name in meta and str(meta[col_name]) != str(col_val):
                    return AuditVerifyResponse(
                        valid=False,
                        checked_records=i + 1,
                        broken_index=r.index,
                        broken_record_id=r.record_id,
                        message=(
                            f"Column '{col_name}' mismatch at index {r.index} ({r.record_id}): "
                            "SQL row diverges from hashed metadata."
                        ),
                    )
        except Exception:
            return AuditVerifyResponse(
                valid=False,
                checked_records=i + 1,
                broken_index=r.index,
                broken_record_id=r.record_id,
                message=f"Corrupted metadata_json at index {r.index} ({r.record_id}).",
            )

        expected_prev = r.record_hash

    return AuditVerifyResponse(
        valid=True,
        checked_records=len(rows),
        broken_index=None,
        broken_record_id=None,
        message=f"All {len(rows)} SHA-256 chain records verified intact.",
    )
