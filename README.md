# Image Scraper API

API HTTP qui **recherche des images à partir d'une description** (ex : `logo google`) et les **télécharge**.
Aucune clé d'API image requise : les sources gratuites sont interrogées en direct.

Exemple : `GET /image?q=logo google` → retourne directement les bytes du logo Google.

## Sources (sans clé)

| Source | Fiabilité | Notes |
|---|---|---|
| `bing` | ✅ bonne | Grand index, couvre logos/photos. Workhorse par défaut |
| `wikimedia` | ✅ bonne | Commons, images **libres de droits** |
| `openverse` | ⚠️ variable | API publique WordPress (anonyme limité, parfois lent/injoignable) |
| `duckduckgo` | ⚠️ best-effort | Souvent anti-bot depuis un serveur (403) → fallback auto |
| `google` | ⚠️ best-effort | HTML quasi plus scrapable sans JS → fallback auto |
| `auto` (défaut) | ✅ | Interroge tout en parallèle, déduplique, timeout 18 s/source |

## Démarrage rapide

```powershell
cd "C:\Users\Denos\Documents\Projets\Image Scraper"
pip install -r requirements.txt
copy .env.example .env   # optionnel
python -m uvicorn app.main:app --port 8001
# Docs interactives : http://localhost:8000/docs
```

> ⚠️ Si le port 8000 est déjà pris, utilisez `--port 8001`.

## Endpoints

| Méthode | Route | Usage |
|---|---|---|
| GET | `/health` | Statut + sources dispo |
| GET | `/search?q=logo google&limit=5&source=auto&safe=moderate` | JSON : liste d'images (titre, `image_url`, `page_url`, source, dimensions) |
| GET | `/image?q=logo google&index=0` | **Bytes de l'image** (idéal `<img>` ou LLM vision). Headers `X-Image-URL`, `X-Page-URL` |
| GET | `/proxy?url=https://…` | Proxifie une image (anti-hotlink, vérifie type + taille ≤ 15 Mo) |
| POST | `/download` `{"query":"logo google","limit":3}` | Sauvegarde dans `./downloads`, retourne chemins + URLs |
| GET/POST | `/best?q=logo google&limit=8&download=false` | **Sélection de la meilleure image par LLM vision** (FreeLLMAPI) |
| GET | `/tool-schema` | Schéma function-calling prêt pour un agent LLM |

`safe` : `off` | `moderate` (défaut) | `strict`.

## Exemples

```bash
# 1. Chercher (JSON)
curl "http://localhost:8000/search?q=logo%20google&limit=5"

# 2. Télécharger la meilleure image directement
curl "http://localhost:8000/image?q=logo%20google" -o logo-google.png

# 3. Meilleure image selon un LLM vision (via FreeLLMAPI)
curl "http://localhost:8000/best?q=logo%20google&limit=8"

# 4. Sauvegarde locale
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

## Sélection intelligente via FreeLLMAPI (`/best`)

`/best` envoie les candidats à un **modèle vision** via votre serveur FreeLLMAPI
(OpenAI-compatible, `model: "auto"` → le routeur choisit le meilleur modèle vision dispo)
qui répond `{"best_index": N, "reason": "..."}`.

Configuration (`.env`) :

```
FREELLMAPI_BASE_URL=http://localhost:3001/v1
FREELLMAPI_API_KEY=<clé créée dans le dashboard FreeLLMAPI>
FREELLMAPI_VISION_MODEL=auto
```

Sans clé / serveur injoignable : fallback automatique sur le 1er résultat
(champ `method: "heuristic"` au lieu de `"llm:..."`).

Voir `examples/llm_tool_openai.py` pour un agent qui combine
le tool `search_image` (cette API) + un modèle vision FreeLLMAPI.

## Configuration

| Var | Défaut | Rôle |
|---|---|---|
| `PORT` | `8000` | Port indicatif |
| `FREELLMAPI_BASE_URL` | `http://localhost:3001/v1` | Serveur FreeLLMAPI |
| `FREELLMAPI_API_KEY` | `` | Clé FreeLLMAPI (requise, sinon `/best` = heuristique) |
| `FREELLMAPI_VISION_MODEL` | `auto` | Modèle vision (`auto` = routeur) |
| `CACHE_TTL` | `3600` | Cache mémoire des recherches (s) |
| `MAX_DOWNLOAD_MB` | `15` | Taille max image |

## Docker

```bash
docker build -t image-scraper .
docker run -p 8000:8000 --env-file .env image-scraper
```

## Limites connues

- Respectez les droits d'auteur : `wikimedia`/`openverse` = licences libres,
  `bing`/`google` = vérifiez la licence sur la `page_url` avant usage commercial.
- Scraping fragile par nature : si une source change son HTML, elle est ignorée
  gracieusement (`auto` bascule sur les autres). `bing` + `wikimedia` suffisent en pratique.
- `GET /image` ne télécharge **qu'un** résultat (`index`) ; pour un lot, utilisez `POST /download`.
