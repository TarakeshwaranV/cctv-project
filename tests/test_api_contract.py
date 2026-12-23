"""API Contract & WebSocket Smoke Tests (Gate G1 Verification)."""
from fastapi.testclient import TestClient

from backend.api.api_server import app


def test_api_contract_endpoints():
    with TestClient(app) as client:
        # 1. Health
        r = client.get("/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert "device" in body and "fire_detector_mode" in body

        # 2. Register simulator camera
        reg = client.post("/api/cameras/register", json={
            "name": "Smoke Test Cam",
            "source_type": "simulator",
            "source_uri": "sim",
            "location_label": "Test Corridor",
            "roi_area_m2": 30.0,
        })
        assert reg.status_code == 200
        cid = reg.json()["camera_id"]

        # 3. List cameras
        cams = client.get("/api/cameras")
        assert cams.status_code == 200
        assert any(c["camera_id"] == cid for c in cams.json())

        # 4. Save polygon zone
        z = client.put(f"/api/cameras/{cid}/zones", json=[{
            "zone_id": "exit-1",
            "name": "Main Exit",
            "zone_type": "exit",
            "points": [[0.1, 0.1], [0.5, 0.1], [0.5, 0.9], [0.1, 0.9]],
            "area_m2": 20.0,
            "max_capacity": 10,
        }])
        assert z.status_code == 200 and len(z.json()["zones"]) == 1

        # 5. Toggle privacy & flood mode
        priv = client.put(f"/api/cameras/{cid}/privacy?blur_enabled=true&plate_mask_enabled=false")
        assert priv.status_code == 200 and priv.json()["plate_mask_enabled"] is False
        fl = client.put(f"/api/cameras/{cid}/flood_mode?enabled=true")
        assert fl.status_code == 200 and fl.json()["flood_mode_enabled"] is True

        # 6. Commander search & offline playbook
        sr = client.post("/api/commander/search", json={"query": "fire smoke"})
        assert sr.status_code == 200 and "hits" in sr.json()

        pb = client.post("/api/commander/playbook", json={
            "hazard_type": "crowd_crush",
            "severity": "CRITICAL",
            "camera_id": cid,
            "location_label": "Test Corridor",
            "cpi_score": 90.0,
            "language": "en",
        })
        assert pb.status_code == 200 and len(pb.json()["immediate_actions"]) >= 1

        # 7. Telemetry
        tm = client.get("/api/telemetry")
        assert tm.status_code == 200 and tm.json()["vram_total_mb"] > 0

        # 8. WebSocket /ws/events connects & receives initial status frame
        with client.websocket_connect("/ws/events") as ws:
            msg = ws.receive_json()
            assert msg["event"] == "status" and msg["payload"]["connected"] is True

        # 9. Clean up camera
        rm = client.delete(f"/api/cameras/{cid}")
        assert rm.status_code == 200 and rm.json()["deleted"] is True
