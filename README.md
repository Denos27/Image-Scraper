# Image Scraper API

An HTTP API that **searches for images from a description** (e.g. `logo google`) and **downloads** them.
No image API key required: free sources are queried live.

Example: `GET /image?q=logo google` → directly returns the bytes of the Google logo.

## Sources (no key required)

| Source | Reliability | Notes |
|---|---|---|
| `bing` | ✅ good | Large index, covers logos/photos. Default workhorse |
| `wikimedia` | ✅ good | Commons, **royalty-free** images |
| `openverse` | ⚠️ variable | WordPress public API (anonymous limit, sometimes slow/unreachable) |
| `duckduckgo` | ⚠️ best-effort | Often anti-bot when called from a server (403) → auto fallback |
| `google` | ⚠️ best-effort | HTML barely scrapable without JS → auto fallback |
| `auto` (default) | ✅ | Queries all sources in parallel, deduplicates, 18 s timeout per source |

## Quick start

```powershell
cd "C:\Users\Denos\Documents\Projets\Image Scraper"
pip install -r requirements.txt
copy .env.example .env   # optional
python -m uvicorn app.main:app --port 8001
# Interactive docs: http://localhost:8000/docs
```

> ⚠️ If port 8000 is already in use, use `--port 8001`.

## Endpoints

| Method | Route | Usage |
|---|---|---|
| GET | `/health` | Status + available sources |
| GET | `/search?q=logo google&limit=5&source=auto&safe=moderate` | JSON: list of images (title, `image_url`, `page_url`, source, dimensions) |
| GET | `/image?q=logo google&index=0` | **Image bytes** (ideal for `<img>` or LLM vision). Headers `X-Image-URL`, `X-Page-URL` |
| GET | `/proxy?url=https://…` | Proxies an image (anti-hotlink, checks type + size ≤ 15 MB) |
| POST | `/download` `{"query":"logo google","limit":3}` | Saves to `./downloads`, returns paths + URLs |
| GET/POST | `/best?q=logo google&limit=8&download=false` | **Best image selection by LLM vision** (FreeLLMAPI) |
| GET | `/tool-schema` | Function-calling schema ready to paste into an LLM agent |

`safe`: `off` | `moderate` (default) | `strict`.

## Examples

```bash
# 1. Search (JSON)
curl "http://localhost:8000/search?q=logo%20google&limit=5"

# 2. Download the best image directly
curl "http://localhost:8000/image?q=logo%20google" -o logo-google.png

# 3. Best image according to a vision LLM (via FreeLLMAPI)
curl "http://localhost:8000/best?q=logo%20google&limit=8"

# 4. Save locally
curl -X POST http://localhost:8000/download \
  -H "Content-Type: application/json" \
  -d '{"query":"logo google","limit":3}'
```

```python
import httpx
r = httpx.get("http://localhost:8000/search", params={"q": "logo google", "limit": 5})
print(r.json()["results"][0]["image_url"])
img = httpx.get("http://localhost:8000/image", params={"q": "logo google"}).content
open("logo.png", "wb").write(img)
```

## Smart selection via FreeLLMAPI (`/best`)

`/best` sends the candidates to a **vision model** via your FreeLLMAPI server
(OpenAI-compatible, `model: "auto"` → the router picks the best available vision model),
which responds `{"best_index": N, "reason": "..."}`.

Configuration (`.env`):

```
FREELLMAPI_BASE_URL=http://localhost:3001/v1
FREELLMAPI_API_KEY=<key created in the FreeLLMAPI dashboard>
FREELLMAPI_VISION_MODEL=auto
```

Without a key / unreachable server: automatic fallback to the first result
(field `method: "heuristic"` instead of `"llm:..."`).

See `examples/llm_tool_openai.py` for an agent that combines
the `search_image` tool (this API) + a FreeLLMAPI vision model.

## Configuration

| Var | Default | Role |
|---|---|---|
| `PORT` | `8000` | Indicative port |
| `FREELLMAPI_BASE_URL` | `http://localhost:3001/v1` | FreeLLMAPI server |
| `FREELLMAPI_API_KEY` | `` | FreeLLMAPI key (required, otherwise `/best` = heuristic) |
| `FREELLMAPI_VISION_MODEL` | `auto` | Vision model (`auto` = router) |
| `CACHE_TTL` | `3600` | In-memory search cache (seconds) |
| `MAX_DOWNLOAD_MB` | `15` | Maximum image size |

## Docker

```bash
docker build -t image-scraper .
docker run -p 8000:8000 --env-file .env image-scraper
```

## Known limitations

- Respect copyright: `wikimedia`/`openverse` = free licenses,
  `bing`/`google` = check the license on `page_url` before commercial use.
- Scraping is inherently fragile: if a source changes its HTML, it is skipped
  gracefully (`auto` falls back to the others). `bing` + `wikimedia` are usually enough in practice.
- `GET /image` downloads only **one** result (`index`); for a batch, use `POST /download`.
