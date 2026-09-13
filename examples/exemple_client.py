"""Client minimal : search -> télécharge la meilleure image. Usage: python exemple_client.py "logo google"."""
import sys

import httpx

BASE = "http://localhost:8000"
query = sys.argv[1] if len(sys.argv) > 1 else "logo google"

r = httpx.get(f"{BASE}/search", params={"q": query, "limit": 5}, timeout=60)
r.raise_for_status()
for i, it in enumerate(r.json()["results"]):
    print(f"[{i}] ({it['source']}) {it['title'][:60]} -> {it['image_url'][:100]}")

img = httpx.get(f"{BASE}/image", params={"q": query, "index": 0}, timeout=90)
img.raise_for_status()
fname = query.replace(" ", "-") + ".png"
open(fname, "wb").write(img.content)
print(f"Image {img.headers.get('content-type')} ({len(img.content)} octets) -> {fname}")
print("Source :", img.headers.get("x-image-url"))
