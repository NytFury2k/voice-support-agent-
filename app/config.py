"""Config: no secrets here. Real providers are opt-in via env vars."""
import os

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "mock")  # mock | gemini | openai | groq
LLM_API_KEY = os.getenv("LLM_API_KEY", "")  # never commit; set in env only
LLM_MODEL = os.getenv("LLM_MODEL", "mock-1")
STT_PROVIDER = os.getenv("STT_PROVIDER", "mock")
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "mock")
DB_PATH = os.getenv("DB_PATH", "data/voice_support.db")
HIGH_VALUE_THRESHOLD = float(os.getenv("HIGH_VALUE_THRESHOLD", "5000"))
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.6"))
