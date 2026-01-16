import aiosqlite
import json
import logging
from datetime import datetime
from typing import List, Dict, Any
from server import config

DB_PATH = config.DATA_DIR / "daemon.sqlite"

class ShortTermMemory:
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path

    async def initialize(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA journal_mode=WAL")
            await db.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT,
                    role TEXT,
                    content TEXT,
                    device_name TEXT,
                    sentiment_score REAL
                )
            """)
            await db.commit()
            logging.info("Short-term memory initialized (SQLite WAL).")

    async def add_turn(self, role: str, content: str, device_name: str, sentiment_score: float = 0.0):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO conversations (timestamp, role, content, device_name, sentiment_score) VALUES (?, ?, ?, ?, ?)",
                (datetime.now().isoformat(), role, content, device_name, sentiment_score)
            )
            await db.commit()

    async def get_recent_context(self, limit: int = 10) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT role, content FROM conversations ORDER BY id DESC LIMIT ?",
                (limit,)
            ) as cursor:
                rows = await cursor.fetchall()
                # Return in chronological order
                return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

    async def get_context_string(self, limit: int = 10) -> str:
        history = await self.get_recent_context(limit)
        return "\n".join([f"{h['role'].capitalize()}: {h['content']}" for h in history])

    async def prune(self, max_entries: int = 1000):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "DELETE FROM conversations WHERE id IN (SELECT id FROM conversations ORDER BY id DESC LIMIT -1 OFFSET ?)",
                (max_entries,)
            )
            await db.commit()

short_term_memory = ShortTermMemory()
