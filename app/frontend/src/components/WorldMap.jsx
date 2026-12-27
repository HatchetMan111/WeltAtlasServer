import { useEffect, useMemo, useRef, useState } from 'react';
import { t } from '../i18n.js';
import { fmtNumber, fmtUnit } from '../format.js';

const W = 1000;
const H = 520;
const LAT_MAX = 80;
const MERC_TOP = Math.log(Math.tan(Math.PI / 4 + (LAT_MAX * Math.PI) / 360));
const MERC_BOT = Math.log(Math.tan(Math.PI / 4 + (-LAT_MAX * Math.PI) / 360));
const Y_SPAN = MERC_TOP - MERC_BOT;

// Sequenzielle Farbskala für die Choroplethen-Karte (dunkel → orange)
const CHORO_COLORS = ['#17332a', '#1f4635', '#295e42', '#3a774e', '#5f9156', '#a79a4b', '#e39a3c'];

function project(lon, lat) {
  const clamped = Math.max(-LAT_MAX, Math.min(LAT_MAX, lat));
  const rad = (clamped * Math.PI) / 180;
  const y = Math.log(Math.tan(Math.PI / 4 + rad / 2));
  return [((lon + 180) / 360) * W, ((MERC_TOP - y) / Y_SPAN) * H];
}

function ringToPath(ring) {
  let d = '';
  let started = false;
  for (const p of ring) {
    if (!Array.isArray(p)) continue;
    const [x, y] = project(Number(p[0]), Number(p[1]));
    d += `${started ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`;
    started = true;
  }
  return d ? `${d}Z` : '';
}

function geomToPath(geom) {
  if (!geom) return '';
  let polys = [];
  if (geom.type === 'Polygon') polys = [geom.coordinates];
  else if (geom.type === 'MultiPolygon') polys = geom.coordinates;
  let d = '';
  for (const poly of polys) {
    for (const ring of poly) d += ringToPath(ring);
  }
  return d;
}

/** Quantil-Skala über alle vorhandenen Werte eines Indikators. */
function buildScale(values) {
  const nums = Object.values(values || {})
    .map((v) => Number(v?.value))
    .filter((v) => Number.isFinite(v))
    .sort((a, b) => a - b);
  if (!nums.length) return null;
  const thresholds = [];
  for (let i = 1; i < CHORO_COLORS.length; i += 1) {
    const idx = Math.min(nums.length - 1, Math.floor((i / CHORO_COLORS.length) * nums.length));
    thresholds.push(nums[idx]);
  }
  return {
    min: nums[0],
    max: nums[nums.length - 1],
    colorFor(v) {
      if (!Number.isFinite(v)) return null;
      let idx = 0;
      while (idx < thresholds.length && v >= thresholds[idx]) idx += 1;
      return CHORO_COLORS[Math.min(idx, CHORO_COLORS.length - 1)];
    },
  };
}

/** Tag/Nacht-Grenze (Terminator) für einen Zeitpunkt berechnen. */
function nightOverlay(date) {
  const rad = Math.PI / 180;
  const start = Date.UTC(date.getUTCFullYear(), 0, 0);
  const doy = (date.getTime() - start) / 86400000;
  const decl = -23.44 * Math.cos(rad * (360 / 365.24) * (doy + 10));
  const hours = date.getUTCHours() + date.getUTCMinutes() / 60;
  const lonSun = -(hours - 12) * 15;
  const tanDecl = Math.tan(rad * decl);
  const pts = [];
  for (let lon = -180; lon <= 180; lon += 3) {
    let lat;
    if (Math.abs(tanDecl) < 1e-4) {
      lat = decl >= 0 ? -80 : 80;
    } else {
      lat = Math.atan(-Math.cos(rad * (lon - lonSun)) / tanDecl) / rad;
    }
    lat = Math.max(-80, Math.min(80, lat));
    pts.push(project(lon, lat));
  }
  const south = decl >= 0;
  const edgeY = south ? H : 0;
  const d =
    pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join('') +
    `L${W} ${edgeY}L0 ${edgeY}Z`;
  return { d, sun: project(lonSun, decl) };
}

