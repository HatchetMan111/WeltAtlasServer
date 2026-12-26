import { useId } from 'react';

const RAIN = new Set([51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82]);
const SNOW = new Set([71, 73, 75, 77, 85, 86]);
const THUNDER = new Set([95, 96, 99]);
const FOG = new Set([45, 48]);

function Sun({ cx = 32, cy = 32, r = 10, rays = true }) {
  const lines = [];
  if (rays) {
    for (let i = 0; i < 8; i += 1) {
      const a = (Math.PI / 4) * i;
      const r1 = r + 5;
      const r2 = r + 10;
      lines.push(
        <line
          key={i}
          x1={cx + Math.cos(a) * r1}
          y1={cy + Math.sin(a) * r1}
          x2={cx + Math.cos(a) * r2}
          y2={cy + Math.sin(a) * r2}
        />
      );
    }
  }
  return (
    <g className="wi-sun">
      <circle cx={cx} cy={cy} r={r} />
      {lines}
    </g>
  );
}

function Cloud({ x = 0, y = 0, scale = 1 }) {
  return (
    <path
      className="wi-cloud"
      transform={`translate(${x} ${y}) scale(${scale})`}
      d="M17 46h29a9.5 9.5 0 0 0 1.6-18.9A13 13 0 0 0 22.6 22 11 11 0 0 0 17 46z"
    />
  );
}

export default function WeatherIcon({ code, isDay = true, size = 48 }) {
  const rawId = useId();
  const uid = rawId.replace(/[^a-zA-Z0-9]/g, '');
  const c = Number(code);
  let type = 'cloudy';
  if (THUNDER.has(c)) type = 'thunder';
  else if (SNOW.has(c)) type = 'snow';
  else if (RAIN.has(c)) type = 'rain';
  else if (FOG.has(c)) type = 'fog';
  else if (c === 0 || c === 1) type = isDay ? 'clear' : 'night';
  else if (c === 2) type = 'partly';

  return (
    <svg className="weather-icon" width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      {type === 'clear' && <Sun cx={32} cy={32} r={11} />}

      {type === 'night' && (
        <g>
          <mask id={`moon-${uid}`}>
            <rect x="0" y="0" width="64" height="64" fill="white" />
            <circle cx="40" cy="25" r="13" fill="black" />
          </mask>
          <circle cx="32" cy="33" r="16" className="wi-moon" mask={`url(#moon-${uid})`} />
          <circle cx="46" cy="16" r="1.4" className="wi-star" />
          <circle cx="52" cy="26" r="1.1" className="wi-star" />
          <circle cx="40" cy="10" r="1" className="wi-star" />
        </g>
      )}

      {type === 'partly' && (
        <g>
          <Sun cx={42} cy={22} r={8} />
          <Cloud x={-4} y={8} scale={0.92} />
        </g>
      )}

      {type === 'cloudy' && <Cloud x={0} y={4} />}

      {type === 'fog' && (
        <g>
          <Cloud x={0} y={-4} scale={0.95} />
          <g className="wi-fog">
            <line x1="14" y1="48" x2="46" y2="48" />
            <line x1="18" y1="54" x2="52" y2="54" />
            <line x1="12" y1="60" x2="38" y2="60" />
          </g>
        </g>
      )}

      {(type === 'rain' || type === 'snow' || type === 'thunder') && (
        <g>
          <Cloud x={0} y={-2} scale={0.95} />
          {type === 'rain' && (
            <g className="wi-rain">
              <line x1="23" y1="49" x2="20" y2="57" />
              <line x1="33" y1="49" x2="30" y2="57" />
              <line x1="43" y1="49" x2="40" y2="57" />
            </g>
          )}
          {type === 'snow' && (
            <g className="wi-snow">
              <circle cx="23" cy="53" r="2.2" />
              <circle cx="33" cy="56" r="2.2" />
              <circle cx="43" cy="52" r="2.2" />
            </g>
          )}
          {type === 'thunder' && (
            <polygon className="wi-bolt" points="34,45 25,58 32,58 29,64 41,50 34,50 38,45" />
          )}
        </g>
      )}
    </svg>
  );
}
