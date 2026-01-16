
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}

    async def connect(self, websocket: WebSocket, device_name: str):
        await websocket.accept()
        self.active_connections[device_name] = websocket
        logging.info(f"Client connected: {device_name}")

    def disconnect(self, device_name: str):
        if device_name in self.active_connections:
            del self.active_connections[device_name]
            logging.info(f"Client disconnected: {device_name}")
            # Sanctuary Snapback: if daemon was at this client, move it back
            state = state_manager.get_current()
            if state.location == device_name:
                state.location = "server_core"
                state_manager.save(state)

    async def broadcast(self, message: dict):
        for connection in self.active_connections.values():
            await connection.send_json(message)

    async def send_personal_message(self, message: dict, device_name: str):
        if device_name in self.active_connections:
            await self.active_connections[device_name].send_json(message)

    async def fx_loop(self):
        while True:
            await asyncio.sleep(10) # Tick every 10s
            state = state_manager.get_current()
            fx = generate_fx_trigger(state)
            if fx:
                await self.broadcast({"type": "fx_trigger", "fx": fx})

manager = ConnectionManager()

async def websocket_endpoint(websocket: WebSocket, device_name: str):
    await manager.connect(websocket, device_name)
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            
            if message.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
            
            if message.get("type") == "telemetry":
                frame = TelemetryFrame(**message.get("data", {}))
                await log_telemetry(frame)
                
    except WebSocketDisconnect:
        manager.disconnect(device_name)
    except Exception as e:
        logging.error(f"WebSocket error: {e}")
        manager.disconnect(device_name)
