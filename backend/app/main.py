import hashlib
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
ORIGINS = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")]

app = FastAPI(title="Privasearch AI Gateway", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
redis_client = None

@app.on_event("startup")
async def startup():
    global redis_client
    if Redis:
        try:
            redis_client = Redis.from_url(REDIS_URL, decode_responses=True)
            await redis_client.ping()
        except Exception:
            redis_client = None

@app.on_event("shutdown")
async def shutdown():
    if redis_client:
        await redis_client.close()

@app.get("/health")
async def health():
    searx = False
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            r = await client.get(f"{SEARXNG_URL}/config")
            searx = r.status_code == 200
    except Exception:
        pass
    return {"status": "ok", "searxng": searx, "cache": redis_client is not None}

@app.get("/api/search")
async def search(
    q: str = Query(..., min_length=1, max_length=500),
    category: str = Query("general"),
    language: str = Query("all"),
    time_range: str = Query(""),
    pageno: int = Query(1, ge=1, le=50),
):
    started = time.perf_counter()
    cache_key = "ps:" + hashlib.sha256(f"{q}|{category}|{language}|{time_range}|{pageno}".encode()).hexdigest()
    if redis_client:
        cached = await redis_client.get(cache_key)
        if cached:
            return {"cached": True, "latency_ms": round((time.perf_counter() - started) * 1000, 2), "data": __import__('json').loads(cached)}

    params = {"q": q, "format": "json", "categories": category, "pageno": pageno}
    if language != "all": params["language"] = language
    if time_range: params["time_range"] = time_range
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            response = await client.get(f"{SEARXNG_URL}/search", params=params)
            response.raise_for_status()
            data = response.json()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Search backend unavailable: {exc}")

    results = []
    seen = set()
    for item in data.get("results", []):
        url = item.get("url", "")
        host = urlparse(url).netloc.lower()
        key = hashlib.sha256(url.split("#")[0].encode()).hexdigest()
        if not url or key in seen:
            continue
        seen.add(key)
        results.append({
            "title": item.get("title") or "Untitled result",
            "url": url,
            "content": item.get("content") or "",
            "engine": item.get("engine") or "",
            "domain": host,
            "thumbnail": item.get("thumbnail"),
            "publishedDate": item.get("publishedDate"),
            "score": item.get("score"),
        })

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
        await redis_client.setex(cache_key, 60, __import__('json').dumps(payload))
    return {"cached": False, "latency_ms": round((time.perf_counter() - started) * 1000, 2), "data": payload}

@app.get("/api/engines")
async def engines():
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{SEARXNG_URL}/config")
            r.raise_for_status()
            cfg = r.json()
        return {"engines": [e.get("name") for e in cfg.get("engines", []) if e.get("name")]}
    except Exception:
        return {"engines": []}

@app.get("/api/stats")
async def stats():
    return {"architecture": "SearXNG + FastAPI + Redis", "privacy": ["no search profile", "no third-party frontend analytics", "self-hostable"], "features": ["web", "images", "news", "videos", "files", "cached queries"]}
