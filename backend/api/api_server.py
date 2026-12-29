"""
FastAPI Backend Server — Frozen Gate G1 Contract + Live Pipeline (Tasks A09 & A19)
Owner: TarakeshwaranV (Member A, 75% Backend)

Serves:
  - Camera registration, status, privacy toggle, zone polygons, live redacted MJPEG streams
  - Real-time 1 Hz WebSocket event stream (`/ws/events`)
  - Incident Commander semantic search & Groq -> Gemini -> Offline playbooks
  - Automatic router mounting for Prem's modules (`forensics`, `reporting`, `simulator`)
    once he implements them on `feat/backend-forensics`!
  - Preserves legacy `/upload`, `/start_processing`, `/status`, `/search` endpoints too.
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
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from backend.api.pipeline_runner import AdaptivePipelineRunner
from backend.commander.semantic_search import SemanticTimelineSearch
from backend.commander.vlm_router import VLMRouter
from backend.core.config import get_settings
from backend.core.schemas import (
    AlertEvent,
    CameraConfig,
    CameraRegisterRequest,
    CameraStatusResponse,
    CommanderSearchRequest,
    CommanderSearchResponse,
    CrowdMetrics,
    PlaybookRequest,
    PlaybookResponse,
    TelemetrySnapshot,
    WebSocketEvent,
    ZonePolygon,
)
from backend.crowd_physics.cpi_engine import CPIEngine
from backend.crowd_physics.optical_flow import OpticalFlowAnalyzer
from backend.detection.yolo_tracker import DetectionFrame, YOLOByteTracker
from backend.hazards.blocked_exit import ZoneMonitor
from backend.hazards.fall_detector import FallDetector
from backend.hazards.fire_smoke import FireSmokeDetector
from backend.hazards.flood_bag import FloodAndBagDetector
from backend.multicam.spillover import SpilloverCorrelator
from backend.privacy.pii_redactor import PIIRedactor
from backend.video_processing.camera_manager import CameraManager
from backend.video_processing.video_loader import (
    get_video_path,
    save_uploaded_video,
)

settings = get_settings()
logger = logging.getLogger(__name__)
_VIDEO_PROCESSED_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "data", "processed")
)
_VIDEO_MAX_PREVIEWS = 12
_video_jobs: Dict[str, Dict[str, Any]] = {}
_video_jobs_lock = threading.Lock()
_frame_processing_lock = threading.Lock()
_video_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="video-analysis")


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    global _event_loop
    _event_loop = asyncio.get_running_loop()
    pipeline_runner.start()
    try:
        yield
    finally:
        pipeline_runner.stop()
        camera_manager.shutdown()


app = FastAPI(
    title="Privacy-First Multi-Hazard Disaster & Crowd Crush Early-Warning API",
    version="1.0.0",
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
spillover_correlator = SpilloverCorrelator()
vlm_router = VLMRouter()
search_index = SemanticTimelineSearch()

_ws_clients: Set[WebSocket] = set()
_latest_redacted_frames: Dict[str, np.ndarray] = {}
_recent_alerts: List[AlertEvent] = []
_frame_counter: int = 0
_last_latency_ms: float = 0.0
_event_loop: Optional[asyncio.AbstractEventLoop] = None


def _try_mount_prem_routers() -> List[str]:
    """Plug in Prem's routers seamlessly once he creates them."""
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
        except Exception:
            pass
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


