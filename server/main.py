import logging
import asyncio
from fastapi import FastAPI, WebSocket
from contextlib import asynccontextmanager
from .api.routes import router
from .api.websocket import websocket_endpoint, manager
from .daemon_core.state import state_manager
from .memory.short_term import short_term_memory
from .discovery.mdns import discovery_manager
from . import config

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(config.LOGS_DIR / "server.log")
    ]
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logging.info("DAEMON Core awakening...")
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    await short_term_memory.initialize()
    state = state_manager.get_current()
    logging.info(f"Identity loaded: {state.name} ({state.uuid})")
    
    # Start background tasks
    asyncio.create_task(manager.fx_loop())
    discovery_manager.register_service()
    
    yield
    
    # Shutdown
    logging.info("DAEMON Core hibernating...")
    discovery_manager.unregister_service()

app = FastAPI(title="DAEMON Server", lifespan=lifespan)

# Routes
app.include_router(router)

# WebSocket
@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket, device_name: str = "unknown"):
    await websocket_endpoint(websocket, device_name)

if __name__ == "__main__":
    uvicorn.run(
        "server.main:app",
        host=config.HOST,
        port=config.PORT,
        reload=True
    )
