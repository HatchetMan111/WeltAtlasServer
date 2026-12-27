"""WeltAtlas – FastAPI-Backend.

Liefert die Live-Module (Wirtschaft, Wikipedia, Wetter, Erdbeben, Nachrichten),
die gebündelten Länder-/Kartendaten und die gebaute React-UI (SPA-Fallback).
"""

from __future__ import annotations

import asyncio
import logging
import mimetypes
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from cache import CacheStore
from cities import CityStore
from config import (
    APP_NAME,
    APP_VERSION,
    CITIES_FILE,
    COUNTRIES_FILE,
    DATA_DIR,
    DEFAULT_LANG,
    LANGS,
    STATIC_DIR,
)
from countries import CountryStore
from feeds import build_rss, news_items, quake_items
from sources import source_list
from upstream import WB_INDICATORS, Upstream, iso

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
    cities = CityStore(CITIES_FILE)
    cities.set_countries(countries)
    upstream = Upstream(cache)
    state.update(cache=cache, countries=countries, cities=cities, upstream=upstream)
    logger.info(
        "WeltAtlas %s gestartet – %d Länder, %d Städte, Daten: %s, Static: %s",
        APP_VERSION, len(countries), cities.count(), DATA_DIR, STATIC_DIR,
    )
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


ALL_MODULES = ("about", "economy", "weather", "quakes", "news")
MODULE_SOURCE = {
    "about": "wikipedia",
    "economy": "worldbank",
    "weather": "openmeteo",
    "quakes": "usgs",
    "news": "googlenews",
}


@app.get("/api/country/{code}")
async def api_country(code: str, lang: str = DEFAULT_LANG, modules: str | None = None):
    lang = norm_lang(lang)
    countries: CountryStore = state["countries"]
    cities: CityStore = state["cities"]
    upstream: Upstream = state["upstream"]
    country = countries.get(code)
    if country is None:
        raise HTTPException(status_code=404, detail={"error": "country_not_found", "code": code})

    requested = ALL_MODULES
    if modules:
        wanted = {m.strip() for m in modules.split(",") if m.strip()}
        picked = tuple(m for m in ALL_MODULES if m in wanted)
        if picked:
            requested = picked

    base = CountryStore.public(country, lang)
    city_items = cities.for_country(country["id"])

    loaders = {
        "about": lambda: upstream.wikipedia(country, lang),
        "economy": lambda: upstream.economy(country, lang),
        "weather": lambda: upstream.weather(country, lang),
        "quakes": lambda: upstream.quakes_country(country, lang),
        "news": lambda: upstream.news_country(country, lang),
    }
    names = [m for m in ALL_MODULES if m in requested]
    results = await asyncio.gather(*[loaders[m]() for m in names], return_exceptions=True)
    mods: dict[str, dict] = {}
    for name, res in zip(names, results):
        mods[name] = _safe_module(res, MODULE_SOURCE[name], name)

    # Bevölkerungszahl aus der Weltbank (aktueller als der Snapshot) für den Steckbrief
    economy = mods.get("economy")
    if economy:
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
    if city_items:
        source_ids.append("geonames")
    for name in names:
        sid = MODULE_SOURCE[name]
        if sid not in source_ids:
            source_ids.append(sid)
    if economy and economy.get("fx", {}).get("status") == "ok" and "frankfurter" not in source_ids:
        source_ids.append("frankfurter")

    any_stale = any(m.get("status") in ("stale", "error") for m in mods.values())
    return {
        "lang": lang,
        "as_of": iso(None),
        "data_as_of": countries.as_of,
        "country": base,
        "modules": mods,
        **mods,
        "cities": {
            "status": "ok",
            "source": "geonames",
            "count": len(city_items),
            "items": city_items,
            "as_of": cities.as_of,
        },
        "sources": source_list(lang, source_ids),
        "status": "partial" if any_stale else "ok",
    }


@app.get("/api/map")
async def api_map_meta(lang: str = DEFAULT_LANG):
    lang = norm_lang(lang)
    upstream: Upstream = state["upstream"]
    return {"lang": lang, "as_of": iso(None), "indicators": upstream.map_meta(lang)}


