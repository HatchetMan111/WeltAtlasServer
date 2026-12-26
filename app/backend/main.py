"""WeltAtlas – FastAPI-Backend.

Liefert die Live-Module (Wirtschaft, Wikipedia, Wetter, Erdbeben, Nachrichten),
die gebündelten Länder-/Kartendaten und die gebaute React-UI (SPA-Fallback).
"""

from __future__ import annotations

import asyncio
import logging
import mimetypes
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from cache import CacheStore
from config import (
    APP_NAME,
    APP_VERSION,
    COUNTRIES_FILE,
    DATA_DIR,
    DEFAULT_LANG,
    LANGS,
    STATIC_DIR,
)
from countries import CountryStore
from sources import source_list
from upstream import Upstream, iso

logger = logging.getLogger("weltatlas")

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("application/geo+json", ".geojson")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("image/svg+xml", ".svg")

state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(
        level=os.getenv("WELTATLAS_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    cache = CacheStore(DATA_DIR / "cache.sqlite3")
    countries = CountryStore(COUNTRIES_FILE)
    upstream = Upstream(cache)
    state.update(cache=cache, countries=countries, upstream=upstream)
    logger.info("WeltAtlas %s gestartet – %d Länder, Daten: %s, Static: %s", APP_VERSION, len(countries), DATA_DIR, STATIC_DIR)
    try:
        yield
    finally:
        cache.close()


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=600)


def norm_lang(lang: str | None) -> str:
    value = (lang or DEFAULT_LANG).lower()[:2]
    return value if value in LANGS else DEFAULT_LANG


@app.middleware("http")
async def headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/") or request.url.path == "/health":
        response.headers["Cache-Control"] = "no-store"
    return response


def build_info() -> dict:
    return {
        "app": APP_NAME,
        "version": APP_VERSION,
        "build": os.getenv("WELTATLAS_BUILD", "dev"),
        "languages": list(LANGS),
        "default_lang": DEFAULT_LANG,
    }


@app.get("/health")
async def health():
    cache = state.get("cache")
    countries = state.get("countries")
    payload = {"status": "ok", **build_info()}
    if cache is not None:
        payload["cache"] = cache.stats()
    if countries is not None:
        payload["countries"] = len(countries)
    return payload


@app.get("/api/meta")
async def api_meta(lang: str = DEFAULT_LANG):
    lang = norm_lang(lang)
    countries = state["countries"]
    cache = state["cache"]
    return {
        **build_info(),
        "lang": lang,
        "countries": len(countries),
        "data_as_of": countries.as_of,
        "cache": cache.stats(),
        "server_time": iso(None),
    }


@app.get("/api/countries")
async def api_countries(lang: str = DEFAULT_LANG):
    lang = norm_lang(lang)
    countries: CountryStore = state["countries"]
    items = countries.list_for_frontend(lang)
    return {"as_of": countries.as_of, "count": len(items), "lang": lang, "countries": items}


@app.get("/api/sources")
async def api_sources(lang: str = DEFAULT_LANG):
    lang = norm_lang(lang)
    countries: CountryStore = state["countries"]
    return {
        "as_of": countries.as_of,
        "lang": lang,
        "sources": source_list(lang),
    }


def _safe_module(result, source: str, name: str) -> dict:
    if isinstance(result, Exception):
        logger.error("Modul %s fehlgeschlagen: %s", name, result)
        return {"status": "error", "source": source, "error": "Interner Fehler im Modul."}
    return result


@app.get("/api/country/{code}")
async def api_country(code: str, lang: str = DEFAULT_LANG):
    lang = norm_lang(lang)
    countries: CountryStore = state["countries"]
    upstream: Upstream = state["upstream"]
    country = countries.get(code)
    if country is None:
        raise HTTPException(status_code=404, detail={"error": "country_not_found", "code": code})

    base = CountryStore.public(country, lang)
    wiki_r, econ_r, weather_r, quake_r, news_r = await asyncio.gather(
        upstream.wikipedia(country, lang),
        upstream.economy(country, lang),
        upstream.weather(country, lang),
        upstream.quakes_country(country, lang),
        upstream.news_country(country, lang),
        return_exceptions=True,
    )
    about = _safe_module(wiki_r, "wikipedia", "about")
    economy = _safe_module(econ_r, "worldbank", "economy")
    weather = _safe_module(weather_r, "openmeteo", "weather")
    quakes = _safe_module(quake_r, "usgs", "quakes")
    news = _safe_module(news_r, "googlenews", "news")

    # Bevölkerungszahl aus der Weltbank (aktueller als der Snapshot) für den Steckbrief
    try:
        latest_pop = economy.get("indicators", {}).get("population", {}).get("latest")
        if latest_pop:
            base["population_live"] = {
                "value": latest_pop["value"],
                "year": latest_pop["year"],
                "source": "worldbank",
            }
    except Exception:  # noqa: BLE001 – Steckbrief bleibt sonst mit Snapshot-Wert nutzbar
        pass

    source_ids = ["restcountries", "naturalearth"]
    for mod, sid in ((about, "wikipedia"), (economy, "worldbank"), (weather, "openmeteo"), (quakes, "usgs"), (news, "googlenews")):
        if sid not in source_ids:
            source_ids.append(sid)
    if economy.get("fx", {}).get("status") == "ok" and "frankfurter" not in source_ids:
        source_ids.append("frankfurter")

    modules = {
        "about": about,
        "economy": economy,
        "weather": weather,
        "quakes": quakes,
        "news": news,
    }
    any_stale = any(m.get("status") in ("stale", "error") for m in modules.values())
    return {
        "lang": lang,
        "as_of": iso(None),
        "data_as_of": countries.as_of,
        "country": base,
        "modules": modules,
        **modules,
        "sources": source_list(lang, source_ids),
        "status": "partial" if any_stale else "ok",
    }


@app.get("/api/world")
async def api_world(lang: str = DEFAULT_LANG):
    lang = norm_lang(lang)
    countries: CountryStore = state["countries"]
    upstream: Upstream = state["upstream"]
    news_r, quakes_r = await asyncio.gather(
        upstream.news_world(lang), upstream.quakes_world(lang), return_exceptions=True
    )
    news = _safe_module(news_r, "googlenews", "world_news")
    quakes = _safe_module(quakes_r, "usgs", "world_quakes")
    any_stale = any(m.get("status") in ("stale", "error") for m in (news, quakes))
    return {
        "lang": lang,
        "as_of": iso(None),
        "stats": {"countries": len(countries)},
        "news": news,
        "quakes": quakes,
        "sources": source_list(lang, ["googlenews", "usgs", "naturalearth", "restcountries"]),
        "status": "partial" if any_stale else "ok",
    }


# ── Statische Auslieferung (React-Build + SPA-Fallback) ─────────────────────
NO_CACHE_NAMES = {"sw.js", "manifest.webmanifest", "index.html"}


def _static_response(candidate: Path, rel: str) -> Response:
    media = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
    headers = {}
    if candidate.name in NO_CACHE_NAMES:
        headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    elif rel.startswith("assets/"):
        headers["Cache-Control"] = "public, max-age=31536000, immutable"
    else:
        headers["Cache-Control"] = "public, max-age=86400"
    return FileResponse(candidate, media_type=media, headers=headers)


@app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def spa(full_path: str):
    dist = STATIC_DIR
    index = dist / "index.html"
    if not dist.is_dir() or not index.is_file():
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        return JSONResponse(
            {"error": "frontend_not_built", "hint": "Im Projekt: cd app/frontend && npm ci && npm run build"},
            status_code=503,
        )
    rel = full_path.lstrip("/")
    if rel.startswith("api/") or rel == "api":
        raise HTTPException(status_code=404, detail="Not found")
    if rel:
        candidate = (dist / rel).resolve()
        try:
            candidate.relative_to(dist.resolve())
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid path")
        if candidate.is_file():
            return _static_response(candidate, rel)
        # Fehlende Datei mit Endung (z. B. altes JS-Bundle) → 404, nicht index.html
        if Path(rel).suffix:
            raise HTTPException(status_code=404, detail="Not found")
    # SPA-Route (/de/, /en/country/au, …) → index.html, nie cachen
    return FileResponse(index, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/") or exc.status_code >= 500:
        detail = exc.detail
        if isinstance(detail, dict):
            return JSONResponse(detail, status_code=exc.status_code)
        return JSONResponse({"error": str(detail)}, status_code=exc.status_code)
    return JSONResponse({"error": "not_found"}, status_code=exc.status_code)
