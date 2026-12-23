"""
Background Adaptive Pipeline Runner & Prem Integration Hooks (Tasks A19 & A20)
Owner: TarakeshwaranV (Member A, 75% Backend)

Runs registered cameras continuously in a background thread using adaptive frame skipping:
  - Calm scene (low CPI, no active hazards) -> `BASE_FRAME_STRIDE` (saves GPU/CPU)
  - Elevated/Surge/Hazard scene             -> `SURGE_FRAME_STRIDE` (full responsiveness)

Provides clean optional callback hooks so Prem's `AlertManager`, SHA-256 hash chain,
and telemetry collector plug in cleanly with zero circular imports or tight coupling.
"""
from __future__ import annotations

import threading
import time
from typing import Callable, List, Optional

import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, CrowdMetrics

AlertCallback = Callable[[AlertEvent, np.ndarray], None]
MetricsCallback = Callable[[CrowdMetrics], None]
FrameProcessFn = Callable[[str, np.ndarray, bool, bool], np.ndarray]


class AdaptivePipelineRunner:
    """Continuously processes active cameras with CPI-aware adaptive frame skipping."""

    def __init__(
        self,
        get_camera_ids: Callable[[], List[str]],
        get_frame: Callable[[str], tuple],
        get_cpi: Callable[[str], float],
        has_hazards: Callable[[str], bool],
        process_frame: FrameProcessFn,
        tick_sleep_sec: float = 0.05,
    ):
        s = get_settings()
        self.adaptive_enabled = s.adaptive_frame_skip
        self.base_stride = max(1, s.base_frame_stride)
        self.surge_stride = max(1, s.surge_frame_stride)
        self.warn_cpi = s.cpi_warn_threshold

        self._get_camera_ids = get_camera_ids
        self._get_frame = get_frame
        self._get_cpi = get_cpi
        self._has_hazards = has_hazards
        self._process_frame = process_frame
        self._tick_sleep = tick_sleep_sec

        self._last_seen: dict[str, int] = {}
        self._alert_hooks: List[AlertCallback] = []
        self._metrics_hooks: List[MetricsCallback] = []
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def register_alert_hook(self, fn: AlertCallback) -> None:
        """Hook for Prem's AlertManager / SHA-256 forensic vault."""
        self._alert_hooks.append(fn)

    def register_metrics_hook(self, fn: MetricsCallback) -> None:
        self._metrics_hooks.append(fn)

    def dispatch_alert(self, event: AlertEvent, frame_red: np.ndarray) -> None:
        for fn in self._alert_hooks:
            try:
                fn(event, frame_red)
            except Exception as exc:
                print(f"[PipelineRunner] alert hook error: {exc}")

    def dispatch_metrics(self, metrics: CrowdMetrics) -> None:
        for fn in self._metrics_hooks:
            try:
                fn(metrics)
            except Exception as exc:
                print(f"[PipelineRunner] metrics hook error: {exc}")

    def current_stride(self, camera_id: str) -> int:
        if not self.adaptive_enabled:
            return 1
        if self._get_cpi(camera_id) >= self.warn_cpi or self._has_hazards(camera_id):
            return self.surge_stride
        return self.base_stride

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="adaptive-pipeline")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _run(self) -> None:
        while not self._stop.is_set():
            did_work = False
            for cid in self._get_camera_ids():
                if self._stop.is_set():
                    break
                frame, idx = self._get_frame(cid)
                if frame is None:
                    continue
                last = self._last_seen.get(cid, -1)
                stride = self.current_stride(cid)
                if idx <= last or (idx - last) < stride:
                    continue
                self._last_seen[cid] = idx
                try:
                    self._process_frame(cid, frame, True, False)
                    did_work = True
                except Exception as exc:
                    print(f"[PipelineRunner] frame error on {cid}: {exc}")
            if not did_work:
                time.sleep(self._tick_sleep)
