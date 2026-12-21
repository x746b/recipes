#!/usr/bin/env python3
"""Render the result cards for the Muse Glimmer oMLX vs Splash note (2400x1350 PNG, 16:9), Pillow only.

  /opt/homebrew/opt/omlx/libexec/bin/python3 -I make_cards.py   # any Python with Pillow
Same style as ../../oxil-vs-omlx-m5-max/cards/make_cards.py. Numbers come from ../README.md and ../results/.
"""

import math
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
MUTED = "#555555"  # non-highlighted bars (same entity, de-emphasised)
OMLX = "#338ced"   # series 1
SPLASH = "#e76624"  # series 2
INT4 = "#00a888"    # series 3 (aqua, dark slot 3)
FONT = "/System/Library/Fonts/HelveticaNeue.ttc"
SOURCE = "github.com/x746b/recipes"
MACHINE = "MacBook Pro M5 Max, 128 GB · oMLX 0.8.7 · Splash 1.9.0 · 2026-12-21"
CTX = ["1K", "4K", "8K", "16K", "32K"]


def font(size, bold=False):
    return ImageFont.truetype(FONT, size * S, index=1 if bold else 0)


def nice_max(v):
    """Axis top and tick: 4-6 ticks on a 1/2/2.5/5 x 10^n step."""
    for mag in (10 ** k for k in range(-1, 6)):
        for step in (1, 2, 2.5, 5):
            tick = step * mag
            top = math.ceil(v * 1.04 / tick) * tick
            if top / tick <= 6:
                return top, tick
    return v, v


def bar(d, x0, y0, x1, h, col):
    """Horizontal bar: 4px rounded data end, square at the baseline."""
    r = 4 * S
    if x1 - x0 < 2 * r:
        x1 = x0 + 2 * r
    d.rounded_rectangle([x0, y0, x1, y0 + h], radius=r, fill=col)
    d.rectangle([x0, y0, x0 + r, y0 + h], fill=col)


def axis(d, px0, px1, py0, py1, top, tick, fmt, unit, unit_x):
    t = 0.0
    while t <= top + 1e-9:
        gx = px0 + (px1 - px0) * t / top
        d.line([gx, py0 - 6 * S, gx, py1], fill=GRID, width=1 * S)
        lbl = fmt(t)
        tw = d.textlength(lbl, font=font(12))
        d.text((gx - tw / 2, py1 + 8 * S), lbl, font=font(12), fill=TEXT2)
        t += tick
    ut = d.textlength(unit, font=font(12))
    d.text((unit_x - ut, py1 + 8 * S), unit, font=font(12), fill=TEXT2)


def panel_box(d, x0, y0, w, h, title, note):
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=14 * S, fill=PANEL)
    pad = 24 * S
    d.text((x0 + pad, y0 + pad - 4 * S), title, font=font(20, True), fill=TEXT)
    d.text((x0 + pad, y0 + pad + 24 * S), note, font=font(13), fill=TEXT2)
    return pad


def paired_panel(d, x0, y0, w, h, title, note, rows, a, b, unit, fmt, ratio_of=None):
    """Two bars per row (a = oMLX, b = Splash) and a ratio column b / a."""
    pad = panel_box(d, x0, y0, w, h, title, note)
    top, tick = nice_max(max(a + b))
    label_w, ratio_w = 44 * S, 64 * S
    px0, px1 = x0 + pad + label_w, x0 + w - pad - ratio_w
    py0, py1 = y0 + 86 * S, y0 + h - 40 * S
    axis(d, px0, px1, py0, py1, top, tick, fmt, unit, px1 + ratio_w)
    group_h = (py1 - py0) / len(rows)
    bar_h, gap = min(15 * S, group_h * 0.3), 2 * S
    for i, (va, vb) in enumerate(zip(a, b)):
        cy = py0 + group_h * (i + 0.5)
        d.text((x0 + pad, cy - 8 * S), rows[i], font=font(15, True), fill=TEXT2)
        bar(d, px0, cy - bar_h - gap / 2, px0 + (px1 - px0) * va / top, bar_h, OMLX)
        bar(d, px0, cy + gap / 2, px0 + (px1 - px0) * vb / top, bar_h, SPLASH)
        d.text((px1 + 14 * S, cy - 10 * S), f"{vb / va:.1f}×", font=font(17, True), fill=TEXT)


