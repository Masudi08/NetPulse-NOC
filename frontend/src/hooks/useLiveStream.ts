import {useEffect,useRef,useState} from "react";
import type {LiveStreamMessage} from "../types/noc";

const WS_BASE= import.meta.env.VITE_WS_BASE_URL ?? "ws://localhost:8000";

export function useLiveStream(onEvent:(msg:LiveStreamMessage)=>void){
    const [connected,setConnected]=useState(false);
    const [lastEventAt,setLastEventAt]=useState<string|null>(null);
    const onEventRef=useRef(onEvent);

    useEffect(()=>{
        let ws:WebSocket|null=null;
        let reconnectTimer:number|null=null;
        let unmounted=false;

        const connect=()=>{
            if (unmounted)return;
            ws=new  WebSocket(`${WS_BASE}/api/v1/ws/live`);

            ws.onopen=()=>{
                if (!unmounted) setConnected(true);
            };

            ws.onmessage=(evt)=>{
                try{
                    const parsed=JSON.parse(String(evt.data)) as LiveStreamMessage;
                    setLastEventAt(new Date().toISOString());
                    onEventRef.current(parsed);
                }catch{
                    //Ignore malformed non-JSON frames
                }
            };

            ws.onclose=()=>{
                if(unmounted)return;
                setConnected(false);
                reconnectTimer=window.setTimeout(connect,3000);
            };

            ws.onerror=()=>{
                ws?.close();
            };
        };

        connect();

        return ()=>{
            unmounted=true;
            if(reconnectTimer !== null) window.clearTimeout(reconnectTimer);
            ws?.close();
        };
    },[]);
    return {connected,lastEventAt};
}