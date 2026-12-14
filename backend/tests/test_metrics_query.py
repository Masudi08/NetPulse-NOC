import gzip
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx

from netpulse_backend.core.config import BackendSettings
from netpulse_backend.db.session import init_database
from netpulse_backend.main import create_app


async def test_metrics_time_series_rollups_and_dashboard_summary(tmp_path: Path) -> None:
    settings = BackendSettings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'metrics.db'}",
        collector_api_token="metrics-token",
    )
    app = create_app(settings=settings)
    await init_database(app.state.engine)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create a target device
        t_res = await client.post(
            "/api/v1/targets",
            headers={"X-API-Key": "dev-operator-key"},
            json={
                "hostname": "nbo-edge-sw-01",
                "ip_address": "10.50.0.10",
                "role": "distribution_switch",
                "assigned_node_id": "edge-nbo-01",
            },
        )
        assert t_res.status_code == 201
        target_id = t_res.json()["id"]

        # 2. Ingesting 4 ICMP samples(3 up with RTTs 10,20,40ms; 1 down with 100% loss)
        now = datetime.now(UTC)
        samples = [
            {
                "sample_id": str(uuid4()),
                "collector_node_id": "edge-nbo-01",
                "target_id": target_id,
                "probe_type": "icmp_ping",
                "status": "up",
                "timestamp_utc": (now - timedelta(minutes=4)).isoformat(),
                "rtt_ms": 10.0,
                "packet_loss_pct": 0.0,
            },
            {
                "sample_id": str(uuid4()),
                "collector_node_id": "edge-nbo-01",
                "target_id": target_id,
                "probe_type": "icmp_ping",
                "status": "up",
                "timestamp_utc": (now - timedelta(minutes=3)).isoformat(),
                "rtt_ms": 20.0,
                "packet_loss_pct": 0.0,
            },
            {
                "sample_id": str(uuid4()),
                "collector_node_id": "edge-nbo-01",
                "target_id": target_id,
                "probe_type": "icmp_ping",
                "status": "down",
                "timestamp_utc": (now - timedelta(minutes=2)).isoformat(),
                "rtt_ms": None,
                "packet_loss_pct": 100.0,
            },
            {
                "sample_id": str(uuid4()),
                "collector_node_id": "edge-nbo-01",
                "target_id": target_id,
                "probe_type": "icmp_ping",
                "status": "up",
                "timestamp_utc": (now - timedelta(minutes=1)).isoformat(),
                "rtt_ms": 40.0,
                "packet_loss_pct": 0.0,
            },
        ]
        envelope = {
            "collector_node_id": "edge-nbo-01",
            "sent_at_utc": now.isoformat(),
            "sample_count": len(samples),
            "samples": samples,
        }
        gz_body = gzip.compress(json.dumps(envelope).encode("utf-8"))
        ingest_res = await client.post(
            "/api/v1/telemetry/ingest",
            content=gz_body,
            headers={
                "Authorization": "Bearer metrics-token",
                "X-Node-ID": "edge-nbo-01",
                "Content-Encoding": "gzip",
                "Content-Type": "application/json",
            },
        )
        assert ingest_res.status_code == 202

        # 3.Query time-series endpoint & check rollup math
        series_res = await client.get(
            f"/api/v1/targets/{target_id}/metrics",
            params={"window": "15m", "probe_type": "icmp_ping"},
        )
        assert series_res.status_code == 200
        body = series_res.json()
        assert body["stats"]["sample_count"] == 4
        assert body["stats"]["uptime_pct"] == 75.0
        assert body["stats"]["max_rtt_ms"] == 40.0
        assert body["stats"]["p95_rtt_ms"] == 40.0
        assert len(body["points"]) == 4

        # 4.Verify collector fleet status & NOC dashboard  summary
        col_res = await client.get("/api/v1/collectors")
        assert col_res.status_code == 200
        assert col_res.json()[0]["node_id"] == "edge-nbo-01"
        assert col_res.json()[0]["status"] == "online"

        sum_res = await client.get("/api/v1/dashboard/summary")
        assert sum_res.status_code == 200
        summary = sum_res.json()
        assert summary["total_targets"] == 1
        assert summary["targets_up"] == 1
        assert summary["collectors_online"] == 1
        assert summary["samples_last_24h"] == 4
        assert summary["devices"][0]["latest_rtt_ms"] == 40.0

    await app.state.engine.dispose()
