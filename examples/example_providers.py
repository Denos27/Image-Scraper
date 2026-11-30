"""Inspect vision providers and pick the best image with a chosen one.

Usage: python example_providers.py "logo google" openai
"""
import os
import sys

import httpx

BASE = os.getenv("SCRAPER_BASE_URL", "http://localhost:8000")
query = sys.argv[1] if len(sys.argv) > 1 else "logo google"
provider = sys.argv[2] if len(sys.argv) > 2 else "auto"

info = httpx.get(f"{BASE}/providers", timeout=30)
info.raise_for_status()
print(f"Default provider: {info.json()['default']}")
for p in info.json()["providers"]:
    flag = "configured" if p["configured"] else "not configured"
    print(f"  {p['name']:<18} {p['api']:<18} {p['model']:<20} {flag}")

r = httpx.get(
    f"{BASE}/best",
    params={"q": query, "provider": provider, "limit": 8},
    timeout=120,
)
r.raise_for_status()
data = r.json()
print(f"\nBest for {query!r} via {provider}:")
print(f"  method: {data['method']}")
print(f"  reason: {data['reason']}")
print(f"  image:  {data['best']['image_url']}")
