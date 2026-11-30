"""Anthropic Messages provider for Claude vision models."""
from __future__ import annotations

import httpx

from app import config
from app.models import ImageResult
from app.providers.base import (
    SYSTEM_PROMPT,
    VisionChoice,
    base64_images,
    parse_choice,
    selection_prompt,
    shortlist,
    unreadable,
)


class AnthropicProvider:
    api = "messages"

    def __init__(
        self,
        base_url: str = config.ANTHROPIC_BASE_URL,
        api_key: str = config.ANTHROPIC_API_KEY,
        default_model: str = config.ANTHROPIC_VISION_MODEL,
        timeout: float | None = None,
    ) -> None:
        self.name = "anthropic"
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key
        self.model = default_model
        self.timeout = config.VISION_TIMEOUT if timeout is None else timeout

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.api_key)

    async def choose(
        self, query: str, candidates: list[ImageResult], model: str | None = None
    ) -> VisionChoice:
        mdl = model or self.model
        short = shortlist(candidates)
        images = await base64_images(short)
        content: list[dict] = [{"type": "text", "text": selection_prompt(query, short)}]
        for mime, data in images:
            content.append(
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": mime, "data": data},
                }
            )

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(
                f"{self.base_url}/v1/messages",
                headers=headers,
                json={
                    "model": mdl,
                    "max_tokens": 300,
                    "system": SYSTEM_PROMPT,
                    "messages": [{"role": "user", "content": content}],
                },
            )
            r.raise_for_status()
            blocks = r.json().get("content") or []
            text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        return parse_choice(text, len(short), self.name, mdl) or unreadable()
