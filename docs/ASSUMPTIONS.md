# DAEMON MVP Assumptions

1. **Ollama Model**: Assuming `llama3:8b` or `phi3:mini` (3.8B) for initial testing. Lightweight enough for M1 but capable of following "Anti-Assistant" instructions.
2. **Godot Assets**: Using placeholder colored rectangles or simple pixel art for initial sprites.
3. **Sentiment Analysis**: Using a basic keyword/rule-based approach for "emotional texture" scores to avoid external API calls or heavy local models.
4. **Network**: Assuming the server and client will always be on the same subnet for mDNS to work reliably.
5. **Sleep**: Daemon will remain responsive but "brief/muted" during sleep hours.
6. **Persistence**: SQLite and ChromaDB will handle local persistence without cloud sync.
