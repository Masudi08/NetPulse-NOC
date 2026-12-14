from pathlib import Path
from uuid import uuid4

from netpulse_collector.core.models import ProbeMetricSample, ProbeStatus, ProbeType
from netpulse_collector.storage.buffer import SQLiteRingBuffer


def _make_sample(rtt: float) -> ProbeMetricSample:
    return ProbeMetricSample(
        collector_node_id="edge-nbo-01",
        target_id=uuid4(),
        probe_type=ProbeType.ICMP_PING,
        status=ProbeStatus.UP,
        rtt_ms=rtt,
    )


def test_ring_buffer_fifo_enqueue_peek_and_ack(tmp_path: Path) -> None:
    buf = SQLiteRingBuffer(db_path=tmp_path / "buf.db", max_records=10)
    try:
        buf.enqueue([_make_sample(11.0), _make_sample(22.0), _make_sample(33.0)])
        assert buf.count() == 3

        batch = buf.peek_batch(limit=2)
        assert [s.rtt_ms for _, s in batch] == [11.0, 22.0]

        deleted = buf.ack_batch([row_id for row_id, _ in batch])
        assert deleted == 2
        assert buf.count() == 1
    finally:
        buf.close()


def test_ring_buffer_evicts_oldest_when_capacity_exceeded(tmp_path: Path) -> None:
    buf = SQLiteRingBuffer(db_path=tmp_path / "overflow_db", max_records=3)
    try:
        buf.enqueue([_make_sample(float(i)) for i in range(1, 6)])  # 1 2 3 4 5
        assert buf.count() == 3
        remaining = buf.peek_batch(limit=10)
        assert [s.rtt_ms for _, s in remaining] == [3.0, 4.0, 5.0]
    finally:
        buf.close()
