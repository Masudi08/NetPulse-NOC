from datetime import UTC, datetime
from enum import StrEnum
from ipaddress import IPv4Address, IPv6Address
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class DeviceRole(StrEnum):
    CORE_ROUTER = "core_router"
    DISTRIBUTION_SWITCH = "distribution_switch"
    ACCESS_POINT = "access_point"
    CLIENT_ONT = "client_ont"
    GATEWAY_SERVER = "gateway_server"


class ProbeType(StrEnum):
    ICMP_PING = "icmp_ping"
    TCP_PORT = "tcp_port"
    SNMP_INTERFACE = "snmp_interface"


class ProbeStatus(StrEnum):
    UP = "up"
    DEGRADED = "degraded"
    DOWN = "down"
    TIMEOUT = "timeout"


class MonitoredTarget(BaseModel):
    """Represents a network device or endpoint scheduled for telemetry polling"""

    id: UUID = Field(default_factory=uuid4)
    hostname: str = Field(min_length=1, max_length=255)
    ip_address: IPv4Address | IPv6Address
    role: DeviceRole = Field(default=DeviceRole.CLIENT_ONT)
    parent_id: UUID | None = Field(
        default=None, description="Upstream device ID used for root-cause outage correlation"
    )
    tcp_ports: list[int] = Field(default_factory=lambda: [22, 80, 443])
    enabled: bool = Field(default=True)
    tags: dict[str, str] = Field(default_factory=dict)
    snmp_community: str | None = Field(default=None)


class ProbeMetricSample(BaseModel):
    """Immutable telemetry reading produced by a single probe execution"""

    sample_id: UUID = Field(default_factory=uuid4)
    collector_node_id: str
    target_id: UUID
    probe_type: ProbeType
    status: ProbeStatus
    timestamp_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # Latency & packet metrics
    rtt_ms: float | None = Field(default=None, ge=0.0)
    jitter_ms: float | None = Field(default=None, ge=0.0)
    packet_loss_pct: float = Field(default=0.0, ge=0.0, le=100.0)

    # Optional interface throughput counters(bytes/sec)
    interface_index: int | None = Field(default=None, ge=0)
    rx_bps: float | None = Field(default=None, ge=0)
    tx_bps: float | None = Field(default=None, ge=0)
    error_detail: str | None = Field(default=None)
