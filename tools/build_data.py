#!/usr/bin/env python3
"""Baut die gebündelten Basisdaten für WeltAtlas:

  app/backend/data/countries.json   – kompakter Länder-Snapshot (aus dem
                                      REST-Countries-Repo, Datenquelle mledoze/countries)
  app/backend/data/cities.json      – Top-10-Städte je Land (GeoNames cities15000)
  app/frontend/public/world.geojson – schlanke Natural-Earth-110m-Weltkarte
                                      (Projektion macht das Frontend)

Alle Quellen sind frei: REST Countries steht unter MPL-2.0 (Daten: ODbL),
GeoNames unter CC BY 4.0, Natural Earth ist Public Domain. Die Snapshots
werden einmalig gebaut und mit ins Repo genommen, damit die App auch ohne
Internet startet und die Karte sofort da ist (Live-Zahlen kommen zur Laufzeit
von World Bank & Co.).

Aufruf:  python3 tools/build_data.py [--cache-dir /tmp/weltatlas-data]
"""
from __future__ import annotations

import argparse
import io
import json
import math
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTRIES_OUT = ROOT / "app" / "backend" / "data" / "countries.json"
CITIES_OUT = ROOT / "app" / "backend" / "data" / "cities.json"
GEO_OUT = ROOT / "app" / "frontend" / "public" / "world.geojson"
GEO_BACKEND_OUT = ROOT / "app" / "backend" / "data" / "world.geojson"

CITY_SOURCE = "https://download.geonames.org/export/dump/cities15000.zip"
CITIES_PER_COUNTRY = 10

SOURCES = {
    "countries": [
        "https://raw.githubusercontent.com/restcountries/restcountries/master/src/main/resources/countriesV3.1.json",
        "https://cdn.jsdelivr.net/gh/restcountries/restcountries@master/src/main/resources/countriesV3.1.json",
    ],
    "geo": [
        "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_admin_0_countries.geojson",
        "https://cdn.jsdelivr.net/gh/nvkelso/natural-earth-vector@master/geojson/ne_110m_admin_0_countries.geojson",
    ],
}

REGION_DE = {
    "Africa": "Afrika",
    "America": "Amerika",
    "Americas": "Amerika",
    "Antarctic": "Antarktis",
    "Antarctica": "Antarktis",
    "Asia": "Asien",
    "Europe": "Europa",
    "Oceania": "Ozeanien",
}

SUBREGION_DE = {
    "Australia and New Zealand": "Australien und Neuseeland",
    "Caribbean": "Karibik",
    "Central America": "Mittelamerika",
    "Central Asia": "Zentralasien",
    "Eastern Africa": "Ostafrika",
    "Eastern Asia": "Ostasien",
    "Eastern Europe": "Osteuropa",
    "Melanesia": "Melanesien",
    "Micronesia": "Mikronesien",
    "Middle Africa": "Mittelafrika",
    "North America": "Nordamerika",
    "Northern Africa": "Nordafrika",
    "Northern America": "Nordamerika",
    "Northern Europe": "Nordeuropa",
    "Polynesia": "Polynesien",
    "South America": "Südamerika",
    "South-Eastern Asia": "Südostasien",
    "Southeast Asia": "Südostasien",
    "Southern Africa": "Südliches Afrika",
    "Southern Asia": "Südasien",
    "Southern Europe": "Südeuropa",
    "Western Africa": "Westafrika",
    "Western Asia": "Westasien",
    "Western Europe": "Westeuropa",
    "Seven seas (open ocean)": "Weltmeere",
}

REGION_RU = {
    "Africa": "Африка",
    "America": "Америка",
    "Americas": "Америка",
    "Antarctic": "Антарктика",
    "Antarctica": "Антарктика",
    "Asia": "Азия",
    "Europe": "Европа",
    "Oceania": "Океания",
}

