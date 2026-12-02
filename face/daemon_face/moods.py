"""Moods the face can show, and how DAEMON's state maps onto them.

DAEMON (server/daemon_core) exposes, via ``GET /status``::

    {"name", "state": "idle", "location", "stats": {"patience", "autonomy",
     "intimacy", "chaos"}, "last_interaction": ISO time, ...}

and broadcasts ``{"type": "fx_trigger", "fx": {"type": "glitch"|"glow"|"shake"}}``
over its ``/ws`` WebSocket. ``POST /say`` returns ``{"response", "daemon_state",
"stats"}``. DAEMON sleeps from 02:00 to 08:00 (config.SLEEP_WINDOW).

The rules below are a first, documented guess at how those numbers should look
on a face. They are pure functions so they are easy to test and to change.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional, Tuple

MOODS = ("calm", "curious", "irritated", "delighted", "uneasy", "asleep")

# Thresholds mirror the ones DAEMON itself uses in fx.py / drift.py.
CHAOS_UNEASY = 0.7        # fx.py: chaos > 0.7 -> glitch
PATIENCE_IRRITATED = 0.2  # fx.py: patience < 0.2 -> shake
INTIMACY_DELIGHTED = 0.7  # fx.py glows at 0.8; we smile a little earlier
LONELY_UNEASY = 0.5
RECENT_CURIOUS_S = 120
SLEEP_WINDOW = (2, 8)     # server/config.py


def normalize_mood(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    v = str(value).strip().lower()
    aliases = {
        "idle": "calm", "neutral": "calm", "happy": "delighted", "joy": "delighted",
        "angry": "irritated", "annoyed": "irritated", "anxious": "uneasy",
        "nervous": "uneasy", "sleep": "asleep", "sleeping": "asleep",
        "hibernating": "asleep", "interested": "curious",
    }
    v = aliases.get(v, v)
    return v if v in MOODS else None


def _in_sleep_window(hour: int, window: Tuple[int, int] = SLEEP_WINDOW) -> bool:
    start, end = window
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def loneliness(last_interaction: Optional[str], now: Optional[datetime] = None) -> float:
    """Same formula as DAEMON's drift.calculate_loneliness."""
    if not last_interaction:
        return 0.0
    now = now or datetime.now()
    try:
        last = datetime.fromisoformat(last_interaction)
    except ValueError:
        return 0.0
    delta = (now - last).total_seconds()
    if delta > 86400:
        return min(1.0, (delta - 86400) / (86400 * 7))
    return 0.0


def mood_from_daemon(status: Dict[str, Any], now: Optional[datetime] = None,
                     fx: Optional[Dict[str, Any]] = None,
                     sleep_window: Tuple[int, int] = SLEEP_WINDOW) -> Tuple[str, str]:
    """Return (mood, reason) for a DAEMON /status (or /say) payload.

    Priority, first match wins:
      1. explicit state that is itself a mood (e.g. "asleep")
      2. inside DAEMON's sleep window            -> asleep
      3. fx "shake" or patience < 0.2            -> irritated
      4. fx "glitch", chaos > 0.7, or lonely     -> uneasy
      5. fx "glow" or intimacy > 0.7             -> delighted
      6. interacted in the last 2 minutes        -> curious
      7. otherwise                               -> calm
    """
    now = now or datetime.now()
    state = status.get("state") or status.get("daemon_state")
    explicit = normalize_mood(state)
    if explicit and explicit != "calm":
        return explicit, f"state={state}"
    if _in_sleep_window(now.hour, sleep_window):
        return "asleep", f"hour {now.hour} is inside sleep window {sleep_window}"
    stats = status.get("stats") or {}
    fx_type = (fx or {}).get("type")
    patience = float(stats.get("patience", 0.5))
    chaos = float(stats.get("chaos", 0.2))
    intimacy = float(stats.get("intimacy", 0.1))
    if fx_type == "shake" or patience < PATIENCE_IRRITATED:
        return "irritated", f"patience={patience:.2f} fx={fx_type}"
    lonely = loneliness(status.get("last_interaction"), now)
    if fx_type == "glitch" or chaos > CHAOS_UNEASY or lonely > LONELY_UNEASY:
        return "uneasy", f"chaos={chaos:.2f} loneliness={lonely:.2f} fx={fx_type}"
    if fx_type == "glow" or intimacy > INTIMACY_DELIGHTED:
        return "delighted", f"intimacy={intimacy:.2f} fx={fx_type}"
    li = status.get("last_interaction")
    if li:
        try:
            if (now - datetime.fromisoformat(li)).total_seconds() < RECENT_CURIOUS_S:
                return "curious", "recent interaction"
        except ValueError:
            pass
    return "calm", "default"
