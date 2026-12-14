from datetime import datetime
from ipaddress import IPv4Address
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MonitoredDeviceCreate(BaseModel):
    """Payload to register a new monitored device in NOC inventory"""

    hostname: str = Field(min_length=2, max_length=128)
    ip_address: IPv4Address
    role: str = Field(default="core_router", max_length=32)
    assigned_node_id: str = Field(default="edge-nbo-01", min_length=2, max_length=64)
    tcp_ports: list[int] = Field(default_factory=list)
    snmp_community: str | None = Field(default=None, max_length=64)
    enabled: bool = True
    rtt_warning_ms: float | None = Field(default=None, gt=0.0, le=10000.0)
    loss_warning_pct: float | None = Field(default=None, ge=0.0, le=100.0)


class MonitoredDeviceUpdate(BaseModel):
    """Partial update payload for a monitored device"""

    hostname: str | None = Field(default=None, min_length=2, max_length=128)
    ip_address: IPv4Address | None = None
    role: str | None = Field(default=None, max_length=32)
    assigned_node_id: str | None = Field(default=None, min_length=2, max_length=64)
    tcp_ports: list[int] | None = None
    snmp_community: str | None = Field(default=None, max_length=64)
    enabled: bool | None = None
    rtt_warning_ms: float | None = Field(default=None, gt=0.0, le=10000.0)
    loss_warning_pct: float | None = Field(default=None, ge=0.0, le=100.0)


class MonitoredDeviceOut(BaseModel):
    """Serialized inventory device returned by control-plane APIs"""

    model_config = ConfigDict(from_attributes=True)
    id: UUID
    hostname: str
    ip_address: str
    role: str
    assigned_node_id: str
    tcp_ports: list[int]
    snmp_community: str | None
    enabled: bool
    updated_at_utc: datetime
    rtt_warning_ms: float | None = None
    loss_warning_pct: float | None = None


class CollectorTargetManifest(BaseModel):
    """Versioned target manifest synced down to an edge collector."""

    collector_node_id: str
    manifest_version: str
    target_count: int
    targets: list[MonitoredDeviceOut]
