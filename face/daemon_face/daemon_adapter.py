"""Adapter that connects the face to a running DAEMON server.

It uses only DAEMON's existing public endpoints (no changes to DAEMON needed):

* ``GET  {daemon}/status``           polled every few seconds -> mood
* ``WS   {daemon}/ws?device_name=…``  ``fx_trigger`` events      -> short mood flashes
* ``POST {daemon}/say``              used by the face's ``/api/ask``: DAEMON's
  reply is spoken aloud and its returned stats set the mood.

By default the DAEMON URL must be loopback. DAEMON was designed to also run on
another Mac on the LAN ("Big Mac"), so ``allow_lan=True`` additionally accepts
private-network addresses. Public internet addresses are always refused.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import socket
import time
from typing import Any, Awaitable, Callable, Dict, Optional
from urllib.parse import urlparse

from .moods import mood_from_daemon

log = logging.getLogger("daemon_face.adapter")

MoodCallback = Callable[[str, str, Dict[str, Any]], Awaitable[None]]


def check_daemon_url(url: str, allow_lan: bool = False) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"DAEMON URL must be http(s)://host:port, got {url!r}")
    host = parsed.hostname
    try:
        addrs = {ai[4][0] for ai in socket.getaddrinfo(host, None)}
    except socket.gaierror as exc:
        raise ValueError(f"cannot resolve DAEMON host {host!r}: {exc}") from exc
    for a in addrs:
        ip = ipaddress.ip_address(a.split("%")[0])
        if ip.is_loopback:
            continue
        if allow_lan and ip.is_private:
            continue
        raise ValueError(
            f"DAEMON host {host} resolves to {ip}, which is not loopback"
            + ("" if allow_lan else " (use --allow-lan-daemon for a LAN DAEMON)")
            + "; refusing so the face never talks to the internet.")
    return url.rstrip("/")


class DaemonAdapter:
    def __init__(self, base_url: str, on_mood: MoodCallback, poll_s: float = 3.0,
                 device_name: str = "daemon-face", allow_lan: bool = False,
                 sleep_window=(2, 8)):
        self.base_url = check_daemon_url(base_url, allow_lan)
        self.on_mood = on_mood
        self.poll_s = poll_s
        self.device_name = device_name
        self.sleep_window = sleep_window
        self.connected = False
        self.last_status: Optional[Dict[str, Any]] = None
        self.last_error: Optional[str] = None
        self._fx: Optional[Dict[str, Any]] = None
        self._fx_until = 0.0
        self._last_mood: Optional[str] = None
        self._tasks = []

    # -- lifecycle -----------------------------------------------------------
    def start(self):
        loop = asyncio.get_running_loop()
        self._tasks = [loop.create_task(self._poll_loop()), loop.create_task(self._ws_loop())]

    async def stop(self):
        for t in self._tasks:
            t.cancel()

    def info(self) -> Dict[str, Any]:
        return {"url": self.base_url, "connected": self.connected,
                "last_error": self.last_error,
                "name": (self.last_status or {}).get("name"),
                "state": (self.last_status or {}).get("state"),
                "stats": (self.last_status or {}).get("stats")}

    # -- mood ----------------------------------------------------------------
    async def _emit(self, status: Dict[str, Any], force: bool = False):
        fx = self._fx if time.monotonic() < self._fx_until else None
        mood, reason = mood_from_daemon(status, fx=fx, sleep_window=self.sleep_window)
        if force or mood != self._last_mood:
            self._last_mood = mood
            await self.on_mood(mood, "daemon: " + reason, status)

    async def _poll_loop(self):
        import httpx
        async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
            while True:
                try:
                    r = await client.get(self.base_url + "/status")
                    r.raise_for_status()
                    self.last_status = r.json()
                    if not self.connected:
                        log.info("Connected to DAEMON at %s", self.base_url)
                    self.connected = True
                    self.last_error = None
                    await self._emit(self.last_status)
                except Exception as exc:
                    if self.connected or self.last_error is None:
                        log.warning("DAEMON not reachable at %s: %s", self.base_url, exc)
                    self.connected = False
                    self.last_error = str(exc)
                await asyncio.sleep(self.poll_s)

    async def _ws_loop(self):
        import websockets
        ws_url = self.base_url.replace("http", "ws", 1) + f"/ws?device_name={self.device_name}"
        while True:
            try:
                async with websockets.connect(ws_url, open_timeout=5) as ws:
                    async for raw in ws:
                        msg = json.loads(raw)
                        if msg.get("type") == "fx_trigger" and msg.get("fx"):
                            self._fx = msg["fx"]
                            self._fx_until = time.monotonic() + 6.0
                            await self._emit(self.last_status or {}, force=True)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.debug("DAEMON websocket unavailable: %s", exc)
            await asyncio.sleep(5.0)

    # -- talking -------------------------------------------------------------
    async def say(self, message: str) -> Dict[str, Any]:
        """Forward a message to DAEMON's /say; returns its JSON reply."""
        import httpx
        async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
            r = await client.post(self.base_url + "/say",
                                  json={"message": message, "device_name": self.device_name})
            r.raise_for_status()
            return r.json()
