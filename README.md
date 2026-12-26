# WeltAtlas – Live-Weltatlas für Proxmox

Ein selbst gehosteter Weltatlas im Stil einer Strategiekarte: Jedes Land öffnet einen Steckbrief mit **Wirtschaft (World Bank)**, **Wetter (Open-Meteo)**, **Erdbeben (USGS)**, **Nachrichten (Google News RSS)** und **Wikipedia** – live, mit Quellenangabe und Datenstand. Dunkles Design, Deutsch/Englisch, PWA mit Offline-Letztstand.

Vorbild und Idee: [WorldHub](https://worldhub.earth/en/country/au). WeltAtlas ist ein **eigenständiger, schlankerer Nachbau** (Fokus-Kern) für den privaten Betrieb im eigenen Netz – kein Konto, keine Cookies, kein Tracking, keine externen Kartenkacheln oder Schriften zur Laufzeit.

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

Optionen (hinter dem schließenden Anführungszeichen): `--id 109`, `--cores 2`, `--memory 2048`, `--rootfs 8`, `--storage local`, `--ip 10.120.1.60/24 --gateway 10.120.1.1`, `--port 8794`, `--tz Europe/Berlin`, `--password …`, `--force` (Neuinstallation), `--update`, `--status`, `--uninstall [--yes]`, `--debug`, `--non-interactive`.

Nach der Installation:

- **Startseite / Weltkarte:** `http://<CT-IP>:8794/de/` (englisch: `/en/`)
- **Länderseite:** `http://<CT-IP>:8794/de/country/AU` (beliebiges ISO2-Kürzel, z. B. `DE`, `US`, `BR`)
- **Quellen & Lizenzen:** `http://<CT-IP>:8794/de/sources`
- **Über:** `http://<CT-IP>:8794/de/about`
- **Health:** `http://<CT-IP>:8794/health`

## Funktionen

- **Weltkarte** (gebündeltes Natural Earth 1:110 Mio., dunkler Strategiekarten-Look, SVG ohne externe Kacheln): Länder anklicken, Hover-Tooltip, ausgewähltes Land orange hervorgehoben, Hauptstadt-Marker auf der Länderseite. 250 Länder im Such- und A-Z-Katalog. Die 75 kleinen Insel- und Mikrostaaten ohne 110-m-Fläche (z. B. Malta, Singapur, Andorra) sind als anklickbare Punkte an ihrer Landesmitte dargestellt.
- **Länderseite** mit sechs Modulen:
  - **Steckbrief** – Name, Hauptstadt, Region, Bevölkerung (live aus der Weltbank, sonst Snapshot), Fläche, Währung, Sprachen, Zeitzonen, Telefonvorwahl, Linksverkehr, UN-Mitglied, Kartenlinks (REST-Countries-Snapshot).
  - **Wirtschaft** – BIP, BIP-Wachstum, BIP pro Kopf, Inflation, Arbeitslosigkeit, Bevölkerung (World Bank, 16 Jahre), SVG-Chart der BIP-Entwicklung, Wechselkurse (Frankfurter/EZB).
  - **Wetter** – aktuell + 4-Tage-Vorhersage für die Hauptstadt (Open-Meteo inkl. Geocoding).
  - **Über das Land** – Wikipedia-Kurzartikel (deutsch, Fallback englisch) mit Link.
  - **Erdbeben** – USGS M ≥ 4,5 der letzten 7 Tage im oder nahe dem Land (Punkt-in-Polygon + Grenzabstand).
  - **Nachrichten** – Google News RSS, sprachgenau (DE/EN), Überschrift + Quelle + Zeit + Link (max. 20).
- **Startseite** mit Live-Schlagzeilen, Erdbeben 24 h, allen Ländern nach Region.
- **Zwei Sprachen** (Deutsch/Englisch) inkl. lokalisierter Ländernamen, Regionen, Währungen, Sprachen und Wetterbeschreibungen.
- **PWA**: Manifest, Icons 192/512/maskable + Apple-Touch-Icon, Service Worker (App-Shell precache, API network-first mit Cache-Fallback), „App installieren“-Button wenn der Browser den Prompt anbietet.
- **Offline (teilweise)**: Startseite und zuletzt besuchte Länder bleiben über den Service Worker als **letzter Stand** lesbar; nicht geladene Länder zeigen eine klare Meldung statt einer weißen Seite. Länderliste und Quellen-Seite werden in beiden Sprachen vorgehalten, damit Suche/Katalog auch offline nach einem Sprachwechsel funktionieren.
- **Server-Cache** (SQLite, `WELTATLAS_DATA_DIR`): Weltbank 24 h, Wikipedia 7 Tage, Wetter 30 min, Erdbeben 10 min, Nachrichten 15 min, Wechselkurse 6 h. Fällt eine Quelle aus, wird der letzte bekannte Stand als „stale“ ausgeliefert; ohne Cache bleibt nur das Modul „error“ und der Rest der Seite funktioniert weiter. Nach einem Fehlschlag wird dieselbe Quelle 20 s lang nicht erneut angefragt (Fail-Fast-Backoff) – auch bei Stale-Antworten wird die tote API nicht bei jedem Aufruf erneut belastet.
- **Kein Login, keine Cookies, kein Tracking**; die Sprache liegt nur im `localStorage`. Der Browser spricht ausschließlich mit dem eigenen Server.

**Bewusste Grenzen:** Die Originalseite hat zusätzlich Beziehungs-, Konflikt-, Handels-, Flug-, Cyber- und Marktmodule sowie Städte- und Paar-Seiten. Diese sind hier **nicht** enthalten. Nachrichten kommen über Google News RSS statt GDELT (GDELT DOC drosselt stark mit HTTP 429). Es werden nur Überschriften und Links angezeigt. Keine Verbindung zu WorldHub.

## Ressourcen

| Lastprofil | vCPU | RAM | Disk |
|---|---|---|---|
| leicht (1–3 Nutzer, Build einmalig) | 1 | 1024 MB | 6 GB |
| **Standard (empfohlen)** | **2** | **2048 MB** | **8 GB** |
| viel Traffic / häufige Updates | 2–4 | 4096 MB | 12 GB |

- Der Build (npm + Vite) braucht kurzzeitig RAM; 2 GB sind bequem, 1 GB nur mit Swap.
- Daten (SQLite-Cache) liegen in `/var/lib/weltatlas` und überstehen `--update`.
- Der Container braucht **ausgehendes Internet** (GitHub, npm, PyPI im Install; danach World Bank, Google News, USGS, Open-Meteo, Wikipedia, Frankfurter).
- Getestet auf Proxmox VE 9.1.1, Debian-13-Template, unprivileged, `onboot: 1`.

## Update / Status / Entfernen

```bash
# Update (Code neu bauen, Daten/Cache bleiben erhalten)
CTID=109 bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)" -- --update

# Status
CTID=109 bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)" -- --status

# Entfernen inkl. Container
CTID=109 bash -c "$(wget --no-cache --no-cookies -qLO - https://raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh)" -- --uninstall --yes
```

Ein erneuter Installationslauf auf einem vorhandenen Container ist idempotent und aktualisiert statt neu anzulegen (`--force` erzwingt Löschen + Neuanlegen). `--uninstall` verlangt im non-interactive Modus `--yes`.

## Offline-Verhalten und HTTPS

- `http://<CT-IP>:8794` ist **kein Secure Context**: Manifest und Icons funktionieren, iOS „Zum Home-Bildschirm“ legt einen Web-Clip an – **Service Worker, Offline-Cache und der Chrome-Install-Prompt nicht**.
- Vollständige PWA-Installierbarkeit und Offline gibt es über **HTTPS** (Reverse-Proxy mit gültigem Zertifikat/interne CA) oder **localhost**. Test über SSH-Tunnel:
  ```bash
  ssh -N -L 8794:127.0.0.1:8794 root@10.120.1.11
  # dann http://localhost:8794 im Browser öffnen → Service Worker + Offline
  ```
- Offline getestet: Startseite und zuletzt besuchte Länder laden aus dem Cache (Banner „Offline – angezeigt wird der zuletzt geladene Stand.“), nicht geladene Länder zeigen „Die Daten konnten nicht geladen werden“ statt einer weißen Seite. Kein Outbox/Sync nötig – die App schreibt keine Nutzerdaten.
- Hinweis: Der Service Worker umgeht den Browser-HTTP-Cache nicht für Nicht-API-Dateien; `sw.js`, `manifest.webmanifest` und `index.html` werden mit `no-cache` ausgeliefert, gehashte Assets mit `immutable`.

## Datenquellen & Lizenzen

| Quelle | Wofür | Lizenz |
|---|---|---|
| REST Countries (Snapshot aus dem offiziellen Repo) | Länder-Steckbrief | Code MPL-2.0 / Daten ODbL-1.0 (mledoze/countries) |
| Natural Earth (1:110 Mio.) | Weltkarte & Erdbeben-Polygone | Public Domain |
| World Bank Open Data | Wirtschaftsindikatoren, Bevölkerung | CC BY 4.0 |
| Wikipedia REST API | Länderbeschreibung | CC BY-SA 4.0 |
| Open-Meteo + Geocoding | Wetter | CC BY 4.0 |
| USGS Earthquake Hazards | Erdbeben | Public Domain (US-Bundesbehörde) |
| Google News RSS | Schlagzeilen (nur Titel + Link) | Google-News-Nutzungsbedingungen (persönlicher Feed) |
| Frankfurter (EZB-Referenzkurse) | Wechselkurse | Code MIT / EZB-Kurse |

Die vollständige Liste mit Links steht in der App unter „Quellen“ sowie in `app/backend/sources.py`.

## Architektur

```
app/
├── backend/                 FastAPI + Uvicorn + httpx + SQLite-Cache
│   ├── main.py              API-Routen, Static-Serving, SPA-Fallback
│   ├── upstream.py          World Bank, Wikipedia, Open-Meteo, USGS, Google News, Frankfurter
│   ├── cache.py             SQLite-Cache mit TTL + Stale-Fallback
│   ├── countries.py         gebündelter Länder-Snapshot (250 Länder)
│   ├── sources.py           Quellen-Metadaten
│   └── data/                countries.json, world.geojson
└── frontend/                React 18 + Vite 6 + React Router (kein UI-Framework)
    ├── src/                 Seiten, Komponenten, i18n (DE/EN), Formatierung
    ├── public/              Manifest, Icons, world.geojson
    └── scripts/             build_sw.mjs + sw.template.js (Service Worker mit Precache)
deploy/weltatlas.service     systemd-Unit (User weltatlas, ProtectSystem=full, ReadWritePaths)
install/weltatlas.sh         Proxmox-One-Liner-Installer (LXC, Update, Status, Uninstall)
harness/run.sh               Mock-PVE-Harness (116 Cases)
harness/test_api.py          pytest (23 Tests, ohne Netz)
harness/ui_check.py          Playwright: Mobile/Desktop/PWA/Offline (127 Checks)
tools/build_data.py          baut countries.json + world.geojson neu
```

**API:** `GET /health`, `GET /api/meta`, `GET /api/countries?lang=de|en`, `GET /api/country/{ISO2}?lang=de|en`, `GET /api/world?lang=de|en`, `GET /api/sources?lang=de|en`. Alle Modul-Antworten enthalten `status` (`ok`/`stale`/`error`), `as_of`/`fetched_at`, `source` und Attributionsdaten.

**Basisdaten neu bauen** (falls sich Länderdaten/Karte ändern sollen):

```bash
python3 tools/build_data.py
```

## Tests & Verifikation

| Prüfung | Ergebnis |
|---|---|
| `bash -n` + `shellcheck -S warning` für `install/weltatlas.sh` | sauber |
| Mock-PVE-Harness (`bash harness/run.sh`) | **116/116 grün** (One-Liner-Formen inkl. `$0`, Storage-Reserve/Fallback/KiB, Template-Arch, VM-ID-Kollision, statische IP + Gateway, Idempotenz/Update/Force, Port-Übernahme bei Update/Status + `--port`-Override, Ist-Ressourcen in der Summary, Hostname-Suche nur Namensspalte, Status/Uninstall, Fehlerkette, Summary-URLs) |
| Backend-Tests (`.venv/bin/pytest -q harness/test_api.py`) | **23/23 grün** (Cache/Stale/Single-Flight/Fail-Fast-Backoff, RSS-Parser, Geo-Distanz, Quake-Filter, World-Bank-/Wetter-Transformation, API, Static/SPA, Frontend-Payload aller 250 Länder) |
| UI/PWA/Offline (`harness/ui_check.py`, lokal) | **127/127 grün** (Desktop 1024/1280/1440/1920, Tablet 768, Mobil 320/360/375/390/414/430; Inputs ≥ 16 px, Touch-Ziele ≥ 40 px, kein horizontaler Overflow; Suche/Sprachwechsel/Kartenklick/404; 75 Kartenpunkte + Kleinstaat-Klick; IDR-Kurs mit signifikanten Stellen; Länderwechsel zeigt Ladezustand statt Alt-Land; Manifest + Icons + Service Worker; Offline-Reload + gecachte Länderseite + klare Meldung für ungecachte Länder) |

**Live auf Proxmox VE 9.1.1 getestet (2026-12-26, ProxSmartHome 10.120.1.11):**

- **Frischer Install** über den veröffentlichten One-Liner (`raw.githubusercontent.com/HatchetMan111/WeltAtlasServer/main/install/weltatlas.sh`, HTTP 200) → **Exit 0**
- **CT 114 `weltatlas` @ `10.120.1.185:8794`**, Debian 13, `unprivileged: 1`, `onboot: 1`, `features: nesting=1,keyctl=1`, 2 vCPU / 2048 MB / 8 GB Disk auf `local` (Thin-Pool `local-lvm` hatte nicht genug Reserve → Storage-Fallback griff), 250 Länder
- `systemctl is-active weltatlas` = `active`; `GET /health` = `200` (`{"status":"ok","version":"1.0.1","build":"405cf73",…,"countries":250}`); `GET /de/` = `200`
- Live-API: `GET /api/country/AU?lang=de` = `200` in 0,86 s, alle Module `ok` (Wikipedia, World Bank, Open-Meteo, USGS, Google News, Frankfurter), `population_live` 27.611.026 (2025); `GET /api/world?lang=de` = `200` (34 Schlagzeilen, 7 Erdbeben); `GET /api/country/ID?lang=de` = `200` (IDR-Kurse z. B. `5.0736e-05` → UI zeigt `0,00005074 EUR`)
- **Reboot-Test** (`pct reboot 114`): Service wieder `active`, IP unverändert `10.120.1.185`, `/health` = `200`, `/de/` = `200`, `onboot: 1`, `unprivileged: 1`
- **Update-Test v1.0.1** (derselbe veröffentlichte One-Liner mit `--update`, CTID=114; Raw-Script HTTP 200, SHA-256 lokal == Remote `0894c9c9…`): **Exit 0**, Build `405cf73`, Version `1.0.1`, **Cache erhalten** (ältester Eintrag 19:15 Uhr, Update 20:36 Uhr, `/health` danach 46 Einträge), Service + HTTP grün; Summary zeigt Ist-Werte aus `pct config` (`2 vCPU, 2048 MB RAM, 8G Disk (local)`); `--status` = Exit 0 (Service `active`, HTTP `200`)
- **UI-Check LAN-HTTP** (`harness/ui_check.py --base http://10.120.1.185:8794`): **119/119 grün** – Desktop 1024/1280/1440/1920, Tablet 768, Mobil 320/360/375/390/414/430 px: kein horizontaler Overflow, Inputs ≥ 16 px, Touch-Ziele ≥ 40 px, Suche/Sprachwechsel/Kartenklick/404, 75 Kartenpunkte + Kleinstaat-Klick (Singapur), IDR-Kurs `0,00005074 EUR`, Länderwechsel ohne kurzzeitiges Alt-Land, Manifest + Icons + Meta-Tags, keine Konsolenfehler/4xx
- **UI/PWA/Offline über SSH-Tunnel** (`http://localhost:18794` → Secure Context): **127/127 grün** – Service Worker aktiv, Deep-Link `/de/country/AU` offline aus dem Cache (inkl. Wirtschaftsdaten), Startseite offline mit gecachten Schlagzeilen, nicht gecachtes Land zeigt klare Meldung statt weißer Seite, API-Cache nur GET ohne Auth; keine JS-Fehler außer dem erwarteten 503 für das ungecachte Land
- **Vorschaubilder** (echte Live-UI, 2026-12-26): `docs/preview.png` (1440×900, Startseite mit Karte), `docs/preview-country.png` (1440×900, Australien), `docs/preview-mobile.png` (390×844); alle < 300 KB, im README oben eingebunden
- **PWA-Status:** Manifest, Icons (192/512/maskable, Apple-Touch 180) und Meta-Tags funktionieren auch über LAN-HTTP (iOS „Zum Home-Bildschirm“ als Web-Clip). **Service Worker, Offline-Cache und Chrome-Install-Prompt** laufen nur im Secure Context (HTTPS oder `localhost` per SSH-Tunnel) – im LAN-HTTP-Modus bleibt die App voll nutzbar, aber ohne Offline.
- **Offline-Status:** teilweise offline – Startseite und zuletzt besuchte Länder bleiben als letzter Stand lesbar (Offline-Banner + Stand-Zeit je Modul), ungecachte Länder brauchen den Server. Kein Sync/Outbox, da keine Nutzerdaten geschrieben werden.
- **Root-Passwort** wurde bei der Installation generiert und einmal in der Summary ausgegeben (Log auf dem Host: `/root/weltatlas-install-*.log`) – bitte ändern (`pct exec 114 -- chpasswd`).

## Stolpersteine / Betrieb

- **Kein API-Key nötig** – alle Quellen sind offen. Google News RSS drosselt Bursts (HTTP 429): der Server serialisiert News-Anfragen mit 1,5 s Abstand, versucht es bei 429 erneut und liefert sonst den letzten Cache-Stand (`stale`).
- **Outbound-Internet** im CT erforderlich; ohne Internet bleiben gebündelte Karte/Länderdaten und der Cache nutzbar (sofern vorhanden).
- **Google-News-Links** sind Redirect-Links von news.google.com auf die Herausgeber. Rechte an den Artikeln liegen bei den Herausgebern.
- **`local-lvm` voll?** Der Installer wählt automatisch einen Storage mit Reserve (Thin-Pools nur, wenn ≥ 25 % bzw. 5 GB frei bleiben), sonst `dir`/`lvm`, sonst Abbruch vor `pct create`.
- **Sandbox der Unit**: `ProtectSystem=full`, `ReadWritePaths=/var/lib/weltatlas`; der Dienst schreibt nur den SQLite-Cache – falls du Schreibpfade änderst, `ReadWritePaths` mit anpassen.
- **Sicherheitshinweis:** Vorher Backup/Snapshot der bestehenden CTs/VMs bzw. PVE-Konfiguration machen. Der Dienst läuft als Systemuser `weltatlas`, das Root-Passwort wird bei der Installation einmal angezeigt – danach ändern.
- **Port bei `--update`/`--status`:** Wurde mit abweichendem `--port` installiert, lesen beide den Port aus der systemd-Unit im Container und übernehmen ihn; ein erneutes `--port` überschreibt weiterhin. Die Summary zeigt die tatsächlichen Werte aus `pct config` (Hostname, vCPU, RAM, Disk).
- **Kleine Wechselkurse:** Kurse unter 0,01 werden mit 4 signifikanten Stellen angezeigt (z. B. `0,00005074 EUR` für 1 IDR) statt auf `0,0001` gerundet.
- **Datenstand**: Live-Zahlen werden zwischengespeichert (siehe TTLs). Jedes Modul zeigt seinen eigenen Stand; die Quellen-Seite nennt Lizenzen.

## Lizenz

MIT (eigener Code) – Daten und Inhalte Dritter unter ihren jeweiligen Lizenzen, siehe `LICENSE` und die Quellen-Seite. WeltAtlas steht in keiner Verbindung zu WorldHub.
