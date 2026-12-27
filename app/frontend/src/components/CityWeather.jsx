import { useEffect, useState } from 'react';
import { fetchJSON } from '../api.js';
import { t } from '../i18n.js';
import { fmtNumber, fmtTemp } from '../format.js';
import WeatherIcon from './WeatherIcon.jsx';

/** Wetter für beliebige Stadt-Koordinaten (Open-Meteo über /api/city-weather). */
export default function CityWeather({ lat, lon, name, lang }) {
  const [state, setState] = useState({ loading: true, data: null, error: null });

  useEffect(() => {
    let cancelled = false;
    setState({ loading: true, data: null, error: null });
    const params = new URLSearchParams({
      lat: String(lat),
      lon: String(lon),
      name: name || '',
      lang,
    });
    fetchJSON(`/api/city-weather?${params.toString()}`)
      .then(({ data }) => {
        if (!cancelled) setState({ loading: false, data, error: null });
      })
      .catch((error) => {
        if (!cancelled) setState({ loading: false, data: null, error });
      });
    return () => {
      cancelled = true;
    };
  }, [lat, lon, name, lang]);

  if (state.loading) return <p className="city-weather-msg">{t(lang, 'loading')}</p>;
  const w = state.data;
  if (state.error || !w || w.status === 'error' || !w.current) {
    return <p className="city-weather-msg">{t(lang, 'weather_error')}</p>;
  }
  const day0 = w.daily?.[0];
  const air = w.air && w.air.status !== 'error' ? w.air : null;
  return (
    <div className="city-weather">
      <WeatherIcon code={w.current.code} isDay={w.current.is_day !== 0} size={36} />
      <span className="city-weather-temp">{fmtTemp(lang, w.current.temperature)}</span>
      <span className="city-weather-desc">{w.current.description || '–'}</span>
      {day0 && (
        <span className="city-weather-range">
          {fmtTemp(lang, day0.tmin)} / {fmtTemp(lang, day0.tmax)}
        </span>
      )}
      {w.current.humidity != null && (
        <span className="city-weather-meta">
          {t(lang, 'weather_humidity')} {fmtNumber(lang, w.current.humidity)} %
        </span>
      )}
      {air?.european_aqi != null && (
        <span className="city-weather-meta">
          AQI {fmtNumber(lang, air.european_aqi, { maximumFractionDigits: 0 })}
        </span>
      )}
    </div>
  );
}
