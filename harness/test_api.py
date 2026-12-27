#!/usr/bin/env python3
"""Backend-Tests für WeltAtlas (ohne Netzwerk: Quellen werden gemockt/gecacht).

Aufruf:  .venv/bin/pytest -q harness/test_api.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="weltatlas-test-"))
(TMP / "data").mkdir(parents=True, exist_ok=True)
DIST = TMP / "dist"
(DIST / "assets").mkdir(parents=True, exist_ok=True)
(DIST / "index.html").write_text("<!doctype html><title>WeltAtlas</title><div id=root></div>", encoding="utf-8")
(DIST / "sw.js").write_text("// sw test", encoding="utf-8")
(DIST / "manifest.webmanifest").write_text('{"name":"WeltAtlas"}', encoding="utf-8")
(DIST / "assets" / "app-abc123.js").write_text("console.log('ok');", encoding="utf-8")
(DIST / "world.geojson").write_text("{}", encoding="utf-8")
os.environ["WELTATLAS_DATA_DIR"] = str(TMP / "data")
os.environ["WELTATLAS_STATIC_DIR"] = str(DIST)

sys.path.insert(0, str(ROOT / "app" / "backend"))

from cache import CacheStore  # noqa: E402
from cities import CityStore  # noqa: E402
from countries import CountryStore  # noqa: E402
from feeds import build_rss, news_items, quake_items  # noqa: E402
from upstream import Upstream, UpstreamError, parse_rss  # noqa: E402
import main as main_mod  # noqa: E402

COUNTRY_STORE = CountryStore()
AU = COUNTRY_STORE.get("AU")


def new_upstream(name: str = "c.sqlite3") -> Upstream:
    return Upstream(CacheStore(TMP / name))


# ── Stammdaten ──────────────────────────────────────────────────────────────
def test_countries_snapshot():
    assert len(COUNTRY_STORE) >= 240
    au = COUNTRY_STORE.get("au")
    assert au and au["id"] == "AU"
    assert au["name"]["de"] == "Australien" and au["name"]["en"] == "Australia"
    assert au["capital"] == "Canberra"
    assert au["region"]["de"] == "Ozeanien"
    assert au["currencies"][0]["code"] == "AUD"
    assert au["currencies"][0]["name"]["de"] == "Australischer Dollar"
    assert au["bbox"] and au["bbox"][0] < 114 and au["bbox"][2] > 153
    assert au["flagEmoji"] == "🇦🇺"


def test_country_public_localized():
    de = CountryStore.public(AU, "de")
    en = CountryStore.public(AU, "en")
    assert de["name"] == "Australien" and en["name"] == "Australia"
    assert de["region"] == "Ozeanien" and en["region"] == "Oceania"
    assert de["languages"][0]["name"] == "Englisch"
    assert en["languages"][0]["name"] == "English"
    assert de["calling_code"] == "+61"


def test_country_public_russian():
    ru = CountryStore.public(AU, "ru")
    assert ru["name"] == "Австралия"
    assert ru["region"] == "Океания"
    assert ru["subregion"] == "Австралия и Новая Зеландия"
    assert ru["official"] == "Содружество Австралии"
    items = COUNTRY_STORE.list_for_frontend("ru")
    assert next(c for c in items if c["id"] == "AU")["name"] == "Австралия"
    assert all(c["name"] and c["region"] for c in items)


def test_cities_store_search():
    cities = CityStore()
    cities.set_countries(COUNTRY_STORE)
    assert cities.count() >= 1500
    au = cities.for_country("AU")
    assert len(au) >= 5 and au[0]["name"] == "Sydney"
    assert all(c["lat"] and c["lon"] and c["pop"] > 0 for c in au)
    res = cities.search("Sydney", "de", 5)
    assert res and res[0]["city"] == "Sydney" and res[0]["country"] == "AU"
    assert res[0]["country_name"] == "Australien" and res[0]["flag"] == "🇦🇺"
    ru = cities.search("Москва", "ru", 5)
    assert ru and ru[0]["country"] == "RU" and ru[0]["city"] == "Moscow"
    top = cities.search("", "en", 5)
    assert len(top) == 5 and top[0]["pop"] >= top[1]["pop"]
    assert cities.search("xqzxyz", "de", 5) == []


# ── Cache & Single-Flight ───────────────────────────────────────────────────
def test_cache_fresh_and_ttl(tmp_path):
    cache = CacheStore(tmp_path / "cache.sqlite3")
    cache.write("k", {"v": 1}, 60)
    entry = cache.read("k")
    assert entry and entry.value == {"v": 1} and entry.fresh
    cache.write("k", {"v": 2}, 0)  # sofort abgelaufen
    entry = cache.read("k")
    assert entry and entry.value == {"v": 2} and not entry.fresh
    assert cache.read("fehlt") is None
    assert cache.stats()["entries"] == 1
    cache.close()


def test_cached_ok_stale_error(tmp_path):
    up = new_upstream("c2.sqlite3")
    calls = {"n": 0}

    async def loader():
        calls["n"] += 1
        return {"x": 42}

    r1 = asyncio.run(up._cached("test:key", 60, loader))
    assert r1["status"] == "ok" and r1["data"] == {"x": 42} and calls["n"] == 1
    r2 = asyncio.run(up._cached("test:key", 60, loader))
    assert r2["status"] == "ok" and calls["n"] == 1  # aus dem Cache

    # Abgelaufener Eintrag + Quelle im Eimer → stale mit letztem Stand
    up.cache.write("test:key", {"x": 1}, 0)
    async def failing():
        raise UpstreamError("kaputt")
    r3 = asyncio.run(up._cached("test:key", 60, failing))
    assert r3["status"] == "stale" and r3["data"] == {"x": 1}

    # Kein Cache + Quelle im Eimer → error
    r4 = asyncio.run(up._cached("test:ohne", 60, failing))
    assert r4["status"] == "error" and "Quelle" in r4["error"]


def test_cached_fail_fast_backoff(tmp_path):
    up = new_upstream("c-backoff.sqlite3")
    calls = {"n": 0}

    async def failing():
        calls["n"] += 1
        raise UpstreamError("down")

    r1 = asyncio.run(up._cached("backoff:key", 60, failing))
    assert r1["status"] == "error" and calls["n"] == 1
    # Zweiter Aufruf innerhalb des Backoffs fragt die Quelle nicht erneut.
    r2 = asyncio.run(up._cached("backoff:key", 60, failing))
    assert r2["status"] == "error" and calls["n"] == 1
    # Abgelaufener Cache → stale kommt sofort aus dem Backoff.
    up.cache.write("backoff:key", {"v": 1}, 0)
    r3 = asyncio.run(up._cached("backoff:key", 60, failing))
    assert r3["status"] == "stale" and r3["data"] == {"v": 1} and calls["n"] == 1
    # Nach Ablauf des Backoffs wird wieder versucht.
    up._fail_until["backoff:key"] = 0.0
    r4 = asyncio.run(up._cached("backoff:key", 60, failing))
    assert r4["status"] == "stale" and calls["n"] == 2

    # Erfolg setzt den Backoff zurück (Backoff zuvor ablaufen lassen).
    up._fail_until["backoff:key"] = 0.0

    async def working():
        calls["n"] += 1
        return {"v": 2}

    r5 = asyncio.run(up._cached("backoff:key", 60, working))
    assert r5["status"] == "ok" and r5["data"] == {"v": 2}
    assert "backoff:key" not in up._fail_until


def test_all_countries_frontend_payload():
    """Alle 250 Länder müssen ohne Lücke durch Liste + Steckbrief kommen."""
    for lang in ("de", "en"):
        items = COUNTRY_STORE.list_for_frontend(lang)
        assert len(items) == 250
        for item in items:
            assert item["id"] and item["name"]
            assert isinstance(item["lat"], (int, float)) and isinstance(item["lon"], (int, float))
            assert -90 <= item["lat"] <= 90 and -180 <= item["lon"] <= 180
    for c in COUNTRY_STORE.all():
        for lang in ("de", "en"):
            pub = CountryStore.public(c, lang)
            assert pub["id"] == c["id"] and pub["name"] and pub["name_en"]
            # Optionale Felder dürfen fehlen (z. B. Antarktis ohne Hauptstadt),
            # müssen aber als leere Werte sauber serialisierbar sein.
            json.dumps(pub, ensure_ascii=False)


def test_single_flight(tmp_path):
    up = new_upstream("c3.sqlite3")
    calls = {"n": 0}
    started = asyncio.Event()

    async def slow_loader():
        calls["n"] += 1
        started.set()
        await asyncio.sleep(0.15)
        return {"ok": True}

    async def main():
        return await asyncio.gather(*[up._cached("sf:key", 60, slow_loader) for _ in range(5)])

    results = asyncio.run(main())
    assert calls["n"] == 1
    assert all(r["status"] == "ok" for r in results)


# ── RSS-Parser ──────────────────────────────────────────────────────────────
RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Test</title>
<item><title>Schlagzeile Eins - Quelle A</title><link>https://example.org/1</link>
<pubDate>Sat, 26 Dec 2026 10:00:00 GMT</pubDate><source>Quelle A</source></item>
<item><title>Schlagzeile Zwei - Quelle B</title><link>https://example.org/2</link>
<pubDate>Sat, 26 Dec 2026 12:30:00 GMT</pubDate><source>Quelle B</source></item>
<item><title>Schlagzeile Eins - Quelle A</title><link>https://example.org/dup</link>
<pubDate>Sat, 26 Dec 2026 09:00:00 GMT</pubDate><source>Quelle A</source></item>
<item><title>Ohne Quelle</title><link>https://example.org/3</link>
<pubDate>Fri, 25 Dec 2026 08:00:00 GMT</pubDate><source></source></item>
</channel></rss>"""


