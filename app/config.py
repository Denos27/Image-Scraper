"""Configuration via environment variables (.env supported)."""
from __future__ import annotations

import os

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def getenv(name: str, default: str = "") -> str:
    return os.getenv(name, default)


PORT = int(getenv("PORT", "8000"))

# --- Vision provider selection -------------------------------------------------
# "auto" tries every configured provider in order and falls back to result #1.
VISION_PROVIDER = getenv("VISION_PROVIDER", "auto").strip().lower() or "auto"
VISION_TIMEOUT = float(getenv("VISION_TIMEOUT", "60"))
VISION_MAX_IMAGES = int(getenv("VISION_MAX_IMAGES", "8"))
VISION_IMAGE_MAX_MB = int(getenv("VISION_IMAGE_MAX_MB", "2"))

# --- OpenAI --------------------------------------------------------------------
OPENAI_BASE_URL = getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
OPENAI_API_KEY = getenv("OPENAI_API_KEY", "")
OPENAI_VISION_MODEL = getenv("OPENAI_VISION_MODEL", "gpt-4o-mini")

# --- Anthropic (Claude) --------------------------------------------------------
ANTHROPIC_BASE_URL = getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
ANTHROPIC_API_KEY = getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_VISION_MODEL = getenv("ANTHROPIC_VISION_MODEL", "claude-haiku-4-5")

# --- Google Gemini -------------------------------------------------------------
GEMINI_BASE_URL = getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
GEMINI_API_KEY = getenv("GEMINI_API_KEY", "") or getenv("GOOGLE_API_KEY", "")
GEMINI_VISION_MODEL = getenv("GEMINI_VISION_MODEL", "gemini-2.5-flash")

# --- Ollama (local, keyless by default) ----------------------------------------
OLLAMA_BASE_URL = getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_API_KEY = getenv("OLLAMA_API_KEY", "")
OLLAMA_VISION_MODEL = getenv("OLLAMA_VISION_MODEL", "llava")

# --- OpenCode Zen (Console inference gateway) ----------------------------------
OPENCODE_ZEN_BASE_URL = getenv("OPENCODE_ZEN_BASE_URL", "https://opencode.ai/inference/openai/v1").rstrip("/")
OPENCODE_ZEN_API_KEY = getenv("OPENCODE_ZEN_API_KEY", "") or getenv("OPENCODE_API_KEY", "")
OPENCODE_ZEN_VISION_MODEL = getenv("OPENCODE_ZEN_VISION_MODEL", "glm-5.3-flash")

# --- OpenCode Go (subscription gateway) ----------------------------------------
OPENCODE_GO_BASE_URL = getenv("OPENCODE_GO_BASE_URL", "https://opencode.ai/inference/go/openai/v1").rstrip("/")
OPENCODE_GO_API_KEY = getenv("OPENCODE_GO_API_KEY", "") or getenv("OPENCODE_API_KEY", "")
OPENCODE_GO_VISION_MODEL = getenv("OPENCODE_GO_VISION_MODEL", "glm-5.3-flash")

# --- Any other OpenAI-compatible endpoint --------------------------------------
OPENAI_COMPATIBLE_BASE_URL = getenv("OPENAI_COMPATIBLE_BASE_URL", "").rstrip("/")
OPENAI_COMPATIBLE_API_KEY = getenv("OPENAI_COMPATIBLE_API_KEY", "")
OPENAI_COMPATIBLE_MODEL = getenv("OPENAI_COMPATIBLE_MODEL", "auto") or "auto"

# --- FreeLLMAPI (kept for backward compatibility, OpenAI-compatible) ------------
FREELLMAPI_BASE_URL = getenv("FREELLMAPI_BASE_URL", "http://localhost:3001/v1").rstrip("/")
FREELLMAPI_API_KEY = getenv("FREELLMAPI_API_KEY", "")
FREELLMAPI_VISION_MODEL = getenv("FREELLMAPI_VISION_MODEL", "auto") or "auto"

CACHE_TTL = int(getenv("CACHE_TTL", "3600"))
MAX_DOWNLOAD_MB = int(getenv("MAX_DOWNLOAD_MB", "15"))

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)
