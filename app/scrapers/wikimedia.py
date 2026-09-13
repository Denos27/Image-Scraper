"""Wikimedia Commons (API officielle, sans clé, images libres de droits)."""
from __future__ import annotations

import httpx

from app.config import USER_AGENT
from app.models import ImageResult

API = "https://commons.wikimedia.org/w/api.php"


async def search_wikimedia(query: str, limit: int = 8, safe: str = "moderate") -> list[ImageResult]:
    _ = safe  # pas de contenu adulte paramétrable ici
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": 6,  # File:
        "gsrlimit": min(max(limit, 1), 50),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": 320,
    }
    headers = {"User-Agent": USER_AGENT}
    async with httpx.AsyncClient(headers=headers, timeout=15.0) as client:
        r = await client.get(API, params=params)
        r.raise_for_status()
        data = r.json()
    pages = (data.get("query") or {}).get("pages") or {}
    out: list[ImageResult] = []
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        url = info.get("url", "")
        if not url or not str(info.get("mime", "")).startswith("image/"):
            continue
        title = page.get("title", "").replace("File:", "")
        out.append(
            ImageResult(
                title=title,
                image_url=url,
                thumbnail_url=info.get("thumburl", ""),
                page_url=f"https://commons.wikimedia.org/wiki/{page.get('title', '').replace(' ', '_')}",
                source="wikimedia",
                width=info.get("width"),
                height=info.get("height"),
            )
        )
        if len(out) >= limit:
            break
    return out
