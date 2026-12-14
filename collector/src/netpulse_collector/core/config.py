from enum import StrEnum
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class LogFormat(StrEnum):
    CONSOLE = "console"
    JSON = "json"


class CollectorSettings(BaseSettings):
    """Strongly typed configuration loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="NETPULSE_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )
    node_id: str = Field(
        default="edge-nbo-01",
        min_length=3,
        max_length=64,
        description="Unique identifier for this edge collector agent",
    )
    environment: Environment = Field(default=Environment.DEVELOPMENT)
    log_level: str = Field(default="INFO")
    log_format: LogFormat = Field(default=LogFormat.CONSOLE)

    # UPSTREAM SHIPPING
    ingest_url: str = Field(default="http://127.0.0.1:8000/api/v1/telemetry/ingest")
    ingest_api_token: str = Field(default="dev-collector-token")
    ship_batch_size: int = Field(default=100, ge=1, le=5_000)
    drain_interval_seconds: float = Field(default=2.0, ge=0.2, le=60.0)

    # PROBE SCHEDULER PARAMETERS
    poll_interval_seconds: float = Field(default=5.0, ge=0.5, le=300.0)
    probe_timeout_seconds: float = Field(default=2.0, ge=0.1, le=30.0)
    max_concurrent_probes: int = Field(default=100, ge=1, le=5000)
    target_sync_interval_seconds: float = Field(default=30.0, ge=2.0, le=3600.0)

    # Upstream collector ingestion server settings
    ingestion_host: str = Field(default="127.0.0.1")
    ingestion_port: int = Field(default=9100, ge=1024, le=65535)
    local_buffer_dir: Path = Field(default=Path("./data/buffer"))
    buffer_max_records: int = Field(default=50_000, ge=100, le=5_000_000)

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        normalized = value.upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in allowed:
            raise ValueError(f"Invalid log_level `{value}`. Expected one of {sorted(allowed)}.")
        return normalized

    @field_validator("probe_timeout_seconds")
    @classmethod
    def timeout_less_than_interval(cls, timeout: float, info: object) -> float:
        data = getattr(info, "data", {})
        interval = data.get("poll_interval_seconds")
        if interval is not None and timeout >= interval:
            raise ValueError(
                "probe_timeout_seconds must be strictly less than poll_interval_seconds"
            )
        return timeout

    @property
    def target_manifest_url(self) -> str:
        base = self.ingest_url.rsplit("/telemetry/ingest", 1)[0]
        return f"{base}/collectors/{self.node_id}/targets"
