"""
FastAPI Backend Server - Frozen Gate G1 Contract + Live 24/7 Pipeline + Full Audit Suite

Serves:
  - Camera registration, connectivity test, SQLite 24/7 persistence, privacy/detector toggles,
    zone polygons, live redacted MJPEG streams, snapshots, and time-series metrics history
  - Real-time 1 Hz WebSocket event stream (`/ws/events`)
  - Uploaded video multi-hazard analysis (Fire, Smoke, Crowd Pressure/Surge/Crush, Fall,
    Waterlogging, Unattended/Lost Goods, Blocked Exit, Restricted Entry) with:
      * Browser-playable H.264 MP4 output (`yuv420p`, `+faststart`)
      * Adaptive speed mode (`fast` | `balanced` | `full`)
      * Deduplicated hazard events with exact video timestamps, severity levels & evidence images
      * Side-by-side source streaming & combined H.264 comparison export
      * SHA-256 integrity hashes & full model provenance
  - Auto-mounted routers:
      * `backend.forensics.router` (SHA-256 hash chain + redacted snapshots)
      * `backend.reporting.router` (PDF, CSV, JSON audit reports & video history)
      * `backend.simulator.router` (live synthetic scenario injection)
  - Incident Commander semantic search & Groq -> Gemini -> Offline (EN/HI/TA) playbooks
  - Preserves legacy `/upload` endpoint.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from backend.alerts.manager import alert_manager
from backend.api.pipeline_runner import AdaptivePipelineRunner
from backend.commander.semantic_search import SemanticTimelineSearch
from backend.commander.vlm_router import VLMRouter
from backend.core.config import get_settings
from backend.core.database import VideoAnalysisRow, get_session, utc_now_iso
from backend.core.schemas import (
    AlertEvent,
    CameraConfig,
    CameraRegisterRequest,
    CameraStatusResponse,
    CommanderSearchRequest,
    CommanderSearchResponse,
    PlaybookRequest,
    PlaybookResponse,
    TelemetrySnapshot,
    WebSocketEvent,
    ZonePolygon,
)
from backend.crowd_physics.cpi_engine import CPIEngine
from backend.crowd_physics.optical_flow import OpticalFlowAnalyzer
from backend.detection.yolo_tracker import DetectionFrame, YOLOByteTracker
from backend.forensics.vault import sha256_file
from backend.hazards.blocked_exit import ZoneMonitor
from backend.hazards.event_aggregator import HazardEventAggregator, compute_severity_score, format_video_time
from backend.hazards.fall_detector import FallDetector
from backend.hazards.fire_smoke import FireSmokeDetectionResult, FireSmokeDetector
from backend.hazards.flood_bag import FloodAndBagDetector
from backend.hazards.violence_panic import ViolencePanicDetector, ViolencePanicResult
from backend.hazards.weapon_detector import WeaponDetectionResult, WeaponDetector
from backend.multicam.spillover import SpilloverCorrelator
from backend.privacy.pii_redactor import PIIRedactor
from backend.video_processing.camera_manager import (
    CameraManager,
    mask_uri_credentials,
    probe_camera_stream,
)
from backend.video_processing.clip_recorder import clip_recorder
from backend.video_processing.video_encoder import (
    H264VideoWriter,
    build_side_by_side_video,
    find_ffmpeg_executable,
)
from backend.video_processing.video_loader import (
    get_video_path,
    save_uploaded_video,
)

settings = get_settings()
logger = logging.getLogger(__name__)
_VIDEO_PROCESSED_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "data", "processed")
)
_ORIGINAL_CV2_VIDEO_WRITER = cv2.VideoWriter
_VIDEO_MAX_PREVIEWS = 12
_video_jobs: Dict[str, Dict[str, Any]] = {}
_video_jobs_lock = threading.Lock()
_frame_processing_lock = threading.Lock()
_video_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="video-analysis")


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    global _event_loop
    _event_loop = asyncio.get_running_loop()
    # Initialize DB & mount simulator frame generator
    try:
        from backend.simulator.router import simulator
        camera_manager.set_sim_provider(simulator.render_frame)
    except Exception:
        pass
    # Wire alert hook to SHA-256 forensic vault & webhooks
    pipeline_runner.register_alert_hook(
        lambda ev, frm: alert_manager.handle_alert(ev, frm)
    )
    # Restore persisted 24/7 cameras
    if settings.camera_persist_enabled:
        camera_manager.load_persisted_cameras(auto_start=True)
    pipeline_runner.start()
    try:
        yield
    finally:
        pipeline_runner.stop()
        clip_recorder.flush_all(sync=False)
        camera_manager.shutdown()


app = FastAPI(
    title="Privacy-First Multi-Hazard Disaster & Crowd Crush Early-Warning API",
    version="2.0.0",
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ------------------------------------------------------------------------------
# Core Shared Singletons
# ------------------------------------------------------------------------------
camera_manager = CameraManager()
pii_redactor = PIIRedactor()
yolo_tracker = YOLOByteTracker()
flow_analyzer = OpticalFlowAnalyzer()
cpi_engine = CPIEngine()
fire_detector = FireSmokeDetector()
fall_detector = FallDetector()
zone_monitor = ZoneMonitor()
flood_bag_detector = FloodAndBagDetector()
violence_panic_detector = ViolencePanicDetector()
weapon_detector = WeaponDetector()
spillover_correlator = SpilloverCorrelator()
vlm_router = VLMRouter()
search_index = SemanticTimelineSearch()

_ws_clients: Set[WebSocket] = set()
_latest_redacted_frames: Dict[str, np.ndarray] = {}
_latest_annotated_frames: Dict[str, np.ndarray] = {}
_recent_alerts: List[AlertEvent] = []
_frame_counter: int = 0
_last_latency_ms: float = 0.0
_event_loop: Optional[asyncio.AbstractEventLoop] = None


def _try_mount_prem_routers() -> List[str]:
    """Mount forensics, reporting, and simulator routers."""
    mounted: List[str] = []
    for mod_path in [
        "backend.forensics.router",
        "backend.reporting.router",
        "backend.simulator.router",
    ]:
        try:
            m = __import__(mod_path, fromlist=["router"])
            if hasattr(m, "router"):
                app.include_router(m.router)
                mounted.append(mod_path)
        except Exception as exc:
            logger.warning("Could not mount router %s: %s", mod_path, exc)
    return mounted


_mounted_prem_routers = _try_mount_prem_routers()


async def _broadcast_ws(event_type: str, payload: Dict[str, Any]) -> None:
    if not _ws_clients:
        return
    msg = WebSocketEvent(event=event_type, payload=payload).model_dump_json()
    dead: List[WebSocket] = []
    for ws in list(_ws_clients):
        try:
            await ws.send_text(msg)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _ws_clients.discard(ws)


def _reset_upload_detectors(camera_id: str) -> None:
    """Clear per-camera state so each uploaded video starts clean."""
    pii_redactor.reset_camera(camera_id)
    yolo_tracker.reset_tracker()
    fire_detector.reset_camera(camera_id)
    fall_detector.reset_camera(camera_id)
    zone_monitor.reset_camera(camera_id)
    flood_bag_detector.reset_camera(camera_id)
    violence_panic_detector.reset_camera(camera_id)
    weapon_detector.reset_camera(camera_id)


def _draw_overlays(
    frame_red: np.ndarray,
    det: DetectionFrame,
    flow_stats: Any,
    fire_res: FireSmokeDetectionResult,
    weapon_res: Optional[WeaponDetectionResult],
    fallen_boxes: List[Any],
    vp_res: Optional[ViolencePanicResult],
    hazard_alerts: List[AlertEvent],
    cfg: Optional[CameraConfig],
    metrics: Any,
    emitted: List[AlertEvent],
    blur: bool,
    video_time_sec: Optional[float] = None,
) -> np.ndarray:
    vis = cpi_engine.draw_heatmap(frame_red, det.people, alpha=0.26)
    vis = flow_analyzer.draw_vectors(vis, flow_stats, step=24)
    vis = yolo_tracker.draw_tracks(vis, det)
    vis = fire_detector.draw_overlays(vis, fire_res)
    if weapon_res is not None and weapon_res.boxes:
        vis = weapon_detector.draw_overlays(vis, weapon_res)
    if fallen_boxes:
        vis = fall_detector.draw_overlays(vis, fallen_boxes)
    if vp_res is not None and (vp_res.violence_boxes or vp_res.panic_active):
        vis = violence_panic_detector.draw_overlays(vis, vp_res)
    water_bag_alerts = [
        a for a in hazard_alerts if a.hazard_type.value in ("waterlogging", "unattended_item")
    ]
    if water_bag_alerts:
        vis = flood_bag_detector.draw_overlays(vis, water_bag_alerts)
    if cfg and cfg.zones:
        vis = zone_monitor.draw_zones(vis, cfg.zones)

    # Semi-transparent top HUD bar for crisp legibility on side-by-side playback
    h, w = vis.shape[:2]
    bar_h = 56
    overlay = vis.copy()
    cv2.rectangle(overlay, (0, 0), (w, bar_h), (12, 16, 24), -1)
    vis = cv2.addWeighted(overlay, 0.62, vis, 0.38, 0)

    hud_color = (
        (60, 60, 255)
        if metrics.cpi_score >= 85
        else (0, 165, 255)
        if metrics.cpi_score >= 70
        else (80, 230, 140)
    )
    time_part = f" | {format_video_time(video_time_sec)}" if video_time_sec is not None else ""
    cv2.putText(
        vis,
        f"PEOPLE: {len(det.people)} | DENSITY: {metrics.density_rho_per_m2:.2f}/m2 | "
        f"CPI: {metrics.cpi_score:.1f} [{metrics.risk_level.value}]{time_part}",
        (10, 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.54,
        hud_color,
        2,
        cv2.LINE_AA,
    )
    hazard_labels = sorted({event.hazard_type.value.replace("_", " ").upper() for event in emitted})
    warning_color = (70, 70, 255) if hazard_labels else (110, 225, 150)
    cv2.putText(
        vis,
        f"ALERTS: {', '.join(hazard_labels) if hazard_labels else 'NONE'} | "
        f"ITEMS: {len(det.bags)} | PII BLUR: {'ON' if blur else 'OFF'} | FIRE: {fire_detector.mode.upper()}",
        (10, 44),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.46,
        warning_color,
        1,
        cv2.LINE_AA,
    )
    return vis


def _process_single_frame_impl(
    camera_id: str,
    frame: np.ndarray,
    blur: bool = True,
    overlays: bool = True,
    analysis_result: Optional[Dict[str, Any]] = None,
    strict_models: bool = False,
    video_time_sec: Optional[float] = None,
    enable_waterlogging: Optional[bool] = None,
    enable_fall: Optional[bool] = None,
    enable_unattended: bool = True,
    enable_violence_panic: Optional[bool] = None,
    enable_weapons: Optional[bool] = None,
    unattended_threshold_sec: Optional[float] = None,
    run_heavy_models: bool = True,
    cached_state: Optional[Dict[str, Any]] = None,
) -> np.ndarray:
    """Run privacy gate + tracking/physics/multi-hazard checks on one frame."""
    global _frame_counter, _last_latency_ms
    t0 = time.perf_counter()
    worker = camera_manager.get_worker(camera_id)
    cfg = worker.config if worker else None

    # 1. Edge Privacy Gate FIRST (raw frames stay strictly in RAM)
    cached_det = cached_state.get("det") if cached_state else None
    has_vehicles = bool(cached_det.vehicles) if cached_det is not None else True
    red_res = pii_redactor.redact(
        frame,
        enabled=(blur and (cfg.privacy_blur_enabled if cfg else True)),
        mask_plates=(cfg.plate_mask_enabled if cfg else True),
        extra_person_boxes=cached_det.person_xyxy if cached_det is not None else None,
        camera_id=camera_id,
        run_detection=run_heavy_models,
        has_vehicles=has_vehicles,
    )
    frame_red = red_res.frame_red

    # 2. Optical flow (CPU, zero extra VRAM)
    flow_stats = flow_analyzer.compute(frame_red, camera_id=camera_id)

    # 3. YOLO26n/11n/8n + ByteTrack (supports adaptive skipping with cached overlay reuse)
    det = DetectionFrame()
    if run_heavy_models or not cached_state or "det" not in cached_state:
        try:
            det = yolo_tracker.track(frame_red, compute_cues=True)
        except Exception as exc:
            if strict_models:
                raise RuntimeError(f"YOLO object detection failed: {exc}") from exc
        if cached_state is not None:
            cached_state["det"] = det
    else:
        det = cached_state["det"]

    # 4. Crowd Pressure Index (CPI) + Surge Forecast (video-time aware!)
    roi_area = cfg.roi_area_m2 if cfg else 40.0
    metrics, cpi_alert = cpi_engine.update(
        camera_id=camera_id,
        people_count=len(det.people),
        roi_area_m2=roi_area,
        flow_stats=flow_stats,
        now_sec=video_time_sec,
    )

    # 5. Multi-Hazard checks
    do_fire = worker.fire_detection_enabled if worker is not None else True
    do_flood = (
        enable_waterlogging
        if enable_waterlogging is not None
        else (cfg.flood_mode_enabled if cfg else settings.flood_mode_enabled)
    )
    do_fall = (
        enable_fall
        if enable_fall is not None
        else (worker.fall_detection_enabled if worker is not None else True)
    )
    do_unattended = (
        worker.unattended_detection_enabled if worker is not None else enable_unattended
    )

    fire_res = FireSmokeDetectionResult(mode_used=fire_detector.mode)
    if do_fire:
        if run_heavy_models or not cached_state or "fire_res" not in cached_state:
            fire_res = fire_detector.detect(
                frame_red,
                camera_id=camera_id,
                cpi_score=metrics.cpi_score,
                video_time_sec=video_time_sec,
            )
            if cached_state is not None:
                cached_state["fire_res"] = fire_res
        else:
            fire_res = cached_state["fire_res"]

    # Weapon / Threat Detection (gun, knife, grenade, explosive)
    do_weapon = settings.weapon_enabled if enable_weapons is None else enable_weapons
    weapon_res = WeaponDetectionResult(mode_used=weapon_detector.mode)
    if do_weapon:
        if run_heavy_models or not cached_state or "weapon_res" not in cached_state:
            weapon_res = weapon_detector.detect(
                frame_red,
                camera_id=camera_id,
                cpi_score=metrics.cpi_score,
                video_time_sec=video_time_sec,
            )
            if cached_state is not None:
                cached_state["weapon_res"] = weapon_res
        else:
            weapon_res = cached_state["weapon_res"]

    # Fall + Violence/Fight/Stampede-Panic detection
    # Reuses the SINGLE yolo26n-pose pass + optical flow stats (zero extra model cost!).
    do_vp = settings.video_enable_violence_panic if enable_violence_panic is None else enable_violence_panic
    fallen_boxes: List[Any] = []
    fall_alerts: List[AlertEvent] = []
    poses_for_vp: List[Any] = []
    if (do_fall or do_vp) and det.people:
        if run_heavy_models or not cached_state or "fallen_boxes" not in cached_state:
            try:
                fallen_boxes, fall_alerts = fall_detector.detect(
                    frame_red,
                    camera_id=camera_id,
                    cpi_score=metrics.cpi_score,
                    now_sec=video_time_sec,
                )
                poses_for_vp = list(fall_detector.last_poses)
            except Exception as exc:
                logger.debug("Fall/pose detector skipped on frame: %s", exc)
            if cached_state is not None:
                cached_state["fallen_boxes"] = fallen_boxes
                cached_state["fall_alerts"] = fall_alerts
                cached_state["poses_for_vp"] = poses_for_vp
        else:
            fallen_boxes = cached_state.get("fallen_boxes", [])
            fall_alerts = cached_state.get("fall_alerts", [])
            poses_for_vp = cached_state.get("poses_for_vp", [])
    if not do_fall:
        fallen_boxes, fall_alerts = [], []

    vp_res = ViolencePanicResult()
    if do_vp and (run_heavy_models or not cached_state or "vp_res" not in cached_state):
        vp_res = violence_panic_detector.detect(
            camera_id=camera_id,
            poses=poses_for_vp,
            flow_stats=flow_stats,
            people_count=len(det.people),
            cpi_score=metrics.cpi_score,
            now_sec=video_time_sec,
        )
        if cached_state is not None:
            cached_state["vp_res"] = vp_res
    elif cached_state is not None and "vp_res" in cached_state:
        vp_res = cached_state["vp_res"]

    zone_alerts = zone_monitor.evaluate(
        camera_id=camera_id,
        zones=cfg.zones if cfg else [],
        frame_shape=frame_red.shape[:2],
        people=det.people,
        vehicles=det.vehicles,
        bags=det.bags,
        cpi_score=metrics.cpi_score,
        now_sec=video_time_sec,
    )

    flood_alert = None
    if do_flood:
        if run_heavy_models or not cached_state or "flood_alert" not in cached_state:
            flood_alert = flood_bag_detector.detect_waterlogging(
                frame_red,
                camera_id=camera_id,
                enabled=True,
                cpi_score=metrics.cpi_score,
                video_time_sec=video_time_sec,
            )
            if cached_state is not None:
                cached_state["flood_alert"] = flood_alert
        else:
            flood_alert = cached_state.get("flood_alert")

    bag_alerts: List[AlertEvent] = []
    if do_unattended and (det.bags or not run_heavy_models):
        bag_alerts = flood_bag_detector.detect_unattended_bags(
            camera_id=camera_id,
            bags=det.bags,
            people=det.people,
            cpi_score=metrics.cpi_score,
            now_sec=video_time_sec,
            dwell_threshold_sec=unattended_threshold_sec,
        )

    # 6. Collect alerts
    emitted: List[AlertEvent] = []
    if cpi_alert:
        emitted.append(cpi_alert)
    emitted.extend(fire_res.alerts)
    emitted.extend(weapon_res.alerts)
    emitted.extend(fall_alerts)
    emitted.extend(vp_res.alerts)
    emitted.extend(zone_alerts)
    if flood_alert:
        emitted.append(flood_alert)
    emitted.extend(bag_alerts)

    # Update cross-camera spillover links
    all_links = {
        s.camera_id: camera_manager.get_worker(s.camera_id).config.linked_camera_ids
        for s in camera_manager.list_statuses()
        if camera_manager.get_worker(s.camera_id) is not None
    }
    spill_alerts = spillover_correlator.update(
        metrics=metrics,
        linked_camera_ids=cfg.linked_camera_ids if cfg else [],
        appearance_cues=det.appearance_cues,
        all_links=all_links,
        now_sec=video_time_sec,
    )
    emitted.extend(spill_alerts)

    if analysis_result is not None:
        analysis_result.update({
            "metrics": metrics.model_dump(mode="json"),
            "counts": {
                "people": len(det.people),
                "bags": len(det.bags),
                "vehicles": len(det.vehicles),
            },
            "alerts": [event.model_dump(mode="json") for event in emitted],
            "analyzed": bool(run_heavy_models),
        })

    if emitted:
        for ev in emitted:
            search_index.index(ev)
            _recent_alerts.append(ev)
            if len(_recent_alerts) > 500:
                _recent_alerts.pop(0)
            if worker is not None:  # Live camera alert dispatch
                pipeline_runner.dispatch_alert(ev, frame_red)
            if _event_loop and _ws_clients:
                asyncio.run_coroutine_threadsafe(_broadcast_ws("alert", ev.model_dump()), _event_loop)
    else:
        vlm_router.record_local_only_frame()

    pipeline_runner.dispatch_metrics(metrics)

    if worker:
        worker.latest_cpi = metrics.cpi_score
        worker.active_hazards = list({ev.hazard_type for ev in emitted})
        worker.record_metrics({
            "timestamp_utc": metrics.timestamp_utc,
            "people_count": metrics.people_count,
            "density_rho_per_m2": metrics.density_rho_per_m2,
            "cpi_score": metrics.cpi_score,
            "risk_level": metrics.risk_level.value,
            "hazards": [ev.hazard_type.value for ev in emitted],
        })

    _latest_redacted_frames[camera_id] = frame_red
    _frame_counter += 1
    _last_latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    if _event_loop and _ws_clients and (_frame_counter % 10 == 0):
        asyncio.run_coroutine_threadsafe(_broadcast_ws("metrics", metrics.model_dump()), _event_loop)

    if not overlays:
        if worker is not None:
            clip_recorder.push_frame(camera_id, frame_red)
        _latest_annotated_frames[camera_id] = frame_red
        return frame_red

    vis = _draw_overlays(
        frame_red=frame_red,
        det=det,
        flow_stats=flow_stats,
        fire_res=fire_res,
        weapon_res=weapon_res,
        fallen_boxes=fallen_boxes,
        vp_res=vp_res,
        hazard_alerts=emitted,
        cfg=cfg,
        metrics=metrics,
        emitted=emitted,
        blur=blur,
        video_time_sec=video_time_sec,
    )
    if worker is not None:
        clip_recorder.push_frame(camera_id, vis)
    _latest_annotated_frames[camera_id] = vis
    return vis


def _process_single_frame(
    camera_id: str,
    frame: np.ndarray,
    blur: bool = True,
    overlays: bool = True,
    analysis_result: Optional[Dict[str, Any]] = None,
    strict_models: bool = False,
    **kwargs: Any,
) -> np.ndarray:
    with _frame_processing_lock:
        return _process_single_frame_impl(
            camera_id,
            frame,
            blur=blur,
            overlays=overlays,
            analysis_result=analysis_result,
            strict_models=strict_models,
            **kwargs,
        )


pipeline_runner = AdaptivePipelineRunner(
    get_camera_ids=lambda: [c.camera_id for c in camera_manager.list_statuses()],
    get_frame=camera_manager.get_frame,
    get_cpi=lambda cid: (camera_manager.get_worker(cid).latest_cpi if camera_manager.get_worker(cid) else 0.0),
    has_hazards=lambda cid: bool(camera_manager.get_worker(cid).active_hazards) if camera_manager.get_worker(cid) else False,
    process_frame=_process_single_frame,
)


@app.get("/health")
async def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "version": "2.0.0",
        "device": settings.resolved_device,
        "fp16_active": settings.resolved_fp16,
        "input_size": settings.resolved_input_size,
        "yolo_model": os.path.basename(yolo_tracker.loaded_model_path),
        "yolo_runtime": yolo_tracker.runtime,
        "pose_model": os.path.basename(fall_detector.loaded_model_path),
        "fire_detector_mode": fire_detector.mode,
        "fire_model": os.path.basename(fire_detector.loaded_model_path) if fire_detector.loaded_model_path else "heuristic",
        "weapon_detector_mode": weapon_detector.mode,
        "weapon_model": os.path.basename(weapon_detector.loaded_model_path) if weapon_detector.loaded_model_path else "disabled",
        "ffmpeg_available": find_ffmpeg_executable() is not None,
        "adaptive_frame_skip": pipeline_runner.adaptive_enabled,
        "prem_routers_mounted": _mounted_prem_routers,
        "active_cameras": len(camera_manager.list_statuses()),
    }


@app.get("/api/models/status")
async def models_status() -> Dict[str, Any]:
    return {
        "device": settings.resolved_device,
        "fp16_active": settings.resolved_fp16,
        "input_size": settings.resolved_input_size,
        "object_detector": {
            "model": os.path.basename(yolo_tracker.loaded_model_path),
            "runtime": yolo_tracker.runtime,
            "path": yolo_tracker.loaded_model_path,
            "conf_threshold": yolo_tracker.conf,
            "tracked_categories": ["person", "vehicles", "backpack", "handbag", "suitcase", "umbrella", "laptop", "cell phone"],
        },
        "pose_fall_detector": {
            "model": os.path.basename(fall_detector.loaded_model_path),
            "runtime": fall_detector.runtime,
            "torso_angle_deg": fall_detector.torso_angle_thresh,
            "dwell_seconds": fall_detector.t_fall_sec,
        },
        "fire_smoke_detector": {
            "mode": fire_detector.mode,
            "runtime": fire_detector.runtime,
            "model": os.path.basename(fire_detector.loaded_model_path) if fire_detector.loaded_model_path else "heuristic",
            "conf_threshold": fire_detector.conf_threshold,
            "persistence_k_of_n": f"{fire_detector.k}-of-{fire_detector.n}",
        },
        "weapon_detector": {
            "enabled": weapon_detector.enabled,
            "mode": weapon_detector.mode,
            "runtime": weapon_detector.runtime,
            "model": os.path.basename(weapon_detector.loaded_model_path) if weapon_detector.loaded_model_path else "none",
            "classes": weapon_detector.classes,
            "conf_threshold": weapon_detector.conf_threshold,
            "persistence_k_of_n": f"{weapon_detector.k}-of-{weapon_detector.n}",
            "available_alt_model": "threat_detection_yolov8n.pt (Gun, explosion, grenade, knife)",
        },
        "waterlogging_detector": {
            "mode": "hsv_specular_smoothness_k_of_n",
            "enabled_for_uploads_by_default": settings.video_enable_waterlogging,
        },
        "violence_panic_detector": {
            "enabled": violence_panic_detector.enabled,
            "mode": "pose_limb_velocity + optical_flow_radial_scatter (zero extra model cost)",
            "limb_speed_thresh_tps": violence_panic_detector.limb_speed_thresh,
            "panic_radial_thresh": violence_panic_detector.panic_radial_thresh,
            "panic_turbulence_thresh": violence_panic_detector.panic_turbulence_thresh,
        },
        "clip_recorder": {
            "enabled": clip_recorder.enabled,
            "pre_seconds": clip_recorder.pre_seconds,
            "post_seconds": clip_recorder.post_seconds,
            "buffer_fps": clip_recorder.buffer_fps,
            "max_width": clip_recorder.max_width,
        },
        "video_encoder": {
            "ffmpeg_available": find_ffmpeg_executable() is not None,
            "target_codec": "h264 (yuv420p, +faststart)" if find_ffmpeg_executable() else "opencv fallback",
        },
    }


@app.post("/api/cameras/test")
async def test_camera_connection(req: CameraRegisterRequest) -> Dict[str, Any]:
    """Test RTSP / HLS / webcam stream reachability before registering for 24/7 monitoring."""
    return probe_camera_stream(req.source_type, req.source_uri, timeout_sec=6.0)


@app.post("/api/cameras/register", response_model=CameraStatusResponse)
async def register_camera(req: CameraRegisterRequest) -> CameraStatusResponse:
    cfg = camera_manager.register(req, auto_start=True)
    return CameraStatusResponse(
        camera_id=cfg.camera_id,
        name=cfg.name,
        source_type=cfg.source_type,
        location_label=cfg.location_label,
        online=True,
        fps=0.0,
        stream_url=f"/api/cameras/{cfg.camera_id}/stream",
        privacy_blur_enabled=cfg.privacy_blur_enabled,
    )


@app.get("/api/cameras", response_model=List[CameraStatusResponse])
async def list_cameras() -> List[CameraStatusResponse]:
    return camera_manager.list_statuses()


@app.get("/api/cameras/{camera_id}")
async def get_camera_detail(camera_id: str) -> Dict[str, Any]:
    worker = camera_manager.get_worker(camera_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Camera not found")
    c = worker.config
    return {
        "camera_id": c.camera_id,
        "name": c.name,
        "source_type": c.source_type.value,
        "source_uri_masked": mask_uri_credentials(c.source_uri),
        "location_label": c.location_label,
        "linked_camera_ids": c.linked_camera_ids,
        "roi_area_m2": c.roi_area_m2,
        "online": worker.online,
        "fps": worker.measured_fps,
        "latest_cpi": worker.latest_cpi,
        "active_hazards": [h.value for h in worker.active_hazards],
        "last_error": worker.last_error,
        "last_frame_utc": worker.last_frame_utc,
        "reconnect_count": worker.reconnect_count,
        "privacy_blur_enabled": c.privacy_blur_enabled,
        "plate_mask_enabled": c.plate_mask_enabled,
        "flood_mode_enabled": c.flood_mode_enabled,
        "fall_detection_enabled": worker.fall_detection_enabled,
        "fire_detection_enabled": worker.fire_detection_enabled,
        "unattended_detection_enabled": worker.unattended_detection_enabled,
        "zones": [z.model_dump() for z in c.zones],
        "stream_url": f"/api/cameras/{c.camera_id}/stream",
        "snapshot_url": f"/api/cameras/{c.camera_id}/snapshot",
        "history_url": f"/api/cameras/{c.camera_id}/history",
    }


@app.get("/api/cameras/{camera_id}/history")
async def get_camera_history(camera_id: str, limit: int = Query(120, ge=1, le=600)) -> Dict[str, Any]:
    worker = camera_manager.get_worker(camera_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Camera not found")
    items = list(worker.metrics_history)[-limit:]
    return {"camera_id": camera_id, "count": len(items), "samples": items}


@app.get("/api/cameras/{camera_id}/snapshot")
async def get_camera_snapshot(camera_id: str) -> Response:
    worker = camera_manager.get_worker(camera_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Camera not found")
    frm = _latest_annotated_frames.get(camera_id)
    if frm is None:
        raw, _ = worker.get_latest_frame()
        if raw is None:
            raise HTTPException(status_code=503, detail="No camera frame available yet")
        frm = _process_single_frame(camera_id, raw, blur=True, overlays=True)
    ok, jpg = cv2.imencode(".jpg", frm, [cv2.IMWRITE_JPEG_QUALITY, 82])
    if not ok:
        raise HTTPException(status_code=500, detail="Could not encode snapshot")
    return Response(content=jpg.tobytes(), media_type="image/jpeg")


@app.put("/api/cameras/{camera_id}/zones", response_model=CameraConfig)
async def save_camera_zones(camera_id: str, zones: List[ZonePolygon]) -> CameraConfig:
    cfg = camera_manager.update_zones(camera_id, zones)
    if not cfg:
        raise HTTPException(status_code=404, detail="Camera not found")
    return cfg


@app.put("/api/cameras/{camera_id}/privacy", response_model=CameraConfig)
async def toggle_camera_privacy(
    camera_id: str,
    blur_enabled: bool = Query(True),
    plate_mask_enabled: Optional[bool] = Query(None),
) -> CameraConfig:
    cfg = camera_manager.set_privacy(camera_id, blur_enabled=blur_enabled, plate_enabled=plate_mask_enabled)
    if not cfg:
        raise HTTPException(status_code=404, detail="Camera not found")
    return cfg


@app.put("/api/cameras/{camera_id}/flood_mode", response_model=CameraConfig)
async def toggle_flood_mode(camera_id: str, enabled: bool = Query(...)) -> CameraConfig:
    w = camera_manager.set_detectors(camera_id, flood_mode_enabled=enabled)
    if not w:
        raise HTTPException(status_code=404, detail="Camera not found")
    return w.config


@app.put("/api/cameras/{camera_id}/detectors")
async def update_camera_detectors(
    camera_id: str,
    flood_mode_enabled: Optional[bool] = Query(None),
    fall_detection_enabled: Optional[bool] = Query(None),
    fire_detection_enabled: Optional[bool] = Query(None),
    unattended_detection_enabled: Optional[bool] = Query(None),
    privacy_blur_enabled: Optional[bool] = Query(None),
) -> Dict[str, Any]:
    w = camera_manager.set_detectors(
        camera_id,
        flood_mode_enabled=flood_mode_enabled,
        fall_detection_enabled=fall_detection_enabled,
        fire_detection_enabled=fire_detection_enabled,
        unattended_detection_enabled=unattended_detection_enabled,
        privacy_blur_enabled=privacy_blur_enabled,
    )
    if not w:
        raise HTTPException(status_code=404, detail="Camera not found")
    return {
        "camera_id": camera_id,
        "flood_mode_enabled": w.config.flood_mode_enabled,
        "fall_detection_enabled": w.fall_detection_enabled,
        "fire_detection_enabled": w.fire_detection_enabled,
        "unattended_detection_enabled": w.unattended_detection_enabled,
        "privacy_blur_enabled": w.config.privacy_blur_enabled,
    }


@app.delete("/api/cameras/{camera_id}")
async def remove_camera(camera_id: str) -> Dict[str, Any]:
    if not camera_manager.remove(camera_id):
        raise HTTPException(status_code=404, detail="Camera not found")
    _latest_redacted_frames.pop(camera_id, None)
    _latest_annotated_frames.pop(camera_id, None)
    return {"deleted": True, "camera_id": camera_id}


def _mjpeg_generator(camera_id: str, blur: bool, overlays: bool):
    last_idx = -1
    while True:
        worker = camera_manager.get_worker(camera_id)
        if not worker:
            break
        frame, idx = worker.get_latest_frame()
        if frame is None or idx == last_idx:
            time.sleep(0.03)
            continue
        last_idx = idx
        annotated = _process_single_frame(camera_id, frame, blur=blur, overlays=overlays)
        ok, jpg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 78])
        if not ok:
            continue
        yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg.tobytes() + b"\r\n")


@app.get("/api/cameras/{camera_id}/stream")
async def stream_camera(
    camera_id: str,
    blur: bool = Query(True),
    overlays: bool = Query(True),
):
    if not camera_manager.get_worker(camera_id):
        raise HTTPException(status_code=404, detail="Camera not found")
    return StreamingResponse(
        _mjpeg_generator(camera_id, blur=blur, overlays=overlays),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.post("/api/commander/search", response_model=CommanderSearchResponse)
async def commander_search(req: CommanderSearchRequest) -> CommanderSearchResponse:
    return search_index.search(req)


@app.post("/api/commander/playbook", response_model=PlaybookResponse)
async def commander_playbook(req: PlaybookRequest) -> PlaybookResponse:
    frame_red = _latest_redacted_frames.get(req.camera_id)
    return vlm_router.generate_playbook(req, frame_red=frame_red)


@app.get("/api/alerts")
async def list_recent_alerts(limit: int = Query(50, ge=1, le=200)) -> List[AlertEvent]:
    return list(reversed(_recent_alerts[-limit:]))


@app.get("/api/telemetry", response_model=TelemetrySnapshot)
async def get_telemetry() -> TelemetrySnapshot:
    cams = camera_manager.list_statuses()
    avg_fps = round(sum(c.fps for c in cams) / len(cams), 1) if cams else 0.0
    vram_used = 0.0
    vram_total = 4096.0
    gpu_name = "CPU Mode (No CUDA GPU)"
    try:
        import pynvml
        pynvml.nvmlInit()
        h = pynvml.nvmlDeviceGetHandleByIndex(0)
        info = pynvml.nvmlDeviceGetMemoryInfo(h)
        vram_used = round(info.used / (1024 * 1024), 1)
        vram_total = round(info.total / (1024 * 1024), 1)
        gpu_name = pynvml.nvmlDeviceGetName(h)
        if isinstance(gpu_name, bytes):
            gpu_name = gpu_name.decode("utf-8", errors="ignore")
    except Exception:
        pass
    cpu_pct, ram_mb = 0.0, 0.0
    try:
        import psutil
        cpu_pct = round(psutil.cpu_percent(interval=None), 1)
        ram_mb = round(psutil.Process().memory_info().rss / (1024 * 1024), 1)
    except Exception:
        pass
    return TelemetrySnapshot(
        active_cameras=len(cams),
        avg_fps=avg_fps,
        avg_latency_ms=_last_latency_ms,
        cpu_percent=cpu_pct,
        ram_used_mb=ram_mb,
        gpu_name=str(gpu_name),
        vram_used_mb=vram_used,
        vram_total_mb=vram_total,
        total_frames_processed=_frame_counter,
        cloud_vlm_calls_made=vlm_router.calls_made,
        cloud_vlm_calls_avoided=vlm_router.calls_avoided,
        api_calls_saved_percent=vlm_router.api_saved_percent,
        active_provider=vlm_router.last_provider,
    )


@app.websocket("/ws/events")
async def websocket_events(ws: WebSocket) -> None:
    await ws.accept()
    _ws_clients.add(ws)
    try:
        await ws.send_text(WebSocketEvent(event="status", payload={"connected": True, "cameras": len(camera_manager.list_statuses())}).model_dump_json())
        while True:
            await asyncio.sleep(1.0)
            telem = await get_telemetry()
            await ws.send_text(WebSocketEvent(event="telemetry", payload=telem.model_dump()).model_dump_json())
    except WebSocketDisconnect:
        _ws_clients.discard(ws)
    except Exception:
        _ws_clients.discard(ws)


def _persist_video_result(video_id: str, result: Dict[str, Any]) -> None:
    output_dir = Path(_VIDEO_PROCESSED_DIR) / video_id
    output_dir.mkdir(parents=True, exist_ok=True)
    result_path = output_dir / "result.json"
    temporary_path = output_dir / "result.json.tmp"
    with temporary_path.open("w", encoding="utf-8") as result_file:
        json.dump(result, result_file, ensure_ascii=False)
    os.replace(str(temporary_path), str(result_path))

    # Index completed analysis in SQLite for history endpoint
    if result.get("status") == "completed":
        try:
            sm = result.get("summary_metrics") or {}
            integ = result.get("integrity") or {}
            prov = result.get("provenance") or {}
            with get_session() as session:
                row = session.query(VideoAnalysisRow).filter(VideoAnalysisRow.video_id == video_id).first()
                if row is None:
                    row = VideoAnalysisRow(video_id=video_id, created_at_utc=utc_now_iso())
                    session.add(row)
                row.filename = str(result.get("filename", ""))
                row.status = "completed"
                row.duration_seconds = float(result.get("duration_seconds", 0.0))
                row.fps = float(result.get("fps", 0.0))
                row.processed_frames = int(result.get("processed_frames", 0))
                row.total_frames = int(result.get("total_frames", 0))
                row.peak_people_count = int(sm.get("peak_people_count", 0))
                row.peak_density_per_m2 = float(sm.get("peak_density_per_m2", 0.0))
                row.max_cpi = float(sm.get("max_cpi", 0.0))
                row.event_count = len(result.get("events", []))
                row.alert_count = int(sm.get("alert_count", 0))
                row.hazard_types_json = json.dumps(sm.get("hazard_types", []))
                row.source_sha256 = integ.get("source_sha256")
                row.annotated_sha256 = integ.get("annotated_sha256")
                row.result_path = str(result_path)
                row.analysis_mode = str(prov.get("analysis_mode", "balanced"))
                session.commit()
        except Exception as exc:
            logger.warning("Could not index video analysis %s in SQLite: %s", video_id, exc)


def _update_video_job(video_id: str, **updates: Any) -> None:
    with _video_jobs_lock:
        job = _video_jobs.get(video_id)
        if job is not None:
            job.update(updates)


def _video_preview_generator(video_path: str) -> Iterator[bytes]:
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
        raise ValueError("The uploaded file could not be opened as a video")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    if not np.isfinite(fps) or fps <= 0:
        fps = 15.0
    frame_period = 1.0 / min(fps, 30.0)
    redactor = PIIRedactor()
    try:
        while True:
            frame_started = time.perf_counter()
            ok, frame = cap.read()
            if not ok or frame is None:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    raise ValueError("The uploaded video contains no readable frames")

            frame_redacted = redactor.redact(
                frame,
                enabled=True,
                mask_plates=True,
            ).frame_red
            encoded, jpg = cv2.imencode(
                ".jpg",
                frame_redacted,
                [cv2.IMWRITE_JPEG_QUALITY, 80],
            )
            if not encoded:
                raise RuntimeError("Could not encode the redacted video preview frame")
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg.tobytes() + b"\r\n"

            remaining = frame_period - (time.perf_counter() - frame_started)
            if remaining > 0:
                time.sleep(remaining)
    finally:
        cap.release()


def _create_video_writer(output_path: str, fps: float, width: int, height: int):
    """Use browser-native H.264 encoder in production; respect monkeypatched cv2.VideoWriter in tests."""
    if cv2.VideoWriter is _ORIGINAL_CV2_VIDEO_WRITER:
        return H264VideoWriter(output_path, fps=fps, width=width, height=height)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    return cv2.VideoWriter(output_path, fourcc, fps, (width, height))


def _process_video_upload(
    video_id: str,
    video_path: str,
    filename: str,
    analysis_mode: str = "balanced",
    enable_waterlogging: Optional[bool] = None,
    enable_fall: Optional[bool] = None,
    enable_unattended: Optional[bool] = None,
    enable_violence_panic: Optional[bool] = None,
    enable_weapons: Optional[bool] = None,
    unattended_seconds: Optional[float] = None,
) -> None:
    cap: Optional[cv2.VideoCapture] = None
    writer = None
    t_start = time.perf_counter()
    try:
        _update_video_job(
            video_id,
            status="processing",
            progress=0,
            message="Starting multi-hazard AI video analysis",
        )
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise ValueError("The uploaded file could not be opened as a video")

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if not np.isfinite(fps) or fps <= 0:
            fps = 30.0
        total_frames = max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
        duration_seconds = total_frames / fps if total_frames else 0.0
        camera_id = f"upload-{video_id}"
        output_dir = Path(_VIDEO_PROCESSED_DIR) / video_id
        output_dir.mkdir(parents=True, exist_ok=True)
        annotated_video_path = output_dir / "annotated.mp4"
        frame_dir = output_dir / "frames"

        _reset_upload_detectors(camera_id)

        mode = (analysis_mode or settings.video_analysis_mode).lower()
        base_stride = 1 if mode == "full" else (3 if mode == "fast" else 2)
        do_flood = settings.video_enable_waterlogging if enable_waterlogging is None else enable_waterlogging
        do_fall = settings.video_enable_fall_detection if enable_fall is None else enable_fall
        do_unattended = settings.video_enable_unattended_items if enable_unattended is None else enable_unattended
        do_vp = settings.video_enable_violence_panic if enable_violence_panic is None else enable_violence_panic
        do_weapon = settings.video_enable_weapons if enable_weapons is None else enable_weapons
        bag_thresh = unattended_seconds if unattended_seconds is not None else settings.video_unattended_seconds

        aggregator = HazardEventAggregator(
            video_id=video_id,
            frames_dir=frame_dir,
            gap_seconds=3.0,
            max_saved_images=settings.video_max_evidence_frames,
        )

        timeline: List[Dict[str, Any]] = []
        raw_alerts_by_id: Dict[str, Dict[str, Any]] = {}
        cached_state: Dict[str, Any] = {}
        max_cpi = 0.0
        max_density = 0.0
        peak_people_count = 0
        frame_index = 0
        processed_frames = 0
        analyzed_heavy_frames = 0
        last_had_alert = False
        last_cpi_elevated = False
        codec_used = "unknown"
        frame_dims = [0, 0]

        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                break

            timestamp_seconds = frame_index / fps
            # Adaptive stride: run heavy models every `base_stride` frames,
            # automatically escalating to every frame only when an active hazard alert occurs!
            active_stride = 1 if last_had_alert else base_stride
            run_heavy = (frame_index == 0) or (frame_index % active_stride == 0)

            analysis: Dict[str, Any] = {}
            call_kwargs: Dict[str, Any] = {
                "blur": True,
                "overlays": True,
                "analysis_result": analysis,
                "strict_models": True,
            }
            # Only pass extended kwargs if _process_single_frame isn't monkeypatched with minimal signature
            if _process_single_frame.__name__ == "_process_single_frame":
                call_kwargs.update({
                    "video_time_sec": timestamp_seconds,
                    "enable_waterlogging": do_flood,
                    "enable_fall": do_fall,
                    "enable_unattended": do_unattended,
                    "enable_violence_panic": do_vp,
                    "enable_weapons": do_weapon,
                    "unattended_threshold_sec": bag_thresh,
                    "run_heavy_models": run_heavy,
                    "cached_state": cached_state,
                })
            annotated_frame = _process_single_frame(camera_id, frame, **call_kwargs)
            if run_heavy:
                analyzed_heavy_frames += 1

            metrics = analysis["metrics"]
            frame_alerts = analysis["alerts"]
            timestamp = time.strftime("%H:%M:%S", time.gmtime(timestamp_seconds))
            counts = analysis["counts"]
            cpi_score = float(metrics["cpi_score"])
            density = float(metrics.get("density_rho_per_m2", 0.0))
            max_cpi = max(max_cpi, cpi_score)
            max_density = max(max_density, density)
            peak_people_count = max(peak_people_count, int(counts["people"]))
            last_had_alert = bool(frame_alerts)
            last_cpi_elevated = cpi_score >= settings.cpi_warn_threshold

            if writer is None:
                frame_height, frame_width = annotated_frame.shape[:2]
                output_width = frame_width + (frame_width % 2)
                output_height = frame_height + (frame_height % 2)
                frame_dims = [output_width, output_height]
                writer = _create_video_writer(
                    str(annotated_video_path),
                    fps=fps,
                    width=output_width,
                    height=output_height,
                )
                codec_used = getattr(writer, "codec_used", "mp4v")
                if not writer.isOpened():
                    raise RuntimeError("Could not create the annotated MP4 video")

            if (annotated_frame.shape[1] % 2 or annotated_frame.shape[0] % 2) and not isinstance(writer, H264VideoWriter):
                annotated_frame = cv2.copyMakeBorder(
                    annotated_frame,
                    0,
                    annotated_frame.shape[0] % 2,
                    0,
                    annotated_frame.shape[1] % 2,
                    cv2.BORDER_REPLICATE,
                )
            writer.write(annotated_frame)

            # Save frame 0 overview + event-driven evidence images (first / peak / last per event)
            frame_url = None
            if processed_frames == 0:
                frame_dir.mkdir(parents=True, exist_ok=True)
                frame_name = f"frame_{frame_index:05d}.jpg"
                if cv2.imwrite(str(frame_dir / frame_name), annotated_frame):
                    frame_url = f"/api/videos/{video_id}/frames/{frame_name}"

            if frame_alerts:
                for event in frame_alerts:
                    event["video_time_sec"] = round(timestamp_seconds, 3)
                    event["video_time"] = format_video_time(timestamp_seconds)
                    raw_alerts_by_id[event["alert_id"]] = event
                saved_urls = aggregator.ingest(
                    frame_index=frame_index,
                    timestamp_sec=timestamp_seconds,
                    frame_alerts=frame_alerts,
                    annotated_frame=annotated_frame,
                    people_count=int(counts["people"]),
                    density_per_m2=density,
                    cpi_score=cpi_score,
                )
                if saved_urls and not frame_url:
                    frame_url = saved_urls[0]

            alert_labels = [
                str(event["hazard_type"]).replace("_", " ")
                for event in frame_alerts
            ]
            description = (
                f"{counts['people']} people detected; density {density:.2f}/m2; "
                f"CPI {cpi_score:.1f} ({metrics['risk_level']})."
            )
            if alert_labels:
                description += " Warnings: " + ", ".join(alert_labels) + "."

            entry = {
                "frame_index": frame_index,
                "timestamp": timestamp,
                "timestamp_sec": round(timestamp_seconds, 3),
                "description": description,
                "people_count": counts["people"],
                "bag_count": counts["bags"],
                "vehicle_count": counts["vehicles"],
                "density_rho_per_m2": density,
                "cpi_score": cpi_score,
                "risk_level": metrics["risk_level"],
                "analyzed": bool(analysis.get("analyzed", True)),
                "metrics": metrics,
                "alerts": frame_alerts,
            }
            if frame_url:
                entry["frame_url"] = frame_url
            timeline.append(entry)
            processed_frames += 1

            progress = (
                min(99, int(processed_frames * 100 / total_frames))
                if total_frames
                else min(99, processed_frames)
            )
            _update_video_job(
                video_id,
                progress=progress,
                processed_frames=processed_frames,
                total_frames=total_frames,
                message=f"Analyzed frame {processed_frames}"
                + (f" of {total_frames}" if total_frames else ""),
            )
            frame_index += 1

        if not processed_frames:
            raise ValueError("The uploaded video contains no readable frames")

        if writer is not None:
            writer.release()
            writer = None
        if not annotated_video_path.is_file() or annotated_video_path.stat().st_size == 0:
            raise RuntimeError("The annotated MP4 video was not written")

        events = aggregator.finalize()
        # Attach on-demand 20s (10s pre / 10s post) H.264 clip URL to every audit event
        for ev in events:
            ev["clip_url"] = f"/api/videos/{video_id}/events/{ev['event_id']}/clip"

        # Expose deduplicated event-level alerts cleanly to existing frontend while keeping
        # alert_id linkage for jump-to-timestamp in demo.js and audit.js!
        dedup_alerts: List[Dict[str, Any]] = []
        for ev in events:
            peak_aid = ev.get("peak_alert_id") or ev.get("first_alert_id")
            base_alert = dict(raw_alerts_by_id.get(peak_aid, {}))
            dedup_alerts.append({
                "alert_id": peak_aid or ev["event_id"],
                "event_id": ev["event_id"],
                "camera_id": ev["camera_id"],
                "hazard_type": ev["hazard_type"],
                "severity": ev["severity"],
                "severity_score": ev["severity_score"],
                "confidence": ev["confidence"],
                "timestamp_utc": base_alert.get("timestamp_utc") or utc_now_iso(),
                "video_time_sec": ev["first_indication_sec"],
                "video_time": ev["first_indication_time"],
                "ended_at_sec": ev["ended_at_sec"],
                "duration_sec": ev["duration_sec"],
                "frame_hits": ev["frame_hits"],
                "cpi_score": ev["cpi_at_peak"],
                "summary": (
                    f"[{ev['first_indication_time'][:8]} to {ev['ended_at_time'][:8]}] "
                    f"{ev['summary']}"
                ),
                "evidence_url": (ev.get("evidence") or {}).get("peak_frame_url"),
                "clip_url": ev["clip_url"],
                "boxes": ev.get("boxes_at_peak", []),
                "metadata": ev.get("metadata", {}),
            })

        elapsed_sec = max(0.01, time.perf_counter() - t_start)
        source_sha = sha256_file(Path(video_path)) if Path(video_path).is_file() else None
        annotated_sha = sha256_file(annotated_video_path)
        hazard_types = sorted({str(ev["hazard_type"]) for ev in events})

        summary = (
            f"Processed {processed_frames} frames ({analyzed_heavy_frames} full AI passes, mode={mode}) "
            f"across {duration_seconds:.1f}s in {elapsed_sec:.1f}s ({processed_frames/elapsed_sec:.1f} FPS). "
            f"Detected {len(events)} confirmed hazard event(s)"
            + (f": {', '.join(h.replace('_', ' ') for h in hazard_types)}." if hazard_types else ".")
        )
        result = {
            "video_id": video_id,
            "filename": filename,
            "status": "completed",
            "summary": summary,
            "annotated_video_url": f"/api/videos/{video_id}/annotated",
            "source_video_url": f"/api/videos/{video_id}/source",
            "comparison_video_url": f"/api/videos/{video_id}/comparison",
            "report_pdf_url": f"/api/videos/{video_id}/report/pdf",
            "report_csv_url": f"/api/videos/{video_id}/report/csv",
            "report_json_url": f"/api/videos/{video_id}/report/json",
            "duration_seconds": round(duration_seconds, 2),
            "fps": round(fps, 2),
            "dimensions": {"width": frame_dims[0], "height": frame_dims[1]},
            "processed_frames": processed_frames,
            "analyzed_frames": analyzed_heavy_frames,
            "total_frames": total_frames,
            "summary_metrics": {
                "max_cpi": round(max_cpi, 2),
                "peak_density_per_m2": round(max_density, 3),
                "peak_people_count": peak_people_count,
                "event_count": len(events),
                "alert_count": len(dedup_alerts),
                "raw_frame_alerts": len(raw_alerts_by_id),
                "hazard_types": hazard_types,
            },
            "events": events,
            "timeline": timeline,
            "alerts": dedup_alerts,
            "provenance": {
                "analysis_mode": mode,
                "base_stride": base_stride,
                "device": settings.resolved_device,
                "fp16_active": settings.resolved_fp16,
                "input_size": settings.resolved_input_size,
                "yolo_model": os.path.basename(yolo_tracker.loaded_model_path),
                "yolo_runtime": yolo_tracker.runtime,
                "pose_model": os.path.basename(fall_detector.loaded_model_path),
                "fire_model": os.path.basename(fire_detector.loaded_model_path) if fire_detector.loaded_model_path else "heuristic",
                "fire_mode": fire_detector.mode,
                "weapon_model": os.path.basename(weapon_detector.loaded_model_path) if weapon_detector.loaded_model_path else "none",
                "weapon_enabled": do_weapon,
                "waterlogging_enabled": do_flood,
                "fall_detection_enabled": do_fall,
                "unattended_items_enabled": do_unattended,
                "violence_panic_enabled": do_vp,
                "unattended_threshold_sec": bag_thresh,
                "video_codec": codec_used,
                "processing_seconds": round(elapsed_sec, 2),
                "analysis_fps": round(processed_frames / elapsed_sec, 2),
            },
            "integrity": {
                "algorithm": "SHA-256",
                "source_sha256": source_sha,
                "annotated_sha256": annotated_sha,
                "signed": False,
            },
        }
        _persist_video_result(video_id, result)
        _update_video_job(
            video_id,
            status="completed",
            progress=100,
            processed_frames=processed_frames,
            total_frames=total_frames,
            message="Video analysis complete",
            result=result,
        )
    except Exception as exc:
        logger.exception("Video analysis failed for %s", video_id)
        failure = {
            "video_id": video_id,
            "filename": filename,
            "status": "error",
            "message": str(exc),
        }
        try:
            _persist_video_result(video_id, failure)
        except OSError:
            logger.exception("Could not save video analysis failure for %s", video_id)
        _update_video_job(
            video_id,
            status="error",
            message=str(exc),
            result=failure,
        )
    finally:
        if writer is not None:
            writer.release()
        if cap is not None:
            cap.release()


def _canonical_video_id(video_id: str) -> str:
    try:
        return str(uuid.UUID(video_id))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=404, detail="Video not found")


@app.post("/api/videos/upload", status_code=202)
async def upload_video_for_analysis(
    file: UploadFile = File(...),
    mode: str = Query("balanced", pattern="^(fast|balanced|full)$"),
    enable_waterlogging: Optional[bool] = Query(None),
    enable_fall: Optional[bool] = Query(None),
    enable_unattended: Optional[bool] = Query(None),
    enable_violence_panic: Optional[bool] = Query(None),
    enable_weapons: Optional[bool] = Query(None),
    unattended_seconds: Optional[float] = Query(None, ge=1.0, le=300.0),
) -> Dict[str, Any]:
    filename = file.filename or ""
    success, video_path, data = save_uploaded_video(filename, file.file)
    if not success:
        status_code = 413 if data.startswith("Upload exceeds") else 400
        raise HTTPException(status_code=status_code, detail=data)

    video_id = data
    with _video_jobs_lock:
        _video_jobs[video_id] = {
            "video_id": video_id,
            "filename": os.path.basename(filename),
            "status": "queued",
            "progress": 0,
            "processed_frames": 0,
            "total_frames": 0,
            "message": "Waiting for the local analysis worker",
        }
    _video_executor.submit(
        _process_video_upload,
        video_id,
        video_path,
        os.path.basename(filename),
        mode,
        enable_waterlogging,
        enable_fall,
        enable_unattended,
        enable_violence_panic,
        enable_weapons,
        unattended_seconds,
    )
    return {
        "video_id": video_id,
        "status": "queued",
        "mode": mode,
        "status_url": f"/api/videos/{video_id}",
    }


@app.get("/api/videos/{video_id}")
async def get_video_analysis_status(video_id: str) -> Dict[str, Any]:
    video_id = _canonical_video_id(video_id)
    with _video_jobs_lock:
        job = dict(_video_jobs.get(video_id, {}))
    if job:
        return job

    result_path = Path(_VIDEO_PROCESSED_DIR) / video_id / "result.json"
    if result_path.is_file():
        with result_path.open("r", encoding="utf-8") as result_file:
            result = json.load(result_file)
        status = result.get("status", "completed")
        return {
            "video_id": video_id,
            "status": status,
            "progress": 100 if status == "completed" else 0,
            "message": result.get("message", "Video analysis complete"),
            "result": result,
        }
    if not get_video_path(video_id):
        raise HTTPException(status_code=404, detail="Video not found")
    raise HTTPException(status_code=404, detail="Video analysis job was not found")


@app.get("/api/videos/{video_id}/source")
async def get_source_video(video_id: str) -> FileResponse:
    """Stream original uploaded video for reliable side-by-side playback after page reload."""
    video_id = _canonical_video_id(video_id)
    video_path = get_video_path(video_id)
    if not video_path:
        raise HTTPException(status_code=404, detail="Original video not found")
    ext = Path(video_path).suffix.lower()
    media = "video/quicktime" if ext == ".mov" else ("video/x-msvideo" if ext == ".avi" else "video/mp4")
    return FileResponse(video_path, media_type=media, filename=f"{video_id}-source{ext}")


@app.get("/api/videos/{video_id}/comparison")
async def get_comparison_video(video_id: str) -> FileResponse:
    """Generate (on-demand) & stream a single H.264 side-by-side comparison MP4 (Original | Annotated)."""
    video_id = _canonical_video_id(video_id)
    source_path = get_video_path(video_id)
    annotated_path = Path(_VIDEO_PROCESSED_DIR) / video_id / "annotated.mp4"
    comparison_path = Path(_VIDEO_PROCESSED_DIR) / video_id / "comparison.mp4"
    if not source_path or not annotated_path.is_file():
        raise HTTPException(status_code=404, detail="Source or annotated video is not ready")
    if not comparison_path.is_file():
        ok = await asyncio.to_thread(
            build_side_by_side_video, source_path, str(annotated_path), str(comparison_path)
        )
        if not ok:
            raise HTTPException(status_code=500, detail="Could not build side-by-side comparison video (ffmpeg missing or failed)")
    return FileResponse(
        str(comparison_path),
        media_type="video/mp4",
        filename=f"{video_id}-comparison.mp4",
    )


@app.get("/api/videos/{video_id}/preview")
async def stream_video_preview(video_id: str) -> StreamingResponse:
    video_id = _canonical_video_id(video_id)
    video_path = get_video_path(video_id)
    if not video_path:
        raise HTTPException(status_code=404, detail="Video not found")
    return StreamingResponse(
        _video_preview_generator(video_path),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/api/videos/{video_id}/annotated")
async def get_annotated_video(video_id: str) -> FileResponse:
    video_id = _canonical_video_id(video_id)
    output_path = Path(_VIDEO_PROCESSED_DIR) / video_id / "annotated.mp4"
    if not output_path.is_file():
        raise HTTPException(status_code=404, detail="Annotated video is not ready")
    return FileResponse(
        str(output_path),
        media_type="video/mp4",
        filename=f"{video_id}-annotated.mp4",
    )


@app.get("/api/videos/{video_id}/frames/{filename}")
async def get_video_analysis_frame(video_id: str, filename: str) -> FileResponse:
    video_id = _canonical_video_id(video_id)
    if not re.fullmatch(r"frame_\d{5}\.jpg", filename):
        raise HTTPException(status_code=404, detail="Frame not found")
    frame_path = Path(_VIDEO_PROCESSED_DIR) / video_id / "frames" / filename
    if not frame_path.is_file():
        raise HTTPException(status_code=404, detail="Frame not found")
    return FileResponse(str(frame_path), media_type="image/jpeg")


@app.post("/upload")
async def legacy_upload(file: UploadFile = File(...)):
    success, _, data = save_uploaded_video(file.filename or "", file.file)
    if not success:
        status_code = 413 if data.startswith("Upload exceeds") else 400
        raise HTTPException(status_code=status_code, detail=data)
    return {"video_id": data, "message": "Upload successful"}
