"""Quellen-Metadaten für WeltAtlas (Anzeige auf der Quellen-Seite und in Modulen)."""

from __future__ import annotations

SOURCES: dict[str, dict] = {
    "restcountries": {
        "id": "restcountries",
        "name": "REST Countries (Snapshot)",
        "purpose": {
            "de": "Steckbrief: Name, Hauptstadt, Region, Fläche, Sprachen, Zeitzonen, Währung",
            "en": "Profile: name, capital, region, area, languages, timezones, currency",
        },
        "url": "https://restcountries.com/",
        "repo": "https://github.com/restcountries/restcountries",
        "license": "MPL-2.0 (Code) / ODbL-1.0 (Daten, mledoze/countries)",
        "license_url": "https://github.com/restcountries/restcountries/blob/master/LICENSE",
        "attribution": "REST Countries / mledoze/countries",
        "redistribution": "attribution",
    },
    "naturalearth": {
        "id": "naturalearth",
        "name": "Natural Earth",
        "purpose": {
            "de": "Weltkarte (Ländergrenzen, 1:110 Mio.)",
            "en": "World map (country borders, 1:110m)",
        },
        "url": "https://www.naturalearthdata.com/",
        "license": "Public Domain",
        "license_url": "https://www.naturalearthdata.com/about/terms-of-use/",
        "attribution": "Natural Earth",
        "redistribution": "public-domain",
    },
    "worldbank": {
        "id": "worldbank",
        "name": "World Bank Open Data",
        "purpose": {
            "de": "Wirtschaft: BIP, Wachstum, BIP pro Kopf, Inflation, Arbeitslosigkeit, Bevölkerung",
            "en": "Economy: GDP, growth, GDP per capita, inflation, unemployment, population",
        },
        "url": "https://data.worldbank.org/",
        "license": "CC BY 4.0",
        "license_url": "https://datacatalog.worldbank.org/public-licenses",
        "attribution": "The World Bank",
        "redistribution": "attribution",
    },
    "wikipedia": {
        "id": "wikipedia",
        "name": "Wikipedia (Wikimedia REST API)",
        "purpose": {"de": "Kurzbeschreibung des Landes", "en": "Country summary"},
        "url": "https://www.wikipedia.org/",
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "attribution": "Wikipedia-Autoren",
        "redistribution": "share-alike",
    },
    "openmeteo": {
        "id": "openmeteo",
        "name": "Open-Meteo",
        "purpose": {
            "de": "Wetter: aktuell und 4-Tage-Vorhersage für die Hauptstadt",
            "en": "Weather: current conditions and 4-day forecast for the capital",
        },
        "url": "https://open-meteo.com/",
        "license": "CC BY 4.0",
        "license_url": "https://open-meteo.com/en/license",
        "attribution": "Open-Meteo.com",
        "redistribution": "attribution",
    },
    "usgs": {
        "id": "usgs",
        "name": "USGS Earthquake Hazards Program",
        "purpose": {
            "de": "Erdbeben: M ≥ 4,5 der letzten 7 Tage im und nahe dem Land",
            "en": "Earthquakes: M ≥ 4.5 in the last 7 days in or near the country",
        },
        "url": "https://earthquake.usgs.gov/",
        "license": "Public Domain (US-Bundesbehörde)",
        "license_url": "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
        "attribution": "U.S. Geological Survey",
        "redistribution": "public-domain",
    },
    "googlenews": {
        "id": "googlenews",
        "name": "Google News RSS",
        "purpose": {
            "de": "Schlagzeilen zum Land und Weltnachrichten (nur Überschriften und Links)",
            "en": "Headlines about the country and world news (headlines and links only)",
        },
        "url": "https://news.google.com/",
        "license": "Google-News-Nutzungsbedingungen (persönlicher Feed)",
        "license_url": "https://policies.google.com/terms",
        "attribution": "Google News; Rechte der Artikel bei den Herausgebern",
        "redistribution": "personal-feed",
    },
    "frankfurter": {
        "id": "frankfurter",
        "name": "Frankfurter (EZB-Referenzkurse)",
        "purpose": {
            "de": "Wechselkurse der Landeswährung",
            "en": "Exchange rates of the national currency",
        },
        "url": "https://frankfurter.dev/",
        "license": "MIT (Code) / EZB-Referenzkurse",
        "license_url": "https://www.ecb.europa.eu/stats/ecb_statistics/governance_and_quality_framework/html/usage_policy.en.html",
        "attribution": "Europäische Zentralbank via Frankfurter",
        "redistribution": "attribution",
    },
}

# Reihenfolge auf der Quellen-Seite
SOURCE_ORDER = [
    "restcountries",
    "naturalearth",
    "worldbank",
    "wikipedia",
    "openmeteo",
    "usgs",
    "googlenews",
    "frankfurter",
]


def source_list(lang: str, ids: list[str] | None = None) -> list[dict]:
    keys = ids if ids is not None else SOURCE_ORDER
    out = []
    for key in keys:
        src = SOURCES.get(key)
        if not src:
            continue
        item = dict(src)
        purpose = src.get("purpose") or {}
        item["purpose_text"] = purpose.get(lang) or purpose.get("en") or ""
        out.append(item)
    return out
