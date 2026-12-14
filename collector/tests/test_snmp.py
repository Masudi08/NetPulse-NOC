from ipaddress import IPv4Address
from uuid import uuid4

from netpulse_collector.core.models import MonitoredTarget, ProbeStatus
from netpulse_collector.probes.snmp import (
    COUNTER32_MAX,
    InterfaceCounterSnapshot,
    SNMPInterfaceProbe,
    compute_counter_delta,
    compute_throughput_bps,
)


class StubSNMPClient:
    def __init__(self, snapshots: list[InterfaceCounterSnapshot]) -> None:
        self._snapshots = list(snapshots)

    async def fetch_interface_counters(
        self,
        host: str,
        community: str,
        interface_index: int,
        timeout_seconds: float,
    ) -> InterfaceCounterSnapshot:
        return self._snapshots.pop(0)


def test_counter32_wraparound_delta() -> None:
    # Counter wrapped past 2^32 -1 back to 500
    delta = compute_counter_delta(previous=COUNTER32_MAX - 1000, current=500)
    assert delta == 1500


def test_compute_throughput_bps() -> None:
    s1 = InterfaceCounterSnapshot(
        oper_status=1, in_octets=1_000_000, out_octets=500_000, monotonic_ts=10.0
    )
    s2 = InterfaceCounterSnapshot(
        oper_status=1, in_octets=2_250_000, out_octets=1_000_000, monotonic_ts=11.0
    )
    rx_bps, tx_bps = compute_throughput_bps(s1, s2)
    assert rx_bps == 10_000_000.00  # 1.25 MB * 8 =10Mbps
    assert tx_bps == 4_000_000.0  # 0.50MB * 8 = 4Mbps


async def test_snmp_probe_two_consecutive_ticks_compute_rates() -> None:
    target = MonitoredTarget(
        id=uuid4(),
        hostname="mikrotik-core-01",
        ip_address=IPv4Address("10.0.0.1"),
    )
    stub = StubSNMPClient(
        [
            InterfaceCounterSnapshot(
                oper_status=1, in_octets=1000, out_octets=2000, monotonic_ts=100.0
            ),
            InterfaceCounterSnapshot(
                oper_status=1, in_octets=13500, out_octets=4500, monotonic_ts=101.0
            ),
        ]
    )
    probe = SNMPInterfaceProbe(collector_node_id="edge-nbo-01", client=stub, interface_index=2)

    first = await probe.execute(target)
    assert first.status == ProbeStatus.UP
    assert first.rx_bps is None

    second = await probe.execute(target)
    assert second.status == ProbeStatus.UP
    assert second.rx_bps == 100_000.0
    assert second.tx_bps == 20_000.0