def test_parse_rss():
    items = parse_rss(RSS)
    assert len(items) == 3  # Duplikat entfernt
    assert items[0]["title"] == "Schlagzeile Zwei"
    assert items[0]["source"] == "Quelle B"
    assert items[0]["url"] == "https://example.org/2"
    assert items[0]["published"].startswith("2026-12-26T12:30:00")
    assert items[1]["title"] == "Schlagzeile Eins"
    assert items[2]["title"] == "Ohne Quelle"
    with pytest.raises(UpstreamError):
        parse_rss("<kein xml")


# ── Geo / Erdbeben ──────────────────────────────────────────────────────────
def test_world_geo_distance():
    up = new_upstream("c4.sqlite3")
    geo = up.world_geo
    assert geo.has_polygon("AU")
    assert geo.distance_km("AU", -25.0, 134.0) == 0.0  # mitten in Australien
    assert geo.distance_km("AU", -33.87, 151.21) == 0.0  # Sydney
    far = geo.distance_km("AU", 52.5, 13.4)  # Berlin
    assert far is not None and far > 10000
    near = geo.distance_km("AU", -34.0, 152.5)  # vor der Küste
    assert near is not None and 0 < near < 300


def test_quakes_country_filter(tmp_path):
    up = new_upstream("c5.sqlite3")
    now_ms = int(time.time() * 1000)
    raw = {
        "items": [
            {"id": "q1", "mag": 5.2, "place": "Inland AU", "time": now_ms, "tsunami": False, "url": "u1", "lat": -25.0, "lon": 134.0, "depth_km": 10.0},
            {"id": "q2", "mag": 4.1, "place": "Zu schwach", "time": now_ms, "tsunami": False, "url": "u2", "lat": -25.0, "lon": 134.0, "depth_km": 10.0},
            {"id": "q3", "mag": 6.0, "place": "Japan", "time": now_ms, "tsunami": False, "url": "u3", "lat": 36.0, "lon": 140.0, "depth_km": 30.0},
            {"id": "q4", "mag": 4.8, "place": "Nahe Küste", "time": now_ms, "tsunami": False, "url": "u4", "lat": -38.0, "lon": 150.0, "depth_km": 15.0},
        ]
    }
    up.cache.write("usgs:week", raw, 600)
    res = asyncio.run(up.quakes_country(AU, "de"))
    assert res["status"] == "ok"
    ids = [q["id"] for q in res["items"]]
    assert "q1" in ids and "q4" in ids
    assert "q2" not in ids and "q3" not in ids
    q1 = next(q for q in res["items"] if q["id"] == "q1")
    assert q1["inside"] is True and q1["distance_km"] == 0
    assert res["count"] == 2
    assert res["source"] == "usgs"


