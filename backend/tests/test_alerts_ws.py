import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from netpulse_backend.core.config import BackendSettings
from netpulse_backend.db.session import init_database
from netpulse_backend.main import create_app


def _gzip_batch(node_id: str, samples: list[dict[str, object]]) -> bytes:
    payload = {
        "collector_node_id": node_id,
        "sent_at_utc": datetime.now(UTC).isoformat(),
        "sample_count": len(samples),
        "samples": samples,
    }
    return gzip.compress(json.dumps(payload).encode("utf-8"))


async def test_alert_lifecycle_open_acknowledge_and_auto_resolve(tmp_path: Path) -> None:
    settings = BackendSettings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'alerts.db'}",
        collector_api_token="alert-tok",
    )
    app = create_app(settings=settings)
    await init_database(app.state.engine)
    event_calls: list[tuple[str, str]] = []

    class RecordingBroadcaster:
        async def broadcast(self, event_type: str, payload: dict[str, Any]) -> None:
            event_calls.append(("broadcast", event_type))

    class RecordingWebhookDispatcher:
        async def send_alert_event(self, event: dict[str, Any]) -> bool:
            event_calls.append(("webhook", str(event["type"])))
            return True

    original_webhook_dispatcher = app.state.webhook_dispatcher
    app.state.broadcaster = RecordingBroadcaster()
    app.state.webhook_dispatcher = RecordingWebhookDispatcher()
    headers = {
        "Authorization": "Bearer alert-tok",
        "X-Node-ID": "edge-nbo-01",
        "Content-Encoding": "gzip",
        "Content-Type": "application/json",
    }

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        t_res = await client.post(
            "/api/v1/targets",
            headers={"X-API-Key": "dev-operator-key"},
            json={
                "hostname": "kisumu-core-rtr",
                "ip_address": "10.90.0.1",
                "role": "core_router",
                "assigned_node_id": "edge-nbo-01",
            },
        )
        target_id = t_res.json()["id"]

        # 1.Ingest Down sample -> opens TARGET_DOWN critical incident
        down_batch = _gzip_batch(
            "edge-nbo-01",
            [
                {
                    "sample_id": str(uuid4()),
                    "collector_node_id": "edge-nbo-01",
                    "target_id": target_id,
                    "probe_type": "icmp_ping",
                    "status": "down",
                    "timestamp_utc": datetime.now(UTC).isoformat(),
                    "packet_loss_pct": 100.0,
                }
            ],
        )
        r1 = await client.post("/api/v1/telemetry/ingest", content=down_batch, headers=headers)
        assert r1.status_code == 202
        assert event_calls == [
            ("broadcast", "TELEMETRY_BATCH"),
            ("broadcast", "ALERT_OPENED"),
            ("webhook", "ALERT_OPENED"),
        ]

        open_alerts = (await client.get("/api/v1/alerts", params={"status": "open"})).json()
        assert len(open_alerts) == 1
        alert_id = open_alerts[0]["id"]
        assert open_alerts[0]["rule_code"] == "TARGET_DOWN"
        assert open_alerts[0]["hostname"] == "kisumu-core-rtr"

        # 2.Acknowledge the alert
        ack_res = await client.post(
            f"/api/v1/alerts/{alert_id}/acknowledge", headers={"X-API-Key": "dev-operator-key"}
        )
        assert ack_res.status_code == 200
        assert ack_res.json()["status"] == "acknowledged"

        # 3.Ingest healthy UP sample -> auto-resolves TARGET_DOWN incident
        up_batch = _gzip_batch(
            "edge-nbo-01",
            [
                {
                    "sample_id": str(uuid4()),
                    "collector_node_id": "edge-nbo-01",
                    "target_id": target_id,
                    "probe_type": "icmp_ping",
                    "status": "up",
                    "timestamp_utc": datetime.now(UTC).isoformat(),
                    "rtt_ms": 18.5,
                    "packet_loss_pct": 0.0,
                }
            ],
        )
        r2 = await client.post("/api/v1/telemetry/ingest", content=up_batch, headers=headers)
        assert r2.status_code == 202
        assert event_calls[-3:] == [
            ("broadcast", "TELEMETRY_BATCH"),
            ("broadcast", "ALERT_RESOLVED"),
            ("webhook", "ALERT_RESOLVED"),
        ]

        resolved = (await client.get("/api/v1/alerts", params={"status": "resolved"})).json()
        assert len(resolved) == 1
        assert resolved[0]["id"] == alert_id
        assert resolved[0]["resolved_at_utc"] is not None

    await original_webhook_dispatcher.close()
    await app.state.engine.dispose()


def test_websocket_live_stream_receives_telemetry_events(tmp_path: Path) -> None:
    settings = BackendSettings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'ws.db'}",
        collector_api_token="ws-tok",
    )
    app = create_app(settings=settings)
    with TestClient(app) as client, client.websocket_connect("/api/v1/ws/live") as ws:
        batch = _gzip_batch(
            "edge-nbo-01",
            [
                {
                    "sample_id": str(uuid4()),
                    "collector_node_id": "edge-nbo-01",
                    "target_id": str(uuid4()),
                    "probe_type": "icmp_ping",
                    "status": "up",
                    "timestamp_utc": datetime.now(UTC).isoformat(),
                    "rtt_ms": 11.2,
                    "packet_loss_pct": 0.0,
                }
            ],
        )
        res = client.post(
            "/api/v1/telemetry/ingest",
            content=batch,
            headers={
                "Authorization": "Bearer ws-tok",
                "X-Node-ID": "edge-nbo-01",
                "Content-Encoding": "gzip",
                "Content-Type": "application/json",
            },
        )
        assert res.status_code == 202
        msg = json.loads(ws.receive_text())
        assert msg["event"] == "TELEMETRY_BATCH"
        assert msg["data"]["ingested_count"] == 1
