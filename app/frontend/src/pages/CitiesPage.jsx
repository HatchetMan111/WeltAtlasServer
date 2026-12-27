import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useApp } from '../appContext.js';
import { useApi } from '../api.js';
import { t } from '../i18n.js';
import { fmtCompact } from '../format.js';
import CityWeather from '../components/CityWeather.jsx';
import { ErrorBox, ListSkeleton } from '../components/Feedback.jsx';

function CityResult({ item, lang }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="card city-result">
      <div className="city-result-head">
        <span className="city-result-flag" aria-hidden="true">
          {item.flag}
        </span>
        <div className="city-result-main">
          <h2 className="city-result-name">{item.city}</h2>
          <p className="city-result-country">
            <Link to={`/${lang}/country/${item.country}`} className="text-link">
              {item.country_name}
            </Link>
            {item.tz ? ` · ${item.tz.replace('_', ' ')}` : ''}
          </p>
        </div>
        <button
          type="button"
          className="city-weather-btn"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
        >
          {t(lang, 'cities_weather_btn')}
        </button>
      </div>
      <p className="city-result-pop">
        {fmtCompact(lang, item.pop)} {t(lang, 'cities_pop_label')}
      </p>
      {open && <CityWeather lat={item.lat} lon={item.lon} name={item.city} lang={lang} />}
    </li>
  );
}

export default function CitiesPage() {
  const { lang } = useApp();
  const [query, setQuery] = useState('');
  const [debounced, setDebounced] = useState('');

  useEffect(() => {
    const id = setTimeout(() => setDebounced(query.trim()), 250);
    return () => clearTimeout(id);
  }, [query]);

  const params = new URLSearchParams({ lang, limit: '24' });
  if (debounced) params.set('q', debounced);
  const { data, loading, error, reload } = useApi(`/api/cities?${params.toString()}`);

  useEffect(() => {
    document.title = `${t(lang, 'cities_page_title')} – WeltAtlas`;
  }, [lang]);

  const items = data?.items || [];

  return (
    <div className="wrap page">
      <header className="page-head">
        <p className="eyebrow">WeltAtlas</p>
        <h1 className="page-title">{t(lang, 'cities_page_title')}</h1>
        <p className="page-lead">{t(lang, 'cities_page_lead')}</p>
      </header>

      <div className="search search-lg city-search">
        <svg className="search-icon" width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          <circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.8" />
          <line x1="16" y1="16" x2="21" y2="21" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
        <input
          className="search-input"
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={t(lang, 'cities_search_placeholder')}
          aria-label={t(lang, 'cities_search_aria')}
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          enterKeyHint="search"
        />
      </div>

      <h2 className="cities-subtitle">{debounced ? `“${debounced}”` : t(lang, 'cities_top')}</h2>

      {loading && !data && <ListSkeleton rows={5} />}
      {error && !loading && <ErrorBox text={t(lang, 'error_generic')} retryLabel={t(lang, 'retry')} onRetry={reload} />}
      {data && !loading && items.length === 0 && <p className="empty">{t(lang, 'cities_empty')}</p>}
      {data && items.length > 0 && (
        <ul className="city-results">
          {items.map((item) => (
            <CityResult key={`${item.country}-${item.city}-${item.lat}-${item.lon}`} item={item} lang={lang} />
          ))}
        </ul>
      )}

      <p className="page-back">
        <Link to={`/${lang}/`} className="text-link">
          ← {t(lang, 'to_home')}
        </Link>
      </p>
    </div>
  );
}
