import asyncio
import hashlib
import json
import os
import time
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse

import httpx
from ddgs import DDGS
from fastapi import FastAPI, HTTPException, Query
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

app = FastAPI(title="Privasearch AI Gateway", version="2.3.0")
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
            "version": "2.3.0", "health": "/health",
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
            "fallback": "DuckDuckGo HTML + DDGS", "cache": redis_client is not None}


class DDGParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []
        self.current = None
        self.capture = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        if tag == "a" and "result__a" in classes:
            self.current = {"title": "", "url": attrs.get("href", ""), "content": ""}
            self.items.append(self.current)
            self.capture = "title"
        elif self.current and tag in ("a", "div", "span") and "result__snippet" in classes:
            self.capture = "content"

    def handle_endtag(self, tag):
        if tag == "a" and self.capture == "title":
            self.capture = None
        if tag in ("div", "span") and self.capture == "content":
            self.capture = None

    def handle_data(self, data):
        if self.current and self.capture:
            self.current[self.capture] += data.strip() + " "


def run_fallback(q, category, time_range):
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
    if category in ("general", "news", "files"):
        with httpx.Client(timeout=12, follow_redirects=True, headers=headers) as client:
            response = client.get("https://html.duckduckgo.com/html/", params={"q": q})
            response.raise_for_status()
        parser = DDGParser()
        parser.feed(response.text)
        results = []
        for item in parser.items:
            raw_url = item["url"]
            parsed = urlparse(raw_url)
            if parsed.netloc.endswith("duckduckgo.com") and parsed.path == "/l/":
                raw_url = parse_qs(parsed.query).get("uddg", [raw_url])[0]
            if not raw_url.startswith("http"):
                continue
            results.append({"title": item["title"].strip() or "Search result",
                "url": raw_url, "content": item["content"].strip(),
                "engine": "DuckDuckGo", "domain": urlparse(raw_url).netloc.lower(),
                "thumbnail": None, "publishedDate": None, "score": None})
        if results:
            return results[:20]
    # Secondary free provider/library fallback.
    with DDGS(timeout=12) as ddgs:
        if category == "news":
            items = ddgs.news(q, max_results=20, timelimit=time_range or None)
        elif category == "images":
            items = ddgs.images(q, max_results=20)
        elif category == "videos":
            items = ddgs.videos(q, max_results=20)
        else:
            items = ddgs.text(q, max_results=20, timelimit=time_range or None)
    results = []
    for item in items or []:
        url = item.get("href") or item.get("url") or item.get("content_url") or item.get("image") or ""
        if not url:
            continue
        results.append({"title": item.get("title") or item.get("name") or "Untitled result",
            "url": url, "content": item.get("body") or item.get("description") or item.get("snippet") or "",
            "engine": "DuckDuckGo", "domain": urlparse(url).netloc.lower(),
            "thumbnail": item.get("thumbnail") or item.get("image"),
            "publishedDate": item.get("date") or item.get("published"), "score": None})
    return results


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

    results, provider, data = [], "SearXNG", {}
    if SEARXNG_URL:
        params = {"q": q, "format": "json", "categories": category, "pageno": pageno}
        if language != "all":
            params["language"] = language
        if time_range:
            params["time_range"] = time_range
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
                response = await client.get(f"{SEARXNG_URL}/search", params=params)
                response.raise_for_status()
                data = response.json()
            seen = set()
            for item in data.get("results", []):
                url = item.get("url", "")
                if not url or url in seen:
                    continue
                seen.add(url)
                results.append({"title": item.get("title") or "Untitled result",
                    "url": url, "content": item.get("content") or "",
                    "engine": item.get("engine") or "SearXNG",
                    "domain": urlparse(url).netloc.lower(), "thumbnail": item.get("thumbnail"),
                    "publishedDate": item.get("publishedDate"), "score": item.get("score")})
        except (httpx.HTTPError, ValueError):
            results = []

    if not results:
        provider = "DuckDuckGo"
        try:
            results = await asyncio.to_thread(run_fallback, q, category, time_range)
        except Exception as exc:
            raise HTTPException(status_code=502,
                detail=f"Free search providers unavailable: {type(exc).__name__}: {str(exc)[:180]}") from exc

    payload = {"query": q, "number_of_results": len(results), "results": results,
               "suggestions": data.get("suggestions", []), "answers": data.get("answers", []),
               "infoboxes": data.get("infoboxes", []),
               "unresponsive_engines": data.get("unresponsive_engines", []),
               "provider": provider}
    if redis_client:
        try:
            await redis_client.setex(key, 60, json.dumps(payload))
        except Exception:
            pass
    return {"cached": False, "latency_ms": round((time.perf_counter()-started)*1000, 2),
            "data": payload}


@app.get("/api/engines")
async def engines():
    return {"engines": ["DuckDuckGo"]}


@app.get("/api/stats")
async def stats():
    return {"architecture": "SearXNG (optional) + FastAPI + DuckDuckGo fallback + optional Redis",
            "privacy": ["no search profile", "no third-party frontend analytics", "self-hostable"],
            "features": ["web", "news", "images", "videos", "optional cached queries"]}
