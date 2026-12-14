from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from netpulse_backend.core.security import require_operator_key
from netpulse_backend.db.models import AlertIncident
from netpulse_backend.schemas.alerts import AlertIncidentOut

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


async def get_db_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        yield session


@router.get("", response_model=list[AlertIncidentOut])
async def list_alerts(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[AlertIncident]:
    stmt = select(AlertIncident).order_by(AlertIncident.opened_at_utc.desc()).limit(limit)
    if status_filter:
        stmt = stmt.where(AlertIncident.status == status_filter)
    rows = await session.execute(stmt)
    return list(rows.scalars().all())


@router.post(
    "/{alert_id}/acknowledge",
    response_model=AlertIncidentOut,
    dependencies=[Depends(require_operator_key)],
)
async def acknowledge_alert(
    alert_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AlertIncident:
    incident = await session.get(AlertIncident, str(alert_id))
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    if incident.status == "resolved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot acknowledge an already resolved alert",
        )
    incident.status = "acknowledged"
    incident.acknowledged_at_utc = datetime.now(UTC)
    await session.commit()
    await session.refresh(incident)
    return incident
