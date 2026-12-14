from pathlib import Path

import httpx

from netpulse_backend.core.config import BackendSettings
from netpulse_backend.db.session import init_database
from netpulse_backend.main import create_app


async def test_targets_crud_and_collector_etag_manifest(tmp_path: Path) -> None:
    settings = BackendSettings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'targets.db'}",
        collector_api_token="sync-token",
    )
    app = create_app(settings=settings)
    await init_database(app.state.engine)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Register a core router assigned to edge-nbo-91
        create_res = await client.post(
            "/api/v1/targets",
            headers={"X-API-Key": "dev-operator-key"},
            json={
                "hostname": "nbo-core-gw-01",
                "ip_address": "10.10.1.1",
                "role": "core_router",
                "assigned_node_id": "edge-nbo-01",
                "tcp_ports": [22, 179],
                "snmp_community": "noc_ro",
            },
        )
        assert create_res.status_code == 201
        created = create_res.json()

        # 2.Fetch collector manifest->200 OK with ETag
        auth_headers = {"Authorization": "Bearer sync-token"}
        m1 = await client.get("/api/v1/collectors/edge-nbo-01/targets", headers=auth_headers)
        assert m1.status_code == 200
        etag = m1.headers["etag"]
        assert m1.json()["target_count"] == 1
        assert m1.json()["targets"][0]["hostname"] == "nbo-core-gw-01"

        # 3. Refetch with matching If-None-Match -> 304 Not Modified
        m2 = await client.get(
            "/api/v1/collectors/edge-nbo-01/targets",
            headers={**auth_headers, "If-None-Match": etag},
        )
        assert m2.status_code == 304

        # 4.Disable target vis PATCH -> Etag chenges and active count drop to 0
        patch_res = await client.patch(
            f"/api/v1/targets/{created['id']}",
            headers={"X-API-Key": "dev-operator-key"},
            json={"enabled": False},
        )
        assert patch_res.status_code == 200

        m3 = await client.get(
            "/api/v1/collectors/edge-nbo-01/targets",
            headers={**auth_headers, "If-None-Match": etag},
        )
        assert m3.status_code == 200
        assert m3.json()["target_count"] == 0

    await app.state.engine.dispose()
