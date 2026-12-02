"""Local HTTP + WebSocket API for the DAEMON face. Binds to loopback only.

Run:  python -m daemon_face --voice voices/en_US-lessac-medium.onnx
Then open http://127.0.0.1:8777/
"""
from __future__ import annotations

import argparse
import asyncio
import ipaddress
import itertools
import logging
import os
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional, Set

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .demo import DEMO_SCRIPT
from .moods import MOODS, mood_from_daemon, normalize_mood
from .tts import PiperEngine

log = logging.getLogger("daemon_face")

HERE = Path(__file__).resolve().parent
WEB_DIR = HERE.parent / "web"
DEFAULT_VOICE = HERE.parent / "voices" / "en_US-lessac-medium.onnx"
LOOPBACK_NAMES = {"127.0.0.1", "localhost", "::1"}
MAX_TEXT = 1000


def require_loopback(host: str) -> str:
    if host in LOOPBACK_NAMES:
        return host
    try:
        if ipaddress.ip_address(host).is_loopback:
            return host
    except ValueError:
        pass
    raise SystemExit(f"Refusing to bind to {host!r}: the face API listens on localhost only.")


# ---------------------------------------------------------------- models ---
class SpeakIn(BaseModel):
    text: str
    mood: Optional[str] = None
    state: Optional[str] = None           # a DAEMON-style state string
    stats: Optional[Dict[str, float]] = None


class MoodIn(BaseModel):
    mood: Optional[str] = None
    state: Optional[str] = None
    stats: Optional[Dict[str, float]] = None
    last_interaction: Optional[str] = None


class ThinkIn(BaseModel):
    on: bool = True


class AskIn(BaseModel):
    message: str


class DemoIn(BaseModel):
    loop: bool = False