def header(d, title, subtitle, hero, hero_note):
    m = 40 * S
    d.text((m, 30 * S), title, font=font(34, True), fill=TEXT)
    d.text((m, 78 * S), subtitle, font=font(16), fill=TEXT2)
    hf = font(58, True)
    right = W - m
    d.text((right - d.textlength(hero, font=hf), 18 * S), hero, font=hf, fill=TEXT)
    d.text((right - d.textlength(hero_note, font=font(15)), 86 * S), hero_note, font=font(15), fill=TEXT2)


def legend(d, items, extra=None):
    m, ly, x = 40 * S, 122 * S, 40 * S
    for name, col in items:
        d.rounded_rectangle([x, ly + 3 * S, x + 16 * S, ly + 19 * S], radius=4 * S, fill=col)
        d.text((x + 24 * S, ly), name, font=font(16, True), fill=TEXT)
        x += 24 * S + d.textlength(name, font=font(16, True)) + 32 * S
    if extra:
        d.text((x, ly + 1 * S), extra, font=font(14), fill=TEXT2)


def footer(d, line):
    m = 40 * S
    d.text((m, H - 56 * S), line, font=font(13), fill=TEXT2)
    d.text((m, H - 34 * S), MACHINE, font=font(13), fill=TEXT2)
    sw = d.textlength(SOURCE, font=font(13, True))
    d.text((W - m - sw, H - 34 * S), SOURCE, font=font(13, True), fill=TEXT)


def two_panels():
    m = 40 * S
    pw = (W - 2 * m - 24 * S) // 2
    py = 160 * S
    return m, m + pw + 24 * S, py, pw, H - py - 78 * S


# --- card 1: oMLX (stock) vs Splash ---------------------------------------------------------------
def card_vs():
    img = Image.new("RGB", (W, H), SURFACE)
    d = ImageDraw.Draw(img)
    header(d, "Muse Glimmer 1.5 30B oQ8e on M5 Max",
           "Same checkpoint + same DFlash2 drafter (BF16): oMLX 0.8.7 (stock settings)  vs  Splash 1.9.0",
           "1.8×", "faster decode with Splash")
    legend(d, [("oMLX 0.8.7", OMLX), ("Splash 1.9.0", SPLASH)], "ratio = Splash ÷ oMLX")
    xl, xr, py, pw, ph = two_panels()
    paired_panel(d, xl, py, pw, ph, "Prefill", "Splash splits part of each FFN onto the Neural Engine",
                 CTX, [842, 824, 841, 837, 796], [932, 1045, 1028, 1043, 994], "tok/s",
                 lambda v: f"{v/1000:g}k" if v >= 1000 else f"{v:.0f}")
    paired_panel(d, xr, py, pw, ph, "Decode",
                 "tokens/cycle 2.31 vs 3.83 · ms/cycle 82 vs 68 (8+1 vs 16 verify, BF16 vs int8 KV)",
                 CTX, [32.2, 34.0, 26.7, 24.8, 24.0], [58.8, 51.0, 50.5, 46.9, 44.4], "tok/s",
                 lambda v: f"{v:.0f}")
    footer(d, "Median of 3 · same HTTP harness for both (oMLX's own benchmark, extracted) · chat requests, "
              "Code (Python) corpus · temp 0 · reasoning low · tg128")
    img.save(OUT / "card-omlx-vs-splash.png", optimize=True)
    print("wrote card-omlx-vs-splash.png")


