"""Konfiguration & Konstanten für WeltAtlas."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "WeltAtlas"
APP_VERSION = "1.1.0"

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = Path(
    os.getenv("WELTATLAS_STATIC_DIR", str(BASE_DIR.parent / "frontend" / "dist"))
).resolve()
DATA_DIR = Path(os.getenv("WELTATLAS_DATA_DIR", "/var/lib/weltatlas")).resolve()
COUNTRIES_FILE = BASE_DIR / "data" / "countries.json"
CITIES_FILE = BASE_DIR / "data" / "cities.json"

PORT = int(os.getenv("WELTATLAS_PORT", os.getenv("PORT", "8794")))
HOST = os.getenv("WELTATLAS_HOST", "0.0.0.0")
LANGS = ("de", "en", "ru")
DEFAULT_LANG = "de"

USER_AGENT = f"WeltAtlas/{APP_VERSION} (self-hosted country atlas; +https://github.com/HatchetMan111/WeltAtlasServer)"

# Cache-TTLs in Sekunden
TTL_WORLD_BANK = 24 * 3600
TTL_WIKIPEDIA = 7 * 24 * 3600
TTL_WEATHER = 30 * 60
TTL_GEOCODE = 30 * 24 * 3600
TTL_QUAKES = 10 * 60
TTL_NEWS = 15 * 60
TTL_FX = 6 * 3600
TTL_AIR = 30 * 60

# Erdbeben: M ≥ 4,5; Umkreis um den Ländermittelpunkt, falls keine BBox vorliegt
QUAKE_MIN_MAG = 4.5
QUAKE_RADIUS_KM = 1500.0
QUAKE_BBOX_PAD_DEG = 1.0

UPSTREAM_TIMEOUT = float(os.getenv("WELTATLAS_UPSTREAM_TIMEOUT", "15"))
