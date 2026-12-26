"""Länder-Stammdaten aus dem gebündelten Snapshot."""

from __future__ import annotations

import json
from typing import Any

from config import COUNTRIES_FILE


class CountryStore:
    def __init__(self, path=COUNTRIES_FILE):
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.as_of: str = payload.get("asOf", "")
        self.source: dict = payload.get("source", {})
        self._items: list[dict] = payload.get("countries", [])
        self._by_id: dict[str, dict] = {c["id"].upper(): c for c in self._items}

    def __len__(self) -> int:
        return len(self._items)

    def get(self, code: str | None) -> dict | None:
        if not code:
            return None
        return self._by_id.get(code.strip().upper())

    def all(self) -> list[dict]:
        return list(self._items)

    def list_for_frontend(self, lang: str) -> list[dict]:
        out = []
        for c in self._items:
            name = c["name"].get(lang) or c["name"]["en"]
            latlng = c.get("latlng") or [None, None]
            out.append(
                {
                    "id": c["id"],
                    "name": name,
                    "name_en": c["name"]["en"],
                    "flag": c.get("flagEmoji", ""),
                    "capital": c.get("capital", ""),
                    "region": (c.get("region") or {}).get(lang) or (c.get("region") or {}).get("en", ""),
                    "population": c.get("population"),
                    "area": c.get("area"),
                    "lat": latlng[0],
                    "lon": latlng[1],
                }
            )
        out.sort(key=lambda x: (x["name"].casefold()))
        return out

    @staticmethod
    def public(country: dict[str, Any], lang: str) -> dict[str, Any]:
        """Lokalisierten Steckbrief für die API bauen."""
        name = country["name"].get(lang) or country["name"]["en"]
        return {
            "id": country["id"],
            "cca3": country.get("cca3", ""),
            "name": name,
            "name_en": country["name"]["en"],
            "official": (country.get("official") or {}).get(lang) or (country.get("official") or {}).get("en", ""),
            "flag": country.get("flagEmoji", ""),
            "flag_url": country.get("flagSvg", ""),
            "capital": country.get("capital", ""),
            "region": (country.get("region") or {}).get(lang) or "",
            "region_en": (country.get("region") or {}).get("en", ""),
            "subregion": (country.get("subregion") or {}).get(lang) or "",
            "population": country.get("population"),
            "area": country.get("area"),
            "currency": (country.get("currencies") or [None])[0],
            "currencies": country.get("currencies") or [],
            "languages": [
                {"code": l.get("code", ""), "name": (l.get("name") or {}).get(lang) or (l.get("name") or {}).get("en", "")}
                for l in (country.get("languages") or [])
            ],
            "timezones": country.get("timezones") or [],
            "latlng": country.get("latlng"),
            "bbox": country.get("bbox"),
            "car_side": country.get("carSide", ""),
            "calling_code": country.get("callingCode", ""),
            "un_member": country.get("unMember", False),
            "independent": country.get("independent", False),
            "landlocked": country.get("landlocked", False),
            "borders": country.get("borders") or [],
            "maps": country.get("maps") or {},
        }
