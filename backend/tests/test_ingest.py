import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx

from netpulse_backend.core.config import BackendSettings
from netpulse_backend.db.session import init_database
from netpulse_backend.main import create_app


async def test_gzip_ingest_endpoint_stores_and_deduplicates(tmp_path: Path) -> None:
    db_file = tmp_path / "test_noc.db"
    settings = BackendSettings(
        database_url=f"sqlite+aiosqlite:///{db_file}",
        collector_api_token="test-token",
    )
    app = create_app(settings=settings)
    await init_database(app.state.engine)

    sample_id = str(uuid4())
    envelope = {
        "collector_node_id": "edge-nbo-01",
        "sent_at_utc": datetime.now(UTC).isoformat(),
        "sample_count": 1,
        "samples": [
            {
                "sample_id": sample_id,
                "collector_node_id": "edge-nbo-01",
                "target_id": str(uuid4()),
                "probe_type": "icmp_ping",
                "status": "up",
                "timestamp_utc": datetime.now(UTC).isoformat(),
                "rtt_ms": 12.4,
                "jitter_ms": 0.8,
                "packet_loss_pct": 0.0,
            }
        ],
    }
    compressed = gzip.compress(json.dumps(envelope).encode("utf-8"))
    headers = {
        "Authorization": "Bearer test-token",
        "X-Node-ID": "edge-nbo-01",
        "Content-Encoding": "gzip",
        "Content-Type": "application/json",
    }

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # First delivery stores 1 sample.
        r1 = await client.post("/api/v1/telemetry/ingest", content=compressed, headers=headers)
        assert r1.status_code == 202
        assert r1.json()["ingested_count"] == 1
        assert r1.json()["duplicate_skipped"] == 0

        # Replay of a batch after something like a network timeout is safely deduplicated
        r2 = await client.post("/api/v1/telemetry/ingest", content=compressed, headers=headers)
        assert r2.status_code == 202
        assert r2.json()["ingested_count"] == 0
        assert r2.json()["duplicate_skipped"] == 1
    await app.state.engine.dispose()
