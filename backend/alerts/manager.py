"""Cooldown-aware Alert Manager: SHA-256 Forensic Vault + 20s H.264 Pre/Post Clips + Webhooks."""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
import numpy as np

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent
from backend.forensics.vault import forensic_vault
from backend.video_processing.clip_recorder import clip_recorder

logger = logging.getLogger(__name__)


class AlertManager:
    """Deduplicates live alerts by cooldown window, seals evidence into SHA-256 vault,
    triggers 20s pre/post H.264 incident video clips, and dispatches webhooks (with clip!)."""

    def __init__(self, cooldown_seconds: int | None = None):
        s = get_settings()
        self.cooldown_seconds = cooldown_seconds if cooldown_seconds is not None else s.alert_cooldown_seconds
        self._last_sent: Dict[str, float] = {}
        self._lock = threading.Lock()

    def handle_alert(self, event: AlertEvent, frame_red: np.ndarray | None = None, force_vault: bool = False) -> bool:
        key = f"{event.camera_id}:{event.hazard_type.value}:{event.zone_id or 'global'}"
        now = time.monotonic()
        with self._lock:
            last = self._last_sent.get(key, -1e9)
            if not force_vault and (now - last) < self.cooldown_seconds:
                return False
            self._last_sent[key] = now

        try:
            rec = forensic_vault.append(event, frame_red)
            if rec.redacted_snapshot_path and not event.redacted_snapshot_path:
                event.redacted_snapshot_path = rec.redacted_snapshot_path
        except Exception as exc:
            logger.warning("Forensic vault append failed: %s", exc)

        # Trigger 10s pre / 10s post H.264 incident clip from the live camera ring buffer!
        try:
            clip_id = clip_recorder.trigger_clip(
                camera_id=event.camera_id,
                alert_id=event.alert_id,
                hazard_type=event.hazard_type.value,
                severity=event.severity.value,
                summary=event.summary,
                on_ready=self._on_clip_ready,
            )
            if clip_id:
                event.metadata["clip_id"] = clip_id
                event.metadata["clip_url"] = f"/api/forensics/clips/{clip_id}/video"
        except Exception as exc:
            logger.warning("Incident clip trigger failed: %s", exc)

        s = get_settings()
        if s.webhook_enabled:
            threading.Thread(
                target=self._dispatch_webhooks,
                args=(event,),
                daemon=True,
                name="webhook-dispatch",
            ).start()
        return True

    def _on_clip_ready(self, clip_meta: Dict[str, Any], clip_path: Path) -> None:
        s = get_settings()
        if not s.webhook_enabled:
            return
        self.send_clip_webhooks(clip_meta, clip_path)

    @staticmethod
    def _dispatch_webhooks(event: AlertEvent) -> None:
        s = get_settings()
        clip_hint = f"\nClip (10s pre/post): {event.metadata['clip_url']}" if event.metadata.get("clip_url") else ""
        text = (
            f"[{event.severity.value}] {event.hazard_type.value.replace('_', ' ').upper()} "
            f"on {event.camera_id} (conf {event.confidence:.0%}, CPI {event.cpi_score:.1f}): "
            f"{event.summary}{clip_hint}"
        )
        try:
            if s.discord_webhook_url:
                httpx.post(s.discord_webhook_url, json={"content": text}, timeout=8.0)
            if s.slack_webhook_url:
                httpx.post(s.slack_webhook_url, json={"text": text}, timeout=8.0)
            if s.telegram_bot_token and s.telegram_chat_id:
                httpx.post(
                    f"https://api.telegram.org/bot{s.telegram_bot_token}/sendMessage",
                    json={"chat_id": s.telegram_chat_id, "text": text},
                    timeout=8.0,
                )
        except Exception as exc:
            logger.warning("Webhook delivery error: %s", exc)

    @staticmethod
    def send_clip_webhooks(clip_meta: Dict[str, Any], clip_path: Path) -> Dict[str, bool]:
        """Upload the actual H.264 20s incident MP4 clip to Discord / Telegram / Slack."""
        s = get_settings()
        status = {"discord": False, "telegram": False, "slack": False}
        if not clip_path.is_file():
            return status

        caption = (
            f"[{clip_meta.get('severity')}] {str(clip_meta.get('hazard_type', '')).replace('_', ' ').upper()} "
            f"({clip_meta.get('camera_id')}) — {clip_meta.get('duration_sec', 0):.1f}s pre/post clip\n"
            f"{clip_meta.get('summary', '')}\nSHA-256: {str(clip_meta.get('sha256', ''))[:16]}..."
        )
        clip_bytes = clip_path.read_bytes()
        fname = clip_path.name

        if s.discord_webhook_url:
            try:
                r = httpx.post(
                    s.discord_webhook_url,
                    data={"content": caption},
                    files={"file": (fname, clip_bytes, "video/mp4")},
                    timeout=30.0,
                )
                status["discord"] = r.status_code < 300
            except Exception as exc:
                logger.warning("Discord clip upload failed: %s", exc)

        if s.telegram_bot_token and s.telegram_chat_id:
            try:
                r = httpx.post(
                    f"https://api.telegram.org/bot{s.telegram_bot_token}/sendVideo",
                    data={"chat_id": s.telegram_chat_id, "caption": caption[:1000], "supports_streaming": "true"},
                    files={"video": (fname, clip_bytes, "video/mp4")},
                    timeout=45.0,
                )
                status["telegram"] = r.status_code < 300
            except Exception as exc:
                logger.warning("Telegram clip upload failed: %s", exc)

        if s.slack_webhook_url:
            try:
                r = httpx.post(
                    s.slack_webhook_url,
                    json={"text": f"{caption}\nDownload: {clip_meta.get('clip_url', '')}"},
                    timeout=10.0,
                )
                status["slack"] = r.status_code < 300
            except Exception as exc:
                logger.warning("Slack clip alert failed: %s", exc)

        return status


alert_manager = AlertManager()