# --- card 2: what tuning oMLX does (and doesn't) ------------------------------------------------
def card_tuning():
    img = Image.new("RGB", (W, H), SURFACE)
    d = ImageDraw.Draw(img)
    header(d, "Tuning oMLX 0.8.7 for Muse Glimmer 1.5 30B",
           "oQ8e + DFlash2 drafter (BF16) · tuned = full-block verification + affine8 KV cache",
           "+38%", "code continuation at 8K (1 run) · chat replies ±0")
    legend(d, [("oMLX stock", MUTED), ("oMLX tuned", OMLX), ("Splash", SPLASH)], "ratio = tuned ÷ stock")
    xl, xr, py, pw, ph = two_panels()

    # left: stock vs tuned by workload
    rows = [("Chat reply, 8K", "HTTP harness, median of 3", 26.7, 25.8),
            ("Code continuation, 8K", "oMLX GUI benchmark, 1 run", 56.5, 78.1),
            ("Code continuation, 16K", "oMLX GUI benchmark, 1 run", 68.0, 86.2)]
    pad = panel_box(d, xl, py, pw, ph, "Decode by workload", "tok/s · full verification pays off only when the drafter is mostly right")
    top, tick = nice_max(max(max(r[2], r[3]) for r in rows))
    ratio_w = 64 * S
    px0, px1 = xl + pad, xl + pw - pad - ratio_w
    py0, py1 = py + 92 * S, py + ph - 40 * S
    axis(d, px0, px1, py0, py1, top, tick, lambda v: f"{v:.0f}", "tok/s", px1 + ratio_w)
    gh = (py1 - py0) / len(rows)
    bh, gap = 18 * S, 2 * S
    for i, (name, note, a, b) in enumerate(rows):
        y = py0 + gh * i + 8 * S
        d.text((px0, y), name, font=font(15, True), fill=TEXT)
        nx = px0 + d.textlength(name, font=font(15, True)) + 10 * S
        d.text((nx, y + 2 * S), note, font=font(13), fill=TEXT2)
        by = y + 30 * S
        bar(d, px0, by, px0 + (px1 - px0) * a / top, bh, MUTED)
        bar(d, px0, by + bh + gap, px0 + (px1 - px0) * b / top, bh, OMLX)
        r = b / a
        lbl = "±0" if abs(r - 1) < 0.05 else f"{r:.2f}×"
        d.text((px1 + 14 * S, by + bh - 10 * S), lbl, font=font(17, True), fill=TEXT)

    # right: why, chat decode cycles (stock vs tuned vs Splash)
    pad = panel_box(d, xr, py, pw, ph, "Why it doesn't help chat", "chat replies, HTTP harness · a cycle = draft + verify")
    sub = [("tokens per cycle (higher is better)", [("oMLX stock", 2.31, MUTED), ("oMLX tuned", 2.29, OMLX), ("Splash", 3.83, SPLASH)], lambda v: f"{v:.2f}"),
           ("ms per cycle (lower is better)", [("oMLX stock", 81.9, MUTED), ("oMLX tuned", 89.8, OMLX), ("Splash", 68.4, SPLASH)], lambda v: f"{v:.0f} ms")]
    sy0 = py + 92 * S
    sh = (py + ph - 30 * S - sy0) / 2
    for k, (label, srows, fmt) in enumerate(sub):
        y = sy0 + sh * k + (14 * S if k else 0)
        d.text((xr + pad, y), label, font=font(15, True), fill=TEXT2)
        top = max(v for _, v, _ in srows) * 1.08
        bx0, bx1 = xr + pad + 110 * S, xr + pw - pad - 70 * S
        rh = (sh - 40 * S) / len(srows)
        for i, (name, v, col) in enumerate(srows):
            cy = y + 34 * S + rh * (i + 0.5)
            d.text((xr + pad, cy - 9 * S), name, font=font(14, col == OMLX), fill=TEXT if col != MUTED else TEXT2)
            bar(d, bx0, cy - 9 * S, bx0 + (bx1 - bx0) * v / top, 18 * S, col)
            d.text((bx1 + 10 * S, cy - 10 * S), fmt(v), font=font(16, True), fill=TEXT)
    footer(d, "On prose ~55% of drafts are accepted, so checking all 9 positions costs time without adding tokens · "
              "oMLX caps verification at 8 drafts + 1; Splash checks 16")
    img.save(OUT / "card-omlx-tuning.png", optimize=True)
    print("wrote card-omlx-tuning.png")


