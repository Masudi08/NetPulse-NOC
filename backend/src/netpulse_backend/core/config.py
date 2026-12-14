from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class BackendSettings(BaseSettings):
    """Runtime settings for the Netpulse NOC central API"""

    model_config = SettingsConfigDict(
        env_prefix="NETPULSE_API_",
        env_file=".env",
        extra="ignore",
    )

    environment: str = Field(default="development")
    database_url: str = Field(
        default="sqlite+aiosqlite:///./netpulse_dev.db"
    )
    collector_api_token: str = Field(default="dev-collector-token")
    log_level: str = Field(default="INFO")
    alert_webhook_url: str | None = Field(
        default=None,
        description="Optional HTTP webhook endpoint (Slack/Teams/PagerDuty) for alert transitions.",
    )
    operator_api_key: str = Field(
        default="dev-operator-key",
        min_length=8,
        description="API key required via X-API-Key header for mutating NOC operator actions.",
    )
