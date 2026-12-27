"""
SQLAlchemy SQLite Schema & Session Management (Task B03)
Owner: Prem (Member B, 25% Backend)

Tables:
  - cameras   : Registered camera metadata & privacy settings
  - zones     : Polygon ROIs (exit, choke_point, restricted, flood_zone, roi)
  - incidents : Grouped incident windows for PDF After-Action Reports
  - alerts    : Persisted AlertEvent records
  - audit_log : Append-only SHA-256 hash-chained forensic records
  - metrics   : Time-series CrowdMetrics & system telemetry snapshots
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Generator, Optional

from sqlalchemy import (
    Boolean,
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker

from backend.core.config import get_settings


class Base(DeclarativeBase):
    pass


class CameraRow(Base):
    __tablename__ = "cameras"

    camera_id = Column(String(64), primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    source_type = Column(String(32), nullable=False)
    source_uri = Column(Text, nullable=False)
    location_label = Column(String(200), nullable=False, default="Main Zone")
    linked_camera_ids_json = Column(Text, nullable=False, default="[]")
    privacy_blur_enabled = Column(Boolean, nullable=False, default=True)
    plate_mask_enabled = Column(Boolean, nullable=False, default=True)
    flood_mode_enabled = Column(Boolean, nullable=False, default=False)
    roi_area_m2 = Column(Float, nullable=False, default=40.0)
    active = Column(Boolean, nullable=False, default=True)
    created_at_utc = Column(String(40), nullable=False)

    zones = relationship("ZoneRow", back_populates="camera", cascade="all, delete-orphan")


class ZoneRow(Base):
    __tablename__ = "zones"

    zone_id = Column(String(64), primary_key=True, index=True)
    camera_id = Column(String(64), ForeignKey("cameras.camera_id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    zone_type = Column(String(32), nullable=False)
    points_json = Column(Text, nullable=False, default="[]")
    area_m2 = Column(Float, nullable=False, default=25.0)
    max_capacity = Column(Integer, nullable=True)

    camera = relationship("CameraRow", back_populates="zones")


class IncidentRow(Base):
    __tablename__ = "incidents"

    incident_id = Column(String(64), primary_key=True, index=True)
    camera_id = Column(String(64), nullable=False, index=True)
    title = Column(String(256), nullable=False, default="Safety Incident")
    hazard_type = Column(String(64), nullable=False)
    severity = Column(String(32), nullable=False)
    status = Column(String(32), nullable=False, default="open")
    started_at_utc = Column(String(40), nullable=False)
    ended_at_utc = Column(String(40), nullable=True)
    peak_cpi = Column(Float, nullable=False, default=0.0)
    summary = Column(Text, nullable=False, default="")


class AlertRow(Base):
    __tablename__ = "alerts"

    alert_id = Column(String(64), primary_key=True, index=True)
    incident_id = Column(String(64), nullable=True, index=True)
    camera_id = Column(String(64), nullable=False, index=True)
    linked_camera_id = Column(String(64), nullable=True)
    hazard_type = Column(String(64), nullable=False, index=True)
    severity = Column(String(32), nullable=False, index=True)
    confidence = Column(Float, nullable=False, default=0.0)
    timestamp_utc = Column(String(40), nullable=False, index=True)
    cpi_score = Column(Float, nullable=False, default=0.0)
    persistence_hits = Column(Integer, nullable=False, default=1)
    persistence_window = Column(Integer, nullable=False, default=6)
    zone_id = Column(String(64), nullable=True)
    summary = Column(Text, nullable=False, default="")
    boxes_json = Column(Text, nullable=False, default="[]")
    redacted_snapshot_path = Column(Text, nullable=True)
    metadata_json = Column(Text, nullable=False, default="{}")


class AuditLogRow(Base):
    __tablename__ = "audit_log"

    index = Column(Integer, primary_key=True, autoincrement=False)
    record_id = Column(String(64), unique=True, nullable=False, index=True)
    alert_id = Column(String(64), nullable=False, index=True)
    camera_id = Column(String(64), nullable=False, index=True)
    hazard_type = Column(String(64), nullable=False)
    severity = Column(String(32), nullable=False)
    timestamp_utc = Column(String(40), nullable=False, index=True)
    prev_hash = Column(String(64), nullable=False)
    frame_digest_sha256 = Column(String(64), nullable=False, default="")
    metadata_json = Column(Text, nullable=False, default="{}")
    record_hash = Column(String(64), nullable=False)
    redacted_snapshot_path = Column(Text, nullable=True)


class MetricsRow(Base):
    __tablename__ = "metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp_utc = Column(String(40), nullable=False, index=True)
    camera_id = Column(String(64), nullable=False, index=True)
    people_count = Column(Integer, nullable=False, default=0)
    density_rho_per_m2 = Column(Float, nullable=False, default=0.0)
    density_norm = Column(Float, nullable=False, default=0.0)
    turbulence_tau_flow = Column(Float, nullable=False, default=0.0)
    velocity_var_norm = Column(Float, nullable=False, default=0.0)
    surge_forecast_norm = Column(Float, nullable=False, default=0.0)
    forecast_horizon_min = Column(Integer, nullable=False, default=5)
    eta_to_critical_min = Column(Float, nullable=True)
    inflow_rate_per_min = Column(Float, nullable=False, default=0.0)
    outflow_rate_per_min = Column(Float, nullable=False, default=0.0)
    cpi_score = Column(Float, nullable=False, default=0.0)
    risk_level = Column(String(32), nullable=False, default="INFO")
    fps = Column(Float, nullable=False, default=0.0)
    latency_ms = Column(Float, nullable=False, default=0.0)
    cpu_percent = Column(Float, nullable=False, default=0.0)
    ram_used_mb = Column(Float, nullable=False, default=0.0)
    vram_used_mb = Column(Float, nullable=False, default=0.0)
    api_calls_saved_percent = Column(Float, nullable=False, default=100.0)


_engines: Dict[str, Engine] = {}
_session_factories: Dict[str, sessionmaker] = {}
_initialized_urls: set[str] = set()


def _resolve_db_url(database_url: Optional[str] = None) -> str:
    return database_url or os.environ.get("DATABASE_URL") or get_settings().database_url


def _ensure_sqlite_parent_dir(url: str) -> None:
    if not url.startswith("sqlite:///") or url == "sqlite:///:memory:":
        return
    raw_path = url[len("sqlite:///"):]
    if raw_path and raw_path != ":memory:":
        parent = Path(raw_path).parent
        if str(parent) and str(parent) != ".":
            parent.mkdir(parents=True, exist_ok=True)


def get_engine(database_url: Optional[str] = None) -> Engine:
    url = _resolve_db_url(database_url)
    if url not in _engines:
        _ensure_sqlite_parent_dir(url)
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        _engines[url] = create_engine(url, future=True, connect_args=connect_args)
    return _engines[url]


def get_session_factory(database_url: Optional[str] = None) -> sessionmaker:
    url = _resolve_db_url(database_url)
    if url not in _session_factories:
        engine = get_engine(url)
        _session_factories[url] = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    return _session_factories[url]


def init_db(database_url: Optional[str] = None) -> Engine:
    url = _resolve_db_url(database_url)
    engine = get_engine(url)
    Base.metadata.create_all(bind=engine)
    _initialized_urls.add(url)
    return engine


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    url = _resolve_db_url()
    if url not in _initialized_urls:
        init_db(url)
    factory = get_session_factory(url)
    db = factory()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope(database_url: Optional[str] = None) -> Generator[Session, None, None]:
    """Context manager for non-FastAPI callers (hooks, collectors, tests)."""
    url = _resolve_db_url(database_url)
    if url not in _initialized_urls:
        init_db(url)
    factory = get_session_factory(url)
    db = factory()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def reset_db_cache() -> None:
    """Dispose cached engines/sessions (useful in isolated pytest runs)."""
    for eng in _engines.values():
        eng.dispose()
    _engines.clear()
    _session_factories.clear()
    _initialized_urls.clear()
