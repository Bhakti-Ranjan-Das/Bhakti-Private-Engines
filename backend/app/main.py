import asyncio
import hashlib
import json
import os
import time
from urllib.parse import urlparse

import httpx
from ddgs import DDGS
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

try:
    from redis.asyncio import Redis
except Exception:
    Redis = None

SEARXNG_URL = os.getenv("SEARXNG_URL", "").rstrip("/")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
ORIGINS = list(dict.fromkeys(
    [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "").split(",") if x.strip()]
    + ["http://localhost:5173", "http://localhost:3000",
       "https://bhaktiprivatesearchengine.netlify.app",
       "https://private-search-engines-34fq.vercel.app"]
))

app = FastAPI(title="Privasearch AI Gateway", version="2.4.0")
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS,
                   allow_credentials=False, allow_methods=["GET", "OPTIONS"],
                   allow_headers=["*"])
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
    return {"service": "Privasearch API", "status": "running",
            "version": "2.4.0", "health": "/health",
            "search": "/api/search?q=python&category=general"}


async def searxng_available():
    if not SEARXNG_URL:
        return False
    try:
        async with httpx.AsyncClient(timeout=4, follow_redirects=True) as client:
            return (await client.get(f"{SEARXNG_URL}/")).status_code == 200
    except httpx.HTTPError:
        return False


@app.get("/health")
async def health():
    return {"status": "ok", "searxng": await searxng_available(),
            "search_providers": ["DDGS metasearch", "Wikipedia fallback"],
            "cache": redis_client is not None}


def normalize(items, engine):
    output, seen = [], set()
    for item in items or []:
        url = item.get("href") or item.get("url") or item.get("content_url") or ""
        if not url or url in seen:
            continue
        seen.add(url)
        output.append({
            "title": item.get("title") or item.get("name") or "Search result",
            "url": url,
            "content": item.get("body") or item.get("description") or item.get("snippet") or "",
            "engine": item.get("engine") or engine,
            "domain": urlparse(url).netloc.lower(),
            "thumbnail": item.get("thumbnail") or item.get("image"),
            "publishedDate": item.get("date") or item.get("published"),
            "score": item.get("score"),
        })
    return output


def normalize_videos(items, engine):
    """Normalize DDGS video records (their canonical URL is in 'content')."""
    output, seen = [], set()
    for item in items or []:
        url = (item.get("content") or item.get("url") or item.get("href") or
               item.get("content_url") or "").strip()
        if not url.startswith(("https://", "http://")) or url in seen:
            continue
        seen.add(url)
        images = item.get("images") or {}
        thumbnail = (item.get("thumbnail") or item.get("image") or
                     (images.get("large") if isinstance(images, dict) else None) or
                     (images.get("medium") if isinstance(images, dict) else None))
        output.append({
            "title": item.get("title") or "Video result",
            "url": url,
            "content": item.get("description") or item.get("body") or "",
            "engine": item.get("provider") or item.get("publisher") or engine,
            "domain": urlparse(url).netloc.lower(),
            "thumbnail": thumbnail,
            "publishedDate": item.get("published") or item.get("date"),
            "score": None,
            "duration": item.get("duration"),
            "embedUrl": item.get("embed_url"),
            "publisher": item.get("publisher") or item.get("provider"),
            "uploader": item.get("uploader"),
            "views": (item.get("statistics") or {}).get("viewCount")
                     if isinstance(item.get("statistics"), dict) else None,
        })
    return output


def ddgs_search(q, category, time_range):
    # DDGS is a metasearch library; auto selects among available engines.
    with DDGS(timeout=20) as client:
        if category == "news":
            items = client.news(q, max_results=20, timelimit=time_range or None)
        elif category == "images":
            items = client.images(q, max_results=20)
        elif category == "videos":
            # DDGS video records store the playable page URL in 'content',
            # not href/url. Use the dedicated video normalizer first.
            try:
                items = client.videos(q, max_results=20, timelimit=time_range or None)
                video_results = normalize_videos(items, "DDGS videos")
                if video_results:
                    return video_results
            except Exception:
                pass

            # Fallback: query video hosts separately; the old combined OR
            # expression was not reliably interpreted by metasearch engines.
            fallback = []
            for host_query in (f"site:youtube.com/watch {q}",
                               f"site:youtu.be {q}", f"site:vimeo.com {q}"):
                try:
                    fallback.extend(client.text(host_query, max_results=10))
                except Exception:
                    continue
            return normalize(fallback, "DDGS video-page fallback")
        else:
            items = client.text(q, max_results=20, timelimit=time_range or None)
    return normalize(items, "DDGS")