SUBREGION_RU = {
    "Australia and New Zealand": "Австралия и Новая Зеландия",
    "Caribbean": "Карибы",
    "Central America": "Центральная Америка",
    "Central Asia": "Центральная Азия",
    "Eastern Africa": "Восточная Африка",
    "Eastern Asia": "Восточная Азия",
    "Eastern Europe": "Восточная Европа",
    "Melanesia": "Меланезия",
    "Micronesia": "Микронезия",
    "Middle Africa": "Центральная Африка",
    "North America": "Северная Америка",
    "Northern Africa": "Северная Африка",
    "Northern America": "Северная Америка",
    "Northern Europe": "Северная Европа",
    "Polynesia": "Полинезия",
    "South America": "Южная Америка",
    "South-Eastern Asia": "Юго-Восточная Азия",
    "Southeast Asia": "Юго-Восточная Азия",
    "Southern Africa": "Южная Африка",
    "Southern Asia": "Южная Азия",
    "Southern Europe": "Южная Европа",
    "Western Africa": "Западная Африка",
    "Western Asia": "Западная Азия",
    "Western Europe": "Западная Европа",
    "Seven seas (open ocean)": "Открытый океан",
}

LANGUAGE_DE = {
    "Arabic": "Arabisch", "Armenian": "Armenisch", "Azerbaijani": "Aserbaidschanisch",
    "Belarusian": "Belarussisch", "Bengali": "Bengalisch", "Bosnian": "Bosnisch",
    "Bulgarian": "Bulgarisch", "Burmese": "Birmanisch", "Catalan": "Katalanisch",
    "Chinese": "Chinesisch", "Croatian": "Kroatisch", "Czech": "Tschechisch",
    "Danish": "Dänisch", "Dhivehi": "Dhivehi", "Dutch": "Niederländisch",
    "Dzongkha": "Dzongkha", "English": "Englisch", "Estonian": "Estnisch",
    "Filipino": "Filipino", "Finnish": "Finnisch", "French": "Französisch",
    "Georgian": "Georgisch", "German": "Deutsch", "Greek": "Griechisch",
    "Haitian Creole": "Haitianisch", "Hebrew": "Hebräisch", "Hindi": "Hindi",
    "Hungarian": "Ungarisch", "Icelandic": "Isländisch", "Indonesian": "Indonesisch",
    "Irish": "Irisch", "Italian": "Italienisch", "Japanese": "Japanisch",
    "Kazakh": "Kasachisch", "Khmer": "Khmer", "Korean": "Koreanisch",
    "Kyrgyz": "Kirgisisch", "Lao": "Laotisch", "Latvian": "Lettisch",
    "Lithuanian": "Litauisch", "Luxembourgish": "Luxemburgisch", "Macedonian": "Mazedonisch",
    "Malay": "Malaiisch", "Maltese": "Maltesisch", "Mongolian": "Mongolisch",
    "Nepali": "Nepalesisch", "Norwegian": "Norwegisch", "Pashto": "Paschtunisch",
    "Persian": "Persisch", "Polish": "Polnisch", "Portuguese": "Portugiesisch",
    "Romanian": "Rumänisch", "Romansh": "Rätoromanisch", "Russian": "Russisch",
    "Serbian": "Serbisch", "Sinhala": "Singhalesisch", "Slovak": "Slowakisch",
    "Slovenian": "Slowenisch", "Somali": "Somali", "Spanish": "Spanisch",
    "Swahili": "Suaheli", "Swedish": "Schwedisch", "Tajik": "Tadschikisch",
    "Tamil": "Tamil", "Tatar": "Tatarisch", "Tetum": "Tetum", "Thai": "Thailändisch",
    "Tongan": "Tongaisch", "Turkish": "Türkisch", "Turkmen": "Turkmenisch",
    "Ukrainian": "Ukrainisch", "Urdu": "Urdu", "Uzbek": "Usbekisch",
    "Vietnamese": "Vietnamesisch", "Zulu": "Zulu",
}

