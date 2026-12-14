# NetPulse NOC

NetPulse NOC is a network operations monitoring prototype. Edge collectors probe targets and ship telemetry to a FastAPI control plane. A React dashboard displays fleet health, collector status, target metrics, and supports basic target registration.

The project is at a working development stage: backend and collector test suites are present, and the frontend builds as a Vite application. It is not yet a production-hardened monitoring platform.

## Architecture

```text
Network targets
     | ICMP / TCP / SNMP probes
     v
Edge collector -- gzip HTTP + bearer token --> FastAPI backend
                                                   |
                                     SQLite (local) / PostgreSQL + TimescaleDB
                                                   |
                              REST API + WebSocket events
                                                   v
                                         React NOC dashboard
```

The collector batches probe samples into a local SQLite ring buffer and drains them asynchronously to the backend. Failed deliveries remain buffered and use exponential backoff with jitter. The backend deduplicates replayed samples, computes health and metric summaries, and emits telemetry and alert events. The dashboard refreshes fleet data on live events and on a 15-second polling interval.

## Repository layout

```text
netpulse-noc/
├── backend/
│   ├── src/netpulse_backend/
│   │   ├── api/          # Target, ingestion, and metrics endpoints
│   │   ├── core/         # Backend environment settings
│   │   ├── db/           # SQLAlchemy models and database setup
│   │   └── schemas/      # Pydantic API request/response models
│   ├── tests/            # FastAPI integration tests
│   ├── Dockerfile
│   └── pyproject.toml
├── collector/
│   ├── src/netpulse_collector/
│   │   ├── core/         # Settings, domain models, logging, exceptions
│   │   ├── probes/       # ICMP, TCP, SNMP, scheduler, and metrics logic
│   │   ├── storage/      # SQLite WAL ring buffer
│   │   └── transport/    # HTTP shipper, drain worker, target sync
│   ├── tests/
│   ├── Dockerfile
│   └── pyproject.toml
├── docs/
│   └── architecture.md
├── frontend/
│   ├── src/components/   # Fleet matrix, target registration, metric drill-down
│   ├── src/hooks/        # Live WebSocket connection
│   ├── src/lib/          # API client
│   ├── package.json
│   └── vite.config.ts
└── docker-compose.yml
```

## Implemented features

### Central API

- `GET /healthz` for service and environment status.
- CRUD operations for monitored targets.
- `X-API-Key` authentication for target creation, updates, deletion, and alert acknowledgement.
- Collector-authenticated, versioned target manifests with `ETag`/`304` support.
- Gzip telemetry ingestion with bearer authentication and `X-Node-ID` validation.
- Sample-ID deduplication for replayed or retried batches.
- Collector heartbeat and `online`/`stale` status derived from last ingestion time.
- Historical metric queries with 15-minute, 1-hour, 6-hour, and 24-hour windows.
- Uptime, average RTT, P95 RTT, maximum RTT, and average packet-loss rollups.
- Fleet dashboard summary with target health snapshots and 24-hour sample counts.
- Alert incidents for unreachable targets, high latency, and packet loss, with configurable per-target thresholds (default: 150 ms RTT and 10% packet loss) and automatic resolution after recovery.
- Alert listing and acknowledgement endpoints, optional alert-transition webhooks, and live telemetry/alert events at `/api/v1/ws/live`.

FastAPI's interactive documentation is available at `/docs` and `/redoc` while the API is running. The OpenAPI schema is available at `/openapi.json`.

### Web dashboard

- Fleet KPIs for target counts, health, collector availability, and recent sample volume.
- Collector heartbeat list and searchable/filterable target health matrix.
- Target registration with role, collector assignment, and optional per-target RTT and packet-loss thresholds.
- Target drill-down with availability and latency summaries, RTT/jitter and packet-loss charts, probe filtering, and 15-minute through 24-hour windows.
- WebSocket connection status and dashboard refresh on telemetry events, with periodic polling as a fallback.
- Live incident feed with open-alert counts and in-dashboard acknowledgement.

### Edge collector

- ICMP echo polling with a raw-socket implementation and OS ping fallback.
- TCP connection-latency polling across target-configured ports.
- SNMP interface polling implementation with Counter32 wraparound and throughput calculations.
- Local deterministic mock SNMP client for development and tests.
- Bounded concurrent probe scheduling.
- Configurable polling, timeout, concurrency, batch, and buffer limits.
- Structured console or JSON logs.
- Graceful shutdown on `SIGINT` and `SIGTERM`.
- Disk-backed SQLite WAL buffering.
- Gzip-compressed HTTP delivery.
- Retryable versus permanent transport-error handling.
- ETag-based target-manifest synchronization with local cache fallback.

