"""Live-Quellen für WeltAtlas: World Bank, Wikipedia, Open-Meteo, USGS,
Google News RSS und Frankfurter (EZB-Kurse).

Jede Quelle wird über den SQLite-Cache (cache.py) mit eigener TTL gehalten.
Fällt eine Quelle aus, wird der letzte bekannte Stand als „stale" geliefert;
gibt es keinen, bleibt das Modul „error" und die Seite zeigt den Rest.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from cache import CacheStore
from config import (
    QUAKE_MIN_MAG,
    QUAKE_RADIUS_KM,
    TTL_AIR,
    TTL_FX,
    TTL_GEOCODE,
    TTL_NEWS,
    TTL_QUAKES,
    TTL_WEATHER,
    TTL_WIKIPEDIA,
    TTL_WORLD_BANK,
    UPSTREAM_TIMEOUT,
    USER_AGENT,
)
from sources import source_list

logger = logging.getLogger("weltatlas.upstream")

DATA_DIR = Path(__file__).resolve().parent / "data"

WB_INDICATORS: dict[str, dict] = {
    "gdp": {
        "code": "NY.GDP.MKTP.CD",
        "unit": "usd_compact",
        "label": {"de": "Bruttoinlandsprodukt", "en": "GDP", "ru": "ВВП"},
        "short": {"de": "BIP", "en": "GDP", "ru": "ВВП"},
    },
    "gdp_growth": {
        "code": "NY.GDP.MKTP.KD.ZG",
        "unit": "pct_signed",
        "label": {"de": "BIP-Wachstum", "en": "GDP growth", "ru": "Рост ВВП"},
        "short": {"de": "Wachstum", "en": "Growth", "ru": "Рост"},
    },
    "gdp_per_capita": {
        "code": "NY.GDP.PCAP.CD",
        "unit": "usd",
        "label": {"de": "BIP pro Kopf", "en": "GDP per capita", "ru": "ВВП на душу населения"},
        "short": {"de": "BIP/Kopf", "en": "GDP/capita", "ru": "ВВП/чел."},
    },
    "inflation": {
        "code": "FP.CPI.TOTL.ZG",
        "unit": "pct",
        "label": {"de": "Inflation", "en": "Inflation", "ru": "Инфляция"},
        "short": {"de": "Inflation", "en": "Inflation", "ru": "Инфляция"},
    },
    "unemployment": {
        "code": "SL.UEM.TOTL.ZS",
        "unit": "pct",
        "label": {"de": "Arbeitslosigkeit", "en": "Unemployment", "ru": "Безработица"},
        "short": {"de": "Arbeitslosigkeit", "en": "Unemployment", "ru": "Безработица"},
    },
    "population": {
        "code": "SP.POP.TOTL",
        "unit": "count_compact",
        "label": {"de": "Bevölkerung", "en": "Population", "ru": "Население"},
        "short": {"de": "Bevölkerung", "en": "Population", "ru": "Население"},
    },
    "life_expectancy": {
        "code": "SP.DYN.LE00.IN",
        "unit": "years",
        "label": {"de": "Lebenserwartung", "en": "Life expectancy", "ru": "Ожидаемая продолжительность жизни"},
        "short": {"de": "Lebenserwartung", "en": "Life expectancy", "ru": "Продолж. жизни"},
    },
    "co2_per_capita": {
        "code": "EN.GHG.CO2.PC.CE.AR5",
        "unit": "tons",
        "label": {"de": "CO₂ pro Kopf", "en": "CO₂ per capita", "ru": "CO₂ на душу населения"},
        "short": {"de": "CO₂/Kopf", "en": "CO₂/capita", "ru": "CO₂/чел."},
    },
    "internet_users": {
        "code": "IT.NET.USER.ZS",
        "unit": "pct",
        "label": {"de": "Internetnutzer", "en": "Internet users", "ru": "Пользователи интернета"},
        "short": {"de": "Internet", "en": "Internet", "ru": "Интернет"},
    },
    "research_rd": {
        "code": "GB.XPD.RSDV.GD.ZS",
        "unit": "pct",
        "label": {"de": "Forschung & Entwicklung", "en": "Research & development", "ru": "Исследования и разработки"},
        "short": {"de": "F&E", "en": "R&D", "ru": "НИОКР"},
    },
    "current_account": {
        "code": "BN.CAB.XOKA.GD.ZS",
        "unit": "pct_signed",
        "label": {"de": "Leistungsbilanz", "en": "Current account balance", "ru": "Счёт текущих операций"},
        "short": {"de": "Leistungsbilanz", "en": "Current account", "ru": "Текущий счёт"},
    },
    "exports": {
        "code": "NE.EXP.GNFS.ZS",
        "unit": "pct",
        "label": {"de": "Exporte (% BIP)", "en": "Exports (% of GDP)", "ru": "Экспорт (% ВВП)"},
        "short": {"de": "Exporte", "en": "Exports", "ru": "Экспорт"},
    },
}

# Hauptindikatoren im Wirtschafts-Grid; die übrigen erscheinen aufklappbar.
WB_PRIMARY = ["gdp", "gdp_growth", "gdp_per_capita", "inflation", "unemployment", "population"]

# Karten-Modi für die Choroplethen-Karte (Reihenfolge im Umschalter)
WB_MAP_MODES = [
    "gdp_per_capita",
    "gdp_growth",
    "inflation",
    "unemployment",
    "life_expectancy",
    "internet_users",
    "population",
]

WB_COUNTRY_OVERRIDES = {"XK": "XKX"}

# Nach einem Fehlschlag wird dieselbe Quelle FAIL_BACKOFF_SECONDS lang nicht
# erneut gefragt (Stale-/Error-Antwort kommt sofort aus dem Cache), damit eine
# tote API nicht bei jedem Seitenaufruf erneut angefragt wird.
FAIL_BACKOFF_SECONDS = 20.0

WMO: dict[int, dict[str, str]] = {
    0: {"de": "Klar", "en": "Clear sky", "ru": "Ясно"},
    1: {"de": "Überwiegend klar", "en": "Mainly clear", "ru": "Преимущественно ясно"},
    2: {"de": "Teils bewölkt", "en": "Partly cloudy", "ru": "Переменная облачность"},
    3: {"de": "Bedeckt", "en": "Overcast", "ru": "Пасмурно"},
    45: {"de": "Nebel", "en": "Fog", "ru": "Туман"},
    48: {"de": "Reifnebel", "en": "Depositing rime fog", "ru": "Изморозь"},
    51: {"de": "Leichter Nieselregen", "en": "Light drizzle", "ru": "Слабая морось"},
    53: {"de": "Nieselregen", "en": "Moderate drizzle", "ru": "Морось"},
    55: {"de": "Starker Nieselregen", "en": "Dense drizzle", "ru": "Сильная морось"},
    56: {"de": "Leichter gefrierender Niesel", "en": "Light freezing drizzle", "ru": "Слабая ледяная морось"},
    57: {"de": "Gefrierender Niesel", "en": "Dense freezing drizzle", "ru": "Ледяная морось"},
    61: {"de": "Leichter Regen", "en": "Slight rain", "ru": "Небольшой дождь"},
    63: {"de": "Regen", "en": "Moderate rain", "ru": "Дождь"},
    65: {"de": "Starker Regen", "en": "Heavy rain", "ru": "Сильный дождь"},
    66: {"de": "Leichter gefrierender Regen", "en": "Light freezing rain", "ru": "Слабый ледяной дождь"},
    67: {"de": "Starker gefrierender Regen", "en": "Heavy freezing rain", "ru": "Сильный ледяной дождь"},
    71: {"de": "Leichter Schneefall", "en": "Slight snow", "ru": "Небольшой снег"},
    73: {"de": "Schneefall", "en": "Moderate snow", "ru": "Снег"},
    75: {"de": "Starker Schneefall", "en": "Heavy snow", "ru": "Сильный снег"},
    77: {"de": "Schneegriesel", "en": "Snow grains", "ru": "Снежная крупа"},
    80: {"de": "Leichte Regenschauer", "en": "Slight rain showers", "ru": "Слабые ливни"},
    81: {"de": "Regenschauer", "en": "Moderate rain showers", "ru": "Ливни"},
    82: {"de": "Starke Regenschauer", "en": "Violent rain showers", "ru": "Сильные ливни"},
    85: {"de": "Leichte Schneeschauer", "en": "Slight snow showers", "ru": "Слабые снегопады"},
    86: {"de": "Starke Schneeschauer", "en": "Heavy snow showers", "ru": "Сильные снегопады"},
    95: {"de": "Gewitter", "en": "Thunderstorm", "ru": "Гроза"},
    96: {"de": "Gewitter mit Hagel", "en": "Thunderstorm with hail", "ru": "Гроза с градом"},
    99: {"de": "Schweres Gewitter mit Hagel", "en": "Thunderstorm with heavy hail", "ru": "Сильная гроза с градом"},
}


class UpstreamError(Exception):
    """Quelle hat keine verwertbare Antwort geliefert."""


def iso(ts: float | None) -> str:
    if not ts:
        return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _point_in_ring(lon: float, lat: float, ring: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(ring)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > lat) != (yj > lat):
            x_cross = (xj - xi) * (lat - yi) / (yj - yi + 1e-15) + xi
            if lon < x_cross:
                inside = not inside
        j = i
    return inside


class WorldGeo:
    """Ländergrenzen (Natural Earth 110m) für die Erdbeben-Nähe."""

    def __init__(self, path: Path | None = None):
        self._rings: dict[str, list[list[tuple[float, float]]]] = {}
        geo_path = path or (DATA_DIR / "world.geojson")
        try:
            geo = json.loads(geo_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            logger.warning("world.geojson nicht ladbar (%s) – Erdbeben nutzen Mittelpunkt", exc)
            return
        for feat in geo.get("features", []):
            fid = feat.get("id")
            geom = feat.get("geometry") or {}
            gtype = geom.get("type")
            coords = geom.get("coordinates") or []
            rings: list[list[tuple[float, float]]] = []
            if gtype == "Polygon":
                polys = [coords]
            elif gtype == "MultiPolygon":
                polys = coords
            else:
                polys = []
            for poly in polys:
                for ring in poly:
                    pts = [(float(p[0]), float(p[1])) for p in ring if len(p) >= 2]
                    if len(pts) >= 3:
                        rings.append(pts)
            if fid and rings:
                self._rings[fid] = rings

    def has_polygon(self, country_id: str) -> bool:
        return bool(self._rings.get(country_id))

    def distance_km(self, country_id: str, lat: float, lon: float) -> float | None:
        """0 = innerhalb des Landes, sonst Luftlinie zur nächsten Grenzlinie."""
        rings = self._rings.get(country_id)
        if not rings:
            return None
        inside = False
        for ring in rings:
            if _point_in_ring(lon, lat, ring):
                inside = not inside
        if inside:
            return 0.0
        best = float("inf")
        for ring in rings:
            for x, y in ring:
                d = haversine_km(lat, lon, y, x)
                if d < best:
                    best = d
                    if best < 1.0:
                        return best
        return best


def parse_rss(xml_text: str) -> list[dict]:
    """Google-News-RSS → Liste mit Titel, Link, Quelle, Zeitstempel."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise UpstreamError(f"RSS nicht lesbar: {exc}") from exc
    items: list[dict] = []
    seen: set[str] = set()
    for it in root.findall("./channel/item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        source = (it.findtext("source") or "").strip()
        pub = it.findtext("pubDate") or ""
        ts: float | None = None
        if pub:
            try:
                dt = parsedate_to_datetime(pub)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                ts = dt.timestamp()
            except (TypeError, ValueError):
                ts = None
        if source and title.endswith(" - " + source):
            title = title[: -(len(source) + 3)].strip()
        key = title.casefold()
        if not title or not link or key in seen:
            continue
        seen.add(key)
        items.append(
            {
                "title": title,
                "url": link,
                "source": source,
                "ts": ts,
                "published": iso(ts) if ts else None,
            }
        )
    items.sort(key=lambda x: x["ts"] or 0, reverse=True)
    return items


class Upstream:
    def __init__(self, cache: CacheStore):
        self.cache = cache
        self._locks: dict[str, asyncio.Lock] = {}
        self._locks_guard = asyncio.Lock()
        self._fail_until: dict[str, float] = {}
        self._gnews_lock = asyncio.Lock()
        self._gnews_last = 0.0
        self.world_geo = WorldGeo()
        self._iso3: dict[str, str] = {"XKX": "XK"}
        try:
            payload = json.loads((DATA_DIR / "countries.json").read_text(encoding="utf-8"))
            for c in payload.get("countries", []):
                if c.get("cca3") and c.get("id"):
                    self._iso3[c["cca3"]] = c["id"]
        except Exception as exc:  # noqa: BLE001
            logger.warning("ISO3-Zuordnung nicht ladbar (%s)", exc)

    # ── Cache-Helfer ────────────────────────────────────────────────────────
    async def _lock_for(self, key: str) -> asyncio.Lock:
        async with self._locks_guard:
            lock = self._locks.get(key)
            if lock is None:
                lock = asyncio.Lock()
                self._locks[key] = lock
            return lock

    @staticmethod
    def _failure(entry, detail: str | None = None) -> dict:
        if entry is not None:
            return {
                "status": "stale",
                "data": entry.value,
                "fetched_at": entry.fetched_at,
                "error": "Quelle gerade nicht erreichbar – letzter bekannter Stand.",
            }
        out = {"status": "error", "error": "Quelle gerade nicht erreichbar."}
        if detail:
            out["detail"] = detail[:160]
        return out

    async def _cached(self, key: str, ttl: int, loader) -> dict:
        entry = self.cache.read(key)
        if entry and entry.fresh:
            return {"status": "ok", "data": entry.value, "fetched_at": entry.fetched_at, "from_cache": True}
        if self._fail_until.get(key, 0.0) > time.monotonic():
            return self._failure(entry)
        lock = await self._lock_for(key)
        async with lock:
            entry = self.cache.read(key)
            if entry and entry.fresh:
                return {"status": "ok", "data": entry.value, "fetched_at": entry.fetched_at, "from_cache": True}
            if self._fail_until.get(key, 0.0) > time.monotonic():
                return self._failure(entry)
            try:
                value = await loader()
            except Exception as exc:  # noqa: BLE001
                logger.warning("Quelle %s fehlgeschlagen: %s", key, exc)
                self._fail_until[key] = time.monotonic() + FAIL_BACKOFF_SECONDS
                return self._failure(entry, str(exc))
            self._fail_until.pop(key, None)
            self.cache.write(key, value, ttl)
            return {"status": "ok", "data": value, "fetched_at": time.time(), "from_cache": False}

    async def _get(self, url: str, params: dict | None = None, headers: dict | None = None,
                   expect_json: bool = True, timeout: float | None = None):
        h = {"User-Agent": USER_AGENT, "Accept": "application/json" if expect_json else "*/*"}
        if headers:
            h.update(headers)
        async with httpx.AsyncClient(timeout=timeout or UPSTREAM_TIMEOUT, follow_redirects=True, headers=h) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            if expect_json:
                try:
                    return resp.json()
                except ValueError as exc:
                    raise UpstreamError("Antwort ist kein JSON") from exc
            return resp.text

    # ── Wirtschaft: World Bank ──────────────────────────────────────────────
    async def _fetch_wb(self, cca3: str) -> dict:
        now_year = datetime.now(timezone.utc).year
        date_range = f"{now_year - 19}:{now_year}"

        async def one(code: str) -> list[dict]:
            url = f"https://api.worldbank.org/v2/country/{cca3}/indicator/{code}"
            payload = await self._get(
                url,
                params={"format": "json", "per_page": 100, "date": date_range},
                timeout=20,
            )
            if not isinstance(payload, list) or len(payload) < 2 or not isinstance(payload[1], list):
                return []
            points = []
            for row in payload[1]:
                val = row.get("value")
                if val is None:
                    continue
                try:
                    points.append({"year": int(row["date"]), "value": float(val)})
                except (KeyError, TypeError, ValueError):
                    continue
            points.sort(key=lambda p: p["year"])
            return points

        keys = list(WB_INDICATORS.keys())
        results = await asyncio.gather(
            *[one(WB_INDICATORS[k]["code"]) for k in keys], return_exceptions=True
        )
        errors = 0
        data: dict[str, list[dict]] = {}
        for key, res in zip(keys, results):
            if isinstance(res, Exception):
                errors += 1
                logger.warning("World Bank %s für %s fehlgeschlagen: %s", key, cca3, res)
                data[key] = []
            else:
                data[key] = res
        if errors == len(keys):
            raise UpstreamError("World Bank nicht erreichbar")
        return data

    async def economy(self, country: dict, lang: str) -> dict:
        code3 = country.get("cca3") or ""
        if not code3:
            return {"status": "error", "error": "Kein ISO3-Code", "source": "worldbank"}
        wb_code = WB_COUNTRY_OVERRIDES.get(country["id"], code3)
        # v2: Schema mit 12 Indikatoren – alte Cache-Einträge (6 Indikatoren) nicht weiterverwenden
        res = await self._cached(f"wb2:{wb_code}", TTL_WORLD_BANK, lambda: self._fetch_wb(wb_code))
        fx = await self._fx(country)
        if res["status"] == "error":
            out = {"status": "error", "error": res.get("error"), "source": "worldbank",
                   "fx": fx, "sources": ["worldbank"] + (["frankfurter"] if fx.get("status") == "ok" else [])}
            return out
        raw = res["data"]
        indicators = {}
        for key, cfg in WB_INDICATORS.items():
            pts = raw.get(key) or []
            pts = pts[-16:]
            indicators[key] = {
                "label": cfg["label"].get(lang) or cfg["label"]["en"],
                "label_en": cfg["label"]["en"],
                "short": cfg["short"].get(lang) or cfg["short"]["en"],
                "unit": cfg["unit"],
                "code": cfg["code"],
                "primary": key in WB_PRIMARY,
                "latest": pts[-1] if pts else None,
                "first": pts[0] if pts else None,
                "points": pts,
            }
        out = {
            "status": res["status"],
            "source": "worldbank",
            "fetched_at": res["fetched_at"],
            "as_of": iso(res["fetched_at"]),
            "indicators": indicators,
            "fx": fx,
            "sources": ["worldbank"] + (["frankfurter"] if fx.get("status") == "ok" else []),
            "attribution": source_list(lang, ["worldbank"]),
        }
        if res["status"] == "stale":
            out["error"] = res.get("error")
        if fx.get("status") == "ok":
            out["attribution"] += source_list(lang, ["frankfurter"])
        return out

    # ── Weltbank: alle Länder auf einmal (Choroplethen-Karte) ──────────────
    async def _fetch_wb_world(self, code: str) -> dict:
        payload = await self._get(
            f"https://api.worldbank.org/v2/country/all/indicator/{code}",
            params={"format": "json", "per_page": 400, "mrnev": 1},
            timeout=30,
        )
        if not isinstance(payload, list) or len(payload) < 2 or not isinstance(payload[1], list):
            raise UpstreamError("World Bank lieferte keine Länderdaten")
        values: dict[str, dict] = {}
        for row in payload[1]:
            if not isinstance(row, dict) or row.get("value") is None:
                continue
            iso3 = (row.get("countryiso3code") or "").upper()
            cid = self._iso3.get(iso3)
            if not cid:
                continue
            try:
                val = float(row["value"])
                year = int(row["date"])
            except (KeyError, TypeError, ValueError):
                continue
            if cid not in values or year > values[cid]["year"]:
                values[cid] = {"value": val, "year": year}
        if not values:
            raise UpstreamError("World Bank lieferte keine verwertbaren Werte")
        return {"values": values}

    def map_meta(self, lang: str) -> list[dict]:
        out = []
        for key in WB_MAP_MODES:
            cfg = WB_INDICATORS[key]
            out.append(
                {
                    "key": key,
                    "label": cfg["label"].get(lang) or cfg["label"]["en"],
                    "short": cfg["short"].get(lang) or cfg["short"]["en"],
                    "unit": cfg["unit"],
                }
            )
        return out

    async def map_indicator(self, key: str, lang: str) -> dict:
        cfg = WB_INDICATORS.get(key)
        if not cfg:
            return {"status": "error", "error": "Unbekannter Indikator", "source": "worldbank"}
        res = await self._cached(f"wbm:{key}", TTL_WORLD_BANK, lambda: self._fetch_wb_world(cfg["code"]))
        out = {
            "status": res["status"],
            "source": "worldbank",
            "key": key,
            "label": cfg["label"].get(lang) or cfg["label"]["en"],
            "short": cfg["short"].get(lang) or cfg["short"]["en"],
            "unit": cfg["unit"],
            "code": cfg["code"],
            "fetched_at": res["fetched_at"],
            "as_of": iso(res["fetched_at"]),
            "values": {},
            "count": 0,
            "attribution": source_list(lang, ["worldbank"]),
        }
        if res["status"] == "error":
            out["error"] = res.get("error")
            return out
        vals = res["data"].get("values") or {}
        nums = [v["value"] for v in vals.values()]
        out["values"] = vals
        out["count"] = len(vals)
        if nums:
            out["min"] = min(nums)
            out["max"] = max(nums)
            out["min_year"] = min(v["year"] for v in vals.values())
            out["max_year"] = max(v["year"] for v in vals.values())
        if res["status"] == "stale":
            out["error"] = res.get("error")
        return out

    async def _fetch_fx(self, base: str, symbols: list[str]) -> dict:
        payload = await self._get(
            "https://api.frankfurter.dev/v1/latest",
            params={"base": base, "symbols": ",".join(symbols)},
            timeout=12,
        )
        rates = payload.get("rates") if isinstance(payload, dict) else None
        if not rates:
            raise UpstreamError("Keine Wechselkurse")
        return {"base": payload.get("base", base), "date": payload.get("date"), "rates": rates}

    async def _fx(self, country: dict) -> dict:
        currencies = country.get("currencies") or []
        if not currencies:
            return {"status": "unavailable"}
        base = currencies[0].get("code")
        if not base:
            return {"status": "unavailable"}
        symbols = [c for c in ("EUR", "USD", "GBP") if c != base]
        if not symbols:
            return {"status": "unavailable"}
        res = await self._cached(f"fx:{base}", TTL_FX, lambda: self._fetch_fx(base, symbols))
        if res["status"] == "error":
            return {"status": "unavailable"}
        data = res["data"]
        return {
            "status": res["status"],
            "source": "frankfurter",
            "base": data.get("base", base),
            "date": data.get("date"),
            "rates": data.get("rates", {}),
            "fetched_at": res["fetched_at"],
            "as_of": iso(res["fetched_at"]),
            "symbols": symbols,
        }

    # ── Wikipedia ───────────────────────────────────────────────────────────
    async def _fetch_wiki(self, lang: str, title: str) -> dict:
        url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote(title, safe='')}"
        data = await self._get(url, headers={"Accept": "application/json"}, timeout=15)
        extract = (data.get("extract") or "").strip()
        if not extract or data.get("type") == "disambiguation":
            raise UpstreamError("Kein Wikipedia-Artikel")
        urls = data.get("content_urls") or {}
        desktop = (urls.get("desktop") or {}).get("page") or ""
        thumb = (data.get("thumbnail") or {}).get("source") or ""
        return {
            "title": data.get("title") or title,
            "extract": extract[:1500],
            "url": desktop,
            "thumbnail": thumb,
            "lang": lang,
        }

    async def _wiki_loader(self, lang: str, name: str, name_en: str) -> dict:
        try:
            return await self._fetch_wiki(lang, name)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 404:
                raise
        except UpstreamError:
            pass
        if lang != "en":
            return await self._fetch_wiki("en", name_en)
        raise UpstreamError("Kein Wikipedia-Artikel gefunden")

    async def wikipedia(self, country: dict, lang: str) -> dict:
        name = country["name"].get(lang) or country["name"]["en"]
        key = f"wiki:{lang}:{country['id']}"
        res = await self._cached(key, TTL_WIKIPEDIA, lambda: self._wiki_loader(lang, name, country["name"]["en"]))
        if res["status"] == "error":
            return {"status": "error", "error": res.get("error"), "source": "wikipedia"}
        data = res["data"]
        out = {
            "status": res["status"],
            "source": "wikipedia",
            "fetched_at": res["fetched_at"],
            "as_of": iso(res["fetched_at"]),
            "title": data.get("title"),
            "extract": data.get("extract"),
            "url": data.get("url"),
            "thumbnail": data.get("thumbnail") or None,
            "wiki_lang": data.get("lang", lang),
            "attribution": source_list(lang, ["wikipedia"]),
        }
        if res["status"] == "stale":
            out["error"] = res.get("error")
        return out

    # ── Open-Meteo: Geocoding + Wetter ──────────────────────────────────────
    async def _fetch_geocode(self, capital: str, cca2: str) -> dict:
        payload = await self._get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": capital, "count": 5, "language": "en", "format": "json", "countryCode": cca2},
            timeout=12,
        )
        results = payload.get("results") if isinstance(payload, dict) else None
        if not results:
            raise UpstreamError("Ort nicht gefunden")
        match = None
        for item in results:
            if (item.get("country_code") or "").upper() == cca2.upper():
                match = item
                break
        match = match or results[0]
        return {
            "name": match.get("name") or capital,
            "lat": match.get("latitude"),
            "lon": match.get("longitude"),
            "country_code": match.get("country_code"),
        }

    async def _fetch_weather(self, lat: float, lon: float) -> dict:
        payload = await self._get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": f"{lat:.4f}",
                "longitude": f"{lon:.4f}",
                "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,is_day",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "hourly": "temperature_2m,weather_code,precipitation_probability",
                "timezone": "auto",
                "forecast_days": 7,
            },
            timeout=15,
        )
        if not isinstance(payload, dict) or "current" not in payload:
            raise UpstreamError("Keine Wetterdaten")
        return payload

    async def _fetch_air(self, lat: float, lon: float) -> dict:
        payload = await self._get(
            "https://air-quality-api.open-meteo.com/v1/air-quality",
            params={
                "latitude": f"{lat:.4f}",
                "longitude": f"{lon:.4f}",
                "current": "pm10,pm2_5,european_aqi,uv_index",
                "timezone": "auto",
            },
            timeout=12,
        )
        if not isinstance(payload, dict) or "current" not in payload:
            raise UpstreamError("Keine Luftqualitätsdaten")
        return payload

    async def weather(self, country: dict, lang: str) -> dict:
        capital = country.get("capital") or ""
        place = capital
        lat, lon = None, None
        if capital:
            geo_res = await self._cached(
                f"geo:{country['id']}:{capital}",
                TTL_GEOCODE,
                lambda: self._fetch_geocode(capital, country["id"]),
            )
            if geo_res["status"] != "error":
                geo = geo_res["data"]
                place = geo.get("name") or capital
                lat, lon = geo.get("lat"), geo.get("lon")
        if (lat is None or lon is None) and country.get("latlng"):
            lat, lon = country["latlng"][0], country["latlng"][1]
            place = place or country["name"].get(lang) or ""
        if lat is None or lon is None:
            return {"status": "error", "error": "Keine Koordinaten", "source": "openmeteo"}
        return await self.weather_at(float(lat), float(lon), place, lang)

    async def weather_at(self, lat: float, lon: float, place: str, lang: str) -> dict:
        """Wetter + Luftqualität für beliebige Koordinaten (Hauptstadt oder Stadt)."""
        # v2: Schema mit 7 Tagen, Stundenverlauf und Tages-Regenwahrscheinlichkeit
        w_res, air_res = await asyncio.gather(
            self._cached(
                f"weather2:{lat:.2f}:{lon:.2f}",
                TTL_WEATHER,
                lambda: self._fetch_weather(lat, lon),
            ),
            self._cached(
                f"air:{lat:.2f}:{lon:.2f}",
                TTL_AIR,
                lambda: self._fetch_air(lat, lon),
            ),
            return_exceptions=True,
        )
        if isinstance(w_res, Exception):
            w_res = {"status": "error", "error": "Quelle gerade nicht erreichbar.", "detail": str(w_res)[:160]}
        air: dict = {"status": "error"}
        if isinstance(air_res, Exception):
            air = {"status": "error"}
        elif air_res.get("status") != "error":
            ac = (air_res.get("data") or {}).get("current") or {}
            air = {
                "status": air_res["status"],
                "source": "openmeteo",
                "pm2_5": ac.get("pm2_5"),
                "pm10": ac.get("pm10"),
                "european_aqi": ac.get("european_aqi"),
                "uv_index": ac.get("uv_index"),
                "time": ac.get("time"),
            }
            if air_res["status"] == "stale":
                air["error"] = air_res.get("error")
        if w_res["status"] == "error":
            return {"status": "error", "error": w_res.get("error"), "source": "openmeteo"}
        raw = w_res["data"]
        cur = raw.get("current") or {}
        daily_raw = raw.get("daily") or {}
        code = cur.get("weather_code")
        desc = (WMO.get(int(code), {}).get(lang)) if code is not None else None

        def day_desc(c):
            try:
                return WMO.get(int(c), {}).get(lang) or (WMO.get(int(c), {}).get("en"))
            except (TypeError, ValueError):
                return None

        days = []
        times = daily_raw.get("time") or []
        d_codes = daily_raw.get("weather_code") or []
        d_max = daily_raw.get("temperature_2m_max") or []
        d_min = daily_raw.get("temperature_2m_min") or []
        d_precip = daily_raw.get("precipitation_probability_max") or []
        for i, date in enumerate(times[:7]):
            try:
                days.append(
                    {
                        "date": date,
                        "code": d_codes[i] if i < len(d_codes) else None,
                        "description": day_desc(d_codes[i]) if i < len(d_codes) else None,
                        "tmin": d_min[i] if i < len(d_min) else None,
                        "tmax": d_max[i] if i < len(d_max) else None,
                        "precip": d_precip[i] if i < len(d_precip) else None,
                    }
                )
            except IndexError:
                continue

        hourly = []
        hourly_raw = raw.get("hourly") or {}
        h_times = hourly_raw.get("time") or []
        h_temps = hourly_raw.get("temperature_2m") or []
        h_codes = hourly_raw.get("weather_code") or []
        h_precip = hourly_raw.get("precipitation_probability") or []
        cur_hour = str(cur.get("time") or "")[:13]
        for i, t in enumerate(h_times):
            if cur_hour and str(t)[:13] < cur_hour:
                continue
            try:
                hourly.append(
                    {
                        "time": t,
                        "temp": h_temps[i] if i < len(h_temps) else None,
                        "code": h_codes[i] if i < len(h_codes) else None,
                        "precip": h_precip[i] if i < len(h_precip) else None,
                    }
                )
            except IndexError:
                continue
            if len(hourly) >= 24:
                break

        out = {
            "status": w_res["status"],
            "source": "openmeteo",
            "fetched_at": w_res["fetched_at"],
            "as_of": iso(w_res["fetched_at"]),
            "place": place,
            "lat": lat,
            "lon": lon,
            "current": {
                "temperature": cur.get("temperature_2m"),
                "apparent": cur.get("apparent_temperature"),
                "humidity": cur.get("relative_humidity_2m"),
                "wind": cur.get("wind_speed_10m"),
                "code": code,
                "description": desc,
                "is_day": cur.get("is_day"),
                "time": cur.get("time"),
            },
            "daily": days,
            "hourly": hourly,
            "air": air,
            "units": {"temperature": "°C", "wind": "km/h", "humidity": "%"},
            "attribution": source_list(lang, ["openmeteo"]),
        }
        if w_res["status"] == "stale":
            out["error"] = w_res.get("error")
        return out

    # ── USGS: Erdbeben ──────────────────────────────────────────────────────
    async def _fetch_usgs(self, feed: str) -> dict:
        url = f"https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_{feed}.geojson"
        payload = await self._get(url, timeout=20)
        feats = payload.get("features") if isinstance(payload, dict) else None
        if not isinstance(feats, list):
            raise UpstreamError("USGS-Feed ohne features")
        items = []
        for f in feats:
            props = f.get("properties") or {}
            geom = f.get("geometry") or {}
            coords = geom.get("coordinates") or [None, None, None]
            mag = props.get("mag")
            if mag is None or coords[0] is None or coords[1] is None:
                continue
            items.append(
                {
                    "id": f.get("id") or "",
                    "mag": float(mag),
                    "place": props.get("place") or "",
                    "time": props.get("time"),
                    "tsunami": bool(props.get("tsunami")),
                    "url": props.get("url") or "",
                    "lat": float(coords[1]),
                    "lon": float(coords[0]),
                    "depth_km": float(coords[2]) if len(coords) > 2 and coords[2] is not None else None,
                }
            )
        items.sort(key=lambda q: q.get("time") or 0, reverse=True)
        return {"items": items, "min_mag": QUAKE_MIN_MAG, "source_http": url}

    def _quake_distance(self, country: dict, lat: float, lon: float) -> float | None:
        dist = self.world_geo.distance_km(country["id"], lat, lon)
        if dist is not None:
            return dist
        center = country.get("latlng")
        if center:
            return haversine_km(lat, lon, center[0], center[1])
        return None

    async def quakes_country(self, country: dict, lang: str) -> dict:
        res = await self._cached("usgs:week", TTL_QUAKES, lambda: self._fetch_usgs("week"))
        if res["status"] == "error":
            return {"status": "error", "error": res.get("error"), "source": "usgs"}
        raw_items = res["data"].get("items", [])
        has_poly = self.world_geo.has_polygon(country["id"])
        max_dist = 500.0 if has_poly else QUAKE_RADIUS_KM
        matched = []
        for q in raw_items:
            if q["mag"] < QUAKE_MIN_MAG:
                continue
            dist = self._quake_distance(country, q["lat"], q["lon"])
            if dist is None or dist > max_dist:
                continue
            item = dict(q)
            item["distance_km"] = round(dist)
            item["inside"] = dist <= 0.5
            matched.append(item)
        matched.sort(key=lambda q: (q["distance_km"], -(q.get("time") or 0)))
        out = {
            "status": res["status"],
            "source": "usgs",
            "fetched_at": res["fetched_at"],
            "as_of": iso(res["fetched_at"]),
            "window_days": 7,
            "min_mag": QUAKE_MIN_MAG,
            "count": len(matched),
            "items": matched[:8],
            "radius_km": int(max_dist),
            "attribution": source_list(lang, ["usgs"]),
        }
        if res["status"] == "stale":
            out["error"] = res.get("error")
        return out

    async def quakes_world(self, lang: str) -> dict:
        res = await self._cached("usgs:day", TTL_QUAKES, lambda: self._fetch_usgs("day"))
        if res["status"] == "error":
            return {"status": "error", "error": res.get("error"), "source": "usgs"}
        items = [q for q in res["data"].get("items", []) if q["mag"] >= QUAKE_MIN_MAG]
        items.sort(key=lambda q: q.get("time") or 0, reverse=True)
        out = {
            "status": res["status"],
            "source": "usgs",
            "fetched_at": res["fetched_at"],
            "as_of": iso(res["fetched_at"]),
            "window_hours": 24,
            "min_mag": QUAKE_MIN_MAG,
            "count": len(items),
            "items": items[:8],
            "attribution": source_list(lang, ["usgs"]),
        }
        if res["status"] == "stale":
            out["error"] = res.get("error")
        return out

    async def quakes_layer(self, window: str, lang: str) -> dict:
        """Alle Beben M ≥ 4,5 eines Fensters (day|week) mit Koordinaten für die Karte."""
        feed = "week" if window == "week" else "day"
        res = await self._cached(f"usgs:{feed}", TTL_QUAKES, lambda: self._fetch_usgs(feed))
        if res["status"] == "error":
            return {"status": "error", "error": res.get("error"), "source": "usgs"}
        raw_items = [q for q in res["data"].get("items", []) if q["mag"] >= QUAKE_MIN_MAG]
        raw_items.sort(key=lambda q: q.get("time") or 0, reverse=True)
        items = []
        for q in raw_items[:300]:
            ts = q.get("time")
            items.append(
                {
                    "id": q.get("id") or "",
                    "mag": q["mag"],
                    "place": q.get("place") or "",
                    "time": ts,
                    "published": iso(ts / 1000) if ts else None,
                    "lat": q["lat"],
                    "lon": q["lon"],
                    "depth_km": q.get("depth_km"),
                    "tsunami": q.get("tsunami", False),
                    "url": q.get("url") or "",
                }
            )
        out = {
            "status": res["status"],
            "source": "usgs",
            "fetched_at": res["fetched_at"],
            "as_of": iso(res["fetched_at"]),
            "window": feed,
            "min_mag": QUAKE_MIN_MAG,
            "count": len(raw_items),
            "items": items,
            "attribution": source_list(lang, ["usgs"]),
        }
        if res["status"] == "stale":
            out["error"] = res.get("error")
        return out

    # ── Google News RSS ─────────────────────────────────────────────────────
    def _gnews_params(self, lang: str, query: str | None) -> dict:
        if lang == "en":
            p = {"hl": "en-US", "gl": "US", "ceid": "US:en"}
        else:
            p = {"hl": "de", "gl": "DE", "ceid": "DE:de"}
        if query:
            p["q"] = query
        return p

    async def _fetch_gnews(self, lang: str, query: str | None) -> list[dict]:
        params = self._gnews_params(lang, query)
        url = "https://news.google.com/rss/search" if query else "https://news.google.com/rss"
        last_exc: Exception | None = None
        for attempt in range(3):
            # Google drosselt Bursts (429) – Anfragen global nacheinander mit Abstand.
            async with self._gnews_lock:
                wait = 1.5 - (time.monotonic() - self._gnews_last)
                if wait > 0:
                    await asyncio.sleep(wait)
                try:
                    text = await self._get(
                        url,
                        params=params,
                        headers={"Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8"},
                        expect_json=False,
                        timeout=15,
                    )
                    self._gnews_last = time.monotonic()
                    return parse_rss(text)
                except httpx.HTTPStatusError as exc:
                    self._gnews_last = time.monotonic()
                    if exc.response.status_code == 429 and attempt < 2:
                        last_exc = exc
                    else:
                        raise
                except Exception:
                    self._gnews_last = time.monotonic()
                    raise
            await asyncio.sleep(2.5 * (attempt + 1))
        raise last_exc or UpstreamError("Google News nicht erreichbar")

    async def news_country(self, country: dict, lang: str) -> dict:
        name = country["name"].get(lang) or country["name"]["en"]
        query = f'"{name}"'
        key = f"gnews:country:{country['id']}:{lang}"
        res = await self._cached(key, TTL_NEWS, lambda: self._fetch_gnews(lang, query))
        if res["status"] == "error":
            return {"status": "error", "error": res.get("error"), "source": "googlenews"}
        items = res["data"] or []
        out = {
            "status": res["status"],
            "source": "googlenews",
            "fetched_at": res["fetched_at"],
            "as_of": iso(res["fetched_at"]),
            "query": query,
            "count": len(items),
            "items": items[:20],
            "attribution": source_list(lang, ["googlenews"]),
        }
        if res["status"] == "stale":
            out["error"] = res.get("error")
        return out

    async def news_world(self, lang: str) -> dict:
        key = f"gnews:top:{lang}"
        res = await self._cached(key, TTL_NEWS, lambda: self._fetch_gnews(lang, None))
        if res["status"] == "error":
            return {"status": "error", "error": res.get("error"), "source": "googlenews"}
        items = res["data"] or []
        out = {
            "status": res["status"],
            "source": "googlenews",
            "fetched_at": res["fetched_at"],
            "as_of": iso(res["fetched_at"]),
            "count": len(items),
            "items": items[:15],
            "attribution": source_list(lang, ["googlenews"]),
        }
        if res["status"] == "stale":
            out["error"] = res.get("error")
        return out
