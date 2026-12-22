"""
Module 4 (Part A) — Unified Camera Manager (Task A06)
Owner: TarakeshwaranV (Member A, 75% Backend)

Supports all 5 live & recorded input sources through a single thread-safe API:
  - upload    : Local MP4/MOV/AVI file (with optional loop-as-live playback)
  - webcam    : Laptop camera index ('0', '1', ...)
  - rtsp      : IP camera / Android IP Webcam / DroidCam stream URL
  - hls       : Public .m3u8 live stream URL
  - simulator : External callable frame generator hook (plugs into Prem's simulator)
"""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.schemas import (
    CameraConfig,
    CameraRegisterRequest,
    CameraSourceType,
    CameraStatusResponse,
    HazardType,
    ZonePolygon,
)

SimFrameFn = Callable[[str], Optional[np.ndarray]]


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

    def _open_capture(self) -> Optional[cv2.VideoCapture]:
        st = self.config.source_type
        uri = self.config.source_uri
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
        return cap

    def _run(self) -> None:
        cap: Optional[cv2.VideoCapture] = None
        period = 1.0 / max(1.0, self.target_fps)
        t_fps = time.perf_counter()
        fps_frames = 0

        if self.config.source_type != CameraSourceType.SIMULATOR:
            cap = self._open_capture()
            if cap is not None:
                src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
                if 1.0 < src_fps <= 60.0 and self.config.source_type == CameraSourceType.UPLOAD:
                    period = 1.0 / min(src_fps, self.target_fps)

        while not self._stop.is_set():
            t0 = time.perf_counter()
            frame: Optional[np.ndarray] = None

            if self.config.source_type == CameraSourceType.SIMULATOR:
                if self.sim_provider is not None:
                    frame = self.sim_provider(self.config.camera_id)
                else:
                    # Clean standby frame until Prem's simulator plugs in
                    frame = np.zeros((480, 640, 3), dtype=np.uint8)
                    cv2.putText(frame, "SIMULATOR STANDBY", (170, 235), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 200, 255), 2)
            else:
                if cap is None:
                    cap = self._open_capture()
                    if cap is None:
                        self.online = False
                        time.sleep(1.0)
                        continue
                ok, frm = cap.read()
                if not ok or frm is None:
                    if self.config.source_type == CameraSourceType.UPLOAD and self.loop_file:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    cap.release()
                    cap = None
                    self.online = False
                    time.sleep(0.5)
                    continue
                frame = frm

            if frame is not None:
                with self._lock:
                    self._frame = frame
                    self.frame_index += 1
                self.online = True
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
    """Registry managing multiple concurrent CameraWorker threads."""

    def __init__(self, sim_provider: Optional[SimFrameFn] = None):
        self._workers: Dict[str, CameraWorker] = {}
        self._lock = threading.Lock()
        self._sim_provider = sim_provider

    def set_sim_provider(self, fn: SimFrameFn) -> None:
        self._sim_provider = fn
        with self._lock:
            for w in self._workers.values():
                if w.config.source_type == CameraSourceType.SIMULATOR:
                    w.sim_provider = fn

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
        return w.config

    def set_privacy(self, camera_id: str, blur_enabled: bool, plate_enabled: Optional[bool] = None) -> Optional[CameraConfig]:
        w = self.get_worker(camera_id)
        if not w:
            return None
        w.config.privacy_blur_enabled = blur_enabled
        if plate_enabled is not None:
            w.config.plate_mask_enabled = plate_enabled
        return w.config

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
            return True
        return False

    def shutdown(self) -> None:
        with self._lock:
            workers = list(self._workers.values())
            self._workers.clear()
        for w in workers:
            w.stop()