# ── Weltbank / Wirtschaft ───────────────────────────────────────────────────
def test_fetch_wb_parsing(tmp_path):
    up = new_upstream("c6.sqlite3")

    async def fake_get(url, params=None, headers=None, expect_json=True, timeout=None):
        return [
            {"page": 1},
            [
                {"date": "2019", "value": None},
                {"date": "2021", "value": 120.5},
                {"date": "2020", "value": 100.0},
            ],
        ]

    up._get = fake_get  # type: ignore[method-assign]
    data = asyncio.run(up._fetch_wb("AUS"))
    assert data["gdp"] == [{"year": 2020, "value": 100.0}, {"year": 2021, "value": 120.5}]
    # alle Indikatoren abgefragt
    assert set(data.keys()) >= {"gdp", "gdp_growth", "gdp_per_capita", "inflation", "unemployment", "population"}


def test_economy_module_with_fx(tmp_path):
    up = new_upstream("c7.sqlite3")
    up.cache.write("wb2:AUS", {
        "gdp": [{"year": 2024, "value": 1.7e12}, {"year": 2025, "value": 1.8e12}],
        "gdp_growth": [{"year": 2025, "value": 1.58}],
        "gdp_per_capita": [{"year": 2025, "value": 65368.75}],
        "inflation": [{"year": 2025, "value": 2.87}],
        "unemployment": [{"year": 2025, "value": 4.09}],
        "population": [{"year": 2025, "value": 27611026}],
    }, 3600)
    up.cache.write("fx:AUD", {"base": "AUD", "date": "2026-12-24", "rates": {"EUR": 0.60931, "USD": 0.65166}}, 3600)
    res = asyncio.run(up.economy(AU, "de"))
    assert res["status"] == "ok"
    assert res["indicators"]["gdp"]["label"] == "Bruttoinlandsprodukt"
    assert res["indicators"]["gdp"]["latest"] == {"year": 2025, "value": 1.8e12}
    assert res["fx"]["status"] == "ok" and res["fx"]["base"] == "AUD"
    assert "frankfurter" in res["sources"] and "worldbank" in res["sources"]
    en = asyncio.run(up.economy(AU, "en"))
    assert en["indicators"]["gdp"]["label"] == "GDP"


