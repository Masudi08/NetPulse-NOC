import type{
    AlertIncident,
    CollectorNodeStatus,
    DashboardSummary,
    TargetMetricsSeries,
    TimeWindow,
} from "../types/noc";

const API_BASE=import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
const OPERATOR_KEY=import.meta.env.VITE_OPERATOR_API_KEY ?? "dev-operator-key";

async function requestjson<T>(path:string,init?:RequestInit):Promise<T>{
    const response=await fetch(`${API_BASE}${path}`,{
        ...init,
        headers:{
            "Content-Type":"application/json",
            ...(init?.headers ?? {}),
        },
    });

    if (!response.ok){
        const detail=await response.text();
        throw new Error(`API ${response.status}: ${detail || response.statusText}`);
    }
    return (await response.json()) as T;
}

export const nocApi={
    getDashboardSummary:():Promise<DashboardSummary>=>
        requestjson<DashboardSummary>("/api/v1/dashboard/summary"),

    getCollectors:():Promise<CollectorNodeStatus[]> =>
        requestjson<CollectorNodeStatus[]>("/api/v1/collectors"),

    getTargetMetrics:(
        targetId:string,
        window:TimeWindow="1h",
        probeType?:string,
    ): Promise<TargetMetricsSeries> => {
        const params=new URLSearchParams({window});
        if (probeType) params.set("probe_type",probeType);
        return requestjson<TargetMetricsSeries>(
            `/api/v1/targets/${targetId}/metrics?${params.toString()}`,
        );
    },

    getAlerts:(status?:string):Promise<AlertIncident[]> => {
        const query=status? `?status=${encodeURIComponent(status)}`: "";
        return requestjson<AlertIncident[]>(`/api/v1/alerts${query}`);
    },

    acknowledgeAlert: (alertId:string):Promise<AlertIncident> =>
        requestjson<AlertIncident>(`/api/v1/alerts/${alertId}/acknowledge`,{
            method:"POST",
            headers:{"X-API-Key":OPERATOR_KEY},
        }),

    createTarget:(payload:{
        hostname:string;
        ip_address:string;
        role:string;
        assigned_node_id:string;
        rtt_warning_ms?:number|null;
        loss_warning_pct?:number|null;
    }):Promise<unknown> =>
        requestjson("/api/v1/targets",{
            method:"POST",
            headers:{"X-API-Key": OPERATOR_KEY},
            body:JSON.stringify(payload),
        }),
};