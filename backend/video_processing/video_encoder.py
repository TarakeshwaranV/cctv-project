"""Browser-compatible H.264 MP4 video encoder (uses imageio-ffmpeg or system ffmpeg).

Produces compact `yuv420p` H.264 MP4 files with `+faststart` moov atom so that
HTML5 `<video>` tags in Chrome, Edge, Firefox, and Safari play & scrub instantly
side-by-side with the original uploaded video.
Falls back cleanly to OpenCV `VideoWriter` if ffmpeg is unavailable.
"""
from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def find_ffmpeg_executable() -> Optional[str]:
    """Locate system ffmpeg or bundled imageio-ffmpeg binary."""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        path = imageio_ffmpeg.get_ffmpeg_exe()
        if path and Path(path).is_file():
            return path
    except Exception:
        pass
    return None


class H264VideoWriter:
    """Drop-in replacement for cv2.VideoWriter emitting web-playable H.264 MP4."""

    def __init__(
        self,
        output_path: str,
        fps: float,
        width: int,
        height: int,
        crf: int = 26,
        preset: str = "veryfast",
    ):
        self.output_path = str(output_path)
        self.fps = max(1.0, float(fps if np.isfinite(fps) and fps > 0 else 25.0))
        self.width = int(width) + (int(width) % 2)
        self.height = int(height) + (int(height) % 2)
        self.crf = crf
        self.preset = preset

        self._proc: Optional[subprocess.Popen] = None
        self._cv_writer: Optional[cv2.VideoWriter] = None
        self.codec_used = "unknown"
        self._opened = False

        ffmpeg = find_ffmpeg_executable()
        if ffmpeg:
            cmd = [
                ffmpeg,
                "-y",
                "-loglevel", "error",
                "-f", "rawvideo",
                "-vcodec", "rawvideo",
                "-pix_fmt", "bgr24",
                "-s", f"{self.width}x{self.height}",
                "-r", f"{self.fps:.4f}",
                "-i", "-",
                "-an",
                "-c:v", "libx264",
                "-preset", self.preset,
                "-crf", str(self.crf),
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                self.output_path,
            ]
            try:
                self._proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                self.codec_used = "h264_libx264"
                self._opened = True
                return
            except Exception as exc:
                logger.warning("ffmpeg H.264 pipe failed (%s); falling back to OpenCV.", exc)
                self._proc = None

        # Fallback: OpenCV VideoWriter (try avc1 first, then mp4v)
        for fourcc_name in ("avc1", "H264", "mp4v"):
            fourcc = cv2.VideoWriter_fourcc(*fourcc_name)
            w = cv2.VideoWriter(self.output_path, fourcc, self.fps, (self.width, self.height))
            if w.isOpened():
                self._cv_writer = w
                self.codec_used = fourcc_name
                self._opened = True
                return
            w.release()

    def isOpened(self) -> bool:
        return self._opened

    def _fit_frame(self, frame: np.ndarray) -> np.ndarray:
        h, w = frame.shape[:2]
        if w != self.width or h != self.height:
            pad_b = max(0, self.height - h)
            pad_r = max(0, self.width - w)
            if pad_b >= 0 and pad_r >= 0 and h <= self.height and w <= self.width:
                frame = cv2.copyMakeBorder(frame, 0, pad_b, 0, pad_r, cv2.BORDER_REPLICATE)
            else:
                frame = cv2.resize(frame, (self.width, self.height))
        if not frame.flags["C_CONTIGUOUS"]:
            frame = np.ascontiguousarray(frame)
        return frame

    def write(self, frame: np.ndarray) -> None:
        if not self._opened:
            return
        fitted = self._fit_frame(frame)
        if self._proc is not None and self._proc.stdin is not None:
            try:
                self._proc.stdin.write(fitted.tobytes())
            except BrokenPipeError:
                err = self._proc.stderr.read().decode("utf-8", errors="ignore") if self._proc.stderr else ""
                raise RuntimeError(f"ffmpeg encoder exited unexpectedly: {err}")
        elif self._cv_writer is not None:
            self._cv_writer.write(fitted)

    def release(self) -> None:
        if not self._opened:
            return
        self._opened = False
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
                stderr = self._proc.stderr.read().decode("utf-8", errors="ignore") if self._proc.stderr else ""
                rc = self._proc.wait(timeout=120)
                if rc != 0:
                    logger.error("ffmpeg exited with code %s: %s", rc, stderr)
            finally:
                self._proc = None
        if self._cv_writer is not None:
            self._cv_writer.release()
            self._cv_writer = None


def build_side_by_side_video(
    source_path: str,
    annotated_path: str,
    output_path: str,
    max_width_per_panel: int = 640,
) -> bool:
    """Create a browser-playable H.264 side-by-side comparison MP4 (Original | Annotated)."""
    ffmpeg = find_ffmpeg_executable()
    if not ffmpeg:
        return False
    filter_complex = (
        f"[0:v]scale={max_width_per_panel}:-2,drawtext=text='ORIGINAL':x=12:y=12:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.55[left];"
        f"[1:v]scale={max_width_per_panel}:-2,drawtext=text='ANNOTATED AI':x=12:y=12:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.55[right];"
        "[left][right]hstack=inputs=2[v]"
    )
    # Use a drawtext-free fallback automatically if ffmpeg build lacks libfreetype
    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-i", source_path,
        "-i", annotated_path,
        "-filter_complex", filter_complex,
        "-map", "[v]",
        "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        output_path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if res.returncode == 0 and Path(output_path).is_file() and Path(output_path).stat().st_size > 0:
        return True

    # Retry without drawtext filter
    simple_filter = (
        f"[0:v]scale={max_width_per_panel}:-2[left];"
        f"[1:v]scale={max_width_per_panel}:-2[right];"
        "[left][right]hstack=inputs=2[v]"
    )
    cmd[cmd.index("-filter_complex") + 1] = simple_filter
    res2 = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    return res2.returncode == 0 and Path(output_path).is_file() and Path(output_path).stat().st_size > 0
