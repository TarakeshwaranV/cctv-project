"""Tests for the fine-tuned Weapon / Threat Detector (gun, knife, grenade, explosive)."""
from __future__ import annotations

import numpy as np
from fastapi.testclient import TestClient

from backend.api.api_server import app
from backend.core.schemas import Severity
from backend.hazards.weapon_detector import WeaponDetector


def test_weapon_detector_loads_finetuned_model_and_blank_frame_is_clean():
    det = WeaponDetector()
    assert det.mode == "yolo_finetuned"
    assert det.runtime in ("onnx", "pytorch")
    lower_classes = {c.lower() for c in det.classes}
    assert "gun" in lower_classes and "knife" in lower_classes

    blank = np.zeros((360, 640, 3), dtype=np.uint8)
    for _ in range(5):
        res = det.detect(blank, camera_id="test-blank-weapon")
        assert res.alerts == []
        assert not res.confirmed


def test_weapon_severity_grading():
    assert WeaponDetector._classify_severity(["gun"], 0.50) == Severity.CRITICAL
    assert WeaponDetector._classify_severity(["grenade"], 0.50) == Severity.CRITICAL
    assert WeaponDetector._classify_severity(["knife"], 0.50) == Severity.HIGH
    assert WeaponDetector._classify_severity(["sword"], 0.55) == Severity.HIGH
    assert WeaponDetector._classify_severity(["knife"], 0.85) == Severity.CRITICAL


def test_weapon_api_status_and_health():
    with TestClient(app) as client:
        h = client.get("/health").json()
        assert h["weapon_detector_mode"] == "yolo_finetuned"
        assert "weapon_gun_knife" in h["weapon_model"]

        ms = client.get("/api/models/status").json()
        wd = ms["weapon_detector"]
        assert wd["enabled"] is True
        assert wd["mode"] == "yolo_finetuned"
        assert "gun" in [c.lower() for c in wd["classes"]]
