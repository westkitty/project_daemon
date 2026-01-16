# DAEMON Security & LAN-Only Enforcement

## Core Constraints
- **NO WAN traffic**: The runtime must not reach outside the local network.
- **Local Inference**: Ollama must be reachable only at `http://localhost:11434`.
- **API Guard**: Custom httpx wrapper to reject non-localhost URLs.

## Hardening Options
- **PF Rules (macOS)**: Optional rules to block all outgoing traffic from the server process.
- **Environment Variables**: `OLLAMA_HOST=127.0.0.1` should be set to ensure Ollama doesn't bind to external interfaces unless required for internal LAN access (though here it's on localhost only for the server).

## Enforcement Notes
- All code uses `localhost` for Ollama.
- No third-party API clients (OpenAI, Anthropic, etc.) are included in `requirements.txt`.
