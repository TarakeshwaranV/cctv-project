"""10-Second Pre / 10-Second Post Incident Video Clip Recorder (Compressed Ring Buffer).

For every 24/7 live camera:
  - Keeps a rolling `pre_seconds` ring buffer of JPEG-compressed **redacted** frames
    (`frame_red` ONLY — raw unredacted frames never touch disk or clips).
  - When a confirmed alert fires, snapshots the last `pre_seconds` frames and keeps
    collecting `post_seconds` of incoming frames, then encodes a compact browser-playable
    H.264 MP4 (`yuv420p`, `+faststart`) in a background worker thread.
  - Persists metadata & SHA-256 hash in SQLite (`incident_clips`) and invokes an optional
    `on_ready(clip_meta, clip_path)` callback to dispatch the MP4 to Telegram/Discord/Slack.

Also provides `extract_event_clip_from_video(...)` so uploaded-video audit reports
automatically include a 20s (10s pre + 10s post) H.264 clip around every confirmed event!
"""
from __future__ import annotations

import logging
import subprocess
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

import cv2
import numpy as np

from backend.core.config import get_settings
from backend.core.database import IncidentClipRow, get_session, utc_now_iso
from backend.forensics.vault import sha256_file
from backend.video_processing.video_encoder import H264VideoWriter, find_ffmpeg_executable

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_CLIPS_DIR = _REPO_ROOT / "data" / "forensics" / "clips"

ClipReadyCallback = Callable[[Dict[str, Any], Path], None]


@dataclass
class _BufferedFrame:
    ts: float
    jpg_bytes: bytes


@dataclass
class _ActiveClipJob:
    clip_id: str
    alert_id: str
    camera_id: str
    hazard_type: str
    severity: str
    summary: str
    pre_seconds: float
    post_seconds: float
    trigger_ts: float
    target_end_ts: float
    fps: float
    frames: List[_BufferedFrame] = field(default_factory=list)
    on_ready: Optional[ClipReadyCallback] = None
    created_at_utc: str = field(default_factory=utc_now_iso)