def wikipedia_search(q):
    # Keyless, public MediaWiki search. Used only as a dependable general-search
    # fallback if metasearch engines block the server's shared cloud IP.
    headers = {"User-Agent": "PrivaSearch/2.4 (educational search project)"}
    with httpx.Client(timeout=15, follow_redirects=True, headers=headers) as client:
        response = client.get("https://en.wikipedia.org/w/api.php", params={
            "action": "query", "list": "search", "srsearch": q,
            "srlimit": 10, "format": "json", "utf8": 1
        })
        response.raise_for_status()
        entries = response.json().get("query", {}).get("search", [])
    return [{
        "title": item.get("title", "Wikipedia result"),
        "url": "https://en.wikipedia.org/wiki/" + item.get("title", "").replace(" ", "_"),
        "content": item.get("snippet", "").replace("<span class=\"searchmatch\">", "").replace("</span>", ""),
        "engine": "Wikipedia",
        "domain": "en.wikipedia.org",
        "thumbnail": None, "publishedDate": None, "score": None
    } for item in entries]


@app.get("/api/search")
async def search(q: str = Query(..., min_length=1, max_length=500),
                 category: str = Query("general"), language: str = Query("all"),
                 time_range: str = Query(""), pageno: int = Query(1, ge=1, le=50)):
    started = time.perf_counter()
    key = "ps:" + hashlib.sha256(
        f"{q}|{category}|{language}|{time_range}|{pageno}".encode()).hexdigest()
    if redis_client:
        try:
            cached = await redis_client.get(key)
            if cached:
                return {"cached": True, "latency_ms": round((time.perf_counter()-started)*1000, 2),
                        "data": json.loads(cached)}
        except Exception:
            pass

    results, provider, searx_data = [], "", {}
    if SEARXNG_URL:
        params = {"q": q, "format": "json", "categories": category, "pageno": pageno}
        if language != "all":
            params["language"] = language
        if time_range:
            params["time_range"] = time_range
        try:
            async with httpx.AsyncClient(timeout=12, follow_redirects=True) as client:
                response = await client.get(f"{SEARXNG_URL}/search", params=params)
                response.raise_for_status()
                searx_data = response.json()
            results = normalize(searx_data.get("results", []), "SearXNG")
            if results:
                provider = "SearXNG"
        except (httpx.HTTPError, ValueError):
            pass

    if not results:
        try:
            results = await asyncio.to_thread(ddgs_search, q, category, time_range)
            if results:
                provider = "DDGS metasearch"
        except Exception:
            pass

    # Wikipedia is a last-resort source for general queries, not a replacement
    # for news/image/video indexes.
    if not results and category in ("general", "files"):
        try:
            results = await asyncio.to_thread(wikipedia_search, q)
            if results:
                provider = "Wikipedia fallback"
        except Exception:
            pass

    payload = {
        "query": q, "number_of_results": len(results), "results": results,
        "suggestions": searx_data.get("suggestions", []),
        "answers": searx_data.get("answers", []),
        "infoboxes": searx_data.get("infoboxes", []),
        "unresponsive_engines": searx_data.get("unresponsive_engines", []),
        "provider": provider or "No provider returned results",
    }
    if redis_client and results:
        try:
            await redis_client.setex(key, 120, json.dumps(payload))
        except Exception:
            pass
    return {"cached": False, "latency_ms": round((time.perf_counter()-started)*1000, 2),
            "data": payload}


@app.get("/api/engines")
async def engines():
    return {"engines": ["SearXNG (optional)", "DDGS metasearch", "Wikipedia fallback"]}


@app.get("/api/stats")
async def stats():
    return {"architecture": "FastAPI + DDGS metasearch + Wikipedia fallback + optional SearXNG/Redis",
            "privacy": ["no search profile", "no third-party frontend analytics", "self-hostable"],
            "features": ["web", "news", "images", "videos", "optional cached queries"]}
