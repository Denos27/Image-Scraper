"""Image Scraper API — recherche d'images par description + proxy/download + sélection LLM.

Sources sans clé : DuckDuckGo, Bing, Wikimedia Commons, Google (best-effort).
Sélection intelligente (/best) via FreeLLMAPI, endpoint OpenAI-compatible.

Lancer :  pip install -r requirements.txt ; uvicorn app.main:app --port 8000
Docs   :  http://localhost:8000/docs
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
from app.rerank import pick_best_with_llm
from app.scrapers.service import AUTO_ORDER, search_images

app = FastAPI(
    title="Image Scraper API",
    version="1.0.0",
    description=(
        "Recherche d'images par description (ex: 'logo google'), "
        "téléchargement et sélection de la meilleure image via LLM vision (FreeLLMAPI). "
        "Sources sans clé : Bing, DuckDuckGo, Wikimedia Commons, Openverse, Google (best-effort)."
    ),
)


@app.get("/health")
def health():
    return {"status": "ok", "version": "1.0.0", "sources": ["auto", *AUTO_ORDER]}


@app.get("/search", response_model=SearchResponse)
async def search(
    q: str = Query(min_length=1, max_length=300, description="Description, ex: logo google"),
    limit: int = Query(default=8, ge=1, le=20),
    source: str = Query(default="auto", description="auto|bing|duckduckgo|wikimedia|openverse|google"),
    safe: str = Query(default="moderate", description="off|moderate|strict"),
):
    if source not in ("auto", *AUTO_ORDER):
        raise HTTPException(400, f"source inconnue, choix: auto|{'|'.join(AUTO_ORDER)}")
    results = await search_images(q, limit, source, safe)
    return SearchResponse(query=q, count=len(results), results=results)


@app.get("/image")
async def image(
    q: str = Query(min_length=1, max_length=300, description="Description, ex: logo google"),
    index: int = Query(default=0, ge=0, le=19, description="N° du résultat à télécharger"),
    source: str = Query(default="auto"),
    safe: str = Query(default="moderate"),
):
    """Retourne directement les bytes de la meilleure image (pratique pour LLM vision / <img>)."""
    results = await search_images(q, max(index + 1, 3), source, safe)
    if not results or index >= len(results):
        raise HTTPException(404, "aucune image trouvée pour cette requête")
    chosen = results[index]
    try:
        content, ctype, final_url = await fetch_image_bytes(chosen.image_url)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"échec téléchargement image source: {e}")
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
async def proxy(url: str = Query(min_length=10, max_length=2000, description="URL image à proxifier")):
    """Proxy anti-hotlink : télécharge et ressert une image (vérifie type + taille)."""
    try:
        content, ctype, final_url = await fetch_image_bytes(url)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"échec téléchargement: {e}")
    return Response(
        content=content,
        media_type=ctype,
        headers={"X-Image-URL": final_url, "Cache-Control": "public, max-age=86400"},
    )


@app.post("/download", response_model=DownloadResponse)
async def download(body: DownloadRequest):
    """Recherche + sauvegarde locale dans ./downloads. Retourne chemins + URLs."""
    results = await search_images(body.query, body.limit, body.source, body.safe)
    images: list[DownloadedImage] = []
    for r in results:
        try:
            content, ctype, _ = await fetch_image_bytes(r.image_url)
        except Exception:
            continue  # ignore les URLs mortes, passe à la suivante
        path = save_image(content, body.query, ctype)
        # écriture disque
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


async def _best(query: str, limit: int, source: str, safe: str, model: str | None, download: bool):
    candidates = await search_images(query, limit, source, safe)
    if not candidates:
        raise HTTPException(404, "aucune image trouvée pour cette requête")
    idx, reason, method = await pick_best_with_llm(query, candidates, model=model)
    best = candidates[idx]
    local_path = ""
    if download:
        try:
            content, ctype, _ = await fetch_image_bytes(best.image_url)
            path = save_image(content, query, ctype)
            path.write_bytes(content)
            local_path = str(path)
        except Exception as e:
            reason += f" (download échoué: {e})"
    return BestResponse(
        query=query, best=best, reason=reason, method=method, local_path=local_path, candidates=candidates
    )


@app.get("/best", response_model=BestResponse)
async def best_get(
    q: str = Query(min_length=1, max_length=300),
    limit: int = Query(default=8, ge=2, le=10),
    source: str = Query(default="auto"),
    safe: str = Query(default="moderate"),
    model: str | None = Query(default=None, description="Modèle vision freellmapi, défaut auto"),
    download: bool = Query(default=False),
):
    """Search + sélection vision LLM en une requête GET (ex: /best?q=logo google)."""
    return await _best(q, limit, source, safe, model, download)


@app.post("/best", response_model=BestResponse)
async def best_post(body: BestRequest):
    return await _best(body.query, body.limit, body.source, body.safe, body.model, body.download)


@app.get("/tool-schema")
def tool_schema():
    """Schéma Function-calling / tool LLM prêt à coller dans un agent (OpenAI-compatible)."""
    return {
        "name": "search_image",
        "description": "Cherche et télécharge une image illustrant une description (ex: 'logo google'). Retourne l'URL directe + les bytes via /image.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Description de l'image, ex: logo google"},
                "limit": {"type": "integer", "default": 5, "minimum": 1, "maximum": 20},
                "source": {"type": "string", "enum": ["auto", *AUTO_ORDER], "default": "auto"},
                "use_llm_rerank": {"type": "boolean", "default": True},
            },
            "required": ["query"],
        },
        "endpoints": {
            "search": "GET /search?q={query}&limit=5",
            "best_image_bytes": "GET /image?q={query}&index=0",
            "best_with_llm": "GET /best?q={query}&limit=8",
            "docs": "/docs",
        },
        "freellmapi": {
            "base_url": config.FREELLMAPI_BASE_URL,
            "vision_model": config.FREELLMAPI_VISION_MODEL,
            "note": "FreeLLMAPI expose des modèles vision OpenAI-compatibles ; /best les utilise pour choisir la meilleure image.",
        },
    }
