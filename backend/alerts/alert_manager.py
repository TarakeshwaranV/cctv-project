"""
Severity-Tiered Alert Manager with Cooldown & Escalation Bypass (Task B07)
Owner: Prem (Member B, 25% Backend)

Rules:
  - Severity tiers: INFO (0) < WARN (1) < HIGH (2) < CRITICAL (3)
  - Suppress duplicate alerts per (camera_id, hazard_type) within ALERT_COOLDOWN_SECONDS
  - Immediately BYPASS cooldown if severity escalates above the last emitted tier
  - Persist accepted alerts + redacted JPEG snapshot into SHA-256 audit_log
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

import numpy as np

from backend.alerts.webhooks import WebhookDispatcher
from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, AuditRecord, HazardType, Severity
from backend.forensics.db import session_scope
from backend.forensics.hash_chain import append_audit_record, save_redacted_snapshot

SEVERITY_RANK: Dict[Severity, int] = {
    Severity.INFO: 0,
    Severity.WARN: 1,
    Severity.HIGH: 2,
    Severity.CRITICAL: 3,
}


@dataclass
class AlertDispatchResult:
    accepted: bool
    reason: str
    escalated: bool = False
    suppressed: bool = False
    snapshot_path: Optional[str] = None
    audit_record: Optional[AuditRecord] = None
    webhook_status: Dict[str, Any] = field(default_factory=dict)


class AlertManager:
    """Thread-safe alert deduplication, escalation, forensic logging, and webhook dispatch."""

    def __init__(
        self,
        cooldown_seconds: Optional[float] = None,
        snapshots_dir: Optional[Path] = None,
        database_url: Optional[str] = None,
        webhook_dispatcher: Optional[WebhookDispatcher] = None,
        persist_to_db: bool = True,
        now_fn: Optional[Callable[[], float]] = None,
    ):
        s = get_settings()
        self.cooldown_seconds = float(s.alert_cooldown_seconds if cooldown_seconds is None else cooldown_seconds)
        self.snapshots_dir = Path(snapshots_dir) if snapshots_dir is not None else Path("data") / "snapshots"
        self.database_url = database_url
        self.webhooks = webhook_dispatcher or WebhookDispatcher()
        self.persist_to_db = persist_to_db
        self._now_fn = now_fn or time.monotonic

        # Maps (camera_id, hazard_type_str) -> (last_emit_ts, last_severity)
        self._history: Dict[Tuple[str, str], Tuple[float, Severity]] = {}
        self._lock = threading.Lock()
        self.accepted_count = 0
        self.suppressed_count = 0
        self.escalated_count = 0

    def _evaluate_cooldown(
        self,
        event: AlertEvent,
        now_sec: float,
    ) -> Tuple[bool, str, bool]:
        hz = event.hazard_type.value if isinstance(event.hazard_type, HazardType) else str(event.hazard_type)
        key = (event.camera_id, hz)
        new_rank = SEVERITY_RANK.get(event.severity, 0)

        with self._lock:
            prev = self._history.get(key)
            if prev is None:
                self._history[key] = (now_sec, event.severity)
                self.accepted_count += 1
                return True, "accepted_new", False

            last_ts, last_sev = prev
            last_rank = SEVERITY_RANK.get(last_sev, 0)
            elapsed = now_sec - last_ts

            if new_rank > last_rank:
                self._history[key] = (now_sec, event.severity)
                self.accepted_count += 1
                self.escalated_count += 1
                return True, f"escalation_bypass:{last_sev.value}->{event.severity.value}", True

            if elapsed >= self.cooldown_seconds:
                self._history[key] = (now_sec, event.severity)
                self.accepted_count += 1
                return True, "cooldown_expired", False

            self.suppressed_count += 1
            return False, f"suppressed_cooldown:{elapsed:.1f}s<{self.cooldown_seconds:.1f}s", False

    def process_alert(
        self,
        event: AlertEvent,
        frame_red: Optional[np.ndarray] = None,
        now_sec: Optional[float] = None,
        dispatch_webhooks: bool = True,
    ) -> AlertDispatchResult:
        """Apply cooldown/escalation rules, save blurred snapshot, log hash-chain record, notify webhooks."""
        ts = self._now_fn() if now_sec is None else float(now_sec)
        accepted, reason, escalated = self._evaluate_cooldown(event, ts)

        if not accepted:
            return AlertDispatchResult(accepted=False, reason=reason, escalated=False, suppressed=True)

        snap_path = event.redacted_snapshot_path
        if frame_red is not None and not snap_path:
            snap_path = save_redacted_snapshot(frame_red, event.alert_id, snapshots_dir=self.snapshots_dir)

        audit_rec: Optional[AuditRecord] = None
        if self.persist_to_db:
            with session_scope(self.database_url) as db:
                audit_rec = append_audit_record(db, event, redacted_snapshot_path=snap_path)

        webhook_status: Dict[str, Any] = {"skipped": True}
        if dispatch_webhooks:
            webhook_status = self.webhooks.dispatch_sync(event, snapshot_path=snap_path)

        return AlertDispatchResult(
            accepted=True,
            reason=reason,
            escalated=escalated,
            suppressed=False,
            snapshot_path=snap_path,
            audit_record=audit_rec,
            webhook_status=webhook_status,
        )

    def handle_alert_hook(self, event: AlertEvent, frame_red: np.ndarray) -> None:
        """Callback matching AdaptivePipelineRunner.register_alert_hook(fn)."""
        self.process_alert(event, frame_red=frame_red)

    def reset(self) -> None:
        with self._lock:
            self._history.clear()
            self.accepted_count = 0
            self.suppressed_count = 0
            self.escalated_count = 0
