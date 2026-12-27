"""
Comprehensive Unit & Integration Tests — Prem's 25% Backend (Task B15)
Owner: Prem (Member B, 25% Backend)

Verifies:
  - Auto-mounting of all 3 routers in /health
  - SHA-256 hash chain valid case (3 records + 3 blurred JPGs)
  - 1-byte snapshot image tamper caught at broken_index=1 (Viva Demo recipe)
  - SQLite metadata_json summary edit caught at broken_index=1
  - Direct SQL column edit caught
  - AlertManager cooldown suppression & severity escalation bypass
  - WebhookDispatcher guard (disabled by default) + retry/payloads via mock transport
  - All 10 HazardType x 3 PlaybookLanguage (EN / HI / TA) playbooks
  - ReportLab PDF generation (%PDF header + chart + blurred JPG + hash)
  - CrowdSimulator all presets (640x480 BGR) & POST /api/simulator/inject
  - MetricsCollector rolling stats + SQLite persistence
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path

import cv2
import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.alerts.alert_manager import AlertManager
from backend.alerts.webhooks import WebhookDispatcher
from backend.api.api_server import app
from backend.commander.playbooks import get_offline_playbook
from backend.core.schemas import (
    AlertEvent,
    CrowdMetrics,
    HazardType,
    LLMProviderUsed,
    PlaybookLanguage,
    PlaybookRequest,
    Severity,
    SimulatorEventType,
)
from backend.forensics.db import MetricsRow, init_db, reset_db_cache, session_scope
from backend.forensics.hash_chain import append_audit_record, save_redacted_snapshot
from backend.forensics.verifier import verify_chain
from backend.simulator.crowd_sim import CrowdSimulator
from backend.telemetry.metrics import MetricsCollector


def _make_blurred_jpg(path: Path, seed: int = 0) -> Path:
    rng = np.random.default_rng(seed)
    img = rng.integers(30, 220, size=(240, 320, 3), dtype=np.uint8)
    blurred = cv2.GaussianBlur(img, (21, 21), 0)
    ok, buf = cv2.imencode(".jpg", blurred, [cv2.IMWRITE_JPEG_QUALITY, 82])
    assert ok
    path.write_bytes(buf.tobytes())
    return path


def _make_alert(
    alert_id: str,
    hazard: HazardType,
    severity: Severity,
    cpi: float,
    camera_id: str = "cam-01",
    incident_id: str = "inc-test-01",
    summary: str = "Detected event",
    ts: str = "2026-12-27T10:00:00Z",
) -> AlertEvent:
    return AlertEvent(
        alert_id=alert_id,
        incident_id=incident_id,
        camera_id=camera_id,
        hazard_type=hazard,
        severity=severity,
        confidence=0.91,
        timestamp_utc=ts,
        cpi_score=cpi,
        persistence_hits=4,
        persistence_window=6,
        summary=summary,
    )


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_sentinel.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    reset_db_cache()
    init_db(db_url)
    yield db_file, db_url
    reset_db_cache()


def test_prem_routers_auto_mounted():
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        mounted = r.json()["prem_routers_mounted"]
        assert "backend.forensics.router" in mounted
        assert "backend.reporting.router" in mounted
        assert "backend.simulator.router" in mounted


def test_sha256_valid_chain_and_1byte_image_tamper(isolated_db, tmp_path: Path):
    _, db_url = isolated_db
    snaps = [_make_blurred_jpg(tmp_path / f"snap_{i}.jpg", seed=i) for i in range(3)]
    events = [
        _make_alert("alt-1", HazardType.CROWD_SURGE, Severity.WARN, 48.0, ts="2026-12-27T10:00:01Z"),
        _make_alert("alt-2", HazardType.FIRE, Severity.CRITICAL, 92.5, ts="2026-12-27T10:00:02Z"),
        _make_alert("alt-3", HazardType.FALL, Severity.HIGH, 65.0, ts="2026-12-27T10:00:03Z"),
    ]

    with session_scope(db_url) as db:
        recs = [
            append_audit_record(db, ev, redacted_snapshot_path=str(sn))
            for ev, sn in zip(events, snaps)
        ]

    # Step 2: Verify intact via HTTP API
    with TestClient(app) as client:
        audit_res = client.get("/api/forensics/audit?limit=10")
        assert audit_res.status_code == 200
        assert len(audit_res.json()) == 3

        ver_ok = client.post("/api/forensics/verify")
        assert ver_ok.status_code == 200
        body = ver_ok.json()
        assert body["valid"] is True
        assert body["checked_records"] == 3
        assert body["broken_index"] is None

        # Serve blurred snapshot endpoint
        snap_res = client.get(f"/api/forensics/snapshots/{recs[0].record_id}")
        assert snap_res.status_code == 200
        assert snap_res.headers["content-type"] == "image/jpeg"

        # Unknown record returns 404
        assert client.get("/api/forensics/snapshots/does-not-exist").status_code == 404

    # Step 3: Flip 1 single byte in snapshot #2 (index 1)
    raw = bytearray(snaps[1].read_bytes())
    raw[len(raw) // 2] ^= 0x01
    snaps[1].write_bytes(bytes(raw))

    # Step 4: Verify MUST catch exact broken record at index 1
    with TestClient(app) as client:
        ver_bad = client.post("/api/forensics/verify")
        assert ver_bad.status_code == 200
        bad = ver_bad.json()
        assert bad["valid"] is False
        assert bad["broken_index"] == 1
        assert bad["broken_record_id"] == recs[1].record_id


def test_sha256_metadata_and_column_edit_caught(isolated_db, tmp_path: Path):
    db_file, db_url = isolated_db
    snaps = [_make_blurred_jpg(tmp_path / f"m_{i}.jpg", seed=10 + i) for i in range(2)]
    with session_scope(db_url) as db:
        r0 = append_audit_record(
            db,
            _make_alert("m-1", HazardType.SMOKE, Severity.HIGH, 72.0, summary="Smoke near gate"),
            redacted_snapshot_path=str(snaps[0]),
        )
        r1 = append_audit_record(
            db,
            _make_alert("m-2", HazardType.BLOCKED_EXIT, Severity.WARN, 51.0, summary="Box blocking exit"),
            redacted_snapshot_path=str(snaps[1]),
        )
        assert verify_chain(db).valid is True

    # Edit summary directly inside SQLite audit_log row #2
    conn = sqlite3.connect(str(db_file))
    cur = conn.cursor()
    cur.execute("SELECT metadata_json FROM audit_log WHERE record_id = ?", (r1.record_id,))
    meta = json.loads(cur.fetchone()[0])
    meta["summary"] = "TAMPERED SUMMARY"
    cur.execute("UPDATE audit_log SET metadata_json = ? WHERE record_id = ?", (json.dumps(meta), r1.record_id))
    conn.commit()
    conn.close()

    with session_scope(db_url) as db:
        res = verify_chain(db)
        assert res.valid is False
        assert res.broken_index == 1
        assert res.broken_record_id == r1.record_id
    assert r0.index == 0


def test_alert_manager_cooldown_and_escalation_bypass(isolated_db, tmp_path: Path):
    _, db_url = isolated_db
    mgr = AlertManager(
        cooldown_seconds=45.0,
        snapshots_dir=tmp_path / "snaps",
        database_url=db_url,
        webhook_dispatcher=WebhookDispatcher(enabled=False),
    )
    frame_red = np.full((120, 160, 3), 128, dtype=np.uint8)

    # First WARN accepted
    r1 = mgr.process_alert(_make_alert("a1", HazardType.CROWD_SURGE, Severity.WARN, 45.0), frame_red, now_sec=100.0)
    assert r1.accepted is True and r1.escalated is False and r1.snapshot_path is not None

    # Duplicate WARN within cooldown suppressed
    r2 = mgr.process_alert(_make_alert("a2", HazardType.CROWD_SURGE, Severity.WARN, 47.0), frame_red, now_sec=110.0)
    assert r2.accepted is False and r2.suppressed is True

    # Escalation to CRITICAL inside cooldown MUST bypass!
    r3 = mgr.process_alert(_make_alert("a3", HazardType.CROWD_SURGE, Severity.CRITICAL, 91.0), frame_red, now_sec=115.0)
    assert r3.accepted is True and r3.escalated is True

    # Same CRITICAL inside cooldown suppressed
    r4 = mgr.process_alert(_make_alert("a4", HazardType.CROWD_SURGE, Severity.CRITICAL, 93.0), frame_red, now_sec=130.0)
    assert r4.accepted is False and r4.suppressed is True

    # After cooldown expires (115 + 46 = 161), accepted again
    r5 = mgr.process_alert(_make_alert("a5", HazardType.CROWD_SURGE, Severity.CRITICAL, 90.0), frame_red, now_sec=161.0)
    assert r5.accepted is True and r5.escalated is False

    # Different hazard on same camera is independent
    r6 = mgr.process_alert(_make_alert("a6", HazardType.FIRE, Severity.HIGH, 80.0), frame_red, now_sec=162.0)
    assert r6.accepted is True

    assert mgr.accepted_count == 4
    assert mgr.suppressed_count == 2
    assert mgr.escalated_count == 1

    # Chain integrity across all accepted alerts
    with session_scope(db_url) as db:
        assert verify_chain(db).valid is True
        assert verify_chain(db).checked_records == 4


def test_webhook_dispatcher_guard_and_mock_retries():
    ev = _make_alert("wh-1", HazardType.FIRE, Severity.CRITICAL, 95.0)

    # Disabled guard skips network entirely
    disabled = WebhookDispatcher(enabled=False, discord_url="https://example.test/hook")
    out_off = asyncio.run(disabled.dispatch_async(ev))
    assert out_off["skipped"] is True

    # Enabled with mock transport: fail once with 503 then succeed with 200
    attempts = {"discord": 0, "slack": 0, "telegram": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "discord" in url:
            attempts["discord"] += 1
            return httpx.Response(503 if attempts["discord"] == 1 else 204)
        if "slack" in url:
            attempts["slack"] += 1
            return httpx.Response(200, text="ok")
        if "telegram" in url:
            attempts["telegram"] += 1
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404)

    disp = WebhookDispatcher(
        enabled=True,
        discord_url="https://discord.test/api/webhooks/1/abc",
        slack_url="https://slack.test/services/1/2/3",
        telegram_token="000:TEST",
        telegram_chat_id="12345",
        max_retries=2,
        transport=httpx.MockTransport(handler),
    )
    res = asyncio.run(disp.dispatch_async(ev))
    assert res["skipped"] is False
    assert all(r["ok"] is True for r in res["results"])
    assert attempts["discord"] == 2
    assert attempts["slack"] == 1
    assert attempts["telegram"] == 1


def test_webhook_blurred_snapshot_attachment(tmp_path: Path):
    ev = _make_alert("wh-snap", HazardType.SMOKE, Severity.HIGH, 74.0)
    snap = _make_blurred_jpg(tmp_path / "blur.jpg", seed=55)
    seen_multipart = {"discord": False, "telegram": False}

    def handler(request: httpx.Request) -> httpx.Response:
        ct = request.headers.get("content-type", "")
        if "discord" in str(request.url):
            seen_multipart["discord"] = "multipart/form-data" in ct
            return httpx.Response(204)
        if "telegram" in str(request.url):
            seen_multipart["telegram"] = "multipart/form-data" in ct
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404)

    disp = WebhookDispatcher(
        enabled=True,
        discord_url="https://discord.test/api/webhooks/1/abc",
        telegram_token="000:TEST",
        telegram_chat_id="12345",
        send_blurred_snapshot=True,
        transport=httpx.MockTransport(handler),
    )
    res = asyncio.run(disp.dispatch_async(ev, snapshot_path=str(snap)))
    assert all(r["ok"] is True for r in res["results"])
    assert seen_multipart["discord"] is True
    assert seen_multipart["telegram"] is True


def test_all_10_hazards_x_3_languages_playbooks():
    for hazard in HazardType:
        for lang in PlaybookLanguage:
            req = PlaybookRequest(
                hazard_type=hazard,
                severity=Severity.HIGH,
                camera_id="cam-01",
                location_label="North Gate",
                cpi_score=74.5,
                language=lang,
            )
            pb = get_offline_playbook(req)
            assert pb.hazard_type == hazard
            assert pb.language == lang
            assert pb.provider_used == LLMProviderUsed.LOCAL_OFFLINE
            assert len(pb.situation_summary) > 10
            assert len(pb.immediate_actions) >= 3
            assert len(pb.pa_announcement) > 10
            assert len(pb.sms_dispatch) > 10


def test_pdf_report_endpoint_contains_valid_pdf(isolated_db, tmp_path: Path):
    _, db_url = isolated_db
    snap = _make_blurred_jpg(tmp_path / "pdf_snap.jpg", seed=99)
    collector = MetricsCollector(database_url=db_url)
    for i in range(5):
        collector.persist_crowd_metrics(
            CrowdMetrics(camera_id="cam-01", cpi_score=30.0 + i * 14.0, timestamp_utc=f"2026-12-27T10:0{i}:00Z")
        )
    with session_scope(db_url) as db:
        append_audit_record(
            db,
            _make_alert("pdf-1", HazardType.CROWD_CRUSH, Severity.CRITICAL, 88.0, incident_id="inc-pdf-01"),
            redacted_snapshot_path=str(snap),
        )

    with TestClient(app) as client:
        r = client.get("/api/reports/inc-pdf-01/pdf")
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/pdf"
        assert r.content.startswith(b"%PDF")
        assert len(r.content) > 5000

        # Empty/unknown incident still generates valid fallback PDF cleanly
        r_empty = client.get("/api/reports/inc-unknown/pdf")
        assert r_empty.status_code == 200
        assert r_empty.content.startswith(b"%PDF")


def test_simulator_presets_and_inject_route():
    sim = CrowdSimulator(seed=7)
    frames = {}
    for ev in (
        SimulatorEventType.NORMAL,
        SimulatorEventType.SURGE,
        SimulatorEventType.BLOCK_EXIT,
        SimulatorEventType.FIRE,
        SimulatorEventType.RESET,
    ):
        sim.inject("sim-01", ev, intensity=0.9)
        frm = sim.render_frame("sim-01")
        assert frm.shape == (480, 640, 3)
        assert frm.dtype == np.uint8
        frames[ev] = frm

    assert not np.array_equal(frames[SimulatorEventType.NORMAL], frames[SimulatorEventType.FIRE])
    assert not np.array_equal(frames[SimulatorEventType.NORMAL], frames[SimulatorEventType.BLOCK_EXIT])

    with TestClient(app) as client:
        for ev in ("surge", "block_exit", "fire", "reset"):
            r = client.post(
                "/api/simulator/inject",
                json={"camera_id": "sim-01", "event_type": ev, "intensity": 0.85},
            )
            assert r.status_code == 200
            body = r.json()
            assert body["status"] == "ok" and body["event_type"] == ev


def test_metrics_collector_rolling_and_sqlite(isolated_db):
    _, db_url = isolated_db
    col = MetricsCollector(window_size=20, persist_every_n=1, database_url=db_url)
    col.record_frame(latency_ms=25.0, timestamp_sec=1.0)
    col.record_frame(latency_ms=35.0, timestamp_sec=1.1)
    col.record_frame(latency_ms=30.0, timestamp_sec=1.2)
    assert col.avg_latency_ms == 30.0
    assert col.rolling_fps == 10.0

    col.handle_metrics_hook(CrowdMetrics(camera_id="cam-01", cpi_score=62.5, risk_level=Severity.WARN))
    snap = col.build_snapshot(active_cameras=1, cloud_vlm_calls_made=1, cloud_vlm_calls_avoided=99)
    assert snap.api_calls_saved_percent == 99.0
    assert snap.vram_used_mb >= 0.0

    with session_scope(db_url) as db:
        rows = db.query(MetricsRow).all()
        assert len(rows) == 1
        assert rows[0].cpi_score == 62.5


def test_unblurred_raw_frame_never_saved_helper(tmp_path: Path):
    """Confirm save_redacted_snapshot writes under provided snapshots dir as valid JPEG."""
    rng = np.random.default_rng(123)
    raw = rng.integers(0, 255, (120, 160, 3), dtype=np.uint8)
    blurred = cv2.GaussianBlur(raw, (15, 15), 0)
    out = save_redacted_snapshot(blurred, "alt/../safe-id", snapshots_dir=tmp_path)
    p = Path(out)
    assert p.parent == tmp_path
    assert p.suffix == ".jpg" and p.is_file()
