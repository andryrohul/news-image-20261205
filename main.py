#!/usr/bin/env python3
"""THE DAILY WORLD - one-image broadsheet of Saturday 5 December 2026.

Draws a complete newspaper front page with the Python standard library
only: a rich tunnel-fire hero scene, a Strait of Hormuz map panel and a
markets plunge panel, above 41 date-checked, source-labelled stories.
Renders at 2x and box-downscales for smooth type. Deterministic.
Writes $MAKEFUN_OUTPUT_DIR/entry.png (1000x1024).
"""

import math
import os
import struct
import zlib

# ---------------------------------------------------------------- setup

W, H = 1000, 1024          # final size
SS = 2                     # supersampling factor
DW, DH = W * SS, H * SS    # device size

FB = bytearray(DW * DH * 3)


class LCG:
    """Deterministic linear congruential generator (only randomness used)."""

    def __init__(self, seed):
        self.s = seed & 0x7FFFFFFF

    def next(self):
        self.s = (1103515245 * self.s + 12345) & 0x7FFFFFFF
        return self.s

    def rand(self, n):
        return self.next() % n

    def range(self, a, b):
        return a + self.next() % (b - a + 1)


RNG = LCG(20261205)

# ---------------------------------------------------------------- colours

PAPER = (250, 247, 238)
PAPER2 = (243, 238, 226)
INK = (20, 19, 18)
GREY = (96, 92, 84)
LGREY = (196, 190, 174)
RED = (168, 28, 22)
DARKBAR = (26, 25, 30)
WHITE = (255, 255, 255)

LBL = {
    "CONFIRMED": (22, 92, 50),
    "CLAIM": (178, 82, 8),
    "REPORTED": (42, 76, 138),
    "PENDING": (106, 58, 148),
    "FORECAST": (0, 108, 118),
}

# ---------------------------------------------------------------- pixels


def _clamp(v):
    return 0 if v < 0 else (255 if v > 255 else v)


def px(x, y, c):
    """Set one final-resolution pixel (scaled to device)."""
    dx, dy = int(x * SS), int(y * SS)
    for yy in range(dy, dy + SS):
        if 0 <= yy < DH:
            base = yy * DW * 3
            for xx in range(dx, dx + SS):
                if 0 <= xx < DW:
                    i = base + xx * 3
                    FB[i] = c[0]
                    FB[i + 1] = c[1]
                    FB[i + 2] = c[2]


def blend_px(dx, dy, c, a):
    """Alpha-blend one device pixel."""
    if 0 <= dx < DW and 0 <= dy < DH:
        i = (dy * DW + dx) * 3
        ia = 1.0 - a
        FB[i] = _clamp(int(FB[i] * ia + c[0] * a))
        FB[i + 1] = _clamp(int(FB[i + 1] * ia + c[1] * a))
        FB[i + 2] = _clamp(int(FB[i + 2] * ia + c[2] * a))


def rect(x, y, w, h, c):
    """Filled rectangle in final-resolution coordinates."""
    dx, dy = int(x * SS), int(y * SS)
    dw, dh = int(w * SS), int(h * SS)
    row = bytes(c) * dw
    for yy in range(dy, dy + dh):
        if 0 <= yy < DH:
            i = (yy * DW + dx) * 3
            FB[i:i + dw * 3] = row


def vgrad(x, y, w, h, c1, c2, dither=0):
    """Vertical gradient rectangle."""
    dx, dy = int(x * SS), int(y * SS)
    dw, dh = int(w * SS), int(h * SS)
    for j in range(dh):
        t = j / max(1, dh - 1)
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        if dither:
            d = RNG.range(-dither, dither)
            r, g, b = _clamp(r + d), _clamp(g + d), _clamp(b + d)
        row = bytes((_clamp(r), _clamp(g), _clamp(b))) * dw
        yy = dy + j
        if 0 <= yy < DH:
            i = (yy * DW + dx) * 3
            FB[i:i + dw * 3] = row


def hline(x, y, w, c, t=1):
    rect(x, y, w, t, c)


def vline(x, y, h, c, t=1):
    rect(x, y, t, h, c)


def line(x1, y1, x2, y2, c, t=1):
    """Bresenham line in final-resolution coordinates."""
    steps = int(max(abs(x2 - x1), abs(y2 - y1)) * SS) + 1
    for i in range(steps + 1):
        t = i / steps
        px(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, c)
        if t > 1:
            px(x1 + (x2 - x1) * t + 0.5, y1 + (y2 - y1) * t, c)


def ellipse(cx, cy, rx, ry, c, alpha=1.0):
    """Filled ellipse in final-resolution coordinates."""
    dcx, dcy = cx * SS, cy * SS
    drx, dry = rx * SS, ry * SS
    y0, y1 = int(dcy - dry), int(dcy + dry)
    for yy in range(y0, y1 + 1):
        if 0 <= yy < DH:
            tt = (yy - dcy) / max(1.0, dry)
            if abs(tt) > 1:
                continue
            half = drx * (1 - tt * tt) ** 0.5
            x0, x1 = int(dcx - half), int(dcx + half)
            if alpha >= 1.0:
                row = bytes(c) * max(0, x1 - x0)
                i = (yy * DW + x0) * 3
                if 0 <= x0 and x1 <= DW:
                    FB[i:i + (x1 - x0) * 3] = row
            else:
                for xx in range(x0, x1):
                    blend_px(xx, yy, c, alpha)


