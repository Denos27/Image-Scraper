"""LLM agent: combines the `search_image` tool (this API) with a FreeLLMAPI vision model.

1. The agent searches for images via Image Scraper API.
2. The FreeLLMAPI vision model sees the thumbnails and picks the best one.
3. The chosen image is downloaded.

Prerequisites:
  - Image Scraper API running (http://localhost:8000)
  - FreeLLMAPI running (http://localhost:3001/v1) + FREELLMAPI_API_KEY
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

# 1) Candidates from the image-scraper API (the "tool")
cands = httpx.get(f"{SCRAPER}/search", params={"q": query, "limit": 6}, timeout=60).json()["results"]
print(f"{len(cands)} candidates for {query!r}")

# 2) The vision LLM picks (inline base64 thumbnails for reliability)
parts: list[dict] = [{"type": "text", "text": f"Which image best illustrates: {query}? Reply {{\"best_index\": N}}"}]
shortlist = cands[:6]
for i, c in enumerate(shortlist):
    try:
        raw = httpx.get(f"{SCRAPER}/proxy", params={"url": c["thumbnail_url"] or c["image_url"]}, timeout=30).content
        b64 = base64.b64encode(raw[:500_000]).decode()
        parts.append({"type": "text", "text": f"Image {i}: {c['title'][:60]}"})
        parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    except Exception as e:
        print(f"  [thumbnail {i} unreadable: {e}]")

resp = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": parts}],
    temperature=0.1,
    max_tokens=50,
)
text = resp.choices[0].message.content or ""
print("LLM:", text)
idx = int(json.loads(text[text.index("{") : text.index("}") + 1])["best_index"])
best = shortlist[idx]

# 3) Download the original image
img = httpx.get(f"{SCRAPER}/proxy", params={"url": best["image_url"]}, timeout=60).content
open("best.png", "wb").write(img)
print(f"Best image [{idx}] ({best['source']}) -> best.png ({len(img)} bytes)")
print("URL:", best["image_url"])
