from pathlib import Path

import httpx

from netpulse_backend.core.config import BackendSettings
from netpulse_backend.db.session import init_database
from netpulse_backend.main import create_app


async def test_operator_api_key_enforced_and_openapi_published(tmp_path: Path) -> None:
    settings = BackendSettings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'sec.db'}",
        operator_api_key="super-secret-op-key",
    )
    app = create_app(settings=settings)
    await init_database(app.state.engine)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1.OpenAPI schema & healthz are accessible
        openapi_res = await client.get("/openapi.json")
        assert openapi_res.status_code == 200
        paths = openapi_res.json()["paths"]
        assert "/api/v1/telemetry/ingest" in paths
        assert "/api/v1/dashboard/summary" in paths
        assert "/api/v1/alerts" in paths

        # 2.Mutating target creation without X-API-Key-. 401 Unauthorized
        unauth_res = await client.post(
            "/api/v1/targets",
            json={
                "hostname": "unauthorized-rtr",
                "ip_address": "10.0.0.99",
            },
        )
        assert unauth_res.status_code == 401

        # 3.Mutating target creation with wrong X-API-Key ->401 Unauthorized
        wrong_res = await client.post(
            "/api/v1/targets",
            headers={"X-API-Key": "wrong-key"},
            json={
                "hostname": "unauthorized-rtr",
                "ip_address": "10.0.0.99",
            },
        )
        assert wrong_res.status_code == 401

        # 4. Valid X-API-Key succeeds -> 201 Created
        ok_res = await client.post(
            "/api/v1/targets",
            headers={"X-API-Key": "super-secret-op-key"},
            json={
                "hostname": "authorized-core-router",
                "ip_address": "10.0.0.1",
            },
        )
        assert ok_res.status_code == 201

    await app.state.engine.dispose()
