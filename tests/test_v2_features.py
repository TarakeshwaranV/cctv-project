"""Tests for v2 backend upgrades: forensics SHA-256 chain, event aggregator,
H.264 encoder, PDF/CSV/JSON reports, multilingual playbooks, camera APIs, and simulator."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

from backend.api.api_server import app
from backend.commander.playbooks import get_offline_playbook
from backend.core.schemas import (
    AlertEvent,
    HazardType,
    PlaybookLanguage,
    PlaybookRequest,
    Severity,
)
from backend.forensics.vault import ForensicVault
from backend.hazards.event_aggregator import HazardEventAggregator
from backend.reporting.pdf_generator import generate_video_audit_pdf
from backend.video_processing.camera_manager import mask_uri_credentials
from backend.video_processing.video_encoder import H264VideoWriter, find_ffmpeg_executable


def test_forensic_vault_chain_and_tamper_detection(tmp_path):
    from backend.core import database as db_mod
    from backend.forensics import vault as vault_mod

    test_db = tmp_path / "test_forensics.db"
    factory = db_mod.get_session_factory(test_db)

    orig_get_session = vault_mod.get_session
    vault_mod.get_session = lambda: factory()
    try:
        v = ForensicVault(snapshot_dir=tmp_path / "snaps")
        frame = np.full((64, 96, 3), 120, dtype=np.uint8)
        ev1 = AlertEvent(
            alert_id="a-1",
            camera_id="cam-1",
            hazard_type=HazardType.FIRE,
            severity=Severity.CRITICAL,
            confidence=0.91,
            cpi_score=78.0,
            summary="Fire detected",
        )
        ev2 = AlertEvent(
            alert_id="a-2",
            camera_id="cam-1",
            hazard_type=HazardType.SMOKE,
            severity=Severity.HIGH,
            confidence=0.82,
            cpi_score=65.0,
            summary="Smoke detected",
        )
        r1 = v.append(ev1, frame)
        r2 = v.append(ev2, frame)
        assert r2.prev_hash == r1.record_hash
        assert v.get_snapshot_file(r1.record_id) is not None

        res = v.verify_chain()
        assert res.valid is True
        assert res.checked_records == 2

        # Tamper with record metadata and verify chain catches it
        with factory() as session:
            row = session.query(db_mod.AuditRecordRow).filter_by(index=0).first()
            row.metadata_json = '{"tampered":true}'
            session.commit()

        bad = v.verify_chain()
        assert bad.valid is False
        assert bad.broken_index == 0
    finally:
        vault_mod.get_session = orig_get_session


def test_event_aggregator_deduplicates_and_tracks_evidence(tmp_path):
    agg = HazardEventAggregator(video_id="vid-1", frames_dir=tmp_path / "frames", gap_seconds=3.0)
    frame = np.zeros((100, 160, 3), dtype=np.uint8)

    for i in range(6):
        conf = 0.55 if i != 3 else 0.92
        sev = "WARN" if i < 2 else ("CRITICAL" if i == 3 else "HIGH")
        agg.ingest(
            frame_index=i,
            timestamp_sec=float(i),
            frame_alerts=[{
                "alert_id": f"alt-{i}",
                "camera_id": "upload-vid-1",
                "hazard_type": "smoke",
                "severity": sev,
                "confidence": conf,
                "summary": f"Smoke frame {i}",
                "boxes": [],
            }],
            annotated_frame=frame,
            people_count=10 + i,
            density_per_m2=0.5,
            cpi_score=40.0 + i * 5.0,
        )

    events = agg.finalize()
    assert len(events) == 1
    ev = events[0]
    assert ev["event_id"] == "EV-001"
    assert ev["hazard_type"] == "smoke"
    assert ev["frame_hits"] == 6
    assert ev["severity"] == "CRITICAL"
    assert ev["peak_at_sec"] == 3.0
    assert ev["duration_sec"] == 5.0
    assert ev["confidence"] == 0.92
    assert ev["evidence"]["first_frame_url"] is not None
    assert ev["evidence"]["peak_frame_url"] is not None


def test_h264_encoder_produces_valid_mp4(tmp_path):
    out_path = tmp_path / "out.mp4"
    writer = H264VideoWriter(str(out_path), fps=10.0, width=160, height=120)
    assert writer.isOpened()
    for i in range(10):
        frm = np.full((120, 160, 3), (i * 20, 100, 180), dtype=np.uint8)
        writer.write(frm)
    writer.release()
    assert out_path.is_file() and out_path.stat().st_size > 100
    if find_ffmpeg_executable():
        assert writer.codec_used == "h264_libx264"
    cap = cv2.VideoCapture(str(out_path))
    assert cap.isOpened()
    assert int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) >= 8
    cap.release()


def test_pdf_generator_and_reporting_endpoints(tmp_path, monkeypatch):
    vid = str(uuid.uuid4())
    proc_dir = tmp_path / "processed"
    vdir = proc_dir / vid
    fdir = vdir / "frames"
    fdir.mkdir(parents=True)
    img_path = fdir / "frame_00001.jpg"
    cv2.imwrite(str(img_path), np.full((180, 320, 3), 80, dtype=np.uint8))

    result = {
        "video_id": vid,
        "filename": "test_cam.mp4",
        "status": "completed",
        "summary": "Detected 1 confirmed fire event.",
        "duration_seconds": 12.0,
        "fps": 10.0,
        "processed_frames": 12,
        "total_frames": 12,
        "summary_metrics": {
            "max_cpi": 76.5,
            "peak_density_per_m2": 2.1,
            "peak_people_count": 14,
            "event_count": 1,
            "alert_count": 1,
            "hazard_types": ["fire"],
        },
        "events": [{
            "event_id": "EV-001",
            "hazard_type": "fire",
            "status": "resolved",
            "first_indication_sec": 1.0,
            "first_indication_time": "00:00:01.000",
            "peak_at_sec": 2.0,
            "ended_at_sec": 4.0,
            "duration_sec": 3.0,
            "frame_hits": 4,
            "severity": "CRITICAL",
            "severity_score": 92,
            "confidence": 0.88,
            "cpi_at_peak": 76.5,
            "people_count_at_peak": 14,
            "summary": "Active flame region confirmed.",
            "evidence": {
                "first_frame_url": f"/api/videos/{vid}/frames/frame_00001.jpg",
                "peak_frame_url": f"/api/videos/{vid}/frames/frame_00001.jpg",
                "all_urls": [f"/api/videos/{vid}/frames/frame_00001.jpg"],
            },
        }],
        "timeline": [
            {"frame_index": i, "timestamp": f"00:00:{i:02d}", "timestamp_sec": float(i), "people_count": 5 + i, "bag_count": 0, "vehicle_count": 0, "density_rho_per_m2": 0.5 + i * 0.1, "cpi_score": 25.0 + i * 4.0, "risk_level": "WARN" if i >= 4 else "INFO", "alerts": []}
            for i in range(12)
        ],
        "provenance": {"analysis_mode": "balanced", "device": "cpu", "yolo_model": "yolo26n.onnx", "fire_model": "fire_smoke_yolov8n.pt"},
        "integrity": {"source_sha256": "abc123", "annotated_sha256": "def456"},
    }
    (vdir / "result.json").write_text(json.dumps(result), encoding="utf-8")

    # Direct PDF generation check
    pdf_bytes = generate_video_audit_pdf(result, fdir)
    assert pdf_bytes.startswith(b"%PDF") and len(pdf_bytes) > 2000

    # REST endpoints check
    from backend.reporting import router as rep_router
    monkeypatch.setattr(rep_router, "_PROCESSED_DIR", proc_dir)

    with TestClient(app) as client:
        assert client.get(f"/api/videos/{vid}/events").json()["event_count"] == 1
        r_pdf = client.get(f"/api/videos/{vid}/report/pdf")
        assert r_pdf.status_code == 200 and r_pdf.content.startswith(b"%PDF")
        r_csv_f = client.get(f"/api/videos/{vid}/report/csv?table=frames")
        assert r_csv_f.status_code == 200 and "cpi_score" in r_csv_f.text
        r_csv_e = client.get(f"/api/videos/{vid}/report/csv?table=events")
        assert r_csv_e.status_code == 200 and "EV-001" in r_csv_e.text
        r_json = client.get(f"/api/videos/{vid}/report/json")
        assert r_json.status_code == 200 and r_json.json()["integrity"]["source_sha256"] == "abc123"


def test_multilingual_playbooks_cover_all_hazards():
    for lang in (PlaybookLanguage.EN, PlaybookLanguage.HI, PlaybookLanguage.TA):
        for ht in HazardType:
            pb = get_offline_playbook(PlaybookRequest(
                hazard_type=ht,
                severity=Severity.HIGH,
                camera_id="cam-01",
                location_label="Gate 2",
                cpi_score=72.0,
                language=lang,
            ))
            assert pb.situation_summary
            assert len(pb.immediate_actions) >= 3
            assert len(pb.sms_dispatch) <= 160


def test_new_v2_api_endpoints_and_credential_masking():
    assert mask_uri_credentials("rtsp://admin:SuperSecret@192.168.1.10:554/stream1") == "rtsp://***:***@192.168.1.10:554/stream1"

    with TestClient(app) as client:
        ms = client.get("/api/models/status")
        assert ms.status_code == 200
        body = ms.json()
        assert body["object_detector"]["model"]
        assert body["video_encoder"]["ffmpeg_available"] is True

        # Forensics routes mounted
        assert client.get("/api/forensics/audit").status_code == 200
        vr = client.post("/api/forensics/verify")
        assert vr.status_code == 200 and "valid" in vr.json()

        # Simulator inject route mounted
        sim = client.post("/api/simulator/inject", json={"camera_id": "sim-test", "event_type": "fire", "intensity": 0.9})
        assert sim.status_code == 200 and sim.json()["event_type"] == "fire"

        # Test camera connectivity (simulator)
        tc = client.post("/api/cameras/test", json={"name": "Probe", "source_type": "simulator", "source_uri": "sim"})
        assert tc.status_code == 200 and tc.json()["reachable"] is True

        # Register, inspect masked URI, toggle detectors, check history, delete
        reg = client.post("/api/cameras/register", json={
            "name": "Lobby Cam",
            "source_type": "simulator",
            "source_uri": "sim",
            "location_label": "Lobby",
        })
        assert reg.status_code == 200
        cid = reg.json()["camera_id"]

        detail = client.get(f"/api/cameras/{cid}")
        assert detail.status_code == 200 and detail.json()["fall_detection_enabled"] is True

        det = client.put(f"/api/cameras/{cid}/detectors?flood_mode_enabled=true&fall_detection_enabled=false")
        assert det.status_code == 200
        assert det.json()["flood_mode_enabled"] is True and det.json()["fall_detection_enabled"] is False

        hist = client.get(f"/api/cameras/{cid}/history")
        assert hist.status_code == 200 and "samples" in hist.json()

        assert client.delete(f"/api/cameras/{cid}").status_code == 200
