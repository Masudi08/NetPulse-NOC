# Implements RFC3550-style interarrival jitter and status classification.

from netpulse_collector.core.models import ProbeStatus


def compute_rtt_status(
    rtt_samples_ms: list[float],
    total_sent: int,
    degraded_rtt_ms: float = 150.0,
    degraded_loss_pct: float = 10.0,
) -> tuple[ProbeStatus, float | None, float | None, float]:
    """Calculate status, average RTT,jitter, and packet loss from probe samples."""
    if total_sent <= 0:
        raise ValueError("total_sent must be greater than zero")
    received = len(rtt_samples_ms)
    packet_loss_pct = round(((total_sent - received) / total_sent) * 100.0, 2)

    if received == 0:
        return ProbeStatus.TIMEOUT, None, None, 100.0

    avg_rtt = round(sum(rtt_samples_ms) / received, 3)

    if received >= 2:
        diffs = [abs(rtt_samples_ms[i] - rtt_samples_ms[i - 1]) for i in range(1, received)]
        jitter: float | None = round(sum(diffs) / len(diffs), 3)
    else:
        jitter = 0.0

    if packet_loss_pct >= degraded_loss_pct or avg_rtt >= degraded_rtt_ms:
        status = ProbeStatus.DEGRADED
    else:
        status = ProbeStatus.UP

    return status, avg_rtt, jitter, packet_loss_pct
