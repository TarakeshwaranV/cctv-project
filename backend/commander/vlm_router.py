"""
Module 5 (Part A) — Event-Triggered Multi-Provider VLM Router (Task A17)
Owner: TarakeshwaranV (Member A, 75% Backend)

Priority failover chain:
    1. Groq Cloud API   (api.groq.com, HTTPS — compressed BLURRED frame_red only)
    2. Gemini 2.5 Flash (google-genai SDK — compressed BLURRED frame_red only)
    3. Local Offline    (deterministic rule-based engine + Prem's EN/HI/TA playbooks)

Tracks `calls_made` vs `calls_avoided` so live telemetry proves 90%+ API call reduction!
"""
from __future__ import annotations

import base64
import json
from typing import Optional

import cv2
import httpx
import numpy as np

from backend.commander.playbooks import get_offline_playbook
from backend.core.config import get_settings
from backend.core.schemas import (
    LLMProviderUsed,
    PlaybookRequest,
    PlaybookResponse,
)


def encode_blurred_jpeg_b64(frame_red: np.ndarray, max_side: int = 640, quality: int = 75) -> str:
    """Compress already-redacted frame_red to keep token/bandwidth costs tiny."""
    h, w = frame_red.shape[:2]
    if max(h, w) > max_side:
        scale = max_side / float(max(h, w))
        frame_red = cv2.resize(frame_red, (int(w * scale), int(h * scale)))
    ok, buf = cv2.imencode(".jpg", frame_red, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("Failed to JPEG-encode redacted frame")
    return base64.b64encode(buf.tobytes()).decode("ascii")


class VLMRouter:
    """Resilient Groq -> Gemini -> Local Offline router with strict Pydantic JSON output."""

    def __init__(self):
        self.settings = get_settings()
        self.calls_made = 0
        self.calls_avoided = 0
        self.last_provider = LLMProviderUsed.LOCAL_OFFLINE

    def record_local_only_frame(self) -> None:
        self.calls_avoided += 1

    @property
    def api_saved_percent(self) -> float:
        total = self.calls_made + self.calls_avoided
        if total == 0:
            return 100.0
        return round((self.calls_avoided / total) * 100.0, 2)

    def _build_prompt(self, req: PlaybookRequest) -> str:
        lang_map = {"en": "English", "hi": "Hindi", "ta": "Tamil"}
        lang_name = lang_map.get(req.language.value, "English")
        return (
            "You are an emergency incident commander analyzing a PRIVACY-REDACTED CCTV alert.\n"
            f"Hazard: {req.hazard_type.value} | Severity: {req.severity.value} | "
            f"Camera: {req.camera_id} ({req.location_label}) | CPI: {req.cpi_score:.1f}/100\n"
            f"Extra context: {req.extra_context or 'None'}\n\n"
            f"Respond ONLY with valid raw JSON (no markdown fences) in {lang_name} with these exact keys:\n"
            "{\n"
            '  "situation_summary": "1-2 concise operational sentences",\n'
            '  "immediate_actions": ["action 1", "action 2", "action 3", "action 4"],\n'
            '  "pa_announcement": "calm public announcement text",\n'
            '  "sms_dispatch": "short responder SMS under 160 chars"\n'
            "}"
        )

    @staticmethod
    def _parse_json_safe(text: str) -> dict:
        t = text.strip()
        if t.startswith("```json"):
            t = t[7:]
        elif t.startswith("```"):
            t = t[3:]
        if t.endswith("```"):
            t = t[:-3]
        return json.loads(t.strip())

    def _call_groq(self, req: PlaybookRequest, frame_red: Optional[np.ndarray]) -> PlaybookResponse:
        s = self.settings
        if not s.groq_api_key:
            raise RuntimeError("GROQ_API_KEY missing")
        prompt = self._build_prompt(req)
        if frame_red is not None:
            b64 = encode_blurred_jpeg_b64(frame_red, s.vlm_max_image_side, s.vlm_jpeg_quality)
            content = [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            ]
            model_id = s.groq_vision_model
        else:
            content = prompt
            model_id = s.groq_text_model

        resp = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {s.groq_api_key}", "Content-Type": "application/json"},
            json={"model": model_id, "messages": [{"role": "user", "content": content}], "temperature": 0.2, "max_tokens": 500},
            timeout=20.0,
        )
        resp.raise_for_status()
        raw_text = resp.json()["choices"][0]["message"]["content"]
        parsed = self._parse_json_safe(raw_text)
        self.calls_made += 1
        self.last_provider = LLMProviderUsed.GROQ
        return PlaybookResponse(
            hazard_type=req.hazard_type,
            severity=req.severity,
            language=req.language,
            provider_used=LLMProviderUsed.GROQ,
            situation_summary=str(parsed["situation_summary"]),
            immediate_actions=[str(x) for x in parsed["immediate_actions"]][:6],
            pa_announcement=str(parsed["pa_announcement"]),
            sms_dispatch=str(parsed["sms_dispatch"]),
        )

    def _call_gemini(self, req: PlaybookRequest, frame_red: Optional[np.ndarray]) -> PlaybookResponse:
        s = self.settings
        if not s.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY missing")
        from google import genai
        from PIL import Image

        client = genai.Client(api_key=s.gemini_api_key)
        contents = [self._build_prompt(req)]
        if frame_red is not None:
            h, w = frame_red.shape[:2]
            if max(h, w) > s.vlm_max_image_side:
                sc = s.vlm_max_image_side / float(max(h, w))
                frame_red = cv2.resize(frame_red, (int(w * sc), int(h * sc)))
            rgb = cv2.cvtColor(frame_red, cv2.COLOR_BGR2RGB)
            contents.append(Image.fromarray(rgb))

        response = client.models.generate_content(model=s.gemini_model, contents=contents)
        parsed = self._parse_json_safe(response.text)
        self.calls_made += 1
        self.last_provider = LLMProviderUsed.GEMINI
        return PlaybookResponse(
            hazard_type=req.hazard_type,
            severity=req.severity,
            language=req.language,
            provider_used=LLMProviderUsed.GEMINI,
            situation_summary=str(parsed["situation_summary"]),
            immediate_actions=[str(x) for x in parsed["immediate_actions"]][:6],
            pa_announcement=str(parsed["pa_announcement"]),
            sms_dispatch=str(parsed["sms_dispatch"]),
        )

    def generate_playbook(self, req: PlaybookRequest, frame_red: Optional[np.ndarray] = None) -> PlaybookResponse:
        """Try preferred provider chain; always guarantee a valid PlaybookResponse offline."""
        pref = self.settings.llm_provider.lower()
        order = []
        if pref == "groq":
            order = ["groq", "gemini"]
        elif pref == "gemini":
            order = ["gemini", "groq"]
        elif pref == "local_offline":
            order = []
        else:
            order = ["groq", "gemini"]

        for provider in order:
            try:
                if provider == "groq":
                    return self._call_groq(req, frame_red)
                if provider == "gemini":
                    return self._call_gemini(req, frame_red)
            except Exception as exc:
                print(f"[VLMRouter] {provider} failed ({exc}); failing over...")

        self.last_provider = LLMProviderUsed.LOCAL_OFFLINE
        return get_offline_playbook(req)
