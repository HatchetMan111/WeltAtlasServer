import { useEffect } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useApp } from '../appContext.js';
import { useApi } from '../api.js';
import { t, WIKI_LANG_NAME } from '../i18n.js';
import {
  fmtArea,
  fmtCompact,
  fmtDateMedium,
  fmtDateShort,
  fmtDateTime,
  fmtNumber,
  fmtPct,
  fmtPlaceTime,
  fmtRate,
  fmtRelative,
  fmtTemp,
  fmtUsd,
  fmtUsdCompact,
  fmtWeekday,
} from '../format.js';
import WorldMap from '../components/WorldMap.jsx';
import Sparkline from '../components/Sparkline.jsx';
import WeatherIcon from '../components/WeatherIcon.jsx';
import ModuleCard from '../components/ModuleCard.jsx';
import QuakeList from '../components/QuakeList.jsx';
import CountrySearch from '../components/CountrySearch.jsx';
import { ErrorBox, ListSkeleton, PageLoading } from '../components/Feedback.jsx';

function indicatorText(lang, key, ind) {
  const v = ind?.latest?.value;
  if (v == null) return null;
  switch (key) {
    case 'gdp':
      return fmtUsdCompact(lang, v);
    case 'gdp_growth':
      return fmtPct(lang, v, true);
    case 'gdp_per_capita':
      return fmtUsd(lang, v);
    case 'inflation':
    case 'unemployment':
      return fmtPct(lang, v);
    case 'population':
      return fmtCompact(lang, v);
    default:
      return fmtNumber(lang, v);
  }
}

const INDICATOR_KEYS = ['gdp', 'gdp_growth', 'gdp_per_capita', 'inflation', 'unemployment', 'population'];

export default function CountryPage() {
  const { code } = useParams();
  const { lang, countryIds, countries } = useApp();
  const navigate = useNavigate();
  const up = (code || '').toUpperCase();
  const { data, loading, error, fromCache, reload } = useApi(`/api/country/${encodeURIComponent(up)}?lang=${lang}`);
  const countryName = data?.country?.name;

  useEffect(() => {
    document.title = countryName ? `${countryName} – WeltAtlas` : `WeltAtlas – ${t(lang, 'tagline')}`;
  }, [countryName, lang]);

  const goCountry = (id) => {
    if (id && id !== up) navigate(`/${lang}/country/${id}`);
  };

  return (
    <div className="country-page">
      <div className="wrap subbar">
        <Link to={`/${lang}/`} className="back-link">
          <span aria-hidden="true">←</span> {t(lang, 'country_back')}
        </Link>
        <CountrySearch size="sm" />
      </div>

      {loading && !data && <PageLoading />}

      {error && !loading && (
        <div className="wrap">
          {error.status === 404 ? (
            <div className="state-box state-box-lg" role="alert">
              <h1>{t(lang, 'country_not_found')}</h1>
              <p>
                <code>{up}</code> {lang === 'de' ? 'ist kein bekanntes Länderkürzel.' : 'is not a known country code.'}
              </p>
              <Link className="btn-retry" to={`/${lang}/`}>
                {t(lang, 'to_home')}
              </Link>
            </div>
          ) : (
            <ErrorBox text={t(lang, 'error_generic')} retryLabel={t(lang, 'retry')} onRetry={reload} />
          )}
        </div>
      )}

      {data && <CountryView data={data} lang={lang} up={up} fromCache={fromCache} goCountry={goCountry} countryIds={countryIds} countries={countries} />}
    </div>
  );
}

