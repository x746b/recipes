#!/usr/bin/env python3
"""Render the bench card for the Hy4.1-flash-DERISKED recipe (2400x1350 PNG, 16:9), Pillow only.

  /opt/homebrew/opt/omlx/libexec/bin/python3 -I make_cards.py   # any Python with Pillow
Same style as ../../../notes/glimmer-omlx-vs-splash-m5-max/cards/make_cards.py. Numbers come from ../README.md.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
S = 2  # design at 1200x675, render at 2x
W, H = 1200 * S, 675 * S
M = 40 * S
GAP = 20 * S

SURFACE, PANEL, GRID = "#191919", "#202020", "#2e2e2e"
TEXT, TEXT2, BLUE = "#efefef", "#9c9c9c", "#338ced"
FONT = "/System/Library/Fonts/HelveticaNeue.ttc"

CTX = ["1K", "4K", "8K", "16K", "32K"]
PREFILL = [724.1, 1160.8, 1286.9, 1292.8, 1294.7]
DECODE = [51.4, 49.8, 52.5, 65.4, 51.9]
TILES = [("87–89 GiB", "peak GPU memory"),
         ("37 GiB", "Engram tables left on SSD"),
         ("1.4 s", "to first token at 1K (25 s at 32K)"),
         ("52 min", "to quantize from BF16")]


def font(size, bold=False):
    return ImageFont.truetype(FONT, size * S, index=1 if bold else 0)


def right(d, x, y, text, f, fill):
    d.text((x - d.textlength(text, font=f), y), text, font=f, fill=fill)


def bar(d, x0, y0, x1, h):
    """Horizontal bar: 4px rounded data end, square at the baseline."""
    x0, y0, x1, h = (round(v) for v in (x0, y0, x1, h))
    r = 4 * S
    d.rounded_rectangle([x0, y0, x1, y0 + h], radius=r, fill=BLUE)
    d.rectangle([x0, y0, x0 + r, y0 + h], fill=BLUE)


def panel(d, x0, y0, w, h, title, note, vals, top, tick, fmt):
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=14 * S, fill=PANEL)
    pad = 24 * S
    d.text((x0 + pad, y0 + 18 * S), title, font=font(20, True), fill=TEXT)
    d.text((x0 + pad, y0 + 45 * S), note, font=font(13), fill=TEXT2)
    px0, px1 = x0 + pad + 44 * S, x0 + w - pad - 62 * S
    py0, py1 = y0 + 78 * S, y0 + h - 36 * S
    for t in range(0, top + 1, tick):
        gx = px0 + (px1 - px0) * t / top
        d.line([gx, py0, gx, py1], fill=GRID, width=S)
        lbl = f"{t:,}"
        d.text((gx - d.textlength(lbl, font=font(12)) / 2, py1 + 8 * S), lbl, font=font(12), fill=TEXT2)
    right(d, x0 + w - pad, py1 + 8 * S, "tok/s", font(12), TEXT2)
    gh, bh = (py1 - py0) / len(vals), 20 * S
    for i, v in enumerate(vals):
        cy = py0 + gh * (i + 0.5)
        d.text((x0 + pad, cy), CTX[i], font=font(15, True), fill=TEXT2, anchor="lm")
        bar(d, px0, cy - bh / 2, px0 + (px1 - px0) * v / top, bh)
        d.text((x0 + w - pad, cy), fmt(v), font=font(17, True), fill=TEXT, anchor="rm")


def main():
    img = Image.new("RGB", (W, H), SURFACE)
    d = ImageDraw.Draw(img)
    d.text((M, 30 * S), "Hy4.1-flash-DERISKED 220B on M5 Max", font=font(34, True), fill=TEXT)
    d.text((M, 78 * S), "oQ4e, text only, 132 GB on disk · DFly2.1 drafter in BF16 · Engram tables on SSD",
           font=font(16), fill=TEXT2)
    right(d, W - M, 18 * S, "50–65", font(58, True), TEXT)
    right(d, W - M, 86 * S, "tok/s generation", font(15), TEXT2)

    ty, th = 122 * S, 78 * S
    tw = (W - 2 * M - 3 * GAP) / 4
    for i, (value, label) in enumerate(TILES):
        x = M + i * (tw + GAP)
        d.rounded_rectangle([x, ty, x + tw, ty + th], radius=14 * S, fill=PANEL)
        d.text((x + 20 * S, ty + 12 * S), value, font=font(26, True), fill=TEXT)
        d.text((x + 20 * S, ty + 49 * S), label, font=font(13), fill=TEXT2)

    py = ty + th + GAP
    ph, pw = H - py - 72 * S, (W - 2 * M - GAP) / 2
    panel(d, M, py, pw, ph, "Prefill", "by prompt length · flat from 8K to 32K",
          PREFILL, 1500, 500, lambda v: f"{v:,.0f}")
    panel(d, M + pw + GAP, py, pw, ph, "Decode", "single request · Lightning MTP on · 71–84% of drafts accepted",
          DECODE, 80, 20, lambda v: f"{v:.1f}")

    d.text((M, H - 54 * S), "oMLX bench, Code (Python), 128 output tokens · oMLX 0.8.9 + PRs #7000 and #7038",
           font=font(13), fill=TEXT2)
    d.text((M, H - 33 * S), "Apple M5 Max (40-core GPU), 128 GB · 2026-12-25", font=font(13), fill=TEXT2)
    right(d, W - M, H - 33 * S, "github.com/x746b/recipes", font(13, True), TEXT)
    img.save(OUT / "card-hy41-flash.png", optimize=True)


if __name__ == "__main__":
    main()
