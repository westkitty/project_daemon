import random
import logging
from server.daemon_core.state import DaemonState

def apply_drift(state: DaemonState, interaction_sentiment: float):
    # Stats: patience, autonomy, intimacy, chaos
    stats = state.stats
    
    # Intimacy increases with positive interaction, decreases with silence/negativity
    if interaction_sentiment > 0.5:
        stats.intimacy = min(1.0, stats.intimacy + 0.05)
        stats.patience = min(1.0, stats.patience + 0.02)
    elif interaction_sentiment < -0.5:
        stats.intimacy = max(0.0, stats.intimacy - 0.05)
        stats.patience = max(0.0, stats.patience - 0.1)
        stats.chaos = min(1.0, stats.chaos + 0.1)
    
    # Chaos drifts randomly over time
    stats.chaos = max(0.0, min(1.0, stats.chaos + random.uniform(-0.02, 0.03)))
    
    # Autonomy drifts based on chaos
    if stats.chaos > 0.8:
        stats.autonomy = min(1.0, stats.autonomy + 0.05)
    
    logging.info(f"Drift applied. Stats: {stats.dict()}")

def calculate_loneliness(state: DaemonState) -> float:
    # Downtime since last_interaction
    from datetime import datetime
    last = datetime.fromisoformat(state.last_interaction)
    delta = (datetime.now() - last).total_seconds()
    
    # Loneliness increases after 24 hours (86400 seconds)
    if delta > 86400:
        return min(1.0, (delta - 86400) / (86400 * 7)) # Maxes out at 1 week
    return 0.0
