"""Ollama provider using the native /api/chat endpoint (keyless by default)."""
from __future__ import annotations

import httpx

from app import config
from app.models import ImageResult
from app.providers.base import (
    VisionChoice,
    base64_images,
    parse_choice,
    selection_prompt,
    shortlist,
    unreadable,
)


class OllamaProvider:
    api = "ollama-chat"

    def __init__(
        self,
        base_url: str = config.OLLAMA_BASE_URL,
        api_key: str = config.OLLAMA_API_KEY,
        default_model: str = config.OLLAMA_VISION_MODEL,
        timeout: float | None = None,
    ) -> None:
        self.name = "ollama"
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key
        self.model = default_model
        self.timeout = config.VISION_TIMEOUT if timeout is None else timeout

    @property
    def configured(self) -> bool:
        # A local Ollama server needs no key; a remote one may require a bearer token.
        return bool(self.base_url)

    async def choose(
        self, query: str, candidates: list[ImageResult], model: str | None = None
    ) -> VisionChoice:
        mdl = model or self.model
        short = shortlist(candidates)
        images = await base64_images(short)
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(
                f"{self.base_url}/api/chat",
                headers=headers,
                json={
                    "model": mdl,
                    "messages": [
                        {
                            "role": "user",
                            "content": selection_prompt(query, short),
                            "images": [data for _, data in images],
                        }
                    ],
                    "stream": False,
                    "options": {"temperature": 0.1},
                },
            )
            r.raise_for_status()
            text = (r.json().get("message") or {}).get("content", "")
        return parse_choice(text, len(short), self.name, mdl) or unreadable()
