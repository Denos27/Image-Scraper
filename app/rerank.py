"""Sélection de la meilleure image par un LLM vision via FreeLLMAPI (OpenAI-compatible).

POST {base_url}/chat/completions avec model="auto" -> le routeur freellmapi
choisit le meilleur modèle vision disponible. Fallback = 1er résultat.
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
    """Retourne (best_index, reason, method). Ne lève pas : fallback heuristique."""
    if not candidates:
        return 0, "aucun candidat", "none"
    if len(candidates) == 1:
        return 0, "un seul candidat", "heuristic"

    base = (base_url or FREELLMAPI_BASE_URL).rstrip("/")
    key = api_key if api_key is not None else FREELLMAPI_API_KEY
    mdl = model or FREELLMAPI_VISION_MODEL or "auto"

    # Max 8 images pour rester sous les limites vision
    shortlist = candidates[:8]
    numbered = "\n".join(
        f"{i}. {c.title[:80]} | {c.image_url} (source: {c.source})" for i, c in enumerate(shortlist)
    )
    content: list[dict] = [
        {
            "type": "text",
            "text": (
                f"Requête utilisateur : \"{query}\"\n\n"
                f"Candidats :\n{numbered}\n\n"
                "Regarde les images et réponds UNIQUEMENT en JSON : "
                '{"best_index": <numéro>, "reason": "<courte justification en français>"} '
                "Choisis l'image qui illustre le mieux la requête "
                "(logo net, centré, fond propre si la requête parle de logo ; "
                "sinon photo représentative, bonne qualité, pas de watermark énorme)."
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
                            "content": "Tu es un sélecteur d'images précis. Tu réponds uniquement en JSON valide.",
                        },
                        {"role": "user", "content": content},
                    ],
                    "temperature": 0.1,
                    "max_tokens": 200,
                },
            )
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"] or ""
        # JSON direct, sinon extraction du premier {...}
        try:
            parsed = json.loads(text)
        except Exception:
            m = re.search(r"\{.*?\}", text, re.DOTALL)
            parsed = json.loads(m.group(0)) if m else {}
        idx = int(parsed.get("best_index", 0))
        reason = str(parsed.get("reason", "") or "sélection du modèle vision").strip()
        if 0 <= idx < len(shortlist):
            # re-map vers l'index dans la liste complète (ici identique car shortlist = début)
            return idx, reason, f"llm:{mdl}"
        # hors bornes -> cherche un chiffre plausible
        m2 = _INDEX_RE.search(text)
        if m2 and 0 <= int(m2.group(1)) < len(shortlist):
            return int(m2.group(1)), "extrait de la réponse", f"llm:{mdl}"
    except Exception as e:
        return 0, f"LLM indisponible ({e}), 1er résultat", "heuristic"
    return 0, "réponse LLM illisible, 1er résultat", "heuristic"