def _compress_frame(frame_red: np.ndarray, max_width: int, quality: int) -> Optional[bytes]:
    h, w = frame_red.shape[:2]
    work = frame_red
    if w > max_width:
        scale = float(max_width) / float(w)
        work = cv2.resize(frame_red, (max_width, max(2, int(h * scale))))
    ok, buf = cv2.imencode(".jpg", work, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return buf.tobytes() if ok else None


class IncidentClipRecorder:
    """Thread-safe compressed ring-buffer recorder producing H.264 20s pre/post incident clips."""

    def __init__(
        self,
        clips_dir: Optional[Path] = None,
        pre_seconds: Optional[float] = None,
        post_seconds: Optional[float] = None,
        buffer_fps: Optional[float] = None,
        max_width: Optional[int] = None,
        jpeg_quality: Optional[int] = None,
        cooldown_seconds: Optional[float] = None,
        enabled: Optional[bool] = None,
    ):
        s = get_settings()
        self.enabled = s.clip_recorder_enabled if enabled is None else enabled
        self.clips_dir = clips_dir or _CLIPS_DIR
        self.clips_dir.mkdir(parents=True, exist_ok=True)
        self.pre_seconds = float(pre_seconds if pre_seconds is not None else s.clip_pre_seconds)
        self.post_seconds = float(post_seconds if post_seconds is not None else s.clip_post_seconds)
        self.buffer_fps = max(1.0, float(buffer_fps if buffer_fps is not None else s.clip_buffer_fps))
        self.max_width = int(max_width if max_width is not None else s.clip_max_width)
        self.jpeg_quality = int(jpeg_quality if jpeg_quality is not None else s.clip_jpeg_quality)
        self.cooldown_seconds = float(cooldown_seconds if cooldown_seconds is not None else s.clip_cooldown_seconds)
        self._min_interval = (1.0 / self.buffer_fps) - 0.002

        self._lock = threading.Lock()
        self._buffers: Dict[str, Deque[_BufferedFrame]] = {}
        self._last_push_ts: Dict[str, float] = {}
        self._last_trigger_ts: Dict[str, float] = {}
        self._active_jobs: List[_ActiveClipJob] = []
        self._encode_threads: List[threading.Thread] = []

    def buffer_stats(self, camera_id: str) -> Dict[str, Any]:
        with self._lock:
            buf = self._buffers.get(camera_id)
            if not buf:
                return {"frames": 0, "approx_bytes": 0, "span_sec": 0.0}
            return {
                "frames": len(buf),
                "approx_bytes": sum(len(f.jpg_bytes) for f in buf),
                "span_sec": round(max(0.0, buf[-1].ts - buf[0].ts), 2),
            }

    def push_frame(
        self,
        camera_id: str,
        frame_red: np.ndarray,
        timestamp_sec: Optional[float] = None,
    ) -> None:
        """Append one privacy-redacted frame into the camera's rolling ring buffer and active post-event jobs."""
        if not self.enabled or frame_red is None or frame_red.size == 0:
            return
        now = float(timestamp_sec if timestamp_sec is not None else time.monotonic())
        with self._lock:
            last_ts = self._last_push_ts.get(camera_id, -1e9)
            if (now - last_ts) < self._min_interval:
                return
            self._last_push_ts[camera_id] = now

        jpg = _compress_frame(frame_red, self.max_width, self.jpeg_quality)
        if jpg is None:
            return
        entry = _BufferedFrame(ts=now, jpg_bytes=jpg)

        completed: List[_ActiveClipJob] = []
        with self._lock:
            max_frames = max(4, int(self.pre_seconds * self.buffer_fps) + 2)
            buf = self._buffers.setdefault(camera_id, deque(maxlen=max_frames))
            buf.append(entry)
            cutoff = now - self.pre_seconds - 0.5
            while buf and buf[0].ts < cutoff:
                buf.popleft()

            still_active: List[_ActiveClipJob] = []
            for job in self._active_jobs:
                if job.camera_id == camera_id:
                    job.frames.append(entry)
                    if now >= job.target_end_ts:
                        completed.append(job)
                    else:
                        still_active.append(job)
                else:
                    still_active.append(job)
            self._active_jobs = still_active

        for job in completed:
            self._spawn_encode(job)

    def trigger_clip(
        self,
        camera_id: str,
        alert_id: str,
        hazard_type: str,
        severity: str,
        summary: str,
        pre_seconds: Optional[float] = None,
        post_seconds: Optional[float] = None,
        now_sec: Optional[float] = None,
        on_ready: Optional[ClipReadyCallback] = None,
        bypass_cooldown: bool = False,
    ) -> Optional[str]:
        """Start a pre/post incident clip capture. Returns `clip_id` or `None` if skipped by cooldown."""
        if not self.enabled:
            return None
        now = float(now_sec if now_sec is not None else time.monotonic())
        pre_s = float(pre_seconds if pre_seconds is not None else self.pre_seconds)
        post_s = float(post_seconds if post_seconds is not None else self.post_seconds)
        ckey = f"{camera_id}:{hazard_type}"

        with self._lock:
            if not bypass_cooldown:
                last = self._last_trigger_ts.get(ckey, -1e9)
                if (now - last) < self.cooldown_seconds:
                    return None
            self._last_trigger_ts[ckey] = now

            buf = self._buffers.get(camera_id, deque())
            pre_cutoff = now - pre_s
            pre_frames = [f for f in buf if f.ts >= pre_cutoff]

            clip_id = f"clip-{uuid.uuid4().hex[:12]}"
            job = _ActiveClipJob(
                clip_id=clip_id,
                alert_id=alert_id,
                camera_id=camera_id,
                hazard_type=hazard_type,
                severity=severity,
                summary=summary,
                pre_seconds=pre_s,
                post_seconds=post_s,
                trigger_ts=now,
                target_end_ts=now + post_s,
                fps=self.buffer_fps,
                frames=list(pre_frames),
                on_ready=on_ready,
            )
            self._active_jobs.append(job)

        self._upsert_db_row(job, status="recording")
        if post_s <= 0.0:
            self.flush_job(clip_id)
        return clip_id

    def flush_job(self, clip_id: str, sync: bool = False) -> bool:
        """Immediately finalize & encode a specific recording job (useful on shutdown or tests)."""
        job = None
        with self._lock:
            for i, j in enumerate(self._active_jobs):
                if j.clip_id == clip_id:
                    job = self._active_jobs.pop(i)
                    break
        if job is None:
            return False
        if sync:
            self._encode_job(job)
        else:
            self._spawn_encode(job)
        return True

    def flush_all(self, sync: bool = False) -> int:
        with self._lock:
            jobs = list(self._active_jobs)
            self._active_jobs.clear()
        for job in jobs:
            if sync:
                self._encode_job(job)
            else:
                self._spawn_encode(job)
        return len(jobs)

    def _spawn_encode(self, job: _ActiveClipJob) -> None:
        t = threading.Thread(
            target=self._encode_job,
            args=(job,),
            daemon=True,
            name=f"clip-enc-{job.clip_id}",
        )
        with self._lock:
            self._encode_threads = [th for th in self._encode_threads if th.is_alive()]
            self._encode_threads.append(t)
        t.start()

    def _upsert_db_row(
        self,
        job: _ActiveClipJob,
        status: str,
        duration_sec: float = 0.0,
        frame_count: int = 0,
        size_bytes: int = 0,
        sha256: Optional[str] = None,
        file_path: Optional[str] = None,
        error_message: Optional[str] = None,
        ready_at_utc: Optional[str] = None,
    ) -> None:
        try:
            with get_session() as session:
                row = session.query(IncidentClipRow).filter(IncidentClipRow.clip_id == job.clip_id).first()
                if row is None:
                    row = IncidentClipRow(
                        clip_id=job.clip_id,
                        alert_id=job.alert_id,
                        camera_id=job.camera_id,
                        hazard_type=job.hazard_type,
                        severity=job.severity,
                        summary=job.summary,
                        pre_seconds=job.pre_seconds,
                        post_seconds=job.post_seconds,
                        fps=job.fps,
                        created_at_utc=job.created_at_utc,
                    )
                    session.add(row)
                row.status = status
                row.duration_sec = round(duration_sec, 2)
                row.frame_count = frame_count
                row.size_bytes = size_bytes
                row.sha256 = sha256
                row.file_path = file_path
                row.error_message = error_message
                row.ready_at_utc = ready_at_utc
                session.commit()
        except Exception as exc:
            logger.warning("Could not persist clip row %s: %s", job.clip_id, exc)

    def _encode_job(self, job: _ActiveClipJob) -> None:
        out_path = self.clips_dir / f"{job.clip_id}.mp4"
        self._upsert_db_row(job, status="encoding", frame_count=len(job.frames))
        writer = None
        try:
            if not job.frames:
                raise RuntimeError("No buffered frames available to build incident clip")

            decoded: List[np.ndarray] = []
            for bf in job.frames:
                arr = np.frombuffer(bf.jpg_bytes, dtype=np.uint8)
                img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if img is not None:
                    decoded.append(img)
            if not decoded:
                raise RuntimeError("Could not decode any buffered JPEG frames")

            h, w = decoded[0].shape[:2]
            span = max(0.0, job.frames[-1].ts - job.frames[0].ts)
            eff_fps = (
                max(1.0, min(30.0, len(decoded) / span))
                if span > 0.25 and len(decoded) > 2
                else job.fps
            )
            writer = H264VideoWriter(str(out_path), fps=eff_fps, width=w, height=h, crf=26, preset="veryfast")
            if not writer.isOpened():
                raise RuntimeError("Failed to open H264VideoWriter for incident clip")
            for img in decoded:
                writer.write(img)
            writer.release()
            writer = None

            if not out_path.is_file() or out_path.stat().st_size == 0:
                raise RuntimeError("Encoded incident clip file is empty")

            size_bytes = out_path.stat().st_size
            digest = sha256_file(out_path)
            duration_sec = len(decoded) / eff_fps
            ready_utc = utc_now_iso()

            self._upsert_db_row(
                job,
                status="ready",
                duration_sec=duration_sec,
                frame_count=len(decoded),
                size_bytes=size_bytes,
                sha256=digest,
                file_path=str(out_path),
                ready_at_utc=ready_utc,
            )

            meta = {
                "clip_id": job.clip_id,
                "alert_id": job.alert_id,
                "camera_id": job.camera_id,
                "hazard_type": job.hazard_type,
                "severity": job.severity,
                "summary": job.summary,
                "status": "ready",
                "pre_seconds": job.pre_seconds,
                "post_seconds": job.post_seconds,
                "duration_sec": round(duration_sec, 2),
                "frame_count": len(decoded),
                "fps": round(eff_fps, 2),
                "size_bytes": size_bytes,
                "sha256": digest,
                "clip_url": f"/api/forensics/clips/{job.clip_id}/video",
                "created_at_utc": job.created_at_utc,
                "ready_at_utc": ready_utc,
            }
            if job.on_ready is not None:
                try:
                    job.on_ready(meta, out_path)
                except Exception as exc:
                    logger.warning("Clip on_ready callback failed for %s: %s", job.clip_id, exc)
        except Exception as exc:
            logger.exception("Incident clip encoding failed for %s", job.clip_id)
            self._upsert_db_row(job, status="error", error_message=str(exc))
        finally:
            if writer is not None:
                writer.release()

    def get_clip_row(self, clip_id: str) -> Optional[Dict[str, Any]]:
        try:
            with get_session() as session:
                r = session.query(IncidentClipRow).filter(IncidentClipRow.clip_id == clip_id).first()
                if r is None:
                    return None
                return self._row_to_dict(r)
        except Exception:
            return None

    def get_clip_file(self, clip_id: str) -> Optional[Path]:
        if not clip_id or "/" in clip_id or "\\" in clip_id or ".." in clip_id:
            return None
        p = self.clips_dir / f"{clip_id}.mp4"
        return p if p.is_file() else None

    def list_clips(self, camera_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        try:
            with get_session() as session:
                q = session.query(IncidentClipRow)
                if camera_id:
                    q = q.filter(IncidentClipRow.camera_id == camera_id)
                rows = q.order_by(IncidentClipRow.created_at_utc.desc()).limit(limit).all()
                return [self._row_to_dict(r) for r in rows]
        except Exception:
            return []

    @staticmethod
    def _row_to_dict(r: IncidentClipRow) -> Dict[str, Any]:
        return {
            "clip_id": r.clip_id,
            "alert_id": r.alert_id,
            "camera_id": r.camera_id,
            "hazard_type": r.hazard_type,
            "severity": r.severity,
            "summary": r.summary,
            "status": r.status,
            "pre_seconds": r.pre_seconds,
            "post_seconds": r.post_seconds,
            "duration_sec": r.duration_sec,
            "frame_count": r.frame_count,
            "fps": r.fps,
            "size_bytes": r.size_bytes,
            "sha256": r.sha256,
            "clip_url": f"/api/forensics/clips/{r.clip_id}/video",
            "error_message": r.error_message,
            "created_at_utc": r.created_at_utc,
            "ready_at_utc": r.ready_at_utc,
        }


def extract_event_clip_from_video(
    source_video_path: str,
    output_path: str,
    center_sec: float,
    pre_seconds: float = 10.0,
    post_seconds: float = 10.0,
) -> bool:
    """Cut a browser-playable H.264 pre/post clip (e.g. 10s before + 10s after) from an analyzed MP4."""
    ffmpeg = find_ffmpeg_executable()
    if not ffmpeg or not Path(source_video_path).is_file():
        return False
    start = max(0.0, float(center_sec) - float(pre_seconds))
    duration = float(pre_seconds) + float(post_seconds)
    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-ss", f"{start:.3f}",
        "-i", str(source_video_path),
        "-t", f"{duration:.3f}",
        "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(output_path),
    ]
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return res.returncode == 0 and Path(output_path).is_file() and Path(output_path).stat().st_size > 0


clip_recorder = IncidentClipRecorder()
