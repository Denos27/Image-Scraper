"""Google Images on a best-effort basis (no key, often anti-bot -> graceful fallback)."""
from __future__ import annotations

import re

import httpx

from app.config import USER_AGENT
from app.models import ImageResult

_OU_RE = re.compile(r'"ou":"(https?://[^"]+)"')
_TU_RE = re.compile(r'"tu":"(https?://[^"]+)"')
_PT_RE = re.compile(r'"pt":"(.*?)"')
_RU_RE = re.compile(r'"ru":"(https?://[^"]+)"')


async def search_google(query: str, limit: int = 8, safe: str = "moderate") -> list[ImageResult]:
    safe_param = {"off": "off", "moderate": "active", "strict": "active"}.get(safe, "active")
    params = {"tbm": "isch", "q": query, "hl": "fr", "safe": safe_param}
    headers = {
        "User-Agent": USER_AGENT,
        "Accept-Language": "fr-FR,fr;q=0.9",
        "Referer": "https://www.google.com/",
    }
    async with httpx.AsyncClient(headers=headers, timeout=15.0, follow_redirects=True) as client:
        r = await client.get("https://www.google.com/search", params=params)
        if r.status_code in (429, 503):
            return []  # blocked -> the orchestrator falls back to the other sources
        r.raise_for_status()
        text = r.text
    ous = _OU_RE.findall(text)
    tus = _TU_RE.findall(text)
    pts = _PT_RE.findall(text)
    rus = _RU_RE.findall(text)
    out: list[ImageResult] = []
    for i, ou in enumerate(ous[:limit]):
        out.append(
            ImageResult(
                title=pts[i] if i < len(pts) else "",
                image_url=ou,
                thumbnail_url=tus[i] if i < len(tus) else "",
                page_url=rus[i] if i < len(rus) else "",
                source="google",
            )
        )
    return out