def _process_single_frame_impl(
    camera_id: str,
    frame: np.ndarray,
    blur: bool = True,
    overlays: bool = True,
    analysis_result: Optional[Dict[str, Any]] = None,
    strict_models: bool = False,
) -> np.ndarray:
    """Run privacy gate + tracking/physics/hazards on one frame and return annotated redacted frame."""
    global _frame_counter, _last_latency_ms
    t0 = time.perf_counter()
    worker = camera_manager.get_worker(camera_id)
    cfg = worker.config if worker else None

    # 1. Edge Privacy Gate FIRST (raw frames stay strictly in RAM)
    red_res = pii_redactor.redact(
        frame,
        enabled=(blur and (cfg.privacy_blur_enabled if cfg else True)),
        mask_plates=(cfg.plate_mask_enabled if cfg else True),
    )
    frame_red = red_res.frame_red

    # 2. Optical flow (CPU, zero extra VRAM)
    flow_stats = flow_analyzer.compute(frame_red, camera_id=camera_id)

    # 3. Optional YOLOv8n + ByteTrack (gracefully degrades if torch/CUDA not yet installed)
    det = DetectionFrame()
    try:
        det = yolo_tracker.track(frame_red, compute_cues=True)
    except Exception as exc:
        if strict_models:
            raise RuntimeError(f"YOLOv8 object detection failed: {exc}") from exc

    # 4. Crowd Pressure Index (CPI) + Surge Forecast
    roi_area = cfg.roi_area_m2 if cfg else 40.0
    metrics, cpi_alert = cpi_engine.update(
        camera_id=camera_id,
        people_count=len(det.people),
        roi_area_m2=roi_area,
        flow_stats=flow_stats,
    )

    # 5. Multi-Hazard checks
    fire_res = fire_detector.detect(frame_red, camera_id=camera_id, cpi_score=metrics.cpi_score)
    zone_alerts = zone_monitor.evaluate(
        camera_id=camera_id,
        zones=cfg.zones if cfg else [],
        frame_shape=frame_red.shape[:2],
        people=det.people,
        vehicles=det.vehicles,
        bags=det.bags,
        cpi_score=metrics.cpi_score,
    )
    flood_alert = flood_bag_detector.detect_waterlogging(
        frame_red, camera_id=camera_id, enabled=(cfg.flood_mode_enabled if cfg else False), cpi_score=metrics.cpi_score
    )
    bag_alerts = flood_bag_detector.detect_unattended_bags(
        camera_id=camera_id, bags=det.bags, people=det.people, cpi_score=metrics.cpi_score
    )

    # 6. Collect alerts (filter routine frames locally -> 90%+ API savings)
    emitted: List[AlertEvent] = []
    if cpi_alert:
        emitted.append(cpi_alert)
    emitted.extend(fire_res.alerts)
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
        })

    if emitted:
        for ev in emitted:
            search_index.index(ev)
            _recent_alerts.append(ev)
            if len(_recent_alerts) > 500:
                _recent_alerts.pop(0)
            pipeline_runner.dispatch_alert(ev, frame_red)
            if _event_loop and _ws_clients:
                asyncio.run_coroutine_threadsafe(_broadcast_ws("alert", ev.model_dump()), _event_loop)
    else:
        vlm_router.record_local_only_frame()

    pipeline_runner.dispatch_metrics(metrics)

    if worker:
        worker.latest_cpi = metrics.cpi_score
        worker.active_hazards = list({ev.hazard_type for ev in emitted})

    _latest_redacted_frames[camera_id] = frame_red
    _frame_counter += 1
    _last_latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    if _event_loop and _ws_clients and (_frame_counter % 10 == 0):
        asyncio.run_coroutine_threadsafe(_broadcast_ws("metrics", metrics.model_dump()), _event_loop)

    if not overlays:
        return frame_red

    # Render dashboard overlays cleanly on redacted frame
    vis = cpi_engine.draw_heatmap(frame_red, det.people, alpha=0.28)
    vis = flow_analyzer.draw_vectors(vis, flow_stats, step=22)
    vis = yolo_tracker.draw_tracks(vis, det)
    vis = fire_detector.draw_overlays(vis, fire_res)
    if cfg and cfg.zones:
        vis = zone_monitor.draw_zones(vis, cfg.zones)

    hud_color = (0, 0, 255) if metrics.cpi_score >= 85 else (0, 165, 255) if metrics.cpi_score >= 70 else (0, 220, 120)
    hazard_labels = sorted({event.hazard_type.value.replace("_", " ") for event in emitted})
    cv2.putText(
        vis,
        f"PEOPLE: {len(det.people)} | DENSITY: {metrics.density_rho_per_m2:.2f}/m2 | CPI: {metrics.cpi_score:.1f} [{metrics.risk_level.value}]",
        (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.62, hud_color, 2,
    )
    warning_color = (0, 0, 255) if hazard_labels else (0, 220, 120)
    cv2.putText(
        vis,
        f"WARNINGS: {', '.join(hazard_labels) if hazard_labels else 'NONE'} | PII BLUR: {'ON' if blur else 'OFF'}",
        (10, 52), cv2.FONT_HERSHEY_SIMPLEX, 0.54, warning_color, 2,
    )
    return vis


def _process_single_frame(
    camera_id: str,
    frame: np.ndarray,
    blur: bool = True,
    overlays: bool = True,
    analysis_result: Optional[Dict[str, Any]] = None,
    strict_models: bool = False,
) -> np.ndarray:
    with _frame_processing_lock:
        return _process_single_frame_impl(
            camera_id,
            frame,
            blur=blur,
            overlays=overlays,
            analysis_result=analysis_result,
            strict_models=strict_models,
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
        "device": settings.resolved_device,
        "fp16_active": settings.resolved_fp16,
        "fire_detector_mode": fire_detector.mode,
        "adaptive_frame_skip": pipeline_runner.adaptive_enabled,
        "prem_routers_mounted": _mounted_prem_routers,
        "active_cameras": len(camera_manager.list_statuses()),
    }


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
    worker = camera_manager.get_worker(camera_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Camera not found")
    worker.config.flood_mode_enabled = enabled
    return worker.config


@app.delete("/api/cameras/{camera_id}")
async def remove_camera(camera_id: str) -> Dict[str, Any]:
    if not camera_manager.remove(camera_id):
        raise HTTPException(status_code=404, detail="Camera not found")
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
    gpu_name = "NVIDIA GeForce RTX 2050"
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


def _process_video_upload(video_id: str, video_path: str, filename: str) -> None:
    cap: Optional[cv2.VideoCapture] = None
    writer: Optional[cv2.VideoWriter] = None
    try:
        _update_video_job(
            video_id,
            status="processing",
            progress=0,
            message="Starting local video analysis",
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
        timeline: List[Dict[str, Any]] = []
        alerts_by_id: Dict[str, Dict[str, Any]] = {}
        max_cpi = 0.0
        max_density = 0.0
        peak_people_count = 0
        frame_index = 0
        processed_frames = 0
        saved_previews = 0

        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            analysis: Dict[str, Any] = {}
            annotated_frame = _process_single_frame(
                camera_id,
                frame,
                blur=True,
                overlays=True,
                analysis_result=analysis,
                strict_models=True,
            )
            metrics = analysis["metrics"]
            frame_alerts = analysis["alerts"]
            timestamp_seconds = frame_index / fps
            timestamp = time.strftime("%H:%M:%S", time.gmtime(timestamp_seconds))
            counts = analysis["counts"]
            cpi_score = float(metrics["cpi_score"])
            density = float(metrics.get("density_rho_per_m2", 0.0))
            max_cpi = max(max_cpi, cpi_score)
            max_density = max(max_density, density)
            peak_people_count = max(peak_people_count, int(counts["people"]))

            if writer is None:
                frame_height, frame_width = annotated_frame.shape[:2]
                output_width = frame_width + (frame_width % 2)
                output_height = frame_height + (frame_height % 2)
                writer = cv2.VideoWriter(
                    str(annotated_video_path),
                    cv2.VideoWriter_fourcc(*"mp4v"),
                    fps,
                    (output_width, output_height),
                )
                if not writer.isOpened():
                    raise RuntimeError("Could not create the annotated MP4 video")
            if annotated_frame.shape[1] % 2 or annotated_frame.shape[0] % 2:
                annotated_frame = cv2.copyMakeBorder(
                    annotated_frame,
                    0,
                    annotated_frame.shape[0] % 2,
                    0,
                    annotated_frame.shape[1] % 2,
                    cv2.BORDER_REPLICATE,
                )
            writer.write(annotated_frame)

            frame_url = None
            should_save_preview = processed_frames == 0 or bool(frame_alerts)
            if should_save_preview and saved_previews < _VIDEO_MAX_PREVIEWS:
                frame_name = f"frame_{processed_frames:05d}.jpg"
                frame_dir = output_dir / "frames"
                frame_dir.mkdir(parents=True, exist_ok=True)
                if cv2.imwrite(str(frame_dir / frame_name), annotated_frame):
                    frame_url = f"/api/videos/{video_id}/frames/{frame_name}"
                    saved_previews += 1

            for event in frame_alerts:
                alerts_by_id[event["alert_id"]] = event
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

        alert_list = list(alerts_by_id.values())
        summary = (
            f"Analyzed all {processed_frames} frames across "
            f"{duration_seconds:.1f} seconds with local privacy redaction, "
            "object detection, crowd-pressure analysis, and hazard checks. "
            f"{len(alert_list)} unique alerts detected."
        )
        result = {
            "video_id": video_id,
            "filename": filename,
            "status": "completed",
            "summary": summary,
            "annotated_video_url": f"/api/videos/{video_id}/annotated",
            "duration_seconds": round(duration_seconds, 2),
            "fps": round(fps, 2),
            "processed_frames": processed_frames,
            "total_frames": total_frames,
            "summary_metrics": {
                "max_cpi": round(max_cpi, 2),
                "peak_density_per_m2": round(max_density, 3),
                "peak_people_count": peak_people_count,
                "alert_count": len(alert_list),
                "hazard_types": sorted({
                    str(event["hazard_type"])
                    for event in alert_list
                }),
            },
            "timeline": timeline,
            "alerts": alert_list,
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
async def upload_video_for_analysis(file: UploadFile = File(...)) -> Dict[str, Any]:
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
    _video_executor.submit(_process_video_upload, video_id, video_path, os.path.basename(filename))
    return {
        "video_id": video_id,
        "status": "queued",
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
