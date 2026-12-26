import { useEffect, useId, useRef, useState } from 'react';

/** Schlichtes SVG-Liniendiagramm für Zeitreihen (BIP …), passt sich der Breite an. */
export default function Sparkline({ points, format, height = 190, label = '' }) {
  const wrapRef = useRef(null);
  const [width, setWidth] = useState(640);
  const rawId = useId();
  const gid = rawId.replace(/[^a-zA-Z0-9]/g, '');

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return undefined;
    const apply = () => {
      const next = Math.max(260, Math.round(el.clientWidth || 640));
      setWidth((prev) => (prev === next ? prev : next));
    };
    apply();
    if (typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', apply);
      return () => window.removeEventListener('resize', apply);
    }
    const observer = new ResizeObserver(apply);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  if (!points || points.length < 2) return <div ref={wrapRef} />;

  const W = width;
  const H = height;
  const pad = { l: 62, r: 12, t: 12, b: 24 };
  const values = points.map((p) => Number(p.value));
  const min = Math.min(...values);
  const max = Math.max(...values);
  const lo = Math.min(0, min);
  const hi = max === min ? max + 1 : max;
  const span = hi - lo || 1;
  const x = (i) => pad.l + (i / (points.length - 1)) * (W - pad.l - pad.r);
  const y = (v) => pad.t + (1 - (v - lo) / span) * (H - pad.t - pad.b);
  const line = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(Number(p.value)).toFixed(1)}`).join('');
  const baseY = y(Math.max(0, lo));
  const area = `${line}L${x(points.length - 1).toFixed(1)} ${baseY.toFixed(1)}L${x(0).toFixed(1)} ${baseY.toFixed(1)}Z`;
  const first = points[0];
  const last = points[points.length - 1];
  const gridVals = [0, 0.5, 1].map((f) => lo + span * f);
  const fmt = format || ((v) => String(v));

  return (
    <div className="sparkline-wrap" ref={wrapRef}>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        width={W}
        height={H}
        className="sparkline"
        role="img"
        aria-label={label || `${fmt(first.value)} – ${fmt(last.value)}`}
      >
        <defs>
          <linearGradient id={`sl-${gid}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.26" />
            <stop offset="100%" stopColor="var(--accent)" stopOpacity="0" />
          </linearGradient>
        </defs>
        {gridVals.map((v, i) => (
          <g key={i}>
            <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} className="spark-grid" />
            <text x={pad.l - 8} y={y(v) + 3.5} className="spark-axis" textAnchor="end">
              {fmt(v)}
            </text>
          </g>
        ))}
        {lo < 0 && <line x1={pad.l} x2={W - pad.r} y1={y(0)} y2={y(0)} className="spark-zero" />}
        <path d={area} fill={`url(#sl-${gid})`} />
        <path d={line} className="spark-line" />
        <circle cx={x(points.length - 1)} cy={y(Number(last.value))} r="4.5" className="spark-dot" />
        <text x={pad.l} y={H - 6} className="spark-axis">
          {first.year}
        </text>
        <text x={W - pad.r} y={H - 6} className="spark-axis" textAnchor="end">
          {last.year}
        </text>
      </svg>
    </div>
  );
}
