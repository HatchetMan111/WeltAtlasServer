/* Zahlen-, Datums- und Textformatierung für DE/EN */

const LOCALES = { de: 'de-DE', en: 'en-US' };

export function localeOf(lang) {
  return LOCALES[lang] || LOCALES.de;
}

export function toDate(value) {
  if (value == null) return null;
  if (value instanceof Date) return value;
  if (typeof value === 'number') {
    const ms = value < 1e12 ? value * 1000 : value;
    const d = new Date(ms);
    return Number.isNaN(d.getTime()) ? null : d;
  }
  // Reine Datumsangaben (YYYY-MM-DD) als lokalen Tag behandeln, damit sie in
  // westlichen Zeitzonen nicht auf den Vortag rutschen.
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value));
  if (dateOnly) {
    const d = new Date(Number(dateOnly[1]), Number(dateOnly[2]) - 1, Number(dateOnly[3]));
    return Number.isNaN(d.getTime()) ? null : d;
  }
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function fmtNumber(lang, value, opts = {}) {
  if (value == null || Number.isNaN(Number(value))) return '–';
  return new Intl.NumberFormat(localeOf(lang), opts).format(Number(value));
}

export function fmtCompact(lang, value, digits = 1) {
  if (value == null || Number.isNaN(Number(value))) return '–';
  return new Intl.NumberFormat(localeOf(lang), {
    notation: 'compact',
    maximumFractionDigits: digits,
  }).format(Number(value));
}

export function fmtUsdCompact(lang, value) {
  if (value == null || Number.isNaN(Number(value))) return '–';
  return new Intl.NumberFormat(localeOf(lang), {
    style: 'currency',
    currency: 'USD',
    notation: 'compact',
    maximumFractionDigits: 2,
  }).format(Number(value));
}

export function fmtUsd(lang, value) {
  if (value == null || Number.isNaN(Number(value))) return '–';
  return new Intl.NumberFormat(localeOf(lang), {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(Number(value));
}

export function fmtPct(lang, value, signed = false) {
  if (value == null || Number.isNaN(Number(value))) return '–';
  const n = Number(value);
  const body = new Intl.NumberFormat(localeOf(lang), { maximumFractionDigits: 1 }).format(n);
  const sign = signed && n > 0 ? '+' : '';
  return `${sign}${body} %`;
}

/** Wechselkurs: normale Kurse mit 2–4 Nachkommastellen, sehr kleine Kurse
 *  (z. B. 1 IDR ≈ 0,00005074 €) mit 4 signifikanten Stellen statt Rundung auf 0,0001. */
export function fmtRate(lang, value) {
  if (value == null || Number.isNaN(Number(value))) return '–';
  const n = Number(value);
  if (n !== 0 && Math.abs(n) < 0.01) {
    return new Intl.NumberFormat(localeOf(lang), { maximumSignificantDigits: 4 }).format(n);
  }
  return new Intl.NumberFormat(localeOf(lang), { minimumFractionDigits: 2, maximumFractionDigits: 4 }).format(n);
}

export function fmtArea(lang, value) {
  if (value == null || Number.isNaN(Number(value))) return '–';
  const body = new Intl.NumberFormat(localeOf(lang), { maximumFractionDigits: value < 10 ? 1 : 0 }).format(Number(value));
  return `${body} km²`;
}

export function fmtTemp(lang, value, digits = 0) {
  if (value == null || Number.isNaN(Number(value))) return '–';
  const body = new Intl.NumberFormat(localeOf(lang), {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(Number(value));
  return `${body} °C`;
}

export function fmtDateShort(lang, value) {
  const d = toDate(value);
  if (!d) return '–';
  return new Intl.DateTimeFormat(localeOf(lang), { day: '2-digit', month: '2-digit', year: 'numeric' }).format(d);
}

export function fmtDateMedium(lang, value) {
  const d = toDate(value);
  if (!d) return '–';
  return new Intl.DateTimeFormat(localeOf(lang), { day: 'numeric', month: 'short', year: 'numeric' }).format(d);
}

export function fmtDateOnly(lang, value) {
  const d = toDate(value);
  if (!d) return '–';
  return new Intl.DateTimeFormat(localeOf(lang), { day: 'numeric', month: 'short' }).format(d);
}

export function fmtTime(lang, value) {
  const d = toDate(value);
  if (!d) return '–';
  return new Intl.DateTimeFormat(localeOf(lang), { hour: '2-digit', minute: '2-digit' }).format(d);
}

export function fmtDateTime(lang, value) {
  const d = toDate(value);
  if (!d) return '–';
  return new Intl.DateTimeFormat(localeOf(lang), {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(d);
}

export function fmtRelative(lang, value) {
  const d = toDate(value);
  if (!d) return '';
  const diffSec = Math.round((Date.now() - d.getTime()) / 1000);
  const future = diffSec < 0;
  const s = Math.abs(diffSec);
  const rtf = new Intl.RelativeTimeFormat(localeOf(lang), { numeric: 'auto' });
  if (s < 60) return future ? rtf.format(1, 'minute') : rtf.format(0, 'minute');
  if (s < 3600) return rtf.format(future ? Math.ceil(s / 60) : -Math.round(s / 60), 'minute');
  if (s < 86400) return rtf.format(future ? Math.ceil(s / 3600) : -Math.round(s / 3600), 'hour');
  if (s < 7 * 86400) return rtf.format(future ? Math.ceil(s / 86400) : -Math.round(s / 86400), 'day');
  return fmtDateShort(lang, d);
}

export function fmtWeekday(lang, value, index = -1, todayLabel = '', tomorrowLabel = '') {
  if (index === 0 && todayLabel) return todayLabel;
  if (index === 1 && tomorrowLabel) return tomorrowLabel;
  const d = toDate(value);
  if (!d) return '';
  return new Intl.DateTimeFormat(localeOf(lang), { weekday: 'short' }).format(d);
}

/** "2026-12-27T01:45" (Ortszeit des Wetters, ohne Zone) kompakt anzeigen. */
export function fmtPlaceTime(lang, raw) {
  if (!raw || typeof raw !== 'string') return '';
  const [datePart, timePart = ''] = raw.split('T');
  const [y, m, d] = datePart.split('-').map(Number);
  if (!y || !m || !d) return raw;
  const date = new Date(Date.UTC(y, m - 1, d));
  const dateStr = new Intl.DateTimeFormat(localeOf(lang), {
    day: '2-digit',
    month: '2-digit',
    timeZone: 'UTC',
  }).format(date);
  return `${dateStr}${timePart ? `, ${timePart.slice(0, 5)}` : ''}`;
}

export function normalizeText(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();
}
