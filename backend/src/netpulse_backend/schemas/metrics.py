from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel


class TimeWindow(StrEnum):
    # Supported historical lookback windows for telemetry charts.
    M15 = "15m"
    H1 = "1h"
    H6 = "6h"
    H24 = "24h"


class MetricPointOut(BaseModel):
    """Simple chronological sample point for frontend time-series charts."""

    timestamp_utc: datetime
    probe_type: str
    rtt_ms: float | None = None
    jitter_ms: float | None = None
    packet_loss_pct: float = 0.0
    interface_index: int | None = None
    rx_bps: float | None = None
    tx_bps: float | None = None


class MetricRollupStats(BaseModel):
    """Aggregated SLA and latency metrics over the queried window"""

    sample_count: int
    uptime_pct: float
    avg_rtt_ms: float | None
    p95_rtt_ms: float | None
    max_rtt_ms: float | None
    avg_loss_pct: float


class TargetMetricsSeriesOut(BaseModel):
    """Complete time-series query payload for a single monitored device"""

    target_id: UUID
    hostname: str
    ip_address: str
    window: TimeWindow
    probe_type: str | None
    stats: MetricRollupStats
    points: list[MetricPointOut]


class CollectorNodeStatusOut(BaseModel):
    """Edge collector agent status derived from its last ingestion heartbeat"""

    node_id: str
    status: str  # "online"|"stale"
    last_seen_utc: datetime
    seconds_since_last_seen: float
    total_samples_ingested: int


class DeviceHealthSnapshot(BaseModel):
    """Latest known health state of a monitored device for NOC overview tables."""

    target_id: UUID
    hostname: str
    ip_address: str
    role: str
    assigned_node_id: str
    enabled: bool
    latest_status: str  # "up"|"degraded"|"down"|"unknown"
    latest_rtt_ms: float | None
    latest_packet_loss_pct: float | None
    last_checked_utc: datetime | None


class DashboardSummaryOut(BaseModel):
    """Top-level NOC fleet health summary"""

    total_targets: int
    enabled_targets: int
    targets_up: int
    targets_degraded: int
    targets_down: int
    targets_unknown: int
    collectors_online: int
    collectors_stale: int
    samples_last_24h: int
    devices: list[DeviceHealthSnapshot]
