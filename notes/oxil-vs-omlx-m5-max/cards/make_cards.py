#!/usr/bin/env python3
"""Render the two X.com result cards (2400x1350 PNG, 16:9) with Pillow only.

  /opt/homebrew/opt/omlx/libexec/bin/python3 -I make_cards.py   # any Python with Pillow
Numbers are the medians from ../results (see ../README.md for how they were derived).
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
S = 2  # supersample: design at 1200x675, render at 2x
W, H = 1200 * S, 675 * S

# Dark mode, default validated palette (slot 1 / slot 2), text in text inks.
SURFACE = "#191919"
PANEL = "#202020"
GRID = "#2e2e2e"
TEXT = "#efefef"
TEXT2 = "#9c9c9c"
OMLX = "#338ced"  # series 1
OXIL = "#e76624"  # series 2

FONT = "/System/Library/Fonts/HelveticaNeue.ttc"


def font(size, bold=False):
    # HelveticaNeue.ttc: index 0 regular, 1 bold
    return ImageFont.truetype(FONT, size * S, index=1 if bold else 0)


CTX = ["1K", "4K", "8K", "16K", "32K"]

CARDS = [
    {
        "file": "card-mistral5-nano.png",
        "title": "Mistral 5 Nano 95B-A7B on M5 Max",
        "subtitle": "oMLX 0.8.7 (MLX build, 8-bit trunk + MXFP4 experts)  vs  oxil v0.1.10 (native FP8 + MXFP4)",
        "hero": "4.4×",
        "hero_note": "faster prefill with oMLX",
        "pp": ([2661, 2751, 3038, 2970, 2954], [639, 615, 683, 671, 645]),
        "tg": ([93.1, 92.1, 86.3, 90.6, 86.6], [81.9, 76.6, 71.6, 71.3, 71.7]),
        "pp_note": "oxil: uncached-token prefill",
    },
    {
        "file": "card-qwen4-dark-frost.png",
        "title": "Qwen4-35B-A3B (Dark-Frost oQ8e-mtp) on M5 Max",
        "subtitle": "Same checkpoint on both servers: oMLX 0.8.7  vs  oxil v0.1.10",
        "hero": "1.5×",
        "hero_note": "faster prefill with oMLX",
        "pp": ([3933, 5414, 5445, 5302, 5181], [2678, 3186, 3657, 3754, 3714]),
        "tg": ([143.0, 144.7, 134.2, 120.9, 144.7], [121.6, 108.3, 105.7, 109.0, 106.3]),
        "pp_note": "cache-hit runs excluded",
    },
]

FOOTER = ("Median of 3 · same HTTP harness for both (oMLX's own benchmark, extracted) · "
          "Code (Python) corpus · MTP on · temp 0 · reasoning low · tg128")
SOURCE = "github.com/x746b/recipes"


def nice_max(v):
    """Axis top and tick: 4-6 ticks on a 1/2/2.5/5 x 10^n step."""
    import math

    for mag in (10 ** k for k in range(0, 6)):
        for step in (1, 2, 2.5, 5):
            tick = step * mag
            top = math.ceil(v * 1.04 / tick) * tick
            if top / tick <= 6:
                return top, tick
    return v, v


def panel(d, x0, y0, w, h, title, note, a, b, unit, fmt):
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=14 * S, fill=PANEL)
    pad = 24 * S
    d.text((x0 + pad, y0 + pad - 4 * S), title, font=font(20, True), fill=TEXT)
    d.text((x0 + pad, y0 + pad + 24 * S), note, font=font(13), fill=TEXT2)

    top, tick = nice_max(max(a + b))
    label_w = 44 * S
    ratio_w = 64 * S
    px0 = x0 + pad + label_w
    px1 = x0 + w - pad - ratio_w
    py0 = y0 + 86 * S
    py1 = y0 + h - 40 * S

    # recessive grid + tick labels (bottom axis)
    t = 0.0
    while t <= top + 1e-9:
        gx = px0 + (px1 - px0) * t / top
        d.line([gx, py0 - 6 * S, gx, py1], fill=GRID, width=1 * S)
        lbl = fmt(t)
        tw = d.textlength(lbl, font=font(12))
        d.text((gx - tw / 2, py1 + 8 * S), lbl, font=font(12), fill=TEXT2)
        t += tick
    ut = d.textlength(unit, font=font(12))
    d.text((px1 + ratio_w - ut, py1 + 8 * S), unit, font=font(12), fill=TEXT2)

    n = len(CTX)
    group_h = (py1 - py0) / n
    bar_h = min(15 * S, group_h * 0.3)
    gap = 2 * S
    for i, (va, vb) in enumerate(zip(a, b)):
        cy = py0 + group_h * (i + 0.5)
        d.text((x0 + pad, cy - 8 * S), CTX[i], font=font(15, True), fill=TEXT2)
        for j, (v, col) in enumerate(((va, OMLX), (vb, OXIL))):
            by0 = cy - bar_h - gap / 2 if j == 0 else cy + gap / 2
            bx1 = px0 + (px1 - px0) * v / top
            r = 4 * S
            d.rounded_rectangle([px0, by0, bx1, by0 + bar_h], radius=r, fill=col)
            d.rectangle([px0, by0, px0 + r, by0 + bar_h], fill=col)  # square at baseline
        ratio = va / vb
        rl = f"{ratio:.1f}×"
        d.text((px1 + 14 * S, cy - 10 * S), rl, font=font(17, True), fill=TEXT)


def card(c):
    img = Image.new("RGB", (W, H), SURFACE)
    d = ImageDraw.Draw(img)
    m = 40 * S

    d.text((m, 30 * S), c["title"], font=font(34, True), fill=TEXT)
    d.text((m, 78 * S), c["subtitle"], font=font(16), fill=TEXT2)

    # hero number, top right
    hf = font(58, True)
    hw = d.textlength(c["hero"], font=hf)
    nw = d.textlength(c["hero_note"], font=font(15))
    right = W - m
    d.text((right - hw, 18 * S), c["hero"], font=hf, fill=TEXT)
    d.text((right - nw, 86 * S), c["hero_note"], font=font(15), fill=TEXT2)

    # legend
    ly = 122 * S
    x = m
    for name, col in (("oMLX 0.8.7", OMLX), ("oxil v0.1.10", OXIL)):
        d.rounded_rectangle([x, ly + 3 * S, x + 16 * S, ly + 19 * S], radius=4 * S, fill=col)
        d.text((x + 24 * S, ly), name, font=font(16, True), fill=TEXT)
        x += 24 * S + d.textlength(name, font=font(16, True)) + 32 * S
    d.text((x, ly + 1 * S), "ratio = oMLX ÷ oxil", font=font(14), fill=TEXT2)

    pw = (W - 2 * m - 24 * S) // 2
    py = 160 * S
    ph = H - py - 78 * S
    panel(d, m, py, pw, ph, "Prefill", c["pp_note"], *c["pp"], "tok/s",
          lambda v: f"{v/1000:.0f}k" if v >= 1000 else f"{v:.0f}")
    panel(d, m + pw + 24 * S, py, pw, ph, "Decode", "single stream, MTP on", *c["tg"], "tok/s",
          lambda v: f"{v:.0f}")

    d.text((m, H - 56 * S), FOOTER, font=font(13), fill=TEXT2)
    sw = d.textlength(SOURCE, font=font(13, True))
    d.text((W - m - sw, H - 34 * S), SOURCE, font=font(13, True), fill=TEXT)
    d.text((m, H - 34 * S), "MacBook Pro M5 Max, 128 GB · 2026-12-20", font=font(13), fill=TEXT2)

    img.save(OUT / c["file"], optimize=True)
    print("wrote", OUT / c["file"])


if __name__ == "__main__":
    for c in CARDS:
        card(c)
