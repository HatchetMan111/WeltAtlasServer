#!/usr/bin/env python3
"""WeltAtlas – UI-/PWA-/Offline-Check mit Playwright (Chromium).

Prüft gegen eine laufende Instanz:
  * HTTP-Bausteine (Health, Manifest, Icons, Service Worker, Content-Types)
  * Desktop 1024/1280/1440/1920 + Tablet 768 + Mobil 320–430 px
  * kein horizontales Scrollen, Inputs ≥ 16 px, Touch-Ziele ≥ 40 px
  * Bedienung: Sprachwechsel, Suche, Kartenklick, 404
  * PWA: Manifest-Felder, Icons, Meta-Tags, Service Worker
  * Offline (nur Secure Context: localhost/HTTPS): Shell + letzter Stand

Aufruf:
  /usr/bin/python3 harness/ui_check.py --base http://127.0.0.1:8794
  /usr/bin/python3 harness/ui_check.py --base http://localhost:18794 --offline --shots /tmp/shots
Exit-Code 0 = alle Checks grün.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

RESULTS: list[dict] = []


def add(name: str, ok: bool, detail: object = "") -> None:
    RESULTS.append({"check": name, "ok": bool(ok), "detail": str(detail)[:500]})
    mark = "PASS" if ok else "FAIL"
    line = f"[{mark}] {name}"
    if detail and not ok:
        line += f" – {detail}"
    print(line, flush=True)


def http_get(url: str, timeout: float = 15) -> tuple[int, str, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "WeltAtlas-UICheck/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            return resp.status, resp.headers.get("Content-Type", ""), body
    except urllib.error.HTTPError as exc:  # type: ignore[attr-defined]
        return exc.code, exc.headers.get("Content-Type", ""), b""


OVERFLOW_JS = """() => {
  const vw = window.innerWidth;
  const bad = [];
  const allowed = (el) => el.closest('.worldmap, .main-nav, .search-results, .skip-link');
  const clipped = (el) => {
    let p = el.parentElement;
    while (p && p !== document.body) {
      const cs = getComputedStyle(p);
      if (['hidden','clip','auto','scroll'].includes(cs.overflowX)) {
        const pr = p.getBoundingClientRect();
        if (pr.right <= vw + 1 && pr.left >= -1) return true;
      }
      p = p.parentElement;
    }
    return false;
  };
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    if (r.right > vw + 1 || r.left < -1) {
      if (allowed(el) || clipped(el)) continue;
      bad.push({tag: el.tagName, cls: (el.className || '').toString().slice(0, 50), left: Math.round(r.left), right: Math.round(r.right)});
    }
  }
  return {scrollW: document.documentElement.scrollWidth, bodyW: document.body.scrollWidth, innerW: vw, bad: bad.slice(0, 8)};
}"""

BASE_CSS_JS = """() => {
  const html = getComputedStyle(document.documentElement);
  return {overflowX: html.overflowX, overscrollX: html.overscrollBehaviorX};
}"""

INPUTS_JS = """() => [...document.querySelectorAll('input, select, textarea')]
  .filter(el => { const cs = getComputedStyle(el); const r = el.getBoundingClientRect();
    return cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 0 && r.height > 0; })
  .map(el => ({cls: (el.className || '').toString().slice(0, 40), size: parseFloat(getComputedStyle(el).fontSize)}))"""

TOUCH_JS = """() => {
  const els = [...document.querySelectorAll('button, .nav-link, .back-link, .country-link, .source-chip, .btn-retry, .search-input')];
  const small = [];
  for (const el of els) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    if (r.height < 39.5) small.push({tag: el.tagName, cls: (el.className || '').toString().slice(0, 40), h: Math.round(r.height)});
  }
  return small.slice(0, 10);
}"""


def check_viewport(page, label: str, url: str, is_mobile: bool = False, touch: bool = False, dsf: int = 1,
                   wait_selector: str = "", extra_js: str = "") -> None:
    ctx = page.context.browser.new_context(
        viewport={"width": int(label), "height": 844 if is_mobile else (900 if int(label) >= 1200 else 1024)},
        is_mobile=is_mobile, has_touch=touch, device_scale_factor=dsf, locale="de-DE",
    )
    p = ctx.new_page()
    console_errors: list[str] = []
    p.on("console", lambda m: console_errors.append(m.text[:200]) if m.type == "error" else None)
    p.on("pageerror", lambda e: console_errors.append(f"pageerror: {str(e)[:200]}"))
    p.goto(url, wait_until="domcontentloaded", timeout=30000)
    if wait_selector:
        try:
            p.wait_for_selector(wait_selector, timeout=20000)
        except Exception:
            pass
    p.wait_for_timeout(1200)

    ov = p.evaluate(OVERFLOW_JS)
    ok = ov["scrollW"] <= ov["innerW"] + 1 and ov["bodyW"] <= ov["innerW"] + 1 and not ov["bad"]
    add(f"{label}px {'mobil' if is_mobile else 'desktop'} overflow ({url.split('://')[-1]})", ok, ov)

    if is_mobile:
        p.evaluate("window.scrollTo(200, 0)")
        sx = p.evaluate("window.scrollX")
        add(f"{label}px scrollX bleibt 0", sx == 0, sx)
        css = p.evaluate(BASE_CSS_JS)
        add(f"{label}px html overflow-x clip + overscroll none", css["overflowX"] == "clip" and css["overscrollX"] == "none", css)
        inputs = p.evaluate(INPUTS_JS)
        bad_inputs = [i for i in inputs if i["size"] < 16]
        add(f"{label}px Inputs ≥ 16px", not bad_inputs, bad_inputs)
        small = p.evaluate(TOUCH_JS)
        add(f"{label}px Touch-Ziele ≥ 40px", not small, small)

    if extra_js:
        extra = p.evaluate(extra_js)
        add(f"{label}px {url} extra", bool(extra), extra)
    add(f"{label}px {url.split('/')[-1] or 'root'} ohne Konsolenfehler", not console_errors, console_errors[:3])
    ctx.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8794")
    ap.add_argument("--offline", action="store_true", help="Offline-Test erzwingen (nur localhost/HTTPS)")
    ap.add_argument("--shots", default="", help="Verzeichnis für Screenshots")
    ap.add_argument("--json", default="", help="Ergebnis als JSON schreiben")
    ap.add_argument("--lang", default="de")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    secure = base.startswith("https://") or "localhost" in base or "127.0.0.1" in base
    shots = args.shots

    def shot(page, name: str) -> None:
        if shots:
            try:
                page.screenshot(path=f"{shots}/{name}.png", full_page=False)
            except Exception as exc:  # noqa: BLE001
                print(f"  (Screenshot {name} fehlgeschlagen: {exc})")

    # ── 1. HTTP-Bausteine ───────────────────────────────────────────────────
    status, ctype, body = http_get(f"{base}/health")
    health = {}
    try:
        health = json.loads(body)
    except Exception:
        pass
    add("GET /health = 200 + status ok", status == 200 and health.get("status") == "ok", f"{status} {health}")

    for path, needle in [("/", "text/html"), ("/de/", "text/html"), ("/en/", "text/html"),
                         ("/manifest.webmanifest", "manifest+json"), ("/sw.js", "javascript"),
                         ("/world.geojson", "geo+json"),
                         ("/icons/icon-192.png", "image/png"), ("/icons/icon-512.png", "image/png"),
                         ("/icons/icon-maskable-512.png", "image/png"),
                         ("/icons/apple-touch-icon-180.png", "image/png"), ("/icons/favicon.svg", "svg")]:
        st, ct, _ = http_get(f"{base}{path}")
        add(f"GET {path} = 200 ({needle})", st == 200 and needle in ct, f"{st} {ct}")

    st, ct, body = http_get(f"{base}/manifest.webmanifest")
    try:
        manifest = json.loads(body)
    except Exception:
        manifest = {}
    icons = manifest.get("icons") or []
    sizes = {(i.get("sizes"), i.get("purpose", "any")) for i in icons}
    add("Manifest-Felder vollständig",
        bool(manifest.get("name")) and bool(manifest.get("short_name")) and manifest.get("start_url") == "/de/"
        and manifest.get("display") == "standalone" and bool(manifest.get("theme_color"))
        and bool(manifest.get("background_color"))
        and ("192x192", "any") in sizes and ("512x512", "any") in sizes and ("512x512", "maskable") in sizes,
        manifest)

    # ── 2. Funktion + Desktop 1440 ─────────────────────────────────────────
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="de-DE")
        page = ctx.new_page()
        console_errors: list[str] = []
        bad_responses: list[str] = []
        page.on("console", lambda m: console_errors.append(m.text[:220]) if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {str(e)[:220]}"))
        page.on("response", lambda r: bad_responses.append(f"{r.status} {r.url}") if r.status >= 400 else None)

        page.goto(f"{base}/{args.lang}/", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector(".hero-title", timeout=15000)
        page.wait_for_selector(".country-link", timeout=15000)
        page.wait_for_timeout(1800)

        add("Startseite: H1 visible", "Die Welt als Karte." in page.inner_text("h1"), page.inner_text("h1"))
        n_countries = page.locator(".country-link").count()
        add("Startseite: 250 Länder im Katalog", n_countries == 250, n_countries)
        n_news = page.locator(".news-item").count()
        n_quakes = page.locator(".quake-item").count()
        add("Startseite: Live-Module (News + Beben)", n_news >= 3 and (n_quakes >= 1 or page.locator(".card-quakes .empty").count() == 1), f"news={n_news} quakes={n_quakes}")
        add("Startseite: Karte gerendert (SVG-Pfade)", page.locator(".wm-country").count() >= 170, page.locator(".wm-country").count())
        add("Startseite: keine Konsolenfehler", not console_errors, console_errors[:3])
        add("Startseite: keine 4xx/5xx-Antworten", not bad_responses, bad_responses[:5])
        shot(page, "home-1440")

        # PWA-Bausteine im DOM
        meta = page.evaluate("""() => ({
          viewport: document.querySelector('meta[name=viewport]')?.content || '',
          theme: document.querySelector('meta[name=theme-color]')?.content || '',
          apple: document.querySelector('meta[name=apple-mobile-web-app-capable]')?.content || '',
          appleTitle: document.querySelector('meta[name=apple-mobile-web-app-title]')?.content || '',
          appleIcon: document.querySelector('link[rel=apple-touch-icon]')?.getAttribute('href') || '',
          manifest: document.querySelector('link[rel=manifest]')?.getAttribute('href') || '',
        })""")
        add("Meta-Tags (viewport-fit, theme-color, Apple, Manifest)",
            "viewport-fit=cover" in meta["viewport"] and meta["theme"] == "#0a0c0c" and meta["apple"] == "yes"
            and bool(meta["appleTitle"]) and bool(meta["appleIcon"]) and meta["manifest"] == "/manifest.webmanifest", meta)

        icon_check = page.evaluate("""async () => {
          const checks = [['/icons/icon-192.png',192], ['/icons/icon-512.png',512], ['/icons/icon-maskable-512.png',512], ['/icons/apple-touch-icon-180.png',180], ['/icons/favicon-32.png',32]];
          const out = [];
          for (const [url, size] of checks) {
            const ok = await new Promise((resolve) => { const img = new Image(); img.onload = () => resolve(img.naturalWidth); img.onerror = () => resolve(0); img.src = url + '?t=' + Date.now(); });
            out.push({url, size, natural: ok, ok: ok === size});
          }
          return out;
        }""")
        add("Icons laden mit korrekter naturalWidth", all(i["ok"] for i in icon_check), [i for i in icon_check if not i["ok"]])

        # Tab-Fokus sichtbar
        page.keyboard.press("Tab")
        focus = page.evaluate("""() => { const e = document.activeElement; const cs = getComputedStyle(e); return {tag: e.tagName, cls: (e.className||'').toString().slice(0,40), outline: cs.outlineStyle, width: cs.outlineWidth}; }""")
        add("Tab-Fokus sichtbar (:focus-visible)", focus["outline"] not in ("none", "") and focus["width"] not in ("0px", ""), focus)

        # Suche → Enter → Länderseite
        page.fill(".search-lg .search-input", "austral")
        page.wait_for_timeout(300)
        n_res = page.locator(".search-result").count()
        add("Suche: Treffer für 'austral'", n_res >= 1 and "Australien" in page.inner_text(".search-results"), f"n={n_res}")
        page.keyboard.press("Enter")
        page.wait_for_selector(".country-title", timeout=20000)
        page.wait_for_timeout(1800)
        add("Suche: Enter öffnet Länderseite", "/country/au" in page.url.lower() and "Australien" in page.inner_text(".country-title"), page.url)
        add("Länderseite: Titel gesetzt", "Australien" in page.title(), page.title())
        cards = page.locator(".country-grid .card").count()
        add("Länderseite: 7 Modulkarten", cards >= 7, cards)
        ind = page.locator(".ind").count()
        add("Länderseite: Wirtschafts-Indikatoren", ind >= 4, ind)
        news_n = page.locator(".c-news .news-item").count()
        add("Länderseite: Nachrichten", news_n >= 5, news_n)
        add("Länderseite: Wetter", page.locator(".weather-temp").count() == 1, page.locator(".weather-temp").count())
        add("Länderseite: Wikipedia-Text", page.locator(".about-text").count() == 1 and len(page.inner_text(".about-text")) > 80, "")
        add("Länderseite: Erdbeben-Modul", page.locator(".c-quakes .quake-item").count() >= 1 or page.locator(".c-quakes .empty").count() == 1, "")
        add("Länderseite: Chart (Sparkline)", page.locator(".sparkline").count() == 1, page.locator(".sparkline").count())
        add("Länderseite: Quellen-Chips", page.locator(".c-sources .source-chip").count() >= 4, page.locator(".c-sources .source-chip").count())
        add("Länderseite: keine Konsolenfehler", not console_errors, console_errors[:3])
        shot(page, "country-1440")

        ov = page.evaluate(OVERFLOW_JS)
        add("1440px Länderseite overflow", ov["scrollW"] <= ov["innerW"] + 1 and not ov["bad"], ov)

        # Sprachwechsel
        page.click(".lang-toggle button:nth-child(2)")
        page.wait_for_timeout(1200)
        add("Sprachwechsel DE→EN behält Route", "/en/country/au" in page.url.lower(), page.url)
        page.go_back()
        page.wait_for_timeout(800)

        # Kartenklick auf der Startseite
        page.goto(f"{base}/{args.lang}/", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector(".wm-country", timeout=15000)
        page.wait_for_timeout(1000)
        page.locator(".wm-country").filter(has=page.locator("title", has_text="Brasilien")).first.dispatch_event("click")
        page.wait_for_timeout(1200)
        add("Kartenklick öffnet Land", "/country/br" in page.url.lower(), page.url)

        # Länder ohne Natural-Earth-Fläche (z. B. Singapur, Malta) → Kartenpunkte
        page.goto(f"{base}/{args.lang}/", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector(".wm-dot", timeout=15000)
        page.wait_for_timeout(800)
        n_dots = page.locator(".wm-dot").count()
        add("Karte: Punkte für Länder ohne Fläche (≥ 60)", n_dots >= 60, n_dots)
        page.locator(".wm-dot").filter(has=page.locator("title", has_text="Singapur")).first.dispatch_event("click")
        page.wait_for_timeout(1200)
        add("Kartenpunkt öffnet Kleinstaat", "/country/sg" in page.url.lower() and "Singapur" in page.inner_text(".country-title"), page.url)

        # Kleine Wechselkurse (IDR) müssen signifikante Stellen zeigen statt 0,0001
        page.goto(f"{base}/{args.lang}/country/ID", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector(".country-title", timeout=20000)
        try:
            page.wait_for_selector(".fx-rates .fx-rate", timeout=20000)
        except Exception:
            pass
        fx = page.evaluate("""() => {
          const el = document.querySelector('.fx-rates .fx-rate');
          if (!el) return {found: false};
          const txt = el.innerText.trim();
          const num = parseFloat(txt.replace(/\\./g, '').replace(',', '.'));
          const sig = txt.split(' ')[0].replace(/^0,0*/, '').replace(/[^0-9]/g, '');
          return {found: true, txt, num, sigDigits: sig.length};
        }""")
        add("IDR-Wechselkurs mit signifikanten Stellen (nicht 0,0001)", fx.get("found") and 0 < fx.get("num", 1) < 0.001 and fx.get("sigDigits", 0) >= 3, fx)

        # Länderwechsel: beim Laden darf nicht kurz das alte Land stehen bleiben
        lctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="de-DE", service_workers="block")
        lp = lctx.new_page()
        lp.goto(f"{base}/{args.lang}/country/AU", wait_until="domcontentloaded", timeout=30000)
        lp.wait_for_selector(".country-title", timeout=20000)
        lp.wait_for_timeout(600)
        held = []
        lp.route("**/api/country/BR*", lambda route: held.append(route))
        lp.fill(".subbar .search-input", "Brasilien")
        lp.wait_for_timeout(350)
        lp.keyboard.press("Enter")
        lp.wait_for_timeout(450)
        during = lp.evaluate("""() => ({
          title: document.querySelector('.country-title')?.innerText?.trim() || null,
          loading: !!document.querySelector('.page-loading'),
        })""")
        add("Länderwechsel: altes Land verschwindet sofort", during["title"] is None, during)
        add("Länderwechsel: Ladezustand statt altem Land", during["loading"], during)
        if held:
            held[0].continue_()
        lp.wait_for_selector(".country-title", timeout=20000)
        lp.wait_for_timeout(500)
        add("Länderwechsel: Ziel-Land erscheint", "Brasilien" in lp.inner_text(".country-title"), lp.inner_text(".country-title"))
        lctx.close()

        # 404
        page.goto(f"{base}/{args.lang}/country/XX", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector(".state-box-lg", timeout=15000)
        add("Unbekanntes Land zeigt Hinweis", "nicht gefunden" in page.inner_text("body").lower() or "not found" in page.inner_text("body").lower(), page.inner_text(".state-box-lg")[:80])

        # Quellen + Über
        for path, needle in [("sources", "World Bank"), ("about", "WeltAtlas")]:
            page.goto(f"{base}/{args.lang}/{path}", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(900)
            add(f"Seite /{path} rendert", needle in page.inner_text("body"), page.inner_text("h1"))
            ovp = page.evaluate(OVERFLOW_JS)
            add(f"1440px /{path} overflow", ovp["scrollW"] <= ovp["innerW"] + 1 and not ovp["bad"], ovp)
        shot(page, "about-1440")

        # ── 3. Weitere Breiten ─────────────────────────────────────────────
        for w in (1024, 1280, 1920):
            check_viewport(page, str(w), f"{base}/{args.lang}/", wait_selector=".hero-title")
        check_viewport(page, "768", f"{base}/{args.lang}/", wait_selector=".hero-title")
        check_viewport(page, "768", f"{base}/{args.lang}/country/AU", wait_selector=".country-title")
        for w in (320, 360, 375, 390, 414, 430):
            check_viewport(page, str(w), f"{base}/{args.lang}/", is_mobile=True, touch=True, dsf=3, wait_selector=".hero-title")
        for w in (320, 390, 430):
            check_viewport(page, str(w), f"{base}/{args.lang}/country/AU", is_mobile=True, touch=True, dsf=3, wait_selector=".country-title")
        for w in (1024, 1440, 1920):
            check_viewport(page, str(w), f"{base}/{args.lang}/country/AU", wait_selector=".country-title")

        # Mobile Screenshots
        if shots:
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=3, locale="de-DE")
            mp = mctx.new_page()
            mp.goto(f"{base}/{args.lang}/", wait_until="domcontentloaded", timeout=30000)
            mp.wait_for_selector(".hero-title", timeout=15000)
            mp.wait_for_timeout(1800)
            shot(mp, "home-390")
            mp.goto(f"{base}/{args.lang}/country/AU", wait_until="domcontentloaded", timeout=30000)
            mp.wait_for_selector(".country-title", timeout=20000)
            mp.wait_for_timeout(1600)
            shot(mp, "country-390")
            mctx.close()

        ctx.close()

        # ── 4. Service Worker + Offline ────────────────────────────────────
        if secure:
            octx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="de-DE")
            op = octx.new_page()
            sw_errs: list[str] = []
            op.on("console", lambda m: sw_errs.append(m.text[:200]) if m.type == "error" else None)
            op.goto(f"{base}/{args.lang}/", wait_until="domcontentloaded", timeout=30000)
            op.wait_for_selector(".hero-title", timeout=15000)
            op.wait_for_timeout(1200)
            try:
                sw_ready = op.evaluate("async () => { const reg = await Promise.race([navigator.serviceWorker.ready, new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), 15000))]); return !!reg.active; }")
            except Exception as exc:  # noqa: BLE001
                sw_ready = False
                sw_errs.append(str(exc))
            add("Service Worker aktiv (localhost/HTTPS)", bool(sw_ready), sw_errs[:2])
            # Länderseite einmal online laden → API-Cache füllen
            op.goto(f"{base}/{args.lang}/country/AU", wait_until="domcontentloaded", timeout=30000)
            op.wait_for_selector(".country-title", timeout=20000)
            op.wait_for_timeout(1500)
            cache_info = op.evaluate("""async () => {
              const names = await caches.keys();
              const out = {names, requests: []};
              for (const n of names) {
                const c = await caches.open(n);
                for (const req of await c.keys()) {
                  out.requests.push({cache: n, url: new URL(req.url).pathname + new URL(req.url).search, method: req.method, auth: req.headers.get('authorization') || ''});
                }
              }
              return out;
            }""")
            api_cached = [r for r in cache_info["requests"] if r["url"].startswith("/api/country/AU")]
            add("Cache enthält API-Antwort (nur GET, kein Auth)", bool(api_cached) and all(r["method"] == "GET" and not r["auth"] for r in api_cached), len(api_cached))

            if args.offline or True:
                octx.set_offline(True)
                try:
                    op.reload(wait_until="domcontentloaded", timeout=30000)
                    op.wait_for_selector(".country-title", timeout=15000)
                    op.wait_for_timeout(1400)
                    offline_title = op.inner_text(".country-title")
                    offline_banner = op.locator(".offline-banner, .cache-note").count()
                    add("Offline: Länderseite (Deep-Link) lädt aus Cache", "Australien" in offline_title, offline_title.replace("\n", " ")[:60])
                    add("Offline: Hinweis sichtbar", offline_banner >= 1, offline_banner)
                    add("Offline: Kerninhalt (Wirtschaft) sichtbar", op.locator(".ind").count() >= 4, op.locator(".ind").count())
                    shot(op, "offline-country-1440" if False else "offline-country-1280")

                    op.goto(f"{base}/{args.lang}/", wait_until="domcontentloaded", timeout=30000)
                    op.wait_for_selector(".hero-title", timeout=15000)
                    op.wait_for_timeout(1500)
                    add("Offline: Startseite (App-Shell) lädt", "Die Welt als Karte." in op.inner_text("h1"), op.inner_text("h1"))
                    add("Offline: Startseite zeigt Schlagzeilen aus Cache", op.locator(".news-item").count() >= 3, op.locator(".news-item").count())

                    op.goto(f"{base}/{args.lang}/country/JP", wait_until="domcontentloaded", timeout=30000)
                    op.wait_for_timeout(1500)
                    body_text = op.inner_text("body")
                    clear_msg = ("nicht geladen" in body_text.lower() or "offline" in body_text.lower()
                                 or op.locator(".state-box").count() >= 1 or op.locator(".card-flag-error").count() >= 1)
                    add("Offline: nicht gecachtes Land zeigt klare Meldung", clear_msg, body_text[-160:].replace("\n", " | "))
                    add("Offline: keine unerwarteten JS-Fehler", not [e for e in sw_errs if "Failed to fetch" not in e and "Load failed" not in e and "ERR_INTERNET_DISCONNECTED" not in e and "status of 503" not in e], sw_errs[:3])
                finally:
                    octx.set_offline(False)
            octx.close()
        else:
            add("Service Worker/Offline übersprungen (LAN-HTTP, kein Secure Context)", True, base)

        browser.close()

    failures = [r for r in RESULTS if not r["ok"]]
    print(f"\n=== {len(RESULTS) - len(failures)}/{len(RESULTS)} Checks grün ===")
    if failures:
        print("FEHLER:")
        for f in failures:
            print(" -", f["check"], "::", f["detail"][:300])
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"ok": not failures, "total": len(RESULTS), "failed": len(failures), "results": RESULTS}, fh, ensure_ascii=False, indent=2)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
