"""Tests for 10s pre/post H.264 incident clip ring buffer & violence/fight/stampede-panic detector."""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
from fastapi.testclient import TestClient

from backend.alerts import manager as alert_mgr_mod
from backend.api.api_server import app
from backend.core import database as db_mod
from backend.core.schemas import HazardType
from backend.crowd_physics.optical_flow import OpticalFlowStats
from backend.hazards.violence_panic import PoseObservation, ViolencePanicDetector
from backend.video_processing import clip_recorder as cr_mod
from backend.video_processing.clip_recorder import IncidentClipRecorder, extract_event_clip_from_video
from backend.video_processing.video_encoder import H264VideoWriter, find_ffmpeg_executable


def _make_pose(tid: int, box, lw, rw, le=(0, 0), re=(0, 0)) -> PoseObservation:
    kpts = np.zeros((17, 2), dtype=np.float32)
    confs = np.zeros(17, dtype=np.float32)
    cx = (box[0] + box[2]) * 0.5
    top = box[1]
    bot = box[3]
    # shoulders & hips
    kpts[5], kpts[6] = [cx - 15, top + 25], [cx + 15, top + 25]
    kpts[11], kpts[12] = [cx - 14, top + 95], [cx + 14, top + 95]
    kpts[7], kpts[8] = le if le != (0, 0) else (cx - 22, top + 55), re if re != (0, 0) else (cx + 22, top + 55)
    kpts[9], kpts[10] = lw, rw
    for idx in (5, 6, 7, 8, 9, 10, 11, 12):
        confs[idx] = 0.9
    return PoseObservation(track_id=tid, xyxy=box, conf=0.9, kpts_xy=kpts, kpts_conf=confs)


def test_ring_buffer_records_pre_and_post_h264_clip(tmp_path):
    test_db = tmp_path / "clips.db"
    factory = db_mod.get_session_factory(test_db)
    orig_get_session = cr_mod.get_session
    cr_mod.get_session = lambda: factory()
    try:
        ready_events = []
        rec = IncidentClipRecorder(
            clips_dir=tmp_path / "clips",
            pre_seconds=3.0,
            post_seconds=2.0,
            buffer_fps=5.0,
            max_width=320,
            cooldown_seconds=10.0,
            enabled=True,
        )

        # Push 3 seconds of PRE frames (15 frames at 5 fps)
        for i in range(15):
            t = i * 0.2
            frm = np.full((180, 320, 3), (i * 10, 80, 120), dtype=np.uint8)
            rec.push_frame("cam-buf", frm, timestamp_sec=t)

        stats = rec.buffer_stats("cam-buf")
        assert stats["frames"] >= 14

        # Trigger incident clip at t=3.0s
        cid = rec.trigger_clip(
            camera_id="cam-buf",
            alert_id="alt-1",
            hazard_type="fire",
            severity="CRITICAL",
            summary="Fire detected at lobby",
            now_sec=3.0,
            on_ready=lambda meta, path: ready_events.append((meta, path)),
        )
        assert cid is not None

        # Cooldown blocks immediate duplicate clip for same camera+hazard
        dup = rec.trigger_clip(
            camera_id="cam-buf",
            alert_id="alt-2",
            hazard_type="fire",
            severity="CRITICAL",
            summary="Duplicate",
            now_sec=4.0,
        )
        assert dup is None

        # Push 2.4 seconds of POST frames -> should auto-trigger encoding
        for i in range(16, 28):
            t = i * 0.2
            frm = np.full((180, 320, 3), (80, i * 6, 200), dtype=np.uint8)
            rec.push_frame("cam-buf", frm, timestamp_sec=t)

        # Wait briefly for background H.264 encode thread
        for _ in range(80):
            if ready_events:
                break
            time.sleep(0.05)

        assert len(ready_events) == 1
        meta, clip_path = ready_events[0]
        assert meta["status"] == "ready"
        assert meta["frame_count"] >= 20
        assert meta["sha256"] and len(meta["sha256"]) == 64
        assert clip_path.is_file() and clip_path.stat().st_size > 200

        cap = cv2.VideoCapture(str(clip_path))
        assert cap.isOpened()
        assert int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) >= 18
        cap.release()

        listed = rec.list_clips(camera_id="cam-buf")
        assert len(listed) == 1 and listed[0]["clip_id"] == cid
    finally:
        cr_mod.get_session = orig_get_session


def test_webhook_clip_upload_payloads(tmp_path, monkeypatch):
    clip_path = tmp_path / "clip-test.mp4"
    clip_path.write_bytes(b"fake-mp4-bytes")

    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return SimpleNamespace(status_code=200)

    monkeypatch.setattr(alert_mgr_mod.httpx, "post", fake_post)
    s = alert_mgr_mod.get_settings()
    monkeypatch.setattr(s, "discord_webhook_url", "https://discord.example/hook")
    monkeypatch.setattr(s, "slack_webhook_url", "https://slack.example/hook")
    monkeypatch.setattr(s, "telegram_bot_token", "TOKEN")
    monkeypatch.setattr(s, "telegram_chat_id", "12345")

    res = alert_mgr_mod.AlertManager.send_clip_webhooks(
        {
            "clip_id": "clip-test",
            "camera_id": "cam-1",
            "hazard_type": "violence",
            "severity": "HIGH",
            "duration_sec": 20.0,
            "summary": "Altercation detected",
            "sha256": "a" * 64,
            "clip_url": "/api/forensics/clips/clip-test/video",
        },
        clip_path,
    )
    assert res == {"discord": True, "telegram": True, "slack": True}
    assert any("sendVideo" in u for u, _ in calls)
    assert any("discord.example" in u and "files" in kw for u, kw in calls)