# ------------------------------------------------------------------ hub ----
class Hub:
    def __init__(self, engine: PiperEngine):
        self.engine = engine
        self.clients: Set[WebSocket] = set()
        self.mood = "calm"
        self.mood_reason = "startup"
        self.thinking = False
        self.audio: "OrderedDict[str, bytes]" = OrderedDict()
        self._ids = itertools.count(1)
        self.adapter = None
        self.demo_task: Optional[asyncio.Task] = None

    async def broadcast(self, msg: Dict[str, Any]):
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_json(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    def snapshot(self) -> Dict[str, Any]:
        return {"type": "state", "mood": self.mood, "reason": self.mood_reason,
                "thinking": self.thinking, "moods": list(MOODS),
                "tts": {"engine": "piper" if self.engine.available else "text-estimate",
                        "available": self.engine.available, "error": self.engine.error,
                        "voice": self.engine.voice_path.name if self.engine.voice_path else None},
                "daemon": self.adapter.info() if self.adapter else None}

    async def set_mood(self, mood: str, reason: str = "api", _status=None):
        self.mood, self.mood_reason = mood, reason
        await self.broadcast({"type": "mood", "mood": mood, "reason": reason})

    async def set_thinking(self, on: bool):
        self.thinking = on
        await self.broadcast({"type": "thinking", "on": on})

    async def speak(self, text: str, mood: Optional[str] = None) -> Dict[str, Any]:
        text = (text or "").strip()
        if not text:
            raise HTTPException(400, "text is empty")
        if len(text) > MAX_TEXT:
            raise HTTPException(413, f"text longer than {MAX_TEXT} characters")
        utt = await asyncio.to_thread(self.engine.synthesize, text)
        uid = f"u{next(self._ids)}"
        audio_url = None
        if utt.wav_bytes:
            self.audio[uid] = utt.wav_bytes
            while len(self.audio) > 32:
                self.audio.popitem(last=False)
            audio_url = f"/api/audio/{uid}.wav"
        if mood:
            self.mood, self.mood_reason = mood, "speak"
        msg = {"type": "speak", "id": uid, "text": text, "mood": mood or self.mood,
               "audio_url": audio_url, "duration": round(utt.duration, 4),
               "engine": utt.engine, "synth_seconds": round(utt.synth_seconds, 4),
               "cues": [c.to_dict() for c in utt.cues]}
        if self.thinking:
            await self.set_thinking(False)
        await self.broadcast(msg)
        return msg

    async def run_demo(self, loop: bool = False):
        while True:
            for line in DEMO_SCRIPT:
                await self.set_mood(line["mood"], "demo")
                await self.set_thinking(True)
                await asyncio.sleep(1.4)
                msg = await self.speak(line["text"], line["mood"])
                await asyncio.sleep(msg["duration"] + 1.6)
            await self.set_mood("calm", "demo finished")
            if not loop:
                return


# ------------------------------------------------------------------ app ----
def create_app(voice: Optional[Path] = DEFAULT_VOICE, daemon_url: Optional[str] = None,
               allow_lan_daemon: bool = False, demo_on_start: bool = False,
               length_scale: float = 1.0, sleep_window=(2, 8)) -> FastAPI:
    """sleep_window: DAEMON's sleep hours (server/config.py SLEEP_WINDOW); None disables."""
    sw = tuple(sleep_window) if sleep_window else (25, 26)  # (25, 26) never matches
    engine = PiperEngine(voice, length_scale=length_scale)
    hub = Hub(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if daemon_url:
            from .daemon_adapter import DaemonAdapter
            hub.adapter = DaemonAdapter(daemon_url, hub.set_mood, allow_lan=allow_lan_daemon,
                                        sleep_window=sw)
            hub.adapter.start()
        if demo_on_start:
            hub.demo_task = asyncio.create_task(hub.run_demo(loop=True))
        yield
        if hub.adapter:
            await hub.adapter.stop()
        if hub.demo_task:
            hub.demo_task.cancel()

    app = FastAPI(title="DAEMON Face", lifespan=lifespan, docs_url="/api/docs",
                  openapi_url="/api/openapi.json", redoc_url=None)
    app.state.hub = hub

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        # Defence against DNS-rebinding and drive-by requests from other web
        # pages: only accept loopback Host headers and same-origin browsers.
        host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
        if host not in LOOPBACK_NAMES:
            return JSONResponse({"detail": "localhost only"}, status_code=403)
        origin = request.headers.get("origin")
        if origin and request.method not in ("GET", "HEAD"):
            ohost = origin.split("://", 1)[-1].rsplit(":", 1)[0].strip("[]")
            if ohost not in LOOPBACK_NAMES:
                return JSONResponse({"detail": "cross-origin request refused"}, status_code=403)
        return await call_next(request)

    @app.get("/api/health")
    async def health():
        return {"ok": True, **hub.snapshot()}

    @app.get("/api/state")
    async def state():
        return hub.snapshot()

    @app.post("/api/speak")
    async def speak(body: SpeakIn):
        mood = normalize_mood(body.mood)
        if body.mood and not mood:
            raise HTTPException(422, f"unknown mood {body.mood!r}; use one of {MOODS}")
        if not mood and (body.state or body.stats):
            mood, _ = mood_from_daemon({"state": body.state, "stats": body.stats or {}}, sleep_window=sw)
        return await hub.speak(body.text, mood)

    @app.post("/api/mood")
    async def mood(body: MoodIn):
        m = normalize_mood(body.mood)
        if body.mood and not m:
            raise HTTPException(422, f"unknown mood {body.mood!r}; use one of {MOODS}")
        reason = "api"
        if not m:
            m, reason = mood_from_daemon({"state": body.state, "stats": body.stats or {},
                                          "last_interaction": body.last_interaction},
                                         sleep_window=sw)
        await hub.set_mood(m, reason)
        return {"mood": m, "reason": reason}

    @app.post("/api/thinking")
    async def thinking(body: ThinkIn):
        await hub.set_thinking(body.on)
        return {"thinking": body.on}

    @app.post("/api/demo")
    async def demo(body: DemoIn):
        if hub.demo_task and not hub.demo_task.done():
            hub.demo_task.cancel()
        hub.demo_task = asyncio.create_task(hub.run_demo(loop=body.loop))
        return {"demo": "started", "lines": len(DEMO_SCRIPT), "loop": body.loop}

    @app.post("/api/demo/stop")
    async def demo_stop():
        if hub.demo_task:
            hub.demo_task.cancel()
        return {"demo": "stopped"}

    @app.post("/api/ask")
    async def ask(body: AskIn):
        if not hub.adapter:
            raise HTTPException(409, "no DAEMON connected; start with --daemon-url")
        await hub.set_thinking(True)
        try:
            reply = await hub.adapter.say(body.message)
        except Exception as exc:
            await hub.set_thinking(False)
            raise HTTPException(502, f"DAEMON /say failed: {exc}")
        mood, _ = mood_from_daemon(reply, sleep_window=sw)
        msg = await hub.speak(reply.get("response", ""), mood)
        return {"daemon": reply, "speak": msg}

    @app.get("/api/audio/{uid}.wav")
    async def audio(uid: str):
        data = hub.audio.get(uid)
        if data is None:
            raise HTTPException(404, "audio expired or unknown")
        return Response(data, media_type="audio/wav")

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        host = (ws.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
        origin = ws.headers.get("origin")
        ohost = origin.split("://", 1)[-1].rsplit(":", 1)[0].strip("[]") if origin else None
        if host not in LOOPBACK_NAMES or (ohost and ohost not in LOOPBACK_NAMES):
            await ws.close(code=1008)
            return
        await ws.accept()
        hub.clients.add(ws)
        await ws.send_json(hub.snapshot())
        try:
            while True:
                msg = await ws.receive_json()
                kind = msg.get("type")
                try:
                    if kind == "speak":
                        await hub.speak(msg.get("text", ""), normalize_mood(msg.get("mood")))
                    elif kind == "mood" and normalize_mood(msg.get("mood")):
                        await hub.set_mood(normalize_mood(msg.get("mood")), "ws")
                    elif kind == "thinking":
                        await hub.set_thinking(bool(msg.get("on", True)))
                    elif kind == "ping":
                        await ws.send_json({"type": "pong"})
                except HTTPException as exc:
                    await ws.send_json({"type": "error", "detail": exc.detail})
        except WebSocketDisconnect:
            pass
        finally:
            hub.clients.discard(ws)

    @app.get("/")
    async def index():
        return FileResponse(WEB_DIR / "index.html")

    app.mount("/", StaticFiles(directory=WEB_DIR), name="web")
    return app


def main(argv=None):
    p = argparse.ArgumentParser(description="DAEMON face server (localhost only)")
    p.add_argument("--host", default="127.0.0.1", help="loopback address only")
    p.add_argument("--port", type=int, default=int(os.environ.get("DAEMON_FACE_PORT", 8777)))
    p.add_argument("--voice", type=Path, default=Path(os.environ.get("DAEMON_FACE_VOICE", DEFAULT_VOICE)))
    p.add_argument("--length-scale", type=float, default=1.0, help=">1 speaks slower")
    p.add_argument("--daemon-url", default=os.environ.get("DAEMON_URL"),
                   help="e.g. http://127.0.0.1:8666 to follow a running DAEMON")
    p.add_argument("--allow-lan-daemon", action="store_true",
                   help="allow a DAEMON on a private LAN address (never the internet)")
    p.add_argument("--sleep-window", default="2-8",
                   help="DAEMON sleep hours START-END (default 2-8, as in DAEMON config); 'off' to disable")
    p.add_argument("--demo", action="store_true", help="loop the scripted demo on start")
    p.add_argument("--log-level", default="info")
    a = p.parse_args(argv)
    host = require_loopback(a.host)
    logging.basicConfig(level=a.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    import uvicorn
    sw = None if a.sleep_window == "off" else tuple(int(x) for x in a.sleep_window.split("-"))
    app = create_app(a.voice, a.daemon_url, a.allow_lan_daemon, a.demo, a.length_scale, sw)
    uvicorn.run(app, host=host, port=a.port, log_level=a.log_level)


if __name__ == "__main__":
    main()
