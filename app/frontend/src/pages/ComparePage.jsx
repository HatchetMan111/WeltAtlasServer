import { useEffect } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useApp } from '../appContext.js';
import { useApi } from '../api.js';
import { t } from '../i18n.js';
import {
  aqiLevelKey,
  currencyName,
  fmtArea,
  fmtCompact,
  fmtNumber,
  fmtTemp,
  fmtUnit,
  languageName,
} from '../format.js';
import { ErrorBox, PageLoading } from '../components/Feedback.jsx';

const INDICATOR_KEYS = [
  'gdp',
  'gdp_growth',
  'gdp_per_capita',
  'inflation',
  'unemployment',
  'population',
  'life_expectancy',
  'co2_per_capita',
  'internet_users',
  'research_rd',
  'current_account',
  'exports',
];

function Row({ label, a, b }) {
  return (
    <div className="compare-row">
      <span className="compare-label">{label}</span>
      <span className="compare-val">{a ?? '–'}</span>
      <span className="compare-val">{b ?? '–'}</span>
    </div>
  );
}

function Section({ title, children }) {
  return (
    <section className="card compare-section">
      <h2 className="card-title">{title}</h2>
      <div className="compare-rows">{children}</div>
    </section>
  );
}

function popOf(d) {
  const c = d.country;
  return c.population_live?.value ?? c.population;
}

function weatherText(d, lang) {
  const w = d.weather || {};
  if (w.status === 'error' || !w.current) return '–';
  return `${fmtTemp(lang, w.current.temperature)} · ${w.current.description || ''}`.trim();
}

function aqiText(d, lang) {
  const air = d.weather?.air;
  if (!air || air.status === 'error' || air.european_aqi == null) return '–';
  const key = aqiLevelKey(air.european_aqi);
  return `${fmtNumber(lang, air.european_aqi, { maximumFractionDigits: 0 })}${key ? ` (${t(lang, key)})` : ''}`;
}

