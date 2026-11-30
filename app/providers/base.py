"""Shared contract and helpers for vision model providers."""
from __future__ import annotations

import asyncio
import base64
import json
import re
from dataclasses import dataclass
from typing import Protocol

from app.config import VISION_IMAGE_MAX_MB, VISION_MAX_IMAGES
from app.downloader import fetch_image_bytes
from app.models import ImageResult

_INDEX_RE = re.compile(r"\b([0-9]{1,2})\b")

SYSTEM_PROMPT = "You are a precise image selector. Respond only with valid JSON."


@dataclass(frozen=True)
class VisionChoice:
    index: int
    reason: str
    method: str


class VisionProvider(Protocol):
    """Every provider returns the same normalized choice (never raises on bad output)."""

    name: str
    api: str
    model: str
    configured: bool

    async def choose(
        self, query: str, candidates: list[ImageResult], model: str | None = None
    ) -> VisionChoice: ...


def shortlist(candidates: list[ImageResult]) -> list[ImageResult]:
    """Keep the payload small enough for vision limits."""
    return candidates[:VISION_MAX_IMAGES]


def numbered(candidates: list[ImageResult]) -> str:
    return "\n".join(
        f"{i}. {c.title[:80]} | {c.image_url} (source: {c.source})"
        for i, c in enumerate(candidates)
    )


def selection_prompt(query: str, candidates: list[ImageResult]) -> str:
    return (
        f'User query: "{query}"\n\n'
        f"Candidates:\n{numbered(candidates)}\n\n"
        "Look at the images and respond ONLY in JSON: "
        '{"best_index": <number>, "reason": "<short justification in English>"} '
        "Choose the image that best illustrates the query "
        "(a clear, centered logo with a clean background if the query is about a logo; "
        "otherwise a representative photo, good quality, no huge watermark)."
    )


def parse_choice(text: str, count: int, provider: str, model: str) -> VisionChoice | None:
    """Parse a model answer, accepting raw JSON, fenced JSON or a stray number."""
    try:
        try:
            parsed = json.loads(text)
        except Exception:
            match = re.search(r"\{.*?\}", text, re.DOTALL)
            parsed = json.loads(match.group(0)) if match else {}
        idx = int(parsed.get("best_index", 0))
        reason = str(parsed.get("reason", "") or "vision model selection").strip()
        method = f"llm:{provider}:{model}"
        if 0 <= idx < count:
            return VisionChoice(idx, reason, method)
        match2 = _INDEX_RE.search(text)
        if match2 and 0 <= int(match2.group(1)) < count:
            return VisionChoice(int(match2.group(1)), "extracted from the response", method)
    except Exception:
        pass
    return None


def unreadable() -> VisionChoice:
    return VisionChoice(0, "unreadable LLM response, first result", "heuristic")


async def base64_images(candidates: list[ImageResult]) -> list[tuple[str, str]]:
    """Download thumbnails (guarded) and return (mime_type, base64) pairs."""

    async def one(candidate: ImageResult) -> tuple[str, str] | None:
        url = candidate.thumbnail_url or candidate.image_url
        if not url:
            return None
        try:
            raw, ctype, _ = await fetch_image_bytes(url, max_mb=VISION_IMAGE_MAX_MB)
        except Exception:
            return None
        return (ctype or "image/jpeg", base64.b64encode(raw).decode("ascii"))

    items = await asyncio.gather(*[one(c) for c in shortlist(candidates)])
    return [item for item in items if item]
