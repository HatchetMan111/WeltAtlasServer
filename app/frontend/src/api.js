/* Kleiner API-Client + Hooks. Nutzt den Service-Worker-Cache automatisch. */

import { useCallback, useEffect, useRef, useState } from 'react';

export async function fetchJSON(path) {
  const res = await fetch(path, { headers: { Accept: 'application/json' }, cache: 'no-store' });
  const fromCache = res.headers.get('X-WeltAtlas-Cache') === 'hit';
  if (!res.ok) {
    let body = null;
    try {
      body = await res.json();
    } catch {
      /* keine JSON-Fehlermeldung */
    }
    const err = new Error(body?.error || `HTTP ${res.status}`);
    err.status = res.status;
    err.body = body;
    throw err;
  }
  const data = await res.json();
  return { data, fromCache };
}

export function useApi(path) {
  const [state, setState] = useState({ loading: true, data: null, error: null, fromCache: false });
  const [nonce, setNonce] = useState(0);
  const lastPath = useRef(path);

  useEffect(() => {
    if (!path) return undefined;
    let cancelled = false;
    // Beim Wechsel des Pfads (anderes Land, andere Sprache) alte Daten sofort
    // verwerfen, damit nicht kurz das vorherige Land zu sehen ist. Beim
    // manuellen Neuladen (reload) bleiben die Daten bis zur Antwort stehen.
    const samePath = lastPath.current === path;
    lastPath.current = path;
    setState((prev) =>
      samePath
        ? { ...prev, loading: true, error: null }
        : { loading: true, data: null, error: null, fromCache: false }
    );
    fetchJSON(path)
      .then(({ data, fromCache }) => {
        if (!cancelled) setState({ loading: false, data, error: null, fromCache });
      })
      .catch((error) => {
        if (!cancelled) setState({ loading: false, data: null, error, fromCache: false });
      });
    return () => {
      cancelled = true;
    };
  }, [path, nonce]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  return { ...state, reload };
}

export function useOnline() {
  const [online, setOnline] = useState(typeof navigator === 'undefined' ? true : navigator.onLine);
  useEffect(() => {
    const goOnline = () => setOnline(true);
    const goOffline = () => setOnline(false);
    window.addEventListener('online', goOnline);
    window.addEventListener('offline', goOffline);
    return () => {
      window.removeEventListener('online', goOnline);
      window.removeEventListener('offline', goOffline);
    };
  }, []);
  return online;
}
