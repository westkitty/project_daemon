import httpx
import logging
from typing import AsyncGenerator, Dict, Any
from server import config

class OllamaClient:
    def __init__(self, base_url: str = config.OLLAMA_URL):
        # LAN-only Enforcement: Ensure base_url is localhost
        if not any(x in base_url for x in ["localhost", "127.0.0.1"]):
            raise ValueError(f"Security Violation: Ollama client restricted to localhost. Attempted: {base_url}")
        self.base_url = base_url

    async def generate_response(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": config.OLLAMA_MODEL,
            "prompt": user_prompt,
            "system": system_prompt,
            "stream": False
        }
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                return response.json().get("response", "")
            except Exception as e:
                logging.error(f"Ollama generation failed: {e}")
                return "[The connection to the core is flickering. I am silent.]"

    async def stream_response(self, system_prompt: str, user_prompt: str) -> AsyncGenerator[str, None]:
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": config.OLLAMA_MODEL,
            "prompt": user_prompt,
            "system": system_prompt,
            "stream": True
        }
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                async with client.stream("POST", url, json=payload) as response:
                    async for line in response.aiter_lines():
                        if line:
                            data = httpx.json.loads(line)
                            yield data.get("response", "")
                            if data.get("done"):
                                break
            except Exception as e:
                logging.error(f"Ollama streaming failed: {e}")
                yield "[Static...]"

ollama_client = OllamaClient()
