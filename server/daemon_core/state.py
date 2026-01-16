import json
import logging
import uuid
from datetime import datetime
from pathlib import Path
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional
from server import config

class DaemonStats(BaseModel):
    patience: float = 0.5
    autonomy: float = 0.5
    intimacy: float = 0.1
    chaos: float = 0.2

class DaemonState(BaseModel):
    uuid: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str = "Unnamed"
    creation_date: str = Field(default_factory=lambda: datetime.now().isoformat())
    state: str = "idle"
    location: str = "server_core"
    stats: DaemonStats = Field(default_factory=DaemonStats)
    last_interaction: str = Field(default_factory=lambda: datetime.now().isoformat())
    total_interactions: int = 0
    version: str = "MVP-0.1"

class StateManager:
    _instance = None
    _state: Optional[DaemonState] = None
    _path = config.DATA_DIR / "daemon.json"

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(StateManager, cls).__new__(cls)
        return cls._instance

    def load(self) -> Optional[DaemonState]:
        if not self._path.exists():
            return None
        try:
            with open(self._path, "r") as f:
                data = json.load(f)
                self._state = DaemonState(**data)
                return self._state
        except Exception as e:
            logging.error(f"Failed to load state: {e}")
            return None

    def save(self, state: DaemonState):
        self._state = state
        temp_path = self._path.with_suffix(".tmp")
        try:
            with open(temp_path, "w") as f:
                json.dump(state.dict(), f, indent=4)
            temp_path.replace(self._path)
        except Exception as e:
            logging.error(f"Failed to save state: {e}")

    def get_current(self) -> DaemonState:
        if self._state is None:
            if not self.load():
                self._state = DaemonState()
                self.save(self._state)
        return self._state

state_manager = StateManager()