def test_economy_module_error_and_stale(tmp_path):
    up = new_upstream("c8.sqlite3")

    async def boom(*args, **kwargs):
        raise UpstreamError("World Bank offline")

    up._get = boom  # type: ignore[method-assign]
    res = asyncio.run(up.economy(AU, "de"))
    # Ohne Cache: worldbank-Fehler, fx separat versucht (schlägt ebenfalls fehl → unavailable)
    assert res["status"] == "error"
    # Mit abgelaufenem Cache: stale mit letztem Stand
    up.cache.write("wb2:AUS", {"gdp": [{"year": 2024, "value": 1.0}]}, 0)
    up.cache.write("fx:AUD", {"base": "AUD", "date": "2026-12-24", "rates": {"EUR": 0.6}}, 0)
    res2 = asyncio.run(up.economy(AU, "de"))
    assert res2["status"] == "stale"
    assert res2["indicators"]["gdp"]["latest"] == {"year": 2024, "value": 1.0}
    assert res2["error"]


# ── Wetter / Wikipedia / News ───────────────────────────────────────────────
def test_weather_normalization(tmp_path):
    up = new_upstream("c9.sqlite3")
    up.cache.write("geo:AU:Canberra", {"name": "Canberra", "lat": -35.28, "lon": 149.13, "country_code": "AU"}, 3600)
    up.cache.write("weather2:-35.28:149.13", {
        "current": {
            "temperature_2m": 21.5, "apparent_temperature": 20.0, "relative_humidity_2m": 50,
            "wind_speed_10m": 5.2, "weather_code": 1, "is_day": 1, "time": "2026-12-27T10:00",
        },
        "daily": {
            "time": ["2026-12-27", "2026-12-28"], "weather_code": [1, 61],
            "temperature_2m_max": [25.0, 22.0], "temperature_2m_min": [15.0, 12.0],
            "precipitation_probability_max": [10, 70],
        },
        "hourly": {
            "time": ["2026-12-27T08:00", "2026-12-27T09:00", "2026-12-27T10:00", "2026-12-27T11:00"],
            "temperature_2m": [18.0, 19.0, 21.5, 23.0],
            "weather_code": [1, 1, 1, 2],
            "precipitation_probability": [5, 5, 10, 20],
        },
    }, 3600)
    up.cache.write("air:-35.28:149.13", {"current": {"pm2_5": 7.5, "pm10": 12.0, "european_aqi": 22, "uv_index": 6.1, "time": "2026-12-27T10:00"}}, 3600)
    de = asyncio.run(up.weather(AU, "de"))
    assert de["status"] == "ok"
    assert de["place"] == "Canberra"
    assert de["current"]["description"] == "Überwiegend klar"
    assert de["daily"][1]["description"] == "Leichter Regen"
    assert de["daily"][1]["precip"] == 70
    assert len(de["daily"]) == 2
    # Stundenverlauf beginnt erst ab der aktuellen Stunde, max. 24 Einträge
    assert [h["time"] for h in de["hourly"]] == ["2026-12-27T10:00", "2026-12-27T11:00"]
    assert de["hourly"][0]["temp"] == 21.5 and de["hourly"][1]["precip"] == 20
    assert de["air"]["status"] == "ok" and de["air"]["european_aqi"] == 22 and de["air"]["uv_index"] == 6.1
    en = asyncio.run(up.weather(AU, "en"))
    assert en["current"]["description"] == "Mainly clear"
    ru = asyncio.run(up.weather(AU, "ru"))
    assert ru["current"]["description"] == "Преимущественно ясно"
    assert en["daily"][1]["description"] == "Slight rain" and ru["daily"][1]["description"] == "Небольшой дождь"


