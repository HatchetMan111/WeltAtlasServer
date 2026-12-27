/* Exporte im Browser: JSON, CSV und Teilen-Link. */

import { currencyName, languageName } from './format.js';
import { t } from './i18n.js';

export function downloadFile(filename, content, mime) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function csvCell(value) {
  const s = value == null ? '' : String(value);
  return /[";\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function toCsv(rows) {
  return '\uFEFF' + rows.map((r) => r.map(csvCell).join(';')).join('\r\n') + '\r\n';
}

/** Flache CSV der Länderseite: Steckbrief, Wirtschaft, Wetter, Beben, Städte, News. */
export function countryCsv(data, lang) {
  const c = data.country || {};
  const eco = data.economy || {};
  const rows = [['section', 'item', 'value', 'detail']];
  const add = (section, item, value, detail = '') => rows.push([section, item, value, detail]);

  add('fact', t(lang, 'country_fact_capital'), c.capital || '');
  add('fact', t(lang, 'country_fact_region'), [c.region, c.subregion].filter(Boolean).join(' · '));
  add(
    'fact',
    t(lang, 'country_fact_population'),
    c.population_live?.value ?? c.population ?? '',
    c.population_live?.year ?? ''
  );
  add('fact', t(lang, 'country_fact_area'), c.area ?? '');
  add(
    'fact',
    t(lang, 'country_fact_currency'),
    (c.currencies || []).map((cur) => `${currencyName(lang, cur)} (${cur.code})`).join(' · ')
  );
  add(
    'fact',
    t(lang, 'country_fact_languages'),
    (c.languages || []).map((l) => languageName(lang, l)).join(', ')
  );
  add('fact', t(lang, 'country_fact_calling'), c.calling_code || '');
  add('fact', t(lang, 'country_fact_timezones'), (c.timezones || []).join(', '));

  Object.values(eco.indicators || {}).forEach((ind) => {
    if (ind.latest) add('economy', ind.label, ind.latest.value, ind.latest.year);
  });
  if (eco.fx?.status === 'ok' && eco.fx.rates) {
    Object.entries(eco.fx.rates).forEach(([cur, rate]) => {
      add('economy', `${t(lang, 'economy_fx_title')} 1 ${eco.fx.base}`, rate, `${cur} ${eco.fx.date || ''}`.trim());
    });
  }

  const w = data.weather || {};
  if (w.current) {
    add('weather', t(lang, 'weather_title'), w.current.temperature, w.place || '');
    add('weather', t(lang, 'weather_feels'), w.current.apparent, '');
    add('weather', t(lang, 'weather_humidity'), w.current.humidity, '%');
    add('weather', t(lang, 'weather_wind'), w.current.wind, 'km/h');
    if (w.air?.european_aqi != null) add('weather', 'European AQI', w.air.european_aqi, w.air.time || '');
  }

  (data.quakes?.items || []).forEach((q) => {
    add('quake', q.place, q.mag, q.time ? new Date(q.time).toISOString() : '');
  });
  (data.cities?.items || []).forEach((city) => {
    add('city', city.name, city.pop, city.tz || '');
  });
  (data.news?.items || []).forEach((n) => {
    add('news', n.title, n.source || '', n.published || n.url || '');
  });
  return toCsv(rows);
}

export function countryJson(data) {
  return JSON.stringify(data, null, 2);
}
