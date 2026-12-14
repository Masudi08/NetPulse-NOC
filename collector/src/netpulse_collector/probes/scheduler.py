import asyncio
import time

import structlog

from netpulse_collector.core.models import MonitoredTarget, ProbeMetricSample
from netpulse_collector.probes.base import BaseProb


class ProbeScheduler:
    """Executes multiple probe types across targets with bounded concurrency"""

    def __init__(self, probes: list[BaseProb], max_concurrent: int = 100) -> None:
        self.probes = probes
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self.logger = structlog.get_logger("netpulse.scheduler")

    async def _run_bounded(self, probe: BaseProb, target: MonitoredTarget) -> ProbeMetricSample:
        async with self._semaphore:
            return await probe.execute(target)

    async def run_cycle(self, targets: list[MonitoredTarget]) -> list[ProbeMetricSample]:
        active_targets = [t for t in targets if t.enabled]
        if not active_targets or not self.probes:
            return []

        start = time.perf_counter()
        tasks = [
            self._run_bounded(probe, target) for target in active_targets for probe in self.probes
        ]
        samples = await asyncio.gather(*tasks)
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)

        self.logger.info(
            "probe_cycle_completed",
            targets=len(active_targets),
            samples_collected=len(samples),
            duration_ms=duration_ms,
        )
        return list(samples)
