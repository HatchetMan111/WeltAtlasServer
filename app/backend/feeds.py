"""RSS-2.0-Feeds für WeltAtlas (Nachrichten + Erdbeben je Land und weltweit)."""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import format_datetime
from xml.sax.saxutils import escape

FEED_LANG = {"de": "de-DE", "en": "en-US", "ru": "ru-RU"}
EQ_WORD = {"de": "Erdbeben", "en": "Earthquake", "ru": "Землетрясение"}


def iso_to_ts(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (ValueError, TypeError):
        return None


def _rfc822(ts) -> str:
    if ts is None:
        return ""
    try:
        return format_datetime(datetime.fromtimestamp(float(ts), tz=timezone.utc))
    except (TypeError, ValueError, OSError, OverflowError):
        return ""


def news_items(module: dict) -> list[dict]:
    out = []
    for item in module.get("items") or []:
        ts = item.get("ts")
        if ts is None:
            ts = iso_to_ts(item.get("published"))
        out.append(
            {
                "title": item.get("title") or "",
                "url": item.get("url") or "",
                "source": item.get("source") or "",
                "ts": ts,
                "guid": f"news:{item.get('url') or item.get('title')}",
                "kind": "news",
            }
        )
    return out


def quake_items(module: dict, lang: str) -> list[dict]:
    out = []
    word = EQ_WORD.get(lang) or EQ_WORD["en"]
    for q in module.get("items") or []:
        ts = q.get("time")
        if isinstance(ts, (int, float)):
            ts = ts / 1000.0
        else:
            ts = iso_to_ts(q.get("published"))
        mag = q.get("mag")
        mag_txt = f"{mag:.1f}" if isinstance(mag, (int, float)) else str(mag or "")
        place = q.get("place") or ""
        title = f"{word} M {mag_txt}" + (f" – {place}" if place else "")
        out.append(
            {
                "title": title,
                "url": q.get("url") or "",
                "source": "USGS",
                "ts": ts,
                "guid": f"quake:{q.get('id') or q.get('url')}",
                "kind": "quake",
            }
        )
    return out


def build_rss(
    *,
    title: str,
    link: str,
    description: str,
    lang: str,
    self_url: str,
    items: list[dict],
) -> str:
    now = format_datetime(datetime.now(timezone.utc))
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "<channel>",
        f"<title>{escape(title)}</title>",
        f"<link>{escape(link)}</link>",
        f"<description>{escape(description)}</description>",
        f"<language>{escape(FEED_LANG.get(lang) or FEED_LANG['en'])}</language>",
        f"<lastBuildDate>{now}</lastBuildDate>",
        f'<atom:link href="{escape(self_url)}" rel="self" type="application/rss+xml" />',
        "<generator>WeltAtlas</generator>",
    ]
    clean = [it for it in items if it.get("title") and it.get("url")]
    clean.sort(key=lambda it: it.get("ts") or 0, reverse=True)
    for it in clean[:40]:
        parts.append("<item>")
        parts.append(f"<title>{escape(it['title'])}</title>")
        parts.append(f"<link>{escape(it['url'])}</link>")
        parts.append(f'<guid isPermaLink="false">{escape(it.get("guid") or it["url"])}</guid>')
        if it.get("source"):
            parts.append(f"<category>{escape(it['source'])}</category>")
        date = _rfc822(it.get("ts"))
        if date:
            parts.append(f"<pubDate>{date}</pubDate>")
        parts.append("</item>")
    parts.extend(["</channel>", "</rss>", ""])
    return "\n".join(parts)