let geoCache = null;
let geoPromise = null;

function loadGeo() {
  if (geoCache) return Promise.resolve(geoCache);
  if (!geoPromise) {
    geoPromise = fetch('/world.geojson')
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((json) => {
        geoCache = json;
        return json;
      })
      .catch((err) => {
        geoPromise = null;
        throw err;
      });
  }
  return geoPromise;
}

export default function WorldMap({
  lang = 'de',
  selected = null,
  onSelect = null,
  clickable = null,
  marker = null,
  countries = null,
  choropleth = null,
  quakeLayer = null,
  showNight = false,
  ariaLabel = 'Weltkarte',
  className = '',
}) {
  const [geo, setGeo] = useState(geoCache);
  const [error, setError] = useState(false);
  const [hover, setHover] = useState(null);
  const [now, setNow] = useState(() => new Date());
  const wrapRef = useRef(null);

  useEffect(() => {
    if (geo) return undefined;
    let cancelled = false;
    loadGeo()
      .then((json) => {
        if (!cancelled) setGeo(json);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      });
    return () => {
      cancelled = true;
    };
  }, [geo]);

  useEffect(() => {
    if (!showNight) return undefined;
    setNow(new Date());
    const id = setInterval(() => setNow(new Date()), 60000);
    return () => clearInterval(id);
  }, [showNight]);

  const paths = useMemo(() => {
    if (!geo?.features) return [];
    return geo.features
      .map((f) => ({
        id: f.id,
        name_en: f.properties?.name_en || f.id,
        name_de: f.properties?.name_de || f.properties?.name_en || f.id,
        d: geomToPath(f.geometry),
      }))
      .filter((f) => f.d);
  }, [geo]);

  // Natural Earth 110m enthält keine Flächen für kleine Insel- und
  // Mikrostaaten (z. B. Malta, Andorra, Singapur). Sie bekommen einen
  // anklickbaren Punkt an ihrer Landesmitte, damit alle 250 Länder auf der
  // Karte erreichbar sind.
  const dots = useMemo(() => {
    if (!countries?.length || !paths.length) return [];
    const onMap = new Set(paths.map((p) => p.id));
    const out = [];
    for (const c of countries) {
      if (!c.id || onMap.has(c.id)) continue;
      const lat = Number(c.lat);
      const lon = Number(c.lon);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;
      const [px, py] = project(lon, lat);
      out.push({
        id: c.id,
        name: c.name || c.name_en || c.id,
        x: px,
        y: Math.max(4, Math.min(H - 4, py)),
      });
    }
    return out;
  }, [countries, paths]);

  const scale = useMemo(() => (choropleth?.values ? buildScale(choropleth.values) : null), [choropleth]);
  const night = useMemo(() => (showNight ? nightOverlay(now) : null), [showNight, now]);

  const graticule = useMemo(() => {
    const lons = [];
    for (let lon = -150; lon <= 150; lon += 30) lons.push(lon);
    const lats = [];
    for (let lat = -60; lat <= 60; lat += 30) lats.push(lat);
    return { lons, lats };
  }, []);

  function valueExtra(id) {
    if (!choropleth) return '';
    if (!choropleth.values) {
      if (choropleth.error) return t(lang, 'map_error');
      return t(lang, 'loading');
    }
    const cv = choropleth.values[id];
    if (!cv) return t(lang, 'map_no_data');
    return `${fmtUnit(lang, choropleth.unit, cv.value)} · ${cv.year}`;
  }

  function handleHover(item, event, extra = undefined) {
    const rect = wrapRef.current?.getBoundingClientRect();
    if (!rect) return;
    const x = Math.max(8, Math.min(event.clientX - rect.left + 14, rect.width - 150));
    const y = Math.max(8, event.clientY - rect.top - 34);
    const name = item.name || (lang === 'de' ? item.name_de : item.name_en);
    setHover({ id: item.id, name, extra: extra ?? '', x, y });
  }

  let markerNode = null;
  if (marker && typeof marker.lat === 'number' && typeof marker.lon === 'number') {
    const [mx, my] = project(marker.lon, marker.lat);
    const label = marker.label || '';
    const anchorEnd = mx > W * 0.72;
    const tx = anchorEnd ? mx - 12 : mx + 12;
    const ty = Math.max(20, Math.min(H - 12, my + 4));
    markerNode = (
      <g className="wm-marker" aria-hidden="true">
        <circle className="wm-marker-pulse" cx={mx} cy={my} r="7" />
        <circle className="wm-marker-dot" cx={mx} cy={my} r="4" />
        {label && (
          <text className="wm-marker-label" x={tx} y={ty} textAnchor={anchorEnd ? 'end' : 'start'}>
            {label}
          </text>
        )}
      </g>
    );
  }

  const quakeItems = quakeLayer?.items || [];

  return (
    <div className={`worldmap ${className}`} ref={wrapRef}>
      {!geo && !error && <div className="worldmap-loading" aria-hidden="true" />}
      {error && <p className="worldmap-msg">Karte konnte nicht geladen werden.</p>}
      {geo && (
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="worldmap-svg"
          role="img"
          aria-label={ariaLabel}
          preserveAspectRatio="xMidYMid meet"
        >
          <defs>
            <radialGradient id="wm-ocean" cx="50%" cy="42%" r="75%">
              <stop offset="0%" stopColor="#12201f" />
              <stop offset="55%" stopColor="#0a1213" />
              <stop offset="100%" stopColor="#060a0b" />
            </radialGradient>
          </defs>
          <rect x="0" y="0" width={W} height={H} fill="url(#wm-ocean)" />
          <g className="wm-graticule" aria-hidden="true">
            {graticule.lons.map((lon) => {
              const [x] = project(lon, 0);
              return <line key={`lon-${lon}`} x1={x} y1="0" x2={x} y2={H} />;
            })}
            {graticule.lats.map((lat) => {
              const [, y] = project(0, lat);
              return <line key={`lat-${lat}`} x1="0" y1={y} x2={W} y2={y} />;
            })}
          </g>
          <g className="wm-countries">
            {paths.map((p) => {
              const isClickable = Boolean(onSelect) && (!clickable || clickable.has(p.id));
              const cv = choropleth?.values?.[p.id];
              const fill = scale && cv ? scale.colorFor(Number(cv.value)) : null;
              const cls = [
                'wm-country',
                selected === p.id ? 'is-selected' : '',
                isClickable ? 'is-clickable' : '',
                p.id.startsWith('x-') ? 'is-minor' : '',
              ]
                .filter(Boolean)
                .join(' ');
              return (
                <path
                  key={p.id}
                  d={p.d}
                  className={cls}
                  style={fill ? { fill } : undefined}
                  fillRule="evenodd"
                  onClick={isClickable ? () => onSelect(p.id) : undefined}
                  onMouseEnter={isClickable ? (e) => handleHover(p, e, valueExtra(p.id)) : undefined}
                  onMouseMove={isClickable ? (e) => handleHover(p, e, valueExtra(p.id)) : undefined}
                  onMouseLeave={isClickable ? () => setHover(null) : undefined}
                >
                  <title>{lang === 'de' ? p.name_de : p.name_en}</title>
                </path>
              );
            })}
          </g>
          {dots.length > 0 && (
            <g className="wm-dots">
              {dots.map((d) => {
                const isClickable = Boolean(onSelect) && (!clickable || clickable.has(d.id));
                const cv = choropleth?.values?.[d.id];
                const fill = scale && cv ? scale.colorFor(Number(cv.value)) : null;
                const cls = [
                  'wm-dot',
                  selected === d.id ? 'is-selected' : '',
                  isClickable ? 'is-clickable' : '',
                ]
                  .filter(Boolean)
                  .join(' ');
                return (
                  <g
                    key={d.id}
                    className={cls}
                    onClick={isClickable ? () => onSelect(d.id) : undefined}
                    onMouseEnter={isClickable ? (e) => handleHover(d, e, valueExtra(d.id)) : undefined}
                    onMouseMove={isClickable ? (e) => handleHover(d, e, valueExtra(d.id)) : undefined}
                    onMouseLeave={isClickable ? () => setHover(null) : undefined}
                  >
                    <circle className="wm-dot-hit" cx={d.x} cy={d.y} r="7" />
                    <circle className="wm-dot-core" cx={d.x} cy={d.y} r="2.1" style={fill ? { fill } : undefined} />
                    <title>{d.name}</title>
                  </g>
                );
              })}
            </g>
          )}
          {night && (
            <g className="wm-night-layer" aria-hidden="true">
              <path className="wm-night" d={night.d} />
              <circle className="wm-sun-glow" cx={night.sun[0]} cy={night.sun[1]} r="14" />
              <circle className="wm-sun-core" cx={night.sun[0]} cy={night.sun[1]} r="3.2" />
            </g>
          )}
          {quakeItems.length > 0 && (
            <g className="wm-quakes">
              {quakeItems.map((q) => {
                const [qx, qy] = project(Number(q.lon), Number(q.lat));
                const r = Math.max(2.6, Math.min(11, 2.6 + (Number(q.mag) - 4.5) * 2.6));
                const magTxt = fmtNumber(lang, q.mag, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
                const qname = `${q.place || '–'} · M ${magTxt}`;
                const onEnter = (e) => handleHover({ id: `q-${q.id}`, name: qname }, e);
                return (
                  <a
                    key={q.id || `${q.time}-${qx}-${qy}`}
                    className={`wm-quake${q.mag >= 6 ? ' is-strong' : ''}`}
                    href={q.url || undefined}
                    target="_blank"
                    rel="noopener noreferrer"
                    onMouseEnter={onEnter}
                    onMouseMove={onEnter}
                    onMouseLeave={() => setHover(null)}
                  >
                    <circle className="wm-quake-hit" cx={qx} cy={qy} r={r + 5} />
                    <circle className="wm-quake-core" cx={qx} cy={qy} r={r} />
                    <title>{qname}</title>
                  </a>
                );
              })}
            </g>
          )}
          {markerNode}
        </svg>
      )}
      {hover && geo && (
        <div className="wm-tooltip" style={{ left: `${hover.x}px`, top: `${hover.y}px` }} aria-hidden="true">
          <span className="wm-tooltip-name">{hover.name}</span>
          {hover.extra ? <span className="wm-tooltip-extra">{hover.extra}</span> : null}
        </div>
      )}
      {geo && choropleth && (
        <div className="wm-legend" aria-hidden="true">
          <span className="wm-legend-title">
            {choropleth.label}
            {choropleth.year ? ` · ${t(lang, 'map_year', { year: choropleth.year })}` : ''}
          </span>
          {scale ? (
            <span className="wm-legend-scale">
              <span>{fmtUnit(lang, choropleth.unit, scale.min, true)}</span>
              <span
                className="wm-legend-bar"
                style={{ background: `linear-gradient(90deg, ${CHORO_COLORS.join(', ')})` }}
              />
              <span>{fmtUnit(lang, choropleth.unit, scale.max, true)}</span>
            </span>
          ) : (
            <span className="wm-legend-note">
              {choropleth.error ? t(lang, 'map_error') : t(lang, 'loading')}
            </span>
          )}
          <span className="wm-legend-nodata">
            <i /> {t(lang, 'map_no_data')}
          </span>
        </div>
      )}
    </div>
  );
}
