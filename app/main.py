"""Image Scraper API — image search by description + proxy/download + LLM selection.

Keyless sources: DuckDuckGo, Bing, Wikimedia Commons, Google (best-effort).
Smart selection (/best) via configurable vision providers (OpenAI, Claude,
Gemini, Ollama, OpenCode Zen/Go, FreeLLMAPI or any OpenAI-compatible endpoint).

Run:  pip install -r requirements.txt ; uvicorn app.main:app --port 8000
Docs: http://localhost:8000/docs
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import config
from app.downloader import fetch_image_bytes, save_image
from app.models import (
    BestRequest,
    DownloadRequest,
    DownloadedImage,
    DownloadResponse,
    ImageResult,
    SearchResponse,
)
from app.providers import PROVIDER_NAMES, choose, list_providers, resolve
from app.scrapers.service import AUTO_ORDER, search_images

app = FastAPI(
    title="Image Scraper API",
    version="1.0.0",
    description=(
        "Image search by description (e.g. 'logo google'), download, "
        "and best-image selection via a vision LLM "
        "(OpenAI, Claude, Gemini, Ollama, OpenCode Zen/Go, FreeLLMAPI or a custom endpoint). "
        "Keyless sources: Bing, DuckDuckGo, Wikimedia Commons, Openverse, Google (best-effort)."
    ),
)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "version": "1.0.0",
        "sources": ["auto", *AUTO_ORDER],
        "vision_providers": ["auto", *PROVIDER_NAMES],
    }


@app.get("/providers")
def providers():
    """List vision providers and whether they are configured (never exposes keys)."""
    return {"default": config.VISION_PROVIDER, "providers": list_providers()}


@app.get("/search", response_model=SearchResponse)
async def search(
    q: str = Query(min_length=1, max_length=300, description="Description, e.g. logo google"),
    limit: int = Query(default=8, ge=1, le=20),
    source: str = Query(default="auto", description="auto|bing|duckduckgo|wikimedia|openverse|google"),
    safe: str = Query(default="moderate", description="off|moderate|strict"),
):
    if source not in ("auto", *AUTO_ORDER):
        raise HTTPException(400, f"unknown source, choices: auto|{'|'.join(AUTO_ORDER)}")
    results = await search_images(q, limit, source, safe)
    return SearchResponse(query=q, count=len(results), results=results)


@app.get("/image")
async def image(
    q: str = Query(min_length=1, max_length=300, description="Description, e.g. logo google"),
    index: int = Query(default=0, ge=0, le=19, description="Index of the result to download"),
    source: str = Query(default="auto"),
    safe: str = Query(default="moderate"),
):
    """Returns the bytes of the best image directly (handy for LLM vision / <img>)."""
    results = await search_images(q, max(index + 1, 3), source, safe)
    if not results or index >= len(results):
        raise HTTPException(404, "no image found for this query")
    chosen = results[index]
    try:
        content, ctype, final_url = await fetch_image_bytes(chosen.image_url)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"source image download failed: {e}")
    return Response(
        content=content,
        media_type=ctype,
        headers={
            "X-Image-URL": final_url,
            "X-Page-URL": chosen.page_url,
            "X-Image-Title": chosen.title[:200],
            "Cache-Control": "public, max-age=86400",
        },
    )


@app.get("/proxy")
async def proxy(url: str = Query(min_length=10, max_length=2000, description="Image URL to proxy")):
    """Anti-hotlink proxy: downloads and re-serves an image (checks type + size)."""
    try:
        content, ctype, final_url = await fetch_image_bytes(url)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"download failed: {e}")
    return Response(
        content=content,
        media_type=ctype,
        headers={"X-Image-URL": final_url, "Cache-Control": "public, max-age=86400"},
    )


@app.post("/download", response_model=DownloadResponse)
async def download(body: DownloadRequest):
    """Search + save locally to ./downloads. Returns paths + URLs."""
    results = await search_images(body.query, body.limit, body.source, body.safe)
    images: list[DownloadedImage] = []
    for r in results:
        try:
            content, ctype, _ = await fetch_image_bytes(r.image_url)
        except Exception:
            continue  # skip dead URLs, move to the next one
        path = save_image(content, body.query, ctype)
        # write to disk
        path.write_bytes(content)
        images.append(
            DownloadedImage(
                **r.model_dump(), local_path=str(path), content_type=ctype, size_bytes=len(content)
            )
        )
    return DownloadResponse(query=body.query, count=len(images), images=images)


class BestResponse(BaseModel):
    query: str
    best: ImageResult
    reason: str
    method: str
    local_path: str = ""
    candidates: list[ImageResult]


async def _best(
    query: str,
    limit: int,
    source: str,
    safe: str,
    model: str | None,
    download: bool,
    provider: str | None = None,
):
    try:
        resolved = resolve(provider) if provider else None
    except ValueError as e:
        raise HTTPException(400, str(e))
    candidates = await search_images(query, limit, source, safe)
    if not candidates:
        raise HTTPException(404, "no image found for this query")
    choice = await choose(query, candidates, provider=resolved, model=model)
    best = candidates[choice.index]
    reason, method = choice.reason, choice.method
    local_path = ""
    if download:
        try:
            content, ctype, _ = await fetch_image_bytes(best.image_url)
            path = save_image(content, query, ctype)
            path.write_bytes(content)
            local_path = str(path)
        except Exception as e:
            reason += f" (download failed: {e})"
    return BestResponse(
        query=query, best=best, reason=reason, method=method, local_path=local_path, candidates=candidates
    )


@app.get("/best", response_model=BestResponse)
async def best_get(
    q: str = Query(min_length=1, max_length=300),
    limit: int = Query(default=8, ge=2, le=10),
    source: str = Query(default="auto"),
    safe: str = Query(default="moderate"),
    model: str | None = Query(default=None, description="Override the provider's vision model"),
    provider: str | None = Query(
        default=None,
        description=(
            "auto|openai|anthropic|gemini|ollama|opencode-zen|opencode-go|"
            "freellmapi|openai-compatible"
        ),
    ),
    download: bool = Query(default=False),
):
    """Search + LLM vision selection in a single GET request (e.g. /best?q=logo google)."""
    return await _best(q, limit, source, safe, model, download, provider)


@app.post("/best", response_model=BestResponse)
async def best_post(body: BestRequest):
    return await _best(
        body.query, body.limit, body.source, body.safe, body.model, body.download, body.provider
    )


@app.get("/tool-schema")
def tool_schema():
    """Function-calling / LLM tool schema, ready to paste into an agent (OpenAI-compatible)."""
    return {
        "name": "search_image",
        "description": "Searches for and downloads an image illustrating a description (e.g. 'logo google'). Returns the direct URL + bytes via /image.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Image description, e.g. logo google"},
                "limit": {"type": "integer", "default": 5, "minimum": 1, "maximum": 20},
                "source": {"type": "string", "enum": ["auto", *AUTO_ORDER], "default": "auto"},
                "provider": {
                    "type": "string",
                    "enum": ["auto", *PROVIDER_NAMES],
                    "default": config.VISION_PROVIDER,
                    "description": "Vision provider used by /best; 'auto' tries configured providers in order.",
                },
                "use_llm_rerank": {"type": "boolean", "default": True},
            },
            "required": ["query"],
        },
        "endpoints": {
            "search": "GET /search?q={query}&limit=5",
            "best_image_bytes": "GET /image?q={query}&index=0",
            "best_with_llm": "GET /best?q={query}&limit=8&provider=auto",
            "providers": "GET /providers",
            "docs": "/docs",
        },
        "vision": {
            "default_provider": config.VISION_PROVIDER,
            "max_images": config.VISION_MAX_IMAGES,
            "note": "/best always returns an image: if vision fails it falls back to the first result with method='heuristic'.",
        },
        "providers": list_providers(),
        "freellmapi": {
            "base_url": config.FREELLMAPI_BASE_URL,
            "vision_model": config.FREELLMAPI_VISION_MODEL,
            "note": "FreeLLMAPI is kept as an OpenAI-compatible vision provider (name: 'freellmapi').",
        },
    }
