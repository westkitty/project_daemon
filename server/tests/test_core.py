import pytest
import asyncio
from server.daemon_core.state import state_manager, DaemonState
from server.daemon_core.drift import apply_drift, calculate_loneliness
from server.daemon_core.circadian import is_sleep_time

def test_state_persistence():
    state = state_manager.get_current()
    state.name = "TestDaemon"
    state_manager.save(state)
    
    state_manager._state = None # Force reload
    loaded = state_manager.get_current()
    assert loaded.name == "TestDaemon"

def test_drift():
    state = DaemonState()
    initial_intimacy = state.stats.intimacy
    apply_drift(state, 0.9) # Very positive
    assert state.stats.intimacy > initial_intimacy

def test_loneliness():
    state = DaemonState()
    # Mock last interaction to 2 days ago
    from datetime import datetime, timedelta
    state.last_interaction = (datetime.now() - timedelta(days=2)).isoformat()
    loneliness = calculate_loneliness(state)
    assert loneliness > 0

def test_sleep_window():
    # This depends on actual time, but we can check if it returns a bool
    assert isinstance(is_sleep_time(), bool)