The target manifest endpoint and sync worker are implemented, but the worker is not connected to the collector daemon. The running daemon currently probes its built-in sample targets.

### Database

Backend startup creates SQLAlchemy tables automatically. SQLite is the default local database; PostgreSQL/TimescaleDB is the deployment target. On PostgreSQL, startup also enables the TimescaleDB extension and attempts to create `probe_metrics` as a hypertable.

The core tables are:

- `monitored_devices`: target inventory and collector assignment.
- `collector_nodes`: collector heartbeats and ingestion totals.
- `probe_metrics`: telemetry samples and optional latency, loss, interface, and throughput values.
- `alert_incidents`: alert state, severity, trigger value, and lifecycle timestamps.

## Requirements

- Python 3.12 for the backend.
- Python 3.11 or newer for the collector.
- Node.js and npm for the frontend.
- PostgreSQL with TimescaleDB for the deployment database.
- Docker and Docker Compose for the containerized stack.
- Raw ICMP may require elevated privileges or an OS ping fallback.

## Local setup

Create separate virtual environments because the backend and collector have separate dependencies.

### Backend

On Linux or macOS:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

On Windows PowerShell:

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Start the API with SQLite:

```bash
NETPULSE_API_DATABASE_URL="sqlite+aiosqlite:///./netpulse.db" \
NETPULSE_API_COLLECTOR_API_TOKEN="dev-collector-token" \
uvicorn netpulse_backend.main:app --reload --host 127.0.0.1 --port 8000
```

Windows PowerShell:

```powershell
$env:NETPULSE_API_DATABASE_URL="sqlite+aiosqlite:///./netpulse.db"
$env:NETPULSE_API_COLLECTOR_API_TOKEN="dev-collector-token"
uvicorn netpulse_backend.main:app --reload --host 127.0.0.1 --port 8000
```

The default backend database URL is local SQLite:

```text
sqlite+aiosqlite:///./netpulse_dev.db
```

Backend settings use the `NETPULSE_API_` environment prefix:

| Setting | Default | Purpose |
| --- | --- | --- |
| `NETPULSE_API_DATABASE_URL` | SQLite URL above | SQLAlchemy async database URL |
| `NETPULSE_API_COLLECTOR_API_TOKEN` | `dev-collector-token` | Bearer token for collectors |
| `NETPULSE_API_OPERATOR_API_KEY` | `dev-operator-key` | `X-API-Key` required for target mutations and alert acknowledgement |
| `NETPULSE_API_ENVIRONMENT` | `development` | Environment name reported by health endpoint |
| `NETPULSE_API_LOG_LEVEL` | `INFO` | Backend log level |
| `NETPULSE_API_ALERT_WEBHOOK_URL` | unset | Optional destination for alert lifecycle webhook notifications |

### Collector

On Linux or macOS:

```bash
cd collector
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m netpulse_collector.main
```

On Windows PowerShell:

```powershell
cd collector
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m netpulse_collector.main
```

The collector currently starts with built-in sample targets (`127.0.0.1` and `8.8.8.8`). Registering a target in the dashboard does not yet update the daemon's active target list; connect the target-sync worker or adjust the collector inventory when testing additional targets.

Collector settings use the `NETPULSE_` environment prefix. Important variables include:

| Setting | Default | Purpose |
| --- | --- | --- |
| `NETPULSE_NODE_ID` | `edge-nbo-01` | Unique collector identifier |
| `NETPULSE_INGEST_URL` | `http://127.0.0.1:8000/api/v1/telemetry/ingest` | Backend ingestion endpoint |
| `NETPULSE_INGEST_API_TOKEN` | `dev-collector-token` | Shared bearer token |
| `NETPULSE_POLL_INTERVAL_SECONDS` | `5.0` | Delay between probe cycles |
| `NETPULSE_PROBE_TIMEOUT_SECONDS` | `2.0` | Probe timeout; must be lower than the poll interval |
| `NETPULSE_MAX_CONCURRENT_PROBES` | `100` | Maximum concurrent probe executions |
| `NETPULSE_TARGET_SYNC_INTERVAL_SECONDS` | `30.0` | Target-manifest polling interval for a sync worker |
| `NETPULSE_SHIP_BATCH_SIZE` | `100` | Maximum samples delivered per batch |
| `NETPULSE_DRAIN_INTERVAL_SECONDS` | `2.0` | Idle buffer-drain interval |
| `NETPULSE_LOCAL_BUFFER_DIR` | `./data/buffer` | SQLite ring-buffer directory |
| `NETPULSE_BUFFER_MAX_RECORDS` | `50_000` | Maximum buffered payload records |
| `NETPULSE_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL` |
| `NETPULSE_LOG_FORMAT` | `console` | `console` or `json` |

