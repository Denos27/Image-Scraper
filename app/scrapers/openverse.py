"""Openverse (API publique WordPress, sans clé en anonyme, images sous licence libre).

Docs : https://api.openverse.org/v1/images/ — limite anonyme ~100 req/jour.
Best-effort : timeouts et 429 gérés gracieusement (retourne []).
"""
from __future__ import annotations

import httpx

from app.config import USER_AGENT
from app.models import ImageResult


async def search_openverse(query: str, limit: int = 8, safe: str = "moderate") -> list[ImageResult]:
    # mature=true exclut les contenus sensibles ; équivalent "strict"
    params = {
        "q": query,
        "page_size": min(max(limit, 1), 50),
        "filter_dead": "true",
        "mature": "true" if safe == "strict" else "false",
    }
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    async with httpx.AsyncClient(headers=headers, timeout=25.0) as client:
        r = await client.get("https://api.openverse.org/v1/images/", params=params)
        if r.status_code in (429, 500, 502, 503):
            return []
        r.raise_for_status()
        data = r.json()
    out: list[ImageResult] = []
    for item in (data.get("results") or [])[:limit]:
        url = item.get("url", "")
        if not url:
            continue
        out.append(
            ImageResult(
                title=item.get("title", ""),
                image_url=url,
                thumbnail_url=item.get("thumbnail", "") or "",
                page_url=item.get("foreign_landing_url", "") or "",
                source="openverse",
                width=item.get("width"),
                height=item.get("height"),
            )
        )
    return out
