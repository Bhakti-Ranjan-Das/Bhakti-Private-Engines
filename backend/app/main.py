import hashlib
import json
import os
import time
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

try:
    from redis.asyncio import Redis
except Exception:
    Redis = None

SEARXNG_URL = os.getenv("SEARXNG_URL", "http://localhost:8080").rstrip("/")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
ORIGINS = list(
    dict.fromkeys(
        [
            origin.strip()
            for origin in os.getenv(
                "ALLOWED_ORIGINS",
                "http://localhost:5173,http://localhost:3000",
            ).split(",")
            if origin.strip()
        ]
        + ["https://bhaktiprivatesearchengine.netlify.app"]
    )
)

app = FastAPI(title="Privasearch AI Gateway", version="2.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)

redis_client = None


@app.on_event("startup")
async def startup():
    global redis_client
    if Redis and os.getenv("REDIS_URL"):
        try:
            redis_client = Redis.from_url(REDIS_URL, decode_responses=True)
            await redis_client.ping()
        except Exception:
            redis_client = None


@app.on_event("shutdown")
async def shutdown():
    if redis_client:
        await redis_client.aclose()


@app.get("/")
async def root():
    return {
        "service": "Privasearch API",
        "status": "running",
        "health": "/health",
        "search": "/api/search?q=python&category=general",
    }


@app.get("/health")
async def health():
    searxng_ok = False
    try:
        # SearXNG serves its UI at /. /config is not a reliable health endpoint.
        async with httpx.AsyncClient(timeout=5, follow_redirects=True) as client:
            response = await client.get(f"{SEARXNG_URL}/")
            searxng_ok = response.status_code == 200
    except httpx.HTTPError:
        searxng_ok = False

    return {
        "status": "ok",
        "searxng": searxng_ok,
        "cache": redis_client is not None,
    }


@app.get("/api/search")
async def search(
    q: str = Query(..., min_length=1, max_length=500),
    category: str = Query("general"),
    language: str = Query("all"),
    time_range: str = Query(""),
    pageno: int = Query(1, ge=1, le=50),
):
    started = time.perf_counter()
    cache_key = "ps:" + hashlib.sha256(
        f"{q}|{category}|{language}|{time_range}|{pageno}".encode()
    ).hexdigest()

    if redis_client:
        try:
            cached = await redis_client.get(cache_key)
            if cached:
                return {
                    "cached": True,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                    "data": json.loads(cached),
                }
        except Exception:
            pass

    params = {
        "q": q,
        "format": "json",
        "categories": category,
        "pageno": pageno,
    }
    if language != "all":
        params["language"] = language
    if time_range:
        params["time_range"] = time_range

    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            response = await client.get(f"{SEARXNG_URL}/search", params=params)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"SearXNG returned HTTP {exc.response.status_code}. Check its JSON format setting and deployment logs.",
        ) from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Cannot reach SearXNG at the configured SEARXNG_URL: {type(exc).__name__}.",
        ) from exc

    results = []
    seen = set()
    for item in data.get("results", []):
        url = item.get("url", "")
        if not url:
            continue
        host = urlparse(url).netloc.lower()
        key = hashlib.sha256(url.split("#")[0].encode()).hexdigest()
        if key in seen:
            continue
        seen.add(key)
        results.append(
            {
                "title": item.get("title") or "Untitled result",
                "url": url,
                "content": item.get("content") or "",
                "engine": item.get("engine") or "",
                "domain": host,
                "thumbnail": item.get("thumbnail"),
                "publishedDate": item.get("publishedDate"),
                "score": item.get("score"),
            }
        )

    payload = {
        "query": q,
        "number_of_results": len(results),
        "results": results,
        "suggestions": data.get("suggestions", []),
        "answers": data.get("answers", []),
        "infoboxes": data.get("infoboxes", []),
        "unresponsive_engines": data.get("unresponsive_engines", []),
    }

    if redis_client:
        try:
            await redis_client.setex(cache_key, 60, json.dumps(payload))
        except Exception:
            pass

    return {
        "cached": False,
        "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        "data": payload,
    }


@app.get("/api/engines")
async def engines():
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
            response = await client.get(
                f"{SEARXNG_URL}/search",
                params={"q": "privasearch", "format": "json", "categories": "general"},
            )
            response.raise_for_status()
            data = response.json()
        names = sorted(
            {
                item.get("engine")
                for item in data.get("results", [])
                if item.get("engine")
            }
        )
        return {"engines": names}
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=502, detail="SearXNG is unavailable.") 


@app.get("/api/stats")
async def stats():
    return {
        "architecture": "SearXNG + FastAPI + optional Redis",
        "privacy": [
            "no search profile",
            "no third-party frontend analytics",
            "self-hostable",
        ],
        "features": ["web", "images", "news", "videos", "files", "optional cached queries"],
    }
