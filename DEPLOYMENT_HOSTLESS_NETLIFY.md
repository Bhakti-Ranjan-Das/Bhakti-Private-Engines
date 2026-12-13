# Hostless + Netlify deployment

This repository is split into two independently deployed services. The FastAPI backend does not start SearXNG automatically.

## 1. Deploy SearXNG as its own Hostless app

Create a second Hostless app from this same GitHub repository:

- Repository: `Bhakti-Ranjan-Das/Bhakti-Private-Engines`
- Branch: `main`
- Working directory / build context: `/searxng`
- Dockerfile: `Dockerfile`
- Container port: `8080`

Add these environment variables to the SearXNG app:

- `SEARXNG_SECRET`: a newly generated random secret (keep it private; do not commit it)
- `SEARXNG_BASE_URL`: the public HTTPS URL Hostless assigns to this SearXNG app, ending in `/`
- `SEARXNG_PORT`: `8080`
- `SEARXNG_BIND_ADDRESS`: `0.0.0.0`
- `SEARXNG_LIMITER`: `false` for this initial deployment (rate limiting needs a Valkey service)

Wait for the app to become healthy. Open its public URL in a browser; it should show the SearXNG page.

## 2. Connect the existing FastAPI backend

In the existing Hostless app `privasearch-backend`, set:

- `SEARXNG_URL`: the SearXNG app's public HTTPS URL, without a trailing slash
- `ALLOWED_ORIGINS`: `https://bhaktiprivatesearchengine.netlify.app`

Redis is optional. Do not set `REDIS_URL` unless a Redis-compatible service is actually deployed and reachable.

Redeploy the backend after saving the variables.

## 3. Verify

Open:

- `https://YOUR-BACKEND-URL/health` — should return `"status":"ok"` and `"searxng":true`.
- `https://YOUR-BACKEND-URL/api/search?q=python&category=general` — should return JSON search results.

Then open the Netlify site and search for `python`.

## Notes

- Netlify's `VITE_API_URL` must remain set to the existing backend URL: `https://privasearch-backend.hostless.app`.
- The SearXNG URL is a separate service URL; it is not the backend URL.
- Do not put secrets in GitHub or in frontend variables. Set `SEARXNG_SECRET` only in Hostless.
- With the initial `SEARXNG_LIMITER=false` setting, the public SearXNG endpoint has no SearXNG rate limiter. Do not share it widely; add a Valkey-backed limiter or an access-control layer before treating it as a hardened public service.
- Hostless free resource quotas and sleep/availability policies can change. Check the current app resource estimate before deploying a second service.