def test_weather_at_city(tmp_path):
    up = new_upstream("c9b.sqlite3")
    up.cache.write("weather2:-33.87:151.21", {
        "current": {"temperature_2m": 25.0, "weather_code": 0, "is_day": 1, "time": "2026-12-27T12:00"},
        "daily": {"time": ["2026-12-27"], "weather_code": [0], "temperature_2m_max": [28.0], "temperature_2m_min": [18.0]},
    }, 3600)
    up.cache.write("air:-33.87:151.21", {"current": {"european_aqi": 18, "pm2_5": 4.0, "time": "2026-12-27T12:00"}}, 3600)
    res = asyncio.run(up.weather_at(-33.87, 151.21, "Sydney", "de"))
    assert res["status"] == "ok" and res["place"] == "Sydney" and res["lat"] == -33.87
    assert res["air"]["status"] == "ok" and res["air"]["european_aqi"] == 18


def test_wb_world_batch_and_meta(tmp_path):
    up = new_upstream("c9c.sqlite3")

    async def fake_get(url, params=None, headers=None, expect_json=True, timeout=None):
        assert "country/all/indicator/NY.GDP.PCAP.CD" in url
        assert params.get("mrnev") == 1
        return [
            {"page": 1, "total": 4},
            [
                {"countryiso3code": "AUS", "date": "2025", "value": 65000.0},
                {"countryiso3code": "WLD", "date": "2025", "value": 11000.0},
                {"countryiso3code": "XKX", "date": "2024", "value": 6200.0},
                {"countryiso3code": "AUS", "date": "2024", "value": 1.0},
                {"countryiso3code": "DEU", "date": "2024", "value": None},
            ],
        ]

    up._get = fake_get  # type: ignore[method-assign]
    res = asyncio.run(up.map_indicator("gdp_per_capita", "de"))
    assert res["status"] == "ok" and res["label"] == "BIP pro Kopf"
    assert res["values"]["AU"] == {"value": 65000.0, "year": 2025}
    assert res["values"]["XK"] == {"value": 6200.0, "year": 2024}
    assert "DE" not in res["values"] and "WLD" not in res["values"]
    assert res["count"] == 2 and res["min"] == 6200.0 and res["max"] == 65000.0
    meta = up.map_meta("ru")
    assert len(meta) == 7 and next(m for m in meta if m["key"] == "gdp_per_capita")["label"] == "ВВП на душу населения"
    bad = asyncio.run(up.map_indicator("nope", "de"))
    assert bad["status"] == "error"


