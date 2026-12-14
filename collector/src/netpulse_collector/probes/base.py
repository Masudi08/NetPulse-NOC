from abc import ABC, abstractmethod

from netpulse_collector.core.models import MonitoredTarget, ProbeMetricSample, ProbeType


class BaseProb(ABC):
    """Abstract interface implemented by all network telemetry probes."""

    probe_type: ProbeType

    def __init__(self, collector_node_id: str, timeout_seconds: float) -> None:
        self.collector_node_id = collector_node_id
        self.timeout_seconds = timeout_seconds

    @abstractmethod
    async def execute(self, target: MonitoredTarget) -> ProbeMetricSample:
        """Run a single probe cycle against `target` and return a telemetry sample."""
