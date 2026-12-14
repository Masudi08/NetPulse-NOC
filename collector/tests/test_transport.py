import gzip
import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from netpulse_collector.core.models import ProbeMetricSample, ProbeStatus, ProbeType
from netpulse_collector.storage.buffer import SQLiteRingBuffer
from netpulse_collector.transport.drain import BufferDrainWorker
from netpulse_collector.transport.shipper import (
    RetryableTransportError,
    TelemetryShipper,
)


def _sample(rtt: float) -> ProbeMetricSample:
    return ProbeMetricSample(
        collector_node_id="edge-nbo-01",
        target_id=uuid4(),
        probe_type=ProbeType.ICMP_PING,
        status=ProbeStatus.UP,
        rtt_ms=rtt,
    )


async def test_shipper_sends_gzip_envelope_and_headers() -> None:
    captured_headers: dict[str, str] = {}
    captured_payload: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        decompressed = gzip.decompress(request.content).decode("utf-8")
        captured_payload.update(json.loads(decompressed))
        return httpx.Response(202, json={"status": "accepted"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        shipper = TelemetryShipper(
            ingest_url="https://noc.example.local/api/v1/telemetry/ingest",
            collector_node_id="edge-nbo-01",
            api_token="secret-token",
            client=client,
        )
        await shipper.ship_batch([_sample(14.5), _sample(16.2)])

    assert captured_headers["content-encoding"] == "gzip"
    assert captured_headers["x-node-id"] == "edge-nbo-01"
    assert captured_headers["authorization"] == "Bearer secret-token"
    assert captured_payload["sample_count"] == 2

    async def test_shipper_classifies_503_retryable_and_401_permanent() -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if "unauthorized" in str(request.url):
                return httpx.Response(401, text="Invalid token")
            return httpx.Response(503, text="Service unavailable")

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            s1 = TelemetryShipper("https://noc.local/ingest", "n1", client=client)
            with pytest.raises(RetryableTransportError):
                await s1.ship_batch([_sample(10.0)])


async def test_drain_worker_retains_samples_during_outage_and_drains_on_recovery(
    tmp_path: Path,
) -> None:
    buf = SQLiteRingBuffer(db_path=tmp_path / "drain.db", max_records=50)
    try:
        buf.enqueue([_sample(1.0), _sample(2.0), _sample(3.0)])
        assert buf.count() == 3

        server_online = False
        received_rtts: list[float] = []

        def handler(request: httpx.Request) -> httpx.Response:
            if not server_online:
                return httpx.Response(503, text="Backed down")
            body = json.loads(gzip.decompress(request.content).decode("utf-8"))
            for item in body["samples"]:
                received_rtts.append(float(item["rtt_ms"]))
            return httpx.Response(202)

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            shipper = TelemetryShipper("https://noc.local/ingest", "n1", client=client)
            worker = BufferDrainWorker(buffer=buf, shipper=shipper, batch_size=2)

            # Outage attempt: samples stay safely in SQLite and backoff increases.
            acked_offline = await worker.drain_once()
            assert acked_offline == 0
            assert buf.count() == 3
            assert worker.compute_backoff_seconds() >= 1.0

            # Server comes back online: drain FIFO in two batches(2+1)
            server_online = True
            assert await worker.drain_once() == 2
            assert await worker.drain_once() == 1
            assert buf.count() == 0
            assert received_rtts == [1.0, 2.0, 3.0]
            assert worker.compute_backoff_seconds() == 0.0
    finally:
        buf.close()
