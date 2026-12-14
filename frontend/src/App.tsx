import { useCallback,useEffect,useState } from "react";
import{
  Activity,
  AlertTriangle,
  Bell,
  CheckCircle2,
  Cpu,
  Plus,
  Radio,
  RefreshCw,
  Server,
  WifiOff,
} from "lucide-react";
import { useLiveStream } from "./hooks/useLiveStream";
import { nocApi } from "./lib/api";
import { DeviceHealthMatrix } from "./components/DeviceHealthMatrix";
import { RegisterTargetModal } from "./components/RegisterTargetModal";
import { TargetMetricsPanel } from "./components/TargetMetricsPanel";
import { IncidentFeedPanel } from "./components/IncidentFeedPanel";
import type { DeviceHealthSnapshot, CollectorNodeStatus, DashboardSummary } from "./types/noc";

export function App(){
  const [summary,setSummary]=useState<DashboardSummary|null>(null);
  const [collectors,setCollectors]=useState<CollectorNodeStatus[]>([]);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState<string | null >(null);
  const [selectedDevice,setSelectedDevice]=useState<DeviceHealthSnapshot | null >(null);
  const [isRegisterModalOpen,setIsRegisterModalOpen]=useState(false);
  const [openAlertCount,setOpenAlertCount]=useState(0);

  const refreshData=useCallback(async() => {
    try{
      const[sumData,colData]=await Promise.all([
        nocApi.getDashboardSummary(),
        nocApi.getCollectors(),
      ]);
      setSummary(sumData);
      setCollectors(colData);
      setError(null);
    }catch(err){
      setError(err instanceof Error ? err.message: "Failed to reach NetPulse API");
    }finally{
      setLoading(false);
    }
  },[]);

  const {connected,lastEventAt}=useLiveStream(()=>{
    void refreshData();
  });

  useEffect(()=> {
    // The request updates state only after its asynchronous API calls resolve.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refreshData();
    const poll=window.setInterval(()=>{
      void refreshData();
    },15000);
    return () => window.clearInterval(poll);
  },[refreshData]);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/*Top NOC Command Bar*/}
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-6 py-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-cyan-500/10 border border-cyan-500/30 text-cyan-400">
              <Activity className="w-6 h-6" />
            </div>   
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-white">
                Netpulse NOC Console
              </h1>
              <p className="text-xs text-slate-400">
                Distributed Edge Telemetry &amp; Infrastructure Health
              </p>
            </div>         
          </div>

          <div className="flex items-center gap-3">
            <span
              className={`inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-medium border ${
                connected
                  ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                  : "bg-amber-500/10 text-amber-400 border-amber-500/30"
              }`}
            >
              <Radio className={`w-3.5 h-3.5 ${connected ? "animate-pulse" : ""}`}/>
              {connected ? "LIVE STREAM": "RECONNECTING"}
            </span>

            {openAlertCount&&(
              <span>
                <Bell/>
                {openAlertCount} OPEN ALERT {openAlertCount===1?"":"S"}
              </span>
            )}

            {lastEventAt && (
              <span className="text-xs text-slate-400 hidden sm:inline">
                Last tick:{new Date(lastEventAt).toLocaleTimeString()}
              </span>
            )}

            <button 
              onClick={()=> void refreshData()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 transition"
            >
              <RefreshCw className="w-3.5 h-3.5"/>              
              Refresh
            </button>
            <button
              type="button"
              onClick={()=>setIsRegisterModalOpen(true)}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-xs font-semibold text-slate-950 transition"
            >
              <Plus className="w-3.5 h-3.5"/>
              Register Target
            </button>
          </div>
        </div>
      </header>
      <main className="max-w-7xl mx-auto px-6 py-6 space-y-6">
            {error&&(
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300 flex items-center justify-between">
                <span>Backend Connection warning:{error}</span>
                <span className="text-xs text-rose-400">
                  Ensure FastAPI is running on port 8000
                </span>
              </div>
            )}

            {/*Top KPI Cards */}
            <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <div className="flex items-center justify-between text-slate-400 text-xs font-medium uppercase tracking-wider">
                  <span>Monitored Target</span>
                  <Server className="w-4 h-4 text-cyan-400"/>
                </div>
                <div className="mt-3 flex items-baseline gap-2">
                  <span className="text-3xl font-bold text-white">
                    {loading ? "-":(summary?.total_targets ?? 0)}
                  </span>
                  <span className="text-xs text-slate-400">
                    ({summary?.enabled_targets ?? 0} active)
                  </span>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <div className="flex items-center justify-between text-slate-400 text-xs font-medium uppercase tracking-wider">
                  <span>Healthy / Online</span>
                  <CheckCircle2 className="w-4 h-4 text-emerald-400"/>
                </div>
                <div className="mt-3 flex items-baseline gap-2">
                  <span className="text-3xl font-bold text-emerald-400">
                    {loading?"-":(summary?.targets_up ?? 0)}
                  </span>
                  <span className="text-xs text-amber-400">
                    {summary?.targets_degraded??0} degraded
                  </span>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <div className="flex items-center justify-between text-slate-400 text-xs font-medium uppercase tracking-wider">
                  <span>Critical / Down</span>
                  <WifiOff className="w-4 h-4 text-rose-400"/>
                </div>
                <div className="mt-3 flex items-baseline gap-2">
                  <span className="text-3xl font-bold text-rose-400">
                    {loading ? "-": (summary?.targets_down??0)}
                  </span>
                  <span className="text-xs text-slate-400">
                    {summary?.targets_unknown ?? 0} awaiting probe
                  </span>
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
                <div className="flex items-center justify-between text-slate-400 text-xs font-medium uppercase tracking-wider">
                  <span>24h Samples Ingested</span>
                  <Cpu className="w-4 h-4 text-indigo-400"/>
                </div>
                <div className="mt-3 flex items-baseline gap-2">
                  <span className="text-3xl font-bold text-white">
                    {loading? "-":(summary?.samples_last_24 ?? 0).toLocaleString()}
                  </span>
                  <span className="text-xs text-emerald-400">
                    {summary?.collectors_online??0} collectors online
                  </span>
                </div>
              </div>
            </section>
            {/*Edge collector Fleet Strip*/}
            <section className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
                  <Cpu className="w-4 h-4 text-cyan-400"/>
                  Edge Collector Fleet Heartbeats
                </h2>
                <span className="text-xs text-slate-400">
                  {collectors.length} registered node {collectors.length===1 ? "": "s"}
                </span>
              </div>

              {collectors.length===0 ? (
                <div className="text-xs text-slate-400 py-4 flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-400"/>
                  No collector nodes have reported telemetry yet. Start an edge collector or run{" "}
                  <code className="text-cyan-400">scripts/smoke_test.py</code>.
                </div>
              ):(
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {collectors.map((col)=>(
                    <div
                      key={col.node_id}
                      className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5 flex items-center justify-between"
                    >
                      <div>
                        <div className="font-mono text-sm font-semibold text-white">
                          {col.node_id}
                        </div>
                        <div className="text-xs text-slate-400 mt-0.5">
                          {col.total_samples_ingested.toLocaleString()} samples &middot;{" "}
                          {Math.round(col.seconds_since_last_seen)}s ago
                        </div>
                      </div>
                      <span
                        className={`px-2.5 py-0.5 rounded-full text-xs font-medium uppercase ${
                          col.status==="online"
                            ? "bg-emerald-500/15 text-emerald-400 border border-emerald-500/30"
                            : "bg-amber-500/15 text-amber-400 border border-amber-500/30"
                        }`}
                      >
                        {col.status}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <DeviceHealthMatrix
              devices={summary?.devices??[]}
              selectedDevice={selectedDevice}
              onSelectDevice={setSelectedDevice}
            />

            {selectedDevice && (
              <TargetMetricsPanel
                device={selectedDevice}
                refreshKey={lastEventAt}
                onClose={()=>setSelectedDevice(null)}
              />
            )}

            <IncidentFeedPanel
              refreshKey={lastEventAt}
              onOpenCountChange={setOpenAlertCount}
            />
      </main>
      <RegisterTargetModal
        isOpen={isRegisterModalOpen}
        collectors={collectors}
        onClose={()=>setIsRegisterModalOpen(false)}
        onCreated={refreshData}
      />
    </div>
  );
}

export default App;