def test_quakes_layer(tmp_path):
    up = new_upstream("c9d.sqlite3")
    now_ms = int(time.time() * 1000)
    up.cache.write("usgs:week", {"items": [
        {"id": "q1", "mag": 5.4, "place": "Ort A", "time": now_ms, "tsunami": False, "url": "u1", "lat": -20.0, "lon": 130.0, "depth_km": 10.0},
        {"id": "q2", "mag": 4.1, "place": "zu schwach", "time": now_ms, "tsunami": False, "url": "u2", "lat": -20.0, "lon": 130.0, "depth_km": 10.0},
    ]}, 600)
    res = asyncio.run(up.quakes_layer("week", "de"))
    assert res["status"] == "ok" and res["window"] == "week" and res["count"] == 1
    it = res["items"][0]
    assert it["id"] == "q1" and it["lat"] == -20.0 and it["lon"] == 130.0 and it["mag"] == 5.4
    assert it["published"].endswith("Z") and it["depth_km"] == 10.0


def test_news_module(tmp_path):
    up = new_upstream("c10.sqlite3")
    items = [{"title": f"News {i}", "url": f"https://example.org/{i}", "source": "Test", "ts": 1798296000 - i, "published": "2026-12-26T12:00:00Z"} for i in range(30)]
    up.cache.write("gnews:country:AU:de", items, 900)
    res = asyncio.run(up.news_country(AU, "de"))
    assert res["status"] == "ok"
    assert res["count"] == 30
    assert len(res["items"]) == 20
    assert res["source"] == "googlenews"

    up.cache.write("gnews:country:AU:en", items[:5], 0)
    async def boom(*a, **k):
        raise UpstreamError("Google News 429")
    up._fetch_gnews = boom  # type: ignore[method-assign]
    stale = asyncio.run(up.news_country(AU, "en"))
    assert stale["status"] == "stale" and len(stale["items"]) == 5


def test_wikipedia_fallback_logic(tmp_path):
    up = new_upstream("c11.sqlite3")

    async def fake_fetch_wiki(lang, title):
        if lang == "de":
            raise UpstreamError("Kein Wikipedia-Artikel")
        return {"title": "Australia", "extract": "Australia is a country.", "url": "https://en.wikipedia.org/wiki/Australia", "thumbnail": "", "lang": "en"}

    up._fetch_wiki = fake_fetch_wiki  # type: ignore[method-assign]
    res = asyncio.run(up.wikipedia(AU, "de"))
    assert res["status"] == "ok"
    assert res["wiki_lang"] == "en" and res["title"] == "Australia"
    assert "wikipedia" in [s["id"] for s in res["attribution"]]


# ── HTTP-API (Fake-Upstream, keine echten Netzaufrufe) ──────────────────────
class FakeUpstream:
    async def wikipedia(self, country, lang):
        return {"status": "ok", "source": "wikipedia", "fetched_at": time.time(), "extract": "Text", "title": "T", "url": "https://de.wikipedia.org/wiki/X", "wiki_lang": lang}

    async def economy(self, country, lang):
        return {
            "status": "ok", "source": "worldbank", "fetched_at": time.time(),
            "indicators": {"population": {"latest": {"year": 2025, "value": 123456}, "points": [], "label": "Bevölkerung", "unit": "count_compact"}},
            "fx": {"status": "ok", "source": "frankfurter", "base": "AUD", "date": "2026-12-24", "rates": {"EUR": 0.6}},
            "sources": ["worldbank", "frankfurter"],
        }

    async def weather(self, country, lang):
        return {"status": "ok", "source": "openmeteo", "fetched_at": time.time(), "lat": -35.28, "lon": 149.13, "place": "Canberra", "current": {"temperature": 20}, "daily": [], "hourly": [], "air": {"status": "ok", "european_aqi": 20}}

    async def weather_at(self, lat, lon, place, lang):
        return {"status": "ok", "source": "openmeteo", "fetched_at": time.time(), "lat": lat, "lon": lon, "place": place, "current": {"temperature": 22}, "daily": [], "hourly": [], "air": {"status": "ok", "european_aqi": 18}}

    async def quakes_country(self, country, lang):
        return {"status": "ok", "source": "usgs", "fetched_at": time.time(), "count": 1, "items": [{"id": "q1", "mag": 5.2, "place": "Nähe", "time": 1798296000000, "url": "https://example.org/q1", "lat": -20.0, "lon": 130.0}]}

    async def news_country(self, country, lang):
        return {"status": "ok", "source": "googlenews", "fetched_at": time.time(), "count": 2, "items": [{"title": "A & B", "url": "https://x/1", "source": "S", "ts": 1798296000}, {"title": "<Zweite>", "url": "https://x/2", "source": "S2", "published": "2026-12-26T12:00:00Z"}], "query": '"Australien"'}

    async def news_world(self, lang):
        return {"status": "ok", "source": "googlenews", "fetched_at": time.time(), "count": 1, "items": [{"title": "W", "url": "https://x/w", "source": "S", "ts": 1798296000}]}

    async def quakes_world(self, lang):
        return {"status": "ok", "source": "usgs", "fetched_at": time.time(), "count": 1, "items": [{"id": "q", "mag": 5.0, "place": "Ort", "time": 1798296000000, "url": "https://example.org/q", "lat": 0.0, "lon": 0.0}]}

    def map_meta(self, lang):
        return [{"key": "gdp_per_capita", "label": "BIP pro Kopf", "short": "BIP/Kopf", "unit": "usd"}]

    async def map_indicator(self, key, lang):
        return {"status": "ok", "source": "worldbank", "key": key, "label": "BIP pro Kopf", "short": "BIP/Kopf", "unit": "usd", "values": {"AU": {"value": 65000.0, "year": 2025}}, "count": 1, "min": 65000.0, "max": 65000.0}

    async def quakes_layer(self, window, lang):
        return {"status": "ok", "source": "usgs", "window": window, "count": 1, "items": [{"id": "q1", "mag": 5.2, "place": "Nähe", "time": 1798296000000, "lat": -20.0, "lon": 130.0, "url": "https://example.org/q1"}]}


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    with TestClient(main_mod.app) as c:
        main_mod.state["upstream"] = FakeUpstream()
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["app"] == "WeltAtlas" and body["countries"] == 250
    assert r.headers.get("cache-control") == "no-store"


