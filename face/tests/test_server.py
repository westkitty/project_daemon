import asyncio
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient

from daemon_face.server import create_app, require_loopback, DEFAULT_VOICE
from daemon_face.daemon_adapter import check_daemon_url

HAS_VOICE = Path(DEFAULT_VOICE).exists()
LOCAL = {"base_url": "http://127.0.0.1"}


def client(**kw):
    kw.setdefault("sleep_window", None)   # tests must not depend on the wall clock
    return TestClient(create_app(**kw), **LOCAL)


def test_refuses_non_loopback_bind():
    with pytest.raises(SystemExit):
        require_loopback("0.0.0.0")
    with pytest.raises(SystemExit):
        require_loopback("192.168.1.5")
    assert require_loopback("127.0.0.1") == "127.0.0.1"


def test_rejects_foreign_host_and_cross_origin():
    with client() as c:
        assert c.get("/api/health").status_code == 200
        assert c.get("/api/health", headers={"host": "evil.example"}).status_code == 403
        r = c.post("/api/mood", json={"mood": "calm"}, headers={"origin": "https://evil.example"})
        assert r.status_code == 403


@pytest.mark.skipif(not HAS_VOICE, reason="Piper voice not downloaded")
def test_speak_returns_audio_and_aligned_cues():
    with client() as c:
        with c.websocket_connect("/ws", headers={"host": "127.0.0.1:8777"}) as ws:
            assert ws.receive_json()["type"] == "state"
            r = c.post("/api/speak", json={"text": "Maybe we should both be quiet.", "mood": "uneasy"})
            assert r.status_code == 200
            msg = r.json()
            assert msg["engine"] == "piper" and msg["mood"] == "uneasy"
            end = msg["cues"][-1]["t"] + msg["cues"][-1]["dur"]
            assert abs(end - msg["duration"]) < 0.002
            assert any(c["v"] == "MBP" for c in msg["cues"])      # "Maybe", "be"
            wav = c.get(msg["audio_url"])
            assert wav.status_code == 200 and wav.content[:4] == b"RIFF"
            pushed = ws.receive_json()
            while pushed["type"] != "speak":
                pushed = ws.receive_json()
            assert pushed["id"] == msg["id"]


def test_silent_fallback_without_voice(tmp_path):
    with client(voice=tmp_path / "missing.onnx") as c:
        msg = c.post("/api/speak", json={"text": "No voice installed."}).json()
        assert msg["audio_url"] is None and msg["cues"]


def test_mood_from_daemon_state_payload():
    with client() as c:
        r = c.post("/api/mood", json={"state": "idle", "stats": {"patience": 0.05}})
        assert r.json()["mood"] == "irritated"
        assert c.post("/api/mood", json={"mood": "furious"}).status_code == 422


def test_daemon_url_must_be_local():
    assert check_daemon_url("http://127.0.0.1:8666/") == "http://127.0.0.1:8666"
    with pytest.raises(ValueError):
        check_daemon_url("http://8.8.8.8:8666")
    with pytest.raises(ValueError):
        check_daemon_url("http://192.168.1.20:8666")
    assert check_daemon_url("http://192.168.1.20:8666", allow_lan=True)


# ---- adapter against a stand-in DAEMON that mirrors project_daemon's API shapes ----
def fake_daemon():
    app = FastAPI()
    app.state.status = {"name": "DAEMON", "state": "idle", "location": "server_core",
                        "stats": {"patience": 0.5, "autonomy": 0.5, "intimacy": 0.1, "chaos": 0.2},
                        "last_interaction": "2020-01-01T00:00:00", "total_interactions": 0}

    @app.get("/status")
    async def status():
        return app.state.status

    @app.post("/say")
    async def say(body: dict):
        return {"response": "I heard you, " + body["device_name"] + ".", "daemon_state": "idle",
                "stats": {"patience": 0.5, "autonomy": 0.5, "intimacy": 0.95, "chaos": 0.2}}

    @app.websocket("/ws")
    async def ws(websocket: WebSocket, device_name: str = "unknown"):
        await websocket.accept()
        await asyncio.sleep(0.5)
        await websocket.send_json({"type": "fx_trigger", "fx": {"type": "shake", "intensity": 0.5}})
        try:
            while True:
                await websocket.receive_text()
        except Exception:
            pass
    return app


def test_adapter_follows_daemon():
    dapp = fake_daemon()
    cfg = uvicorn.Config(dapp, host="127.0.0.1", port=18666, log_level="warning")
    server = uvicorn.Server(cfg)
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(50):
        if server.started:
            break
        time.sleep(0.1)
    try:
        with client(daemon_url="http://127.0.0.1:18666") as c:
            moods_seen = []
            with c.websocket_connect("/ws", headers={"host": "127.0.0.1:8777"}) as ws:
                deadline = time.time() + 10
                while time.time() < deadline and "irritated" not in moods_seen:
                    m = ws.receive_json()
                    if m["type"] == "mood":
                        moods_seen.append(m["mood"])
            # last_interaction years ago -> lonely -> uneasy, then the fx "shake" -> irritated
            assert "uneasy" in moods_seen and "irritated" in moods_seen
            assert c.get("/api/state").json()["daemon"]["connected"] is True
            r = c.post("/api/ask", json={"message": "hello"}).json()
            assert r["daemon"]["response"].startswith("I heard you")
            assert r["speak"]["mood"] == "delighted"
    finally:
        server.should_exit = True
        th.join(timeout=5)


def test_websocket_refuses_foreign_origin():
    from starlette.websockets import WebSocketDisconnect
    with client() as c:
        with pytest.raises(WebSocketDisconnect):
            with c.websocket_connect("/ws", headers={"host": "127.0.0.1:8777", "origin": "https://evil.example"}):
                pass
