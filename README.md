# WeltAtlas – Live-Weltatlas für Proxmox

Ein selbst gehosteter Weltatlas im Stil einer Strategiekarte: **Weltkarte mit Daten-Modi und Layern**, jedes Land mit **Steckbrief, Wirtschaft (World Bank), Wetter inkl. Luftqualität (Open-Meteo), Erdbeben (USGS), Städten (GeoNames), Nachrichten (Google News RSS)** und **Wikipedia** – live, mit Quellenangabe und Datenstand. Dazu Ländervergleich, Favoriten, Städte-Suche, RSS-Feeds, Export, PWA mit Offline-Letztstand – auf **Deutsch, Englisch und Russisch**.

Vorbild und Idee: [WorldHub](https://worldhub.earth/en/country/au). WeltAtlas ist ein **eigenständiger Nachbau** für den privaten Betrieb im eigenen Netz – kein Konto, keine Cookies, kein Tracking, keine externen Kartenkacheln oder Schriften zur Laufzeit.

![Vorschaubild der WeltAtlas-Web-UI](docs/preview.png)

| Länderseite (Live) | Mobil (390 px) |
|---|---|
| ![Länderseite Australien](docs/preview-country.png) | ![Mobile Startseite](docs/preview-mobile.png) |

> **Hinweis zum Namen:** „WeltBlick" gibt es lokal bereits als Bildschirmschoner-Projekt – daher heißt dieser Atlas **WeltAtlas** (CT `weltatlas`, Port `8794`).

## Ein-Klick-Installation (Proxmox VE)

Auf dem Proxmox-Host als `root` ausführen:

```bash
bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)"
```

Das Script fragt nach Container-ID, CPU, RAM, Disk, unprivileged, optional statischer IP und Root-Passwort (oder alles per Umgebungsvariablen / `--non-interactive`). Es lädt das Debian-13-Template (Arch-Filter, Fallback Debian 12), legt einen unprivilegierten LXC mit `onboot: 1` an, installiert Pakete + Node.js 22, klont das Repo, baut die React-UI, richtet die Python-venv ein, installiert den systemd-Service, prüft `/health` und `/de/` und zeigt am Ende URL, Ressourcen und Update-/Status-/Entfernen-Kommandos.

**Nicht-interaktiv** (z. B. für Automation):

```bash
CTID=109 CPU=2 RAM=2048 DISK=8 \
bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)" -- --non-interactive
```

Optionen (hinter dem schließenden Anführungszeichen): `--id 109`, `--cores 2`, `--memory 2048`, `--rootfs 8`, `--storage local`, `--ip 10.120.1.60/24 --gateway 10.120.1.1`, `--port 8794`, **`--https`** (Caddy mit interner CA), **`--domain atlas.example.org`** (Caddy mit ACME/Let's Encrypt), **`--no-https`**, `--tz Europe/Berlin`, `--password …`, `--force` (Neuinstallation), `--update`, `--status`, `--uninstall [--yes]`, `--debug`, `--non-interactive`.

Nach der Installation:

- **Startseite / Weltkarte:** `http://<CT-IP>:8794/de/` (englisch `/en/`, russisch `/ru/`)
- **Länderseite:** `http://<CT-IP>:8794/de/country/AU` (beliebiges ISO2-Kürzel, z. B. `DE`, `US`, `BR`)
- **Vergleich:** `http://<CT-IP>:8794/de/compare/DE-FR`
- **Städte:** `http://<CT-IP>:8794/de/cities`
- **RSS-Feed eines Landes:** `http://<CT-IP>:8794/feed/AU.xml?lang=de` (Welt: `/feed/world.xml`)
- **Quellen & Lizenzen:** `http://<CT-IP>:8794/de/sources` · **Über:** `/de/about` · **Health:** `/health`

## Funktionen

- **Weltkarte** (gebündeltes Natural Earth 1:110 Mio., dunkler Strategiekarten-Look, SVG ohne externe Kacheln):
  - Länder anklicken, Hover-Tooltip, ausgewähltes Land orange hervorgehoben, Hauptstadt-Marker auf der Länderseite; 250 Länder im Such- und A-Z-Katalog.
  - **Choropleth-Modi:** Karte nach 7 Kennzahlen einfärben (BIP pro Kopf, BIP-Wachstum, Inflation, Arbeitslosigkeit, Lebenserwartung, Internetnutzer, Bevölkerung) – Weltbank-Batch für alle Länder inkl. Legende, Min/Max und Wert-Tooltip; auch die 75 Kartenpunkte der Kleinstaaten werden eingefärbt.
  - **Erdbeben-Layer:** USGS-Beben ab M 4,5 der letzten 24 Stunden oder 7 Tage als Punkte (Kreisgröße = Magnitude, Klick öffnet USGS).
  - **Tag/Nacht-Layer:** aktueller Terminator mit Sonnenposition (minütlich aktualisiert).
  - Die 75 kleinen Insel- und Mikrostaaten ohne 110-m-Fläche (z. B. Malta, Singapur, Andorra) sind als anklickbare Punkte an ihrer Landesmitte dargestellt.
- **Länderseite** mit Steckbrief, fünf Live-Modulen, Städten, Quellen und Aktionen:
  - **Steckbrief** – Name, Hauptstadt, Region, Bevölkerung (live aus der Weltbank, sonst Snapshot), Fläche, Währung, Sprachen, Zeitzonen, Telefonvorwahl, Linksverkehr, UN-Mitglied, Kartenlinks (REST-Countries-Snapshot).
  - **Wirtschaft** – 12 Indikatoren (BIP, BIP-Wachstum, BIP pro Kopf, Inflation, Arbeitslosigkeit, Bevölkerung, Lebenserwartung, CO₂ pro Kopf, Internetnutzer, F&E, Leistungsbilanz, Exporte; World Bank, 16 Jahre), 6 primäre im Grid + 6 aufklappbar, **Chart-Auswahl** für jede Kennzahl mit Verlauf, Wechselkurse (Frankfurter/EZB).
  - **Wetter** – aktuell, **7-Tage-Vorhersage** mit Regenwahrscheinlichkeit, **24-h-Stundenverlauf**, **Luftqualität** (europäischer AQI, PM2,5, UV-Index) für die Hauptstadt (Open-Meteo inkl. Geocoding und Air-Quality-API).
  - **Städte** – Top 10 Städte je Land (GeoNames `cities15000`) mit Einwohnerzahl und **Stadt-Wetter** auf Knopfdruck.
  - **Über das Land** – Wikipedia-Kurzartikel (deutsch, Fallback englisch; russisch mit Fallback).
  - **Erdbeben** – USGS M ≥ 4,5 der letzten 7 Tage im oder nahe dem Land (Punkt-in-Polygon + Grenzabstand).
  - **Nachrichten** – Google News RSS, sprachgenau (DE/EN/RU), Überschrift + Quelle + Zeit + Link (max. 20).
  - **Aktionen:** Favorit merken, Teilen (natives Teilen → Clipboard → Fallback), Ländervergleich starten, **JSON-/CSV-Export**, **RSS-Feed**.
- **Startseite:** Karten-Modi/Layer, Favoriten & zuletzt besuchte Länder (localStorage) inkl. **„Favoriten offline speichern“**, Live-Schlagzeilen, Erdbeben 24 h, alle Länder nach Region.
- **Vergleichsseite** (`/de/compare/DE-FR`): zwei Länder nebeneinander – Steckbrief, alle Wirtschaftsindikatoren, Wetter, AQI, Erdbeben, größte Stadt; Länder per Auswahl tauschbar; lädt nur die benötigten Module (`?modules=economy,weather,quakes`).
- **Städte-Seite** (`/de/cities`): Suche über 1.801 Städte in 243 Ländern (auch kyrillische Suchbegriffe wie „Москва“ finden „Moscow“), Top-Liste der größten Städte, Wetter inline.
- **Drei Sprachen** (Deutsch/Englisch/Russisch) inkl. lokalisierter Ländernamen, Regionen, Währungen (Intl.DisplayNames), Sprachen, Wetterbeschreibungen, Quellen, UI.
- **PWA:** Manifest, Icons 192/512/maskable + Apple-Touch-Icon, Service Worker (App-Shell precache, API network-first mit Cache-Fallback), „App installieren“-Button wenn der Browser den Prompt anbietet.
- **Offline (teilweise):** Startseite und zuletzt besuchte Länder bleiben über den Service Worker als **letzter Stand** lesbar; Favoriten lassen sich gesammelt offline speichern; nicht geladene Länder zeigen eine klare Meldung statt einer weißen Seite. Länderliste und Quellen-Seite werden in allen drei Sprachen vorgehalten.
- **Server-Cache** (SQLite, `WELTATLAS_DATA_DIR`): Weltbank 24 h, Wikipedia 7 Tage, Wetter/Luftqualität 30 min, Erdbeben 10 min, Nachrichten 15 min, Wechselkurse 6 h, Karten-Indikatoren 24 h. Fällt eine Quelle aus, wird der letzte bekannte Stand als „stale“ ausgeliefert; ohne Cache bleibt nur das Modul „error“ und der Rest der Seite funktioniert weiter. Nach einem Fehlschlag wird dieselbe Quelle 20 s lang nicht erneut angefragt (Fail-Fast-Backoff). Cache-Keys sind schema-versioniert (`wb2:`, `weather2:`), damit neue Felder nach einem Update sofort greifen.
- **Kein Login, keine Cookies, kein Tracking**; Sprache, Favoriten und zuletzt besucht liegen nur im `localStorage`. Der Browser spricht ausschließlich mit dem eigenen Server.

**Bewusste Grenzen:** Die Originalseite hat zusätzlich Beziehungs-, Konflikt-, Handels-, Flug-, Cyber- und Marktmodule. Diese sind hier **nicht** enthalten. Nachrichten kommen über Google News RSS statt GDELT (GDELT DOC drosselt stark mit HTTP 429); angezeigt werden nur Überschriften und Links. Städtenamen stehen in GeoNames-Schreibweise (lateinisch), die Suche findet aber auch kyrillische Alternativnamen. Keine Verbindung zu WorldHub.

## Ressourcen

| Lastprofil | vCPU | RAM | Disk |
|---|---|---|---|
| leicht (1–3 Nutzer, Build einmalig) | 1 | 1024 MB | 6 GB |
| **Standard (empfohlen)** | **2** | **2048 MB** | **8 GB** |
| viel Traffic / häufige Updates | 2–4 | 4096 MB | 12 GB |

- Der Build (npm + Vite) braucht kurzzeitig RAM; 2 GB sind bequem, 1 GB nur mit Swap.
- Daten (SQLite-Cache, mitwächst) liegen in `/var/lib/weltatlas` und überstehen `--update`.
- Optionales HTTPS (`--https`/`--domain`) installiert **Caddy** aus dem Debian-Repo (klein, ca. 15–30 MB RAM zusätzlich, Port 443; bei `--domain` zusätzlich 80).
- Der Container braucht **ausgehendes Internet** (GitHub, npm, PyPI im Install; danach World Bank, Google News, USGS, Open-Meteo, Wikipedia, Frankfurter).
- Getestet auf Proxmox VE 9.1.1, Debian-13-Template, unprivileged, `onboot: 1`.

## Update / Status / Entfernen

```bash
# Update (Code neu bauen, Daten/Cache und HTTPS-Konfiguration bleiben erhalten)
CTID=109 bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)" -- --update

# Update und dabei HTTPS über Caddy (interne CA) aktivieren
CTID=109 bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)" -- --update --https

# HTTPS wieder abschalten
CTID=109 bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)" -- --update --no-https

# Status
CTID=109 bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)" -- --status

# Entfernen inkl. Container
CTID=109 bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)" -- --uninstall --yes
```

Ein erneuter Installationslauf auf einem vorhandenen Container ist idempotent und aktualisiert statt neu anzulegen (`--force` erzwingt Löschen + Neuanlegen). `--update` und `--status` übernehmen den installierten Port **und** eine vorhandene HTTPS-Konfiguration automatisch; `--port`/`--https`/`--domain`/`--no-https` überschreiben sie. `--uninstall` verlangt im non-interactive Modus `--yes`.

## Offline-Verhalten und HTTPS

- `http://<CT-IP>:8794` ist **kein Secure Context**: Manifest und Icons funktionieren, iOS „Zum Home-Bildschirm“ legt einen Web-Clip an – **Service Worker, Offline-Cache und der Chrome-Install-Prompt nicht**.
- **HTTPS per Installer-Option:**
  - `--https`: installiert Caddy (Debian-Paket), konfiguriert `https://<CT-IP>` mit **interner CA** (`tls internal`) und Reverse-Proxy auf `127.0.0.1:8794`; Port 80 leitet auf 443 um. Das Root-Zertifikat liegt im Container unter `/etc/caddy/root-ca.crt`:
    ```bash
    pct exec 109 -- cat /etc/caddy/root-ca.crt > weltatlas-ca.crt
    # dann auf iPhone/Android/PC als Zertifizierungsstelle installieren und dem CA vertrauen
    ```
    Danach ist `https://<CT-IP>/` ein vollwertiger Secure Context (PWA-Installation, Offline, Favoriten offline, Install-Prompt). Ohne installierte CA zeigt der Browser eine Warnung; Chrome blockiert den Service Worker bei Zertifikatsfehlern.
  - `--domain atlas.example.org`: Caddy holt ein **ACME-Zertifikat (Let's Encrypt)** – Voraussetzung: DNS-Eintrag zeigt auf die CT-IP, Port 80 und 443 sind aus dem Internet erreichbar. Der Health-Check ist hier nur eine Warnung, falls das Zertifikat noch aussteht (Caddy holt es automatisch nach).
  - `--no-https`: entfernt `/etc/weltatlas/https.conf` und die generierte Caddyfile, stoppt Caddy; `http://<CT-IP>:8794` bleibt erreichbar.
  - Bei DHCP kann sich die CT-IP ändern → `--update` (ohne weitere Optionen) übernimmt den Port/HTTPS-Modus und schreibt die Caddyfile mit der aktuellen IP neu.
- **SSH-Tunnel** (ohne Zertifikat, Secure Context über localhost):
  ```bash
  ssh -N -L 8794:127.0.0.1:8794 root@10.120.1.11
  # dann http://localhost:8794 im Browser öffnen → Service Worker + Offline
  ```
- Offline getestet: Startseite und zuletzt besuchte Länder laden aus dem Cache (Banner „Offline – angezeigt wird der zuletzt geladene Stand.“), nicht geladene Länder zeigen „Die Daten konnten nicht geladen werden“ statt einer weißen Seite. Favoriten lassen sich auf der Startseite gesammelt offline speichern. Kein Outbox/Sync nötig – die App schreibt keine Nutzerdaten.
- Hinweis: `sw.js`, `manifest.webmanifest` und `index.html` werden mit `no-cache` ausgeliefert, gehashte Assets mit `immutable`.

## Datenquellen & Lizenzen

| Quelle | Wofür | Lizenz |
|---|---|---|
| REST Countries (Snapshot aus dem offiziellen Repo) | Länder-Steckbrief (250 Länder, DE/EN/RU) | Code MPL-2.0 / Daten ODbL-1.0 (mledoze/countries) |
| Natural Earth (1:110 Mio.) | Weltkarte & Erdbeben-Polygone | Public Domain |
| GeoNames (`cities15000`) | Städte: Top 10 je Land, Koordinaten, Einwohnerzahl | CC BY 4.0 |
| World Bank Open Data | 12 Wirtschaftsindikatoren, Bevölkerung, Karten-Modi | CC BY 4.0 |
| Wikipedia REST API | Länderbeschreibung (DE/EN/RU, Fallback EN) | CC BY-SA 4.0 |
| Open-Meteo + Geocoding + Air Quality | Wetter, 7 Tage, Stundenverlauf, AQI/UV/PM2,5 | CC BY 4.0 |
| USGS Earthquake Hazards | Erdbeben (Land + Karten-Layer) | Public Domain (US-Bundesbehörde) |
| Google News RSS | Schlagzeilen (nur Titel + Link), RSS-Feeds | Google-News-Nutzungsbedingungen (persönlicher Feed) |
| Frankfurter (EZB-Referenzkurse) | Wechselkurse | Code MIT / EZB-Kurse |

Die vollständige Liste mit Links steht in der App unter „Quellen“ sowie in `app/backend/sources.py`.

## Architektur

```
app/
├── backend/                 FastAPI + Uvicorn + httpx + SQLite-Cache
│   ├── main.py              API-Routen, Feeds, Static-Serving, SPA-Fallback
│   ├── upstream.py          World Bank (Land + Batch), Wikipedia, Open-Meteo (Wetter/Air), USGS, Google News, Frankfurter
│   ├── cities.py            Städte-Snapshot (Suche, Top-10 je Land)
│   ├── feeds.py             RSS-2.0-Generator (Land + Welt)
│   ├── cache.py             SQLite-Cache mit TTL + Stale-Fallback + Fail-Fast
│   ├── countries.py         gebündelter Länder-Snapshot (250 Länder, DE/EN/RU)
│   ├── sources.py           Quellen-Metadaten (9 Quellen, DE/EN/RU)
│   └── data/                countries.json, cities.json, world.geojson
└── frontend/                React 18 + Vite 6 + React Router (kein UI-Framework)
    ├── src/                 Seiten (Home, Country, Compare, Cities, Sources, About), Komponenten, i18n (DE/EN/RU), Favoriten, Export
    ├── public/              Manifest, Icons, world.geojson
    └── scripts/             build_sw.mjs + sw.template.js (Service Worker mit Precache)
deploy/weltatlas.service     systemd-Unit (User weltatlas, ProtectSystem=full, ReadWritePaths)
install/weltatlas.sh         Proxmox-One-Liner-Installer (LXC, Update, Status, Uninstall, HTTPS/Caddy)
harness/run.sh               Mock-PVE-Harness (144 Cases)
harness/test_api.py          pytest (32 Tests, ohne Netz)
harness/ui_check.py          Playwright: Mobile/Desktop/PWA/Offline/Features (220 Checks)
tools/build_data.py          baut countries.json + cities.json + world.geojson neu
```

**API:** `GET /health`, `GET /api/meta`, `GET /api/countries?lang=de|en|ru`, `GET /api/country/{ISO2}?lang=&modules=economy,weather,…`, `GET /api/world?lang=`, `GET /api/sources?lang=`, `GET /api/map?lang=` (Karten-Modi), `GET /api/map/{key}?lang=` (Choropleth-Werte aller Länder), `GET /api/layers/quakes?window=day|week&lang=`, `GET /api/cities?q=&lang=&limit=`, `GET /api/city-weather?lat=&lon=&name=&lang=`, `GET /feed/{ISO2}.xml?lang=` und `GET /feed/world.xml?lang=`. Alle Modul-Antworten enthalten `status` (`ok`/`stale`/`error`), `as_of`/`fetched_at`, `source` und Attributionsdaten.

**Basisdaten neu bauen** (Länder, Städte, Karte; lädt REST Countries, Natural Earth und GeoNames, cached in `/tmp/weltatlas-data`):

```bash
python3 tools/build_data.py --cache-dir /tmp/weltatlas-data
```

## Tests & Verifikation

| Prüfung | Ergebnis |
|---|---|
| `bash -n` + `shellcheck -S warning` für `install/weltatlas.sh` und `harness/run.sh` | sauber |
| Mock-PVE-Harness (`bash harness/run.sh`) | **144/144 grün** (One-Liner-Formen inkl. `$0`, Storage-Reserve/Fallback/KiB, Template-Arch, VM-ID-Kollision, statische IP + Gateway, Idempotenz/Update/Force, Port-Übernahme bei Update/Status + `--port`-Override, HTTPS: `--https`/`--domain`/`--no-https`, Übernahme bestehender HTTPS-Konfiguration, Domain-Validierung, Ist-Ressourcen in der Summary, Hostname-Suche nur Namensspalte, Status/Uninstall, Fehlerkette) |
| Backend-Tests (`.venv/bin/pytest -q harness/test_api.py`) | **32/32 grün** (Cache/Stale/Single-Flight/Fail-Fast-Backoff, RSS-Parser, Geo-Distanz, Quake-Filter, World-Bank-Land/Batch, Wetter 7 Tage/Stunden/AQI, Stadt-Wetter, Städtesuche inkl. kyrillisch, RU-Lokalisierung, Quake-Layer, RSS-Feeds, neue API-Endpunkte, Frontend-Payload aller 250 Länder, Static/SPA) |
| UI/PWA/Offline (`harness/ui_check.py`, lokal) | **220/220 grün** (Desktop 1024/1280/1440/1920, Tablet 768, Mobil 320/360/375/390/414/430; Inputs ≥ 16 px, Touch-Ziele ≥ 40 px, kein horizontaler Overflow; Choropleth + Legende + Wert-Tooltip; Erdbeben-Layer 24 h/7 Tage; Tag/Nacht-Terminator; 8 Länderseiten-Karten; 12 Indikatoren + Chart-Wechsel; 7-Tage/Stunden/AQI; 10 Städte + Stadt-Wetter; Export/RSS; Favorit + Teilen; Vergleichsseite; Städte-Suche kyrillisch; RU-Oberfläche; Favoriten offline; Service Worker + Offline-Tests) |

**Live auf Proxmox VE 9.1.1 getestet (27.12.2026, ProxSmartHome 10.120.1.11):**

- **CT 114 `weltatlas` @ `10.120.1.185:8794`** (plus HTTPS `https://10.120.1.185/`), Debian 13, `unprivileged: 1`, `onboot: 1`, `features: nesting=1,keyctl=1`, 2 vCPU / 2048 MB / 8 GB Disk auf `local`, 250 Länder, 1.801 Städte; erstmals installiert über den veröffentlichten One-Liner, seitdem per `--update` auf **v1.1.0** gebracht.
- `systemctl is-active weltatlas caddy` = `active`/`active`; `GET /health` = `200` (`{"status":"ok","version":"1.1.0","build":"290e8c4","languages":["de","en","ru"],…,"countries":250}`) über HTTP und HTTPS; `GET /de/` = `200`.
- **Update-Test v1.1.0** (veröffentlichter One-Liner mit `--update --https`): **Exit 0**, Build `290e8c4`, Version `1.1.0`; Caddy 2.6.2 aus dem Debian-Repo installiert, `Caddyfile` mit `tls internal`, `caddy validate` ok, `HTTPS antwortet (interne CA): https://10.120.1.185/health`, Root-CA `/etc/caddy/root-ca.crt` (627 Bytes) vorhanden.
- **HTTPS-Browser-Test** (Playwright, `ignore_https_errors`): `https://10.120.1.185/de/` lädt Startseite mit 250 Ländern, Choropleth „Lebenserwartung“ (Daten 2024, 54,6–86,5) und Legende; `https://10.120.1.185/ru/country/AU` zeigt „Австралия“ mit 8 Karten, keine JS-Fehler.
- **HTTPS-Zyklus live:** `--update --no-https` → Caddy `inactive`, `/etc/weltatlas/https.conf` und `/etc/caddy/Caddyfile` entfernt, HTTPS nicht erreichbar (`000`), HTTP `200`; `--update --https` → wieder `active`, HTTPS `200`. Ein normales `--update` ohne Optionen übernimmt die bestehende HTTPS-Konfiguration automatisch („Vorhandenes HTTPS übernommen: interne CA“) und erneuert die Caddyfile mit der aktuellen CT-IP.
- **Live-APIs:** `GET /api/map/gdp_per_capita?lang=de` = `200` (213 Länder, AU 65.368,76 $ / DE 61.283,11 $, 2025); `GET /api/layers/quakes?window=day` = `200` (10 Beben, Koordinaten); `GET /api/cities?q=Москва&lang=ru` = `200` (Moscow, Россия); `GET /api/city-weather?…Sydney` = `200` (22,6 °C, 7 Tage, 24 Stunden, AQI 42); `GET /api/country/AU?lang=ru&modules=economy,weather` = `200` (12 Indikatoren, 10 Städte, 7 Tage, 24 Stunden, Luftqualität ok); `GET /feed/AU.xml?lang=de` = `200` (`application/rss+xml`, 20 Items); `GET /api/country/AU?lang=de` = 12 Indikatoren (6 primär + 6 sekundär), 7 Tage, 24 Stunden, AQI, 10 Städte, 20 News.
- **Cache-Schema-Fund beim Update:** Alte Weltbank-Cache-Einträge (6 Indikatoren) wurden nach dem Update zunächst weiterverwendet → Cache-Keys auf `wb2:`/`weather2:` versioniert, danach sofort 12 Indikatoren live; Update erhielt die SQLite-Datei (Cache-Einträge vor/nach vorhanden).
- **Reboot-Test v1.1.0** (`pct reboot 114`): `weltatlas` und `caddy` wieder `active`, IP unverändert `10.120.1.185`, `/health` über HTTP und HTTPS `200`, `onboot: 1`, `unprivileged: 1`.
- **Status:** `--status` = Exit 0 inkl. `HTTPS : https://10.120.1.185/ (Caddy, interne CA)`.
- **UI-Check LAN-HTTP** (`harness/ui_check.py --base http://10.120.1.185:8794`): **210/210 grün** – alle neuen Features (Choropleth, Layer, Vergleich, Städte, RU, Mobil-Overflow) auch live.
- **UI/PWA/Offline über SSH-Tunnel** (`http://localhost:18794` → Secure Context): **220/220 grün** – Service Worker aktiv, Offline-Deep-Link `/de/country/AU`, Favoriten offline speichern, ungecachtes Land mit klarer Meldung, keine unerwarteten JS-Fehler.
- **Vorschaubilder** (echte Live-UI v1.1.0, 27.12.2026): `docs/preview.png` (1440×900, Startseite mit BIP/Kopf-Choropleth + Kartensteuerung), `docs/preview-country.png` (1440×900, Australien), `docs/preview-mobile.png` (390×844 @2x); alle < 300 KB.
- **PWA-Status:** Manifest, Icons (192/512/maskable, Apple-Touch 180) und Meta-Tags funktionieren auch über LAN-HTTP. **Service Worker, Offline-Cache und Install-Prompt** laufen im Secure Context – jetzt wahlweise per `--https` (Root-CA auf dem Gerät installieren) oder SSH-Tunnel.
- **Offline-Status:** teilweise offline – Startseite, zuletzt besuchte und als Favorit gespeicherte Länder bleiben als letzter Stand lesbar; ungecachte Länder brauchen den Server. Kein Sync/Outbox, da keine Nutzerdaten geschrieben werden.
- **Root-Passwort** wurde bei der Installation generiert und einmal in der Summary ausgegeben (Log auf dem Host: `/root/weltatlas-install-*.log`) – bitte ändern (`pct exec 114 -- chpasswd`).

## Stolpersteine / Betrieb

- **Kein API-Key nötig** – alle Quellen sind offen. Google News RSS drosselt Bursts (HTTP 429): der Server serialisiert News-Anfragen mit 1,5 s Abstand, versucht es bei 429 erneut und liefert sonst den letzten Cache-Stand (`stale`).
- **Outbound-Internet** im CT erforderlich; ohne Internet bleiben gebündelte Karte/Länder-/Städtedaten und der Cache nutzbar (sofern vorhanden).
- **Google-News-Links** sind Redirect-Links von news.google.com auf die Herausgeber. Rechte an den Artikeln liegen bei den Herausgebern.
- **`local-lvm` voll?** Der Installer wählt automatisch einen Storage mit Reserve (Thin-Pools nur, wenn ≥ 25 % bzw. 5 GB frei bleiben), sonst `dir`/`lvm`, sonst Abbruch vor `pct create`.
- **Sandbox der Unit**: `ProtectSystem=full`, `ReadWritePaths=/var/lib/weltatlas`; der Dienst schreibt nur den SQLite-Cache – falls du Schreibpfade änderst, `ReadWritePaths` mit anpassen.
- **Sicherheitshinweis:** Vorher Backup/Snapshot der bestehenden CTs/VMs bzw. PVE-Konfiguration machen. Der Dienst läuft als Systemuser `weltatlas`, das Root-Passwort wird bei der Installation einmal angezeigt – danach ändern.
- **Port & HTTPS bei `--update`/`--status`:** Wurde mit abweichendem `--port` oder mit `--https`/`--domain` installiert, übernehmen beide den Port aus der systemd-Unit und den HTTPS-Modus aus `/etc/weltatlas/https.conf`; `--port`, `--https`, `--domain` oder `--no-https` überschreiben. Die Summary zeigt die tatsächlichen Werte aus `pct config` (Hostname, vCPU, RAM, Disk).
- **HTTPS/Caddy:** `--https` nutzt eine interne CA – ohne installiertes Root-Zertifikat (`/etc/caddy/root-ca.crt`) warnt der Browser, und Chrome registriert keinen Service Worker. `--domain` braucht öffentliches DNS auf die CT-IP sowie Port 80/443; bei DHCP-IP ändert sich die IP (Caddyfile per `--update` neu schreiben). Port 80 wird von Caddy für den HTTP→HTTPS-Redirect belegt.
- **Kleine Wechselkurse:** Kurse unter 0,01 werden mit 4 signifikanten Stellen angezeigt (z. B. `0,00005074 EUR` für 1 IDR) statt auf `0,0001` gerundet.
- **Erster Länderseiten-Aufruf:** 12 Weltbank-Indikatoren parallel, dazu Wikipedia, Wetter + Luftqualität, USGS und Google News – beim allerersten Aufruf eines Landes ohne Cache dauert das einige Sekunden; danach kommt alles aus dem SQLite-Cache.
- **Datenstand**: Live-Zahlen werden zwischengespeichert (siehe TTLs). Jedes Modul zeigt seinen eigenen Stand; die Quellen-Seite nennt Lizenzen. Karten-Choropleth nutzt den jeweils neuesten verfügbaren Länderwert (Jahr steht in Legende/Tooltip).

## Lizenz

MIT (eigener Code) – Daten und Inhalte Dritter unter ihren jeweiligen Lizenzen, siehe `LICENSE` und die Quellen-Seite. WeltAtlas steht in keiner Verbindung zu WorldHub.
