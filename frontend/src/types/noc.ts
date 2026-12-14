export type TimeWindow="15m" | "1h" | "6h" | "24h";

export type DeviceStatus="up" | "degraded" | "down" | "unknown";

export interface DeviceHealthSnapshot{
    target_id:string;
    hostname:string;
    ip_address:string;
    role:string;
    assigned_node_id:string;
    enabled:boolean;
    latest_status:DeviceStatus;
    latest_rtt_ms:number|null;
    latest_packet_loss_pct:number|null;
    last_checked_utc:string|null;
}

export interface DashboardSummary{
    total_targets:number;
    enabled_targets:number;
    targets_up:number;
    targets_degraded:number;
    targets_down:number;
    targets_unknown:number;
    collectors_online:number;
    collectors_stale:number;
    samples_last_24:number;
    devices:DeviceHealthSnapshot[];
}

export interface CollectorNodeStatus{
    node_id:string;
    status:"online"|"stale";
    last_seen_utc:string;
    seconds_since_last_seen:number;
    total_samples_ingested:number;
}

export interface MetricPoint{
    timestamp_utc:string;
    probe_type:string;
    status:string;
    rtt_ms:number|null;
    jitter_ms:number|null;
    packet_loss_pct:number;
    interface_index:number|null;
    rx_bps:number|null;
    tx_bps:number|null;
    error_detail:string|null;
}

export interface MetricRollupStats{
    sample_count:number;
    uptime_pct:number;
    avg_rtt_ms:number|null;
    p95_rtt_ms:number|null;
    max_rtt_ms:number|null;
    avg_loss_pct:number;
}

export interface TargetMetricsSeries{
    target_id:string;
    hostname:string;
    ip_address:string;
    window:TimeWindow;
    probe_type:string|null;
    stats:MetricRollupStats;
    points:MetricPoint[];
}

export interface AlertIncident{
    id:string;
    target_id:string;
    hostname:string;
    collector_node_id:string;
    rule_code:string;
    severity:"critical"|"warning"|string;
    status:"open"|"acknowledged"|"resolved"|string;
    summary:string;
    trigger_value:number|null;
    opened_at_utc:string;
    acknowledged_at_utc:string|null;
    resolved_at_utc:string|null;
}

export interface LiveStreamMessage{
    event:"TELEMETRY_BATCH"|"ALERT_OPENED"|"ALERT_RESOLVED"|string;
    data:Record<string,unknown>;
}