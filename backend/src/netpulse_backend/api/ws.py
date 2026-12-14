from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from netpulse_backend.services.broadcaster import LiveEventBroadcaster

router = APIRouter(prefix="/api/v1/ws", tags=["realtime"])


@router.websocket("/live")
async def websocket_live_stream(websocket: WebSocket) -> None:
    broadcaster: LiveEventBroadcaster = websocket.app.state.broadcaster
    await broadcaster.connect(websocket)
    try:
        while True:
            # Keep connection alive and accept optional client ping frames
            await websocket.receive_text()
    except WebSocketDisconnect:
        broadcaster.disconnect(websocket)
