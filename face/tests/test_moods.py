from datetime import datetime, timedelta

from daemon_face.moods import mood_from_daemon, normalize_mood, MOODS

DAY = datetime(2026, 12, 2, 14, 0, 0)   # 2 PM, outside DAEMON's 02:00-08:00 sleep window
NIGHT = datetime(2026, 12, 2, 3, 0, 0)


def status(**stats):
    base = {"patience": 0.5, "autonomy": 0.5, "intimacy": 0.1, "chaos": 0.2}
    base.update(stats)
    return {"state": "idle", "stats": base, "last_interaction": (DAY - timedelta(hours=1)).isoformat()}


def test_six_moods_exist():
    assert set(MOODS) == {"calm", "curious", "irritated", "delighted", "uneasy", "asleep"}


def test_mapping_rules():
    assert mood_from_daemon(status(), now=DAY)[0] == "calm"
    assert mood_from_daemon(status(), now=NIGHT)[0] == "asleep"
    assert mood_from_daemon(status(patience=0.1), now=DAY)[0] == "irritated"
    assert mood_from_daemon(status(chaos=0.85), now=DAY)[0] == "uneasy"
    assert mood_from_daemon(status(intimacy=0.9), now=DAY)[0] == "delighted"
    s = status(); s["last_interaction"] = (DAY - timedelta(seconds=30)).isoformat()
    assert mood_from_daemon(s, now=DAY)[0] == "curious"
    s = status(); s["last_interaction"] = (DAY - timedelta(days=6)).isoformat()
    assert mood_from_daemon(s, now=DAY)[0] == "uneasy"      # lonely
    assert mood_from_daemon(status(), now=DAY, fx={"type": "shake"})[0] == "irritated"
    assert mood_from_daemon(status(), now=DAY, fx={"type": "glow"})[0] == "delighted"
    # /say reply shape uses daemon_state
    assert mood_from_daemon({"daemon_state": "sleeping", "stats": {}}, now=DAY)[0] == "asleep"


def test_aliases():
    assert normalize_mood("Happy") == "delighted"
    assert normalize_mood("nope") is None
