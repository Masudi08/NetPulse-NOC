from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from netpulse_backend.api.alerts import router as alerts_router
from netpulse_backend.api.ingest import router as ingest_router
from netpulse_backend.api.metrics import router as metrics_router
from netpulse_backend.api.targets import router as targets_router
from netpulse_backend.api.ws import router as ws_router
from netpulse_backend.core.config import BackendSettings
from netpulse_backend.db.session import create_engine_and_sessionmaker, init_database
from netpulse_backend.services.broadcaster import LiveEventBroadcaster
from netpulse_backend.services.webhooks import WebhookDispatcher


def create_app(settings: BackendSettings | None = None) -> FastAPI:
    cfg = settings or BackendSettings()
    engine, session_factory = create_engine_and_sessionmaker(cfg.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        await init_database(engine)
        yield
        await app.state.webhook_dispatcher.close()
        await engine.dispose()

    app = FastAPI(
        title="NetPulse NOC Central API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.broadcaster = LiveEventBroadcaster()
    app.state.webhook_dispatcher = WebhookDispatcher(webhook_url=cfg.alert_webhook_url)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(ingest_router)
    app.include_router(targets_router)
    app.include_router(metrics_router)
    app.include_router(alerts_router)
    app.include_router(ws_router)

    @app.get("/healthz", tags=["system"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "environment": cfg.environment}

    return app


app = create_app()
