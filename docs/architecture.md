#Netpulse NOC -System Architecture and Technical Specification

## 1.End-to-End Telemetry Pipeline
```text
[Network Targets]----(ICMP/TCP/SNMP)----->[Edge Collector Daemon]
                                                    |
                                                (Binary Wire Protocol/TCP)
                                                    |
[React NOC UI]<------(WebSocket/REST)----[FastAPI & Ingestion Server]----->[PostgreSQL]



Day one foundation components(netpulse_collector)
.Configuration layer(core/config.py): Uses pydantic-settings with the NETPULSE_ environment prefix. Enforces cross-field invariants at startup(eg probe_timeout_seconds< poll_interval_seconds)
.Structured Observability(core/logging.py):  Configured via structlog to emit colorized console log in development and machine-parseable UTC ISO-8601 JSON logs in production.
.Domain Models(core/models.py):
    .MonitoredTarget: Represents routers, switches ,access points , and client ONTs with IPv4/IPv6 validation and parent_id references for upstream outage correlation.
    .ProbeMetricSample: Immutable telemetry record capturing RTT, jitter,packet loss percentage, and interface RX/TX byte counters.
.Daemon lifecycle(main.py):Runs on python asyncio with an asyncio .Event shutdown coordinator bound to OS SIGINT and SIGTERM signals.


# ENVIRONMENT AND TOOLING NOTES (WSL/KALI LINUX)
.Virtual environment isolated under collector/.venv (excluded via root .gitignore)
.Static type safety enforced with mypy --strict across src/ and tests/
.Code formatting and import sorting enforced via ruff

