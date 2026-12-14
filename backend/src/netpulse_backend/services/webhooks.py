from datetime import UTC, datetime
from typing import Any

import httpx
import structlog


class WebhookDispatcher:
    """Dispatches alert lifecycle notifications to an external HTTP webhook"""

    def __init__(
        self,
        webhook_url: str | None,
        timeout_seconds: float = 4.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.webhook_url = webhook_url
        self.timeout_seconds = timeout_seconds
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=timeout_seconds)
        self.logger = structlog.get_logger("netpulse.webhooks")

    async def send_alert_event(self, event: dict[str, Any]) -> bool:
        """Send an alert event payload. Returns True if delivered, False otherwise"""
        if not self.webhook_url:
            return False

        event_type = str(event.get("type", "ALERT_EVENT"))
        hostname = str(event.get("hostname", "unknown"))
        rule_code = str(event.get("rule_code", "UNKNOWN"))
        severity = str(event.get("severity", "info")).upper()

        payload = {
            "source": "netpulse-noc",
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "text": f"[{severity}] {event_type}:{hostname} ({rule_code})",
            "alert": event,
        }

        try:
            response = await self._client.post(
                self.webhook_url,
                json=payload,
                timeout=self.timeout_seconds,
            )
            if response.status_code >= 400:
                self.logger.warning(
                    "webhook_delivery_rejected",
                    status_code=response.status_code,
                    alert_id=event.get("alert_id"),
                )
                return False
            self.logger.info(
                "webhook_delivered",
                event_type=event_type,
                alert_id=event.get("alert_id"),
            )
            return True
        except httpx.HTTPError as exc:
            self.logger.warning(
                "webhook_delivery_failed",
                error=str(exc),
                alert_id=event.get("alert_id"),
            )
            return False

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()
