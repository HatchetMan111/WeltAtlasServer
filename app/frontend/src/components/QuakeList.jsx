import { t } from '../i18n.js';
import { fmtNumber, fmtRelative } from '../format.js';

export default function QuakeList({ lang, items, showDistance = false }) {
  if (!items?.length) return null;
  return (
    <ul className="quake-list">
      {items.map((q) => (
        <li key={q.id || `${q.time}-${q.lat}-${q.lon}`} className="quake-item">
          <span
            className={`mag-badge${q.mag >= 6 ? ' mag-high' : q.mag >= 5 ? ' mag-mid' : ''}`}
            aria-label={`Magnitude ${fmtNumber(lang, q.mag, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}`}
          >
            {fmtNumber(lang, q.mag, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}
          </span>
          <div className="quake-body">
            <a className="quake-place" href={q.url} target="_blank" rel="noopener noreferrer">
              {q.place}
            </a>
            <p className="quake-meta">
              {showDistance ? (
                <>
                  {q.inside ? t(lang, 'quakes_inside') : t(lang, 'quakes_distance', { km: fmtNumber(lang, q.distance_km) })}
                  {' · '}
                </>
              ) : null}
              {fmtRelative(lang, q.time)}
              {q.depth_km != null
                ? ` · ${t(lang, 'quakes_depth', { km: fmtNumber(lang, q.depth_km, { maximumFractionDigits: 0 }) })}`
                : ''}
            </p>
          </div>
        </li>
      ))}
    </ul>
  );
}
