# Privasearch AI — Private Search Engine

An advanced, self-hostable private search experience inspired by the architecture demonstrated in NetworkChuck's private-search-engine video, but implemented as an original project with its own UI and privacy gateway.

## Stack
- **SearXNG** — privacy-oriented metasearch backend
- **FastAPI** — private API gateway, normalization, caching and health endpoints
- **Redis** — short-lived server-side query cache
- **React + Vite** — custom search UI
- **Docker Compose** — one-command local deployment

## Features
- Web, News, Images, Videos and Files categories
- SearXNG JSON API behind a same-origin-friendly FastAPI gateway
- Result deduplication and domain extraction
- 60-second Redis query cache
- Search latency indicator
- Private/self-hostable architecture
- No client-side analytics or advertising SDK
- Health and engine endpoints
- Production-oriented container separation

## Run on Windows
Install Docker Desktop first. Then:

```powershell
cd "C:\path\to\privasearch_pro"
Copy-Item .env.example .env
docker compose up --build
```

Open:
- UI: http://localhost:5173
- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/health
- SearXNG admin/search UI: http://localhost:8080

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for the three-service cloud setup (Netlify frontend, FastAPI API, and SearXNG container), required environment variables, and end-to-end health checks.

## Important
This project is a private **metasearch** engine, like the architecture in the reference video. It does not claim to reproduce Google's independent web index. SearXNG queries the engines configured in its settings.

Before exposing it to the public internet:
1. Change `server.secret_key` in `searxng/settings.yml` to a strong random value.
2. Put the stack behind HTTPS/reverse proxy.
3. Enable SearXNG rate limiting and appropriate bot protection.
4. Restrict admin/debug endpoints.
5. Review upstream engine privacy/terms.

## Project structure

```text
privasearch_pro/
├── backend/
│   ├── app/main.py
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/main.jsx
│   ├── src/style.css
│   └── package.json
├── searxng/
│   ├── settings.yml
│   └── limiter.toml
├── docker-compose.yml
└── README.md
```
