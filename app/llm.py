"""Pluggable LLM. Mock provider works with no keys and is deterministic.
Real providers (Gemini/OpenAI/Groq) are swappable via LLM_PROVIDER +
LLM_API_KEY env vars and use httpx; they are never called by default.
"""
import httpx
from .config import LLM_PROVIDER, LLM_API_KEY, LLM_MODEL

class MockLLM:
    def complete(self, system: str, user: str) -> dict:
        # Mock: echo a structured reply; the agent logic (app/agent.py) does
        # intent/tool decisions deterministically so evals are reproducible.
        words = len((system + " " + user).split())
        return {"text": f"[mock:{LLM_MODEL}] {user[:120]}", "tokens": words, "provider": "mock"}

class HttpLLM:
    """Minimal OpenAI-compatible chat client (OpenAI/Groq/Gemini-compatible endpoints)."""
    ENDPOINTS = {
        "openai": "https://api.openai.com/v1/chat/completions",
        "groq": "https://api.groq.com/openai/v1/chat/completions",
        "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    }
    def __init__(self, provider: str):
        if not LLM_API_KEY:
            raise ValueError(f"LLM_API_KEY is required for provider {provider}")
        self.provider = provider
        self.url = self.ENDPOINTS[provider]
    def complete(self, system: str, user: str) -> dict:
        r = httpx.post(self.url, headers={"Authorization": f"Bearer {LLM_API_KEY}"},
                       json={"model": LLM_MODEL, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}, timeout=30)
        r.raise_for_status()
        data = r.json()
        choice = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return {"text": choice, "tokens": usage.get("total_tokens", 0), "provider": self.provider}

def get_llm():
    if LLM_PROVIDER == "mock":
        return MockLLM()
    if LLM_PROVIDER in HttpLLM.ENDPOINTS:
        return HttpLLM(LLM_PROVIDER)
    raise ValueError(f"Unknown LLM_PROVIDER: {LLM_PROVIDER}")

# STT/TTS: mock only by default. Real providers plug in here the same way.
def mock_transcribe(audio_bytes: bytes, filename: str = "") -> str:
    if filename.endswith(".txt"):
        return audio_bytes.decode("utf-8", errors="ignore").strip()
    return "[mock STT] audio received — no transcript available in mock mode; use text mode or a .txt transcript file."

def mock_synthesize(text: str) -> bytes:
    return f"[mock TTS] {text}".encode()