# --- card 3: what to expect, and the settings ---------------------------------------------------
def card_final():
    img = Image.new("RGB", (W, H), SURFACE)
    d = ImageDraw.Draw(img)
    header(d, "Muse Glimmer 1.5 30B oQ8e in oMLX: final setup",
           "Decode speed depends on what the model writes: the drafter loves copied code, struggles with new prose",
           "39–65", "tok/s on agentic tool calls (mycli)")
    xl, xr, py, pw, ph = two_panels()
    py -= 34 * S
    ph += 34 * S

    # left: range bars by workload
    ranges = [("HTTP harness: chat reply to pasted code", 23, 38),
              ("mycli: text replies", 25, 34),
              ("mycli: tool calls (edits, file writes)", 39, 65),
              ("oMLX GUI bench: raw code continuation", 39, 86)]
    pad = panel_box(d, xl, py, pw, ph, "Decode speed by workload", "tuned oMLX, DFlash2 on · range over prompt lengths / requests")
    top, tick = nice_max(90)
    px0, px1 = xl + pad, xl + pw - pad
    py0, py1 = py + 96 * S, py + ph - 40 * S
    axis(d, px0, px1, py0, py1, top, tick, lambda v: f"{v:.0f}", "", px1)
    d.text((px1 - d.textlength("tok/s", font=font(12)), py0 - 26 * S), "tok/s", font=font(12), fill=TEXT2)
    gh = (py1 - py0) / len(ranges)
    for i, (name, lo, hi) in enumerate(ranges):
        cy = py0 + gh * (i + 0.5)
        d.text((px0, cy - 30 * S), name, font=font(14, True), fill=TEXT)
        x0, x1 = px0 + (px1 - px0) * lo / top, px0 + (px1 - px0) * hi / top
        d.rounded_rectangle([x0, cy - 2 * S, x1, cy + 16 * S], radius=4 * S, fill=OMLX)
        lt = f"{lo}"
        d.text((x0 - d.textlength(lt, font=font(14)) - 8 * S, cy - 1 * S), lt, font=font(14), fill=TEXT2)
        d.text((x1 + 8 * S, cy - 1 * S), f"{hi}", font=font(14), fill=TEXT2)

    # right: settings
    pad = panel_box(d, xr, py, pw, ph, "Settings to keep", "per-model, via oMLX's admin API (the GUI can't pick this drafter)")
    lines = [("dflash_enabled", "true"),
             ("dflash_draft_model", "…/drafters/Muse-Glimmer-1.5-30B-assistant"),
             ("dflash_draft_quant_enabled", "false   (BF16 drafter)"),
             ("dflash_verify_mode", "\"dflash\"   (full block: helps code, not prose)"),
             ("turboquant_kv_scheme", "\"affine8\"   (8-bit KV)")]
    y = py + 100 * S
    for k, v in lines:
        d.text((xr + pad, y), k, font=font(15, True), fill=TEXT)
        d.text((xr + pad, y + 22 * S), v, font=font(15), fill=TEXT if "(" not in v else TEXT2)
        y += 56 * S
    facts = ["~38 GB loaded · prefill ~0.85–1.1k tok/s",
             "drafter = 2% of a cycle: 4-bit saves memory, not time",
             "BF16 release + same drafter: 32 tok/s · oQ8e: 58 (short code prompt)"]
    y += 10 * S
    for f in facts:
        d.text((xr + pad, y), "· " + f, font=font(14), fill=TEXT2)
        y += 24 * S
    footer(d, "Harness: oMLX's external benchmark over HTTP · mycli figures from ~/.omlx/logs/server.log · "
              "GUI: oMLX in-process benchmark (no chat template, repeated corpus)")
    img.save(OUT / "card-final-setup.png", optimize=True)
    print("wrote card-final-setup.png")


# --- card 4: combined, Splash's results (oMLX stock / Splash oQ8e / Splash INT4) -----------------
def tri_panel(d, x0, y0, w, h, title, note, rows, series, unit, fmt, ratio=True):
    """Three bars per row; optional ratio column = last series / first series."""
    pad = panel_box(d, x0, y0, w, h, title, note)
    top, tick = nice_max(max(max(s) for s in series))
    label_w, ratio_w = 44 * S, (64 * S if ratio else 8 * S)
    px0, px1 = x0 + pad + label_w, x0 + w - pad - ratio_w
    py0, py1 = y0 + 86 * S, y0 + h - 40 * S
    axis(d, px0, px1, py0, py1, top, tick, fmt, unit, px1 + ratio_w)
    gh = (py1 - py0) / len(rows)
    bh, gap = min(12 * S, gh * 0.24), 2 * S
    cols = (OMLX, SPLASH, INT4)
    for i, row in enumerate(rows):
        cy = py0 + gh * (i + 0.5)
        d.text((x0 + pad, cy - 8 * S), row, font=font(15, True), fill=TEXT2)
        y = cy - (3 * bh + 2 * gap) / 2
        for k in range(3):
            bar(d, px0, y, px0 + (px1 - px0) * series[k][i] / top, bh, cols[k])
            y += bh + gap
        if ratio:
            d.text((px1 + 14 * S, cy - 10 * S), f"{series[2][i] / series[0][i]:.1f}×", font=font(17, True), fill=TEXT)


