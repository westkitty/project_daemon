import os
from pathlib import Path

# Paths
BASE_DIR = Path("/Users/andrew/Desktop/Anti_grav/project_daemon")
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

# Ensure directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# Server Config
PORT = 8666
HOST = "0.0.0.0"  # LAN access enabled

# LLM Config
OLLAMA_URL = "http://localhost:11434"
OLLAMA_MODEL = "llama3"  # Default model

# Daemon Invariants
SLEEP_WINDOW = (2, 8)  # 02:00 to 08:00

# Feature Flags
ENABLE_TELEMETRY = True
ENABLE_FX = True

# Security
LAN_ONLY = True
