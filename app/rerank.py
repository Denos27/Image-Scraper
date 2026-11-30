"""Best-image selection by a vision LLM via FreeLLMAPI (OpenAI-compatible).

POST {base_url}/chat/completions with model="auto" -> the FreeLLMAPI router
picks the best available vision model. Fallback = first result.
"""
from __future__ import annotations

import json
import re

import httpx

from app.config import FREELLMAPI_API_KEY, FREELLMAPI_BASE_URL, FREELLMAPI_VISION_MODEL
from app.models import ImageResult

_INDEX_RE = re.compile(r"\b([0-9]{1,2})\b")


async def pick_best_with_llm(
    query: str,
    candidates: list[ImageResult],
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    timeout: float = 60.0,
) -> tuple[int, str, str]:
    """Returns (best_index, reason, method). Never raises: falls back heuristically."""
    if not candidates:
        return 0, "no candidates", "none"
    if len(candidates) == 1:
        return 0, "only one candidate", "heuristic"

    base = (base_url or FREELLMAPI_BASE_URL).rstrip("/")
    key = api_key if api_key is not None else FREELLMAPI_API_KEY
    mdl = model or FREELLMAPI_VISION_MODEL or "auto"

    # Max 8 images to stay within vision limits
    shortlist = candidates[:8]
    numbered = "\n".join(
        f"{i}. {c.title[:80]} | {c.image_url} (source: {c.source})" for i, c in enumerate(shortlist)
    )
    content: list[dict] = [
        {
            "type": "text",
            "text": (
                f"User query: \"{query}\"\n\n"
                f"Candidates:\n{numbered}\n\n"
                "Look at the images and respond ONLY in JSON: "
                '{"best_index": <number>, "reason": "<short justification in English>"} '
                "Choose the image that best illustrates the query "
                "(a clear, centered logo with a clean background if the query is about a logo; "
                "otherwise a representative photo, good quality, no huge watermark)."
            ),
        }
    ]
    for c in shortlist:
        content.append({"type": "image_url", "image_url": {"url": c.thumbnail_url or c.image_url}})

    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(
                f"{base}/chat/completions",
                headers=headers,
                json={
                    "model": mdl,
                    "messages": [
                        {
                            "role": "system",
                            "content": "You are a precise image selector. Respond only with valid JSON.",
                        },
                        {"role": "user", "content": content},
                    ],
                    "temperature": 0.1,
                    "max_tokens": 200,
                },
            )
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"] or ""
        # Direct JSON, otherwise extract the first {...}
        try:
            parsed = json.loads(text)
        except Exception:
            m = re.search(r"\{.*?\}", text, re.DOTALL)
            parsed = json.loads(m.group(0)) if m else {}
        idx = int(parsed.get("best_index", 0))
        reason = str(parsed.get("reason", "") or "vision model selection").strip()
        if 0 <= idx < len(shortlist):
            # re-map to the index in the full list (identical here since shortlist = start)
            return idx, reason, f"llm:{mdl}"
        # out of range -> look for a plausible number
        m2 = _INDEX_RE.search(text)
        if m2 and 0 <= int(m2.group(1)) < len(shortlist):
            return int(m2.group(1)), "extracted from the response", f"llm:{mdl}"
    except Exception as e:
        return 0, f"LLM unavailable ({e}), first result", "heuristic"
    return 0, "unreadable LLM response, first result", "heuristic"