def card_combined():
    img = Image.new("RGB", (W, H), SURFACE)
    d = ImageDraw.Draw(img)
    header(d, "Muse Glimmer 1.5 30B on M5 Max: Splash 1.9.0 delivers",
           "Same HTTP chat harness, same DFlash2 drafter (BF16) · oMLX 0.8.7 vs Splash 1.9.0",
           "2.6×", "faster decode at 8K: Splash + INT4 vs oMLX")
    legend(d, [("oMLX 0.8.7 · oQ8e", OMLX), ("Splash 1.9.0 · oQ8e", SPLASH), ("Splash 1.9.0 · official INT4 QAD", INT4)],
           "ratio = Splash INT4 ÷ oMLX")
    m = 40 * S
    py = 160 * S
    ph = H - py - 78 * S
    lw = int((W - 2 * m - 24 * S) * 0.56)
    rw = W - 2 * m - 24 * S - lw
    tri_panel(d, m, py, lw, ph, "Decode, single request", "tok/s · median of 3 · Splash verifies 16 drafts per cycle, oMLX 8 + 1",
              CTX, [[32.2, 34.0, 26.7, 24.8, 24.0], [58.8, 51.0, 50.5, 46.9, 44.4], [71.8, 70.4, 69.6, 67.0, 63.6]],
              "tok/s", lambda v: f"{v:.0f}")

    # right column: batch + memory (small) and the oMLX tune-up box
    xr = m + lw + 24 * S
    top_h = int(ph * 0.62)
    pad = panel_box(d, xr, py, rw, top_h, "Batch & memory", "total decode tok/s · peak GPU memory, GB")
    groups = [("2× batch", [32.2, 76.3, 100.4], lambda v: f"{v:.0f}"),
              ("4× batch", [51.8, 91.8, 107.9], lambda v: f"{v:.0f}"),
              ("memory", [38.9, 39.3, 23.1], lambda v: f"{v:.0f} GB")]
    gy0 = py + 80 * S
    gh = (top_h - 92 * S) / len(groups)
    for g, (name, vals, fmt) in enumerate(groups):
        y = gy0 + gh * g
        d.text((xr + pad, y + 14 * S), name, font=font(14, True), fill=TEXT2)
        bx0, bx1 = xr + pad + 96 * S, xr + rw - pad - 66 * S
        topv = max(vals) * 1.05
        for k, (v, col) in enumerate(zip(vals, (OMLX, SPLASH, INT4))):
            by = y + 4 * S + k * 14 * S
            bar(d, bx0, by, bx0 + (bx1 - bx0) * v / topv, 11 * S, col)
            d.text((bx1 + 8 * S, by - 3 * S), fmt(v), font=font(12, True), fill=TEXT)

    ty = py + top_h + 16 * S
    th = ph - top_h - 16 * S
    pad = panel_box(d, xr, ty, rw, th, "On oMLX 0.8.7? Tune for code work", "per-model settings via the admin API")
    tips = ["dflash_verify_mode: \"dflash\"  +  turboquant_kv_scheme: \"affine8\"",
            "code continuation +38% at 8K (GUI bench, 1 run) · chat replies ±0",
            "the 8+1 verify cap stays: the main gap to Splash"]
    y = ty + 76 * S
    for k, t in enumerate(tips):
        d.text((xr + pad, y), t, font=font(14, k == 0), fill=TEXT if k == 0 else TEXT2)
        y += 23 * S

    footer(d, "INT4 = Meta's official QAD W4A8 checkpoint (Meta: −2.0% avg accuracy vs BF16), served by Splash as-is · "
              "oQ8e = 8-bit oMLX quant of the BF16 release")
    img.save(OUT / "card-splash-combined.png", optimize=True)
    print("wrote card-splash-combined.png")


if __name__ == "__main__":
    card_vs()
    card_tuning()
    card_final()
    card_combined()
