import { useCallback,useEffect,useMemo,useState } from "react";
import{
    Activity,
    AlertTriangle,
    Clock,
    Gauge,
    X,
} from "lucide-react";
import{
    Area,
    AreaChart,
    CartesianGrid,
    Legend,
    Line,
    LineChart,
    ResponsiveContainer,
    Tooltip,
    XAxis,
    YAxis,
} from "recharts";
import { nocApi } from "../lib/api";
import type{
    DeviceHealthSnapshot,
    TargetMetricsSeries,
    TimeWindow,
} from "../types/noc";

const TIME_WINDOWS:{ value:TimeWindow;label:string}[]=[
    {value:"15m",label:"15 Mins"},
    {value:"1h", label:"1 Hour"},
    {value:"6h", label:"6 Hours"},
    {value:"24h",label:"24 Hours"},
];

const PROBE_TYPES=[
    { value: "all",label:"All Probes"},
    {value:"icmp_ping",label:"ICMP Ping"},
    {value:"tcp_port",label:"TCP Port"},
    {value:"snmp_poll",label:"SNMP Poll"},
]as const;

interface TargetMetricsPanelProps{
    device: DeviceHealthSnapshot;
    refreshKey:string|null;
    onClose:()=>void;
}

export function TargetMetricsPanel({
    device,
    refreshKey,
    onClose,
}: TargetMetricsPanelProps){
    const [windowRange,setWindowRange]=useState<TimeWindow>("1h");
    const [probeFilter,setProbeFilter]=useState<string>("all");
    const [series,setSeries]=useState<TargetMetricsSeries | null>(null);
    const [loading,setLoading]=useState(true);
    const [error,setError]=useState<string | null>(null);

    const fetchMetrics=useCallback(async ()=> {
        try{
            const probeArg=probeFilter==="all" ? undefined:probeFilter;
            const data=await nocApi.getTargetMetrics(
                device.target_id,
                windowRange,
                probeArg,
            );
            setSeries(data);
            setError(null);
        }catch (err) {
            setError(
                err instanceof Error ? err.message : "Failed to load target telemetry",
            );
        }finally{
            setLoading(false);
        }
    },[device.target_id,windowRange,probeFilter]);

    useEffect(()=>{
        setLoading(true);
        void fetchMetrics();
    },[fetchMetrics]);

    useEffect(()=>{
        if(refreshKey){
            void fetchMetrics();
        }
    },[refreshKey,fetchMetrics]);

    const chartData=useMemo(()=>{
        if(!series) return [];

        return series.points.map((pt)=>{
            const dt=new Date(pt.timestamp_utc);
            const timeLabel=dt.toLocaleTimeString([],{
                hour:"2-digit",
                minute:"2-digit",
                second:"2-digit",
            });

            return{
                timeLabel,
                probeType:pt.probe_type,
                status:pt.status,
                rttMs:pt.rtt_ms!==null?Number(pt.rtt_ms.toFixed(2)):null,
                jitterMs:pt.jitter_ms!==null?Number(pt.jitter_ms.toFixed(2)):null,
                lossPct:Number(pt.packet_loss_pct.toFixed(2)),
            };
        });
    },[series]);

    const stats=series?.stats;

    return(
        <section className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
            {/*Drill-Down Header & Controls */}
            <div className="p-5 border-b border-slate-800 flex flex-col xl:flex-row xl:items-center xl:justify-between gap-4">
                <div className="flex items-start gap-3">
                    <div className="shrink-0 p-2 rounded-lg bg-cyan-500/10 border border-cyan-500/30 text-cyan-400">
                        <Activity className="w-5 h-5"/>
                    </div>
                    <div className="min-w-0">
                        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                            <h2 className="text-base font-semibold text-white">
                                {device.hostname}
                            </h2>
                            <span className="font-mono text-xs text-slate-400">
                                {device.ip_address}
                            </span>
                        </div>
                        <p className="mt-1 text-xs text-slate-400">
                            Time-Series Telemetry &amp; SLA Rollup Diagnostics &middot; Collector{" "}
                            <span className="font-mono text-cyan-300">
                                {device.assigned_node_id}
                            </span>
                        </p>
                    </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                    {/*Probe Type Selector */}
                    <select
                        value={probeFilter}
                        onChange={(e)=>setProbeFilter(e.target.value)}
                        aria-label="Filter by probe type"
                        className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
                    >
                        {PROBE_TYPES.map((p)=>(
                            <option key={p.value} value={p.value}>
                                {p.label}
                            </option>
                        ))}
                    </select>

                    {/*Time-Window Tabs */}
                    <div className="flex rounded-lg border border-slate-800 bg-slate-950 p-1">
                        {TIME_WINDOWS.map((tw)=>(
                            <button
                                key={tw.value}
                                type="button"
                                onClick={()=>setWindowRange(tw.value)}
                                aria-pressed={windowRange===tw.value}
                                className={`rounded-md px-2.5 py-1.5 text-xs font-medium transition ${
                                    windowRange===tw.value
                                        ? "bg-cyan-500/20 text-cyan-300"
                                        : "text-slate-400 hover:text-slate-200"
                                }`}
                            >
                                {tw.label}
                            </button>
                        ))}
                    </div>

                    <button
                        type="button"
                        onClick={onClose}
                        aria-label="Close Telemetry Panel"
                        className="rounded-lg border border-slate-700 bg-slate-800 p-2 text-slate-400 transition hover:bg-slate-700 hover:text-white"
                    >
                        <X className="w-4 h-4"/>
                    </button>
                </div>
            </div>

            <div className="p-5 space-y-5">
                {error && (
                    <div className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
                        <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400"/>
                        <span>{error}</span>
                    </div>
                )}

                {/*SLA Rollup Summary Cards */}
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
                    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                        <div className="flex items-center justify-between gap-2 text-xs font-medium uppercase tracking-wide text-slate-400">
                            <span>Window Availability</span>
                            <Activity className="h-4 w-4 text-emerald-400"/>
                        </div>
                        <div className="mt-3 text-2xl font-bold text-white">
                            {loading || !stats?"-":`${stats.uptime_pct.toFixed(2)}%`}
                        </div>
                        <div className="mt-1 text-xs text-slate-500">
                            {stats? `${stats.sample_count} samples in ${windowRange}`: "Loading..."}
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                        <div className="flex items-center justify-between gap-2 text-xs font-medium uppercase tracking-wide text-slate-400">
                            <span>Average Latency (RTT)</span>
                            <Gauge className="h-4 w-4 text-cyan-400"/>
                        </div>
                        <div className="mt-3 text-2xl font-bold text-white">
                            {loading||!stats||stats.avg_rtt_ms===null
                            ? "-"
                            : `${stats.avg_rtt_ms.toFixed(1)}ms `}
                        </div>
                        <div className="mt-1 text-xs text-slate-500">
                            Mean round-trip response
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                        <div className="flex items-center justify-between gap-2 text-xs font-medium uppercase tracking-wide text-slate-400">
                            <span>P95 / Max Latency</span>
                            <Clock className="h-4 w-4 text-indigo-400"/>
                        </div>
                        <div className="mt-3 text-2xl font-bold text-white">
                            {loading || !stats || stats.p95_rtt_ms===null
                                ? "-"
                                : `${stats.p95_rtt_ms.toFixed(1)} ms `}
                        </div>
                        <div className="mt-1 text-xs text-slate-500">
                            Peak:{" "}
                            {stats && stats.max_rtt_ms !== null
                                ? `${stats.max_rtt_ms.toFixed(1)} ms`
                                : "-"}
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
                        <div className="flex items-center justify-between gap-2 text-xs font-medium uppercase tracking-wide text-slate-400">
                            <span>Mean Packet Loss</span>
                            <AlertTriangle className="h-4 w-4 text-amber-400"/>
                        </div>
                        <div className="mt-3 text-2xl font-bold text-white">
                            {loading || !stats ? "-" : `${stats.avg_loss_pct.toFixed(2)}%`}
                        </div>
                        <div className="mt-1 text-xs text-slate-500">
                            Across {windowRange} window
                        </div>
                    </div>
                </div>

                {/*CHARTS SECTION */}
                {loading ? (
                    <div className="rounded-xl border border-slate-800 bg-slate-950/50 px-4 py-12 text-center text-sm text-slate-400">
                        Loading telemetry time-series for {device.hostname}...
                    </div>
                ):chartData.length===0?(
                    <div className="rounded-xl border border-slate-800 bg-slate-950/50 px-4 py-12 text-center">
                        <p className="text-sm font-medium text-slate-200">
                            No telemetry samples recorded in the last {windowRange}
                        </p>
                        <p className="mx-auto mt-2 max-w-2xl text-xs leading-relaxed text-slate-400">
                            Try expanding the time window to 6 hours or 24 hours, or ensure the edge Collector is 
                            actively probing {device.ip_address}.
                        </p>
                    </div>
                ):(
                    <div className="grid grid-cols-1 gap-4 2xl:grid-cols-2">
                        {/*Chart 1:Round-Trip Latency and Jitter*/}
                        <div className="min-w-0 rounded-xl border border-slate-800 bg-slate-950/50 p-4">
                            <div className="mb-3">
                                <h3 className="text-sm font-semibold text-slate-200">
                                    Round-Trip Latency (RTT) &amp; Jitter (ms)
                                </h3>
                                <p className="mt-1 text-xs text-slate-500">
                                    Lower values indicate healthier path responsiveness
                                </p>
                            </div>

                            <div className="h-72 min-w-0">
                                <ResponsiveContainer width="100%" height="100%">
                                    <LineChart data={chartData} margin={{top:8,right:12,bottom:4,left:0}}>
                                        <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" vertical={false}/>
                                        <XAxis
                                            dataKey="timeLabel"
                                            tick={{fill:"#94a3b8",fontSize:10}}
                                            tickLine={false}
                                            axisLine={{stroke:"#334155"}}
                                            minTickGap={24}
                                        />
                                        <YAxis
                                            tick={{fill:"#94a3b8",fontSize:10}}
                                            tickLine={false}
                                            axisLine={false}
                                            width={48}
                                            tickFormatter={(value:number)=>`${value} ms`}
                                        />
                                        <Tooltip
                                            formatter={(value)=>[
                                                `${Number(value ?? 0).toFixed(2)} ms`,
                                                "",
                                            ]}
                                            contentStyle={{backgroundColor:"#0f172a",border:"1px solid #334155",borderRadius:"8px",fontSize:"12px"}}
                                            labelStyle={{color:"#cbd5e1"}}
                                        />
                                        <Legend wrapperStyle={{fontSize:"12px",color:"#cbd5e1"}}/>
                                        <Line
                                            type="monotone"
                                            dataKey="rttMs"
                                            name="RTT"
                                            stroke="#22d3ee"
                                            strokeWidth={2}
                                            dot={false}
                                            activeDot={{r:4,strokeWidth:0}}
                                            connectNulls={false}
                                        />
                                        <Line
                                            type="monotone"
                                            dataKey="jitterMs"
                                            name="Jitter"
                                            stroke="#a78bfa"
                                            strokeWidth={2}
                                            dot={false}
                                            activeDot={{r:4,strokeWidth:0}}
                                            connectNulls={false}
                                        />
                                    </LineChart>
                                </ResponsiveContainer>
                            </div>
                        </div>

                        {/* Chart 2: Packet Loss percentage*/}
                        <div className="min-w-0 rounded-xl border border-slate-800 bg-slate-950/50 p-4">
                            <div className="mb-3">
                                <h3 className="text-sm font-semibold text-slate-200">
                                    Packet Loss (%) Over Time
                                </h3>
                                <p className="mt-1 text-xs text-slate-500">
                                    Spikes above 0% indicate congestion or link drops
                                </p>
                            </div>

                            <div className="h-72 min-w-0">
                                <ResponsiveContainer width="100%" height="100%">
                                    <AreaChart
                                        data={chartData}
                                    >
                                        <defs>
                                            <linearGradient id="packetLossGradient" x1="0" y1="0" x2="0" y2="1">
                                                <stop offset="0%" stopColor="#f59e0b" stopOpacity={0.35}/>
                                                <stop offset="95%" stopColor="#f59e0b" stopOpacity={0.02}/>
                                            </linearGradient>
                                        </defs>
                                        <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" vertical={false}/>
                                        <XAxis
                                            dataKey="timeLabel"
                                            tick={{fill:"#94a3b8",fontSize:10}}
                                            tickLine={false}
                                            axisLine={{stroke:"#334155"}}
                                            minTickGap={24}
                                        />
                                        <YAxis
                                            domain={[0,"auto"]}
                                            tick={{fill:"#94a3b8",fontSize:10}}
                                            tickLine={false}
                                            axisLine={false}
                                            width={42}
                                            tickFormatter={(value:number)=>`${value}%`}
                                        />
                                        <Tooltip
                                            formatter={(value)=>[
                                                `${Number(value ?? 0).toFixed(2)}%`,
                                                "Packet Loss",
                                            ]}
                                            contentStyle={{backgroundColor:"#0f172a",border:"1px solid #334155",borderRadius:"8px",fontSize:"12px"}}
                                            labelStyle={{color:"#cbd5e1"}}
                                        />
                                        <Area
                                            type="monotone"
                                            dataKey="lossPct"
                                            name="Packet Loss"
                                            stroke="#f59e0b"
                                            strokeWidth={2}
                                            fill="url(#packetLossGradient)"
                                            activeDot={{r:4,strokeWidth:0}}
                                        />
                                    </AreaChart>
                                </ResponsiveContainer>
                            </div>
                        </div>
                    </div>
                )}
            </div>
        </section>
    );
}