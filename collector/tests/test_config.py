import pytest
from pydantic import ValidationError

from netpulse_collector.core.config import CollectorSettings, Environment, LogFormat


def test_default_settings_valid() -> None:
    settings = CollectorSettings()
    assert settings.node_id == "edge-nbo-01"
    assert settings.environment == Environment.DEVELOPMENT
    assert settings.log_format == LogFormat.CONSOLE
    assert settings.probe_timeout_seconds < settings.poll_interval_seconds


def test_invalid_log_level_raises() -> None:
    with pytest.raises(ValidationError, match="log_level"):
        CollectorSettings(log_level="VERBOSE")


def test_timeout_must_be_smaller_than_poll_interval() -> None:
    with pytest.raises(ValidationError, match="probe_timeout_seconds"):
        CollectorSettings(poll_interval_seconds=3.0, probe_timeout_seconds=3.5)
