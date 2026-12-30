"""SQLite persistence layer (SQLAlchemy 2.x) for cameras, forensic audit chain, and video jobs."""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    Float,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.core.config import get_settings

Base = declarative_base()

_init_lock = threading.Lock()
_engine = None
_SessionLocal = None


class CameraRow(Base):
    __tablename__ = "cameras"

    camera_id = Column(String(64), primary_key=True)
    name = Column(String(200), nullable=False)
    source_type = Column(String(32), nullable=False)
    source_uri = Column(Text, nullable=False)
    location_label = Column(String(200), default="Main Zone")
    linked_camera_ids_json = Column(Text, default="[]")
    privacy_blur_enabled = Column(Boolean, default=True)
    plate_mask_enabled = Column(Boolean, default=True)
    flood_mode_enabled = Column(Boolean, default=False)
    fall_detection_enabled = Column(Boolean, default=True)
    fire_detection_enabled = Column(Boolean, default=True)
    unattended_detection_enabled = Column(Boolean, default=True)
    roi_area_m2 = Column(Float, default=40.0)
    zones_json = Column(Text, default="[]")
    active = Column(Boolean, default=True)
    created_at_utc = Column(String(32), nullable=False)


class AuditRecordRow(Base):
    __tablename__ = "audit_records"

    index = Column(Integer, primary_key=True, autoincrement=False)
    record_id = Column(String(64), unique=True, nullable=False, index=True)
    alert_id = Column(String(64), nullable=False, index=True)
    camera_id = Column(String(64), nullable=False, index=True)
    hazard_type = Column(String(64), nullable=False)
    severity = Column(String(32), nullable=False)
    timestamp_utc = Column(String(32), nullable=False)
    prev_hash = Column(String(64), nullable=False)
    frame_digest_sha256 = Column(String(64), nullable=False)
    metadata_json = Column(Text, nullable=False)
    record_hash = Column(String(64), nullable=False)
    redacted_snapshot_path = Column(Text, nullable=True)


class VideoAnalysisRow(Base):
    __tablename__ = "video_analyses"

    video_id = Column(String(64), primary_key=True)
    filename = Column(String(300), nullable=False)
    status = Column(String(32), nullable=False)
    duration_seconds = Column(Float, default=0.0)
    fps = Column(Float, default=0.0)
    processed_frames = Column(Integer, default=0)
    total_frames = Column(Integer, default=0)
    peak_people_count = Column(Integer, default=0)
    peak_density_per_m2 = Column(Float, default=0.0)
    max_cpi = Column(Float, default=0.0)
    event_count = Column(Integer, default=0)
    alert_count = Column(Integer, default=0)
    hazard_types_json = Column(Text, default="[]")
    source_sha256 = Column(String(64), nullable=True)
    annotated_sha256 = Column(String(64), nullable=True)
    result_path = Column(Text, nullable=True)
    analysis_mode = Column(String(32), default="balanced")
    created_at_utc = Column(String(32), nullable=False)


class IncidentClipRow(Base):
    __tablename__ = "incident_clips"

    clip_id = Column(String(64), primary_key=True)
    alert_id = Column(String(64), nullable=False, index=True)
    camera_id = Column(String(64), nullable=False, index=True)
    hazard_type = Column(String(64), nullable=False)
    severity = Column(String(32), nullable=False)
    summary = Column(Text, default="")
    status = Column(String(32), default="recording")  # recording | encoding | ready | error
    pre_seconds = Column(Float, default=10.0)
    post_seconds = Column(Float, default=10.0)
    duration_sec = Column(Float, default=0.0)
    frame_count = Column(Integer, default=0)
    fps = Column(Float, default=8.0)
    size_bytes = Column(Integer, default=0)
    sha256 = Column(String(64), nullable=True)
    file_path = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at_utc = Column(String(32), nullable=False)
    ready_at_utc = Column(String(32), nullable=True)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_session_factory(db_path: Optional[Path] = None):
    global _engine, _SessionLocal
    with _init_lock:
        if _SessionLocal is not None and db_path is None:
            return _SessionLocal
        target = db_path or get_settings().resolved_database_path
        target.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{target.as_posix()}"
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False},
            future=True,
        )
        Base.metadata.create_all(bind=eng)
        factory = sessionmaker(bind=eng, autoflush=False, autocommit=False, future=True)
        if db_path is None:
            _engine = eng
            _SessionLocal = factory
        return factory


def get_session(db_path: Optional[Path] = None):
    return get_session_factory(db_path)()
