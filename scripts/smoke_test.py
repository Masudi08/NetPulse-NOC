#!/usr/bin/env python3
'''End-to-end smoke test verifying healthz, target inventory, telemetry ingest, and summary'''

import gzip
import json
import os
import sys
from datetime import UTC, datetime
from uuid import uuid4 
import httpx

BASE_URL=os.getenv("NETPULSE_API_URL","http://localhost:8000")
API_TOKEN=os.getenv("NETPULSE_COLLECTOR_TOKEN","dev-collector-token")
OPERATOR_KEY=os.getenv("NETPULSE_OPERATOR_KEY","dev_operator_key")
NODE_ID="smoke-edge-01"

def main()->int:
    with httpx.Client(base_url=BASE_URL,timeout=10.0) as client:
        #1. Health check
        health=client.get("/healthz")
        health.raise_for_status()
        print("[1/4] /healthz OK:",health.json())

        #2.Register smoke-test target (if it's already created then its idempotent)
        hostname=f"smoke-rtr-{uuid4().hex[:6]}"
        t_res=client.post(
            "/api/v1/targets",
            headers={"X-API-Key":OPERATOR_KEY},
            json={
                "hostname":hostname,
                "ip_address":"10.264.0.1",
                "role":"core_router",
                "assigned_node_id":NODE_ID,
            },
        )
        t_res.raise_for_status()
        target_id=t_res.json()["id"]
        print(f"[2/4] Created target {hostname} ({target_id})")

        #3. Ship compressed telemetry batch
        envelope={
            "collector_node_id":NODE_ID,
            "sent_at_utc":datetime.now(UTC).isoformat(),
            "sample_count":1,
            "samples":[
                {
                    "sample_id":str(uuid4()),
                    "collector_node_id":NODE_ID,
                    "target_id":target_id,
                    "probe_type":"icmp_ping",
                    "status":"up",
                    "timestamp_utc":datetime.now(UTC).isoformat(),
                    "rtt_ms":14.2,
                    "packet_loss_pct":0.0,
                }
            ],
        }
        gz_payload=gzip.compress(json.dumps(envelope).encode("utf-8"))
        ing=client.post(
            "/api/v1/telemetry/ingest",
            content=gz_payload,
            headers={
                "Authorization":f"Bearer {API_TOKEN}",
                "X-Node-ID":NODE_ID,
                "Content-Encoding":"gzip",
                "Content-Type":"application/json",
            },
        )
        ing.raise_for_status()
        print("[3/4] Ingested telemetry batch:",ing.json())

        #4. Query dashboard summary
        summary=client.get("/api/v1/dashboard/summary")
        summary.raise_for_status()
        data=summary.json()
        print(
            f"[4/4] Dashboard summary OK: total_targets={data['total_targets']},"
            f"samples_last_24h={data['samples_last24h']}"
        )
    return 0

if __name__=="__main__":
    sys.exit(main())