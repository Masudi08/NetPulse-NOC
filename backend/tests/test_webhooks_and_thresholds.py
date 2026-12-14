import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx

from netpulse_backend.core.config import BackendSettings
from netpulse_backend.db.session import init_database
from netpulse_backend.main import create_app
from netpulse_backend.services.webhooks import WebhookDispatcher


def _gzip_batch(node_id: str, samples: list[dict[str, object]]) -> bytes:
    payload = {
        "collector_node_id": node_id,
        "sent_at_utc": datetime.now(UTC).isoformat(),
        "sample_count": len(samples),
        "samples": samples,
    }
    return gzip.compress(json.dumps(payload).encode("utf-8"))


async def test_custom_device_rtt_threshold_triggers_webhook(tmp_path: Path) -> None:
    delivered_payloads: list[dict[str, object]] = []

    def webhook_handler(request: httpx.Request) -> httpx.Response:
        delivered_payloads.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"ok": True})

    settings = BackendSettings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'custom_thresh.db'}",
        collector_api_token="thresh-tok",
        alert_webhook_url="https://hooks.noc.local/services/alerts",
    )
    app = create_app(settings=settings)
    await app.state.webhook_dispatcher.close()
    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(webhook_handler))
    app.state.webhook_dispatcher = WebhookDispatcher(
        webhook_url=settings.alert_webhook_url,
        client=mock_client,
    )
    await init_database(app.state.engine)

    headers = {
        "Authorization": "Bearer thresh-tok",
        "X-Node-ID": "edge-nbo-01",
        "Content-Encoding": "gzip",
        "Content-Type": "application/json",
    }

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Register a low-latency fiber link with a strict 25ms RTT threshold
        t_res = await client.post(
            "/api/v1/targets",
            headers={"X-API-Key": "dev-operator-key"},
            json={
                "hostname": "nbo-mbs-darkfiber-01",
                "ip_address": "10.77.0.1",
                "role": "core_router",
                "assigned_node_id": "edge-nbo-01",
                "rtt_warning_ms": 25.0,
                "loss_warning_pct": 2.0,
            },
        )
        assert t_res.status_code == 201
        target_id = t_res.json()["id"]

        # Ingest 42ms RT(below global 150ms default, but above 25ms custom threshold)
        batch = _gzip_batch(
            "edge-nbo-01",
            [
                {
                    "sample_id": str(uuid4()),
                    "collector_node_id": "edge-nbo-01",
                    "target_id": target_id,
                    "probe_type": "icmp_ping",
                    "status": "degraded",
                    "timestamp_utc": datetime.now(UTC).isoformat(),
                    "rtt_ms": 42.0,
                    "packet_loss_pct": 0.0,
                }
            ],
        )
        res = await client.post("/api/v1/telemetry/ingest", content=batch, headers=headers)

        assert res.status_code == 202

        assert len(delivered_payloads) == 1
        alert_data = delivered_payloads[0]["alert"]
        assert isinstance(alert_data, dict)
        assert alert_data["rule_code"] == "HIGH_LATENCY"
        assert alert_data["hostname"] == "nbo-mbs-darkfiber-01"

    await mock_client.aclose()
    await app.state.engine.dispose()
