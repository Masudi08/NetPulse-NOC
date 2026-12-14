import asyncio
import random
from typing import Protocol

import structlog

from netpulse_collector.core.models import ProbeMetricSample
from netpulse_collector.storage.buffer import SQLiteRingBuffer
from netpulse_collector.transport.shipper import (
    PermanentTransportError,
    RetryableTransportError,
)


class BatchShipperProtocol(Protocol):
    """Protocol satisfied by telemetry Shipper and test doubles."""

    async def ship_batch(self, samples: list[ProbeMetricSample]) -> None: ...


class BufferDrainWorker:
    def __init__(
        self,
        buffer: SQLiteRingBuffer,
        shipper: BatchShipperProtocol,
        batch_size: int = 100,
        base_backoff_seconds: float = 1.0,
        max_backoff_seconds: float = 60.0,
        idle_poll_seconds: float = 1.0,
    ) -> None:
        self.buffer = buffer
        self.shipper = shipper
        self.batch_size = batch_size
        self.base_backoff_seconds = base_backoff_seconds
        self.max_backoff_seconds = max_backoff_seconds
        self.idle_poll_seconds = idle_poll_seconds
        self._consecutive_failures = 0
        self.logger = structlog.get_logger("netpulse.drain")

    def compute_backoff_seconds(self) -> float:
        """Compute jittered exponential backoff delay based on consecutive failures."""
        if self._consecutive_failures <= 0:
            return 0.0
        exp_delay = min(
            self.max_backoff_seconds,
            self.base_backoff_seconds * (2 ** (self._consecutive_failures - 1)),
        )
        jitter = random.uniform(0.0, exp_delay * 0.25)
        return float(round(exp_delay + jitter, 3))

    async def drain_once(self) -> int:
        batch = self.buffer.peek_batch(limit=self.batch_size)
        if not batch:
            return 0

        row_ids = [row_id for row_id, _ in batch]
        samples = [sample for _, sample in batch]

        try:
            await self.shipper.ship_batch(samples)
        except RetryableTransportError as exc:
            self._consecutive_failures += 1
            self.logger.warning(
                "ship_batch_retryable_failure",
                consecutive_failures=self._consecutive_failures,
                backoff_seconds=self.compute_backoff_seconds(),
                buffered_total=self.buffer.count(),
                error=str(exc),
            )
            return 0
        except PermanentTransportError as exc:
            # Drop malformed /rejected batch so poison records never block the FIFO queue
            self.buffer.ack_batch(row_ids)
            self.logger.error(
                "ship_batch_permanent_rejection_dropped",
                dropped_count=len(row_ids),
                error=str(exc),
            )
            return 0
        acked = self.buffer.ack_batch(row_ids)
        self._consecutive_failures = 0
        self.logger.info(
            "ship_batch_acknowledged",
            acked_count=acked,
            buffered_remaining=self.buffer.count(),
        )
        return acked

    async def run(self, shutdown_event: asyncio.Event) -> None:
        """Background drain loop that flushes available batches until shutdown"""
        while not shutdown_event.is_set():
            acked = await self.drain_once()

            if self._consecutive_failures > 0:
                sleep_seconds = self.compute_backoff_seconds()
            elif acked > 0 and self.buffer.count() > 0:
                continue
            else:
                sleep_seconds = self.idle_poll_seconds

            try:
                await asyncio.wait_for(shutdown_event.wait(), timeout=sleep_seconds)
            except TimeoutError:
                continue

        # Best effort final flush on graceful shutdown
        await self.drain_once()
