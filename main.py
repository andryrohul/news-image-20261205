#!/usr/bin/env python3
"""THE DAILY WORLD - Saturday 5 December 2026 in one image.

A one-page newspaper drawn entirely in code: Python standard library
only, its own PNG encoder, its own 5x7 bitmap type, rendered at twice
size and box-downscaled for smooth edges.  Deterministic: the only
chance in the picture comes from one seeded LCG, so two runs write
the same bytes.
"""

import os
import struct
import zlib
from math import cos, pi, sin, sqrt

# ---------------------------------------------------------------- canvas

W, H = 1000, 1024          # final image size
SS = 2                     # supersampling factor
RW, RH = W * SS, H * SS    # render size
BUF = bytearray(RW * RH * 3)


def R(v):
    """Final-image coordinate -> render coordinate."""
    return int(round(v * SS))


class LCG:
    """One seeded generator for every speck of texture in the picture."""

    def __init__(self, seed):
        self.s = seed & 0x7FFFFFFF

    def next(self):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return self.s

    def frac(self):
        return self.next() / 2147483648.0

    def span(self, a, b):
        return a + (b - a) * self.frac()


RNG = LCG(20261205)


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else v


def mix(c1, c2, t):
    return (clamp(int(c1[0] + (c2[0] - c1[0]) * t)),
            clamp(int(c1[1] + (c2[1] - c1[1]) * t)),
            clamp(int(c1[2] + (c2[2] - c1[2]) * t)))


def put(x, y, c):
    """One render pixel, clipped."""
    if 0 <= x < RW and 0 <= y < RH:
        i = (y * RW + x) * 3
        BUF[i] = c[0]
        BUF[i + 1] = c[1]
        BUF[i + 2] = c[2]


def blend(x, y, c, a):
    """One render pixel blended over what is there (a in 0..255)."""
    if 0 <= x < RW and 0 <= y < RH:
        i = (y * RW + x) * 3
        ia = 255 - a
        BUF[i] = (BUF[i] * ia + c[0] * a) // 255
        BUF[i + 1] = (BUF[i + 1] * ia + c[1] * a) // 255
        BUF[i + 2] = (BUF[i + 2] * ia + c[2] * a) // 255


def rect(x, y, w, h, c):
    """Solid rectangle in final coordinates."""
    x0, y0 = R(x), R(y)
    x1, y1 = R(x + w), R(y + h)
    if x1 <= 0 or y1 <= 0 or x0 >= RW or y0 >= RH:
        return
    x0 = max(0, x0)
    y0 = max(0, y0)
    x1 = min(RW, x1)
    y1 = min(RH, y1)
    row = bytes(c) * (x1 - x0)
    n = len(row)
    for yy in range(y0, y1):
        i = (yy * RW + x0) * 3
        BUF[i:i + n] = row


def vgrad(x, y, w, h, stops):
    """Vertical gradient; stops are (position 0..1, colour)."""
    x0, x1 = R(x), R(x + w)
    y0, y1 = R(y), R(y + h)
    x0 = max(0, x0)
    x1 = min(RW, x1)
    if x1 <= x0:
        return
    span = max(1, y1 - y0)
    for yy in range(max(0, y0), min(RH, y1)):
        t = (yy - y0) / span
        c = stops[-1][1]
        for k in range(len(stops) - 1):
            p0, c0 = stops[k]
            p1, c1 = stops[k + 1]
            if p0 <= t <= p1:
                c = mix(c0, c1, (t - p0) / max(1e-6, p1 - p0))
                break
        row = bytes(c) * (x1 - x0)
        i = (yy * RW + x0) * 3
        BUF[i:i + len(row)] = row


def fill_ellipse(cx, cy, rx, ry, c):
    """Solid ellipse in final coordinates."""
    x0, x1 = R(cx - rx), R(cx + rx)
    y0, y1 = R(cy - ry), R(cy + ry)
    rcx, rcy = R(cx), R(cy)
    rrx, rry = max(1, R(rx)), max(1, R(ry))
    for yy in range(max(0, y0), min(RH, y1)):
        dy = (yy - rcy) / rry
        hw = int(rrx * sqrt(max(0.0, 1.0 - dy * dy)))
        xa = max(0, rcx - hw)
        xb = min(RW, rcx + hw)
        if xb > xa:
            row = bytes(c) * (xb - xa)
            i = (yy * RW + xa) * 3
            BUF[i:i + len(row)] = row


def blend_ellipse(cx, cy, rx, ry, c, a):
    """Translucent ellipse in final coordinates."""
    x0, x1 = R(cx - rx), R(cx + rx)
    y0, y1 = R(cy - ry), R(cy + ry)
    rcx, rcy = R(cx), R(cy)
    rrx, rry = max(1, R(rx)), max(1, R(ry))
    for yy in range(max(0, y0), min(RH, y1)):
        dy = (yy - rcy) / rry
        hw = int(rrx * sqrt(max(0.0, 1.0 - dy * dy)))
        for xx in range(max(0, rcx - hw), min(RW, rcx + hw)):
            blend(xx, yy, c, a)


def fill_poly(pts, c):
    """Scanline polygon fill; pts are final coordinates."""
    rp = [(R(px), R(py)) for px, py in pts]
    ys = [p[1] for p in rp]
    y0, y1 = max(0, min(ys)), min(RH, max(ys))
    n = len(rp)
    for yy in range(y0, y1):
        xs = []
        for k in range(n):
            ax, ay = rp[k]
            bx, by = rp[(k + 1) % n]
            if ay == by:
                continue
            if (ay <= yy < by) or (by <= yy < ay):
                xs.append(ax + (yy - ay) * (bx - ax) / (by - ay))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa = max(0, int(xs[k]))
            xb = min(RW, int(xs[k + 1]))
            if xb > xa:
                row = bytes(c) * (xb - xa)
                i = (yy * RW + xa) * 3
                BUF[i:i + len(row)] = row


