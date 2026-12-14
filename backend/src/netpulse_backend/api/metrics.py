import math
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from netpulse_backend.db.models import CollectorNode, MonitoredDevice, ProbeMetricRecord
from netpulse_backend.schemas.metrics import (
    CollectorNodeStatusOut,
    DashboardSummaryOut,
    DeviceHealthSnapshot,
    MetricPointOut,
    MetricRollupStats,
    TargetMetricsSeriesOut,
    TimeWindow,
)

router = APIRouter(prefix="/api/v1", tags=["metrics"])

WINDOW_DETAILS: dict[TimeWindow, timedelta] = {
    TimeWindow.M15: timedelta(minutes=15),
    TimeWindow.H1: timedelta(hours=1),
    TimeWindow.H6: timedelta(hours=6),
    TimeWindow.H24: timedelta(hours=24),
}

COLLECTOR_STALE_AFTER_SECONDS = 60


async def get_db_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        yield session


def _normalize_utc(dt: datetime) -> datetime:
    """ensure SQLite naive datetimes are treated as UTC-aware"""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _compute_rollup(records: list[ProbeMetricRecord]) -> MetricRollupStats:
    if not records:
        return MetricRollupStats(
            sample_count=0,
            uptime_pct=0.0,
            avg_rtt_ms=None,
            p95_rtt_ms=None,
            max_rtt_ms=None,
            avg_loss_pct=0.0,
        )

    up_count = sum(1 for r in records if r.status == "up")
    uptime_pct = round((up_count / len(records)) * 100.0, 2)

    rtts = sorted(r.rtt_ms for r in records if r.rtt_ms is not None)
    if rtts:
        avg_rtt = round(sum(rtts) / len(rtts), 3)
        p95_idx = min(len(rtts) - 1, math.ceil(0.95 * len(rtts)) - 1)
        p95_rtt = round(rtts[p95_idx], 3)
        max_rtt = round(rtts[-1], 3)
    else:
        avg_rtt = None
        p95_rtt = None
        max_rtt = None

    avg_loss = round(sum(r.packet_loss_pct for r in records) / len(records), 2)
    return MetricRollupStats(
        sample_count=len(records),
        uptime_pct=uptime_pct,
        avg_rtt_ms=avg_rtt,
        p95_rtt_ms=p95_rtt,
        max_rtt_ms=max_rtt,
        avg_loss_pct=avg_loss,
    )


@router.get("/collectors", response_model=list[CollectorNodeStatusOut])
async def list_collectors(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[CollectorNodeStatusOut]:
    now = datetime.now(UTC)
    rows = list(
        (await session.execute(select(CollectorNode).order_by(CollectorNode.node_id.asc())))
        .scalars()
        .all()
    )
    output: list[CollectorNodeStatusOut] = []
    for node in rows:
        last_seen = _normalize_utc(node.last_seen_utc)
        age_seconds = max(0.0, round((now - last_seen).total_seconds(), 2))
        node_status = "online" if age_seconds <= COLLECTOR_STALE_AFTER_SECONDS else "stale"
        output.append(
            CollectorNodeStatusOut(
                node_id=node.node_id,
                status=node_status,
                last_seen_utc=last_seen,
                seconds_since_last_seen=age_seconds,
                total_samples_ingested=node.total_samples_ingested,
            )
        )
    return output


@router.get("/targets/{target_id}/metrics", response_model=TargetMetricsSeriesOut)
async def get_target_metrics(
    target_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    window: Annotated[TimeWindow, Query()] = TimeWindow.H1,
    probe_type: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=10, le=5000)] = 500,
) -> TargetMetricsSeriesOut:
    device = await session.get(MonitoredDevice, str(target_id))
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target not found")

    cutoff = datetime.now(UTC) - WINDOW_DETAILS[window]
    stmt = (
        select(ProbeMetricRecord)
        .where(
            ProbeMetricRecord.target_id == str(target_id),
            ProbeMetricRecord.timestamp_utc >= cutoff,
        )
        .order_by(ProbeMetricRecord.timestamp_utc.asc())
        .limit(limit)
    )
    if probe_type:
        stmt = stmt.where(ProbeMetricRecord.probe_type == probe_type)

    records = list((await session.execute(stmt)).scalars().all())
    stats = _compute_rollup(records)

    points = [
        MetricPointOut(
            timestamp_utc=_normalize_utc(r.timestamp_utc),
            probe_type=r.probe_type,
            status=r.status,
            rtt_ms=r.rtt_ms,
            jitter_ms=r.jitter_ms,
            packet_loss_pct=r.packet_loss_pct,
            interface_index=r.interface_index,
            rx_bps=r.rx_bps,
            tx_bps=r.tx_bps,
            error_detail=r.error_detail,
        )
        for r in records
    ]

    return TargetMetricsSeriesOut(
        target_id=target_id,
        hostname=device.hostname,
        ip_address=device.ip_address,
        window=window,
        probe_type=probe_type,
        stats=stats,
        points=points,
    )


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
async def get_dashboard_summary(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DashboardSummaryOut:
    now = datetime.now(UTC)
    cutoff_24h = now - timedelta(hours=24)

    devices = list(
        (await session.execute(select(MonitoredDevice).order_by(MonitoredDevice.hostname.asc())))
        .scalars()
        .all()
    )
    collectors = await list_collectors(session=session)

    samples_24h_scalar = await session.scalar(
        select(func.count(ProbeMetricRecord.sample_id)).where(
            ProbeMetricRecord.timestamp_utc >= cutoff_24h
        )
    )
    samples_last_24h = int(samples_24h_scalar or 0)
    snapshots: list[DeviceHealthSnapshot] = []
    counts = {"up": 0, "degraded": 0, "down": 0, "unknown": 0}

    for dev in devices:
        latest_stmt = (
            select(ProbeMetricRecord)
            .where(ProbeMetricRecord.target_id == dev.id)
            .order_by(ProbeMetricRecord.timestamp_utc.desc())
            .limit(1)
        )
        latest = (await session.execute(latest_stmt)).scalar_one_or_none()

        if latest is None:
            latest_status = "unknown"
            latest_rtt = None
            latest_loss = None
            last_checked = None
        else:
            latest_status = latest.status if latest.status in counts else "unknown"
            latest_rtt = latest.rtt_ms
            latest_loss = latest.packet_loss_pct
            last_checked = _normalize_utc(latest.timestamp_utc)

        if dev.enabled:
            counts[latest_status] += 1

        snapshots.append(
            DeviceHealthSnapshot(
                target_id=UUID(dev.id),
                hostname=dev.hostname,
                ip_address=dev.ip_address,
                role=dev.role,
                assigned_node_id=dev.assigned_node_id,
                enabled=dev.enabled,
                latest_status=latest_status,
                latest_rtt_ms=latest_rtt,
                latest_packet_loss_pct=latest_loss,
                last_checked_utc=last_checked,
            )
        )
    collectors_online = sum(1 for c in collectors if c.status == "online")
    collectors_stale = sum(1 for c in collectors if c.status == "stale")

    return DashboardSummaryOut(
        total_targets=len(devices),
        enabled_targets=sum(1 for d in devices if d.enabled),
        targets_up=counts["up"],
        targets_degraded=counts["degraded"],
        targets_down=counts["down"],
        targets_unknown=counts["unknown"],
        collectors_online=collectors_online,
        collectors_stale=collectors_stale,
        samples_last_24h=samples_last_24h,
        devices=snapshots,
    )
