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
| GET | `/health` | Status + available sources and vision providers |
| GET | `/providers` | Vision providers, their API/model/base URL and whether they are configured (no keys) |
| GET | `/search?q=logo google&limit=5&source=auto&safe=moderate` | JSON: list of images (title, `image_url`, `page_url`, source, dimensions) |
| GET | `/image?q=logo google&index=0` | **Image bytes** (ideal for `<img>` or LLM vision). Headers `X-Image-URL`, `X-Page-URL` |
| GET | `/proxy?url=https://…` | Proxies an image (anti-hotlink, checks type + size ≤ 15 MB) |
| POST | `/download` `{"query":"logo google","limit":3}` | Saves to `./downloads`, returns paths + URLs |
| GET/POST | `/best?q=logo google&limit=8&download=false&provider=auto` | **Best image selection by LLM vision** |
| GET | `/tool-schema` | Function-calling schema ready to paste into an LLM agent |

`safe`: `off` | `moderate` (default) | `strict`.

## Examples

```bash
# 1. Search (JSON)
curl "http://localhost:8000/search?q=logo%20google&limit=5"

# 2. Download the best image directly
curl "http://localhost:8000/image?q=logo%20google" -o logo-google.png

# 3. Best image according to a vision LLM (auto provider)
curl "http://localhost:8000/best?q=logo%20google&limit=8"

# 4. Force a specific vision provider
curl "http://localhost:8000/best?q=logo%20google&provider=openai"
curl "http://localhost:8000/best?q=logo%20google&provider=claude"
curl "http://localhost:8000/best?q=logo%20google&provider=ollama"

# 5. Inspect configured providers
curl "http://localhost:8000/providers"

# 6. Save locally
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

## Smart selection (`/best`)

`/best` sends up to `VISION_MAX_IMAGES` candidates to a **vision model** via the
selected provider, which responds `{"best_index": N, "reason": "..."}`.

The `provider` query parameter (or `provider` in the POST body) selects the
provider. `auto` (the default, also set by `VISION_PROVIDER`) tries each
configured provider in order and uses the first successful vision answer.
Aliases such as `claude`, `google`, `zen`, `go` and `custom` are accepted.
An unknown name returns HTTP 400.

If no vision provider answers, `/best` **still returns HTTP 200** with the first
result and `method: "heuristic"`. A successful answer has
`method: "llm:<provider>:<model>"` (e.g. `llm:openai:gpt-4o-mini`).

### Vision providers

| Provider name | API | Key variable | Default model | Default base URL |
|---|---|---|---|---|
| `auto` | — | — | — | Tries the providers below in order |
| `freellmapi` | Chat Completions | `FREELLMAPI_API_KEY` (optional) | `auto` | `http://localhost:3001/v1` |
| `openai` | Chat Completions | `OPENAI_API_KEY` | `gpt-4o-mini` | `https://api.openai.com/v1` |
| `anthropic` (`claude`) | Messages | `ANTHROPIC_API_KEY` | `claude-haiku-4-5` | `https://api.anthropic.com` |
| `gemini` (`google`) | generateContent | `GEMINI_API_KEY` or `GOOGLE_API_KEY` | `gemini-2.5-flash` | `https://generativelanguage.googleapis.com/v1beta` |
| `opencode-zen` (`zen`) | Chat Completions | `OPENCODE_ZEN_API_KEY` or `OPENCODE_API_KEY` | `glm-5.3-flash` | `https://opencode.ai/inference/openai/v1` |
| `opencode-go` (`go`) | Chat Completions | `OPENCODE_GO_API_KEY` or `OPENCODE_API_KEY` | `glm-5.3-flash` | `https://opencode.ai/inference/go/openai/v1` |
| `ollama` | Ollama chat | none by default (`OLLAMA_API_KEY` optional) | `llava` | `http://localhost:11434` |
| `openai-compatible` (`custom`) | Chat Completions | `OPENAI_COMPATIBLE_API_KEY` (optional) | `auto` | set `OPENAI_COMPATIBLE_BASE_URL` |

FreeLLMAPI is kept as a regular OpenAI-compatible provider for backward
compatibility; it is tried first in `auto` mode. Claude, Gemini and Ollama use
their native APIs; OpenAI, OpenCode Zen/Go, FreeLLMAPI and `openai-compatible`
share the Chat Completions implementation. Any other provider exposing a
`/chat/completions` endpoint works through `openai-compatible` (set a custom
base URL, key and model).

See `examples/llm_tool_openai.py` for an agent that combines the `search_image`
tool (this API) + a vision model, and `examples/example_providers.py` for the
provider endpoints.

## Configuration

| Var | Default | Role |
|---|---|---|
| `PORT` | `8000` | Indicative port |
| `VISION_PROVIDER` | `auto` | Default provider for `/best` |
| `VISION_TIMEOUT` | `60` | HTTP timeout per vision request (seconds) |
| `VISION_MAX_IMAGES` | `8` | Maximum images sent to the vision model |
| `VISION_IMAGE_MAX_MB` | `2` | Maximum size of each downloaded thumbnail |
| `OPENAI_BASE_URL` / `OPENAI_API_KEY` / `OPENAI_VISION_MODEL` | see table above | OpenAI |
| `ANTHROPIC_BASE_URL` / `ANTHROPIC_API_KEY` / `ANTHROPIC_VISION_MODEL` | see table above | Claude |
| `GEMINI_BASE_URL` / `GEMINI_API_KEY` / `GEMINI_VISION_MODEL` | see table above | Gemini (`GOOGLE_API_KEY` also accepted) |
| `OPENCODE_ZEN_BASE_URL` / `OPENCODE_ZEN_API_KEY` / `OPENCODE_ZEN_VISION_MODEL` | see table above | OpenCode Zen (`OPENCODE_API_KEY` also accepted) |
| `OPENCODE_GO_BASE_URL` / `OPENCODE_GO_API_KEY` / `OPENCODE_GO_VISION_MODEL` | see table above | OpenCode Go (`OPENCODE_API_KEY` also accepted) |
| `OLLAMA_BASE_URL` / `OLLAMA_API_KEY` / `OLLAMA_VISION_MODEL` | see table above | Ollama |
| `OPENAI_COMPATIBLE_BASE_URL` / `OPENAI_COMPATIBLE_API_KEY` / `OPENAI_COMPATIBLE_MODEL` | empty / empty / `auto` | Custom endpoint |
| `FREELLMAPI_BASE_URL` / `FREELLMAPI_API_KEY` / `FREELLMAPI_VISION_MODEL` | `http://localhost:3001/v1` / empty / `auto` | FreeLLMAPI |
| `CACHE_TTL` | `3600` | In-memory search cache (seconds) |
| `MAX_DOWNLOAD_MB` | `15` | Maximum image size for downloads/proxy |

Copy `.env.example` to `.env` and fill only the providers you intend to use.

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
- Vision quality depends on the selected model and on the images being publicly reachable.
