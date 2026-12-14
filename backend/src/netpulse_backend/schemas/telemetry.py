from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ProbeMetricSampleIn(BaseModel):
    """Inbound telemetry sample matching the edge collector wire schema"""

    sample_id: UUID
    collector_node_id: str
    target_id: UUID
    probe_type: str
    status: str
    timestamp_utc: datetime
    rtt_ms: float | None = None
    jitter_ms: float | None = None
    packet_loss_pct: float = 0.0
    interface_index: int | None = None
    rx_bps: float | None = None
    tx_bps: float | None = None
    error_detail: str | None = None


class TelemetryBatchEnvelopeIn(BaseModel):
    """Inbound batch envelope posted by TelemetryShipper."""

    collector_node_id: str
    sent_at_utc: datetime
    sample_count: int = Field(ge=1)
    samples: list[ProbeMetricSampleIn]


class TelemetryIngestAck(BaseModel):
    """Response confirming persistent storage of an ingested batch"""

    status: str = "accepted"
    collector_node_id: str
    ingested_count: int
    duplicate_skipped: int
