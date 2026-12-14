import gzip
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from netpulse_backend.core.config import BackendSettings
from netpulse_backend.db.models import CollectorNode, ProbeMetricRecord
from netpulse_backend.schemas.telemetry import (
    TelemetryBatchEnvelopeIn,
    TelemetryIngestAck,
)
from netpulse_backend.services.alerting import evaluate_samples_for_alerts
from netpulse_backend.services.broadcaster import LiveEventBroadcaster
from netpulse_backend.services.webhooks import WebhookDispatcher

router = APIRouter(prefix="/api/v1/telemetry", tags=["telemetry"])


def get_settings(request: Request) -> BackendSettings:
    settings: BackendSettings = request.app.state.settings
    return settings


async def get_db_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        yield session


@router.post(
    "/ingest",
    response_model=TelemetryIngestAck,
    status_code=status.HTTP_202_ACCEPTED,
)
async def ingest_telemetry_batch(
    request: Request,
    settings: Annotated[BackendSettings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    authorization: Annotated[str | None, Header()] = None,
    x_node_id: Annotated[str | None, Header()] = None,
    content_encoding: Annotated[str | None, Header()] = None,
) -> TelemetryIngestAck:
    expected_auth = f"Bearer {settings.collector_api_token}"
    if authorization != expected_auth:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing collector bearer token",
        )
    if not x_node_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing X-Node-ID header",
        )

    raw_body = await request.body()
    if content_encoding and "gzip" in content_encoding.lower():
        try:
            raw_body = gzip.decompress(raw_body)
        except OSError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid gzip payload:{exc}",
            ) from exc

    try:
        envelope = TelemetryBatchEnvelopeIn.model_validate_json(raw_body)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=exc.errors(),
        ) from exc

    if envelope.collector_node_id != x_node_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-Node-ID header does not match envelope collector_node_id",
        )

    # Idempotency check:skip sample_ids already stored from a previous entry
    incoming_ids = [str(s.sample_id) for s in envelope.samples]
    existing_rows = await session.execute(
        select(ProbeMetricRecord.sample_id).where(ProbeMetricRecord.sample_id.in_(incoming_ids))
    )
    existing_ids = set(existing_rows.scalars().all())

    new_records: list[ProbeMetricRecord] = []
    for sample in envelope.samples:
        sid = str(sample.sample_id)
        if sid in existing_ids:
            continue
        new_records.append(
            ProbeMetricRecord(
                sample_id=sid,
                collector_node_id=sample.collector_node_id,
                target_id=str(sample.target_id),
                probe_type=sample.probe_type,
                status=sample.status,
                timestamp_utc=sample.timestamp_utc,
                rtt_ms=sample.rtt_ms,
                jitter_ms=sample.jitter_ms,
                packet_loss_pct=sample.packet_loss_pct,
                interface_index=sample.interface_index,
                rx_bps=sample.rx_bps,
                tx_bps=sample.tx_bps,
                error_detail=sample.error_detail,
            )
        )

    # Upsert collector node heartbeat
    node = await session.get(CollectorNode, x_node_id)
    if node is None:
        node = CollectorNode(
            node_id=x_node_id,
            last_seen_utc=datetime.now(UTC),
            total_samples_ingested=len(new_records),
        )
        session.add(node)
    else:
        node.last_seen_utc = datetime.now(UTC)
        node.total_samples_ingested += len(new_records)

    session.add_all(new_records)
    alert_events = await evaluate_samples_for_alerts(session=session, records=new_records)
    await session.commit()

    broadcaster: LiveEventBroadcaster | None = getattr(request.app.state, "broadcaster", None)
    webhook_dispatcher: WebhookDispatcher | None = getattr(
        request.app.state, "webhook_dispatcher", None
    )
    if new_records:
        if broadcaster is not None:
            await broadcaster.broadcast(
                "TELEMETRY_BATCH",
                {
                    "collector_node_id": x_node_id,
                    "ingested_count": len(new_records),
                },
            )
        for alert_evt in alert_events:
            if broadcaster is not None:
                await broadcaster.broadcast(alert_evt["type"], alert_evt)
            if webhook_dispatcher is not None:
                await webhook_dispatcher.send_alert_event(alert_evt)
    return TelemetryIngestAck(
        collector_node_id=x_node_id,
        ingested_count=len(new_records),
        duplicate_skipped=len(envelope.samples) - len(new_records),
    )
