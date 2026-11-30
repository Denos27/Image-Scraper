"""Chat Completions provider shared by OpenAI, FreeLLMAPI, OpenCode Zen/Go and custom endpoints."""
from __future__ import annotations

import httpx

from app import config
from app.models import ImageResult
from app.providers.base import (
    SYSTEM_PROMPT,
    VisionChoice,
    parse_choice,
    selection_prompt,
    shortlist,
    unreadable,
)


class OpenAICompatibleProvider:
    api = "chat-completions"

    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str,
        default_model: str,
        *,
        timeout: float | None = None,
        require_key: bool = True,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.name = name
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key
        self.model = default_model or "auto"
        self.timeout = config.VISION_TIMEOUT if timeout is None else timeout
        self.require_key = require_key
        self.extra_headers = extra_headers or {}

    @property
    def configured(self) -> bool:
        return bool(self.base_url) and (not self.require_key or bool(self.api_key))

    async def choose(
        self, query: str, candidates: list[ImageResult], model: str | None = None
    ) -> VisionChoice:
        mdl = model or self.model
        short = shortlist(candidates)
        content: list[dict] = [{"type": "text", "text": selection_prompt(query, short)}]
        for c in short:
            content.append({"type": "image_url", "image_url": {"url": c.thumbnail_url or c.image_url}})

        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json={
                    "model": mdl,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": content},
                    ],
                    "temperature": 0.1,
                    "max_tokens": 200,
                },
            )
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"] or ""
        return parse_choice(text, len(short), self.name, mdl) or unreadable()
