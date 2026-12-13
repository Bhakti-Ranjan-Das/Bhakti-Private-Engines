# Privasearch deployment guide

This repository contains three independently deployable parts:

1. **Frontend** — Netlify, built from `frontend/`.
2. **API** — FastAPI, built from `backend/`.
3. **Search engine** — SearXNG, built from `searxng/`.

The API cannot search until it can reach a running SearXNG instance. Deploying only the frontend and API is not enough.

## 1. Netlify frontend

The root `netlify.toml` configures the build automatically:

- Base directory: `frontend`
- Build command: `npm run build`
- Publish directory: `dist`

Set this Netlify environment variable:

```text
VITE_API_URL=https://YOUR-BACKEND-DOMAIN
```

For the existing site, the expected value is:

```text
https://privasearch-backend.hostless.app
```

Trigger a new deploy after changing the variable.

## 2. Deploy SearXNG as its own container

Create a separate container app from this same GitHub repository with:

- Build context / working directory: `searxng`
- Dockerfile: `Dockerfile`
- Exposed service port: `8080`
- Health check path: `/`

Add this environment variable in the SearXNG app:

```text
SEARXNG_SECRET=<a-new-long-random-secret>
```

Generate a secret locally with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Copy the public HTTPS URL assigned by the hosting provider. Do not add a trailing path such as `/search`.

## 3. Configure the FastAPI backend

In the backend app, use:

```text
SEARXNG_URL=https://YOUR-SEARXNG-DOMAIN
ALLOWED_ORIGINS=https://bhaktiprivatesearchengine.netlify.app
```

Optional Redis is not required for search to work. If you have a reachable Redis service, set `REDIS_URL`; otherwise leave it unset.

Redeploy the backend after saving the variables.

## 4. Verify the complete connection

Open these URLs in a browser:

1. `https://YOUR-BACKEND-DOMAIN/health` — must show `"status":"ok"` and `"searxng":true`.
2. `https://YOUR-BACKEND-DOMAIN/api/search?q=python&category=general` — must return JSON with a `data.results` array.
3. Open the Netlify site and search for `python`.

If health reports `"searxng":false`, check the SearXNG app's deployment logs, public URL, port 8080, and `SEARXNG_SECRET`. Do not change the Netlify API URL to localhost.

## 5. Local full-stack run

From the project root in PowerShell:

```powershell
Copy-Item .env.example .env
# Edit .env and replace SEARXNG_SECRET with a fresh random value.
docker compose up --build
```

Open:

- Frontend: http://localhost:5173
- Backend docs: http://localhost:8000/docs
- Backend health: http://localhost:8000/health
- SearXNG: http://localhost:8080

## Security notes

- Never commit `.env`, access tokens, or real secrets.
- Rotate any secret previously pasted into a chat or committed to Git.
- Use HTTPS for public services.
- A free hosting tier may sleep, throttle, or change its limits; this repository cannot guarantee always-on free hosting.
