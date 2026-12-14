import json
from pathlib import Path
from uuid import uuid4

import httpx

from netpulse_collector.transport.sync import TargetSyncWorker


async def test_target_sync_caches_manifest_and_survives_offline_boot(tmp_path: Path) -> None:
    cache_file = tmp_path / "targets_cache.json"
    target_id = str(uuid4())
    manifest_payload = {
        "collector_node_id": "edge-nbo-01",
        "manifest_version": "abc12345def67890",
        "target_count": 1,
        "targets": [
            {
                "id": target_id,
                "hostname": "mombase-pop-rtr",
                "ip_address": "10.10.1.1",
                "role": "core_router",
                "tcp_ports": [22, 443],
                "snmp_community": "public",
                "enabled": True,
            }
        ],
    }

    def online_handler(request: httpx.Request) -> httpx.Response:
        if request.headers.get("if-none-match") == '"abc12345def67890"':
            return httpx.Response(304, headers={"ETag": '"abc12345def67890"'})
        return httpx.Response(
            200,
            text=json.dumps(manifest_payload),
            headers={"ETag": '"abc12345def67890"'},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(online_handler)) as client:
        worker = TargetSyncWorker(
            manifest_url="http://noc.local/api/v1/collectors/edge-nbo-01/targets",
            collector_node_id="edge-nbo-01",
            api_token="tok",
            cache_path=cache_file,
            client=client,
        )
        synced = await worker.sync_once()
        assert synced is not None
        assert len(synced) == 1
        assert synced[0].hostname == "mombase-pop-rtr"
        assert cache_file.exists()

        # Second sync with manual ETag returns None(no reload needed)
        assert await worker.sync_once() is None

    # Simulate cold reboot  while central API is unreachabe->loads from disk cache
    cold_worker = TargetSyncWorker(
        manifest_url="http://noc.local/api/v1/collectors/edge-nbo-01/targets",
        collector_node_id="edge-nbo-01",
        api_token="tok",
        cache_path=cache_file,
    )
    restored = cold_worker.load_cached_targets()
    assert restored is not None
    assert len(restored) == 1
    assert restored[0].hostname == "mombase-pop-rtr"
    await cold_worker.close()
