import io
import time
from types import SimpleNamespace

import numpy as np
from fastapi.testclient import TestClient

from backend.api import api_server
from backend.video_processing import video_loader


def test_video_preview_stream_emits_jpeg_frames_and_releases_capture(monkeypatch):
    class FakeCapture:
        def __init__(self, _path):
            self.released = False

        def isOpened(self):
            return True

        def get(self, _property_id):
            return 15.0

        def read(self):
            return True, np.zeros((16, 16, 3), dtype=np.uint8)

        def release(self):
            self.released = True

    captures = []

    def create_capture(path):
        capture = FakeCapture(path)
        captures.append(capture)
        return capture

    class FakeRedactor:
        def redact(self, frame, **_kwargs):
            return SimpleNamespace(frame_red=frame)

    monkeypatch.setattr(api_server.cv2, "VideoCapture", create_capture)
    monkeypatch.setattr(api_server, "PIIRedactor", FakeRedactor)

    preview = api_server._video_preview_generator("unused.mp4")
    frame = next(preview)
    preview.close()

    assert frame.startswith(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n")
    assert frame.endswith(b"\r\n")
    assert captures[0].released


def test_video_upload_is_size_limited_and_removes_partial_file(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(video_loader, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(video_loader, "MAX_UPLOAD_BYTES", 3)

    success, _, message = video_loader.save_uploaded_video("large.mp4", io.BytesIO(b"1234"))

    assert not success
    assert "limit" in message
    assert list(upload_dir.iterdir()) == []


def test_video_upload_runs_backend_analysis_and_returns_result(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    processed_dir = tmp_path / "processed"
    monkeypatch.setattr(video_loader, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(api_server, "_VIDEO_PROCESSED_DIR", str(processed_dir))
    monkeypatch.setattr(api_server.cv2, "imwrite", lambda *_args, **_kwargs: True)
    writers = []

    class FakeWriter:
        def __init__(self, path, *_args):
            self.path = path
            self.frames = []
            self.released = False
            writers.append(self)

        def isOpened(self):
            return True

        def write(self, frame):
            self.frames.append(frame.copy())

        def release(self):
            if not self.released:
                self.released = True
                with open(self.path, "wb") as output:
                    output.write(b"annotated video")

    class FakeCapture:
        def __init__(self, _path):
            self.frames = [
                np.zeros((16, 16, 3), dtype=np.uint8),
                np.zeros((16, 16, 3), dtype=np.uint8),
            ]

        def isOpened(self):
            return True

        def get(self, property_id):
            if property_id == api_server.cv2.CAP_PROP_FPS:
                return 1.0
            if property_id == api_server.cv2.CAP_PROP_FRAME_COUNT:
                return float(len(self.frames))
            return 0.0

        def read(self):
            if self.frames:
                return True, self.frames.pop(0)
            return False, None

        def release(self):
            pass

    def fake_process_frame(_camera_id, frame, analysis_result=None, **_kwargs):
        analysis_result.update({
            "metrics": {
                "cpi_score": 12.5,
                "density_rho_per_m2": 1.25,
                "risk_level": "INFO",
            },
            "counts": {"people": 1, "bags": 0, "vehicles": 0},
            "alerts": [],
        })
        return frame

    monkeypatch.setattr(api_server.cv2, "VideoCapture", FakeCapture)
    monkeypatch.setattr(api_server.cv2, "VideoWriter", FakeWriter)
    monkeypatch.setattr(api_server, "_process_single_frame", fake_process_frame)

    with TestClient(api_server.app) as client:
        response = client.post(
            "/api/videos/upload",
            files={"file": ("sample.mp4", b"video bytes", "video/mp4")},
        )
        assert response.status_code == 202
        video_id = response.json()["video_id"]

        status = {}
        for _ in range(100):
            status_response = client.get(f"/api/videos/{video_id}")
            assert status_response.status_code == 200
            status = status_response.json()
            if status["status"] in ("completed", "error"):
                break
            time.sleep(0.01)

    assert status["status"] == "completed"
    assert status["progress"] == 100
    assert status["result"]["processed_frames"] == 2
    assert len(writers) == 1
    assert len(writers[0].frames) == 2
    assert status["result"]["timeline"][0]["people_count"] == 1
    assert status["result"]["summary_metrics"]["max_cpi"] == 12.5
    assert status["result"]["summary_metrics"]["peak_density_per_m2"] == 1.25
    assert status["result"]["annotated_video_url"] == f"/api/videos/{video_id}/annotated"
    assert (processed_dir / video_id / "result.json").is_file()
    assert (processed_dir / video_id / "annotated.mp4").is_file()

    with TestClient(api_server.app) as client:
        annotated = client.get(f"/api/videos/{video_id}/annotated")
    assert annotated.status_code == 200
    assert annotated.content == b"annotated video"
