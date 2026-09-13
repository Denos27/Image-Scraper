"""Scraper DuckDuckGo Images (sans clé, endpoint i.js public)."""
from __future__ import annotations

import re

import httpx

from app.config import USER_AGENT
from app.models import ImageResult

_VQD_RE = re.compile(r"vqd\s*=\s*['\"]([^'\"]+)['\"]")


def _safe_params(safe: str) -> dict:
    # p: -1 = off, 1 = moderate, 2 = strict (comportement observé de i.js)
    return {"p": {"off": "-1", "moderate": "1", "strict": "2"}.get(safe, "1")}


async def search_duckduckgo(query: str, limit: int = 8, safe: str = "moderate") -> list[ImageResult]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
        "Referer": "https://duckduckgo.com/",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "same-origin",
    }
    async with httpx.AsyncClient(headers=headers, timeout=15.0, follow_redirects=True) as client:
        # 1) page HTML pour récupérer le token vqd
        r = await client.get("https://duckduckgo.com/", params={"q": query, "iax": "images", "ia": "images"})
        m = _VQD_RE.search(r.text)
        if not m:
            return []
        vqd = m.group(1)
        # 2) API images
        params = {
            "l": "fr-fr",
            "o": "json",
            "q": query,
            "vqd": vqd,
            "f": ",,,,,",
            "v7exp": "a",
            **_safe_params(safe),
        }
        r2 = await client.get(
            "https://duckduckgo.com/i.js",
            params=params,
            headers={
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "X-Requested-With": "XMLHttpRequest",
                "Referer": f"https://duckduckgo.com/?q={query}&iax=images&ia=images",
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-origin",
            },
        )
        if r2.status_code == 403:
            return []  # anti-bot DDG (fréquent depuis un serveur) -> fallback autres sources
        r2.raise_for_status()
        data = r2.json()
        out: list[ImageResult] = []
        for item in data.get("results", [])[:limit]:
            url = item.get("image", "")
            if not url:
                continue
            out.append(
                ImageResult(
                    title=item.get("title", ""),
                    image_url=url,
                    thumbnail_url=item.get("thumbnail", ""),
                    page_url=item.get("url", ""),
                    source=item.get("source", "duckduckgo"),
                    width=item.get("width"),
                    height=item.get("height"),
                )
            )
        return out
