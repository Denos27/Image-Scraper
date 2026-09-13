"""Configuration via variables d'environnement (.env supporté)."""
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
