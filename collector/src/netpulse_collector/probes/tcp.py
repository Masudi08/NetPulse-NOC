import asyncio
import time

from netpulse_collector.core.models import (
    MonitoredTarget,
    ProbeMetricSample,
    ProbeStatus,
    ProbeType,
)
from netpulse_collector.probes.base import BaseProb
from netpulse_collector.probes.metrics import compute_rtt_status


class TCPPortProbe(BaseProb):
    """Measures TCP 3-way handshake latency across configured target ports."""

    probe_type = ProbeType.TCP_PORT

    async def _probe_single_port(self, host: str, port: int) -> float | None:
        start = time.perf_counter()
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port), timeout=self.timeout_seconds
            )
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            writer.close()
            await writer.wait_closed()
            return round(elapsed_ms, 3)
        except (TimeoutError, OSError):
            return None

    async def execute(self, target: MonitoredTarget) -> ProbeMetricSample:
        ports = target.tcp_ports or [80]
        host = str(target.ip_address)

        results = await asyncio.gather(*(self._probe_single_port(host, p) for p in ports))
        rtts = [rtt for rtt in results if rtt is not None]

        status, avg_rtt, jitter, loss_pct = compute_rtt_status(
            rtt_samples_ms=rtts,
            total_sent=len(ports),
        )
        if not rtts:
            status = ProbeStatus.DOWN

        return ProbeMetricSample(
            collector_node_id=self.collector_node_id,
            target_id=target.id,
            probe_type=self.probe_type,
            status=status,
            rtt_ms=avg_rtt,
            jitter_ms=jitter,
            packet_loss_pct=loss_pct,
            error_detail=None if rtts else f"All TCP ports unreachable:{ports}",
        )
