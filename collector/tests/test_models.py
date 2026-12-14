from ipaddress import IPv4Address

import pytest
from pydantic import ValidationError

from netpulse_collector.core.models import (
    DeviceRole,
    MonitoredTarget,
    ProbeMetricSample,
    ProbeStatus,
    ProbeType,
)


def test_monitored_target_parses_ipv4() -> None:
    target = MonitoredTarget(
        hostname="core-gw-rongai.evolutionisp.local",
        ip_address=IPv4Address("192.168.88.1"),
        role=DeviceRole.CORE_ROUTER,
        tags={"vendor": "MikroTik", "model": "RB951"},
    )
    assert target.ip_address == IPv4Address("192.168.88.1")
    assert target.role == DeviceRole.CORE_ROUTER


def test_probe_metrics_sample_rejects_invalid_packet_loss() -> None:
    target = MonitoredTarget(hostname="ont-1", ip_address=IPv4Address("10.0.12.44"))
    with pytest.raises(ValidationError):
        ProbeMetricSample(
            collector_node_id="edge-nbo-01",
            target_id=target.id,
            probe_type=ProbeType.ICMP_PING,
            status=ProbeStatus.DEGRADED,
            packet_loss_pct=125.0,
        )
