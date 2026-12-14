import asyncio
import json
from collections.abc import Callable
from pathlib import Path

import httpx
import structlog
from pydantic import BaseModel, ValidationError

from netpulse_collector.core.models import DeviceRole, MonitoredTarget


class RemoteTargetItem(BaseModel):
    """Target record returned inside CollectorTargetManifest."""

    id: str
    hostname: str
    ip_address: str
    role: str = "core_router"
    tcp_ports: list[int] = []
    snmp_community: str | None = None
    enabled: bool = True


class RemoteTargetManifest(BaseModel):
    """Response model from Get /api/v1/collectors/{node_id}/targets."""

    collector_node_id: str
    manifest_version: str
    target_count: int
    targets: list[RemoteTargetItem]


def _to_monitored_targets(items: list[RemoteTargetItem]) -> list[MonitoredTarget]:
    converted: list[MonitoredTarget] = []
    for item in items:
        if not item.enabled:
            continue
        try:
            role = DeviceRole(item.role)
        except ValueError:
            role = DeviceRole.CORE_ROUTER
        converted.append(
            MonitoredTarget(
                id=item.id,  # type: ignore[arg-type]
                hostname=item.hostname,
                ip_address=item.ip_address,  # type: ignore[arg-type]
                role=role,
                tcp_ports=item.tcp_ports,
                snmp_community=item.snmp_community,
            )
        )
    return converted


class TargetSyncWorker:
    """Periodically syncs target inventory from central API with local disk fallback"""

    def __init__(
        self,
        manifest_url: str,
        collector_node_id: str,
        api_token: str,
        cache_path: Path,
        sync_interval_seconds: float = 30.0,
        timeout_seconds: float = 5.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.manifest_url = manifest_url
        self.collector_node_id = collector_node_id
        self.api_token = api_token
        self.cache_path = cache_path
        self.sync_interval_seconds = sync_interval_seconds
        self.timeout_seconds = timeout_seconds
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=timeout_seconds)
        self._current_etag: str | None = None
        self.logger = structlog.get_logger("netpulse.sync").bind(node_id=collector_node_id)

    def load_cached_targets(self) -> list[MonitoredTarget] | None:
        if not self.cache_path.exists():
            return None
        try:
            raw = self.cache_path.read_text(encoding="utf-8")
            manifest = RemoteTargetManifest.model_validate_json(raw)
            self._current_etag = f'"{manifest.manifest_version}"'
            return _to_monitored_targets(manifest.targets)
        except (OSError, ValidationError) as exc:
            self.logger.warning("target_cache_load_failed", error=str(exc))
            return None

    def _save_cache(self, manifest: RemoteTargetManifest) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps(manifest.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )

    async def sync_once(self) -> list[MonitoredTarget] | None:
        # Fetch latest target list. Returns new list if changed, or None if unchanged or offline.
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "X-Node-ID": self.collector_node_id,
        }
        if self._current_etag:
            headers["If-None-Match"] = self._current_etag

        try:
            response = await self._client.get(
                self.manifest_url,
                headers=headers,
                timeout=self.timeout_seconds,
            )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            self.logger.warning("target_sync_offline_using_existing", error=str(exc))
            return None

        if response.status_code == 304:
            return None

        if response.status_code != 200:
            self.logger.warning(
                "target_sync_unexpected_status",
                status_code=response.status_code,
            )
            return None

        manifest = RemoteTargetManifest.model_validate_json(response.text)
        self._current_etag = response.headers.get("ETag") or f'"{manifest.manifest_version}"'
        self._save_cache(manifest)
        targets = _to_monitored_targets(manifest.targets)
        self.logger.info(
            "target_manifest_synced",
            manifest_version=manifest.manifest_version,
            target_count=len(targets),
        )
        return targets

    async def run(
        self,
        shutdown_event: asyncio.Event,
        on_targets_updated: Callable[[list[MonitoredTarget]], None],
    ) -> None:
        while not shutdown_event.is_set():
            updated = await self.sync_once()
            if updated is not None:
                on_targets_updated(updated)
            try:
                await asyncio.wait_for(
                    shutdown_event.wait(),
                    timeout=self.sync_interval_seconds,
                )
            except TimeoutError:
                continue

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()
