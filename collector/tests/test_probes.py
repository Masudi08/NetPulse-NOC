import asyncio
from ipaddress import IPv4Address

from netpulse_collector.core.models import MonitoredTarget, ProbeStatus, ProbeType
from netpulse_collector.probes.icmp import build_icmp_echo_packet, internet_checksum
from netpulse_collector.probes.metrics import compute_rtt_status
from netpulse_collector.probes.scheduler import ProbeScheduler
from netpulse_collector.probes.tcp import TCPPortProbe


def test_icmp_packet_checksum_verifies_to_zero() -> None:
    packet = build_icmp_echo_packet(identifier=0x1234, sequence=1, payload=b"PINGTEST")
    assert len(packet) == 16
    # RFC 1071: checksum over a valid header+payload including its checksum equals 0
    assert internet_checksum(packet) == 0


def test_compute_stats_calculates_jitter_and_degraded_state() -> None:
    status, avg_rtt, jitter, loss = compute_rtt_status([10.0, 20.0, 15.0], total_sent=3)
    assert status == ProbeStatus.UP
    assert avg_rtt == 15.0
    assert jitter == 7.5
    assert loss == 0.0

    deg_status, _, _, deg_loss = compute_rtt_status([200.0, 210.0], total_sent=4)
    assert deg_status == ProbeStatus.DEGRADED
    assert deg_loss == 50.0


async def test_tcp_probe_connects_to_ephemeral_local_servers() -> None:
    async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(handle_client, "127.0.0.1", 0)
    bound_port = server.sockets[0].getsockname()[1]

    try:
        target = MonitoredTarget(
            hostname="local-test-node",
            ip_address=IPv4Address("127.0.0.1"),
            tcp_ports=[bound_port, 65534],
        )
        probe = TCPPortProbe(collector_node_id="edge-nbo-01", timeout_seconds=0.5)
        sample = await probe.execute(target)

        assert sample.probe_type == ProbeType.TCP_PORT
        assert sample.status == ProbeStatus.DEGRADED
        assert sample.packet_loss_pct == 50.0
        assert sample.rtt_ms is not None and sample.rtt_ms >= 0.0
    finally:
        server.close()
        await server.wait_closed()


async def test_scheduler_skips_disabled_target_and_collects_enabled() -> None:
    async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(handle_client, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]

    try:
        targets = [
            MonitoredTarget(
                hostname="up_node", ip_address=IPv4Address("127.0.0.1"), tcp_ports=[port]
            ),
            MonitoredTarget(
                hostname="disabled-node",
                ip_address=IPv4Address("127.0.0.1"),
                tcp_ports=[port],
                enabled=False,
            ),
        ]
        scheduler = ProbeScheduler(
            probes=[TCPPortProbe(collector_node_id="edge-nbo-01", timeout_seconds=0.5)],
            max_concurrent=5,
        )
        samples = await scheduler.run_cycle(targets)
        assert len(samples) == 1
        assert samples[0].status == ProbeStatus.UP
    finally:
        server.close()
        await server.wait_closed()