def blend_poly(pts, c, a):
    """Translucent polygon; pts are final coordinates."""
    rp = [(R(px), R(py)) for px, py in pts]
    ys = [p[1] for p in rp]
    y0, y1 = max(0, min(ys)), min(RH, max(ys))
    n = len(rp)
    for yy in range(y0, y1):
        xs = []
        for k in range(n):
            ax, ay = rp[k]
            bx, by = rp[(k + 1) % n]
            if ay == by:
                continue
            if (ay <= yy < by) or (by <= yy < ay):
                xs.append(ax + (yy - ay) * (bx - ax) / (by - ay))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            for xx in range(max(0, int(xs[k])), min(RW, int(xs[k + 1]))):
                blend(xx, yy, c, a)


def line(x1, y1, x2, y2, c, wdt=1.0):
    """Thick line in final coordinates."""
    ax, ay, bx, by = R(x1), R(y1), R(x2), R(y2)
    steps = max(abs(bx - ax), abs(by - ay), 1)
    rad = max(1, R(wdt) // 2)
    for k in range(steps + 1):
        t = k / steps
        cx = int(ax + (bx - ax) * t)
        cy = int(ay + (by - ay) * t)
        for dy in range(-rad, rad + 1):
            for dx in range(-rad, rad + 1):
                if dx * dx + dy * dy <= rad * rad + 1:
                    put(cx + dx, cy + dy, c)


def speckle(x, y, w, h, count, colours, seed, size=1.0):
    """Deterministic grit over a rectangle, in final coordinates."""
    g = LCG(seed)
    x0, y0 = R(x), R(y)
    rw, rh = R(w), R(h)
    sz = max(1, R(size))
    for _ in range(count):
        xx = x0 + g.next() % max(1, rw)
        yy = y0 + g.next() % max(1, rh)
        c = colours[g.next() % len(colours)]
        for dy in range(sz):
            for dx in range(sz):
                put(xx + dx, yy + dy, c)


def grain(x, y, w, h, amp, seed):
    """Fine per-pixel brightness noise over a rectangle."""
    g = LCG(seed)
    x0, y0 = R(x), R(y)
    x1, y1 = R(x + w), R(y + h)
    for yy in range(max(0, y0), min(RH, y1)):
        base = yy * RW * 3
        for xx in range(max(0, x0), min(RW, x1)):
            d = (g.next() % (2 * amp + 1)) - amp
            i = base + xx * 3
            BUF[i] = clamp(BUF[i] + d)
            BUF[i + 1] = clamp(BUF[i + 1] + d)
            BUF[i + 2] = clamp(BUF[i + 2] + d)


# ------------------------------------------------------------------- type
# A hand-drawn 5x7 bitmap face.  Every glyph is seven rows of five bits.

FONT = {
    'A': (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    'B': ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    'C': (".####", "#....", "#....", "#....", "#....", "#....", ".####"),
    'D': ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    'E': ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    'F': ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    'G': (".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."),
    'H': ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    'I': (".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    'J': ("..###", "...#.", "...#.", "...#.", "...#.", "#...#", ".###."),
    'K': ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    'L': ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    'M': ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    'N': ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    'O': (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    'P': ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    'Q': (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    'R': ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    'S': (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    'T': ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    'U': ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    'V': ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    'W': ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    'X': ("#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"),
    'Y': ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    'Z': ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    '0': (".###.", "#..##", "#.#.#", "#.#.#", "##..#", "#...#", ".###."),
    '1': ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    '2': (".###.", "#...#", "....#", "..##.", ".#...", "#....", "#####"),
    '3': ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    '4': ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    '5': ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    '6': (".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    '7': ("#####", "....#", "...#.", "..#..", "..#..", "..#..", "..#.."),
    '8': (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    '9': (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    ' ': (".....", ".....", ".....", ".....", ".....", ".....", "....."),
    '.': (".....", ".....", ".....", ".....", ".....", ".##..", ".##.."),
    ',': (".....", ".....", ".....", ".....", ".##..", ".##..", ".#..."),
    '-': (".....", ".....", ".....", "#####", ".....", ".....", "....."),
    "'": ("..#..", "..#..", ".#...", ".....", ".....", ".....", "....."),
    ':': (".....", ".##..", ".##..", ".....", ".##..", ".##..", "....."),
    ';': (".....", ".##..", ".##..", ".....", ".##..", ".##..", ".#..."),
    '!': ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    '?': (".###.", "#...#", "....#", "...##", "..#..", ".....", "..#.."),
    '%': ("##..#", "##.#.", "....#", "...#.", "..#..", ".#.##", "#..##"),
    '$': ("..#..", ".####", "#.#..", ".###.", "..#.#", "####.", "..#.."),
    '£': ("..##.", ".#...", "#....", "####.", "#....", "#....", "#####"),
    '+': (".....", "..#..", "..#..", ".###.", "..#..", "..#..", "....."),
    '/': ("....#", "....#", "...#.", "..#..", "..#..", ".#...", "#...."),
    '(': ("...##", "..#..", ".#...", "#....", "#....", "..#..", "...##"),
    ')': ("##...", "..#..", "...#.", "....#", "....#", "...#.", "##..."),
    '&': (".##..", "#..#.", "#.#..", ".#...", ".#.##", "#..#.", ".##.#"),
    '·': (".....", ".....", ".....", ".##..", ".##..", ".....", "....."),
    '<': ("...#.", "..#..", ".#...", "#....", ".#...", "..#..", "...#."),
    '>': (".#...", "..#..", "...#.", "....#", "...#.", "..#..", ".#..."),
    '"': (".#.#.", ".#.#.", ".....", ".....", ".....", ".....", "....."),
}


def text_w(s, u, spacing=1.0):
    """Width of a string at glyph-unit u (final coordinates)."""
    if not s:
        return 0
    return (len(s) * (5 + spacing) - spacing) * u


def draw_text(x, y, s, u, c, bold=False, spacing=1.0):
    """Draw text with its top-left at (x, y); unit u in final px."""
    s = s.upper()
    cx = x
    extra = max(1, R(u) // 3) if bold else 0
    for ch in s:
        glyph = FONT.get(ch, FONT[' '])
        for gy, rowbits in enumerate(glyph):
            for gx, bit in enumerate(rowbits):
                if bit == '#':
                    bx = cx + gx * u
                    by = y + gy * u
                    rect(bx, by, u, u, c)
                    if extra:
                        rx = R(bx) + extra
                        ry = R(by)
                        sz = max(1, R(u))
                        for dy in range(sz):
                            for dx in range(sz):
                                put(rx + dx, ry + dy, c)
        cx += (5 + spacing) * u
    return cx - spacing * u


def draw_centered(cx, y, s, u, c, bold=False, spacing=1.0):
    return draw_text(cx - text_w(s, u, spacing) / 2, y, s, u, c, bold, spacing)


def wrap_tokens(tokens, u, maxw, spacing=1.0):
    """Word-wrap styled tokens [(word, colour, bold), ...] into lines."""
    lines = []
    cur = []
    curw = 0.0
    space_w = (5 + spacing) * u * 0.62
    for word, c, b in tokens:
        ww = text_w(word, u, spacing)
        add = ww if not cur else ww + space_w
        if cur and curw + add > maxw:
            lines.append(cur)
            cur = [(word, c, b)]
            curw = ww
        else:
            cur.append((word, c, b))
            curw += add
    if cur:
        lines.append(cur)
    return lines


def draw_flow(x, y, maxw, tokens, u, pitch, spacing=1.0):
    """Draw a wrapped paragraph of styled tokens; returns end y."""
    space_w = (5 + spacing) * u * 0.62
    for ln in wrap_tokens(tokens, u, maxw, spacing):
        cx = x
        for word, c, b in ln:
            draw_text(cx, y, word, u, c, b, spacing)
            cx += text_w(word, u, spacing) + space_w
        y += pitch
    return y


def story_tokens(label, head, summary):
    """One brief: coloured label, bold headline, plain summary."""
    toks = [(label, LABEL_COLOURS[label], True)]
    toks += [(w, INK, True) for w in head.split()]
    toks += [(w, BODY, False) for w in ("- " + summary).split()]
    return toks


# ---------------------------------------------------------------- palette

PAPER = (250, 246, 236)
INK = (26, 23, 19)
BODY = (74, 68, 60)
RULE = (26, 23, 19)
RED = (168, 30, 24)
LABEL_COLOURS = {
    'CONFIRMED': (18, 108, 58),
    'CLAIM': (196, 116, 8),
    'REPORTED': (38, 88, 168),
    'PENDING': (128, 58, 158),
    'FORECAST': (0, 138, 148),
}

MX = 14            # page margin
CW = W - 2 * MX    # content width


def hrule(y, x0=MX, x1=W - MX, h=1.2, c=RULE):
    rect(x0, y, x1 - x0, h, c)


def section_head(x, y, title, w):
    draw_text(x, y, title, 2, RED, bold=True)
    rect(x, y + 15.5, w, 1.4, RED)
    return y + 18


# -------------------------------------------------------------------- hero

def flame(cx, base, wdt, hgt, seed):
    """One layered flame tongue: outer, mid and core teardrops."""
    g = LCG(seed)
    wob = g.span(-4, 4)
    pts = []
    steps = 9
    for k in range(steps + 1):
        t = k / steps
        hw = (sin(pi * min(1.0, t * 1.06)) ** 0.72) * wdt * 0.5
        pts.append((cx - hw + wob * t * t, base - hgt * t))
    for k in range(steps, -1, -1):
        t = k / steps
        hw = (sin(pi * min(1.0, t * 1.06)) ** 0.72) * wdt * 0.5
        pts.append((cx + hw + wob * t * t, base - hgt * t))
    fill_poly(pts, (216, 62, 18))
    pts2 = [(cx + (px - cx) * 0.62, base - (base - py) * 0.78)
            for px, py in pts]
    fill_poly(pts2, (248, 138, 30))
    pts3 = [(cx + (px - cx) * 0.34, base - (base - py) * 0.55)
            for px, py in pts]
    fill_poly(pts3, (255, 216, 120))


def hero(x, y, w, h):
    """Close-up dusk hero: the Jikeng Tunnel portal, bus and fire crew."""
    # sky: dusk gradient, deep indigo up top to burnt orange at the ridge
    vgrad(x, y, w, 128, [(0.0, (43, 35, 74)),
                         (0.55, (146, 62, 60)),
                         (1.0, (240, 130, 54))])
    rect(x, y + 128, w, h - 128, (54, 47, 45))
    speckle(x + 6, y + 4, w - 12, 44, 130, [(235, 230, 220)], 717, size=0.7)
    # far ridge silhouette along the foot of the sky
    fill_poly([(x, y + 128), (x, y + 104), (x + 120, y + 88),
               (x + 260, y + 106), (x + 430, y + 92), (x + 610, y + 108),
               (x + 780, y + 90), (x + 900, y + 104), (x + w, y + 94),
               (x + w, y + 128)], (72, 46, 60))
    # cut-rock facade the portal is set into
    vgrad(x + 46, y + 112, w - 92, h - 112,
          [(0.0, (92, 92, 80)), (0.35, (76, 79, 71)), (1.0, (54, 60, 58))])
    rect(x + 46, y + 112, w - 92, 5, (112, 110, 96))
    # rock strata and grit
    g = LCG(777)
    for k in range(8):
        sy = y + 138 + k * 21 + g.span(-3, 3)
        line(x + 66 + g.span(0, 50), sy, x + 900 - g.span(0, 50),
             sy + g.span(-4, 4), (46, 52, 50), 1.6)
    speckle(x + 52, y + 118, w - 104, 190, 2400,
            [(50, 56, 54), (96, 98, 86), (118, 116, 100), (38, 44, 44)],
            4242)
    # portal: a stone arch band set into the facade, opening within
    pcx = x + 480

    def arch(cx, top, wdt, spring, base, c):
        rx = wdt / 2
        fill_ellipse(cx, spring, rx, spring - top, c)
        rect(cx - rx, spring, wdt, base - spring, c)

    arch(pcx, y + 96, 584, y + 212, y + 300, (100, 93, 79))
    arch(pcx, y + 108, 544, y + 212, y + 300, (133, 124, 106))
    arch(pcx, y + 122, 500, y + 213, y + 300, (110, 102, 88))
    # the opening itself: warm dark interior with a deeper inner arch
    arch(pcx, y + 130, 462, y + 214, y + 300, (36, 22, 16))
    arch(pcx, y + 148, 388, y + 216, y + 300, (56, 33, 20))
    # firelight glow deep in the mouth
    blend_ellipse(x + 586, y + 208, 180, 92, (255, 132, 40), 62)
    blend_ellipse(x + 586, y + 218, 112, 56, (255, 172, 72), 66)
    # receding tunnel ceiling lights
    for k in range(6):
        t = k / 5.0
        lx = pcx + 118 * t
        ly = y + 156 + t * 22
        fill_ellipse(lx, ly, 6.4 - t * 3, 3.2 - t * 1.3, (255, 214, 140))
    # rivets and segment joints on the lining band
    for k in range(41):
        ang = pi + (k / 40.0) * pi
        for rr, ryv in ((262, 99), (246, 90)):
            rxp = pcx + cos(ang) * rr
            ryp = y + 212 + sin(ang) * ryv
            rect(rxp - 1.6, ryp - 1.6, 3.2, 3.2, (56, 50, 42))
    for k in range(13):
        ang = pi + (k / 12.0) * pi
        ax = pcx + cos(ang) * 233
        ay = y + 213 + sin(ang) * 84
        bx = pcx + cos(ang) * 266
        by = y + 212 + sin(ang) * 100
        line(ax, ay, bx, by, (100, 93, 79), 1.6)
    # name plaque mounted on the arch face
    rect(x + 390, y + 108, 180, 24, (54, 44, 34))
    rect(x + 390, y + 108, 180, 2.2, (198, 180, 142))
    rect(x + 390, y + 129.8, 180, 2.2, (198, 180, 142))
    draw_centered(pcx, y + 113.5, "JIKENG TUNNEL", 2, (243, 233, 203),
                  bold=True)
    # road: wet asphalt across the foot of the hero
    vgrad(x, y + 288, w, h - 288, [(0.0, (58, 54, 56)),
                                   (1.0, (30, 28, 34))])
    line(x, y + 288, x + w, y + 288, (150, 140, 128), 1.6)
    # the burning trailer, deep in the mouth at the right
    rect(x + 518, y + 226, 176, 66, (22, 18, 18))
    rect(x + 518, y + 226, 176, 6, (120, 58, 26))
    rect(x + 530, y + 240, 58, 30, (13, 12, 12))
    line(x + 518, y + 232, x + 518, y + 290, (150, 70, 30), 2.0)
    fill_ellipse(x + 550, y + 292, 15, 7, (10, 10, 10))
    fill_ellipse(x + 654, y + 292, 15, 7, (10, 10, 10))
    for k in range(11):
        fx = x + 530 + k * 15.5
        flame(fx, y + 230, 30 - (k % 3) * 4, 76 + (k % 4) * 9, 900 + k * 37)
    blend_ellipse(x + 606, y + 200, 118, 64, (255, 150, 50), 44)
    # smoke: puffs drifting up and left, lit from below by the flames
    g = LCG(31337)
    for k in range(15):
        t = k / 14.0
        sx = x + 606 - t * 300 + g.span(-9, 9)
        sy = y + 108 - t * 84 + g.span(-6, 6)
        blend_ellipse(sx, sy, 44 + t * 74, 19 + t * 30, (66, 54, 54),
                      int(128 - t * 44))
        blend_ellipse(sx, sy + (19 + t * 30) * 0.45, (44 + t * 74) * 0.8,
                      (19 + t * 30) * 0.5, (255, 140, 50), 30)
    # the bus, large in the left foreground
    bx, by, bw, bh = x + 30, y + 194, 368, 100
    rect(bx + 6, by + 10, bw - 12, bh - 10, (88, 30, 26))
    rect(bx, by + 6, bw, bh - 6, (238, 228, 208))
    vgrad(bx, by + 6, bw, 40, [(0.0, (248, 240, 222)), (1.0, (232, 222, 200))])
    rect(bx, by + 52, bw, 13, (196, 44, 34))
    rect(bx, by + 65, bw, 4, (120, 116, 108))
    wg = LCG(555)
    for k in range(7):
        wx = bx + 16 + k * 46
        warm = (255, 196 + int(wg.span(-24, 10)), 96)
        rect(wx, by + 16, 36, 27, (52, 46, 44))
        rect(wx + 2, by + 18, 32, 23, warm)
        rect(wx + 17, by + 18, 2.4, 23, (52, 46, 44))
    rect(bx + 344, by + 14, 16, 74, (210, 200, 182))
    rect(bx + 347, by + 17, 10, 26, (120, 150, 160))
    fill_ellipse(bx + 92, by + 96, 21, 13, (22, 22, 24))
    fill_ellipse(bx + 92, by + 96, 9, 6, (120, 120, 124))
    fill_ellipse(bx + 316, by + 96, 21, 13, (22, 22, 24))
    fill_ellipse(bx + 316, by + 96, 9, 6, (120, 120, 124))
    # headlights and their beams cutting the smoke
    blend_poly([(bx + bw, by + 40), (x + 572, by + 8),
                (x + 572, by + 92), (bx + bw, by + 62)],
               (255, 226, 150), 32)
    fill_ellipse(bx + bw - 2, by + 44, 6, 5, (255, 240, 190))
    fill_ellipse(bx + bw - 2, by + 58, 6, 5, (255, 240, 190))
    blend_ellipse(bx + bw + 4, by + 51, 17, 12, (255, 230, 160), 58)
    # fire engine, close at the right
    ex, ey = x + 724, y + 204
    rect(ex + 4, ey + 14, 224, 76, (120, 24, 20))
    rect(ex, ey + 8, 228, 78, (206, 46, 34))
    vgrad(ex, ey + 8, 228, 26, [(0.0, (226, 74, 54)), (1.0, (206, 46, 34))])
    rect(ex, ey + 40, 228, 10, (244, 240, 232))
    rect(ex + 10, ey + 56, 52, 22, (150, 34, 28))
    rect(ex + 72, ey + 56, 52, 22, (150, 34, 28))
    rect(ex + 134, ey + 56, 52, 22, (150, 34, 28))
    rect(ex + 188, ey + 14, 34, 30, (206, 46, 34))
    rect(ex + 192, ey + 17, 26, 15, (128, 168, 178))
    line(ex + 16, ey + 6, ex + 150, ey - 14, (168, 172, 176), 3.2)
    line(ex + 30, ey + 8, ex + 158, ey - 12, (168, 172, 176), 3.2)
    for k in range(6):
        lx = ex + 30 + k * 24
        line(lx, ey + 7 - k * 3.4, lx + 12, ey + 5 - k * 3.4,
             (140, 144, 148), 2.2)
    fill_ellipse(ex + 52, ey + 90, 19, 12, (20, 20, 22))
    fill_ellipse(ex + 52, ey + 90, 8, 5, (128, 128, 132))
    fill_ellipse(ex + 182, ey + 90, 19, 12, (20, 20, 22))
    fill_ellipse(ex + 182, ey + 90, 8, 5, (128, 128, 132))
    rect(ex + 84, ey - 4, 44, 9, (30, 30, 36))
    fill_ellipse(ex + 94, ey + 1, 7, 5, (255, 60, 50))
    fill_ellipse(ex + 118, ey + 1, 7, 5, (70, 120, 255))
    blend_ellipse(ex + 94, ey + 1, 16, 10, (255, 60, 50), 52)
    blend_ellipse(ex + 118, ey + 1, 16, 10, (70, 120, 255), 52)
    # hose snaking from the engine to the crew, and the water arc
    line(ex + 210, ey + 84, x + 872, y + 292, (26, 26, 28), 4.4)
    line(x + 872, y + 292, x + 716, y + 284, (26, 26, 28), 4.4)
    line(x + 716, y + 284, x + 700, y + 256, (26, 26, 28), 4.0)
    wg2 = LCG(808)
    for k in range(46):
        t = k / 45.0
        wxp = x + 700 + (x + 634 - (x + 700)) * t
        wyp = y + 258 - sin(pi * t) * 44 - t * 18
        r = 1.7 + wg2.span(-0.5, 0.9)
        fill_ellipse(wxp, wyp, r, r * 0.8, (206, 228, 246))
    blend_ellipse(x + 630, y + 234, 30, 17, (220, 236, 250), 44)
    # two firefighters, small against the glow
    for fx, fy in ((694, 258), (668, 266)):
        rect(x + fx, y + fy, 9, 21, (24, 30, 44))
        fill_ellipse(x + fx + 4.5, y + fy - 2, 6.4, 4.6, (250, 196, 40))
        rect(x + fx - 1, y + fy + 1.4, 11, 2.6, (250, 196, 40))
        line(x + fx + 2, y + fy + 21, x + fx, y + fy + 31, (24, 30, 44), 3.4)
        line(x + fx + 7, y + fy + 21, x + fx + 10, y + fy + 31,
             (24, 30, 44), 3.4)
    # wet-road reflections of flame, windows and beacons
    for k in range(26):
        t = k / 25.0
        rxp = x + 520 + t * 168
        a = int(64 * (1 - t * 0.4))
        for j in range(15):
            blend(R(rxp), R(y + 296 + j * 1.7), (255, 140, 46),
                  max(0, a - j * 4))
    for k in range(7):
        rxp = bx + 20 + k * 46
        for j in range(11):
            blend(R(rxp + 8), R(y + 297 + j * 1.7), (255, 196, 96),
                  max(0, 40 - j * 4))
    for j in range(12):
        blend(R(ex + 94), R(y + 297 + j * 1.7), (255, 70, 55),
              max(0, 44 - j * 4))
        blend(R(ex + 180), R(y + 297 + j * 1.7), (90, 140, 255),
              max(0, 36 - j * 3))
    # lane dashes in perspective along the road
    for k in range(6):
        dx = x + 40 + k * 158
        dw = 44 - k * 2.4
        fill_poly([(dx, y + 306), (dx + dw, y + 306),
                   (dx + dw - 7, y + 312), (dx + 7, y + 312)],
                  (216, 210, 196))
    # photographic frame
    rect(x, y, w, 2.4, (18, 16, 14))
    rect(x, y + h - 2.4, w, 2.4, (18, 16, 14))
    rect(x, y, 2.4, h, (18, 16, 14))
    rect(x + w - 2.4, y, 2.4, h, (18, 16, 14))
    grain(x + 3, y + 3, w - 6, h - 6, 7, 60606)


# ------------------------------------------------------------------ panels

def hormuz_panel(x, y, w, h):
    """A small chart of the strait, Fujairah and the burning tanker."""
    rect(x, y, w, h, (23, 66, 84))
    vgrad(x, y, w, h, [(0.0, (30, 82, 100)), (1.0, (19, 56, 74))])
    # Iran along the top, Arabia below-left, Oman at the right
    fill_poly([(x, y), (x + w * 0.62, y), (x + w * 0.58, y + 16),
               (x + w * 0.40, y + 22), (x + w * 0.24, y + 13),
               (x, y + 20)], (196, 174, 122))
    fill_poly([(x, y + h), (x, y + h - 24), (x + w * 0.22, y + h - 15),
               (x + w * 0.38, y + h - 27), (x + w * 0.52, y + h),
               ], (188, 166, 116))
    fill_poly([(x + w, y + h), (x + w, y + 30), (x + w * 0.86, y + 44),
               (x + w * 0.80, y + h)], (196, 174, 122))
    speckle(x, y, w, h, 260, [(16, 50, 64), (38, 96, 112)], 1212)
    draw_text(x + 10, y + 4, "IRAN", 1, (240, 228, 190), bold=True)
    draw_text(x + 10, y + h - 13, "ARABIA", 1, (240, 228, 190), bold=True)
    draw_text(x + w - 52, y + h - 13, "OMAN", 1, (240, 228, 190), bold=True)
    draw_centered(x + w * 0.47, y + h * 0.52, "STRAIT OF HORMUZ", 1,
                  (214, 232, 238), bold=True)
    # Fujairah on the Gulf of Oman shore, and the tanker ablaze offshore
    fx, fy = x + w * 0.79, y + h * 0.60
    fill_ellipse(fx, fy, 3.4, 3.4, (255, 226, 130))
    draw_text(fx - 24, fy - 15, "FUJAIRAH", 1, (255, 240, 200), bold=True)
    tx, ty = fx + 26, fy - 4
    fill_poly([(tx, ty), (tx + 30, ty), (tx + 26, ty + 6),
               (tx + 4, ty + 6)], (30, 30, 34))
    rect(tx + 8, ty - 5, 12, 5, (30, 30, 34))
    flame(tx + 14, ty - 4, 13, 17, 4711)
    flame(tx + 21, ty - 4, 10, 13, 4712)
    draw_text(tx - 30, ty + 10, "TANKER ABLAZE", 1, (255, 196, 120),
              bold=True)
    draw_text(x + 10, y + 25, "9 NM EAST OF FUJAIRAH", 1,
              (230, 240, 244), bold=True)
    grain(x + 2, y + 2, w - 4, h - 4, 6, 31415)
    rect(x, y, w, 1.6, INK)
    rect(x, y + h - 1.6, w, 1.6, INK)
    rect(x, y, 1.6, h, INK)
    rect(x + w - 1.6, y, 1.6, h, INK)


def markets_panel(x, y, w, h):
    """A dark panel: the day's plunge drawn as a falling chart line."""
    rect(x, y, w, h, (13, 17, 35))
    vgrad(x, y, w, h, [(0.0, (17, 23, 44)), (1.0, (10, 13, 26))])
    for k in range(4):
        gy = y + 12 + k * (h - 20) / 3
        line(x + 8, gy, x + w - 8, gy, (38, 48, 74), 0.8)
    pts = []
    g = LCG(2026)
    for k in range(25):
        t = k / 24.0
        px = x + 12 + t * (w - 24)
        py = y + 12 + (t ** 1.35) * (h - 30) + g.span(-2.4, 2.4)
        pts.append((px, py))
    for k in range(len(pts) - 1):
        line(pts[k][0], pts[k][1], pts[k + 1][0], pts[k + 1][1],
             (255, 92, 60), 2.4)
    fill_ellipse(pts[-1][0], pts[-1][1], 3.6, 3.6, (255, 120, 84))
    draw_text(x + 12, y + 8, "MARKETS PLUNGE", 2, (240, 244, 250), bold=True)
    draw_text(x + w - 118, y + 6, "-2.37%", 3, (255, 96, 66), bold=True)
    draw_text(x + 12, y + h - 26, "NASDAQ -2.37% · S&P 500 -1.47%", 1,
              (214, 222, 236), bold=True)
    draw_text(x + 12, y + h - 14, "NVIDIA -7.81% TO $138.81 · BITCOIN < $50,000",
              1, (214, 222, 236), bold=True)
    grain(x + 2, y + 2, w - 4, h - 4, 6, 27182)
    rect(x, y, w, 1.6, INK)
    rect(x, y + h - 1.6, w, 1.6, INK)
    rect(x, y, 1.6, h, INK)
    rect(x + w - 1.6, y, 1.6, h, INK)


# -------------------------------------------------------------------- page

def build():
    rect(0, 0, W, H, PAPER)
    grain(0, 0, W, H, 1, 99)

    # masthead
    hrule(8, h=2.2)
    draw_centered(W / 2, 15, "THE DAILY WORLD", 9, INK, bold=True)
    hrule(84, h=2.2)
    draw_text(MX, 89, "SATURDAY 5 DECEMBER 2026", 2, INK, bold=True)
    draw_centered(W / 2, 89, "41 STORIES - EVERY REGION", 2, BODY, bold=True)
    dw = text_w("THE DAY'S NEWS IN ONE IMAGE", 2)
    draw_text(W - MX - dw, 89, "THE DAY'S NEWS IN ONE IMAGE", 2,
              INK, bold=True)
    hrule(106, h=1.0)

    # lead headline and standfirst
    draw_centered(W / 2, 114, "TUNNEL FIRE KILLS 26", 6, INK, bold=True)
    draw_centered(W / 2, 160, "TYRE FIRE TRAPS BUS IN FUJIAN TUNNEL - "
                              "DRIVER HELD", 2, RED, bold=True)

    # hero
    hero(MX, 178, CW, 322)

    # key-fact strip on clean paper below the artwork
    hrule(506, h=1.6)
    draw_centered(W / 2, 512,
                  "26 DEAD: 22 AT SCENE, 4 IN HOSPITAL - JIKENG TUNNEL, "
                  "FUDING", 2, INK, bold=True)
    draw_centered(W / 2, 530,
                  "A SEMI-TRAILER'S TYRE CAUGHT FIRE AROUND MIDNIGHT; "
                  "FLAMES AND SMOKE TRAPPED THE BUS BEHIND IT. THE "
                  "DRIVER WAS DETAINED.", 1, BODY)
    hrule(542, h=1.6)

    # the three top stories
    top = [
        ("CONFIRMED", "RUSSIA POUNDS UKRAINE",
         "At least 12 killed; missiles target Kyiv and the Kaniv dam. "
         "Zelenskyy counts 25 cruise missiles and 123 drones."),
        ("CONFIRMED", "HASAN EXECUTED",
         "Fort Hood attacker shot by firing squad - the first US "
         "military execution since 1961. He killed 13 in 2009."),
        ("CONFIRMED", "AI SELL-OFF DEEPENS",
         "Nasdaq -2.37%, S&P 500 -1.47%, Nvidia -7.81% to $138.81 "
         "after its delayed filing."),
    ]
    colw = (CW - 24) / 3
    for i, (lab, head, summ) in enumerate(top):
        cx = MX + i * (colw + 12)
        draw_text(cx, 548, head, 2, INK, bold=True)
        draw_flow(cx, 568, colw,
                  [(lab, LABEL_COLOURS[lab], True)] +
                  [(w2, BODY, False) for w2 in summ.split()],
                  1, 9.5)
        if i:
            rect(cx - 6, 548, 0.9, 50, (196, 188, 172))

    # panels
    hormuz_panel(MX, 604, 548, 72)
    markets_panel(MX + 560, 604, 412, 72)

    # regional columns
    col_a = [
        ("UKRAINE & RUSSIA", [
            ("CLAIM", "MI6: 600,000 RUSSIANS KILLED",
             "chief: 1m+ injured; 0.03% of Ukraine taken in year."),
            ("REPORTED", "DRONE HITS CHRISTMAS TREE CROWD",
             "Zaporizhzhia strike hurts 5-6, incl. two children."),
            ("CONFIRMED", "WEST ASKS MOSCOW FOR TALKS DATE",
             "allies press Russia to name a talks date."),
        ]),
        ("EUROPE", [
            ("CONFIRMED", "GREECE TAX PORTAL DOWN 3 HOURS",
             "cyber-attack blamed; N. Korea link dismissed."),
            ("CONFIRMED", "TWO DIE IN CHANNEL CROSSING",
             "three dead in two days; 303 crossed in 4 boats."),
            ("CONFIRMED", "2,000 MIGRANTS REACH CRETE",
             "arrivals by boat on the southern route."),
        ]),
        ("ASIA-PACIFIC", [
            ("CONFIRMED", "YOON SENTENCE CUT TO 23 YEARS",
             "Seoul court cuts drone-case term from 30 years."),
            ("REPORTED", "JAPAN JETS ANSWER RUSSIAN HELI",
             "scramble near the Senkaku Islands."),
            ("FORECAST", "MANILA SIGNALS RATE HIKES",
             "central bank flags possible rises ahead."),
        ]),
    ]
    col_b = [
        ("MIDDLE EAST", [
            ("CLAIM", "TANKER ABLAZE OFF FUJAIRAH",
             "9 nm east; IRGC: three tankers hit mines."),
            ("CONFIRMED", "QATAR PUSH TO END IRAN WAR",
             "PM tells Doha Forum mediators press on."),
            ("REPORTED", "STORMS FLOOD 12 GAZA CAMPS",
             "overnight flooding affects 4,000+ people."),
            ("CLAIM", "HOUTHI MISSILE HITS FARASAN PIER",
             "limited damage at port; none hurt."),
            ("PENDING", "EISENKOT REJECTS ROTATION",
             "vows a new government next week."),
            ("CONFIRMED", "HEZBOLLAH TURNS TO POLITICS",
             "movement launched after 13 sent to trial."),
            ("CONFIRMED", "SYRIA PITCHED AS ENERGY ROUTE",
             "al-Sharaa makes the case at Doha."),
        ]),
        ("AFRICA", [
            ("PENDING", "GAMBIA VOTES; BARROW EYES TERM 3",
             "over 1.1m voters in presidential poll."),
            ("CONFIRMED", "23 MIGRANTS DROWN OFF TUNISIA",
             "incl. four children; 15 rescued."),
            ("REPORTED", "M23 TAKES LUVUNGI, NEARS UVIRA",
             "6,000 flee into Burundi as rebels advance."),
            ("REPORTED", "SUDAN DISPUTES UN NYALA ACCOUNT",
             "Khartoum contests aid-house drone report."),
        ]),
    ]
    col_c = [
        ("AMERICAS", [
            ("CONFIRMED", "BOLTON JAILED SIX MONTHS",
             "plus a $2.25m fine over classified material."),
            ("CONFIRMED", "WALTZ NAMED PRESS SECRETARY",
             "takes the White House role on 1 January."),
            ("PENDING", "MANGIONE TEAM SEEKS 25-YEAR CAP",
             "lawyers ask for a maximum of 25 years."),
            ("CONFIRMED", "FOREST RENAMED FOR JOHN WAYNE",
             "Trump renames San Bernardino forest."),
            ("CONFIRMED", "CUBA CONDEMNS LEAFLET PLANE",
             "Havana protests drop over the capital."),
        ]),
        ("MARKETS & TECH", [
            ("CONFIRMED", "US PAYROLLS FALL 6,000",
             "vs +86-90k seen; jobless 4.0%; revisions -78k."),
            ("CONFIRMED", "BITCOIN BREAKS BELOW $50,000",
             "lowest level since August 2024."),
            ("CONFIRMED", "OECD LIFTS 2026 GROWTH TO 3.2%",
             "world forecast raised in new outlook."),
            ("CONFIRMED", "AI MODELS FIND CRYPTO FLAWS",
             "no immediate threat; fix by H1 2027."),
            ("CONFIRMED", "HUANG SAID IT 250 TIMES",
             "'don't recall' count in testimony release."),
        ]),
    ]
    colw2 = (CW - 28) / 3
    for ci, col in enumerate((col_a, col_b, col_c)):
        cx = MX + ci * (colw2 + 14)
        cy = 682
        for title, stories in col:
            cy = section_head(cx, cy, title, colw2)
            for lab, head, summ in stories:
                cy = draw_flow(cx, cy, colw2,
                               story_tokens(lab, head, summ), 1, 8)
                cy += 1.5
            cy += 2
        if ci:
            rect(cx - 7, 682, 0.9, 236, (196, 188, 172))

    # sport & culture band
    hrule(926, h=1.2)
    sport = ("SPORT & CULTURE: THIAGO DENIES CITY AT THE DEATH - 88TH-MIN "
             "EQUALISER AFTER HAALAND PEN, BRENTFORD 1-1 · GHANA ROUT PNG "
             "7-0, ZAKARIA FIVE; S. AFRICA 3-0 UZBEKISTAN · TRUMP, WU REACH "
             "SNOOKER FINAL · BUS PROTEST DELAYS MAN UTD 3.5 HOURS · WOODS "
             "LAST AT HERO, 'SENSES COMING BACK' · BATPOD SELLS FOR "
             "£567,000 · ROYAL CHRISTMAS CARD IS OUT")
    toks = [(w2, RED, True) if w2 in ("SPORT", "&", "CULTURE:") else
            (w2, INK, False) for w2 in sport.split()]
    draw_flow(MX, 932, CW, toks, 1, 9)

    # in numbers
    hrule(963, h=1.6)
    draw_centered(W / 2, 968,
                  "IN NUMBERS: 26 DEAD IN FUJIAN TUNNEL · 12+ KILLED IN "
                  "UKRAINE · -6,000 US JOBS IN NOVEMBER · NVIDIA -7.81% "
                  "IN A DAY · BITCOIN < $50,000 · 1.1M GAMBIAN VOTERS",
                  1, INK, bold=True)
    hrule(980, h=1.6)

    # date check, legend, sources
    draw_flow(MX, 986, CW,
              [(w2, RED, True) if w2 in ("DATE", "CHECK") else
               (w2, BODY, False) for w2 in
               ("DATE CHECK - NOT 5 DEC: F-16 CRASH NEAR HORMUZ (4 DEC) · "
                "WOOLWORTHS BREACH DISCLOSED (4 DEC) · NVIDIA FILING "
                "NOTICE (4 DEC) · HUANG SENATE TESTIMONY (3 DEC) · IRAN "
                "'HORMUZ TERMS' (4 DEC) · GAZA FORCE '500 TROOPS' PLAN "
                "(4 DEC) · SNOOKER FINAL + ARSENAL AT TOTTENHAM "
                "(6 DEC)").split()],
              1, 9)
    draw_text(MX, 1006,
              "LABELS: CONFIRMED = VERIFIED · CLAIM = ONE SIDE'S ACCOUNT "
              "· REPORTED = SINGLE SOURCE · PENDING = AWAITED · FORECAST "
              "= OUTLOOK", 1, BODY)
    sw = text_w("SOURCES: REUTERS · XINHUA · BBC · AP · CNN · YONHAP · "
                "OECD · UKMTO · AL JAZEERA", 1)
    draw_text(W - MX - sw, 1015,
              "SOURCES: REUTERS · XINHUA · BBC · AP · CNN · YONHAP · "
              "OECD · UKMTO · AL JAZEERA", 1, BODY)


# ------------------------------------------------------------------ output

def downscale():
    """Box-downscale the render buffer by SS in both axes."""
    out = bytearray(W * H * 3)
    rb = RW * 3
    for oy in range(H):
        r0 = (2 * oy) * rb
        r1 = r0 + rb
        ob = oy * W * 3
        for ox in range(W):
            i0 = r0 + ox * 6
            i1 = r1 + ox * 6
            o = ob + ox * 3
            out[o] = (BUF[i0] + BUF[i0 + 3] + BUF[i1] + BUF[i1 + 3] + 2) // 4
            out[o + 1] = (BUF[i0 + 1] + BUF[i0 + 4] + BUF[i1 + 1] +
                          BUF[i1 + 4] + 2) // 4
            out[o + 2] = (BUF[i0 + 2] + BUF[i0 + 5] + BUF[i1 + 2] +
                          BUF[i1 + 5] + 2) // 4
    return out


def encode_png(img):
    """PNG with a Sub filter on every row, zlib-compressed."""
    stride = W * 3
    raw = bytearray()
    for yy in range(H):
        row = bytes(img[yy * stride:(yy + 1) * stride])
        raw.append(1)
        raw += row[:3]
        raw += bytes((a - b) & 0xFF
                     for a, b in zip(row[3:], row[:stride - 3]))
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", comp) + chunk(b"IEND", b""))


def main():
    build()
    img = downscale()
    png = encode_png(img)
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(png)
    print("wrote %s: %d bytes" % (path, len(png)))


if __name__ == "__main__":
    main()
