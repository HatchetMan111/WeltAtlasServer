/* WeltAtlas – Service-Worker-Vorlage. build_sw.mjs ersetzt die Platzhalter. */
const VERSION = '__VERSION__';
const PRECACHE = __PRECACHE__;
const SHELL_CACHE = `weltatlas-shell-${VERSION}`;
const API_CACHE = `weltatlas-api-${VERSION}`;

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(SHELL_CACHE)
      .then((cache) =>
        // Relative URLs in new Request() sind im Service Worker nicht erlaubt → absolut auflösen.
        cache.addAll(PRECACHE.map((url) => new Request(new URL(url, self.location.origin).href, { cache: 'reload' })))
      )
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== SHELL_CACHE && key !== API_CACHE).map((key) => caches.delete(key)))
      )
      .then(() => self.clients.claim())
  );
});

async function networkFirstApi(request) {
  try {
    const response = await fetch(request);
    if (response && response.ok) {
      const copy = response.clone();
      caches
        .open(API_CACHE)
        .then((cache) => cache.put(request, copy))
        .catch(() => {});
    }
    return response;
  } catch (err) {
    const api = await caches.open(API_CACHE);
    const cached = (await api.match(request)) || (await caches.match(request));
    if (cached) {
      const headers = new Headers(cached.headers);
      headers.set('X-WeltAtlas-Cache', 'hit');
      return new Response(cached.body, {
        status: cached.status,
        statusText: cached.statusText,
        headers,
      });
    }
    return new Response(JSON.stringify({ error: 'offline', message: 'Keine Verbindung zum Server.' }), {
      status: 503,
      headers: { 'Content-Type': 'application/json; charset=utf-8', 'X-WeltAtlas-Cache': 'miss' },
    });
  }
}

async function cachedShell() {
  const shell = await caches.open(SHELL_CACHE);
  const preferred = await shell.match('/index.html');
  if (preferred) return preferred;
  return caches.match('/index.html');
}

async function networkFirstNavigate(request) {
  try {
    const response = await fetch(request);
    if (response && response.ok) return response;
    throw new Error(`HTTP ${response.status}`);
  } catch (err) {
    const cached = await cachedShell();
    if (cached) return cached;
    return new Response(
      '<!doctype html><meta charset="utf-8"><title>WeltAtlas</title><p>Offline – die App-Shell ist noch nicht geladen.</p>',
      { status: 200, headers: { 'Content-Type': 'text/html; charset=utf-8' } }
    );
  }
}

async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) return cached;
  try {
    const response = await fetch(request);
    if (response && response.ok) {
      const copy = response.clone();
      caches
        .open(SHELL_CACHE)
        .then((cache) => cache.put(request, copy))
        .catch(() => {});
    }
    return response;
  } catch (err) {
    return new Response('', { status: 504, statusText: 'Offline' });
  }
}

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname === '/sw.js' || url.pathname === '/manifest.webmanifest') return;
  if (url.pathname.startsWith('/api/') || url.pathname === '/health') {
    event.respondWith(networkFirstApi(request));
    return;
  }
  if (request.mode === 'navigate') {
    event.respondWith(networkFirstNavigate(request));
    return;
  }
  event.respondWith(cacheFirst(request));
});
