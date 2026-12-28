import os
import uuid
from typing import Tuple

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'uploads')
os.makedirs(UPLOAD_DIR, exist_ok=True)

SUPPORTED_FORMATS = {'.mp4', '.mov', '.avi'}
MAX_UPLOAD_BYTES = 200 * 1024 * 1024

def save_uploaded_video(filename: str, file_obj) -> Tuple[bool, str, str]:
    """
    Saves an uploaded video file to the uploads directory.
    Returns (success, filepath, message)
    """
    ext = os.path.splitext(filename)[1].lower()
    if ext not in SUPPORTED_FORMATS:
        return False, "", f"Unsupported file format: {ext}. Supported formats are {', '.join(SUPPORTED_FORMATS)}"
    
    video_id = str(uuid.uuid4())
    new_filename = f"{video_id}{ext}"
    filepath = os.path.abspath(os.path.join(UPLOAD_DIR, new_filename))
    
    try:
        uploaded_bytes = 0
        with open(filepath, "wb") as buffer:
            while True:
                chunk = file_obj.read(1024 * 1024)
                if not chunk:
                    break
                uploaded_bytes += len(chunk)
                if uploaded_bytes > MAX_UPLOAD_BYTES:
                    raise ValueError(
                        f"Upload exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit"
                    )
                buffer.write(chunk)
        if uploaded_bytes == 0:
            raise ValueError("Uploaded file is empty")
        return True, filepath, video_id
    except Exception as e:
        if os.path.exists(filepath):
            os.remove(filepath)
        return False, "", str(e)

def get_video_path(video_id: str) -> str:
    """Finds the video path given a video ID"""
    for file in os.listdir(UPLOAD_DIR):
        if file.startswith(f"{video_id}."):
            path = os.path.abspath(os.path.join(UPLOAD_DIR, file))
            if os.path.isfile(path):
                return path
    return ""
