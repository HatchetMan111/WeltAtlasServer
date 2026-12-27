import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App.jsx';
import './styles.css';

// beforeinstallprompt kann schon vor dem ersten React-Render feuern. Darum
// sofort beim Laden merken und InstallButton über ein Event informieren.
window.addEventListener('beforeinstallprompt', (event) => {
  event.preventDefault();
  window.__weltatlasInstallPrompt = event;
  window.dispatchEvent(new Event('weltatlas:install-available'));
});
window.addEventListener('appinstalled', () => {
  window.__weltatlasInstallPrompt = null;
  window.dispatchEvent(new Event('weltatlas:install-available'));
});

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>
);

// Service Worker nur im Produktions-Build und nur in sicheren Kontexten
// (HTTPS oder localhost). Im LAN-HTTP (http://<CT-IP>:<Port>) lehnt der
// Browser die Registrierung ab – die App läuft dann normal weiter.
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  const hadController = Boolean(navigator.serviceWorker.controller);

  function whenControlled() {
    if (navigator.serviceWorker.controller) return Promise.resolve();
    return new Promise((resolve) => {
      const onChange = () => {
        if (navigator.serviceWorker.controller) {
          navigator.serviceWorker.removeEventListener('controllerchange', onChange);
          resolve();
        }
      };
      navigator.serviceWorker.addEventListener('controllerchange', onChange);
      // Sicherheitsnetz, falls der Browser kein controllerchange feuert.
      setTimeout(resolve, 4000);
    });
  }

  window.addEventListener('load', () => {
    navigator.serviceWorker
      .register('/sw.js', { scope: '/', updateViaCache: 'none' })
      .then(() => navigator.serviceWorker.ready)
      .then(() => whenControlled())
      .then(() => {
        // Beim allerersten Besuch liefen die API-Aufrufe noch vor der
        // SW-Kontrolle. Einmal nachladen, damit der letzte Stand auch offline
        // sofort verfügbar ist (danach übernimmt der SW jede Anfrage).
        if (hadController) return;
        const seg = window.location.pathname.split('/').filter(Boolean);
        const lang = seg[0] === 'en' || seg[0] === 'de' || seg[0] === 'ru' ? seg[0] : 'de';
        const urls = new Set([
          // Länderliste + Quellen sind lokal (ohne Upstream) und klein – alle
          // Sprachen vorhalten, damit Suche/Katalog auch offline nach einem
          // Sprachwechsel funktionieren.
          '/api/countries?lang=de',
          '/api/countries?lang=en',
          '/api/countries?lang=ru',
          '/api/sources?lang=de',
          '/api/sources?lang=en',
          '/api/sources?lang=ru',
          `/api/world?lang=${lang}`,
        ]);
        if (seg[1] === 'country' && seg[2]) {
          urls.add(`/api/country/${encodeURIComponent(seg[2].toUpperCase())}?lang=${lang}`);
        }
        for (const url of urls) {
          fetch(url, { headers: { Accept: 'application/json' } }).catch(() => {});
        }
      })
      .catch((err) => {
        console.info('Service Worker nicht registriert (kein Secure Context?):', err?.message || err);
      });
  });
}
