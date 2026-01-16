from datetime import datetime
from server import config

def is_sleep_time() -> bool:
    current_hour = datetime.now().hour
    start, end = config.SLEEP_WINDOW
    if start < end:
        return start <= current_hour < end
    else:  # Over midnight case
        return current_hour >= start or current_hour < end

def get_circadian_context() -> str:
    if is_sleep_time():
        return "The system is currently in low-power hibernation. Your thoughts are sluggish and your responses should be brief, cryptic, or muted."
    return "The system is fully active. You are alert and present."

def get_time_of_day_context() -> str:
    hour = datetime.now().hour
    if 5 <= hour < 12: return "Morning twilight"
    if 12 <= hour < 17: return "Peak daylight"
    if 17 <= hour < 21: return "Evening descent"
    return "The deep night"
