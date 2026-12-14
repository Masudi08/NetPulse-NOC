import { useMemo, useState } from "react";
import { Filter, Search, Server } from "lucide-react";
import type { DeviceHealthSnapshot, DeviceStatus } from "../types/noc";
import { DEVICE_ROLES } from "./RegisterTargetModal";

function StatusBadge({status}:{status:DeviceStatus}){
    const styles:Record<DeviceStatus,string>={
        up:"bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
        degraded:"bg-amber-500/15 text-amber-400 border-amber-500/30",
        down:"bg-rose-500/15 text-rose-400 border-rose-500/30",
        unknown:"bg-slate-700/40 text-slate-300 border-slate-600/40",
    };
    const dotStyles: Record<DeviceStatus,string>={
        up:"bg-emerald-400",
        degraded:"bg-amber-400",
        down:"bg-rose-400",
        unknown:"bg-slate-400",
    };
    return (
        <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium uppercase border ${styles[status]}`}
        >
            <span className={`w-1.5 h-1.5 rounded-full ${dotStyles[status]}`}/>
            {status}
        </span>
    );
}

interface DeviceHealthMatrixProps {
    devices:DeviceHealthSnapshot[];
    selectedDevice:DeviceHealthSnapshot|null;
    onSelectDevice:(device:DeviceHealthSnapshot|null)=>void;
}

export function DeviceHealthMatrix({
    devices,
    selectedDevice,
    onSelectDevice,
}:DeviceHealthMatrixProps){
    const [searchQuery,setSearchQuery]=useState("");
    const [statusFilter,setStatusFilter]=useState<DeviceStatus|"all">("all");
    const [roleFilter,setRoleFilter]=useState<string>("all");

    const filteredDevices=useMemo(()=>{
        const query=searchQuery.trim().toLowerCase();

        return devices.filter((dev)=>{
            if (statusFilter !== "all" && dev.latest_status !== statusFilter){
                return false;
            }
            if (roleFilter !== "all" && dev.role !== roleFilter){
                return false;
            }
            if (!query){
                return true
            }
            return(
                dev.hostname.toLowerCase().includes(query) ||
                dev.ip_address.toLowerCase().includes(query)||
                dev.assigned_node_id.toLowerCase().includes(query)
            );
        });
    },[devices,searchQuery,statusFilter,roleFilter]);

    const statusCounts=useMemo<Record<DeviceStatus|"all",number>>(()=>{
        return {
            all:devices.length,
            up:devices.filter((d)=>d.latest_status==="up").length,
            degraded:devices.filter((d)=>d.latest_status==="degraded").length,
            down:devices.filter((d)=>d.latest_status==="down").length,
            unknown:devices.filter((d)=> d.latest_status==="unknown").length,
        };
    },[devices]);

    return(
        <section className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
            {/*Header and Search/Role Filter Controls */}
            <div className="p-5 border-b border-slate-800 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
                <div>
                    <h2 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
                        <Server className="w-4 h-4 text-cyan-400"/>
                        Device Health Matrix
                    </h2>
                    <p className="text-xs text-slate-400 mt-0.5">
                        Click any network device row to inspect real-time telemetry metrics
                    </p>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                    <div className="relative">
                        <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2"/>
                        <input
                            type="text"
                            placeholder="Search hostname,IP,node..."
                            value={searchQuery}
                            onChange={(e)=>setSearchQuery(e.target.value)}
                            className="pl-8 pr-3 py-1.5 rounded-lg border border-slate-700 bg-slate-950 text-xs text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none w-56"
                        />
                    </div>
                    <div className="flex items-center gap-1.5">
                        <Filter className="w-3.5 h-3.5 text-slate-400"/>
                        <select
                            value={roleFilter}
                            onChange={(e)=>setRoleFilter(e.target.value)}
                            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
                        >
                            <option value="all">All Roles</option>
                            {DEVICE_ROLES.map((r)=>(
                                <option key={r.value} value={r.value}>
                                    {r.label}
                                </option>
                            ))}
                        </select>
                    </div>
                </div>
            </div>
            {/*Status Filter Pills */}
            <div className="px-5 py-3 border-b border-slate-800/80 bg-slate-950/40 flex flex-wrap items-center gap-2">
                {(["all","up","degraded","down","unknown"] as const).map((status)=>(
                    <button
                        key={status}
                        type="button"
                        onClick={()=>setStatusFilter(status)}
                        className={`px-3 py-1 rounded-full text-xs font-medium capitalize transition border ${
                            statusFilter===status
                            ? "bg-cyan-500/20 text-cyan-300 border-cyan-500/40"
                            : "bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200"
                        }`}
                    >
                        {status}({statusCounts[status]})
                    </button>
                ))}
            </div>

            {/*Responsive Inventory Table */}
            <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                    <thead>
                        <tr>
                            <th className="px-4 py-3 text-[11px] font-medium uppercase tracking-wider text-slate-400 border-b border-slate-800 bg-slate-950/40">Device/Hostname</th>
                            <th className="px-4 py-3 text-[11px] font-medium uppercase tracking-wider text-slate-400 border-b border-slate-800 bg-slate-950/40">IP Address</th>
                            <th className="px-4 py-3 text-[11px] font-medium uppercase tracking-wider text-slate-400 border-b border-slate-800 bg-slate-950/40">Role</th>
                            <th className="px-4 py-3 text-[11px] font-medium uppercase tracking-wider text-slate-400 border-b border-slate-800 bg-slate-950/40">Status</th>
                            <th className="px-4 py-3 text-[11px] font-medium uppercase tracking-wider text-slate-400 border-b border-slate-800 bg-slate-950/40">Latency (RTT)</th>
                            <th className="px-4 py-3 text-[11px] font-medium uppercase tracking-wider text-slate-400 border-b border-slate-800 bg-slate-950/40">Packet Loss</th>
                            <th className="px-4 py-3 text-[11px] font-medium uppercase tracking-wider text-slate-400 border-b border-slate-800 bg-slate-950/40">Collector</th>
                            <th className="px-4 py-3 text-[11px] font-medium uppercase tracking-wider text-slate-400 border-b border-slate-800 bg-slate-950/40">Last Checked</th>
                        </tr>
                    </thead>

                    <tbody className="divide-y divide-slate-800/80">
                        {filteredDevices.length===0? (
                            <tr>
                                <td colSpan={8} className="px-4 py-10 text-center text-xs text-slate-400">
                                    {devices.length===0
                                        ? 'No targets registered yet. Click "Register Target" to add your first device.'
                                        : "No devices match your active search or status filters."}
                                </td>
                            </tr>
                        ):(
                            filteredDevices.map((dev)=>{
                                const isSelected=selectedDevice?.target_id===dev.target_id;
                                return(
                                    <tr
                                        key={dev.target_id}
                                        onClick={()=>onSelectDevice(dev)}
                                        className={`cursor-pointer transition ${
                                            isSelected
                                                ? "bg-cyan-500/10"
                                                : "hover:bg-slate-800/40"
                                        }`}
                                    >
                                        <td className="px-4 py-3 text-xs font-mono font-semibold text-white whitespace-nowrap">{dev.hostname}</td>
                                        <td className="px-4 py-3 text-xs font-mono text-slate-300 whitespace-nowrap">{dev.ip_address}</td>
                                        <td className="px-4 py-3 text-xs text-slate-300 whitespace-nowrap">
                                            {dev.role.replace(/_/g," ").replace(/\b\w/g,(character)=>character.toUpperCase())}
                                        </td>
                                        <td className="px-4 py-3 whitespace-nowrap"><StatusBadge status={dev.latest_status}/></td>
                                        <td className="px-4 py-3 text-xs font-mono text-slate-300 whitespace-nowrap">
                                            {dev.latest_rtt_ms!== null
                                                ? `${dev.latest_rtt_ms.toFixed(1)} ms`
                                                :"-"
                                            }
                                        </td>
                                        <td className="px-4 py-3 text-xs font-mono whitespace-nowrap">
                                            {dev.latest_packet_loss_pct!==null?(
                                                <span className={
                                                    dev.latest_packet_loss_pct >= 5
                                                        ? "text-rose-400"
                                                        : dev.latest_packet_loss_pct > 0
                                                            ? "text-amber-400"
                                                            : "text-emerald-400"
                                                }>
                                                    {dev.latest_packet_loss_pct.toFixed(1)}%
                                                </span>
                                            ):(
                                                <span className="text-slate-500">-</span>
                                            )}
                                        </td>
                                        <td className="px-4 py-3 text-xs font-mono text-slate-300 whitespace-nowrap">{dev.assigned_node_id}</td>
                                        <td className="px-4 py-3 text-xs text-slate-400 whitespace-nowrap">
                                            {dev.last_checked_utc
                                                ? new Date(dev.last_checked_utc).toLocaleTimeString()
                                                : "Pending"}
                                        </td>
                                    </tr>
                                );
                            })
                        )}
                    </tbody>
                </table>
            </div>
            {/* Selected Device Footer Banner */}
            {selectedDevice&&(
                <div className="px-5 py-3 border-t border-slate-800 bg-slate-950/40 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                    <div className="text-xs text-slate-400">
                        Selected target:{" "}
                        <span className="font-mono font-semibold text-cyan-300">
                            {selectedDevice.hostname}
                        </span>{" "}
                        ({selectedDevice.ip_address}) &mdash; ready for time-series drill-down
                    </div>
                    <button
                        type="button"
                        onClick={()=>onSelectDevice(null)}
                        className="shrink-0 px-3 py-1.5 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 transition"
                    >
                        Clear selection
                    </button>
                </div>
            )}
        </section>
    );
}

// Backward-compatible export for existing imports.
export const DeviceHealthMetrix = DeviceHealthMatrix;