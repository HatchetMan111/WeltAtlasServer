#!/usr/bin/env python3
"""Erzeugt die PWA-Icons für WeltAtlas (Globus-Glyphe in Orange auf Dunkel).

Ausgabe nach app/frontend/public/icons/:
  icon-192.png, icon-512.png, icon-maskable-512.png, apple-touch-icon-180.png,
  favicon-32.png
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "frontend" / "public" / "icons"

BG = (10, 12, 12, 255)
ACCENT = (255, 154, 60, 255)
ACCENT_LIGHT = (255, 177, 92, 255)
INK = (10, 12, 12, 255)


def draw_globe(size: int, radius_frac: float, opaque: bool = True, ring: bool = False) -> Image.Image:
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), BG if opaque else (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    c = s / 2
    r = s * radius_frac

    # Leichter Hof
    halo = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.ellipse([c - r * 1.18, c - r * 1.18, c + r * 1.18, c + r * 1.18], fill=(255, 154, 60, 26))
    img.alpha_composite(halo)

    # Globus
    draw = ImageDraw.Draw(img)
    draw.ellipse([c - r, c - r, c + r, c + r], fill=ACCENT)

    # Gitterlinien dunkel auf den Globus (mit Kreis-Maske, damit nichts übersteht)
    grid = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    lw = max(2, int(r * 0.075))
    for frac in (-0.45, 0.0, 0.45):
        y = c + r * frac
        half = (r * r - (r * frac) ** 2) ** 0.5
        gd.line([(c - half, y), (c + half, y)], fill=INK, width=lw)
    # Meridiane als Ellipsen + Mittelmeridian
    gd.line([(c, c - r), (c, c + r)], fill=INK, width=lw)
    for rx in (r * 0.36, r * 0.7):
        gd.ellipse([c - rx, c - r, c + rx, c + r], outline=INK, width=lw)
    mask = Image.new("L", (s, s), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([c - r + lw, c - r + lw, c + r - lw, c + r - lw], fill=255)
    img.paste(grid, (0, 0), Image.composite(grid.split()[3], Image.new("L", (s, s), 0), mask))

    # Akzent-Punkt (Standort)
    pr = r * 0.13
    px, py = c + r * 0.32, c - r * 0.34
    draw = ImageDraw.Draw(img)
    draw.ellipse([px - pr, py - pr, px + pr, py + pr], fill=BG)
    draw.ellipse([px - pr * 0.55, py - pr * 0.55, px + pr * 0.55, py + pr * 0.55], fill=ACCENT_LIGHT)

    if ring:
        draw.ellipse([c - r * 1.16, c - r * 1.16, c + r * 1.16, c + r * 1.16], outline=(255, 154, 60, 110), width=max(2, int(r * 0.035)))

    return img.resize((size, size), Image.LANCZOS)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("icon-192.png", 192, 0.31, True, False),
        ("icon-512.png", 512, 0.31, True, True),
        ("icon-maskable-512.png", 512, 0.24, True, False),
        ("apple-touch-icon-180.png", 180, 0.31, True, False),
        ("favicon-32.png", 32, 0.36, False, False),
    ]
    for name, size, frac, opaque, ring in jobs:
        img = draw_globe(size, frac, opaque=opaque, ring=ring)
        img.save(OUT / name, "PNG", optimize=True)
        print(f"  {name}: {size}x{size} ({(OUT / name).stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
