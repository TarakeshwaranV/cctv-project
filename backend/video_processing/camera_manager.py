"""
Module 4 (Part A) — Unified 24/7 Camera Manager with SQLite Persistence & RTSP Hardening

Supports all 5 live & recorded input sources through a single thread-safe API:
  - upload    : Local MP4/MOV/AVI file (with optional loop-as-live playback)
  - webcam    : Laptop camera index ('0', '1', ...)
  - rtsp      : IP camera / Android IP Webcam / NVR RTSP stream (TCP transport + auto-reconnect)
  - hls       : Public .m3u8 live stream URL
  - simulator : External callable frame generator hook
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Deque, Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.database import CameraRow, get_session, utc_now_iso
from backend.core.schemas import (
    CameraConfig,
    CameraRegisterRequest,
    CameraSourceType,
    CameraStatusResponse,
    HazardType,
    ZonePolygon,
)

logger = logging.getLogger(__name__)

SimFrameFn = Callable[[str], Optional[np.ndarray]]


def mask_uri_credentials(uri: str) -> str:
    """Hide username:password inside RTSP/HTTP URIs before exposing in API responses."""
    return re.sub(r"://([^:/@\s]+):([^@\s]+)@", r"://***:***@", str(uri or ""))


def probe_camera_stream(source_type: CameraSourceType, source_uri: str, timeout_sec: float = 6.0) -> Dict:
    """Quick connectivity test for RTSP / HLS / webcam / file before registering 24/7."""
    if source_type == CameraSourceType.SIMULATOR:
        return {"reachable": True, "width": 640, "height": 360, "fps": 15.0, "message": "Simulator ready"}

    s = get_settings()
    if source_type == CameraSourceType.RTSP and s.rtsp_transport == "tcp":
        os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;5000000")

    result = {"reachable": False, "width": 0, "height": 0, "fps": 0.0, "message": "Could not open stream"}

    def _run():
        cap = None
        try:
            if source_type == CameraSourceType.WEBCAM:
                idx = int(source_uri) if str(source_uri).isdigit() else 0
                cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if hasattr(cv2, "CAP_DSHOW") else cv2.VideoCapture(idx)
            else:
                cap = cv2.VideoCapture(source_uri)
            if not cap.isOpened():
                result["message"] = "Stream could not be opened (check URL, network, or credentials)"
                return
            ok, frm = cap.read()
            if not ok or frm is None:
                result["message"] = "Connected, but no video frames could be decoded"
                return
            h, w = frm.shape[:2]
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            result.update({
                "reachable": True,
                "width": int(w),
                "height": int(h),
                "fps": round(fps, 2) if np.isfinite(fps) else 0.0,
                "message": "Stream verified and delivering frames",
            })
        except Exception as exc:
            result["message"] = f"Connection error: {exc}"
        finally:
            if cap is not None:
                cap.release()

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(timeout=timeout_sec)
    if t.is_alive():
        result["message"] = f"Timed out after {timeout_sec:.0f}s trying to reach stream"
    return result


@dataclass
class CameraWorker:
    config: CameraConfig
    loop_file: bool = True
    target_fps: float = 15.0
    sim_provider: Optional[SimFrameFn] = None

    online: bool = False
    measured_fps: float = 0.0
    latest_cpi: float = 0.0
    active_hazards: List[HazardType] = field(default_factory=list)
    frame_index: int = 0
    last_error: str = ""
    last_frame_utc: str = ""
    reconnect_count: int = 0
    metrics_history: Deque[dict] = field(default_factory=lambda: deque(maxlen=600))

    # Per-camera detector toggles (defaults keep existing behavior)
    fall_detection_enabled: bool = True
    fire_detection_enabled: bool = True
    unattended_detection_enabled: bool = True

    _frame: Optional[np.ndarray] = None
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _stop: threading.Event = field(default_factory=threading.Event)
    _thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"cam-{self.config.camera_id}")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self.online = False

    def get_latest_frame(self) -> Tuple[Optional[np.ndarray], int]:
        with self._lock:
            if self._frame is None:
                return None, self.frame_index
            return self._frame.copy(), self.frame_index

    def record_metrics(self, payload: dict) -> None:
        with self._lock:
            self.metrics_history.append(payload)

    def _open_capture(self) -> Optional[cv2.VideoCapture]:
        s = get_settings()
        st = self.config.source_type
        uri = self.config.source_uri
        if st == CameraSourceType.RTSP and s.rtsp_transport == "tcp":
            os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;5000000")
        if st == CameraSourceType.WEBCAM:
            idx = int(uri) if str(uri).isdigit() else 0
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if hasattr(cv2, "CAP_DSHOW") else cv2.VideoCapture(idx)
        elif st in (CameraSourceType.UPLOAD, CameraSourceType.RTSP, CameraSourceType.HLS):
            cap = cv2.VideoCapture(uri)
        else:
            return None
        if not cap.isOpened():
            cap.release()
            return None
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass
        return cap

    def _run(self) -> None:
        s = get_settings()
        cap: Optional[cv2.VideoCapture] = None
        period = 1.0 / max(1.0, self.target_fps)
        t_fps = time.perf_counter()
        fps_frames = 0
        backoff = 1.0

        while not self._stop.is_set():
            t0 = time.perf_counter()
            frame: Optional[np.ndarray] = None

            if self.config.source_type == CameraSourceType.SIMULATOR:
                if self.sim_provider is not None:
                    frame = self.sim_provider(self.config.camera_id)
                else:
                    frame = np.zeros((360, 640, 3), dtype=np.uint8)
                    cv2.putText(frame, "SIMULATOR STANDBY", (170, 185), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 200, 255), 2)
            else:
                if cap is None:
                    cap = self._open_capture()
                    if cap is None:
                        self.online = False
                        self.last_error = f"Unable to connect; retrying in {backoff:.0f}s"
                        self.reconnect_count += 1
                        self._stop.wait(backoff)
                        backoff = min(s.rtsp_reconnect_max_sec, backoff * 1.8)
                        continue
                    backoff = 1.0
                    self.last_error = ""
                    src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
                    if 1.0 < src_fps <= 60.0 and self.config.source_type == CameraSourceType.UPLOAD:
                        period = 1.0 / min(src_fps, self.target_fps)

                ok, frm = cap.read()
                if not ok or frm is None:
                    if self.config.source_type == CameraSourceType.UPLOAD and self.loop_file:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    cap.release()
                    cap = None
                    self.online = False
                    self.last_error = "Stream disconnected; reconnecting..."
                    self.reconnect_count += 1
                    self._stop.wait(backoff)
                    backoff = min(s.rtsp_reconnect_max_sec, backoff * 1.8)
                    continue
                frame = frm

            if frame is not None:
                with self._lock:
                    self._frame = frame
                    self.frame_index += 1
                self.online = True
                self.last_error = ""
                self.last_frame_utc = utc_now_iso()
                fps_frames += 1
                now = time.perf_counter()
                if now - t_fps >= 1.0:
                    self.measured_fps = round(fps_frames / (now - t_fps), 1)
                    fps_frames = 0
                    t_fps = now

            sleep_s = period - (time.perf_counter() - t0)
            if sleep_s > 0.001:
                time.sleep(sleep_s)

        if cap is not None:
            cap.release()
        self.online = False


class CameraManager:
    """Registry managing multiple concurrent 24/7 CameraWorker threads with SQLite persistence."""

    def __init__(self, sim_provider: Optional[SimFrameFn] = None, persist: Optional[bool] = None):
        self._workers: Dict[str, CameraWorker] = {}
        self._lock = threading.Lock()
        self._sim_provider = sim_provider
        self._persist = get_settings().camera_persist_enabled if persist is None else persist

    def set_sim_provider(self, fn: SimFrameFn) -> None:
        self._sim_provider = fn
        with self._lock:
            for w in self._workers.values():
                if w.config.source_type == CameraSourceType.SIMULATOR:
                    w.sim_provider = fn

    def _save_to_db(self, worker: CameraWorker) -> None:
        if not self._persist:
            return
        try:
            c = worker.config
            with get_session() as session:
                row = session.query(CameraRow).filter(CameraRow.camera_id == c.camera_id).first()
                if row is None:
                    row = CameraRow(camera_id=c.camera_id, created_at_utc=utc_now_iso())
                    session.add(row)
                row.name = c.name
                row.source_type = c.source_type.value
                row.source_uri = c.source_uri
                row.location_label = c.location_label
                row.linked_camera_ids_json = json.dumps(c.linked_camera_ids)
                row.privacy_blur_enabled = c.privacy_blur_enabled
                row.plate_mask_enabled = c.plate_mask_enabled
                row.flood_mode_enabled = c.flood_mode_enabled
                row.fall_detection_enabled = worker.fall_detection_enabled
                row.fire_detection_enabled = worker.fire_detection_enabled
                row.unattended_detection_enabled = worker.unattended_detection_enabled
                row.roi_area_m2 = c.roi_area_m2
                row.zones_json = json.dumps([z.model_dump() for z in c.zones])
                row.active = c.active
                session.commit()
        except Exception as exc:
            logger.warning("Could not persist camera %s: %s", worker.config.camera_id, exc)

    def _delete_from_db(self, camera_id: str) -> None:
        if not self._persist:
            return
        try:
            with get_session() as session:
                session.query(CameraRow).filter(CameraRow.camera_id == camera_id).delete()
                session.commit()
        except Exception as exc:
            logger.warning("Could not delete persisted camera %s: %s", camera_id, exc)

    def load_persisted_cameras(self, auto_start: bool = True) -> int:
        if not self._persist:
            return 0
        loaded = 0
        try:
            with get_session() as session:
                rows = session.query(CameraRow).filter(CameraRow.active.is_(True)).all()
                for r in rows:
                    try:
                        zones = [ZonePolygon(**z) for z in json.loads(r.zones_json or "[]")]
                        cfg = CameraConfig(
                            camera_id=r.camera_id,
                            name=r.name,
                            source_type=CameraSourceType(r.source_type),
                            source_uri=r.source_uri,
                            location_label=r.location_label or "Main Zone",
                            linked_camera_ids=json.loads(r.linked_camera_ids_json or "[]"),
                            privacy_blur_enabled=bool(r.privacy_blur_enabled),
                            plate_mask_enabled=bool(r.plate_mask_enabled),
                            flood_mode_enabled=bool(r.flood_mode_enabled),
                            roi_area_m2=float(r.roi_area_m2 or 40.0),
                            zones=zones,
                            active=bool(r.active),
                        )
                        worker = CameraWorker(
                            config=cfg,
                            sim_provider=self._sim_provider,
                            fall_detection_enabled=bool(r.fall_detection_enabled),
                            fire_detection_enabled=bool(r.fire_detection_enabled),
                            unattended_detection_enabled=bool(r.unattended_detection_enabled),
                        )
                        with self._lock:
                            self._workers[cfg.camera_id] = worker
                        if auto_start:
                            worker.start()
                        loaded += 1
                    except Exception as exc:
                        logger.warning("Skipping invalid persisted camera row %s: %s", r.camera_id, exc)
        except Exception as exc:
            logger.warning("Could not load persisted cameras: %s", exc)
        return loaded

    def register(
        self,
        req: CameraRegisterRequest,
        camera_id: Optional[str] = None,
        auto_start: bool = True,
    ) -> CameraConfig:
        cid = camera_id or f"cam-{uuid.uuid4().hex[:6]}"
        cfg = CameraConfig(
            camera_id=cid,
            name=req.name,
            source_type=req.source_type,
            source_uri=req.source_uri,
            location_label=req.location_label,
            linked_camera_ids=req.linked_camera_ids,
            roi_area_m2=req.roi_area_m2,
            privacy_blur_enabled=req.privacy_blur_enabled,
            plate_mask_enabled=req.plate_mask_enabled,
        )
        with self._lock:
            if cid in self._workers:
                self._workers[cid].stop()
            worker = CameraWorker(config=cfg, sim_provider=self._sim_provider)
            self._workers[cid] = worker
        self._save_to_db(worker)
        if auto_start:
            worker.start()
        return cfg

    def get_worker(self, camera_id: str) -> Optional[CameraWorker]:
        with self._lock:
            return self._workers.get(camera_id)

    def get_frame(self, camera_id: str) -> Tuple[Optional[np.ndarray], int]:
        w = self.get_worker(camera_id)
        return w.get_latest_frame() if w else (None, 0)

    def update_zones(self, camera_id: str, zones: List[ZonePolygon]) -> Optional[CameraConfig]:
        w = self.get_worker(camera_id)
        if not w:
            return None
        w.config.zones = zones
        self._save_to_db(w)
        return w.config

    def set_privacy(self, camera_id: str, blur_enabled: bool, plate_enabled: Optional[bool] = None) -> Optional[CameraConfig]:
        w = self.get_worker(camera_id)
        if not w:
            return None
        w.config.privacy_blur_enabled = blur_enabled
        if plate_enabled is not None:
            w.config.plate_mask_enabled = plate_enabled
        self._save_to_db(w)
        return w.config

    def set_detectors(
        self,
        camera_id: str,
        flood_mode_enabled: Optional[bool] = None,
        fall_detection_enabled: Optional[bool] = None,
        fire_detection_enabled: Optional[bool] = None,
        unattended_detection_enabled: Optional[bool] = None,
        privacy_blur_enabled: Optional[bool] = None,
    ) -> Optional[CameraWorker]:
        w = self.get_worker(camera_id)
        if not w:
            return None
        if flood_mode_enabled is not None:
            w.config.flood_mode_enabled = flood_mode_enabled
        if fall_detection_enabled is not None:
            w.fall_detection_enabled = fall_detection_enabled
        if fire_detection_enabled is not None:
            w.fire_detection_enabled = fire_detection_enabled
        if unattended_detection_enabled is not None:
            w.unattended_detection_enabled = unattended_detection_enabled
        if privacy_blur_enabled is not None:
            w.config.privacy_blur_enabled = privacy_blur_enabled
        self._save_to_db(w)
        return w

    def list_statuses(self, base_url: str = "") -> List[CameraStatusResponse]:
        out: List[CameraStatusResponse] = []
        with self._lock:
            workers = list(self._workers.values())
        for w in workers:
            c = w.config
            out.append(CameraStatusResponse(
                camera_id=c.camera_id,
                name=c.name,
                source_type=c.source_type,
                location_label=c.location_label,
                online=w.online,
                fps=w.measured_fps,
                stream_url=f"{base_url}/api/cameras/{c.camera_id}/stream",
                privacy_blur_enabled=c.privacy_blur_enabled,
                active_hazards=list(w.active_hazards),
                latest_cpi=w.latest_cpi,
            ))
        return out

    def remove(self, camera_id: str) -> bool:
        with self._lock:
            w = self._workers.pop(camera_id, None)
        if w:
            w.stop()
            self._delete_from_db(camera_id)
            return True
        return False

    def shutdown(self) -> None:
        with self._lock:
            workers = list(self._workers.values())
            self._workers.clear()
        for w in workers:
            w.stop()