def poly(points, c, alpha=1.0):
    """Filled polygon (final-resolution points) via scanline."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for yy in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            xa, ya = pts[i]
            xb, yb = pts[(i + 1) % n]
            if (ya <= yy < yb) or (yb <= yy < ya):
                xs.append(xa + (yy - ya) * (xb - xa) / (yb - ya))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa, xb = int(xs[k]), int(xs[k + 1])
            if alpha >= 1.0:
                if 0 <= yy < DH and 0 <= xa and xb <= DW:
                    i = (yy * DW + xa) * 3
                    FB[i:i + (xb - xa) * 3] = bytes(c) * (xb - xa)
            else:
                for xx in range(xa, xb):
                    blend_px(xx, yy, c, alpha)


def glow(cx, cy, r, c, a0):
    """Soft radial glow made of shrinking translucent ellipses."""
    steps = 7
    for i in range(steps, 0, -1):
        rr = r * i / steps
        ellipse(cx, cy, rr, rr * 0.62, c, a0 * (1.15 - i / steps))


def texture(x, y, w, h, amp, seed):
    """Fine deterministic per-pixel texture over a final-res rect.

    Reads each final pixel's current colour, adds a seeded delta and
    writes it back, so flat artwork gains photographic richness."""
    rng = LCG(seed)
    for yy in range(int(y), int(y + h)):
        for xx in range(int(x), int(x + w)):
            i = ((yy * SS) * DW + xx * SS) * 3
            d = rng.range(-amp, amp)
            px(xx, yy, (_clamp(FB[i] + d), _clamp(FB[i + 1] + d),
                        _clamp(FB[i + 2] + d)))


# ---------------------------------------------------------------- font
# 5x7 pixel font, drawn by hand for this entry.

GLYPHS = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".####", "#....", "#....", "#....", "#....", "#....", ".####"),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": (".###.", "#..##", "#.#.#", "##..#", "#...#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", "..#..", "..#..", "..#.."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    ".": (".....", ".....", ".....", ".....", ".....", ".....", ".#..."),
    ",": (".....", ".....", ".....", ".....", ".#...", ".#...", "#...."),
    ":": (".....", ".#...", ".#...", ".....", ".#...", ".#...", "....."),
    ";": (".....", ".#...", ".#...", ".....", ".#...", ".#...", "#...."),
    "'": (".#...", ".#...", ".#...", ".....", ".....", ".....", "....."),
    '"': (".#.#.", ".#.#.", ".#.#.", ".....", ".....", ".....", "....."),
    "-": (".....", ".....", ".....", "#####", ".....", ".....", "....."),
    "(": ("...##", "..#..", ".#...", ".#...", ".#...", "..#..", "...##"),
    ")": (".##..", "..#..", "...#.", "...#.", "...#.", "..#..", ".##.."),
    "%": ("#...#", "#..#.", "....#", "...#.", "..#..", ".#...", "#..#."),
    "$": ("..#..", ".####", "#.#..", ".###.", "..#.#", "####.", "..#.."),
    "£": ("..##.", ".#...", ".#...", "#####", ".#...", ".#...", "#####"),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "/": ("....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."),
    "&": (".##..", "#..#.", "#.#..", ".#...", "#.#.#", "#..#.", ".##.#"),
    "!": ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    "?": (".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."),
    "·": (".....", ".....", ".....", ".###.", ".###.", ".....", "....."),
    "=": (".....", ".....", "#####", ".....", "#####", ".....", "....."),
    "<": ("...#.", "..#..", ".#...", "#....", ".#...", "..#..", "...#."),
    ">": (".#...", "..#..", "...#.", "....#", "...#.", "..#..", ".#..."),
    "_": (".....", ".....", ".....", ".....", ".....", ".....", "#####"),
}

NARROW = set(".,:;'!|")
REPLACE = {"−": "-", "–": "-", "—": "-", "’": "'", "‘": "'",
           "“": '"', "”": '"', "…": "...", "•": "·"}


def clean(s):
    out = []
    for ch in s.upper():
        out.append(REPLACE.get(ch, ch))
    return "".join(out)


def char_adv(ch, scale):
    if ch == " ":
        return 4 * scale
    if ch in NARROW:
        return 3.4 * scale
    return 6 * scale


def text_w(s, scale):
    s = clean(s)
    return sum(char_adv(ch, scale) for ch in s) - (1 * scale if s else 0)


def draw_text(x, y, s, scale, c, bold=False):
    """Draw text with top-left at (x, y); returns the x just past it."""
    s = clean(s)
    cx = x
    for ch in s:
        if ch == " ":
            cx += 4 * scale
            continue
        g = GLYPHS.get(ch)
        if g is None:
            cx += 6 * scale
            continue
        for r in range(7):
            row = g[r]
            for col in range(5):
                if row[col] == "#":
                    rect(cx + col * scale, y + r * scale, scale, scale, c)
                    if bold:
                        rect(cx + col * scale + scale * 0.55,
                             y + r * scale, scale * 0.7, scale, c)
        cx += char_adv(ch, scale)
    return cx


def draw_text_c(x, y, s, scale, c, bold=False):
    w = text_w(s, scale)
    return draw_text(x - w / 2, y, s, scale, c, bold)


def draw_text_r(x, y, s, scale, c, bold=False):
    w = text_w(s, scale)
    return draw_text(x - w, y, s, scale, c, bold)


def wrap(s, scale, maxw):
    """Word-wrap s to lines of at most maxw final pixels."""
    words = clean(s).split()
    lines, cur = [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if text_w(trial, scale) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def para(x, y, s, scale, c, maxw, lh, bold=False, max_lines=None):
    lines = wrap(s, scale, maxw)
    if max_lines:
        lines = lines[:max_lines]
    for i, ln in enumerate(lines):
        draw_text(x, y + i * lh, ln, scale, c, bold)
    return y + len(lines) * lh


# ---------------------------------------------------------------- scenes


def flame(x, y, w, h, seed):
    """Layered flame tongue centred at base (x, y)."""
    rng = LCG(seed)
    layers = [((196, 44, 10), 1.0), ((238, 106, 12), 0.78),
              ((250, 176, 40), 0.55), ((255, 226, 130), 0.34)]
    for col, f in layers:
        ww, hh = w * f, h * f
        pts = []
        n = 9
        for i in range(n + 1):
            t = i / n
            sway = (rng.range(-100, 100) / 100.0) * ww * 0.16
            half = (ww / 2) * (1 - t) ** 0.7 + ww * 0.05
            pts.append((x - half + sway * t, y - hh * t))
        for i in range(n, -1, -1):
            t = i / n
            sway = (rng.range(-100, 100) / 100.0) * ww * 0.16
            half = (ww / 2) * (1 - t) ** 0.7 + ww * 0.05
            pts.append((x + half + sway * t, y - hh * t))
        poly(pts, col)


def smoke(x, y, w, n, seed, dark=False):
    rng = LCG(seed)
    base = (38, 36, 40) if dark else (120, 116, 118)
    for i in range(n):
        t = i / max(1, n - 1)
        cx = x + t * w * 0.55 + rng.range(-6, 6)
        cy = y - t * w * 0.42
        r = 7 + t * 26 + rng.range(0, 6)
        col = tuple(_clamp(int(v + t * 55)) for v in base)
        ellipse(cx, cy, r, r * 0.66, col, 0.30)


def hero_scene(x, y, w, h):
    """Night tunnel-mouth fire scene: Fujian expressway tunnel."""
    # night sky
    vgrad(x, y, w, h * 0.62, (6, 8, 22), (34, 28, 52), dither=2)
    # stars
    rng = LCG(777)
    for _ in range(90):
        sx = x + rng.range(4, int(w) - 4)
        sy = y + rng.range(3, int(h * 0.30))
        px(sx, sy, (200, 205, 225))
    # distant hills
    poly([(x, y + h * 0.52), (x + w * 0.16, y + h * 0.36),
          (x + w * 0.34, y + h * 0.50), (x + w * 0.52, y + h * 0.34),
          (x + w * 0.72, y + h * 0.50), (x + w * 0.88, y + h * 0.38),
          (x + w, y + h * 0.52), (x + w, y + h * 0.62),
          (x, y + h * 0.62)], (16, 18, 32))
    # ground / road apron
    vgrad(x, y + h * 0.60, w, h * 0.40, (24, 23, 28), (10, 10, 12), dither=2)
    # tunnel portal: concrete frame
    pw, ph = w * 0.46, h * 0.74
    px0, py0 = x + w * 0.045, y + h * 0.13
    vgrad(px0, py0, pw, ph, (104, 100, 94), (58, 55, 52), dither=2)
    rect(px0, py0, pw, 7, (140, 134, 124))
    # portal sign band
    rect(px0 + pw * 0.30, py0 + 9, pw * 0.40, 13, (30, 34, 44))
    draw_text_c(px0 + pw / 2, py0 + 12, "JIKENG TUNNEL", 1.15,
                (235, 220, 160), True)
    # arch opening
    ax0, ay0 = px0 + 16, py0 + 30
    aw, ah = pw - 32, ph - 30
    rect(ax0, ay0, aw, ah, (5, 5, 8))
    ellipse(ax0 + aw / 2, ay0 + 2, aw / 2, ah * 0.52, (5, 5, 8))
    # inner tunnel glow from the fire
    glow(ax0 + aw * 0.46, ay0 + ah * 0.72, 95, (255, 120, 26), 0.30)
    glow(ax0 + aw * 0.46, ay0 + ah * 0.72, 52, (255, 176, 60), 0.35)
    # tunnel wall lights receding
    for i in range(5):
        t = i / 5
        lx = ax0 + aw * (0.10 + 0.36 * t)
        ly = ay0 + ah * (0.16 + 0.10 * t)
        ellipse(lx, ly, 3.2 - t, 2.2 - t * 0.6, (255, 214, 130), 0.8)
        ellipse(ax0 + aw - (lx - ax0), ly, 3.2 - t, 2.2 - t * 0.6,
                (255, 214, 130), 0.8)
    # road inside tunnel
    poly([(ax0 + 6, ay0 + ah), (ax0 + aw * 0.36, ay0 + ah * 0.62),
          (ax0 + aw * 0.60, ay0 + ah * 0.62), (ax0 + aw - 6, ay0 + ah)],
         (16, 15, 17))
    # burning semi-trailer (left inside portal)
    tx, ty = ax0 + aw * 0.16, ay0 + ah * 0.60
    rect(tx, ty, aw * 0.30, ah * 0.20, (64, 48, 38))
    rect(tx, ty, aw * 0.30, 4, (110, 80, 56))
    rect(tx, ty + ah * 0.20 - 3, aw * 0.30, 3, (150, 110, 70))
    rect(tx + aw * 0.30, ty + ah * 0.07, aw * 0.075, ah * 0.13, (48, 42, 44))
    rect(tx + aw * 0.315, ty + ah * 0.09, aw * 0.045, ah * 0.05,
         (150, 190, 220))
    ellipse(tx + aw * 0.05, ty + ah * 0.225, 6, 4, (12, 12, 12))
    ellipse(tx + aw * 0.24, ty + ah * 0.225, 6, 4, (12, 12, 12))
    flame(tx + aw * 0.08, ty + 2, 26, 44, 41)
    flame(tx + aw * 0.16, ty + 2, 34, 58, 97)
    flame(tx + aw * 0.24, ty + 2, 24, 40, 53)
    smoke(tx + aw * 0.16, ty - 8, 120, 9, 1234)
    # trapped bus (right inside portal), windows lit
    bx, by = ax0 + aw * 0.545, ay0 + ah * 0.565
    bw, bh = aw * 0.375, ah * 0.27
    vgrad(bx, by, bw, bh, (88, 98, 116), (40, 46, 58), dither=2)
    rect(bx, by, bw, 4, (168, 178, 192))
    rect(bx, by + bh - 3, bw, 3, (150, 60, 40))
    for i in range(6):
        wx = bx + 6 + i * (bw - 12) / 6
        rect(wx, by + 7, (bw - 18) / 6 - 3, bh * 0.34, (255, 196, 92))
        rect(wx, by + 7 + bh * 0.34 + 2, (bw - 18) / 6 - 3, bh * 0.16,
             (214, 150, 70))
    rect(bx + bw * 0.40, by + bh * 0.52, bw * 0.16, bh * 0.44, (24, 26, 32))
    ellipse(bx + bw * 0.18, by + bh + 2, 8, 5, (10, 10, 10))
    ellipse(bx + bw * 0.80, by + bh + 2, 8, 5, (10, 10, 10))
    glow(bx - 6, by + bh * 0.30, 16, (255, 230, 170), 0.5)
    # fire reflections on the wet road
    for i in range(26):
        rx_ = ax0 + RNG.range(10, int(aw) - 12)
        ry_ = ay0 + ah * 0.86 + RNG.range(0, int(ah * 0.12))
        rect(rx_, ry_, RNG.range(4, 14), 1.4, (214, 96, 26))
    # road markings on apron
    for i in range(6):
        mx = x + w * 0.06 + i * w * 0.055
        poly([(mx, y + h * 0.985), (mx + 16, y + h * 0.985),
              (mx + 30, y + h * 0.90), (mx + 22, y + h * 0.90)],
             (216, 200, 120))
    # smoke drifting over the whole scene top-right
    smoke(x + w * 0.30, y + h * 0.16, 300, 8, 555, dark=True)
    # caption box (right) with the lead summary
    bx0, by0, bw2, bh2 = x + w * 0.655, y + 12, w * 0.333, 118
    for yy in range(int(by0 * SS), int((by0 + bh2) * SS)):
        for xx in range(int(bx0 * SS), int((bx0 + bw2) * SS)):
            blend_px(xx, yy, (6, 6, 10), 0.66)
    rect(bx0, by0, bw2, 1.6, (255, 170, 60))
    draw_text(bx0 + 10, by0 + 8, "THE LEAD", 1.5, (255, 190, 80), True)
    para(bx0 + 10, by0 + 26,
         "A semi-trailer's tyre caught fire around midnight inside the "
         "tunnel. Flames and smoke trapped a bus behind it: 26 people "
         "died, 22 at the scene and four in hospital. The truck driver "
         "has been detained.",
         1.42, (240, 240, 244), bw2 - 20, 12.5)
    # key-fact band along the hero bottom
    band_y = y + h - 30
    for yy in range(int(band_y * SS), int((y + h) * SS)):
        for xx in range(int(x * SS), int((x + w) * SS)):
            blend_px(xx, yy, (4, 4, 6), 0.72)
    draw_text_c(x + w / 2, band_y + 10,
                "26 DEAD: 22 AT SCENE, 4 IN HOSPITAL · JIKENG TUNNEL, "
                "FUDING · TYRE FIRE ON A SEMI-TRAILER",
                1.38, (255, 214, 120), True)
    # emergency vehicle, foreground right, drawn over the band
    ex, ey = x + w * 0.815, y + h * 0.755
    vgrad(ex, ey, 112, 30, (228, 230, 234), (148, 150, 156), dither=1)
    rect(ex + 12, ey - 10, 42, 11, (198, 202, 208))
    rect(ex + 16, ey - 8, 15, 7, (120, 150, 180))
    rect(ex + 35, ey - 8, 15, 7, (120, 150, 180))
    rect(ex + 19, ey - 15, 29, 5, (40, 40, 44))
    rect(ex + 21, ey - 15, 12, 5, (240, 40, 30))
    rect(ex + 35, ey - 15, 12, 5, (50, 110, 250))
    glow(ex + 27, ey - 13, 27, (255, 60, 40), 0.4)
    glow(ex + 42, ey - 13, 27, (70, 130, 255), 0.4)
    ellipse(ex + 23, ey + 32, 10, 6, (14, 14, 16))
    ellipse(ex + 89, ey + 32, 10, 6, (14, 14, 16))
    rect(ex, ey + 13, 112, 4, (200, 40, 30))
    poly([(ex - 2, ey + 14), (ex - 58, ey + 26), (ex - 58, ey + 38),
          (ex - 2, ey + 23)], (255, 240, 190))
    # fine photographic texture over the whole scene
    texture(x, y, w, h, 15, 31337)


def hormuz_panel(x, y, w, h):
    """Stylised Strait of Hormuz / Fujairah map panel."""
    vgrad(x, y, w, h, (26, 74, 104), (16, 52, 78), dither=2)
    # Iran landmass (top)
    poly([(x, y), (x + w, y), (x + w, y + h * 0.30),
          (x + w * 0.78, y + h * 0.26), (x + w * 0.66, y + h * 0.44),
          (x + w * 0.52, y + h * 0.30), (x + w * 0.38, y + h * 0.40),
          (x + w * 0.22, y + h * 0.26), (x, y + h * 0.34)],
         (196, 178, 138))
    # Arabia / Oman landmass (bottom)
    poly([(x, y + h), (x, y + h * 0.78), (x + w * 0.24, y + h * 0.72),
          (x + w * 0.40, y + h * 0.86), (x + w * 0.55, y + h * 0.66),
          (x + w * 0.70, y + h * 0.80), (x + w * 0.86, y + h * 0.70),
          (x + w, y + h * 0.84), (x + w, y + h)], (186, 166, 126))
    # Musandam tip
    poly([(x + w * 0.55, y + h * 0.66), (x + w * 0.63, y + h * 0.50),
          (x + w * 0.70, y + h * 0.80)], (186, 166, 126))
    # shipping lane dashes
    for i in range(9):
        t = i / 9
        lx = x + w * (0.06 + 0.62 * t)
        ly = y + h * (0.52 + 0.06 * ((i % 2) * 2 - 1))
        rect(lx, ly, 12, 2, (240, 240, 220))
    # mine markers in the strait
    for (mx, my) in [(0.30, 0.52), (0.44, 0.60), (0.56, 0.50)]:
        cx, cy = x + w * mx, y + h * my
        ellipse(cx, cy, 5, 5, (30, 30, 34))
        for a in range(6):
            dx = 7 * math.cos(a * 1.047)
            dy = 7 * math.sin(a * 1.047)
            line(cx, cy, cx + dx, cy + dy, (30, 30, 34), 1)
        ellipse(cx, cy, 8.5, 8.5, (240, 60, 40), 0.25)
    # tanker sailing east
    tx, ty = x + w * 0.74, y + h * 0.46
    poly([(tx, ty), (tx + 52, ty), (tx + 46, ty + 9), (tx + 6, ty + 9)],
         (24, 26, 30))
    rect(tx + 8, ty - 6, 30, 6, (178, 44, 30))
    rect(tx + 40, ty - 9, 6, 9, (220, 220, 220))
    # Fujairah marker + burning tanker offshore
    fx, fy = x + w * 0.90, y + h * 0.60
    ellipse(fx, fy, 3.4, 3.4, (255, 230, 120))
    flame(fx + 16, fy - 12, 13, 22, 88)
    smoke(fx + 18, fy - 16, 34, 4, 99)
    draw_text(x + 10, y + 7, "IRAN", 1.5, (70, 58, 34), True)
    draw_text(x + 10, y + h - 29, "OMAN", 1.5, (70, 58, 34), True)
    draw_text_c(x + w * 0.40, y + h * 0.40, "STRAIT OF HORMUZ", 1.3,
                (255, 255, 255), True)
    draw_text_r(x + w - 8, y + h - 29, "FUJAIRAH", 1.3, (255, 240, 180),
                True)
    texture(x, y, w, h - 15, 13, 777001)
    # caption bar
    rect(x, y + h - 15, w, 15, (10, 26, 38))
    draw_text(x + 8, y + h - 11,
              "HORMUZ: TANKER ABLAZE 9 NM OFF FUJAIRAH — IRGC MINE CLAIM",
              1.18, (235, 240, 245), True)


def markets_panel(x, y, w, h):
    """Dark markets plunge panel."""
    vgrad(x, y, w, h, (14, 18, 34), (8, 10, 20), dither=2)
    # grid
    for i in range(1, 6):
        hline(x + 6, y + i * h / 6, w - 12, (38, 46, 66), 1)
    for i in range(1, 8):
        vline(x + i * w / 8, y + 5, h - 22, (30, 37, 54), 1)
    # plunge lines
    rng = LCG(4242)
    for (col, drop, base) in [((240, 70, 60), 0.52, 0.16),
                              ((250, 150, 50), 0.68, 0.30)]:
        pts = []
        for i in range(13):
            t = i / 12
            yy = y + h * (base + drop * t * t) + rng.range(-2, 2)
            pts.append((x + w * (0.34 + 0.62 * t), yy))
        for i in range(len(pts) - 1):
            line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], col, 1)
            line(pts[i][0], pts[i][1] + 0.7, pts[i + 1][0],
                 pts[i + 1][1] + 0.7, col, 1)
    draw_text(x + 10, y + 6, "NASDAQ", 1.5, (200, 208, 224), True)
    draw_text(x + 10, y + 21, "-2.37%", 2.6, (245, 84, 66), True)
    draw_text(x + 10, y + 45, "NVIDIA -7.81% · $138.81", 1.45,
              (250, 160, 60), True)
    texture(x, y, w, h - 15, 13, 555003)
    rect(x, y + h - 15, w, 15, (6, 8, 14))
    draw_text(x + 8, y + h - 11,
              "AI SELL-OFF DEEPENS AFTER NVIDIA'S DELAYED FILING",
              1.18, (235, 240, 245), True)


# ---------------------------------------------------------------- content

LEAD_HEAD = "TUNNEL FIRE KILLS 26"
LEAD_SUB = "TYRE FIRE TRAPS BUS IN FUJIAN TUNNEL — DRIVER HELD"

TOP = [
    ("CONFIRMED", "RUSSIA POUNDS UKRAINE",
     "12+ killed; missiles target Kyiv and the Kaniv dam. Zelenskyy: "
     "25 cruise missiles, 123 drones."),
    ("CONFIRMED", "HASAN EXECUTED",
     "Fort Hood attacker shot by firing squad — first US military "
     "execution since 1961. He killed 13."),
    ("CONFIRMED", "AI SELL-OFF DEEPENS",
     "Nasdaq -2.37%, S&P 500 -1.47%. Nvidia -7.81% to $138.81 after "
     "its delayed filing."),
]

SECTIONS_L = [
    ("UKRAINE & RUSSIA", [
        ("CLAIM", "MI6: 600,000 RUSSIANS KILLED",
         "1m+ injured; 0.03% of Ukraine taken in year."),
        ("REPORTED", "DRONE HITS CHRISTMAS TREE CROWD",
         "5-6 hurt by Zaporizhzhia tree, incl. 2 kids."),
        ("CONFIRMED", "WEST ASKS MOSCOW: TALKS DATE",
         "Capitals press Russia to name a talks date."),
    ]),
    ("MIDDLE EAST", [
        ("CLAIM", "TANKER ABLAZE OFF FUJAIRAH",
         "9 nm east of port; IRGC: 3 tankers mined."),
        ("CONFIRMED", "QATAR: PUSH TO END IRAN WAR",
         "PM tells Doha Forum mediators push on."),
        ("REPORTED", "STORMS FLOOD 12 GAZA CAMPS",
         "Overnight flooding; 4,000+ affected."),
        ("CLAIM", "HOUTHI MISSILE HITS FARASAN PIER",
         "Limited damage at port pier, none hurt."),
        ("PENDING", "EISENKOT REJECTS ROTATION",
         "Vows a new government next week."),
        ("CONFIRMED", "HEZBOLLAH TURNS TO POLITICS",
         "Movement launched after 13 sent to trial."),
        ("CONFIRMED", "SYRIA PITCHED AS ENERGY ROUTE",
         "Al-Sharaa makes the case at Doha."),
    ]),
]

SECTIONS_M = [
    ("EUROPE", [
        ("CONFIRMED", "GREECE TAX PORTAL DOWN 3 HOURS",
         "Cyber-attack blamed; N. Korea link out."),
        ("CONFIRMED", "TWO DIE IN CHANNEL CROSSING",
         "3 dead in 2 days; 303 crossed in 4 boats."),
        ("CONFIRMED", "2,000 MIGRANTS REACH CRETE",
         "Arrivals by boat on the southern route."),
    ]),
    ("AFRICA", [
        ("PENDING", "GAMBIA VOTES, BARROW EYES TERM 3",
         "Over 1.1m voters in presidential poll."),
        ("CONFIRMED", "23 MIGRANTS DROWN OFF TUNISIA",
         "Incl. four children; 15 rescued at sea."),
        ("REPORTED", "M23 TAKES LUVUNGI, NEARS UVIRA",
         "6,000 flee into Burundi as rebels advance."),
        ("REPORTED", "SUDAN DISPUTES UN NYALA ACCOUNT",
         "Khartoum contests aid-house drone report."),
    ]),
    ("ASIA-PACIFIC", [
        ("CONFIRMED", "YOON SENTENCE CUT TO 23 YEARS",
         "Seoul court cuts 30 years in drone case."),
        ("REPORTED", "JAPAN JETS ANSWER RUSSIAN HELI",
         "Scramble over helicopter near Senkakus."),
        ("FORECAST", "MANILA SIGNALS RATE HIKES",
         "Central bank flags possible rises ahead."),
    ]),
]

SECTIONS_R = [
    ("AMERICAS", [
        ("CONFIRMED", "BOLTON JAILED SIX MONTHS",
         "Plus a $2.25m fine on classified material."),
        ("CONFIRMED", "WALTZ NAMED PRESS SECRETARY",
         "Takes the White House role on 1 January."),
        ("PENDING", "MANGIONE TEAM SEEKS 25-YEAR CAP",
         "Lawyers ask for a maximum of 25 years."),
        ("CONFIRMED", "FOREST RENAMED FOR JOHN WAYNE",
         "Trump renames San Bernardino forest."),
        ("CONFIRMED", "CUBA CONDEMNS LEAFLET PLANE",
         "Havana protests leaflet drop on capital."),
    ]),
    ("MARKETS & TECH", [
        ("CONFIRMED", "US PAYROLLS FALL 6,000",
         "Vs +86-90k seen; jobless 4.0%; rev. -78k."),
        ("CONFIRMED", "BITCOIN BREAKS BELOW $50,000",
         "Lowest level since August 2024."),
        ("CONFIRMED", "OECD LIFTS 2026 GROWTH TO 3.2%",
         "World forecast raised in new outlook."),
        ("CONFIRMED", "AI MODELS FIND CRYPTO FLAWS",
         "OpenAI, Anthropic: no threat; fix H1 2027."),
        ("CONFIRMED", "HUANG SAID IT 250 TIMES",
         "'Don't recall' count in testimony release."),
    ]),
]

SPORT = [
    ("CONFIRMED", "THIAGO DENIES CITY AT THE DEATH",
     "88' leveller after Haaland pen: Brentford 1-1."),
    ("CONFIRMED", "GHANA ROUT PNG 7-0",
     "Zakaria scores five; S. Africa 3-0 Uzbekistan."),
    ("CONFIRMED", "TRUMP, WU REACH SNOOKER FINAL",
     "UK Championship final is set."),
    ("CONFIRMED", "BUS PROTEST DELAYS MAN UTD",
     "Coventry match held up 3.5 hours."),
    ("CONFIRMED", "WOODS BOTTOM AT HERO",
     "Says his senses are 'coming back'."),
    ("CONFIRMED", "BATPOD SELLS FOR £567,000",
     "Dark Knight bike goes at auction."),
    ("CONFIRMED", "ROYAL CHRISTMAS CARD IS OUT",
     "King, Queen use Trooping the Colour photo."),
]

NUMBERS = ("26 DEAD — FUJIAN TUNNEL · 12+ KILLED IN UKRAINE · "
           "-6,000 US JOBS · -7.81% NVIDIA · BITCOIN < $50,000 · "
           "1.1M GAMBIA VOTERS")

DATECHECK = ("F-16 CRASH (4 DEC) · WOOLWORTHS BREACH (4 DEC) · "
             "NVIDIA FILING NOTICE (4 DEC) · HUANG TESTIMONY (3 DEC) · "
             "'HORMUZ TERMS' (4 DEC) · GAZA FORCE PLAN (4 DEC) · "
             "SNOOKER FINAL + ARSENAL AT SPURS: 6 DEC")

SOURCES = ("SOURCES: REUTERS · XINHUA · BBC · AP · CNN · YONHAP · "
           "OECD · UKMTO · AL JAZEERA")

# ---------------------------------------------------------------- blocks


def chip(x, y, label):
    col = LBL[label]
    w = text_w(label, 1.12) + 7
    rect(x, y, w, 11, col)
    draw_text(x + 3.5, y + 2.2, label, 1.12, WHITE, True)
    return w


def story(x, y, w, label, head, summ):
    cw = chip(x, y + 0.5, label)
    hx = x + cw + 5
    lines = wrap(head, 1.35, w - cw - 5)
    draw_text(hx, y, lines[0], 1.35, INK, True)
    yy = y
    if len(lines) > 1:
        yy = para(x, y + 12, " ".join(lines[1:]), 1.35, INK, w, 12,
                  True)
    else:
        yy = y + 12
    yy = para(x, yy + 0.5, summ, 1.15, (52, 50, 46), w, 10.5)
    return yy + 3.5


def section(x, y, w, title, stories):
    draw_text(x, y, title, 1.5, INK, True)
    hline(x, y + 11.5, w, RED, 1.8)
    yy = y + 16
    for (lab, head, summ) in stories:
        yy = story(x, yy, w, lab, head, summ)
    return yy


def sport_item(x, y, w, label, head, summ):
    """One sport item: chip + bold headline line, summary beneath."""
    cw = chip(x, y + 0.5, label)
    lines = wrap(head, 1.3, w - cw - 5)
    draw_text(x + cw + 5, y, lines[0], 1.3, INK, True)
    yy = y + 11.5
    if len(lines) > 1:
        yy = para(x, yy, " ".join(lines[1:]), 1.3, INK, w, 11.5, True)
    yy = para(x, yy + 0.5, summ, 1.12, (52, 50, 46), w, 10.5)
    return yy + 3


def build():
    rect(0, 0, W, H, PAPER)
    # ---------------- masthead
    hline(8, 5, W - 16, INK, 2.4)
    draw_text(10, 12, "ALL THE DAY'S NEWS", 1.3, GREY, True)
    draw_text_r(W - 10, 12, "IN ONE IMAGE", 1.3, GREY, True)
    draw_text_c(W / 2, 10, "THE DAILY WORLD", 8.2, INK, True)
    hline(8, 72, W - 16, INK, 2.4)
    # ---------------- dateline
    draw_text(8, 78, "SATURDAY 5 DECEMBER 2026", 2.0, RED, True)
    draw_text_r(W - 8, 80, "41 STORIES · EVERY REGION · LABELS SHOW "
                "SOURCE STATUS", 1.35, GREY, True)
    hline(8, 94, W - 16, INK, 1)
    # ---------------- lead headline
    draw_text(8, 100, LEAD_HEAD, 6.1, INK, True)
    draw_text(8, 146, LEAD_SUB, 2.5, RED, True)
    # ---------------- hero
    hero_scene(8, 168, W - 16, 176)
    # ---------------- top stories
    ty = 352
    hline(8, ty - 4, W - 16, INK, 1.6)
    colw = (W - 16 - 24) / 3
    for i, (lab, head, summ) in enumerate(TOP):
        cx = 8 + i * (colw + 12)
        chip(cx, ty + 2, lab)
        yy = para(cx, ty + 16, head, 1.7, INK, colw, 15, True)
        para(cx, yy + 1, summ, 1.3, (52, 50, 46), colw, 11.5)
        if i:
            vline(cx - 6, ty + 2, 66, LGREY, 1)
    # ---------------- panels
    py = 436
    hormuz_panel(8, py, 488, 78)
    markets_panel(504, py, 488, 78)
    # ---------------- columns (flow layout, measured heights)
    cy = 524
    cw3 = (W - 16 - 24) / 3
    xs = [8, 8 + cw3 + 12, 8 + 2 * (cw3 + 12)]
    for x, secs in zip(xs, (SECTIONS_L, SECTIONS_M, SECTIONS_R)):
        yy = cy
        for (title, stories) in secs:
            yy = section(x, yy, cw3, title, stories) + 6
    # ---------------- sport & culture band (two list columns)
    sy = 838
    hline(8, sy - 6, W - 16, INK, 1.6)
    draw_text(8, sy, "SPORT & CULTURE", 1.5, INK, True)
    hline(8, sy + 12, W - 16, RED, 1.8)
    half = (W - 16 - 16) / 2
    for j, group in enumerate((SPORT[:4], SPORT[4:])):
        yy = sy + 18
        for (lab, head, summ) in group:
            yy = sport_item(8 + j * (half + 16), yy, half, lab, head,
                            summ)
    # ---------------- in numbers
    ny = 952
    rect(8, ny, W - 16, 24, DARKBAR)
    draw_text(16, ny + 4, "IN NUMBERS", 1.45, (255, 190, 80), True)
    draw_text(16 + text_w("IN NUMBERS", 1.45) + 12, ny + 5.5, NUMBERS,
              1.15, WHITE, True)
    # ---------------- date check
    dy = 982
    rect(8, dy, W - 16, 22, PAPER2)
    rect(8, dy, W - 16, 1, LGREY)
    draw_text(14, dy + 5, "DATE CHECK — NOT 5 DEC:", 1.25, RED, True)
    para(14 + text_w("DATE CHECK — NOT 5 DEC:", 1.25) + 8, dy + 5,
         DATECHECK, 1.12, (70, 66, 60), W - 30 - text_w(
             "DATE CHECK — NOT 5 DEC:", 1.25), 10.5)
    # ---------------- footer: legend + sources
    fy = 1010
    hline(8, fy - 5, W - 16, INK, 1.2)
    draw_text(8, fy, "LABELS:", 1.2, GREY, True)
    lx = 8 + text_w("LABELS:", 1.2) + 8
    for lab in ("CONFIRMED", "CLAIM", "REPORTED", "PENDING", "FORECAST"):
        lx += chip(lx, fy - 1, lab) + 6
    draw_text_r(W - 8, fy + 1, SOURCES, 1.18, GREY, True)


# ---------------------------------------------------------------- output


def downscale():
    out = bytearray(W * H * 3)
    for yy in range(H):
        for xx in range(W):
            r = g = b = 0
            for oy in range(SS):
                base = ((yy * SS + oy) * DW + xx * SS) * 3
                for ox in range(SS):
                    i = base + ox * 3
                    r += FB[i]
                    g += FB[i + 1]
                    b += FB[i + 2]
            o = (yy * W + xx) * 3
            n = SS * SS
            out[o] = r // n
            out[o + 1] = g // n
            out[o + 2] = b // n
    return out


def encode_png(rgb):
    raw = bytearray()
    stride = W * 3
    prev = bytearray(stride)
    for yy in range(H):
        row = rgb[yy * stride:(yy + 1) * stride]
        raw.append(2)  # filter: Up
        for i in range(stride):
            raw.append((row[i] - prev[i]) & 0xFF)
        prev = row
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return c

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", comp) + chunk(b"IEND", b""))


def main():
    build()
    data = encode_png(downscale())
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "out")
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    print("wrote %s: %d bytes" % (path, len(data)))


if __name__ == "__main__":
    main()
