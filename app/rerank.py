"""Backward-compatible wrapper around the multi-provider vision selection system.

New code should call :mod:`app.providers` directly; this module keeps the
original ``pick_best_with_llm`` signature working for existing integrations.
"""
from __future__ import annotations

from app import config
from app.models import ImageResult
from app.providers import choose
from app.providers.base import VisionChoice
from app.providers.openai_compatible import OpenAICompatibleProvider


async def pick_best_with_llm(
    query: str,
    candidates: list[ImageResult],
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    timeout: float = 60.0,
    provider: str | None = None,
) -> tuple[int, str, str]:
    """Return ``(best_index, reason, method)``. Never raises: falls back heuristically.

    ``base_url`` / ``api_key`` overrides build an ad-hoc OpenAI-compatible
    provider (the historical FreeLLMAPI behavior). Otherwise the configured
    provider registry is used.
    """
    if not candidates:
        return 0, "no candidates", "none"
    if len(candidates) == 1:
        return 0, "only one candidate", "heuristic"

    if base_url is not None or api_key is not None:
        adhoc = OpenAICompatibleProvider(
            "openai-compatible",
            base_url or config.FREELLMAPI_BASE_URL,
            api_key if api_key is not None else config.FREELLMAPI_API_KEY,
            model or config.FREELLMAPI_VISION_MODEL or "auto",
            timeout=timeout,
            require_key=False,
        )
        try:
            choice = await adhoc.choose(query, candidates)
        except Exception as e:
            choice = VisionChoice(0, f"LLM unavailable ({e}), first result", "heuristic")
    else:
        try:
            choice = await choose(query, candidates, provider=provider, model=model)
        except Exception as e:
            choice = VisionChoice(0, f"LLM unavailable ({e}), first result", "heuristic")

    return choice.index, choice.reason, choice.method