@app.get("/api/map/{key}")
async def api_map_indicator(key: str, lang: str = DEFAULT_LANG):
    lang = norm_lang(lang)
    if key not in WB_INDICATORS:
        raise HTTPException(status_code=404, detail={"error": "unknown_indicator", "key": key})
    upstream: Upstream = state["upstream"]
    return await upstream.map_indicator(key, lang)


@app.get("/api/layers/quakes")
async def api_quakes_layer(window: str = "day", lang: str = DEFAULT_LANG):
    lang = norm_lang(lang)
    upstream: Upstream = state["upstream"]
    return await upstream.quakes_layer("week" if window == "week" else "day", lang)


@app.get("/api/city-weather")
async def api_city_weather(lat: float, lon: float, name: str = "", lang: str = DEFAULT_LANG):
    lang = norm_lang(lang)
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise HTTPException(status_code=422, detail={"error": "invalid_coordinates"})
    place = " ".join(name.split())[:80] or f"{lat:.2f}, {lon:.2f}"
    upstream: Upstream = state["upstream"]
    payload = await upstream.weather_at(round(lat, 4), round(lon, 4), place, lang)
    payload["lang"] = lang
    payload["as_of"] = iso(None)
    return payload


@app.get("/api/cities")
async def api_cities(q: str = "", lang: str = DEFAULT_LANG, limit: int = 12):
    lang = norm_lang(lang)
    limit = max(1, min(60, limit))
    cities: CityStore = state["cities"]
    items = cities.search(q[:60], lang, limit)
    return {
        "lang": lang,
        "query": q[:60],
        "count": len(items),
        "items": items,
        "as_of": cities.as_of,
        "source": source_list(lang, ["geonames"]),
    }


FEED_NAME_RE = re.compile(r"^([A-Za-z]{2}|world)\.xml$")

FEED_TEXT = {
    "de": {
        "country_desc": "Nachrichten und Erdbeben zu {name} – WeltAtlas",
        "world_desc": "Weltnachrichten und Erdbeben – WeltAtlas",
        "world_name": "Welt",
    },
    "en": {
        "country_desc": "News and earthquakes for {name} – WeltAtlas",
        "world_desc": "World news and earthquakes – WeltAtlas",
        "world_name": "World",
    },
    "ru": {
        "country_desc": "Новости и землетрясения: {name} – WeltAtlas",
        "world_desc": "Новости мира и землетрясения – WeltAtlas",
        "world_name": "Мир",
    },
}


@app.get("/feed/{name}")
async def feed(name: str, request: Request, lang: str = DEFAULT_LANG):
    lang = norm_lang(lang)
    m = FEED_NAME_RE.match(name)
    if not m:
        raise HTTPException(status_code=404, detail="Not found")
    upstream: Upstream = state["upstream"]
    base = str(request.base_url).rstrip("/")
    text = FEED_TEXT.get(lang) or FEED_TEXT["en"]
    code = m.group(1)

    if code.lower() == "world":
        news_r, quakes_r = await asyncio.gather(
            upstream.news_world(lang), upstream.quakes_world(lang), return_exceptions=True
        )
        title = f"WeltAtlas – {text['world_name']}"
        link = f"{base}/{lang}/"
        description = text["world_desc"]
        self_url = f"{base}/feed/world.xml?lang={lang}"
    else:
        country = state["countries"].get(code)
        if country is None:
            raise HTTPException(status_code=404, detail="Not found")
        code_up = country["id"]
        news_r, quakes_r = await asyncio.gather(
            upstream.news_country(country, lang), upstream.quakes_country(country, lang), return_exceptions=True
        )
        name_loc = country["name"].get(lang) or country["name"]["en"]
        title = f"WeltAtlas – {name_loc}"
        link = f"{base}/{lang}/country/{code_up}"
        description = text["country_desc"].format(name=name_loc)
        self_url = f"{base}/feed/{code_up}.xml?lang={lang}"

    entries: list[dict] = []
    if isinstance(news_r, dict):
        entries += news_items(news_r)
    if isinstance(quakes_r, dict) and quakes_r.get("items") is not None:
        entries += quake_items(quakes_r, lang)
    xml = build_rss(title=title, link=link, description=description, lang=lang, self_url=self_url, items=entries)
    return Response(
        content=xml,
        media_type="application/rss+xml; charset=utf-8",
        headers={"Cache-Control": "public, max-age=900"},
    )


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
    if rel.startswith("api/") or rel == "api" or rel.startswith("feed/") or rel == "feed":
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