CURRENCY_DE = {
    "AED": "VAE-Dirham", "AFN": "Afghani", "ALL": "Albanischer Lek", "AMD": "Armenischer Dram",
    "ANG": "Niederländisch-Antillischer Gulden", "AOA": "Angolanischer Kwanza",
    "ARS": "Argentinischer Peso", "AUD": "Australischer Dollar", "AZN": "Aserbaidschanischer Manat",
    "BAM": "Konvertible Mark", "BDT": "Bangladeschischer Taka", "BGN": "Bulgarischer Lew",
    "BHD": "Bahrainischer Dinar", "BIF": "Burundischer Franc", "BND": "Brunei-Dollar",
    "BOB": "Bolivianischer Boliviano", "BRL": "Brasilianischer Real", "BTN": "Bhutanischer Ngultrum",
    "BWP": "Botswanischer Pula", "BYN": "Belarussischer Rubel", "BZD": "Belize-Dollar",
    "CAD": "Kanadischer Dollar", "CDF": "Kongolesischer Franc", "CHF": "Schweizer Franken",
    "CLP": "Chilenischer Peso", "CNY": "Chinesischer Yuan", "COP": "Kolumbianischer Peso",
    "CRC": "Costa-Rica-Colón", "CUP": "Kubanischer Peso", "CVE": "Kap-Verde-Escudo",
    "CZK": "Tschechische Krone", "DJF": "Dschibuti-Franc", "DKK": "Dänische Krone",
    "DOP": "Dominikanischer Peso", "DZD": "Algerischer Dinar", "EGP": "Ägyptisches Pfund",
    "ERN": "Eritreischer Nakfa", "ETB": "Äthiopischer Birr", "EUR": "Euro",
    "FJD": "Fidschi-Dollar", "GBP": "Britisches Pfund", "GEL": "Georgischer Lari",
    "GHS": "Ghanaischer Cedi", "GMD": "Gambischer Dalasi", "GNF": "Guineischer Franc",
    "GTQ": "Guatemaltekischer Quetzal", "GYD": "Guyanischer Dollar", "HKD": "Hongkong-Dollar",
    "HNL": "Honduranischer Lempira", "HTG": "Haitianische Gourde", "HUF": "Ungarischer Forint",
    "IDR": "Indonesische Rupiah", "ILS": "Israelischer Schekel", "INR": "Indische Rupie",
    "IQD": "Irakischer Dinar", "IRR": "Iranischer Rial", "ISK": "Isländische Krone",
    "JMD": "Jamaika-Dollar", "JOD": "Jordanischer Dinar", "JPY": "Japanischer Yen",
    "KES": "Kenia-Schilling", "KGS": "Kirgisischer Som", "KHR": "Kambodschanischer Riel",
    "KMF": "Komoren-Franc", "KPW": "Nordkoreanischer Won", "KRW": "Südkoreanischer Won",
    "KWD": "Kuwaitischer Dinar", "KYD": "Kaiman-Dollar", "KZT": "Kasachischer Tenge",
    "LAK": "Laotischer Kip", "LBP": "Libanesisches Pfund", "LKR": "Sri-Lanka-Rupie",
    "LRD": "Liberianischer Dollar", "LSL": "Lesothischer Loti", "LYD": "Libyscher Dinar",
    "MAD": "Marokkanischer Dirham", "MDL": "Moldauischer Leu", "MGA": "Madagassischer Ariary",
    "MKD": "Nordmazedonischer Denar", "MMK": "Myanmarischer Kyat", "MNT": "Mongolischer Tögrög",
    "MOP": "Macau-Pataca", "MRU": "Mauretanischer Ouguiya", "MUR": "Mauritius-Rupie",
    "MVR": "Maledivische Rufiyaa", "MWK": "Malawischer Kwacha", "MXN": "Mexikanischer Peso",
    "MYR": "Malaysischer Ringgit", "MZN": "Mosambikanischer Metical", "NAD": "Namibischer Dollar",
    "NGN": "Nigerianischer Naira", "NIO": "Nicaraguanischer Córdoba", "NOK": "Norwegische Krone",
    "NPR": "Nepalesische Rupie", "NZD": "Neuseeland-Dollar", "OMR": "Omanischer Rial",
    "PAB": "Panamaischer Balboa", "PEN": "Peruanischer Sol", "PGK": "Papua-Neuguinea-Kina",
    "PHP": "Philippinischer Peso", "PKR": "Pakistanische Rupie", "PLN": "Polnischer Złoty",
    "PYG": "Paraguayischer Guaraní", "QAR": "Katarischer Rial", "RON": "Rumänischer Leu",
    "RSD": "Serbischer Dinar", "RUB": "Russischer Rubel", "RWF": "Ruanda-Franc",
    "SAR": "Saudi-Riyal", "SBD": "Salomonen-Dollar", "SCR": "Seychellen-Rupie",
    "SDG": "Sudanesisches Pfund", "SEK": "Schwedische Krone", "SGD": "Singapur-Dollar",
    "SLE": "Sierra-leonischer Leone", "SOS": "Somalischer Schilling", "SRD": "Surinamischer Dollar",
    "SSP": "Südsudanesisches Pfund", "STN": "São-toméischer Dobra", "SYP": "Syrisches Pfund",
    "SZL": "Swasiländischer Lilangeni", "THB": "Thailändischer Baht", "TJS": "Tadschikischer Somoni",
    "TMT": "Turkmenischer Manat", "TND": "Tunesischer Dinar", "TOP": "Tonganischer Paʻanga",
    "TRY": "Türkische Lira", "TTD": "Trinidad-und-Tobago-Dollar", "TWD": "Neuer Taiwan-Dollar",
    "TZS": "Tansanischer Schilling", "UAH": "Ukrainische Hrywnja", "UGX": "Uganda-Schilling",
    "USD": "US-Dollar", "UYU": "Uruguayischer Peso", "UZS": "Usbekischer Soʻm",
    "VES": "Venezolanischer Bolívar", "VND": "Vietnamesischer Đồng", "VUV": "Vanuatu-Vatu",
    "WST": "Samoa-Tala", "XAF": "Zentralafrikanischer CFA-Franc", "XCD": "Ostkaribischer Dollar",
    "XOF": "Westafrikanischer CFA-Franc", "XPF": "CFP-Franc", "YER": "Jemenitischer Rial",
    "ZAR": "Südafrikanischer Rand", "ZMW": "Sambischer Kwacha", "ZWL": "Simbabwe-Dollar",
}

