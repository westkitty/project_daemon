import aiosqlite
import json
import logging
from datetime import datetime
from pydantic import BaseModel
from .. import config

DB_PATH = config.DATA_DIR / "daemon.sqlite"

class TelemetryFrame(BaseModel):
    device_name: str
    battery_level: float
    is_charging: bool
    user_idle_time: int
    foreground_app: str

async def log_telemetry(frame: TelemetryFrame):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS telemetry_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                device_name TEXT,
                battery_level REAL,
                is_charging INTEGER,
                user_idle_time INTEGER,
                foreground_app TEXT
            )
        """)
        await db.execute(
            "INSERT INTO telemetry_log (timestamp, device_name, battery_level, is_charging, user_idle_time, foreground_app) VALUES (?, ?, ?, ?, ?, ?)",
            (datetime.now().isoformat(), frame.device_name, frame.battery_level, 1 if frame.is_charging else 0, frame.user_idle_time, frame.foreground_app)
        )
        await db.commit()
        logging.info(f"Telemetry logged for {frame.device_name}")
