import gzip
from datetime import UTC, datetime

import httpx
from pydantic import BaseModel, Field

from netpulse_collector.core.models import ProbeMetricSample


class TransportError(Exception):
    """Base exception for upstream telemetry shipping failures"""


class RetryableTransportError(TransportError):
    """Transient network error,timeout,429, or 5xx response safe to retry"""


class PermanentTransportError(TransportError):
    """None-retryable client error (e.g 400 Bad Request,401/403 Auth failure)"""


class TelemetryBatchEnvelope(BaseModel):
    """Wire payload sent by an edge collector to the central ingestion endpoint."""

    collector_node_id: str
    sent_at_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))
    sample_count: int
    samples: list[ProbeMetricSample]


class TelemetryShipper:
    """Ships gzip-compressed batches of ProbeMetricSample over async HTTP"""

    def __init__(
        self,
        ingest_url: str,
        collector_node_id: str,
        api_token: str = "dev-collector-token",
        timeout_seconds: float = 5.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.ingest_url = ingest_url
        self.collector_node_id = collector_node_id
        self.api_token = api_token
        self.timeout_seconds = timeout_seconds
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=timeout_seconds)

    async def ship_batch(self, samples: list[ProbeMetricSample]) -> None:
        """Serializable, gzip-compress, and  POST a batch of sample upstream."""
        if not samples:
            return

        envelope = TelemetryBatchEnvelope(
            collector_node_id=self.collector_node_id,
            sample_count=len(samples),
            samples=samples,
        )
        raw_json = envelope.model_dump_json().encode("utf-8")
        compressed_body = gzip.compress(raw_json, compresslevel=6)

        headers = {
            "Content-Type": "application/json",
            "Content-Encoding": "gzip",
            "Authorization": f"Bearer {self.api_token}",
            "X-Node-ID": self.collector_node_id,
        }

        try:
            response = await self._client.post(
                self.ingest_url,
                content=compressed_body,
                headers=headers,
                timeout=self.timeout_seconds,
            )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise RetryableTransportError(f"Network/timeout shipping batch: {exc}") from exc

        if response.status_code in (200, 202):
            return
        if response.status_code == 429 or response.status_code >= 500:
            raise RetryableTransportError(
                f"Upstream transient HTTP {response.status_code}:{response.text[:200]}"
            )
        raise PermanentTransportError(
            f"Upstream rejected batch HTTP {response.status_code}:{response.text[:200]}"
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()
