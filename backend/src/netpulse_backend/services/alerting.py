from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from netpulse_backend.db.models import AlertIncident, MonitoredDevice, ProbeMetricRecord

RTT_WARNING_THRESHOLD_MS = 150.0
LOSS_WARNING_THRESHOLD_PCT = 10.0


async def evaluate_samples_for_alerts(
    session: AsyncSession,
    records: list[ProbeMetricRecord],
) -> list[dict[str, Any]]:
    """Evaluate newly ingested samples,mutate AlertIncident state, and return ws events."""
    if not records:
        return []

    target_ids = {r.target_id for r in records}
    device_rows = await session.execute(
        select(MonitoredDevice).where(MonitoredDevice.id.in_(target_ids))
    )
    devices_by_id = {d.id: d for d in device_rows.scalars().all()}
    open_rows = await session.execute(
        select(AlertIncident).where(
            AlertIncident.target_id.in_(target_ids),
            AlertIncident.status.in_(["open", "acknowledged"]),
        )
    )
    active_incidents: dict[tuple[str, str], AlertIncident] = {
        (inc.target_id, inc.rule_code): inc for inc in open_rows.scalars().all()
    }

    events: list[dict[str, Any]] = []
    now = datetime.now(UTC)

    for rec in records:
        device = devices_by_id.get(rec.target_id)
        hostname = device.hostname if device else f"target-{rec.target_id[:8]}"
        rtt_threshold = (
            device.rtt_warning_ms
            if device is not None and device.rtt_warning_ms is not None
            else RTT_WARNING_THRESHOLD_MS
        )
        loss_threshold = (
            device.loss_warning_pct
            if device is not None and device.loss_warning_pct is not None
            else LOSS_WARNING_THRESHOLD_PCT
        )

        # Determine breached rules and healthy rules for this sample
        breaches: list[tuple[str, str, str, float | None]] = []
        if rec.status == "down":
            breaches.append(
                (
                    "TARGET_DOWN",
                    "critical",
                    f"{hostname} is unreachable via {rec.probe_type}",
                    rec.packet_loss_pct,
                )
            )
        else:
            if rec.packet_loss_pct >= loss_threshold:
                breaches.append(
                    (
                        "PACKET_LOSS",
                        "warning",
                        f"{hostname} experiencing {rec.packet_loss_pct:.1f}% packet loss",
                        rec.packet_loss_pct,
                    )
                )
            if rec.rtt_ms is not None and rec.rtt_ms >= rtt_threshold:
                breaches.append(
                    (
                        "HIGH_LATENCY",
                        "warning",
                        f"{hostname} high latency ({rec.rtt_ms:.1f}ms >= {rtt_threshold:.0F}ms)",
                        rec.rtt_ms,
                    )
                )

        breached_codes = {b[0] for b in breaches}

        # Open new incidents for newly breached rules
        for rule_code, severity, summary, trigger_val in breaches:
            key = (rec.target_id, rule_code)
            if key not in active_incidents:
                incident = AlertIncident(
                    target_id=rec.target_id,
                    hostname=hostname,
                    collector_node_id=rec.collector_node_id,
                    rule_code=rule_code,
                    severity=severity,
                    status="open",
                    summary=summary,
                    trigger_value=trigger_val,
                    opened_at_utc=now,
                )
                session.add(incident)
                active_incidents[key] = incident
                events.append(
                    {
                        "type": "ALERT_OPENED",
                        "alert_id": incident.id,
                        "target_id": incident.target_id,
                        "hostname": hostname,
                        "rule_code": rule_code,
                        "severity": severity,
                        "summary": summary,
                    }
                )

        # Auto-resolve any active incident whose rule is no longer breached on a healthy probe
        if rec.status == "up":
            for rule_code in ("TARGET_DOWN", "PACKET_LOSS", "HIGH_LATENCY"):
                if rule_code in breached_codes:
                    continue
                key = (rec.target_id, rule_code)
                existing = active_incidents.pop(key, None)
                if existing is not None:
                    existing.status = "resolved"
                    existing.resolved_at_utc = now
                    events.append(
                        {
                            "type": "ALERT_RESOLVED",
                            "alert_id": existing.id,
                            "target_id": existing.target_id,
                            "hostname": hostname,
                            "rule_code": rule_code,
                        }
                    )
    return events
