"""
Async Retry Webhook Dispatcher — Discord, Slack & Telegram (Task B08)
Owner: Prem (Member B, 25% Backend)

Guarded by WEBHOOK_ENABLED in .env. Attaches ONLY blurred/redacted snapshots
when WEBHOOK_SEND_BLURRED_SNAPSHOT=true. Never logs secrets or bot tokens.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from backend.core.config import get_settings
from backend.core.schemas import AlertEvent, Severity

_SEVERITY_COLOR = {
    Severity.INFO: 0x3B82F6,
    Severity.WARN: 0xF59E0B,
    Severity.HIGH: 0xF97316,
    Severity.CRITICAL: 0xEF4444,
}


def format_alert_text(event: AlertEvent) -> str:
    return (
        f"[{event.severity.value}] {event.hazard_type.value.replace('_', ' ').upper()} "
        f"at {event.camera_id} | CPI: {event.cpi_score:.1f} | Conf: {event.confidence:.0%}\n"
        f"{event.summary}\n"
        f"Time: {event.timestamp_utc} | Alert ID: {event.alert_id}"
    )


class WebhookDispatcher:
    """Dispatches alerts to Discord, Slack, and Telegram with async retries."""

    def __init__(
        self,
        enabled: Optional[bool] = None,
        discord_url: Optional[str] = None,
        slack_url: Optional[str] = None,
        telegram_token: Optional[str] = None,
        telegram_chat_id: Optional[str] = None,
        send_blurred_snapshot: Optional[bool] = None,
        max_retries: int = 2,
        timeout_sec: float = 8.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        s = get_settings()
        self.enabled = s.webhook_enabled if enabled is None else enabled
        self.discord_url = (s.discord_webhook_url if discord_url is None else discord_url).strip()
        self.slack_url = (s.slack_webhook_url if slack_url is None else slack_url).strip()
        self.telegram_token = (s.telegram_bot_token if telegram_token is None else telegram_token).strip()
        self.telegram_chat_id = (s.telegram_chat_id if telegram_chat_id is None else telegram_chat_id).strip()
        self.send_blurred_snapshot = (
            s.webhook_send_blurred_snapshot if send_blurred_snapshot is None else send_blurred_snapshot
        )
        self.max_retries = max(0, max_retries)
        self.timeout_sec = timeout_sec
        self._transport = transport

    def configured_channels(self) -> List[str]:
        channels: List[str] = []
        if self.discord_url:
            channels.append("discord")
        if self.slack_url:
            channels.append("slack")
        if self.telegram_token and self.telegram_chat_id:
            channels.append("telegram")
        return channels

    async def _post_with_retry(
        self,
        client: httpx.AsyncClient,
        channel: str,
        url: str,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        last_err = ""
        for attempt in range(self.max_retries + 1):
            try:
                resp = await client.post(url, **kwargs)
                if 200 <= resp.status_code < 300:
                    return {"channel": channel, "ok": True, "status_code": resp.status_code, "attempts": attempt + 1}
                last_err = f"HTTP {resp.status_code}"
                if resp.status_code not in (429, 500, 502, 503, 504):
                    return {"channel": channel, "ok": False, "status_code": resp.status_code, "error": last_err}
            except Exception as exc:
                last_err = type(exc).__name__
            if attempt < self.max_retries:
                await asyncio.sleep(0.25 * (2 ** attempt))
        return {"channel": channel, "ok": False, "error": last_err, "attempts": self.max_retries + 1}

    async def dispatch_async(
        self,
        event: AlertEvent,
        snapshot_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send alert to all configured webhook channels if WEBHOOK_ENABLED is true."""
        if not self.enabled:
            return {"enabled": False, "skipped": True, "results": []}

        channels = self.configured_channels()
        if not channels:
            return {"enabled": True, "skipped": True, "reason": "no_channels_configured", "results": []}

        text = format_alert_text(event)
        snap = Path(snapshot_path) if (self.send_blurred_snapshot and snapshot_path) else None
        has_snap = bool(snap and snap.is_file() and snap.suffix.lower() in (".jpg", ".jpeg"))
        snap_bytes = snap.read_bytes() if has_snap and snap is not None else None
        snap_name = snap.name if has_snap and snap is not None else "redacted.jpg"

        results: List[Dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=self.timeout_sec, transport=self._transport) as client:
            if "discord" in channels:
                embed = {
                    "title": f"[{event.severity.value}] {event.hazard_type.value.replace('_', ' ').title()}",
                    "description": event.summary,
                    "color": _SEVERITY_COLOR.get(event.severity, 0x3B82F6),
                    "fields": [
                        {"name": "Camera", "value": event.camera_id, "inline": True},
                        {"name": "CPI", "value": f"{event.cpi_score:.1f}", "inline": True},
                        {"name": "Confidence", "value": f"{event.confidence:.0%}", "inline": True},
                    ],
                    "timestamp": event.timestamp_utc,
                }
                if snap_bytes is not None:
                    res = await self._post_with_retry(
                        client,
                        "discord",
                        self.discord_url,
                        data={"payload_json": _json_str({"embeds": [embed]})},
                        files={"file": (snap_name, snap_bytes, "image/jpeg")},
                    )
                else:
                    res = await self._post_with_retry(
                        client,
                        "discord",
                        self.discord_url,
                        json={"content": text, "embeds": [embed]},
                    )
                results.append(res)

            if "slack" in channels:
                res = await self._post_with_retry(
                    client,
                    "slack",
                    self.slack_url,
                    json={"text": text},
                )
                results.append(res)

            if "telegram" in channels:
                base = f"https://api.telegram.org/bot{self.telegram_token}"
                if snap_bytes is not None:
                    res = await self._post_with_retry(
                        client,
                        "telegram",
                        f"{base}/sendPhoto",
                        data={"chat_id": self.telegram_chat_id, "caption": text[:1024]},
                        files={"photo": (snap_name, snap_bytes, "image/jpeg")},
                    )
                else:
                    res = await self._post_with_retry(
                        client,
                        "telegram",
                        f"{base}/sendMessage",
                        json={"chat_id": self.telegram_chat_id, "text": text},
                    )
                results.append(res)

        return {"enabled": True, "skipped": False, "results": results}

    def dispatch_sync(
        self,
        event: AlertEvent,
        snapshot_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Fire webhooks safely from synchronous pipeline threads."""
        if not self.enabled:
            return {"enabled": False, "skipped": True, "results": []}
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.dispatch_async(event, snapshot_path=snapshot_path))
        # Event loop already running in caller thread: schedule background task
        asyncio.create_task(self.dispatch_async(event, snapshot_path=snapshot_path))
        return {"enabled": True, "skipped": False, "scheduled": True, "results": []}


def _json_str(obj: Any) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False)
