import hashlib
import json
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from netpulse_backend.core.config import BackendSettings
from netpulse_backend.core.security import require_operator_key
from netpulse_backend.db.models import MonitoredDevice
from netpulse_backend.schemas.targets import (
    CollectorTargetManifest,
    MonitoredDeviceCreate,
    MonitoredDeviceOut,
    MonitoredDeviceUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["targets"])


def get_settings(request: Request) -> BackendSettings:
    settings: BackendSettings = request.app.state.settings
    return settings


async def get_db_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        yield session


def require_collector_auth(
    settings: Annotated[BackendSettings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    if authorization != f"Bearer {settings.collector_api_token}":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing collector bearer token",
        )


@router.post(
    "/targets",
    response_model=MonitoredDeviceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_operator_key)],
)
async def create_target(
    payload: MonitoredDeviceCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MonitoredDevice:
    existing = await session.execute(
        select(MonitoredDevice).where(MonitoredDevice.hostname == payload.hostname)
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Target hostname `{payload.hostname}` already exists",
        )

    device = MonitoredDevice(
        hostname=payload.hostname,
        ip_address=str(payload.ip_address),
        role=payload.role,
        assigned_node_id=payload.assigned_node_id,
        tcp_ports=payload.tcp_ports,
        snmp_community=payload.snmp_community,
        enabled=payload.enabled,
        rtt_warning_ms=payload.rtt_warning_ms,
        loss_warning_pct=payload.loss_warning_pct,
    )
    session.add(device)
    await session.commit()
    await session.refresh(device)
    return device


@router.get("/targets", response_model=list[MonitoredDeviceOut])
async def list_targets(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    node_id: str | None = None,
) -> list[MonitoredDevice]:
    stmt = select(MonitoredDevice).order_by(MonitoredDevice.hostname.asc())
    if node_id:
        stmt = stmt.where(MonitoredDevice.assigned_node_id == node_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


@router.patch(
    "/targets/{target_id}",
    response_model=MonitoredDeviceOut,
    dependencies=[Depends(require_operator_key)],
)
async def update_target(
    target_id: UUID,
    payload: MonitoredDeviceUpdate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MonitoredDevice:
    device = await session.get(MonitoredDevice, str(target_id))
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target not found.")

    updates = payload.model_dump(exclude_unset=True)
    if "ip_address" in updates and updates["ip_address"] is not None:
        updates["ip_address"] = str(updates["ip_address"])

    for field, value in updates.items():
        setattr(device, field, value)
    device.updated_at_utc = datetime.now(UTC)

    await session.commit()
    await session.refresh(device)
    return device


@router.delete(
    "/targets/{target_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_operator_key)],
)
async def delete_target(
    target_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    device = await session.get(MonitoredDevice, str(target_id))
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target not found")
    await session.delete(device)
    await session.commit()


@router.get(
    "/collectors/{node_id}/targets",
    response_model=CollectorTargetManifest,
    dependencies=[Depends(require_collector_auth)],
)
async def get_collector_target_manifest(
    node_id: str,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    if_none_match: Annotated[str | None, Header()] = None,
) -> CollectorTargetManifest | Response:
    stmt = (
        select(MonitoredDevice)
        .where(
            MonitoredDevice.assigned_node_id == node_id,
            MonitoredDevice.enabled.is_(True),
        )
        .order_by(MonitoredDevice.hostname.asc())
    )
    rows = list((await session.execute(stmt)).scalars().all())
    serialized = [MonitoredDeviceOut.model_validate(r) for r in rows]

    fingerprint_input = json.dumps(
        [item.model_dump(mode="json") for item in serialized],
        sort_keys=True,
    ).encode("utf-8")
    manifest_version = hashlib.sha256(fingerprint_input).hexdigest()[:16]
    etag = f'"{manifest_version}"'

    if if_none_match == etag:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers={"ETag": etag})

    response.headers["ETag"] = etag
    return CollectorTargetManifest(
        collector_node_id=node_id,
        manifest_version=manifest_version,
        target_count=len(serialized),
        targets=serialized,
    )
