"""Städte-Stammdaten aus dem gebündelten GeoNames-Snapshot (cities15000)."""

from __future__ import annotations

import json
import unicodedata
from typing import Any

from config import CITIES_FILE


def _norm(value: str) -> str:
    text = unicodedata.normalize("NFD", value or "")
    # Kombinierende Zeichen entfernen (lateinische Diakritika); kyrillische
    # Buchstaben bleiben erhalten, damit die Städtesuche auch auf Russisch klappt.
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn" or "CYRILLIC" in unicodedata.name(ch, ""))
    return text.casefold().strip()


class CityStore:
    def __init__(self, path=CITIES_FILE):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 – App läuft auch ohne Städtedatei
            payload = {}
        self.as_of: str = payload.get("asOf", "")
        self.source: dict = payload.get("source", {})
        self._by_country: dict[str, list[dict]] = payload.get("cities") or {}
        self._countries = None

    def set_countries(self, store) -> None:
        """CountryStore nachrüsten (für lokalisierte Länderinfos in der Suche)."""
        self._countries = store

    def for_country(self, country_id: str) -> list[dict]:
        return [dict(c) for c in self._by_country.get(country_id.upper(), [])]

    def count(self) -> int:
        return sum(len(v) for v in self._by_country.values())

    def _item(self, country_id: str, city: dict, lang: str) -> dict | None:
        if self._countries is None:
            return None
        country = self._countries.get(country_id)
        if country is None:
            return None
        name = country["name"].get(lang) or country["name"]["en"]
        return {
            "city": city.get("name") or "",
            "ascii": city.get("ascii") or "",
            "country": country_id,
            "country_name": name,
            "flag": country.get("flagEmoji", ""),
            "lat": city.get("lat"),
            "lon": city.get("lon"),
            "pop": city.get("pop"),
            "tz": city.get("tz") or "",
        }

    def search(self, query: str, lang: str, limit: int = 12) -> list[dict]:
        """Städtesuche; leere Anfrage liefert die größten Städte weltweit."""
        q = _norm(query)
        scored: list[tuple[float, int, dict]] = []
        for cc, cities in self._by_country.items():
            country_name = ""
            if self._countries is not None:
                c = self._countries.get(cc)
                if c is not None:
                    country_name = c["name"].get(lang) or c["name"]["en"]
            for city in cities:
                if not q:
                    score = 1.0
                else:
                    names = [city.get("name") or "", city.get("ascii") or ""] + list(city.get("alt") or [])
                    score = 0.0
                    for n in names:
                        nn = _norm(n)
                        if not nn:
                            continue
                        if nn == q:
                            score = max(score, 100.0)
                        elif nn.startswith(q):
                            score = max(score, 80.0)
                        elif nn.startswith(q + " ") or f" {q}" in nn:
                            score = max(score, 60.0)
                        elif nn.startswith(q) or q in nn:
                            score = max(score, 45.0)
                    if country_name and _norm(country_name).startswith(q):
                        score = max(score, 25.0)
                if score > 0:
                    scored.append((score, int(city.get("pop") or 0), {"cc": cc, "city": city}))
        if q:
            scored.sort(key=lambda x: (-x[0], -x[1]))
        else:
            scored.sort(key=lambda x: -x[1])
        out = []
        for _score, _pop, row in scored[: limit * 2]:
            item = self._item(row["cc"], row["city"], lang)
            if item is None:
                continue
            item["match"] = round(_score, 1)
            out.append(item)
            if len(out) >= limit:
                break
        if q:
            for it in out:
                it.pop("match", None)
        else:
            for it in out:
                it.pop("match", None)
        return out