function CountryView({ data, lang, up, fromCache, goCountry, countryIds, countries }) {
  const c = data.country;
  const about = data.about || {};
  const eco = data.economy || {};
  const w = data.weather || {};
  const q = data.quakes || {};
  const news = data.news || {};
  const fx = eco.fx || {};

  const popValue = c.population_live?.value ?? c.population;
  const tz = c.timezones || [];
  const tzHead = tz.slice(0, 3).join(', ');
  const tzRest = tz.slice(3);
  const indicators = eco.indicators || {};
  const availableIndicators = INDICATOR_KEYS.filter((k) => indicators[k]?.latest);
  const gdp = indicators.gdp;
  const chartPoints = gdp?.points?.length >= 2 ? gdp.points : null;
  const fxRates = fx.status === 'ok' && fx.rates ? Object.entries(fx.rates) : [];

  return (
    <>
      <header className="wrap country-hero">
        <div className="country-head">
          <p className="eyebrow">{[c.region, c.subregion].filter(Boolean).join(' · ')}</p>
          <h1 className="country-title">
            <span className="country-flag-lg" aria-hidden="true">
              {c.flag}
            </span>
            {c.name}
          </h1>
          {c.official && c.official !== c.name && <p className="country-official">{c.official}</p>}
          <div className="chip-row">
            {c.capital ? (
              <span className="chip">
                <span className="chip-k">{t(lang, 'country_fact_capital')}</span>
                <span className="chip-v">{c.capital}</span>
              </span>
            ) : null}
            <span className="chip">
              <span className="chip-k">{t(lang, 'country_fact_population')}</span>
              <span className="chip-v">{fmtCompact(lang, popValue)}</span>
            </span>
            <span className="chip">
              <span className="chip-k">{t(lang, 'country_fact_area')}</span>
              <span className="chip-v">{fmtArea(lang, c.area)}</span>
            </span>
            {c.currency ? (
              <span className="chip">
                <span className="chip-k">{t(lang, 'country_fact_currency')}</span>
                <span className="chip-v">{c.currency.code}</span>
              </span>
            ) : null}
          </div>
        </div>

        <div className="locator-card">
          <WorldMap
            lang={lang}
            selected={c.id}
            marker={w.status === 'ok' && typeof w.lat === 'number' ? { lat: w.lat, lon: w.lon, label: w.place } : null}
            onSelect={goCountry}
            clickable={countryIds}
            countries={countries}
            ariaLabel={`${t(lang, 'country_locator')}: ${c.name}`}
          />
          <p className="locator-cap">
            {t(lang, 'country_locator')} · {[c.region, c.subregion].filter(Boolean).join(' · ')}
          </p>
        </div>
      </header>

      {fromCache && (
        <div className="wrap">
          <p className="cache-note" role="status">
            {t(lang, 'stale_from_cache')}
          </p>
        </div>
      )}

      <div className="wrap country-grid">
        <ModuleCard
          className="c-facts"
          title={t(lang, 'country_facts_title')}
          note={t(lang, 'country_facts_note', { date: fmtDateMedium(lang, data.data_as_of || data.as_of) })}
        >
          <dl className="facts">
            <div className="fact">
              <dt>{t(lang, 'country_fact_capital')}</dt>
              <dd>{c.capital || '–'}</dd>
            </div>
            <div className="fact">
              <dt>{t(lang, 'country_fact_region')}</dt>
              <dd>{[c.region, c.subregion].filter(Boolean).join(' · ') || '–'}</dd>
            </div>
            <div className="fact">
              <dt>{t(lang, 'country_fact_population')}</dt>
              <dd>
                {popValue != null ? fmtNumber(lang, popValue, { maximumFractionDigits: 0 }) : '–'}
                {c.population_live ? (
                  <span className="fact-sub">{t(lang, 'country_pop_source', { year: c.population_live.year })}</span>
                ) : null}
              </dd>
            </div>
            <div className="fact">
              <dt>{t(lang, 'country_fact_area')}</dt>
              <dd>{fmtArea(lang, c.area)}</dd>
            </div>
            <div className="fact">
              <dt>{t(lang, 'country_fact_currency')}</dt>
              <dd>
                {c.currencies?.length
                  ? c.currencies.map((cur) => `${cur.name} (${cur.code})`).join(' · ')
                  : '–'}
              </dd>
            </div>
            <div className="fact">
              <dt>{t(lang, 'country_fact_languages')}</dt>
              <dd>{c.languages?.length ? c.languages.map((l) => l.name).join(', ') : '–'}</dd>
            </div>
            <div className="fact">
              <dt>{t(lang, 'country_fact_timezones')}</dt>
              <dd>
                {tzHead || '–'}
                {tzRest.length > 0 && (
                  <details className="tz-more">
                    <summary>{t(lang, 'country_timezones_more', { n: tzRest.length })}</summary>
                    <span>{tzRest.join(', ')}</span>
                  </details>
                )}
              </dd>
            </div>
            {c.calling_code ? (
              <div className="fact">
                <dt>{t(lang, 'country_fact_calling')}</dt>
                <dd>{c.calling_code}</dd>
              </div>
            ) : null}
            {c.car_side ? (
              <div className="fact">
                <dt>{t(lang, 'country_fact_driving')}</dt>
                <dd>{c.car_side === 'left' ? t(lang, 'country_driving_left') : t(lang, 'country_driving_right')}</dd>
              </div>
            ) : null}
            <div className="fact">
              <dt>{t(lang, 'country_fact_un')}</dt>
              <dd>{c.un_member ? t(lang, 'country_yes') : t(lang, 'country_no')}</dd>
            </div>
            {c.maps?.google || c.maps?.osm ? (
              <div className="fact">
                <dt>{t(lang, 'country_fact_maps')}</dt>
                <dd className="fact-links">
                  {c.maps.google ? (
                    <a href={c.maps.google} target="_blank" rel="noopener noreferrer">
                      {t(lang, 'country_fact_maps_google')} ↗
                    </a>
                  ) : null}
                  {c.maps.osm ? (
                    <a href={c.maps.osm} target="_blank" rel="noopener noreferrer">
                      {t(lang, 'country_fact_maps_osm')} ↗
                    </a>
                  ) : null}
                </dd>
              </div>
            ) : null}
          </dl>
        </ModuleCard>

        <ModuleCard
          className="c-economy"
          title={t(lang, 'economy_title')}
          note={
            eco.status && eco.status !== 'error' && eco.fetched_at
              ? t(lang, 'economy_note', { date: fmtDateShort(lang, eco.fetched_at) })
              : ''
          }
          status={eco.status}
          errorText={t(lang, 'module_error')}
          staleText={t(lang, 'module_stale')}
        >
          {eco.status !== 'error' && (
            <>
              {availableIndicators.length ? (
                <div className="ind-grid">
                  {availableIndicators.map((key) => {
                    const ind = indicators[key];
                    const text = indicatorText(lang, key, ind);
                    return (
                      <div className="ind" key={key}>
                        <span className="ind-label">{ind.label}</span>
                        <span className={`ind-value${key === 'gdp_growth' ? (ind.latest.value >= 0 ? ' is-up' : ' is-down') : ''}`}>
                          {text}
                        </span>
                        <span className="ind-sub">{ind.latest.year}</span>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="empty">{t(lang, 'economy_no_data')}</p>
              )}

              {chartPoints && (
                <div className="chart-block">
                  <div className="chart-head">
                    <span className="chart-title">{t(lang, 'economy_chart_title')}</span>
                    <span className="chart-note">
                      {t(lang, 'economy_chart_note', {
                        from: chartPoints[0].year,
                        to: chartPoints[chartPoints.length - 1].year,
                      })}
                    </span>
                  </div>
                  <Sparkline
                    points={chartPoints}
                    lang={lang}
                    format={(v) => fmtCompact(lang, v, 1)}
                    label={`${t(lang, 'economy_chart_title')}: ${fmtUsdCompact(lang, gdp.latest.value)}`}
                  />
                </div>
              )}

              {fxRates.length > 0 && (
                <div className="fx-block">
                  <span className="fx-label">{t(lang, 'economy_fx_title')}</span>
                  <span className="fx-rates">
                    <span className="fx-base">{t(lang, 'economy_fx_unit', { base: fx.base })}</span>
                    {fxRates.map(([cur, rate]) => (
                      <span className="fx-rate" key={cur}>
                        {fmtRate(lang, rate)} {cur}
                      </span>
                    ))}
                  </span>
                  <span className="fx-note">
                    {t(lang, 'economy_fx_note', { date: fx.date ? fmtDateMedium(lang, fx.date) : '–' })}
                  </span>
                </div>
              )}

              <div className="card-foot">
                <span>{t(lang, 'economy_source_note')}</span>
                <a
                  href={`https://data.worldbank.org/country/${encodeURIComponent((c.name_en || c.name).toLowerCase().replace(/\s+/g, '-'))}`}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  data.worldbank.org ↗
                </a>
              </div>
            </>
          )}
        </ModuleCard>

        <ModuleCard
          className="c-weather"
          title={t(lang, 'weather_title')}
          note={
            w.status && w.status !== 'error'
              ? t(lang, 'weather_note', {
                  place: w.place || '–',
                  time: w.current?.time ? fmtPlaceTime(lang, w.current.time) : fmtDateTime(lang, w.fetched_at),
                })
              : ''
          }
          status={w.status}
          errorText={t(lang, 'weather_error')}
          staleText={t(lang, 'module_stale')}
        >
          {w.status !== 'error' && w.current && (
            <>
              <div className="weather-now">
                <WeatherIcon code={w.current.code} isDay={w.current.is_day !== 0} size={72} />
                <div className="weather-main">
                  <p className="weather-temp">{fmtTemp(lang, w.current.temperature)}</p>
                  <p className="weather-desc">{w.current.description || '–'}</p>
                  <p className="weather-place">{w.place}</p>
                </div>
              </div>
              <dl className="weather-stats">
                <div>
                  <dt>{t(lang, 'weather_feels')}</dt>
                  <dd>{fmtTemp(lang, w.current.apparent)}</dd>
                </div>
                <div>
                  <dt>{t(lang, 'weather_humidity')}</dt>
                  <dd>{w.current.humidity != null ? `${fmtNumber(lang, w.current.humidity)} %` : '–'}</dd>
                </div>
                <div>
                  <dt>{t(lang, 'weather_wind')}</dt>
                  <dd>{w.current.wind != null ? `${fmtNumber(lang, w.current.wind, { maximumFractionDigits: 1 })} km/h` : '–'}</dd>
                </div>
              </dl>
              {w.daily?.length ? (
                <ul className="weather-days">
                  {w.daily.map((day, i) => (
                    <li key={day.date}>
                      <span className="wd-day">
                        {fmtWeekday(lang, day.date, i, t(lang, 'weather_today'), t(lang, 'weather_tomorrow'))}
                      </span>
                      <WeatherIcon code={day.code} isDay size={28} />
                      <span className="wd-temps">
                        <strong>{fmtTemp(lang, day.tmax)}</strong>
                        <span>{fmtTemp(lang, day.tmin)}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              ) : null}
              <div className="card-foot">
                <span>{t(lang, 'home_source', { source: 'Open-Meteo' })}</span>
              </div>
            </>
          )}
        </ModuleCard>

        <ModuleCard
          className="c-about"
          title={t(lang, 'about_title')}
          note={
            about.status && about.status !== 'error'
              ? t(lang, 'about_note', {
                  lang: WIKI_LANG_NAME[lang]?.[about.wiki_lang || lang] || '',
                })
              : ''
          }
          status={about.status}
          errorText={t(lang, 'about_error')}
          staleText={t(lang, 'module_stale')}
        >
          {about.status !== 'error' && about.extract && (
            <div className="about">
              {about.wiki_lang && about.wiki_lang !== lang && (
                <p className="card-flag card-flag-stale">{t(lang, 'about_fallback')}</p>
              )}
              <p className="about-text">{about.extract}</p>
              {about.url ? (
                <a className="text-link" href={about.url} target="_blank" rel="noopener noreferrer">
                  {t(lang, 'about_read')} ↗
                </a>
              ) : null}
              <div className="card-foot">
                <span>Wikipedia · {WIKI_LANG_NAME[lang]?.[about.wiki_lang || lang] || ''}</span>
              </div>
            </div>
          )}
        </ModuleCard>

        <ModuleCard
          className="c-quakes"
          title={t(lang, 'quakes_title')}
          note={t(lang, 'quakes_note')}
          status={q.status}
          errorText={t(lang, 'quakes_error')}
          staleText={t(lang, 'module_stale')}
        >
          {q.status !== 'error' && (
            <>
              {q.items?.length ? (
                <>
                  <p className="module-lead">{t(lang, 'quakes_count', { n: q.count })}</p>
                  <QuakeList lang={lang} items={q.items} showDistance />
                </>
              ) : (
                <p className="empty">{t(lang, 'quakes_empty')}</p>
              )}
              <div className="card-foot">
                <span>{t(lang, 'home_as_of', { time: fmtDateTime(lang, q.fetched_at) })}</span>
                <a
                  href="https://earthquake.usgs.gov/earthquakes/map/"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  USGS ↗
                </a>
              </div>
            </>
          )}
        </ModuleCard>

        <ModuleCard
          className="c-news"
          title={t(lang, 'news_title')}
          note={
            news.status && news.status !== 'error'
              ? t(lang, 'news_note', { n: news.count ?? 0, time: fmtDateTime(lang, news.fetched_at) })
              : ''
          }
          status={news.status}
          errorText={t(lang, 'news_error')}
          staleText={t(lang, 'module_stale')}
        >
          {news.status !== 'error' &&
            (news.items?.length ? (
              <>
                <ul className="news-list news-list-2col">
                  {news.items.map((item) => (
                    <li key={item.url || item.title} className="news-item">
                      <a
                        className="news-link"
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        title={t(lang, 'news_open')}
                      >
                        <span className="news-meta">
                          <span className="news-source">{item.source}</span>
                          <span className="news-time">{fmtRelative(lang, item.published || item.ts)}</span>
                        </span>
                        <span className="news-title">{item.title}</span>
                      </a>
                    </li>
                  ))}
                </ul>
                <div className="card-foot">
                  <span>{t(lang, 'home_source', { source: 'Google News RSS' })}</span>
                  <span>{t(lang, 'home_as_of', { time: fmtDateTime(lang, news.fetched_at) })}</span>
                </div>
              </>
            ) : (
              <p className="empty">{t(lang, 'news_empty')}</p>
            ))}
        </ModuleCard>

        <ModuleCard className="c-sources" title={t(lang, 'sources_title')}>
          <div className="source-chips">
            {data.sources?.map((s) => (
              <a
                key={s.id}
                className="source-chip"
                href={s.url}
                target="_blank"
                rel="noopener noreferrer"
                title={s.purpose_text}
              >
                {s.name} ↗
              </a>
            ))}
            <Link className="source-chip source-chip-more" to={`/${lang}/sources`}>
              {t(lang, 'sources_link')} →
            </Link>
          </div>
        </ModuleCard>
      </div>
    </>
  );
}
