import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useApp } from '../appContext.js';
import { useApi } from '../api.js';
import { t } from '../i18n.js';
import { fmtDateTime, fmtRelative } from '../format.js';
import { useFavorites, useRecent } from '../favorites.js';
import WorldMap from '../components/WorldMap.jsx';
import CountrySearch from '../components/CountrySearch.jsx';
import ModuleCard from '../components/ModuleCard.jsx';
import QuakeList from '../components/QuakeList.jsx';
import { ErrorBox, ListSkeleton } from '../components/Feedback.jsx';

function groupByRegion(countries, lang = 'de') {
  const map = new Map();
  for (const c of countries) {
    const key = c.region || '–';
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(c);
  }
  const locale = lang === 'en' ? 'en' : lang === 'ru' ? 'ru' : 'de';
  return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0], locale));
}

function FavChips({ items, lang }) {
  return (
    <ul className="fav-list">
      {items.map((c) => (
        <li key={c.id}>
          <Link className="fav-chip" to={`/${lang}/country/${c.id}`}>
            <span className="fav-flag" aria-hidden="true">
              {c.flag}
            </span>
            <span>{c.name}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function FavoritesBar({ lang, countries }) {
  const [favIds] = useFavorites();
  const recentIds = useRecent();
  const [offline, setOffline] = useState({ busy: false, msg: '', done: 0, total: 0 });

  const byId = useMemo(() => new Map(countries.map((c) => [c.id, c])), [countries]);
  const favs = favIds.map((id) => byId.get(id)).filter(Boolean);
  const recents = recentIds
    .map((id) => byId.get(id))
    .filter(Boolean)
    .filter((c) => !favIds.includes(c.id));

  if (!favs.length && !recents.length) return null;

  async function saveOffline() {
    if (!('serviceWorker' in navigator) || !navigator.serviceWorker.controller) {
      setOffline({ busy: false, msg: t(lang, 'fav_offline_secure'), done: 0, total: 0 });
      return;
    }
    setOffline({ busy: true, msg: '', done: 0, total: favs.length });
    let ok = 0;
    for (let i = 0; i < favs.length; i += 1) {
      try {
        const res = await fetch(`/api/country/${favs[i].id}?lang=${lang}`, {
          headers: { Accept: 'application/json' },
        });
        if (res.ok) ok += 1;
      } catch {
        /* weiter mit dem nächsten Land */
      }
      setOffline({ busy: i + 1 < favs.length, msg: '', done: i + 1, total: favs.length });
    }
    setOffline({ busy: false, msg: t(lang, 'fav_offline_done', { n: ok }), done: 0, total: 0 });
  }

  return (
    <section className="wrap fav-section" aria-labelledby="fav-title">
      <div className="fav-head">
        <h2 id="fav-title" className="fav-title">
          {t(lang, 'fav_title')}
        </h2>
        {favs.length > 0 && (
          <button type="button" className="btn-ghost fav-offline-btn" onClick={saveOffline} disabled={offline.busy}>
            {offline.busy
              ? t(lang, 'fav_offline_progress', { done: offline.done, total: offline.total })
              : t(lang, 'fav_offline')}
          </button>
        )}
      </div>
      {favs.length > 0 && <FavChips items={favs} lang={lang} />}
      {recents.length > 0 && (
        <div className="fav-recent">
          <span className="fav-recent-label">{t(lang, 'fav_recent')}</span>
          <FavChips items={recents} lang={lang} />
        </div>
      )}
      {offline.msg && (
        <p className="fav-msg" role="status">
          {offline.msg}
        </p>
      )}
    </section>
  );
}

export default function HomePage() {
  const { lang, countries, countryIds } = useApp();
  const navigate = useNavigate();
  const { data, loading, error, fromCache, reload } = useApi(`/api/world?lang=${lang}`);

  const [mapMode, setMapMode] = useState('standard');
  const [layer, setLayer] = useState(null);
  const [showNight, setShowNight] = useState(false);

  const meta = useApi(`/api/map?lang=${lang}`);
  const indicator = useApi(mapMode === 'standard' ? null : `/api/map/${mapMode}?lang=${lang}`);
  const quakeData = useApi(layer ? `/api/layers/quakes?window=${layer}&lang=${lang}` : null);

  useEffect(() => {
    document.title = `WeltAtlas – ${t(lang, 'tagline')}`;
  }, [lang]);

  const news = data?.news;
  const quakes = data?.quakes;
  const regions = useMemo(() => groupByRegion(countries, lang), [countries, lang]);
  const mapMeta = meta.data?.indicators || [];

  const modeMeta = mapMeta.find((i) => i.key === mapMode);
  const choropleth =
    mapMode === 'standard'
      ? null
      : {
          label: modeMeta?.short || indicator.data?.short || mapMode,
          unit: indicator.data?.unit || modeMeta?.unit || '',
          values: indicator.data?.values || null,
          year: indicator.data?.max_year || null,
          error: Boolean(indicator.error || indicator.data?.status === 'error'),
        };
  const quakeLayer = layer && quakeData.data ? { items: quakeData.data.items || [] } : null;

  const goCountry = (id) => navigate(`/${lang}/country/${id}`);

  return (
    <div className="home">
      <section className="hero">
        <div className="hero-copy">
          <p className="eyebrow">{t(lang, 'home_eyebrow')}</p>
          <h1 className="hero-title">{t(lang, 'home_title')}</h1>
          <p className="hero-lead">{t(lang, 'home_lead')}</p>
          <CountrySearch size="lg" />
          <p className="hero-hint">{t(lang, 'home_map_hint')}</p>
        </div>
        <div className="hero-map-wrap">
          <div className="map-controls">
            <label className="map-mode">
              <span>{t(lang, 'map_mode_label')}</span>
              <select
                value={mapMode}
                onChange={(event) => setMapMode(event.target.value)}
                aria-label={t(lang, 'map_mode_aria')}
              >
                <option value="standard">{t(lang, 'map_mode_standard')}</option>
                {mapMeta.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.short}
                  </option>
                ))}
              </select>
            </label>
            <div className="map-layers" role="group" aria-label={t(lang, 'map_layer_label')}>
              <button
                type="button"
                className={layer === 'day' ? 'is-active' : ''}
                aria-pressed={layer === 'day'}
                onClick={() => setLayer(layer === 'day' ? null : 'day')}
              >
                {t(lang, 'map_layer_quakes_day')}
              </button>
              <button
                type="button"
                className={layer === 'week' ? 'is-active' : ''}
                aria-pressed={layer === 'week'}
                onClick={() => setLayer(layer === 'week' ? null : 'week')}
              >
                {t(lang, 'map_layer_quakes_week')}
              </button>
              <button
                type="button"
                className={showNight ? 'is-active' : ''}
                aria-pressed={showNight}
                onClick={() => setShowNight((v) => !v)}
              >
                {t(lang, 'map_layer_night')}
              </button>
            </div>
            {layer && (
              <p className="map-layer-hint" role="status">
                {quakeData.error ? t(lang, 'map_quakes_error') : t(lang, 'map_layer_quake_hint')}
              </p>
            )}
          </div>
          <WorldMap
            lang={lang}
            onSelect={goCountry}
            clickable={countryIds}
            countries={countries}
            choropleth={choropleth}
            quakeLayer={quakeLayer}
            showNight={showNight}
            ariaLabel={t(lang, 'home_map_hint')}
          />
          <div className="hero-stats" aria-hidden="true">
            <div className="stat">
              <span className="stat-num">{countries.length || 250}</span>
              <span className="stat-label">{t(lang, 'home_stat_countries')}</span>
            </div>
            <div className="stat">
              <span className="stat-num">9</span>
              <span className="stat-label">{t(lang, 'home_stat_sources')}</span>
            </div>
            <div className="stat">
              <span className="stat-num stat-live">
                <span className="live-dot" />
                {t(lang, 'home_stat_live')}
              </span>
            </div>
          </div>
        </div>
      </section>

      <FavoritesBar lang={lang} countries={countries} />

      <section className="wrap live-grid" aria-label={t(lang, 'home_news_title')}>
        <ModuleCard
          className="card-news"
          title={t(lang, 'home_news_title')}
          note={
            news?.status && news.status !== 'error'
              ? t(lang, 'home_news_note', { n: news.count ?? 0 })
              : t(lang, 'home_news_note', { n: 0 })
          }
          status={news?.status}
          errorText={t(lang, 'module_error')}
          staleText={t(lang, 'module_stale')}
        >
          {loading && <ListSkeleton rows={6} />}
          {!loading && error && <ErrorBox text={t(lang, 'error_generic')} retryLabel={t(lang, 'retry')} onRetry={reload} />}
          {news && news.status !== 'error' && (
            <>
              {news.items?.length ? (
                <ul className="news-list">
                  {news.items.slice(0, 10).map((item) => (
                    <li key={item.url || item.title} className="news-item">
                      <a className="news-link" href={item.url} target="_blank" rel="noopener noreferrer">
                        <span className="news-meta">
                          <span className="news-source">{item.source}</span>
                          <span className="news-time">{fmtRelative(lang, item.published || item.ts)}</span>
                        </span>
                        <span className="news-title">{item.title}</span>
                      </a>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="empty">{t(lang, 'home_news_empty')}</p>
              )}
              <div className="card-foot">
                <span>{t(lang, 'home_as_of', { time: fmtDateTime(lang, news.fetched_at) })}</span>
                <a href="https://news.google.com/" target="_blank" rel="noopener noreferrer">
                  {t(lang, 'home_news_all')} ↗
                </a>
              </div>
            </>
          )}
        </ModuleCard>

        <ModuleCard
          className="card-quakes"
          title={t(lang, 'home_quakes_title')}
          note={t(lang, 'home_quakes_note')}
          status={quakes?.status}
          errorText={t(lang, 'module_error')}
          staleText={t(lang, 'module_stale')}
        >
          {loading && <ListSkeleton rows={4} />}
          {!loading && error && <ErrorBox text={t(lang, 'error_generic')} retryLabel={t(lang, 'retry')} onRetry={reload} />}
          {quakes && quakes.status !== 'error' && (
            <>
              {quakes.items?.length ? (
                <>
                  <p className="module-lead">{t(lang, 'home_quakes_count', { n: quakes.count })}</p>
                  <QuakeList lang={lang} items={quakes.items} />
                </>
              ) : (
                <p className="empty">{t(lang, 'home_quakes_empty')}</p>
              )}
              <div className="card-foot">
                <span>{t(lang, 'home_as_of', { time: fmtDateTime(lang, quakes.fetched_at) })}</span>
                <a href="https://earthquake.usgs.gov/" target="_blank" rel="noopener noreferrer">
                  USGS ↗
                </a>
              </div>
            </>
          )}
        </ModuleCard>
      </section>

      {fromCache && (
        <div className="wrap">
          <p className="cache-note" role="status">
            {t(lang, 'stale_from_cache')}
          </p>
        </div>
      )}

      <section className="wrap countries-section" aria-labelledby="countries-title">
        <div className="section-head">
          <p className="eyebrow">A–Z</p>
          <h2 id="countries-title">{t(lang, 'home_countries_title')}</h2>
          <p className="section-lead">{t(lang, 'home_countries_lead')}</p>
        </div>
        {regions.length ? (
          <div className="region-grid">
            {regions.map(([region, list]) => (
              <div className="region-card" key={region}>
                <h3 className="region-title">
                  {region} <span className="region-count">{list.length}</span>
                </h3>
                <ul className="country-list">
                  {list.map((c) => (
                    <li key={c.id}>
                      <Link to={`/${lang}/country/${c.id}`} className="country-link">
                        <span className="country-flag" aria-hidden="true">
                          {c.flag}
                        </span>
                        <span>{c.name}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        ) : (
          <div className="skeleton-grid" aria-hidden="true">
            <div className="skeleton skeleton-block" />
            <div className="skeleton skeleton-block" />
            <div className="skeleton skeleton-block" />
          </div>
        )}
      </section>
    </div>
  );
}