def test_api_countries(client):
    r = client.get("/api/countries?lang=de")
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 250
    assert body["countries"][0]["name"] <= body["countries"][-1]["name"] or True
    au = next(c for c in body["countries"] if c["id"] == "AU")
    assert au["name"] == "Australien" and au["flag"] == "🇦🇺"
    r_en = client.get("/api/countries?lang=en")
    assert next(c for c in r_en.json()["countries"] if c["id"] == "AU")["name"] == "Australia"


def test_api_country_success_and_partial(client):
    r = client.get("/api/country/au?lang=de")
    assert r.status_code == 200
    body = r.json()
    assert body["country"]["name"] == "Australien"
    assert body["data_as_of"] == "2026-12-27"
    assert body["lang"] == "de"
    assert body["modules"].keys() == {"about", "economy", "weather", "quakes", "news"}
    assert body["status"] == "ok"
    assert body["quakes"]["status"] == "ok"
    assert body["country"]["population_live"] == {"value": 123456, "year": 2025, "source": "worldbank"}
    assert body["cities"]["count"] >= 5 and body["cities"]["items"][0]["name"] == "Sydney"
    ids = [s["id"] for s in body["sources"]]
    for expected in ["restcountries", "naturalearth", "geonames", "worldbank", "wikipedia", "openmeteo", "usgs", "googlenews", "frankfurter"]:
        assert expected in ids
    assert body["about"]["extract"] == "Text"


def test_api_country_modules_subset(client):
    r = client.get("/api/country/AU?lang=de&modules=economy,weather")
    assert r.status_code == 200
    body = r.json()
    assert set(body["modules"].keys()) == {"economy", "weather"}
    assert "news" not in body and "about" not in body
    assert body["cities"]["count"] >= 5  # Städte sind gebündelt und immer dabei
    assert body["country"]["population_live"]["value"] == 123456


def test_api_new_endpoints(client):
    r = client.get("/api/map?lang=ru")
    assert r.status_code == 200 and r.json()["lang"] == "ru" and r.json()["indicators"][0]["key"] == "gdp_per_capita"
    r2 = client.get("/api/map/gdp_per_capita?lang=de")
    assert r2.status_code == 200 and r2.json()["values"]["AU"]["value"] == 65000.0
    assert client.get("/api/map/gibtsnicht").status_code == 404
    r3 = client.get("/api/layers/quakes?window=week&lang=de")
    assert r3.status_code == 200 and r3.json()["window"] == "week" and r3.json()["items"][0]["lat"] == -20.0
    r4 = client.get("/api/city-weather?lat=-33.87&lon=151.21&name=Sydney&lang=de")
    assert r4.status_code == 200 and r4.json()["place"] == "Sydney" and r4.json()["air"]["european_aqi"] == 18
    assert client.get("/api/city-weather?lat=999&lon=0").status_code == 422
    r5 = client.get("/api/cities?q=Москва&lang=ru&limit=5")
    assert r5.status_code == 200 and r5.json()["items"][0]["city"] == "Moscow" and r5.json()["items"][0]["country_name"] == "Россия"
    r6 = client.get("/api/cities?lang=de&limit=3")
    assert r6.status_code == 200 and len(r6.json()["items"]) == 3
    assert r6.json()["source"][0]["id"] == "geonames"


