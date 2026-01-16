# DAEMON Operations Guide

## Prerequisites
- macOS Sequoia (Dev) / macOS Tahoe (Server)
- [Ollama](https://ollama.com/) installed and running.
- Godot 4.3+ for client development.
- Python 3.10+

## Local Setup
1. **Ollama Model**: `ollama pull llama3`
2. **Server**:
   ```bash
   cd server
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python main.py
   ```
3. **Client**:
   - Open `client/project.godot` in Godot Engine.
   - Run the project (F5).

## Deploy to Big Mac
1. Run `./scripts/deploy_to_bigmac.sh`.
2. Ensure Ollama is running on Big Mac.