# Natural-Earth-Features ohne brauchbaren ISO-Code → Zuordnung (falls nötig)
NE_FALLBACK = {
    "Kosovo": "XK",
    "Taiwan": "TW",
    "Palestine": "PS",
    "Western Sahara": "EH",
    "Greenland": "GL",
    "Puerto Rico": "PR",
    "New Caledonia": "NC",
    "French Polynesia": "PF",
    "Falkland Is.": "FK",
    "Fr. S. Antarctic Lands": "TF",
    "N. Cyprus": "x-ncyprus",
    "Somaliland": "x-somaliland",
    "Antarctica": "AQ",
    "United States of America": "US",
    "Dem. Rep. Congo": "CD",
    "Congo": "CG",
    "Dominican Rep.": "DO",
    "Central African Rep.": "CF",
    "Eq. Guinea": "GQ",
    "S. Sudan": "SS",
    "Bosnia and Herz.": "BA",
    "Czechia": "CZ",
    "Solomon Is.": "SB",
    "Timor-Leste": "TL",
    "eSwatini": "SZ",
    "Côte d'Ivoire": "CI",
    "W. Sahara": "EH",
}


def fetch(urls: list[str], cache: Path, name: str) -> dict:
    target = cache / name
    if target.exists() and target.stat().st_size > 10_000:
        print(f"  nutze Cache {target}")
        return json.loads(target.read_text(encoding="utf-8"))
    last_err = None
    for url in urls:
        try:
            print(f"  lade {url}")
            req = urllib.request.Request(url, headers={"User-Agent": "WeltAtlas-DataBuilder/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read()
            target.write_bytes(raw)
            return json.loads(raw.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            print(f"    fehlgeschlagen: {exc}")
    raise SystemExit(f"Download fehlgeschlagen für {name}: {last_err}")


def fetch_zip_member(urls: list[str], cache: Path, name: str, member: str) -> str:
    """Lädt eine ZIP-Datei (mit Cache) und liefert den Text des enthaltenen Files."""
    target = cache / name
    if not (target.exists() and target.stat().st_size > 100_000):
        last_err = None
        for url in urls:
            try:
                print(f"  lade {url}")
                req = urllib.request.Request(url, headers={"User-Agent": "WeltAtlas-DataBuilder/1.1"})
                with urllib.request.urlopen(req, timeout=180) as resp:
                    raw = resp.read()
                target.write_bytes(raw)
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                print(f"    fehlgeschlagen: {exc}")
        else:
            raise SystemExit(f"Download fehlgeschlagen für {name}: {last_err}")
    else:
        print(f"  nutze Cache {target}")
    with zipfile.ZipFile(target) as zf:
        with zf.open(member) as fh:
            return fh.read().decode("utf-8")


def flag_emoji(cca2: str) -> str:
    if len(cca2) != 2 or not cca2.isalpha():
        return ""
    return "".join(chr(0x1F1E6 + ord(ch) - ord("A")) for ch in cca2.upper())


def round_coords(obj, ndigits: int = 2):
    if isinstance(obj, (int, float)):
        return round(float(obj), ndigits)
    if isinstance(obj, list):
        return [round_coords(x, ndigits) for x in obj]
    return obj


def flag_offset(tz: str) -> str:
    """'UTC+10:00' bleibt lesbar; nichts erfinden, wenn das Format anders ist."""
    return tz.replace("UTC", "UTC ") if tz.startswith("UTC") else tz


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", default="/tmp/weltatlas-data")
    args = parser.parse_args()
    cache = Path(args.cache_dir)
    cache.mkdir(parents=True, exist_ok=True)

    print("1) REST-Countries-Snapshot")
    rc = fetch(SOURCES["countries"], cache, "countriesV3.1.json")
    print("2) Natural Earth 110m")
    ne = fetch(SOURCES["geo"], cache, "ne_110m_admin_0_countries.geojson")
    if isinstance(ne.get("features"), list) is False:
        raise SystemExit("Natural-Earth-GeoJSON hat keine features")

    # Geometrie-BBoxen und Feature-IDs
    features = []
    bboxes: dict[str, list[float]] = {}
    known = {c["cca2"] for c in rc if c.get("cca2")}
    known3 = {c["cca3"]: c["cca2"] for c in rc if c.get("cca3") and c.get("cca2")}
    for feat in ne["features"]:
        props = feat.get("properties") or {}
        cid = None
        for key in ("ISO_A2_EH", "ISO_A2", "POSTAL"):
            val = props.get(key)
            if isinstance(val, str) and val in known:
                cid = val
                break
        if not cid:
            a3 = props.get("ADM0_A3") or props.get("ISO_A3")
            if isinstance(a3, str) and a3 in known3:
                cid = known3[a3]
        if not cid:
            name = props.get("NAME") or props.get("ADMIN") or ""
            cid = NE_FALLBACK.get(name)
        if not cid:
            cid = "x-" + str(props.get("ADM0_A3") or props.get("NAME") or "unknown").lower().replace(" ", "-")
            print(f"  WARN: kein ISO-Code für {props.get('NAME')!r} → {cid}")
        geom = feat.get("geometry") or {}
        geom["coordinates"] = round_coords(geom.get("coordinates"), 2)
        features.append({
            "type": "Feature",
            "id": cid,
            "properties": {
                "id": cid,
                "name_en": props.get("NAME_EN") or props.get("NAME") or cid,
                "name_de": props.get("NAME_DE") or props.get("NAME") or cid,
            },
            "geometry": geom,
        })
        if cid in known:
            pts: list[tuple[float, float]] = []

            def walk(coords):
                if not coords:
                    return
                if isinstance(coords[0], (int, float)):
                    pts.append((coords[0], coords[1]))
                    return
                for x in coords:
                    walk(x)

            walk(geom.get("coordinates") or [])
            if pts:
                lons = [p[0] for p in pts]
                lats = [p[1] for p in pts]
                min_lon, max_lon = min(lons), max(lons)
                min_lat, max_lat = min(lats), max(lats)
                bbox = [round(min_lon, 2), round(min_lat, 2), round(max_lon, 2), round(max_lat, 2)]
                if max_lon - min_lon <= 180:
                    bboxes[cid] = bbox

    countries = []
    for c in sorted(rc, key=lambda x: (x.get("name", {}).get("common") or "")):
        cca2 = c.get("cca2")
        if not cca2:
            continue
        tr = c.get("translations") or {}
        de = (tr.get("deu") or {})
        en = (tr.get("eng") or {})
        ru = (tr.get("rus") or {})
        name_en = (c.get("name") or {}).get("common") or cca2
        name_de = de.get("common") or name_en
        name_ru = ru.get("common") or name_en
        official_en = (c.get("name") or {}).get("official") or name_en
        official_de = de.get("official") or official_en
        official_ru = ru.get("official") or official_en
        region_en = c.get("region") or ""
        sub_en = c.get("subregion") or ""
        currencies = []
        for code, info in (c.get("currencies") or {}).items():
            currencies.append({
                "code": code,
                "name": {
                    "en": (info or {}).get("name") or code,
                    "de": CURRENCY_DE.get(code) or (info or {}).get("name") or code,
                },
                "symbol": (info or {}).get("symbol") or "",
            })
        languages = []
        for code, lname in (c.get("languages") or {}).items():
            languages.append({
                "code": code,
                "name": {"en": lname, "de": LANGUAGE_DE.get(lname, lname)},
            })
        idd = c.get("idd") or {}
        root = idd.get("root") or ""
        suffixes = idd.get("suffixes") or []
        if root and len(suffixes) == 1 and suffixes[0]:
            calling = root + suffixes[0]
        else:
            calling = root
        tz = [flag_offset(t) for t in (c.get("timezones") or [])]
        flags = c.get("flags") or {}
        maps = c.get("maps") or {}
        latlng = c.get("latlng") or []
        countries.append({
            "id": cca2,
            "cca3": c.get("cca3") or "",
            "ccn3": c.get("ccn3") or "",
            "name": {"en": name_en, "de": name_de, "ru": name_ru},
            "official": {"en": official_en, "de": official_de, "ru": official_ru},
            "capital": (c.get("capital") or [""])[0] if c.get("capital") else "",
            "region": {
                "en": region_en,
                "de": REGION_DE.get(region_en, region_en),
                "ru": REGION_RU.get(region_en, region_en),
            },
            "subregion": {
                "en": sub_en,
                "de": SUBREGION_DE.get(sub_en, sub_en),
                "ru": SUBREGION_RU.get(sub_en, sub_en),
            },
            "population": c.get("population"),
            "area": c.get("area"),
            "currencies": currencies,
            "languages": languages,
            "timezones": tz,
            "latlng": latlng if isinstance(latlng, list) and len(latlng) == 2 else None,
            "flagEmoji": flag_emoji(cca2),
            "flagSvg": flags.get("svg") or "",
            "carSide": (c.get("car") or {}).get("side") or "",
            "callingCode": calling,
            "unMember": bool(c.get("unMember")),
            "independent": bool(c.get("independent")),
            "landlocked": bool(c.get("landlocked")),
            "borders": c.get("borders") or [],
            "maps": {"google": maps.get("googleMaps") or "", "osm": maps.get("openStreetMaps") or ""},
            "bbox": bboxes.get(cca2),
            "translations": {
                "deu": de.get("common") or "",
                "eng": en.get("common") or name_en,
                "rus": ru.get("common") or name_ru,
            },
        })

    payload = {
        "asOf": "2026-12-27",
        "source": {
            "id": "restcountries",
            "name": "REST Countries (Snapshot)",
            "url": "https://restcountries.com/",
            "repo": "https://github.com/restcountries/restcountries",
        },
        "count": len(countries),
        "countries": countries,
    }
    COUNTRIES_OUT.parent.mkdir(parents=True, exist_ok=True)
    COUNTRIES_OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"  {len(countries)} Länder → {COUNTRIES_OUT} ({COUNTRIES_OUT.stat().st_size // 1024} KB)")

    geo = {"type": "FeatureCollection", "features": features}
    GEO_OUT.parent.mkdir(parents=True, exist_ok=True)
    GEO_OUT.write_text(json.dumps(geo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    GEO_BACKEND_OUT.write_text(json.dumps(geo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"  {len(features)} Karten-Features → {GEO_OUT} + {GEO_BACKEND_OUT} ({GEO_OUT.stat().st_size // 1024} KB)")
    matched = sum(1 for f in features if f["id"] in known)
    print(f"  Karten-Features mit ISO-Code: {matched}/{len(features)}; BBoxen: {len(bboxes)}")

    # ── GeoNames: Top-Städte je Land ────────────────────────────────────────
    print("3) GeoNames cities15000")
    text = fetch_zip_member([CITY_SOURCE], cache, "cities15000.zip", "cities15000.txt")
    cyr_re = re.compile(r"[А-Яа-яЁё]")
    by_country: dict[str, list[dict]] = {}
    seen_ids: set[str] = set()
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) < 18 or parts[6] != "P":
            continue
        cc = (parts[8] or "").upper()
        if cc not in known:
            continue
        try:
            pop = int(parts[14] or 0)
            lat = float(parts[4])
            lon = float(parts[5])
        except ValueError:
            continue
        if pop <= 0:
            continue
        alts = []
        for a in (parts[3] or "").split(","):
            a = a.strip()
            if 2 <= len(a) <= 40 and cyr_re.search(a) and a not in alts:
                alts.append(a)
                if len(alts) >= 12:
                    break
        gid = parts[0]
        if gid in seen_ids:
            continue
        seen_ids.add(gid)
        by_country.setdefault(cc, []).append({
            "name": parts[1],
            "ascii": parts[2],
            "lat": round(lat, 4),
            "lon": round(lon, 4),
            "pop": pop,
            "tz": parts[17] or "",
            "alt": alts,
        })
    cities_out: dict[str, list[dict]] = {}
    total_cities = 0
    for cc, items in sorted(by_country.items()):
        items.sort(key=lambda x: x["pop"], reverse=True)
        top = items[:CITIES_PER_COUNTRY]
        cities_out[cc] = top
        total_cities += len(top)
    cities_payload = {
        "asOf": "2026-12-27",
        "source": {
            "id": "geonames",
            "name": "GeoNames (cities15000)",
            "url": "https://www.geonames.org/",
            "license": "CC BY 4.0",
        },
        "count": total_cities,
        "cities": cities_out,
    }
    CITIES_OUT.parent.mkdir(parents=True, exist_ok=True)
    CITIES_OUT.write_text(json.dumps(cities_payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"  {total_cities} Städte in {len(cities_out)} Ländern → {CITIES_OUT} ({CITIES_OUT.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
