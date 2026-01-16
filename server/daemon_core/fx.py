import random
from .state import DaemonState

def generate_fx_trigger(state: DaemonState) -> dict:
    # Trigger FX based on chaos or intimacy stats
    stats = state.stats
    triggers = []
    
    if stats.chaos > 0.7:
        if random.random() < 0.2:
            triggers.append({"type": "glitch", "intensity": stats.chaos})
    
    if stats.intimacy > 0.8:
        if random.random() < 0.1:
            triggers.append({"type": "glow", "color": "blue"})
            
    if stats.patience < 0.2:
        triggers.append({"type": "shake", "intensity": 0.5})
        
    if not triggers:
        return None
        
    return random.choice(triggers)
