from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import List, Dict, Any
import json
import os
from datetime import datetime
from server.daemon_core.state import state_manager
from server.daemon_core.prompts import build_system_prompt, build_user_prompt
from server.daemon_core.drift import apply_drift
from server.llm.ollama_client import ollama_client
from server.memory.short_term import short_term_memory
from server.memory.long_term import long_term_memory
from server import config

router = APIRouter()

class SayRequest(BaseModel):
    message: str
    device_name: str

class CastRequest(BaseModel):
    device_name: str

class PrismRequest(BaseModel):
    name: str

@router.get("/")
async def health():
    return {"status": "alive", "timestamp": datetime.now().isoformat()}

@router.get("/status")
async def get_status():
    return state_manager.get_current()

@router.post("/prism")
async def create_daemon(request: PrismRequest):
    state = state_manager.load()
    if state:
        raise HTTPException(status_code=400, detail="A daemon already exists in this vessel.")
    
    new_state = state_manager.get_current()
    new_state.name = request.name
    state_manager.save(new_state)
    return new_state

@router.post("/say")
async def say(request: SayRequest):
    state = state_manager.get_current()
    
    # Update last interaction
    state.last_interaction = datetime.now().isoformat()
    state.total_interactions += 1
    
    # Fetch recent memory context
    history_string = await short_term_memory.get_context_string(limit=10)
    
    # Heuristic Long-term recall: search for related memories
    recent_memories = long_term_memory.query_memories(request.message, n_results=3)
    memory_context = ""
    if recent_memories:
        memory_context = "\nRelevant memories:\n" + "\n".join([f"- {m['content']}" for m in recent_memories])
    
    system_prompt = build_system_prompt(state)
    user_prompt = build_user_prompt(request.message, history=history_string)
    if memory_context:
        user_prompt = memory_context + "\n\n" + user_prompt
    
    response_text = await ollama_client.generate_response(system_prompt, user_prompt)
    
    # Emotional texture and storage heuristic
    sentiment_data = long_term_memory.get_emotional_texture(request.message)
    importance = 0.5
    if abs(sentiment_data["score"]) > 0.5 or len(request.message) > 100 or "remember" in request.message.lower():
        long_term_memory.add_memory(
            content=request.message,
            sentiment=sentiment_data["sentiment"],
            sentiment_score=sentiment_data["score"],
            importance=importance
        )
    
    # Store turn in memory
    await short_term_memory.add_turn("user", request.message, request.device_name, sentiment_score=sentiment_data["score"])
    await short_term_memory.add_turn("daemon", response_text, "server_core")
    
    # Apply drift to stats
    apply_drift(state, sentiment_data["score"])
    
    # Save updated stats
    state_manager.save(state)
    
    return {
        "response": response_text,
        "daemon_state": state.state,
        "stats": state.stats.dict()
    }

@router.post("/cast")
async def cast(request: CastRequest):
    state = state_manager.get_current()
    state.location = request.device_name
    state_manager.save(state)
    return {"message": f"Daemon cast to {request.device_name}", "location": state.location}

@router.delete("/daemon")
async def delete_daemon():
    state = state_manager.get_current()
    
    grave = {
        "uuid": state.uuid,
        "name": state.name,
        "creation_date": state.creation_date,
        "death_date": datetime.now().isoformat(),
        "cause": "Manual Termination",
        "final_stats": state.stats.dict(),
        "total_interactions": state.total_interactions,
        "epitaph": "Silence returns to the vessel."
    }
    
    graveyard_path = config.DATA_DIR / "graveyard.json"
    graves = []
    if graveyard_path.exists():
        with open(graveyard_path, "r") as f:
            graves = json.load(f)
    
    graves.append(grave)
    
    with open(graveyard_path, "w") as f:
        json.dump(graves, f, indent=4)
        
    # Delete soul file and db
    soul_path = config.DATA_DIR / "daemon.json"
    sqlite_path = config.DATA_DIR / "daemon.sqlite"
    
    if soul_path.exists(): os.remove(soul_path)
    if sqlite_path.exists(): os.remove(sqlite_path)
    
    return {"message": "Permadeath acknowledged. Graveyard record written."}
