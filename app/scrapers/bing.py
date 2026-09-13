"""Scraper Bing Images (sans clé, parsing du HTML)."""
from __future__ import annotations

import html
import re

import httpx

from app.config import USER_AGENT
from app.models import ImageResult

_MURL_RE = re.compile(r'"murl":"(.*?)"')
_PURL_RE = re.compile(r'"purl":"(.*?)"')
_TURL_RE = re.compile(r'"turl":"(.*?)"')
_TITLE_RE = re.compile(r'"t":"(.*?)"')


def _unescape(s: str) -> str:
    # Séquences \uXXXX / \/ issues du JSON embarqué dans le HTML
    try:
        return html.unescape(bytes(s, "utf-8").decode("unicode_escape"))
    except Exception:
        return html.unescape(s)


async def search_bing(query: str, limit: int = 8, safe: str = "moderate") -> list[ImageResult]:
    params = {"q": query, "FORM": "HDRSC2"}
    if safe == "strict":
        params["adlt"] = "strict"
    elif safe == "off":
        params["adlt"] = "off"
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8"}
    async with httpx.AsyncClient(headers=headers, timeout=15.0, follow_redirects=True) as client:
        r = await client.get("https://www.bing.com/images/search", params=params)
        r.raise_for_status()
        # Bing échappe les guillemets en &quot; dans le HTML -> décoder AVANT les regex
        text = html.unescape(r.text)
    murls = [_unescape(m) for m in _MURL_RE.findall(text)]
    purls = [_unescape(m) for m in _PURL_RE.findall(text)]
    turls = [_unescape(m) for m in _TURL_RE.findall(text)]
    titles = [_unescape(m) for m in _TITLE_RE.findall(text)]
    out: list[ImageResult] = []
    for i, murl in enumerate(murls[:limit]):
        if not murl.startswith("http"):
            continue
        out.append(
            ImageResult(
                title=html.unescape(titles[i]) if i < len(titles) else "",
                image_url=murl,
                thumbnail_url=turls[i] if i < len(turls) else "",
                page_url=purls[i] if i < len(purls) else "",
                source="bing",
            )
        )
    return out
