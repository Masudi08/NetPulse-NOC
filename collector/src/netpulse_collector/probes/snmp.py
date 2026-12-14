import time
from dataclasses import dataclass
from typing import Protocol

from netpulse_collector.core.models import (
    MonitoredTarget,
    ProbeMetricSample,
    ProbeStatus,
    ProbeType,
)
from netpulse_collector.probes.base import BaseProb

# Standard IF-MIB OIDs (interface index appended ,e.g, .1)
OID_IF_OPER_STATUS = "1.3.6.1.2.1.2.2.1.8"
OID_IF_IN_OCTETS = "1.3.6.1.2.1.2.2.1.10"
OID_IF_OUT_OCTECTS = "1.3.6.1.2.1.2.2.1.16"
COUNTER32_MAX = 2**32


@dataclass(frozen=True, slots=True)
class InterfaceCounterSnapshot:
    oper_status: int  # 1=up,2=down
    in_octets: int
    out_octets: int
    monotonic_ts: float


class SNMPClientProtocol(Protocol):
    async def fetch_interface_counters(
        self,
        host: str,
        community: str,
        interface_index: int,
        timeout_seconds: float,
    ) -> InterfaceCounterSnapshot: ...


def compute_counter_delta(previous: int, current: int, counter_max: int = COUNTER32_MAX) -> int:
    """Compute non-negative octet delta accounting for 32-bit counter wraparound"""
    if current >= previous:
        return current - previous
    return (counter_max - previous) + current


def compute_throughput_bps(
    prev: InterfaceCounterSnapshot,
    curr: InterfaceCounterSnapshot,
) -> tuple[float, float]:
    """Calculate (rx_bps,tx_bps) from two consecutive counter snapshots"""
    elapsed = curr.monotonic_ts - prev.monotonic_ts
    if elapsed <= 0:
        return 0.0, 0.0

    rx_bytes = compute_counter_delta(prev.in_octets, curr.in_octets)
    tx_bytes = compute_counter_delta(prev.out_octets, curr.out_octets)

    rx_bps = round((rx_bytes * 8.0) / elapsed, 2)
    tx_bps = round((tx_bytes * 8.0) / elapsed, 2)
    return rx_bps, tx_bps


class LocalMockSNMPClient:
    """Deterministic simulated SNMP responder for local development without hardware."""

    def __init__(self) -> None:
        self._tick = 0

    async def fetch_interface_counters(
        self,
        host: str,
        community: str,
        interface_index: int,
        timeout_seconds: float,
    ) -> InterfaceCounterSnapshot:
        self._tick += 1
        # Simulate ~25 MBPS RX and ~8 MBPS TX incremental
        return InterfaceCounterSnapshot(
            oper_status=1,
            in_octets=(self._tick * 15_625_000) % COUNTER32_MAX,
            out_octets=(self._tick * 5_000_000) % COUNTER32_MAX,
            monotonic_ts=time.monotonic(),
        )


class SNMPInterfaceProbe(BaseProb):
    """Polls SNMP IF-MIB counters & derives interface operational state and bps rates."""

    probe_type = ProbeType.SNMP_INTERFACE

    def __init__(
        self,
        collector_node_id: str,
        timeout_seconds: float = 2.0,
        client: SNMPClientProtocol | None = None,
        interface_index: int = 1,
    ) -> None:
        super().__init__(collector_node_id=collector_node_id, timeout_seconds=timeout_seconds)
        self.client: SNMPClientProtocol = client or LocalMockSNMPClient()
        self.interface_index = interface_index
        self._previous_snapshots: dict[str, InterfaceCounterSnapshot] = {}

    async def execute(self, target: MonitoredTarget) -> ProbeMetricSample:
        host = str(target.ip_address)
        community = "public"
        cache_key = f"{target.id}:{self.interface_index}"

        start = time.perf_counter()

        try:
            snapshot = await self.client.fetch_interface_counters(
                host=host,
                community=community,
                interface_index=self.interface_index,
                timeout_seconds=self.timeout_seconds,
            )
            rtt_ms = round((time.perf_counter() - start) * 1000.0, 3)
        except TimeoutError:
            return ProbeMetricSample(
                collector_node_id=self.collector_node_id,
                target_id=target.id,
                probe_type=self.probe_type,
                status=ProbeStatus.TIMEOUT,
                packet_loss_pct=100.0,
                error_detail=f"SNMP timeout querying {host} ifIndex={self.interface_index}",
            )
        except OSError as exc:
            return ProbeMetricSample(
                collector_node_id=self.collector_node_id,
                target_id=target.id,
                probe_type=self.probe_type,
                status=ProbeStatus.DOWN,
                packet_loss_pct=100.0,
                error_detail=f"SNMP transport error:{exc}",
            )

        prev = self._previous_snapshots.get(cache_key)
        self._previous_snapshots[cache_key] = snapshot

        rx_bps: float | None = None
        tx_bps: float | None = None
        if prev is not None:
            rx_bps, tx_bps = compute_throughput_bps(prev=prev, curr=snapshot)

        status = ProbeStatus.UP if snapshot.oper_status == 1 else ProbeStatus.DOWN

        return ProbeMetricSample(
            collector_node_id=self.collector_node_id,
            target_id=target.id,
            probe_type=self.probe_type,
            status=status,
            rtt_ms=rtt_ms,
            packet_loss_pct=0.0,
            interface_index=self.interface_index,
            rx_bps=rx_bps,
            tx_bps=tx_bps,
            error_detail=None if status == ProbeStatus.UP else "Interface ifOperStatus is DOWN",
        )
