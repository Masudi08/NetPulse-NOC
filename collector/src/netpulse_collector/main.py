import asyncio
import signal
from ipaddress import IPv4Address

import structlog

from netpulse_collector.core.config import CollectorSettings
from netpulse_collector.core.logging import configure_logging
from netpulse_collector.core.models import DeviceRole, MonitoredTarget
from netpulse_collector.probes.icmp import ICMPPingProbe
from netpulse_collector.probes.scheduler import ProbeScheduler
from netpulse_collector.probes.snmp import SNMPInterfaceProbe
from netpulse_collector.probes.tcp import TCPPortProbe
from netpulse_collector.storage.buffer import SQLiteRingBuffer
from netpulse_collector.transport.drain import BufferDrainWorker
from netpulse_collector.transport.shipper import TelemetryShipper


def build_default_targets() -> list[MonitoredTarget]:
    """Return initial target inventory until dynamic backend sync is wired."""
    return [
        MonitoredTarget(
            hostname="loopback-agent",
            ip_address=IPv4Address("127.0.0.1"),
            role=DeviceRole.GATEWAY_SERVER,
            tcp_ports=[22, 9100],
        ),
        MonitoredTarget(
            hostname="dns-resolver-primary",
            ip_address=IPv4Address("8.8.8.8"),
            role=DeviceRole.CORE_ROUTER,
            tcp_ports=[53, 443],
        ),
    ]


class CollectorDaemon:
    """Cordinates periodic network probe loops and graceful shutdown."""

    def __init__(self, settings: CollectorSettings) -> None:
        self.settings = settings
        self.logger = structlog.get_logger("netpulse.daemon").bind(node_id=settings.node_id)
        self._shutdown_event = asyncio.Event()
        self.targets = build_default_targets()
        self.buffer = SQLiteRingBuffer(
            db_path=settings.local_buffer_dir / "telemetry.db",
            max_records=settings.buffer_max_records,
        )
        self.shipper = TelemetryShipper(
            ingest_url=settings.ingest_url,
            collector_node_id=settings.node_id,
            api_token=settings.ingest_api_token,
        )
        self.drain_worker = BufferDrainWorker(
            buffer=self.buffer,
            shipper=self.shipper,
            batch_size=settings.ship_batch_size,
            idle_poll_seconds=settings.drain_interval_seconds,
        )
        self.scheduler = ProbeScheduler(
            probes=[
                ICMPPingProbe(
                    collector_node_id=settings.node_id,
                    timeout_seconds=settings.probe_timeout_seconds,
                ),
                TCPPortProbe(
                    collector_node_id=settings.node_id,
                    timeout_seconds=settings.probe_timeout_seconds,
                ),
                SNMPInterfaceProbe(
                    collector_node_id=settings.node_id,
                    timeout_seconds=settings.probe_timeout_seconds,
                ),
            ],
            max_concurrent=settings.max_concurrent_probes,
        )

    def request_shutdown(self, sig_name: str) -> None:
        self.logger.info("shutdown_signal_received", signal=sig_name)
        self._shutdown_event.set()

    async def _probe_loop(self) -> int:
        tick = 0
        while not self._shutdown_event.is_set():
            tick += 1
            samples = await self.scheduler.run_cycle(self.targets)
            self.buffer.enqueue(samples)
            self.logger.info(
                "probe_tick_buffered",
                tick=tick,
                enqueued=len(samples),
                buffered_total=self.buffer.count(),
            )
            try:
                await asyncio.wait_for(
                    self._shutdown_event.wait(),
                    timeout=self.settings.poll_interval_seconds,
                )
            except TimeoutError:
                continue
        return tick

    async def run(self) -> None:
        self.logger.info(
            "collector_starting",
            environment=self.settings.environment,
            ingest_url=self.settings.ingest_url,
            poll_interval_seconds=self.settings.poll_interval_seconds,
        )
        try:
            results = await asyncio.gather(
                self._probe_loop(),
                self.drain_worker.run(self._shutdown_event),
            )
            total_ticks = results[0]
        finally:
            await self.shipper.close()
            self.buffer.close()
            self.logger.info("collector_stopped_cleanly", total_ticks=total_ticks)


async def async_main() -> None:
    settings = CollectorSettings()
    configure_logging(log_level=settings.log_level, log_format=settings.log_format)

    daemon = CollectorDaemon(settings=settings)
    loop = asyncio.get_running_loop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, daemon.request_shutdown, sig.name)

    await daemon.run()


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
