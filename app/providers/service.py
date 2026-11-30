"""Provider registry and auto-fallback orchestration for vision-based selection."""
from __future__ import annotations

from app import config
from app.models import ImageResult
from app.providers.anthropic import AnthropicProvider
from app.providers.base import VisionChoice
from app.providers.gemini import GeminiProvider
from app.providers.ollama import OllamaProvider
from app.providers.openai_compatible import OpenAICompatibleProvider

PROVIDERS: dict[str, object] = {
    "freellmapi": OpenAICompatibleProvider(
        "freellmapi",
        config.FREELLMAPI_BASE_URL,
        config.FREELLMAPI_API_KEY,
        config.FREELLMAPI_VISION_MODEL,
        require_key=False,  # local FreeLLMAPI servers often run without auth
    ),
    "openai": OpenAICompatibleProvider(
        "openai", config.OPENAI_BASE_URL, config.OPENAI_API_KEY, config.OPENAI_VISION_MODEL
    ),
    "anthropic": AnthropicProvider(),
    "gemini": GeminiProvider(),
    "opencode-zen": OpenAICompatibleProvider(
        "opencode-zen",
        config.OPENCODE_ZEN_BASE_URL,
        config.OPENCODE_ZEN_API_KEY,
        config.OPENCODE_ZEN_VISION_MODEL,
    ),
    "opencode-go": OpenAICompatibleProvider(
        "opencode-go",
        config.OPENCODE_GO_BASE_URL,
        config.OPENCODE_GO_API_KEY,
        config.OPENCODE_GO_VISION_MODEL,
        extra_headers={"x-opencode-session": "image-scraper"},
    ),
    "ollama": OllamaProvider(),
    "openai-compatible": OpenAICompatibleProvider(
        "openai-compatible",
        config.OPENAI_COMPATIBLE_BASE_URL,
        config.OPENAI_COMPATIBLE_API_KEY,
        config.OPENAI_COMPATIBLE_MODEL,
        require_key=False,  # some local endpoints are unauthenticated
    ),
}

AUTO_ORDER = [
    "freellmapi",
    "openai",
    "anthropic",
    "gemini",
    "opencode-zen",
    "opencode-go",
    "ollama",
    "openai-compatible",
]

ALIASES = {
    "claude": "anthropic",
    "google": "gemini",
    "zen": "opencode-zen",
    "opencode_zen": "opencode-zen",
    "go": "opencode-go",
    "opencode_go": "opencode-go",
    "custom": "openai-compatible",
    "openai_compatible": "openai-compatible",
    "freellm": "freellmapi",
}

PROVIDER_NAMES = list(PROVIDERS)


def resolve(name: str) -> str:
    key = (name or "").strip().lower()
    key = ALIASES.get(key, key)
    if key == "auto" or key in PROVIDERS:
        return key
    raise ValueError(f"unknown provider: {name} (choices: auto|{'|'.join(PROVIDER_NAMES)})")


def list_providers() -> list[dict]:
    """Public description of each provider; never includes API keys."""
    return [
        {
            "name": name,
            "api": getattr(provider, "api", "unknown"),
            "model": provider.model,
            "configured": bool(provider.configured),
            "base_url": provider.base_url,
        }
        for name, provider in PROVIDERS.items()
    ]


async def choose(
    query: str,
    candidates: list[ImageResult],
    provider: str | None = None,
    model: str | None = None,
) -> VisionChoice:
    """Pick the best image via a vision provider, with a safe heuristic fallback."""
    if not candidates:
        return VisionChoice(0, "no candidates", "none")
    if len(candidates) == 1:
        return VisionChoice(0, "only one candidate", "heuristic")

    try:
        name = resolve(provider or config.VISION_PROVIDER)
    except ValueError:
        if provider:
            raise  # an explicit unknown provider is a caller error
        name = "auto"  # an invalid VISION_PROVIDER setting must not break /best
    if name == "auto":
        errors: list[str] = []
        for candidate_name in AUTO_ORDER:
            p = PROVIDERS[candidate_name]
            if not p.configured:
                continue
            try:
                choice = await p.choose(query, candidates, model=model)
            except Exception as e:
                errors.append(f"{candidate_name}: {e}")
                continue
            if choice.method != "heuristic":
                return choice
            errors.append(f"{candidate_name}: {choice.reason}")
        detail = "; ".join(errors) or "no vision provider configured"
        return VisionChoice(0, f"LLM unavailable ({detail}), first result", "heuristic")

    selected = PROVIDERS[name]
    try:
        choice = await selected.choose(query, candidates, model=model)
    except Exception as e:
        return VisionChoice(0, f"LLM unavailable ({name}: {e}), first result", "heuristic")
    if choice.method != "heuristic":
        return choice
    return VisionChoice(0, f"{name}: {choice.reason}", "heuristic")
