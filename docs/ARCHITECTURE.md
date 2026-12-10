# Architecture

```text
Browser
  |
  v
React/Vite UI :5173
  |
  v
FastAPI Privacy Gateway :8000
  |-------------------|
  v                   v
Redis cache        SearXNG :8080
                      |
          configured upstream engines

Search flow:
1. Browser sends only the query to the self-hosted gateway.
2. Gateway checks a short-lived Redis cache.
3. Gateway asks SearXNG for JSON results.
4. Gateway removes duplicate URLs and normalizes metadata.
5. Browser receives a clean result model.

Privacy boundary:
- Client-side UI has no advertising/analytics SDK.
- Search history is not persisted by the application.
- Redis cache expires after 60 seconds.
- Public deployment should add TLS, rate limiting and authentication for administration.