def test_violence_detector_flags_fight_and_ignores_calm_pair():
    det = ViolencePanicDetector(enabled=True, limb_speed_thresh=1.5, pair_dist_ratio=1.5)
    calm_flow = OpticalFlowStats(mean_speed=0.4, radial_panic_score=0.05, turbulence_tau_flow=0.1, active_pixel_ratio=0.02)

    # Calm close pair -> zero alerts
    for step in range(6):
        p1 = _make_pose(1, (100, 100, 170, 300), lw=(110, 180), rw=(160, 180))
        p2 = _make_pose(2, (165, 100, 235, 300), lw=(175, 180), rw=(225, 180))
        r = det.detect("c-calm", [p1, p2], calm_flow, people_count=2, now_sec=step * 0.2)
        assert r.alerts == []

    # Violent rapid swinging wrist entering person 2's box across 4 frames -> VIOLENCE alert!
    fight_alerts = []
    for step in range(6):
        swing_x = 120 if step % 2 == 0 else 210
        p1 = _make_pose(1, (100, 100, 170, 300), lw=(110, 180), rw=(swing_x, 145))
        p2 = _make_pose(2, (165, 100, 235, 300), lw=(165 - (25 if step % 2 else 0), 150), rw=(225, 170))
        r = det.detect("c-fight", [p1, p2], calm_flow, people_count=2, now_sec=step * 0.15)
        fight_alerts.extend(r.alerts)

    assert any(a.hazard_type == HazardType.VIOLENCE for a in fight_alerts)


def test_stampede_panic_detector_flags_radial_outward_scatter():
    det = ViolencePanicDetector(enabled=True, panic_radial_thresh=0.40)

    # Establish calm baseline
    calm = OpticalFlowStats(mean_speed=1.0, radial_panic_score=0.05, turbulence_tau_flow=0.15, active_pixel_ratio=0.12)
    for i in range(6):
        r = det.detect("c-crowd", [], calm, people_count=10, now_sec=i * 0.2)
        assert not r.panic_active

    # Sudden outward panic scatter across 4 frames -> STAMPEDE_PANIC alert!
    panic = OpticalFlowStats(mean_speed=5.4, radial_panic_score=0.68, turbulence_tau_flow=0.82, active_pixel_ratio=0.45)
    panic_alerts = []
    for i in range(6, 11):
        r = det.detect("c-crowd", [], panic, people_count=12, cpi_score=72.0, now_sec=i * 0.2)
        panic_alerts.extend(r.alerts)

    assert any(a.hazard_type == HazardType.STAMPEDE_PANIC for a in panic_alerts)


def test_event_clip_extraction_endpoint(tmp_path, monkeypatch):
    if not find_ffmpeg_executable():
        return
    vid = str(uuid.uuid4())
    proc_dir = tmp_path / "processed"
    vdir = proc_dir / vid
    vdir.mkdir(parents=True)
    ann = vdir / "annotated.mp4"
    w = H264VideoWriter(str(ann), fps=10.0, width=160, height=120)
    for i in range(40):  # 4 seconds
        w.write(np.full((120, 160, 3), (i * 5, 100, 180), dtype=np.uint8))
    w.release()

    result = {
        "video_id": vid,
        "filename": "demo.mp4",
        "status": "completed",
        "events": [{"event_id": "EV-001", "peak_at_sec": 2.0, "first_indication_sec": 1.0}],
    }
    (vdir / "result.json").write_text(json.dumps(result), encoding="utf-8")

    # Direct helper check
    direct_out = tmp_path / "direct_clip.mp4"
    assert extract_event_clip_from_video(str(ann), str(direct_out), center_sec=2.0, pre_seconds=1.0, post_seconds=1.0)
    assert direct_out.stat().st_size > 200

    # REST endpoint check
    from backend.reporting import router as rep_router
    monkeypatch.setattr(rep_router, "_PROCESSED_DIR", proc_dir)
    with TestClient(app) as client:
        r = client.get(f"/api/videos/{vid}/events/EV-001/clip?pre_seconds=1&post_seconds=1")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("video/mp4")
        assert len(r.content) > 200

        assert client.get("/api/forensics/clips").status_code == 200
        ms = client.get("/api/models/status").json()
        assert ms["violence_panic_detector"]["enabled"] is True
        assert ms["clip_recorder"]["pre_seconds"] == 10.0
        assert ms["clip_recorder"]["post_seconds"] == 10.0
