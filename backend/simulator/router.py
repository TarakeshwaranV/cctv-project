"""
Auto-Mounted Simulator Router (Task B13)
Owner: Prem (Member B, 25% Backend)

Auto-discovered by backend/api/api_server.py via `router = APIRouter(...)`.
Endpoint:
  - POST /api/simulator/inject -> updates live scenario & hooks CameraManager
"""
from __future__ import annotations

import sys
from typing import Any, Dict

import numpy as np
from fastapi import APIRouter

from backend.core.schemas import SimulatorInjectRequest
from backend.simulator.crowd_sim import default_simulator

router = APIRouter(prefix="/api/simulator", tags=["simulator"])


def render_frame(camera_id: str) -> np.ndarray:
    """Callback hook matching CameraManager.set_sim_provider(fn)."""
    return default_simulator.render_frame(camera_id)


_wired_manager_ids: set[int] = set()


def attach_simulator_hook(camera_manager: Any) -> None:
    """Idempotently attach Prem's synthetic renderer directly into Tarak's CameraManager."""
    mid = id(camera_manager)
    if mid in _wired_manager_ids:
        return
    camera_manager.set_sim_provider(render_frame)
    _wired_manager_ids.add(mid)


def _wire_if_server_loaded() -> None:
    mod = sys.modules.get("backend.api.api_server")
    if mod is not None and hasattr(mod, "camera_manager"):
        attach_simulator_hook(mod.camera_manager)


@router.post("/inject")
def inject_scenario(req: SimulatorInjectRequest) -> Dict[str, Any]:
    """Inject a synthetic crowd/disaster preset into the live simulator."""
    _wire_if_server_loaded()
    result = default_simulator.inject(
        camera_id=req.camera_id,
        event_type=req.event_type,
        intensity=req.intensity,
    )
    return {
        "status": "ok",
        "camera_id": req.camera_id,
        "event_type": req.event_type.value,
        "intensity": result["intensity"],
        "agent_count": result["agent_count"],
    }
