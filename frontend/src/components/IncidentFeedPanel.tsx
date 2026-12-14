import { useCallback,useEffect,useState,useMemo } from "react";
import {
     AlertTriangle,
     Bell,
     Check,
     CheckCircle2,
     Clock,
     Cpu,
     ShieldAlert,
} from "lucide-react";
import { nocApi } from "../lib/api";
import type { AlertIncident } from "../types/noc";

type IncidentFilter="open"|"acknowledged"|"resolved"|"all";

interface IncidentFeedPanelProps{
    refreshKey:string|null;
    onOpenCountChange?:(count:number)=>void;
}

export function IncidentFeedPanel({
    refreshKey,
    onOpenCountChange,
}:IncidentFeedPanelProps){
    const [alerts,setAlerts]=useState<AlertIncident[]>([]);
    const [statusFilter,setStatusFilter]=useState<IncidentFilter>("open");
    const [loading,setLoading]=useState(true);
    const [acknowledgingId,setAcknowledgingId]=useState<string|null>(null);
    const [error,setError]=useState<string | null>(null);

    const fetchAlerts=useCallback(async () => {
        try{
            const data=await nocApi.getAlerts();
            setAlerts(data);
            setError(null);

            if (onOpenCountChange){
                const openCount=data.filter((a)=>a.status==="open").length;
                onOpenCountChange(openCount);
            }
        }catch(err){
            setError(
                err instanceof Error ? err.message : "Failed to load incident feed",
            );
        }finally{
            setLoading(false);
        }
    },[onOpenCountChange]);

    useEffect(()=>{
        void fetchAlerts();
    },[fetchAlerts]);

    //Automatically refresh alerts whenever a live websocket event arrives
    useEffect(()=>{
        if(refreshKey){
            void fetchAlerts();
        }
    },[refreshKey,fetchAlerts]);

    const handleAcknowledge=async (alertId:string)=>{
        setAcknowledgingId(alertId);
        setError(null);
        try{
            await nocApi.acknowledgeAlert(alertId);
            await fetchAlerts();
        }catch(err){
            setError(
                err instanceof Error ? err.message : "Failed to acknowledge incident",
            );
        }finally{
            setAcknowledgingId(null);
        }
    };

    const counts=useMemo(()=>{
        return{
            open:alerts.filter((a)=>a.status==="open").length,
            acknowledged:alerts.filter((a)=>a.status==="acknowledged").length,
            resolved:alerts.filter((a)=>a.status==="resolved").length,
            all:alerts.length
        };
    },[alerts]);

    const filteredAlerts=useMemo(()=>{
        if (statusFilter==="all") return alerts;
        return alerts.filter((a)=>a.status===statusFilter);
    },[alerts,statusFilter]);

    return(
        <section className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900/60">
            {/*Header and Filter Pills */}
            <div className="flex flex-col gap-4 border-b border-slate-800 p-5 lg:flex-row lg:items-center lg:justify-between">
                <div className="min-w-0">
                    <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-200">
                        <Bell className="h-4 w-4 text-cyan-400"/>
                        Active Incident &amp; Alert Feed
                    </h2>
                    <p className="mt-0.5 text-xs text-slate-400">
                        Real-time Threshold Breaches and Outage Incidents with Operator Acknowledgement
                    </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                    {(["open","acknowledged","resolved","all"] as const).map((tab)=>(
                        <button
                            key={tab}
                            type="button"
                            onClick={()=>setStatusFilter(tab)}
                            aria-pressed={statusFilter===tab}
                            className={`rounded-full border px-3 py-1 text-xs font-medium capitalize transition ${
                                statusFilter===tab
                                    ? "border-cyan-500/40 bg-cyan-500/20 text-cyan-300"
                                    : "border-slate-800 bg-slate-950 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                            }`}
                        >
                            {tab} ({counts[tab]})
                        </button>
                    ))}
                </div>
            </div>

            {/*Error Banner */}
            {error &&(
                <div className="mx-5 mt-4 flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
                    <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400"/>
                    <span>{error}</span>
                </div>
            )}

            {/*Incident List*/}
            <div className="p-5">
                {loading?(
                    <div className="flex min-h-32 items-center justify-center rounded-lg border border-slate-800 bg-slate-950/40 text-xs text-slate-400">
                        Loading incident feed...
                    </div>
                ):filteredAlerts.length===0?(
                    <div className="flex min-h-44 flex-col items-center justify-center rounded-lg border border-dashed border-slate-800 bg-slate-950/40 px-6 py-10 text-center">
                        <CheckCircle2 className="mb-3 h-8 w-8 text-emerald-400"/>
                        <p className="text-sm font-semibold text-slate-200">
                            {statusFilter==="open"
                                ? "No open incidents- all monitored links are healthy"
                                : `No ${statusFilter} incidents found`}
                        </p>
                        <p className="mt-1 max-w-xl text-xs text-slate-400">
                            Incidents open automatically when a target goes down or breaches RTT/loss thresholds.
                        </p>
                    </div>
                ):(
                    <div className="space-y-3">
                        {filteredAlerts.map((alert)=>{
                            const isCritical=alert.severity==="critical";
                            const isOpen=alert.status==="open";
                            const isAcked=alert.status==="acknowledged";

                            return (
                                <div
                                    key={alert.id}
                                    className={`flex flex-col gap-4 rounded-xl border p-4 transition md:flex-row md:items-start md:justify-between ${
                                        isCritical
                                            ? "border-rose-500/30 bg-rose-500/[0.05]"
                                            : "border-slate-800 bg-slate-950/50"
                                    }`}
                                >
                                    <div className="min-w-0 flex-1">
                                        <div className="flex flex-wrap items-center gap-2">
                                            {/*Severity Badge*/}
                                            <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium uppercase ${
                                                isCritical
                                                    ? "border-rose-500/30 bg-rose-500/15 text-rose-400"
                                                    : alert.severity==="warning"
                                                        ? "border-amber-500/30 bg-amber-500/15 text-amber-400"
                                                        : "border-slate-600/40 bg-slate-700/40 text-slate-300"
                                            }`}>
                                                <ShieldAlert className="h-3.5 w-3.5"/>
                                                {alert.severity}
                                            </span>

                                            {/*Rule Code Tag*/}
                                            <span className="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-xs font-medium text-slate-300">
                                                {alert.rule_code}
                                            </span>

                                            {/*Hostname*/}
                                            <span className="font-mono text-sm font-semibold text-white">
                                                {alert.hostname}
                                            </span>

                                            {/*Lifecycle Status Badge*/}
                                            <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${
                                                isOpen
                                                    ? "border-rose-500/30 bg-rose-500/15 text-rose-400"
                                                    : isAcked
                                                        ? "border-amber-500/30 bg-amber-500/15 text-amber-400"
                                                        : "border-emerald-500/30 bg-emerald-500/15 text-emerald-400"
                                            }`}>
                                                {alert.status}
                                            </span>
                                        </div>

                                        <p className="mt-3 text-sm leading-relaxed text-slate-300">{alert.summary}</p>
                                        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-slate-400">
                                            <span className="inline-flex items-center gap-1.5">
                                                <Cpu className="h-3.5 w-3.5 text-slate-500"/>
                                                {alert.collector_node_id}
                                            </span>

                                            {alert.trigger_value!== null &&(
                                                <span className="rounded-md bg-slate-900 px-2 py-1 font-mono text-slate-300">
                                                    Trigger:{alert.trigger_value.toFixed(1)}
                                                </span>
                                            )}

                                            <span className="inline-flex items-center gap-1.5">
                                                <Clock className="h-3.5 w-3.5 text-slate-500"/>
                                                Opened:{new Date(alert.opened_at_utc).toLocaleString()}
                                            </span>

                                            {alert.acknowledged_at_utc &&(
                                                <span className="text-amber-400/80">
                                                    Acked:{" "}
                                                    {new Date(alert.acknowledged_at_utc).toLocaleTimeString()}
                                                </span>
                                            )}

                                            {alert.resolved_at_utc &&(
                                                <span className="text-emerald-400/80">
                                                    Resolved:{" "}
                                                    {new Date(alert.resolved_at_utc).toLocaleTimeString()}
                                                </span>
                                            )}
                                        </div>
                                    </div>

                                    {/*Operator Action Button*/}
                                    <div className="shrink-0 md:ml-4">
                                        {isOpen?(
                                            <button
                                                type="button"
                                                disabled={acknowledgingId===alert.id}
                                                onClick={()=>void handleAcknowledge(alert.id)}
                                                className="inline-flex min-w-32 items-center justify-center gap-1.5 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-2 text-xs font-semibold text-cyan-300 transition hover:border-cyan-400/50 hover:bg-cyan-500/20 disabled:cursor-not-allowed disabled:opacity-50"
                                            >
                                                <Check className="h-3.5 w-3.5"/>
                                                {acknowledgingId===alert.id
                                                    ? "Acknowledging..."
                                                    : "Acknowledge"}
                                            </button>
                                        ):(
                                            <span className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium ${
                                                isAcked
                                                    ? "border-amber-500/30 bg-amber-500/10 text-amber-400"
                                                    : "border-emerald-500/30 bg-emerald-500/10 text-emerald-400"
                                            }`}>
                                                <CheckCircle2 className="h-3.5 w-3.5"/>
                                                {isAcked? "Acknowledged" : "Auto-Resolved"}
                                            </span>
                                        )}
                                    </div>
                                </div>
                            );
                        })}
                    </div>
                )}
            </div>
        </section>
    );
}