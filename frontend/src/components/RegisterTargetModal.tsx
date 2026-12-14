import { useEffect,useState,type FormEvent } from "react";
import { AlertTriangle,Plus,SlidersHorizontal,X } from "lucide-react";
import { nocApi } from "../lib/api";
import type { CollectorNodeStatus } from "../types/noc";

export const DEVICE_ROLES=[
    {value:"core_router",label:"Core Router"},
    {value:"distribution_switch",label:"Distribution Switch"},
    {value:"access_switch",label:"Access Switch"},
    {value:"firewall",label:"Firewall / Security"},
    {value:"edge_gateway",label:"Edge Gateway"},
    {value:"server",label:"Infrastructure Server"},
] as const;

interface RegisterTargetModalProps{
    isOpen:boolean;
    collectors:CollectorNodeStatus[];
    onClose:()=>void;
    onCreated:()=> Promise<void>;
}

export function RegisterTargetModal({
    isOpen,
    collectors,
    onClose,
    onCreated,
}:RegisterTargetModalProps){
    const defaultCollector=collectors[0]?.node_id ?? "edge-nbo-01";

    const [hostname,setHostname]=useState("");
    const [ipAddress,setIpAddress]=useState("");
    const [role,setRole]=useState<string>("core_router");
    const [assignedNodeId,setAssignedNodeId]=useState<string>(defaultCollector);
    const [rttWarningMs,setRttWarningMs]=useState<string>("");
    const [lossWarningPct,setLossWarningPct]=useState<string>("");
    const [submitting,setSubmitting]=useState(false);
    const [formError,setFormError]=useState<string | null>(null);

    useEffect(()=>{
        if (collectors.length>0 && !assignedNodeId){
            setAssignedNodeId(collectors[0].node_id);
        }
    },[collectors,assignedNodeId]);

    if(!isOpen){
        return null;
    }

    const handleSubmit=async (e:FormEvent<HTMLFormElement>)=>{
        e.preventDefault();
        setFormError(null);

        if(!hostname.trim() || !ipAddress.trim() || !assignedNodeId.trim()){
            setFormError("Hostname,IP address, and assigned collector node are required.");
            return;
        }

        const parsedRtt=rttWarningMs.trim()?Number(rttWarningMs):null;
        const parsedLoss=lossWarningPct.trim()?Number(lossWarningPct):null;

        if (parsedRtt !== null && (Number.isNaN(parsedRtt) || parsedRtt<=0)){
            setFormError("RTT warning threshold must be a positive number in milliseconds.");
            return;
        }
        if(
            parsedLoss!==null&&
            (Number.isNaN(parsedLoss) || parsedLoss<0 || parsedLoss>100)
        ){
            setFormError("Packet loss warning threshold must be between 0 and 100%.");
            return;
        }

        setSubmitting(true);
        try{
            await nocApi.createTarget({
                hostname:hostname.trim(),
                ip_address:ipAddress.trim(),
                role,
                assigned_node_id:assignedNodeId.trim(),
                rtt_warning_ms:parsedRtt,
                loss_warning_pct:parsedLoss,
            });

            setHostname("");
            setIpAddress("");
            setRttWarningMs("");
            setLossWarningPct("");

            await onCreated();
            onClose();
        }catch(err){
            setFormError(err instanceof Error ? err.message : "Failed to register target.");
        }finally{
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
            <div className="w-full max-w-lg rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl overflow-hidden">
                {/*Modal Header*/}
                <div className="flex items-center justify-between px-6 py-4 border-b border-slate-800">
                    <div className="flex items-center gap-2.5">
                        <div className="p-1.5 rounded-lg bg-cyan-500/10 border border-cyan-500/30 text-cyam-400">
                            <Plus className="w-4 h-4"/>
                        </div>
                        <div>
                            <h3 className="text-base font-semibold text-white">
                                Register Monitored Target
                            </h3>
                            <p className="text-xs text-slate-400">
                                Assign a device to an edge collector for continuous probing
                            </p>
                        </div>
                    </div>
                    <button
                        type="button"
                        onClick={onClose}
                        aria-label="Close Modal"
                        className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
                    >
                        <X className="w-4 h-4" />
                    </button>
                </div>
                {/*Registration Form */}
                <form onSubmit={(e)=>void handleSubmit(e)} className="p-6 space-y-4">
                    (formError &&(
                        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300 flex items-center gap-2">
                            <AlertTriangle className="w-4 h-4 shrink-0 text-rose-400" />
                            <span>{formError}</span>
                        </div>
                    ))
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <div>
                            <label className="block text-xs font-medium text-slate-300 mb-1.5">
                                Hostname *
                            </label>
                            <input
                                type="text"
                                required
                                placeholder="nbo-core-gw-01"
                                value={hostname}
                                onChange={(e)=>setHostname(e.target.value)}
                                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
                            />
                        </div>

                        <div>
                            <label className="block text-xs font-medium text-slate-300 mb-1.5">
                                IP Address / Host *
                            </label>
                            <input
                                type="text"
                                required
                                placeholder="10.10.1.1"
                                value={ipAddress}
                                onChange={(e)=>setIpAddress(e.target.value)}
                                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm font-mono text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
                            />
                        </div>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <div>
                            <label className="block text-xs font-medium text-slate-300 mb-1.5">
                                Device Role
                            </label>
                            <select
                                value={role}
                                onChange={(e)=>setRole(e.target.value)}
                                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-cyan-500 focus:outline-none"
                            >
                                {DEVICE_ROLES.map((item)=>(
                                    <option key={item.value} value={item.value}>
                                        {item.label}
                                    </option>
                                ))}
                            </select>
                        </div>
                        <div>
                           <label className="block text-xs font-medium text-slate-300 mb-1.5">
                                Assigned Collector Node *
                            </label> 
                            <input 
                                type="text" 
                                required
                                list="collector-nodes-list"
                                placeholder="edge-nbo-01"
                                value={assignedNodeId}
                                onChange={(e)=>setAssignedNodeId(e.target.value)}
                                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm font-mono text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
                            />
                            <datalist id="collector-nodes-list">
                                {collectors.map((col)=>(
                                    <option key={col.node_id} value={col.node_id}/>
                                ))}
                            </datalist>
                        </div>
                    </div>
                    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-3">
                        <div className="flex items-center gap-2 text-xs font-medium text-slate-300">
                            <SlidersHorizontal className="w-3.5 h-3.5 text-cyan-400"/>
                            <span>Optional Per-Device Alert Threshold Overrides</span>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            <div>
                                <label className="block text-[11px] text-slate-400 mb-1">
                                    RTT Warning (ms)
                                </label>
                                <input
                                    type="text" 
                                    step="0.1"
                                    min="0.1"
                                    placeholder="Default (150ms)"
                                    value={rttWarningMs}
                                    onChange={(e)=>setRttWarningMs(e.target.value)}
                                    className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
                                />
                            </div>

                            <div>
                                <label className="block text-[11px} text-slate-400 mb-1">
                                    Packet Loss Warning (%)
                                </label>
                                <input
                                    type="number"
                                    step="0.1"
                                    min="0"
                                    max="100"
                                    placeholder="Default (5%)"
                                    value={lossWarningPct}
                                    onChange={(e)=>setLossWarningPct(e.target.value)}
                                    className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
                                />
                            </div>
                        </div>
                    </div>
                    <div className="flex items-center justify-end gap-3 pt-2">
                        <button
                            type="button"
                            onClick={onClose}
                            className="px-4 py-2 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 transition"
                        >
                            Cancel
                        </button>
                        <button
                            type="submit"
                            disabled={submitting}
                            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 disabled:opacity-50 text-xs font-semibold text-slate-950 transition"
                        >
                            <Plus className="w-3.5 h-3.5"/>
                            {submitting?"Registering...":"Register Target"}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    )
}