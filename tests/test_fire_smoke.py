"""Unit tests for reusable k-of-N temporal persistence filter & FireSmokeDetector."""
import numpy as np
from backend.hazards.fire_smoke import FireSmokeDetector, TemporalPersistenceFilter


def test_k_of_n_blocks_isolated_spikes():
    f = TemporalPersistenceFilter(k=4, n=6)
    seq = [True, False, True, False, False, True]  # max 3 of 6
    results = [f.update("cam1:fire", h)[0] for h in seq]
    assert not any(results), "3-of-6 must NOT trigger 4-of-6 persistence filter"


def test_k_of_n_confirms_persistent_hazard():
    f = TemporalPersistenceFilter(k=4, n=6)
    seq = [True, False, True, True, True]  # 4th hit triggers confirmation
    results = [f.update("cam1:smoke", h)[0] for h in seq]
    assert results == [False, False, False, False, True]


def test_black_frame_emits_no_alerts():
    det = FireSmokeDetector(model_path="", persistence_k=4, persistence_n=6)
    blank = np.zeros((360, 640, 3), dtype=np.uint8)
    for _ in range(6):
        res = det.detect(blank, camera_id="test-blank")
        assert res.mode_used == "heuristic"
        assert not res.fire_confirmed and not res.smoke_confirmed
        assert res.alerts == []
