import chromadb
import uuid
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from server import config

CHROMA_PATH = str(config.DATA_DIR / "chroma")

class LongTermMemory:
    def __init__(self, persist_directory=CHROMA_PATH):
        self.client = chromadb.PersistentClient(path=persist_directory)
        self.collection = self.client.get_or_create_collection(name="daemon_memories")

    def add_memory(self, content: str, sentiment: str, sentiment_score: float, importance: float = 0.5, tags: List[str] = None):
        if not tags: tags = []
        memory_id = str(uuid.uuid4())
        self.collection.add(
            documents=[content],
            metadatas=[{
                "timestamp": datetime.now().isoformat(),
                "sentiment": sentiment,
                "sentiment_score": sentiment_score,
                "importance": importance,
                "tags": ",".join(tags),
                "source": "server_core"
            }],
            ids=[memory_id]
        )
        logging.info(f"Long-term memory added: {memory_id}")

    def query_memories(self, query_text: str, n_results: int = 3) -> List[Dict[str, Any]]:
        results = self.collection.query(
            query_texts=[query_text],
            n_results=n_results
        )
        
        memories = []
        if results["documents"]:
            for i in range(len(results["documents"][0])):
                memories.append({
                    "content": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i]
                })
        return memories

    def get_emotional_texture(self, text: str) -> Dict[str, Any]:
        # MVP: Simple keyword-based sentiment (local only)
        # In a real scenario, this would be a small local transformer or rule-based engine.
        positive_keywords = ["love", "happy", "good", "great", "friend", "trusted"]
        negative_keywords = ["hate", "kill", "die", "bad", "angry", "enemy", "delete"]
        
        text_lower = text.lower()
        score = 0.0
        for word in positive_keywords:
            if word in text_lower: score += 0.2
        for word in negative_keywords:
            if word in text_lower: score -= 0.3
            
        score = max(-1.0, min(1.0, score))
        sentiment = "neutral"
        if score > 0.3: sentiment = "positive"
        elif score < -0.3: sentiment = "negative"
        
        return {"sentiment": sentiment, "score": score}

long_term_memory = LongTermMemory()
