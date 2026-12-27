import { useState } from 'react';
import { t } from '../i18n.js';
import { fmtCompact } from '../format.js';
import CityWeather from './CityWeather.jsx';

/** Top-Städte eines Landes mit aufklappbarem Stadt-Wetter. */
export default function CityList({ cities, lang }) {
  const [active, setActive] = useState(null);
  if (!cities?.length) return <p className="empty">{t(lang, 'cities_none')}</p>;
  return (
    <ul className="city-list">
      {cities.map((city) => {
        const key = `${city.name}-${city.lat}-${city.lon}`;
        const open = active === key;
        return (
          <li key={key} className={`city-item${open ? ' is-open' : ''}`}>
            <div className="city-row">
              <span className="city-name">{city.name}</span>
              <span className="city-pop">
                {fmtCompact(lang, city.pop)} {t(lang, 'cities_pop_label')}
              </span>
              <button
                type="button"
                className="city-weather-btn"
                aria-expanded={open}
                onClick={() => setActive(open ? null : key)}
              >
                {t(lang, 'cities_weather_btn')}
              </button>
            </div>
            {open && <CityWeather lat={city.lat} lon={city.lon} name={city.name} lang={lang} />}
          </li>
        );
      })}
    </ul>
  );
}