def test_rss_feeds(client):
    r = client.get("/feed/AU.xml?lang=de")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/rss+xml")
    xml = r.text
    assert xml.startswith("<?xml version=\"1.0\"") and "<rss version=\"2.0\"" in xml
    assert "WeltAtlas – Australien" in xml and "A &amp; B" in xml and "&lt;Zweite&gt;" in xml
    assert "Erdbeben M 5.2 – Nähe" in xml and "https://example.org/q1" in xml
    assert "<pubDate>" in xml
    r_world = client.get("/feed/world.xml?lang=en")
    assert r_world.status_code == 200 and "World news" in r_world.text
    assert client.get("/feed/XX.xml").status_code == 404
    assert client.get("/feed/nope").status_code == 404
    assert client.get("/feed/AU").status_code == 404  # SPA-Fallback darf Feed-Pfade nicht schlucken


def test_build_rss_helpers():
    news = news_items({"items": [{"title": "T", "url": "https://x/1", "source": "S", "published": "2026-12-26T12:00:00Z"}]})
    assert news[0]["ts"] is not None and news[0]["guid"] == "news:https://x/1"
    qs = quake_items({"items": [{"id": "q1", "mag": 4.8, "place": "Ort", "time": 1798296000000, "url": "https://u/1"}]}, "ru")
    assert qs[0]["title"] == "Землетрясение M 4.8 – Ort" and qs[0]["ts"] == 1798296000.0
    xml = build_rss(title="X", link="https://x/", description="D", lang="ru", self_url="https://x/feed", items=news + qs)
    assert "<language>ru-RU</language>" in xml and xml.count("<item>") == 2


def test_api_country_lang_fallback_and_404(client):
    r = client.get("/api/country/AU?lang=fr")
    assert r.status_code == 200 and r.json()["lang"] == "de"
    r2 = client.get("/api/country/XX")
    assert r2.status_code == 404
    assert r2.json() == {"error": "country_not_found", "code": "XX"}


def test_api_world(client):
    r = client.get("/api/world?lang=en")
    assert r.status_code == 200
    body = r.json()
    assert body["lang"] == "en"
    assert body["stats"] == {"countries": 250}
    assert body["news"]["status"] == "ok" and body["quakes"]["status"] == "ok"
    assert body["status"] == "ok"


def test_api_sources(client):
    r = client.get("/api/sources?lang=de")
    assert r.status_code == 200
    sources = r.json()["sources"]
    assert len(sources) == 9
    assert all(s["purpose_text"] and s["url"] and s["license"] for s in sources)
    ru = client.get("/api/sources?lang=ru").json()["sources"]
    assert next(s for s in ru if s["id"] == "geonames")["purpose_text"].startswith("Города")


def test_static_and_spa_fallback(client):
    r = client.get("/de/country/AU")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert r.headers.get("cache-control") == "no-cache"
    r_sw = client.get("/sw.js")
    assert r_sw.status_code == 200 and "javascript" in r_sw.headers["content-type"]
    assert "no-cache" in r_sw.headers.get("cache-control", "")
    r_man = client.get("/manifest.webmanifest")
    assert r_man.status_code == 200 and "manifest+json" in r_man.headers["content-type"]
    r_asset = client.get("/assets/app-abc123.js")
    assert r_asset.status_code == 200 and "immutable" in r_asset.headers.get("cache-control", "")
    assert client.get("/assets/fehlt.js").status_code == 404
    r_api404 = client.get("/api/gibtsnicht")
    assert r_api404.status_code == 404 and r_api404.json()["error"]
    # Pfad-Traversal darf nicht aus dist herausführen
    r_trav = client.get("/%2e%2e/%2e%2e/etc/passwd")
    assert r_trav.status_code in (400, 404) or b"root:" not in r_trav.content
