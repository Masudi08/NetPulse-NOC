from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 declarative base."""


class CollectorNode(Base):
    """Registered edge collector agent with heartbeat tracking."""

    __tablename__ = "collector_nodes"

    node_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_seen_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    total_samples_ingested: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ProbeMetricRecord(Base):
    """Time-series telemetry sample persisted into TimescaleDB hypertable."""

    __tablename__ = "probe_metrics"

    sample_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    collector_node_id: Mapped[str] = mapped_column(String(36), nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), nullable=False)
    probe_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    timestamp_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    rtt_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    jitter_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    packet_loss_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    interface_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rx_bps: Mapped[float | None] = mapped_column(Float, nullable=True)
    tx_bps: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_probe_metrics_target_ts", "target_id", "timestamp_utc"),
        Index("ix_probe_metrics_node_ts", "collector_node_id", "timestamp_utc"),
    )


class MonitoredDevice(Base):
    """Inventory device managed by NOC operators and polled by edge collectors."""

    __tablename__ = "monitored_devices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    hostname: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    ip_address: Mapped[str] = mapped_column(String(45), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="core_router", nullable=False)
    assigned_node_id: Mapped[str] = mapped_column(
        String(64), default="edge-nbo-01", index=True, nullable=False
    )
    tcp_ports: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    snmp_community: Mapped[str | None] = mapped_column(String(64), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    rtt_warning_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    loss_warning_pct: Mapped[float | None] = mapped_column(Float, nullable=True)


class AlertIncident(Base):
    """Stateful NOC alert  incident opened by  threshold voilation and autoresolved on recovery."""

    __tablename__ = "alert_incidents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    target_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    hostname: Mapped[str] = mapped_column(String(128), nullable=False)
    collector_node_id: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_code: Mapped[str] = mapped_column(
        String(48), nullable=False
    )  # eg , "TARGET_DOWN","HIGH_LATENCY","PACKET_LOSS"
    severity: Mapped[str] = mapped_column(
        String(16), default="critical", nullable=False
    )  # "critical"|"warning"
    status: Mapped[str] = mapped_column(
        String(16), default="open", index=True, nullable=False
    )  # "open"|"acknowledged"|"resolved"
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    trigger_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    opened_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    acknowledged_at_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_at_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
