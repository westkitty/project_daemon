# DAEMON MVP Phase-by-Phase Plan

## PHASE 0 — Bootstrap
- [ ] Create directory structure + docs/
- [ ] Initialize Git + .gitignore
- [ ] Python venv + requirements.txt
- [ ] Verify Ollama availability (using `llama3` or similar lightweight model)

## PHASE 1 — Minimal Vertical Slice
- [ ] Config settings
- [ ] State management (daemon.json)
- [ ] Prompts engine
- [ ] Ollama local client
- [ ] REST API (/prism, /status, /say)
- [ ] WebSocket server
- [ ] Minimal Godot client (sprite + overlay + call here)

## PHASE 2 — SQLite Short-Term Memory
- [ ] SQLite WAL schema
- [ ] Conversation logging
- [ ] Context injection into prompts

## PHASE 3 — ChromaDB Long-Term Memory
- [ ] Embedded Chroma setup
- [ ] Memory storage & retrieval heuristics
- [ ] Emotional texture scoring

## PHASE 4 — Personality Layer
- [ ] Circadian rhythms (Sleep schedule)
- [ ] Drift (engagement-based stats change)
- [ ] Loneliness (downtime-based state)

## PHASE 5 — Telemetry + FX
- [ ] Telemetry logging
- [ ] FX trigger generation
- [ ] Godot FX rendering (Shaders, Screen shake)

## PHASE 6 — Discovery + Deployment
- [ ] mDNS/Bonjour advertisement
- [ ] `deploy_to_bigmac.sh` script
- [ ] Big Mac LaunchAgent setup

## PHASE 7 — Hardening
- [ ] Pytest coverage
- [ ] LAN-only enforcement check
