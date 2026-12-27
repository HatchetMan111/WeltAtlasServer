/* Favoriten & zuletzt besuchte Länder – nur localStorage, keine Cookies, kein Server. */

import { useCallback, useEffect, useState } from 'react';

const FAV_KEY = 'weltatlas:favorites';
const RECENT_KEY = 'weltatlas:recent';
const EVENT = 'weltatlas:favorites-changed';
const MAX_RECENT = 8;

function readList(key) {
  try {
    const raw = localStorage.getItem(key);
    const parsed = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((x) => typeof x === 'string' && /^[A-Z]{2}$/.test(x));
  } catch {
    return [];
  }
}

function writeList(key, list) {
  try {
    localStorage.setItem(key, JSON.stringify(list));
  } catch {
    /* Speicher voll oder blockiert – Funktion bleibt optional */
  }
  window.dispatchEvent(new Event(EVENT));
}

export function readFavorites() {
  return readList(FAV_KEY);
}

export function readRecent() {
  return readList(RECENT_KEY);
}

export function toggleFavorite(id) {
  const code = String(id || '').toUpperCase();
  if (!/^[A-Z]{2}$/.test(code)) return;
  const cur = readList(FAV_KEY);
  const next = cur.includes(code) ? cur.filter((x) => x !== code) : [...cur, code];
  writeList(FAV_KEY, next);
}

export function pushRecent(id) {
  const code = String(id || '').toUpperCase();
  if (!/^[A-Z]{2}$/.test(code)) return;
  const cur = readList(RECENT_KEY).filter((x) => x !== code);
  writeList(RECENT_KEY, [code, ...cur].slice(0, MAX_RECENT));
}

function useStoredList(key) {
  const [ids, setIds] = useState(() => readList(key));
  useEffect(() => {
    const sync = () => setIds(readList(key));
    window.addEventListener(EVENT, sync);
    window.addEventListener('storage', sync);
    return () => {
      window.removeEventListener(EVENT, sync);
      window.removeEventListener('storage', sync);
    };
  }, [key]);
  return ids;
}

export function useFavorites() {
  const ids = useStoredList(FAV_KEY);
  const toggle = useCallback((id) => toggleFavorite(id), []);
  return [ids, toggle];
}

export function useRecent() {
  return useStoredList(RECENT_KEY);
}
