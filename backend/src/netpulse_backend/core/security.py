import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from netpulse_backend.core.config import BackendSettings


def get_settings(request: Request) -> BackendSettings:
    settings: BackendSettings = request.app.state.settings
    return settings


def require_operator_key(
    settings: Annotated[BackendSettings, Depends(get_settings)],
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> None:
    """Protect mutating NOC operator endpoints with constant-time X-API-Key check."""
    if x_api_key is None or not secrets.compare_digest(
        x_api_key.encode("utf-8"),
        settings.operator_api_key.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X_API_Key header",
        )
