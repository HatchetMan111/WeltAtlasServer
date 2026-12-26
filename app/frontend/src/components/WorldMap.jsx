import { useEffect, useMemo, useRef, useState } from 'react';

const W = 1000;
const H = 520;
const LAT_MAX = 80;
const MERC_TOP = Math.log(Math.tan(Math.PI / 4 + (LAT_MAX * Math.PI) / 360));
const MERC_BOT = Math.log(Math.tan(Math.PI / 4 + (-LAT_MAX * Math.PI) / 360));
const Y_SPAN = MERC_TOP - MERC_BOT;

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
  ariaLabel = 'Weltkarte',
  className = '',
}) {
  const [geo, setGeo] = useState(geoCache);
  const [error, setError] = useState(false);
  const [hover, setHover] = useState(null);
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

  const graticule = useMemo(() => {
    const lons = [];
    for (let lon = -150; lon <= 150; lon += 30) lons.push(lon);
    const lats = [];
    for (let lat = -60; lat <= 60; lat += 30) lats.push(lat);
    return { lons, lats };
  }, []);

  function handleHover(item, event) {
    const rect = wrapRef.current?.getBoundingClientRect();
    if (!rect) return;
    const x = Math.max(8, Math.min(event.clientX - rect.left + 14, rect.width - 150));
    const y = Math.max(8, event.clientY - rect.top - 34);
    const name = item.name || (lang === 'de' ? item.name_de : item.name_en);
    setHover({ id: item.id, name, x, y });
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
                  fillRule="evenodd"
                  onClick={isClickable ? () => onSelect(p.id) : undefined}
                  onMouseEnter={isClickable ? (e) => handleHover(p, e) : undefined}
                  onMouseMove={isClickable ? (e) => handleHover(p, e) : undefined}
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
                    onMouseEnter={isClickable ? (e) => handleHover(d, e) : undefined}
                    onMouseMove={isClickable ? (e) => handleHover(d, e) : undefined}
                    onMouseLeave={isClickable ? () => setHover(null) : undefined}
                  >
                    <circle className="wm-dot-hit" cx={d.x} cy={d.y} r="7" />
                    <circle className="wm-dot-core" cx={d.x} cy={d.y} r="2.1" />
                    <title>{d.name}</title>
                  </g>
                );
              })}
            </g>
          )}
          {markerNode}
        </svg>
      )}
      {hover && geo && (
        <div className="wm-tooltip" style={{ left: `${hover.x}px`, top: `${hover.y}px` }} aria-hidden="true">
          {hover.name}
        </div>
      )}
    </div>
  );
}
