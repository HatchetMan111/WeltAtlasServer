import { useEffect, useMemo } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useApp } from '../appContext.js';
import { useApi } from '../api.js';
import { t } from '../i18n.js';
import { fmtDateTime, fmtRelative } from '../format.js';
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
  const locale = lang === 'en' ? 'en' : 'de';
  return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0], locale));
}

export default function HomePage() {
  const { lang, countries, countryIds } = useApp();
  const navigate = useNavigate();
  const { data, loading, error, fromCache, reload } = useApi(`/api/world?lang=${lang}`);

  useEffect(() => {
    document.title = `WeltAtlas – ${t(lang, 'tagline')}`;
  }, [lang]);

  const news = data?.news;
  const quakes = data?.quakes;
  const regions = useMemo(() => groupByRegion(countries, lang), [countries, lang]);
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
          <WorldMap
            lang={lang}
            onSelect={goCountry}
            clickable={countryIds}
            countries={countries}
            ariaLabel={t(lang, 'home_map_hint')}
          />
          <div className="hero-stats" aria-hidden="true">
            <div className="stat">
              <span className="stat-num">{countries.length || 250}</span>
              <span className="stat-label">{t(lang, 'home_stat_countries')}</span>
            </div>
            <div className="stat">
              <span className="stat-num">8</span>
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