function topQuake(d, lang) {
  const items = d.quakes?.items || [];
  if (!items.length) return '–';
  const q = items[0];
  const mag = fmtNumber(lang, q.mag, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return `M ${mag}${q.place ? ` – ${q.place}` : ''}`;
}

export default function ComparePage() {
  const { lang, countries } = useApp();
  const { pair } = useParams();
  const navigate = useNavigate();

  const m = /^([A-Za-z]{2})(?:-([A-Za-z]{2}))?$/.exec(pair || '');
  const a = (m?.[1] || 'DE').toUpperCase();
  const b = (m?.[2] || (a === 'FR' ? 'DE' : 'FR')).toUpperCase();
  const modules = 'modules=economy,weather,quakes';
  const resA = useApi(`/api/country/${a}?lang=${lang}&${modules}`);
  const resB = useApi(`/api/country/${b}?lang=${lang}&${modules}`);
  const { data: dA, loading: lA, error: eA, reload: rA } = resA;
  const { data: dB, loading: lB, error: eB, reload: rB } = resB;

  useEffect(() => {
    const nameA = dA?.country?.name;
    const nameB = dB?.country?.name;
    document.title =
      nameA && nameB ? `${nameA} vs. ${nameB} – WeltAtlas` : `${t(lang, 'compare_title')} – WeltAtlas`;
  }, [dA, dB, lang]);

  function go(nextA, nextB) {
    navigate(`/${lang}/compare/${nextA}-${nextB}`);
  }

  const optsA = countries.length
    ? countries.some((c) => c.id === a)
      ? countries
      : [{ id: a, name: a, flag: '' }, ...countries]
    : [{ id: a, name: a, flag: '' }];
  const optsB = countries.length
    ? countries.some((c) => c.id === b)
      ? countries
      : [{ id: b, name: b, flag: '' }, ...countries]
    : [{ id: b, name: b, flag: '' }];

  const loading = (lA && !dA) || (lB && !dB);
  const err = eA || eB;
  const notFound = eA?.status === 404 || eB?.status === 404;

  let body = null;
  if (loading) {
    body = <PageLoading />;
  } else if (err && (!dA || !dB)) {
    if (notFound) {
      body = (
        <div className="state-box state-box-lg" role="alert">
          <h1>{t(lang, 'country_not_found')}</h1>
          <Link className="btn-retry" to={`/${lang}/`}>
            {t(lang, 'to_home')}
          </Link>
        </div>
      );
    } else {
      body = (
        <ErrorBox
          text={t(lang, 'error_generic')}
          retryLabel={t(lang, 'retry')}
          onRetry={() => {
            rA();
            rB();
          }}
        />
      );
    }
  } else if (dA && dB) {
    const cA = dA.country;
    const cB = dB.country;
    const ecoA = dA.economy || {};
    const ecoB = dB.economy || {};
    const weatherA = dA.weather || {};
    const weatherB = dB.weather || {};
    const quakeA = dA.quakes || {};
    const quakeB = dB.quakes || {};
    const cityA = dA.cities?.items?.[0];
    const cityB = dB.cities?.items?.[0];

    body = (
      <>
        <div className="compare-heads">
          {[cA, cB].map((c) => (
            <div className="card compare-country" key={c.id}>
              <span className="compare-flag" aria-hidden="true">
                {c.flag}
              </span>
              <div className="compare-country-text">
                <h2 className="compare-country-name">
                  <Link to={`/${lang}/country/${c.id}`}>{c.name}</Link>
                </h2>
                {c.official && c.official !== c.name && <p className="compare-official">{c.official}</p>}
                <p className="compare-sub">{[c.region, c.subregion].filter(Boolean).join(' · ')}</p>
              </div>
            </div>
          ))}
        </div>

        <Section title={t(lang, 'country_facts_title')}>
          <Row
            label={t(lang, 'country_fact_population')}
            a={popOf(dA) != null ? fmtNumber(lang, popOf(dA), { maximumFractionDigits: 0 }) : '–'}
            b={popOf(dB) != null ? fmtNumber(lang, popOf(dB), { maximumFractionDigits: 0 }) : '–'}
          />
          <Row label={t(lang, 'country_fact_area')} a={fmtArea(lang, cA.area)} b={fmtArea(lang, cB.area)} />
          <Row label={t(lang, 'country_fact_capital')} a={cA.capital || '–'} b={cB.capital || '–'} />
          <Row
            label={t(lang, 'country_fact_currency')}
            a={(cA.currencies || []).map((cur) => `${currencyName(lang, cur)} (${cur.code})`).join(' · ') || '–'}
            b={(cB.currencies || []).map((cur) => `${currencyName(lang, cur)} (${cur.code})`).join(' · ') || '–'}
          />
          <Row
            label={t(lang, 'country_fact_languages')}
            a={(cA.languages || []).map((l) => languageName(lang, l)).join(', ') || '–'}
            b={(cB.languages || []).map((l) => languageName(lang, l)).join(', ') || '–'}
          />
          <Row label={t(lang, 'country_fact_calling')} a={cA.calling_code || '–'} b={cB.calling_code || '–'} />
          <Row
            label={t(lang, 'country_fact_timezones')}
            a={String((cA.timezones || []).length)}
            b={String((cB.timezones || []).length)}
          />
        </Section>

        <Section title={t(lang, 'economy_title')}>
          {INDICATOR_KEYS.map((key) => {
            const ia = ecoA.indicators?.[key];
            const ib = ecoB.indicators?.[key];
            if (!ia?.latest && !ib?.latest) return null;
            const unit = ia?.unit || ib?.unit || '';
            const label = ia?.label || ib?.label || key;
            const fmt = (ind) =>
              ind?.latest
                ? `${fmtUnit(lang, ind.unit || unit, ind.latest.value)} (${ind.latest.year})`
                : '–';
            return <Row key={key} label={label} a={fmt(ia)} b={fmt(ib)} />;
          })}
        </Section>

        <Section title={t(lang, 'weather_title')}>
          <Row label={t(lang, 'weather_title')} a={weatherText(dA, lang)} b={weatherText(dB, lang)} />
          <Row
            label={t(lang, 'weather_feels')}
            a={fmtTemp(lang, weatherA.current?.apparent)}
            b={fmtTemp(lang, weatherB.current?.apparent)}
          />
          <Row
            label={t(lang, 'weather_humidity')}
            a={weatherA.current?.humidity != null ? `${fmtNumber(lang, weatherA.current.humidity)} %` : '–'}
            b={weatherB.current?.humidity != null ? `${fmtNumber(lang, weatherB.current.humidity)} %` : '–'}
          />
          <Row
            label={t(lang, 'weather_wind')}
            a={weatherA.current?.wind != null ? `${fmtNumber(lang, weatherA.current.wind, { maximumFractionDigits: 1 })} km/h` : '–'}
            b={weatherB.current?.wind != null ? `${fmtNumber(lang, weatherB.current.wind, { maximumFractionDigits: 1 })} km/h` : '–'}
          />
          <Row label={t(lang, 'weather_air')} a={aqiText(dA, lang)} b={aqiText(dB, lang)} />
        </Section>

        <Section title={t(lang, 'quakes_title')}>
          <Row label={t(lang, 'quakes_note')} a={String(quakeA.count ?? '–')} b={String(quakeB.count ?? '–')} />
          <Row label={t(lang, 'quake_top')} a={topQuake(dA, lang)} b={topQuake(dB, lang)} />
        </Section>

        <Section title={t(lang, 'cities_title')}>
          <Row
            label={t(lang, 'compare_top_city')}
            a={cityA ? `${cityA.name} (${fmtCompact(lang, cityA.pop)})` : '–'}
            b={cityB ? `${cityB.name} (${fmtCompact(lang, cityB.pop)})` : '–'}
          />
        </Section>
      </>
    );
  }

  return (
    <div className="wrap page compare-page">
      <header className="page-head">
        <p className="eyebrow">WeltAtlas</p>
        <h1 className="page-title">{t(lang, 'compare_title')}</h1>
        <p className="page-lead">{t(lang, 'compare_lead')}</p>
        <p className="page-meta">{t(lang, 'compare_hint')}</p>
      </header>

      <div className="card compare-controls">
        <label className="compare-select">
          <span>{t(lang, 'compare_a')}</span>
          <select value={a} onChange={(event) => go(event.target.value, b)} aria-label={t(lang, 'compare_a')}>
            {optsA.map((c) => (
              <option key={c.id} value={c.id}>
                {c.flag ? `${c.flag} ` : ''}
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <button type="button" className="btn-ghost compare-swap" onClick={() => go(b, a)}>
          ⇄ {t(lang, 'compare_swap')}
        </button>
        <label className="compare-select">
          <span>{t(lang, 'compare_b')}</span>
          <select value={b} onChange={(event) => go(a, event.target.value)} aria-label={t(lang, 'compare_b')}>
            {optsB.map((c) => (
              <option key={c.id} value={c.id}>
                {c.flag ? `${c.flag} ` : ''}
                {c.name}
              </option>
            ))}
          </select>
        </label>
      </div>

      {body}
    </div>
  );
}
