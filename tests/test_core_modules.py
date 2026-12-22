"""Unit tests covering TarakeshwaranV's 75% core backend modules (zero GPU required)."""
import numpy as np

from backend.commander.semantic_search import SemanticTimelineSearch
from backend.commander.vlm_router import VLMRouter
from backend.core.schemas import (
    AlertEvent,
    BoundingBox,
    CameraRegisterRequest,
    CameraSourceType,
    CommanderSearchRequest,
    HazardType,
    LLMProviderUsed,
    PlaybookLanguage,
    PlaybookRequest,
    Severity,
    ZonePolygon,
    ZoneType,
)
from backend.crowd_physics.cpi_engine import CPIEngine
from backend.crowd_physics.optical_flow import OpticalFlowAnalyzer, OpticalFlowStats
from backend.hazards.blocked_exit import ZoneMonitor
from backend.hazards.fall_detector import FallDetector
from backend.hazards.flood_bag import FloodAndBagDetector
from backend.multicam.spillover import SpilloverCorrelator
from backend.privacy.pii_redactor import PIIRedactor
from backend.video_processing.camera_manager import CameraManager


def test_pii_redactor_blurs_person_head_region():
    red = PIIRedactor(blur_mode="pixelate")
    frame = np.random.randint(0, 255, (240, 320, 3), dtype=np.uint8)
    res = red.redact(frame, enabled=True, mask_plates=False, extra_person_boxes=[(100, 40, 180, 220)])
    assert res.frame_red.shape == frame.shape
    assert not np.array_equal(res.frame_red, frame)


def test_optical_flow_and_cpi_bounds():
    flow = OpticalFlowAnalyzer()
    f1 = np.zeros((240, 320, 3), dtype=np.uint8)
    f2 = f1.copy()
    assert flow.compute(f1, "c1").turbulence_tau_flow == 0.0
    st = flow.compute(f2, "c1")
    assert 0.0 <= st.turbulence_tau_flow <= 1.0

    cpi = CPIEngine()
    metrics, alert = cpi.update(
        "c1", people_count=180, roi_area_m2=25.0,
        flow_stats=OpticalFlowStats(turbulence_tau_flow=0.95, velocity_var_norm=0.90),
        now_sec=10.0,
    )
    assert 0.0 <= metrics.cpi_score <= 100.0
    assert metrics.risk_level in (Severity.HIGH, Severity.CRITICAL)
    assert alert is not None


def test_fall_torso_angle_upright_vs_horizontal():
    kpts_up = np.zeros((17, 2))
    confs = np.ones(17)
    kpts_up[5], kpts_up[6] = [100, 50], [120, 50]
    kpts_up[11], kpts_up[12] = [100, 130], [120, 130]
    assert FallDetector.compute_torso_angle_deg(kpts_up, confs) < 10.0

    kpts_flat = np.zeros((17, 2))
    kpts_flat[5], kpts_flat[6] = [50, 100], [50, 120]
    kpts_flat[11], kpts_flat[12] = [130, 102], [130, 122]
    assert FallDetector.compute_torso_angle_deg(kpts_flat, confs) > 75.0


def test_zone_monitor_restricted_and_blocked_exit():
    zm = ZoneMonitor(block_dwell_sec=5.0)
    z_rest = ZonePolygon(zone_id="z1", name="Elec", zone_type=ZoneType.RESTRICTED, points=[(0, 0), (0.5, 0), (0.5, 1), (0, 1)])
    p_in = BoundingBox(x1=50, y1=50, x2=100, y2=200, label="person", confidence=0.9, track_id=1)
    alerts = zm.evaluate("c1", [z_rest], (300, 400), [p_in], [], [], now_sec=1.0)
    assert len(alerts) == 1 and alerts[0].hazard_type == HazardType.RESTRICTED_ENTRY

    z_exit = ZonePolygon(zone_id="z2", name="Exit A", zone_type=ZoneType.EXIT, points=[(0.5, 0), (1, 0), (1, 1), (0.5, 1)])
    blocker = BoundingBox(x1=250, y1=100, x2=350, y2=250, label="car", confidence=0.9)
    assert zm.evaluate("c1", [z_exit], (300, 400), [], [blocker], [], now_sec=1.0) == []
    out = zm.evaluate("c1", [z_exit], (300, 400), [], [blocker], [], now_sec=7.0)
    assert len(out) == 1 and out[0].hazard_type == HazardType.BLOCKED_EXIT


def test_unattended_bag_timer():
    fb = FloodAndBagDetector()
    fb.bag_seconds = 5.0
    bag = BoundingBox(x1=50, y1=50, x2=80, y2=80, label="backpack", confidence=0.85, track_id=9)
    far_person = BoundingBox(x1=350, y1=50, x2=390, y2=180, label="person", confidence=0.9, track_id=1)
    assert fb.detect_unattended_bags("c1", [bag], [far_person], now_sec=0.0) == []
    alerts = fb.detect_unattended_bags("c1", [bag], [far_person], now_sec=6.0)
    assert len(alerts) == 1 and alerts[0].hazard_type == HazardType.UNATTENDED_ITEM


def test_spillover_correlator():
    sc = SpilloverCorrelator(delta_t_sec=45.0, cpi_trigger=50.0)
    cue = np.ones(96, dtype=np.float32)
    cue /= np.linalg.norm(cue)
    links = {"cam-01": ["cam-02"], "cam-02": []}
    m1 = CPIEngine().update("cam-01", 120, 20.0, OpticalFlowStats(0.8, 0.8, 0.8, 0.8, 0.8, 0.5), now_sec=1.0)[0]
    sc.update(m1, ["cam-02"], {1: cue}, links, now_sec=1.0)
    m2 = CPIEngine().update("cam-02", 110, 20.0, OpticalFlowStats(0.7, 0.7, 0.7, 0.7, 0.7, 0.4), now_sec=12.0)[0]
    alerts = sc.update(m2, [], {2: cue}, links, now_sec=12.0)
    assert len(alerts) == 1 and alerts[0].hazard_type == HazardType.SPILLOVER


def test_vlm_router_offline_and_semantic_search():
    vr = VLMRouter()
    vr.settings.llm_provider = "local_offline"
    pb = vr.generate_playbook(PlaybookRequest(hazard_type=HazardType.FIRE, severity=Severity.CRITICAL, camera_id="c1", language=PlaybookLanguage.EN))
    assert pb.provider_used == LLMProviderUsed.LOCAL_OFFLINE

    idx = SemanticTimelineSearch()
    idx.index(AlertEvent(alert_id="a1", camera_id="c1", hazard_type=HazardType.SMOKE, severity=Severity.HIGH, confidence=0.88, summary="Early smoke plume near West Gate"))
    idx.index(AlertEvent(alert_id="a2", camera_id="c2", hazard_type=HazardType.FALL, severity=Severity.HIGH, confidence=0.91, summary="Person collapsed at staircase"))
    res = idx.search(CommanderSearchRequest(query="smoke West Gate"))
    assert res.total_hits >= 1 and res.hits[0].alert_id == "a1"


def test_camera_manager_simulator_source():
    cm = CameraManager()
    cfg = cm.register(CameraRegisterRequest(name="Sim", source_type=CameraSourceType.SIMULATOR, source_uri="sim"), camera_id="sim-01", auto_start=False)
    assert cfg.camera_id == "sim-01"
    assert len(cm.list_statuses()) == 1
    cm.shutdown()
