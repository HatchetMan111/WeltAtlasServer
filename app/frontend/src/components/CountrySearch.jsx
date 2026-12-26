import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { t } from '../i18n.js';
import { useApp } from '../appContext.js';
import { normalizeText } from '../format.js';

export default function CountrySearch({ size = 'md', autoFocus = false }) {
  const { lang, countries } = useApp();
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const boxRef = useRef(null);
  const inputRef = useRef(null);
  const rawId = useId();
  const listId = `search-list-${rawId.replace(/[^a-zA-Z0-9]/g, '')}`;

  const results = useMemo(() => {
    const q = normalizeText(query);
    if (!q) return [];
    const scored = [];
    for (const c of countries) {
      const names = [normalizeText(c.name), normalizeText(c.name_en), normalizeText(c.id)];
      let score = -1;
      for (const n of names) {
        if (!n) continue;
        if (n === q) score = Math.max(score, 100);
        else if (n.startsWith(q)) score = Math.max(score, 80);
        else if (n.includes(q)) score = Math.max(score, 50);
      }
      if (normalizeText(c.capital).includes(q)) score = Math.max(score, 20);
      if (score > 0) scored.push({ c, score });
    }
    scored.sort((a, b) => b.score - a.score || a.c.name.localeCompare(b.c.name, lang));
    return scored.slice(0, 8).map((s) => s.c);
  }, [query, countries, lang]);

  useEffect(() => {
    setActive(-1);
  }, [query]);

  useEffect(() => {
    function onDocDown(event) {
      if (!boxRef.current?.contains(event.target)) setOpen(false);
    }
    document.addEventListener('mousedown', onDocDown);
    document.addEventListener('touchstart', onDocDown);
    return () => {
      document.removeEventListener('mousedown', onDocDown);
      document.removeEventListener('touchstart', onDocDown);
    };
  }, []);

  function select(country) {
    if (!country) return;
    setQuery('');
    setOpen(false);
    setActive(-1);
    inputRef.current?.blur();
    navigate(`/${lang}/country/${country.id}`);
  }

  function onKeyDown(event) {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      if (results.length) {
        setOpen(true);
        setActive((i) => (i + 1) % results.length);
      }
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      if (results.length) {
        setOpen(true);
        setActive((i) => (i <= 0 ? results.length - 1 : i - 1));
      }
    } else if (event.key === 'Enter') {
      event.preventDefault();
      if (results.length) select(results[active >= 0 ? active : 0]);
    } else if (event.key === 'Escape') {
      setOpen(false);
      setActive(-1);
      inputRef.current?.blur();
    }
  }

  return (
    <div className={`search search-${size}`} ref={boxRef} role="search">
      <svg className="search-icon" width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.8" />
        <line x1="16" y1="16" x2="21" y2="21" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
      <input
        ref={inputRef}
        className="search-input"
        type="search"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setOpen(true);
        }}
        onFocus={() => {
          if (query) setOpen(true);
        }}
        onKeyDown={onKeyDown}
        placeholder={t(lang, 'search_placeholder')}
        aria-label={t(lang, 'search_aria')}
        role="combobox"
        aria-expanded={open && Boolean(query)}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={active >= 0 ? `${listId}-opt-${active}` : undefined}
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        enterKeyHint="search"
        autoFocus={autoFocus}
      />
      {open && query && (
        <ul className="search-results" id={listId} role="listbox" aria-label={t(lang, 'search_aria')}>
          {results.length === 0 && (
            <li className="search-empty" role="presentation">
              {t(lang, 'search_no_results')}
            </li>
          )}
          {results.map((c, i) => (
            <li
              key={c.id}
              id={`${listId}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              className={`search-result${i === active ? ' is-active' : ''}`}
              onMouseDown={(event) => {
                event.preventDefault();
                select(c);
              }}
              onMouseEnter={() => setActive(i)}
            >
              <span className="search-flag" aria-hidden="true">
                {c.flag}
              </span>
              <span className="search-name">{c.name}</span>
              <span className="search-meta">
                {c.id}
                {c.capital ? ` · ${c.capital}` : ''}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
