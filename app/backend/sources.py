"""Quellen-Metadaten für WeltAtlas (Anzeige auf der Quellen-Seite und in Modulen)."""

from __future__ import annotations

SOURCES: dict[str, dict] = {
    "restcountries": {
        "id": "restcountries",
        "name": "REST Countries (Snapshot)",
        "purpose": {
            "de": "Steckbrief: Name, Hauptstadt, Region, Fläche, Sprachen, Zeitzonen, Währung",
            "en": "Profile: name, capital, region, area, languages, timezones, currency",
            "ru": "Профиль: название, столица, регион, площадь, языки, часовые пояса, валюта",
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
            "ru": "Карта мира (границы стран, 1:110 млн)",
        },
        "url": "https://www.naturalearthdata.com/",
        "license": "Public Domain",
        "license_url": "https://www.naturalearthdata.com/about/terms-of-use/",
        "attribution": "Natural Earth",
        "redistribution": "public-domain",
    },
    "geonames": {
        "id": "geonames",
        "name": "GeoNames (cities15000)",
        "purpose": {
            "de": "Städte: größte Städte je Land mit Einwohnerzahl und Koordinaten",
            "en": "Cities: largest cities per country with population and coordinates",
            "ru": "Города: крупнейшие города стран с населением и координатами",
        },
        "url": "https://www.geonames.org/",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "GeoNames.org",
        "redistribution": "attribution",
    },
    "worldbank": {
        "id": "worldbank",
        "name": "World Bank Open Data",
        "purpose": {
            "de": "Wirtschaft: BIP, Wachstum, BIP pro Kopf, Inflation, Arbeitslosigkeit, Bevölkerung, Lebenserwartung, CO₂, Internet, F&E, Leistungsbilanz, Exporte; Karten-Modi",
            "en": "Economy: GDP, growth, GDP per capita, inflation, unemployment, population, life expectancy, CO₂, internet, R&D, current account, exports; map modes",
            "ru": "Экономика: ВВП, рост, ВВП на душу населения, инфляция, безработица, население, продолжительность жизни, CO₂, интернет, НИОКР, счёт текущих операций, экспорт; режимы карты",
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
        "purpose": {
            "de": "Kurzbeschreibung des Landes",
            "en": "Country summary",
            "ru": "Краткое описание страны",
        },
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
            "de": "Wetter: aktuell, 7-Tage-Vorhersage, Stundenverlauf, Luftqualität (AQI, UV, Feinstaub) für Hauptstadt und Städte",
            "en": "Weather: current conditions, 7-day forecast, hourly outlook, air quality (AQI, UV, particulate matter) for capital and cities",
            "ru": "Погода: текущая, прогноз на 7 дней, почасовой ход, качество воздуха (AQI, УФ, частицы) для столицы и городов",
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
            "de": "Erdbeben: M ≥ 4,5 der letzten 7 Tage im und nahe dem Land; Karten-Layer 24 h / 7 Tage",
            "en": "Earthquakes: M ≥ 4.5 in the last 7 days in or near the country; map layer 24 h / 7 days",
            "ru": "Землетрясения: M ≥ 4,5 за 7 дней в стране и рядом; слой карты 24 ч / 7 дней",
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
            "de": "Schlagzeilen zum Land und Weltnachrichten (nur Überschriften und Links), auch als RSS-Feed",
            "en": "Headlines about the country and world news (headlines and links only), also as RSS feed",
            "ru": "Заголовки о стране и новости мира (только заголовки и ссылки), также в RSS-ленте",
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
            "ru": "Курсы валют национальной валюты",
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
    "geonames",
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
