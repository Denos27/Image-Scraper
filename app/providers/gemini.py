"""Google Gemini provider using the native generateContent API."""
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


class GeminiProvider:
    api = "generate-content"

    def __init__(
        self,
        base_url: str = config.GEMINI_BASE_URL,
        api_key: str = config.GEMINI_API_KEY,
        default_model: str = config.GEMINI_VISION_MODEL,
        timeout: float | None = None,
    ) -> None:
        self.name = "gemini"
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
        mdl = (model or self.model).removeprefix("models/")
        short = shortlist(candidates)
        images = await base64_images(short)
        parts: list[dict] = [{"text": selection_prompt(query, short)}]
        for mime, data in images:
            parts.append({"inline_data": {"mime_type": mime, "data": data}})

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["x-goog-api-key"] = self.api_key
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(
                f"{self.base_url}/models/{mdl}:generateContent",
                headers=headers,
                json={
                    "contents": [{"role": "user", "parts": parts}],
                    "generationConfig": {"temperature": 0.1, "maxOutputTokens": 300},
                },
            )
            r.raise_for_status()
            data = r.json()
            texts = [
                part.get("text", "")
                for candidate in data.get("candidates") or []
                for part in ((candidate.get("content") or {}).get("parts") or [])
                if part.get("text")
            ]
            text = "".join(texts)
        return parse_choice(text, len(short), self.name, mdl) or unreadable()
