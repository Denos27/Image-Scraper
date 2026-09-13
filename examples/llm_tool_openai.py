"""Agent LLM : combine le tool `search_image` (cette API) avec un modèle vision FreeLLMAPI.

1. L'agent cherche des images via Image Scraper API.
2. Le modèle vision FreeLLMAPI voit les miniatures et choisit la meilleure.
3. L'image choisie est téléchargée.

Prérequis :
  - Image Scraper API lancée (http://localhost:8000)
  - FreeLLMAPI lancé (http://localhost:3001/v1) + FREELLMAPI_API_KEY
  - pip install openai httpx

Usage:  set FREELLMAPI_API_KEY=... && python llm_tool_openai.py "logo google"
"""
import base64
import json
import os
import sys

import httpx
from openai import OpenAI

SCRAPER = os.getenv("SCRAPER_BASE_URL", "http://localhost:8000")
client = OpenAI(
    base_url=os.getenv("FREELLMAPI_BASE_URL", "http://localhost:3001/v1"),
    api_key=os.getenv("FREELLMAPI_API_KEY", "x"),
)
MODEL = os.getenv("FREELLMAPI_VISION_MODEL", "auto")
query = sys.argv[1] if len(sys.argv) > 1 else "logo google"

# 1) Candidats via l'API image-scraper (le "tool")
cands = httpx.get(f"{SCRAPER}/search", params={"q": query, "limit": 6}, timeout=60).json()["results"]
print(f"{len(cands)} candidats pour {query!r}")

# 2) Le LLM vision choisit (miniatures inline base64 pour fiabilité)
parts: list[dict] = [{"type": "text", "text": f"Quelle image illustre le mieux : {query} ? Réponds {{\"best_index\": N}}"}]
shortlist = cands[:6]
for i, c in enumerate(shortlist):
    try:
        raw = httpx.get(f"{SCRAPER}/proxy", params={"url": c["thumbnail_url"] or c["image_url"]}, timeout=30).content
        b64 = base64.b64encode(raw[:500_000]).decode()
        parts.append({"type": "text", "text": f"Image {i} : {c['title'][:60]}"})
        parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    except Exception as e:
        print(f"  [miniature {i} illisible : {e}]")

resp = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": parts}],
    temperature=0.1,
    max_tokens=50,
)
text = resp.choices[0].message.content or ""
print("LLM :", text)
idx = int(json.loads(text[text.index("{") : text.index("}") + 1])["best_index"])
best = shortlist[idx]

# 3) Télécharge l'originale
img = httpx.get(f"{SCRAPER}/proxy", params={"url": best["image_url"]}, timeout=60).content
open("best.png", "wb").write(img)
print(f"Meilleure image [{idx}] ({best['source']}) -> best.png ({len(img)} octets)")
print("URL :", best["image_url"])