### Frontend

Run the API first, then start the dashboard in another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (default `http://localhost:5173`). The client defaults to the local API at `http://localhost:8000` and WebSocket at `ws://localhost:8000`. Configure alternate endpoints or the operator key with:

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Backend HTTP API base URL |
| `VITE_WS_BASE_URL` | `ws://localhost:8000` | Backend WebSocket base URL |
| `VITE_OPERATOR_API_KEY` | `dev-operator-key` | Key sent for target creation and alert acknowledgement |

These frontend variables are bundled into browser code. Use development-only credentials here; do not put production secrets in a client-side app.

## Docker

The repository includes Dockerfiles and a Compose manifest for TimescaleDB, the backend, an edge collector, and the React dashboard:

```bash
docker compose up --build
```

Compose defines TimescaleDB, the backend API, one edge collector, and the dashboard. The backend image has a `/healthz` health check, and the collector buffer is persisted in a named volume. Open the dashboard at `http://localhost:3000`; Vite development mode remains available at `http://localhost:5173`. Compose uses local development credentials and a shared collector token. Exposed host ports are:

| Service | Port |
| --- | --- |
| Backend API | `8000` |
| React dashboard | `3000` |
| TimescaleDB/PostgreSQL | `5433` |

These Compose credentials and tokens are for local development only; configure
strong values for `NETPULSE_API_OPERATOR_API_KEY`,
`NETPULSE_API_COLLECTOR_API_TOKEN`, and database credentials before deployment.

Stop the stack and remove its containers with:

```bash
docker compose down
```

Use `docker compose down -v` only when you intentionally want to delete the TimescaleDB and collector-buffer volumes.

## End-to-end smoke test

With the API running, register and ingest a synthetic sample, then print the dashboard summary:

```bash
python scripts/smoke_test.py
```

The script accepts environment overrides:

| Variable | Default | Purpose |
| --- | --- | --- |
| `NETPULSE_API_URL` | `http://localhost:8000` | API base URL |
| `NETPULSE_COLLECTOR_TOKEN` | `dev-collector-token` | Collector bearer token |
| `NETPULSE_OPERATOR_KEY` | `dev-operator-key` | Operator `X-API-Key` value |

For the default local or Compose backend, set `NETPULSE_OPERATOR_KEY=dev-operator-key`.
The smoke-test script creates a uniquely named target, so repeated runs do not require cleanup.

## API examples

Register a target:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/targets \
  -H "X-API-Key: dev-operator-key" \
  -H "Content-Type: application/json" \
  -d '{
    "hostname": "nbo-core-gw-01",
    "ip_address": "10.10.1.1",
    "role": "core_router",
    "assigned_node_id": "edge-nbo-01",
    "tcp_ports": [22, 179],
    "snmp_community": "noc_ro",
    "rtt_warning_ms": 25,
    "loss_warning_pct": 2
  }'
```

List active and historical alerts:

```bash
curl "http://127.0.0.1:8000/api/v1/alerts?status=open"
```

Acknowledge an alert (operator API key required):

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/alerts/<alert-id>/acknowledge" \
  -H "X-API-Key: dev-operator-key"
```

Fetch a collector manifest:

```bash
curl http://127.0.0.1:8000/api/v1/collectors/edge-nbo-01/targets \
  -H "Authorization: Bearer dev-collector-token"
```

Query a target's metrics:

```bash
curl "http://127.0.0.1:8000/api/v1/targets/<target-id>/metrics?window=1h&probe_type=icmp_ping"
```

Retrieve the fleet summary:

```bash
curl http://127.0.0.1:8000/api/v1/dashboard/summary
```

## Testing and quality checks

Backend:

```bash
cd backend
python -m pytest -q
python -m mypy src tests
python -m ruff check src tests
```

Collector:

```bash
cd collector
python -m pytest -q
python -m mypy src tests
python -m ruff check src tests
```

Frontend:

```bash
cd frontend
npm run build
npm run lint
```

## Current limitations

- Read-only inventory, metrics, collector, and alert endpoints are unauthenticated.
- Collector ingestion and target-manifest access use a shared bearer token rather than per-node credentials.
- The collector daemon uses built-in sample targets; runtime target sync is available as a separate worker module but is not active in the daemon lifecycle.
- Target registration from the dashboard does not currently configure TCP ports or SNMP community values.
- Validate the SNMP probe against the target devices and SNMP implementation intended for deployment.
- Raw IPv6 ICMP is not currently supported; the ICMP probe falls back to subprocess ping behavior.
- Docker Compose uses development credentials and a shared collector token that must be replaced before deployment.
- Root-cause correlation and historical retention policies are not implemented.
