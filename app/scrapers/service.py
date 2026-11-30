"""Multi-source orchestrator + TTL in-memory cache."""
from __future__ import annotations

import asyncio
import time

from app.config import CACHE_TTL
from app.models import ImageResult
from app.scrapers.bing import search_bing
from app.scrapers.duckduckgo import search_duckduckgo
from app.scrapers.google import search_google
from app.scrapers.openverse import search_openverse
from app.scrapers.wikimedia import search_wikimedia

SOURCES = {
    "duckduckgo": search_duckduckgo,
    "bing": search_bing,
    "wikimedia": search_wikimedia,
    "google": search_google,
    "openverse": search_openverse,
}
AUTO_ORDER = ["bing", "duckduckgo", "wikimedia", "openverse", "google"]

_cache: dict[str, tuple[float, list[ImageResult]]] = {}


def _key(query: str, limit: int, source: str, safe: str) -> str:
    return f"{query.strip().lower()}|{limit}|{source}|{safe}"


async def _safe_call(name: str, query: str, limit: int, safe: str, timeout: float = 18.0) -> list[ImageResult]:
    """A slow/dead source must never fail or slow down the search."""
    try:
        return await asyncio.wait_for(SOURCES[name](query, limit, safe), timeout)
    except Exception:
        return []


async def search_images(query: str, limit: int = 8, source: str = "auto", safe: str = "moderate") -> list[ImageResult]:
    query = query.strip()
    if not query:
        return []
    limit = min(max(limit, 1), 20)
    ck = _key(query, limit, source, safe)
    now = time.time()
    if ck in _cache and now - _cache[ck][0] < CACHE_TTL:
        return _cache[ck][1]

    if source != "auto":
        results = await _safe_call(source, query, limit, safe)
    else:
        # Parallel, then deduplicated merge in priority order
        per = max(limit, 8)
        chunks = await asyncio.gather(*[_safe_call(s, query, per, safe) for s in AUTO_ORDER])
        seen: set[str] = set()
        results: list[ImageResult] = []
        for chunk in chunks:
            for item in chunk:
                if not item.image_url or item.image_url in seen:
                    continue
                seen.add(item.image_url)
                results.append(item)
                if len(results) >= limit:
                    break
            if len(results) >= limit:
                break

    _cache[ck] = (now, results)
    # memory leak guard
    if len(_cache) > 500:
        oldest = min(_cache, key=lambda k: _cache[k][0])
        del _cache[oldest]
    return results
