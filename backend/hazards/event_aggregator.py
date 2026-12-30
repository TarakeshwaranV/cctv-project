"""Deduplicated Hazard Event Aggregator (matches docs/audit-content-details.md).

Groups consecutive/nearby per-frame alerts of the same hazard type into clean,
auditable incident events (EV-001, EV-002, ...) with:
  - exact video timestamps (first_indication, confirmed, peak, ended)
  - criticality level (INFO / WARN / HIGH / CRITICAL) + numeric severity_score (0..100)
  - confidence (separate from severity!)
  - first / peak / last evidence frame references & images
  - duration, frame count, and peak CPI / people context
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from backend.core.schemas import Severity

_SEV_RANK = {
    Severity.INFO.value: 0,
    Severity.WARN.value: 1,
    Severity.HIGH.value: 2,
    Severity.CRITICAL.value: 3,
}
_HAZARD_BASE_SCORE = {
    "fire": 72,
    "crowd_crush": 78,
    "fall": 62,
    "smoke": 54,
    "blocked_exit": 58,
    "restricted_entry": 60,
    "crowd_surge": 52,
    "waterlogging": 44,
    "unattended_item": 42,
    "spillover": 50,
    "violence": 74,
    "stampede_panic": 82,
    "weapon": 88,
}


def format_video_time(seconds: float) -> str:
    s = max(0.0, float(seconds))
    hrs = int(s // 3600)
    mins = int((s % 3600) // 60)
    secs = s % 60.0
    return f"{hrs:02d}:{mins:02d}:{secs:06.3f}"


def compute_severity_score(hazard_type: str, severity: str, confidence: float, cpi_score: float) -> int:
    base = _HAZARD_BASE_SCORE.get(hazard_type, 45)
    sev_bonus = {0: -15, 1: 0, 2: 14, 3: 24}.get(_SEV_RANK.get(severity, 1), 0)
    conf_bonus = (max(0.0, min(1.0, confidence)) - 0.5) * 16.0
    cpi_bonus = (max(0.0, min(100.0, cpi_score)) / 100.0) * 10.0
    return int(round(max(5, min(100, base + sev_bonus + conf_bonus + cpi_bonus))))


@dataclass
class _OpenEvent:
    event_id: str
    hazard_type: str
    status: str
    first_frame: int
    first_sec: float
    last_frame: int
    last_sec: float
    peak_frame: int
    peak_sec: float
    peak_severity: str
    peak_severity_score: int
    max_confidence: float
    conf_sum: float
    frame_count: int
    peak_cpi: float
    people_at_peak: int
    density_at_peak: float
    summary: str
    zone_id: Optional[str]
    camera_id: str
    boxes_at_peak: List[Dict[str, Any]] = field(default_factory=list)
    first_alert_id: str = ""
    peak_alert_id: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    first_frame_url: Optional[str] = None
    peak_frame_url: Optional[str] = None
    last_frame_url: Optional[str] = None
    last_frame_img: Optional[np.ndarray] = None
    last_frame_idx_saved: int = -1

    def to_dict(self) -> Dict[str, Any]:
        duration = max(0.0, self.last_sec - self.first_sec)
        evidence_urls = [u for u in (self.first_frame_url, self.peak_frame_url, self.last_frame_url) if u]
        # Deduplicate while preserving order
        seen = set()
        unique_urls = []
        for u in evidence_urls:
            if u not in seen:
                seen.add(u)
                unique_urls.append(u)
        return {
            "event_id": self.event_id,
            "hazard_type": self.hazard_type,
            "status": self.status,
            "camera_id": self.camera_id,
            "zone_id": self.zone_id,
            "first_indication_frame": self.first_frame,
            "first_indication_sec": round(self.first_sec, 3),
            "first_indication_time": format_video_time(self.first_sec),
            "peak_frame": self.peak_frame,
            "peak_at_sec": round(self.peak_sec, 3),
            "peak_at_time": format_video_time(self.peak_sec),
            "ended_frame": self.last_frame,
            "ended_at_sec": round(self.last_sec, 3),
            "ended_at_time": format_video_time(self.last_sec),
            "duration_sec": round(duration, 2),
            "frame_hits": self.frame_count,
            "severity": self.peak_severity,
            "severity_score": self.peak_severity_score,
            "confidence": round(self.max_confidence, 3),
            "avg_confidence": round(self.conf_sum / max(1, self.frame_count), 3),
            "cpi_at_peak": round(self.peak_cpi, 2),
            "people_count_at_peak": self.people_at_peak,
            "density_at_peak_per_m2": round(self.density_at_peak, 3),
            "summary": self.summary,
            "first_alert_id": self.first_alert_id,
            "peak_alert_id": self.peak_alert_id,
            "evidence": {
                "first_frame_url": self.first_frame_url,
                "peak_frame_url": self.peak_frame_url,
                "last_frame_url": self.last_frame_url,
                "all_urls": unique_urls,
            },
            "boxes_at_peak": self.boxes_at_peak,
            "metadata": self.metadata,
        }


class HazardEventAggregator:
    """Merges per-frame AlertEvent dicts into structured, deduplicated audit events."""

    def __init__(
        self,
        video_id: str,
        frames_dir: Path,
        gap_seconds: float = 3.0,
        max_saved_images: int = 60,
    ):
        self.video_id = video_id
        self.frames_dir = frames_dir
        self.gap_seconds = gap_seconds
        self.max_saved_images = max_saved_images
        self._saved_count = 0
        self._counter = 0
        self._open: Dict[str, _OpenEvent] = {}
        self._closed: List[_OpenEvent] = []

    def _save_image(self, frame: np.ndarray, filename: str) -> Optional[str]:
        if self._saved_count >= self.max_saved_images:
            return None
        try:
            self.frames_dir.mkdir(parents=True, exist_ok=True)
            out = self.frames_dir / filename
            if cv2.imwrite(str(out), frame, [cv2.IMWRITE_JPEG_QUALITY, 86]):
                self._saved_count += 1
                return f"/api/videos/{self.video_id}/frames/{filename}"
        except Exception:
            return None
        return None

    def _close_event(self, key: str) -> None:
        ev = self._open.pop(key, None)
        if ev is None:
            return
        if ev.last_frame_img is not None and ev.last_frame != ev.peak_frame and ev.last_frame != ev.first_frame:
            fname = f"frame_{ev.last_frame:05d}.jpg"
            ev.last_frame_url = self._save_image(ev.last_frame_img, fname)
        ev.last_frame_img = None
        ev.status = "resolved"
        self._closed.append(ev)

    def ingest(
        self,
        frame_index: int,
        timestamp_sec: float,
        frame_alerts: List[Dict[str, Any]],
        annotated_frame: np.ndarray,
        people_count: int,
        density_per_m2: float,
        cpi_score: float,
    ) -> List[str]:
        """Ingest one frame's alerts; returns list of newly saved frame URLs (if any)."""
        saved_urls: List[str] = []

        # Close stale open events whose gap elapsed
        for key in list(self._open.keys()):
            if (timestamp_sec - self._open[key].last_sec) > self.gap_seconds:
                self._close_event(key)

        for alert in frame_alerts:
            htype = str(alert.get("hazard_type", "unknown"))
            zone_id = alert.get("zone_id")
            key = f"{htype}:{zone_id or 'global'}"
            sev = str(alert.get("severity", "WARN")).upper()
            conf = float(alert.get("confidence", 0.5))
            score = compute_severity_score(htype, sev, conf, cpi_score)

            ev = self._open.get(key)
            if ev is None:
                self._counter += 1
                ev_id = f"EV-{self._counter:03d}"
                fname = f"frame_{frame_index:05d}.jpg"
                url = self._save_image(annotated_frame, fname)
                if url:
                    saved_urls.append(url)
                ev = _OpenEvent(
                    event_id=ev_id,
                    hazard_type=htype,
                    status="confirmed",
                    first_frame=frame_index,
                    first_sec=timestamp_sec,
                    last_frame=frame_index,
                    last_sec=timestamp_sec,
                    peak_frame=frame_index,
                    peak_sec=timestamp_sec,
                    peak_severity=sev,
                    peak_severity_score=score,
                    max_confidence=conf,
                    conf_sum=conf,
                    frame_count=1,
                    peak_cpi=cpi_score,
                    people_at_peak=people_count,
                    density_at_peak=density_per_m2,
                    summary=str(alert.get("summary", f"{htype} detected")),
                    zone_id=zone_id,
                    camera_id=str(alert.get("camera_id", f"upload-{self.video_id}")),
                    boxes_at_peak=list(alert.get("boxes", []))[:12],
                    first_alert_id=str(alert.get("alert_id", "")),
                    peak_alert_id=str(alert.get("alert_id", "")),
                    metadata=dict(alert.get("metadata", {})),
                    first_frame_url=url,
                    peak_frame_url=url,
                    last_frame_url=url,
                    last_frame_img=None,
                )
                self._open[key] = ev
            else:
                ev.last_frame = frame_index
                ev.last_sec = timestamp_sec
                ev.frame_count += 1
                ev.conf_sum += conf
                ev.last_frame_img = annotated_frame.copy()
                ev.last_frame_idx_saved = frame_index

                is_new_peak = (
                    score > ev.peak_severity_score
                    or (_SEV_RANK.get(sev, 0) > _SEV_RANK.get(ev.peak_severity, 0))
                    or (score == ev.peak_severity_score and conf > ev.max_confidence + 0.05)
                )
                if is_new_peak:
                    ev.peak_frame = frame_index
                    ev.peak_sec = timestamp_sec
                    ev.peak_severity = sev
                    ev.peak_severity_score = score
                    ev.max_confidence = max(ev.max_confidence, conf)
                    ev.peak_cpi = max(ev.peak_cpi, cpi_score)
                    ev.people_at_peak = people_count
                    ev.density_at_peak = density_per_m2
                    ev.summary = str(alert.get("summary", ev.summary))
                    ev.boxes_at_peak = list(alert.get("boxes", []))[:12]
                    ev.peak_alert_id = str(alert.get("alert_id", ev.peak_alert_id))
                    fname = f"frame_{frame_index:05d}.jpg"
                    url = self._save_image(annotated_frame, fname)
                    if url:
                        ev.peak_frame_url = url
                        saved_urls.append(url)
                else:
                    ev.max_confidence = max(ev.max_confidence, conf)
                    ev.peak_cpi = max(ev.peak_cpi, cpi_score)

        return saved_urls

    def finalize(self) -> List[Dict[str, Any]]:
        for key in list(self._open.keys()):
            self._close_event(key)
        # Sort chronologically
        all_events = sorted(self._closed, key=lambda e: (e.first_sec, e.event_id))
        return [e.to_dict() for e in all_events]
