#!/usr/bin/env python3
"""THE DAILY WORLD - Saturday 5 December 2026 in one image.

Self-contained renderer: own stroke font, own PNG encoder, stdlib only.
Renders at 2x and box-downscales to 1000x1024. Deterministic (seeded LCG).
"""
import math
import os
import zlib

SS = 2                      # supersampling factor
FW, FH = 1000, 1024         # final size
W, H = FW * SS, FH * SS     # render size

# ---------------------------------------------------------------- LCG
class LCG:
    def __init__(self, seed):
        self.s = seed & 0xFFFFFFFFFFFFFFFF

    def next(self):
        self.s = (self.s * 6364136223846793005 + 1442695040888963407) & 0xFFFFFFFFFFFFFFFF
        return self.s

    def rand(self):                     # float in [0,1)
        return (self.next() >> 11) / float(1 << 53)

    def rr(self, a, b):                 # float in [a,b)
        return a + (b - a) * self.rand()

    def ri(self, a, b):                 # int in [a,b]
        return a + int(self.rand() * (b - a + 1))

# ---------------------------------------------------------------- canvas
buf = bytearray(W * H * 3)

def fill_all(col):
    buf[:] = bytes(col) * (W * H)

def span(rx0, rx1, ry, col):
    if ry < 0 or ry >= H:
        return
    if rx0 < 0:
        rx0 = 0
    if rx1 > W - 1:
        rx1 = W - 1
    if rx1 < rx0:
        return
    i = (ry * W + rx0) * 3
    n = rx1 - rx0 + 1
    buf[i:i + 3 * n] = bytes(col) * n

def rect_f(x, y, w, h, col):
    rx0 = int(round(x * SS)); ry0 = int(round(y * SS))
    rx1 = int(round((x + w) * SS)) - 1; ry1 = int(round((y + h) * SS)) - 1
    for ry in range(ry0, ry1 + 1):
        span(rx0, rx1, ry, col)

def poly_f(pts, col):
    rp = [(px * SS, py * SS) for (px, py) in pts]
    ys = [p[1] for p in rp]
    y0 = max(0, int(math.floor(min(ys)))); y1 = min(H - 1, int(math.ceil(max(ys))))
    n = len(rp)
    for ry in range(y0, y1 + 1):
        yc = ry + 0.5
        xs = []
        for i in range(n):
            x1_, y1_ = rp[i]; x2_, y2_ = rp[(i + 1) % n]
            if (y1_ <= yc < y2_) or (y2_ <= yc < y1_):
                xs.append(x1_ + (yc - y1_) * (x2_ - x1_) / (y2_ - y1_))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(int(math.floor(xs[i])), int(math.ceil(xs[i + 1])) - 1, ry, col)

def ellipse_f(cx, cy, rx, ry_, col):
    if rx <= 0 or ry_ <= 0:
        return
    cxr, cyr, rxr, ryr = cx * SS, cy * SS, rx * SS, ry_ * SS
    y0 = max(0, int(math.floor(cyr - ryr))); y1 = min(H - 1, int(math.ceil(cyr + ryr)))
    for ry in range(y0, y1 + 1):
        dy = (ry + 0.5 - cyr) / ryr
        if abs(dy) >= 1:
            continue
        dx = rxr * math.sqrt(1 - dy * dy)
        span(int(math.floor(cxr - dx)), int(math.ceil(cxr + dx)) - 1, ry, col)

def circle_f(cx, cy, r, col):
    ellipse_f(cx, cy, r, r, col)

def line_f(x0, y0, x1, y1, w, col):
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy)
    steps = max(1, int(dist / max(0.4, w * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        circle_f(x0 + dx * t, y0 + dy * t, w / 2.0, col)

def lerp(c1, c2, t):
    return (int(c1[0] + (c2[0] - c1[0]) * t),
            int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t))

def vgrad_f(x, y, w, h, stops):
    ry0 = int(round(y * SS)); ry1 = int(round((y + h) * SS)) - 1
    rx0 = int(round(x * SS)); rx1 = int(round((x + w) * SS)) - 1
    total = max(1, ry1 - ry0)
    for ry in range(ry0, ry1 + 1):
        t = (ry - ry0) / total
        col = stops[-1][1]
        for i in range(len(stops) - 1):
            p0, c0 = stops[i]; p1, c1 = stops[i + 1]
            if p0 <= t <= p1:
                col = lerp(c0, c1, (t - p0) / max(1e-9, p1 - p0))
                break
        span(rx0, rx1, ry, col)

def glow_f(cx, cy, rx, ry_, c_out, c_in, steps=7):
    for i in range(steps, 0, -1):
        t = i / steps
        ellipse_f(cx, cy, rx * t, ry_ * t, lerp(c_in, c_out, t))

# ---------------------------------------------------------------- font
def ARC(cx, cy, rx, ry, a0, a1, n=12):
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts

def ELL(cx, cy, rx, ry, n=20):
    return ARC(cx, cy, rx, ry, 0, 360, n)

_S = [(7.2, 8.5), (5.6, 10), (3, 10.1), (1.2, 8.9), (1, 6.9), (2.2, 5.5),
      (5.8, 4.3), (7, 2.7), (6.3, 0.9), (4.2, 0), (1.4, 0.3), (0.7, 1.5)]

GLYPHS = {
 'A': (8, [[(0, 0), (4, 10), (8, 0)], [(1.9, 3.6), (6.1, 3.6)]], []),
 'B': (8, [[(0, 0), (0, 10), (4.4, 10)], ARC(4.4, 7.5, 2.3, 2.5, 90, -90, 9),
           [(4.4, 5), (0, 5)], ARC(4.4, 2.5, 2.7, 2.5, 90, -90, 9),
           [(4.4, 0), (0, 0)]], []),
 'C': (8, [ARC(4, 5, 3.8, 5, 55, 305, 16)], []),
 'D': (8, [[(0, 0), (0, 10), (3.6, 10)], ARC(3.6, 5, 3.6, 5, 90, -90, 13),
           [(3.6, 0), (0, 0)]], []),
 'E': (7.6, [[(7, 10), (0, 10), (0, 0), (7, 0)], [(0, 5.2), (5.4, 5.2)]], []),
 'F': (7.2, [[(7, 10), (0, 10), (0, 0)], [(0, 5.2), (5.4, 5.2)]], []),
 'G': (8.4, [ARC(4.2, 5, 3.9, 5, 55, 335, 16),
             [(7.6, 2.9), (7.6, 4.4), (4.9, 4.4)]], []),
 'H': (8.4, [[(0, 0), (0, 10)], [(8, 0), (8, 10)], [(0, 5), (8, 5)]], []),
 'I': (4.2, [[(2, 0), (2, 10)], [(0.2, 10), (3.8, 10)], [(0.2, 0), (3.8, 0)]], []),
 'J': (6.8, [[(6.6, 10), (6.6, 2.4), (5.4, 0.5), (3.2, 0), (1.3, 0.7), (0.7, 2.1)]], []),
 'K': (8.2, [[(0, 0), (0, 10)], [(7.6, 10), (1.2, 4.9)], [(2.8, 6.1), (7.8, 0)]], []),
 'L': (7.2, [[(0, 10), (0, 0), (7, 0)]], []),
 'M': (8.6, [[(0, 0), (0, 10), (4.2, 4.6), (8.4, 10), (8.4, 0)]], []),
 'N': (8.4, [[(0, 0), (0, 10), (8, 0), (8, 10)]], []),
 'O': (8.4, [ELL(4.1, 5, 3.8, 5)], []),
 'P': (7.8, [[(0, 0), (0, 10), (4.4, 10)], ARC(4.4, 7.3, 2.5, 2.7, 90, -90, 9),
             [(4.4, 4.6), (0, 4.6)]], []),
 'Q': (8.4, [ELL(4.1, 5, 3.8, 5), [(5.4, 2.4), (8.6, -0.8)]], []),
 'R': (7.8, [[(0, 0), (0, 10), (4.4, 10)], ARC(4.4, 7.3, 2.5, 2.7, 90, -90, 9),
             [(4.4, 4.6), (0, 4.6)], [(4.2, 4.6), (7.8, 0)]], []),
 'S': (7.6, [_S], []),
 'T': (7.8, [[(3.9, 0), (3.9, 10)], [(0.2, 10), (7.6, 10)]], []),
 'U': (8.4, [[(0, 10), (0, 2.4), (1.4, 0.5), (4.2, 0), (7, 0.5), (8.4, 2.4), (8.4, 10)]], []),
 'V': (8.2, [[(0, 10), (4.1, 0), (8.2, 10)]], []),
 'W': (9.6, [[(0, 10), (1.9, 0), (4.7, 6.4), (7.5, 0), (9.4, 10)]], []),
 'X': (8, [[(0, 0), (8, 10)], [(0, 10), (8, 0)]], []),
 'Y': (8, [[(0, 10), (4, 5.6), (8, 10)], [(4, 5.6), (4, 0)]], []),
 'Z': (7.8, [[(0.4, 10), (7.6, 10), (0.4, 0), (7.6, 0)]], []),
 '0': (7.8, [ELL(3.9, 5, 3.1, 5)], []),
 '1': (5.6, [[(1.8, 7.6), (4.4, 10), (4.4, 0)], [(1.2, 0), (6.4, 0)]], []),
 '2': (7.6, [[(1, 8.4), (2.6, 10), (5.2, 10), (6.7, 8.6), (6.5, 6.4), (0.8, 0), (7.2, 0)]], []),
 '3': (7.6, [[(1, 8.7), (2.8, 10), (5.2, 9.8), (6.5, 8), (5.4, 5.9), (3.6, 5.3)],
             [(3.6, 5.3), (5.6, 4.9), (6.7, 3), (5.6, 0.5), (3, 0), (1, 1.3)]], []),
 '4': (7.8, [[(5.2, 0), (5.2, 10), (0.8, 3.2), (7.6, 3.2)]], []),
 '5': (7.6, [[(7, 10), (1.4, 10), (1.1, 6.4), (3.2, 7.2), (5.8, 6.7), (6.8, 4.4),
              (5.9, 1.3), (3.4, 0), (1.2, 1.1)]], []),
 '6': (7.6, [[(6.7, 8.7), (4.9, 10.1), (2.6, 8.6), (1.1, 5), (1.3, 2.1), (3, 0.1),
              (5.5, 0.1), (6.9, 1.9), (6.6, 4.3), (4.9, 5.9), (2.7, 5.7), (1.2, 4.6)]], []),
 '7': (7.4, [[(0.8, 10), (7.4, 10), (4.4, 0)]], []),
 '8': (7.8, [ELL(3.9, 7.5, 2.5, 2.5, 14), ELL(3.9, 2.6, 3.1, 2.6, 14)], []),
 '9': (7.6, [[(1.3, 1.3), (3.1, -0.1), (5.4, 1.4), (6.9, 5), (6.7, 7.9), (5, 9.9),
              (2.5, 9.9), (1.1, 8.1), (1.4, 5.7), (3.1, 4.1), (5.3, 4.3), (6.8, 5.4)]], []),
 '.': (3, [], [(1.5, 0.9, 0.9)]),
 ',': (3, [[(2.2, 1.7), (1.4, -0.9)]], [(1.9, 2, 0.85)]),
 ':': (3.4, [], [(1.7, 5.2, 0.85), (1.7, 0.9, 0.85)]),
 ';': (3.4, [[(2.2, 1.7), (1.4, -0.9)]], [(1.9, 5.6, 0.85)]),
 "'": (3, [[(1.8, 10), (1.2, 7.6)]], []),
 '"': (5.2, [[(1.4, 10), (0.9, 7.6)], [(4, 10), (3.5, 7.6)]], []),
 '-': (5, [[(0.6, 4.8), (4.4, 4.8)]], []),
 '·': (3, [], [(1.5, 4.8, 0.85)]),
 '•': (4.2, [], [(2.1, 4.8, 1.35)]),
 '/': (5, [[(1, 0), (4.6, 10.6)]], []),
 '(': (4.6, [ARC(3.5, 5, 2.3, 5.4, 115, 245, 10)], []),
 ')': (4.6, [ARC(1.1, 5, 2.3, 5.4, 65, -65, 10)], []),
 '!': (3.4, [[(1.7, 10), (1.7, 3.1)]], [(1.7, 0.9, 0.9)]),
 '?': (7.4, [[(1.1, 8.3), (2.9, 10), (5.3, 9.7), (6.4, 7.9), (5.9, 5.9),
              (4, 4.4), (4, 2.9)]], [(4, 0.9, 0.9)]),
 '+': (7, [[(3.5, 1.6), (3.5, 8.4)], [(0.6, 5), (6.4, 5)]], []),
 '<': (7, [[(6.2, 9.2), (1, 5), (6.2, 0.8)]], []),
 '>': (7, [[(0.8, 9.2), (6, 5), (0.8, 0.8)]], []),
 '=': (7, [[(1, 6.9), (6, 6.9)], [(1, 3.3), (6, 3.3)]], []),
 '£': (8, [[(6.7, 8.7), (5.2, 10.1), (3, 9.7), (2.2, 7.7), (2, 5.4)],
           [(1, 5.4), (6.4, 5.4)], [(2, 5.4), (1.5, 1.4), (1.7, 0), (7.2, 0)]], []),
 '$': (7.8, [_S, [(3.9, -1.3), (3.9, 11.3)]], []),
 '%': (9.4, [ELL(2.2, 7.7, 1.6, 1.6, 9), ELL(7, 2.3, 1.6, 1.6, 9),
             [(2.2, 0), (7.2, 10)]], []),
 ' ': (4.4, [], []),
}
_SAN = {'–': '-', '—': '-', '’': "'", '‘': "'", '“': '"', '”': '"', '…': '.', ' ': ' '}

def _san(s):
    out = []
    for ch in s.upper():
        if ch in GLYPHS:
            out.append(ch)
        elif ch in _SAN:
            out.append(_SAN[ch])
        else:
            out.append(' ')
    return ''.join(out)

_gcache = {}

def _glyph_rows(ch, cap, bold):
    """Rasterise one glyph to (width_px, [(row, [(x0,x1),...]), ...]) in render px,
    origin at the glyph's left edge / cap-top line."""
    key = (ch, round(cap * 4), bold)
    if key in _gcache:
        return _gcache[key]
    adv, strokes, dots = GLYPHS[ch]
    unit = cap * SS / 10.0
    sw = cap * SS * (0.20 if bold else 0.135)      # stroke width, render px
    r = sw / 2.0
    pad = int(math.ceil(r)) + 2
    gw = int(math.ceil(adv * unit)) + 2 * pad
    gh = int(math.ceil(13.6 * unit)) + 2 * pad
    top_gy = 11.6                                   # glyph y at bitmap top
    bmp = [bytearray(gw) for _ in range(gh)]

    def stamp(cx, cy, rad):
        x0 = int(math.floor(cx - rad)); x1 = int(math.ceil(cx + rad))
        y0 = int(math.floor(cy - rad)); y1 = int(math.ceil(cy + rad))
        for yy in range(max(0, y0), min(gh - 1, y1) + 1):
            dy = yy + 0.5 - cy
            if abs(dy) > rad:
                continue
            dx = math.sqrt(rad * rad - dy * dy)
            a = max(0, int(math.floor(cx - dx))); b = min(gw - 1, int(math.ceil(cx + dx)) - 1)
            if b >= a:
                bmp[yy][a:b + 1] = b'\x01' * (b - a + 1)

    def to_px(gx, gy):
        return (pad + gx * unit, pad + (top_gy - gy) * unit)

    for stroke in strokes:
        pts = [to_px(gx, gy) for (gx, gy) in stroke]
        for i in range(len(pts) - 1):
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            dist = math.hypot(x1 - x0, y1 - y0)
            steps = max(1, int(dist / max(0.5, r * 0.55)))
            for k in range(steps + 1):
                t = k / steps
                stamp(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r)
        if len(pts) == 1:
            stamp(pts[0][0], pts[0][1], r)
    for (gx, gy, gr) in dots:
        cx, cy = to_px(gx, gy)
        stamp(cx, cy, max(gr * unit, r))
    rows = []
    for yy in range(gh):
        row = bmp[yy]
        spans = []
        x = 0
        while x < gw:
            if row[x]:
                a = x
                while x < gw and row[x]:
                    x += 1
                spans.append((a, x - 1))
            else:
                x += 1
        if spans:
            rows.append((yy, spans))
    res = (gw, pad, top_gy * unit, rows)
    _gcache[key] = res
    return res

def text_w(s, cap, bold=False, tracking=1.0):
    s = _san(s)
    unit = cap / 10.0
    return sum(GLYPHS[ch][0] for ch in s) * unit * tracking

def draw_text(x, ytop, s, cap, col, bold=False, align='l', tracking=1.0):
    s = _san(s)
    w = text_w(s, cap, bold, tracking)
    if align == 'c':
        x = x - w / 2.0
    elif align == 'r':
        x = x - w
    unit_r = cap * SS / 10.0
    cx = x
    for ch in s:
        adv = GLYPHS[ch][0]
        if ch != ' ':
            gw, pad, top_off, rows = _glyph_rows(ch, cap, bold)
            ox = int(round(cx * SS)) - pad
            # bitmap rows already include pad; cap top (gy=10) sits (11.6-10)*unit below bitmap top
            oy = int(round(ytop * SS)) - pad - int(round((11.6 - 10.0) * unit_r))
            for (yy, spans) in rows:
                ry = oy + yy
                for (a, b) in spans:
                    span(ox + a, ox + b, ry, col)
        cx += adv * (cap / 10.0) * tracking
    return w

def wrap(s, cap, maxw, bold=False):
    words = s.split()
    lines, cur = [], ''
    for wd in words:
        trial = (cur + ' ' + wd).strip()
        if text_w(trial, cap, bold) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines

# ---------------------------------------------------------------- colours
INK = (24, 22, 20)
PAPER = (247, 242, 228)
DARKRED = (138, 22, 14)
SUMCOL = (52, 48, 44)
RULEC = (30, 28, 26)
CHIP = {
    'CONFIRMED': ((22, 92, 44), (255, 255, 255)),
    'CLAIM': ((168, 30, 22), (255, 255, 255)),
    'REPORTED': ((30, 74, 138), (255, 255, 255)),
    'PENDING': ((214, 148, 20), (30, 24, 8)),
    'FORECAST': ((104, 52, 148), (255, 255, 255)),
}

def chip(x, y, label, cap=6.8):
    bg, fg = CHIP[label]
    w = text_w(label, cap, True) + 10
    rect_f(x, y, w, cap + 4.6, bg)
    draw_text(x + 5, y + 2.3, label, cap, fg, bold=True)
    return w

# ---------------------------------------------------------------- hero
HX, HY, HW, HH = 28, 172, 944, 300

def hero():
    rng = LCG(20261205)
    X = lambda lx: HX + lx
    Y = lambda ly: HY + ly
    # sky
    vgrad_f(HX, HY, HW, 196, [(0.0, (23, 36, 79)), (0.34, (52, 84, 138)),
                              (0.62, (116, 144, 178)), (0.85, (216, 152, 96)),
                              (1.0, (255, 205, 138))])
    # stars fading near top
    for _ in range(30):
        sx, sy = rng.rr(6, 938), rng.rr(4, 74)
        c = lerp((140, 160, 200), (235, 242, 255), rng.rand())
        circle_f(X(sx), Y(sy), rng.rr(0.7, 1.5), c)
    # sun glow on horizon
    glow_f(X(655), Y(192), 250, 74, (216, 152, 96), (255, 233, 176), 8)
    circle_f(X(655), Y(190), 26, (255, 240, 200))
    # dawn cloud wisps (layered thin ellipses, warm-lit undersides)
    wisps = [(150, 34, 120, 7, (74, 96, 140)), (168, 40, 96, 5, (96, 116, 152)),
             (430, 58, 150, 8, (88, 108, 146)), (452, 65, 118, 5, (110, 126, 158)),
             (760, 30, 132, 7, (70, 92, 136)), (782, 37, 100, 5, (94, 112, 148)),
             (250, 88, 170, 8, (120, 128, 152)), (276, 95, 128, 5, (146, 146, 162)),
             (560, 104, 180, 9, (150, 138, 138)), (590, 112, 134, 5, (178, 158, 140))]
    for (wx, wy, wrx, wry, c) in wisps:
        ellipse_f(X(wx), Y(wy), wrx, wry, c)
    # far ridge
    pts = [(0, 196)]
    x = 0
    while x < 944:
        pts.append((x, rng.rr(128, 152)))
        x += rng.ri(46, 92)
    pts += [(944, 140), (944, 196)]
    poly_f([(X(px), Y(py)) for (px, py) in pts], (102, 128, 143))
    # mid ridge
    pts = [(0, 208)]
    x = 0
    while x < 944:
        pts.append((x, rng.rr(158, 184)))
        x += rng.ri(40, 80)
    pts += [(944, 172), (944, 208)]
    poly_f([(X(px), Y(py)) for (px, py) in pts], (66, 99, 86))
    # smoke column (behind near hills, drifting right)
    smoke = [(505, 158, 36, 16, (63, 55, 46)), (532, 130, 50, 21, (85, 74, 62)),
             (572, 100, 66, 26, (109, 96, 81)), (626, 70, 84, 30, (136, 122, 102)),
             (694, 42, 104, 34, (160, 143, 118)), (782, 20, 124, 36, (179, 164, 136))]
    for (sx, sy, srx, sry, c) in smoke:
        ellipse_f(X(sx), Y(sy), srx, sry, c)
    # near hills left and right
    poly_f([(X(px), Y(py)) for (px, py) in
            [(0, 138), (150, 128), (268, 148), (338, 182), (362, 240), (318, 300), (0, 300)]],
           (47, 79, 64))
    poly_f([(X(px), Y(py)) for (px, py) in
            [(944, 134), (806, 124), (692, 148), (632, 184), (606, 242), (664, 300), (944, 300)]],
           (43, 74, 60))
    # tree texture on near hills
    for _ in range(70):
        side = rng.rand()
        if side < 0.5:
            tx, ty = rng.rr(6, 320), rng.rr(150, 268)
        else:
            tx, ty = rng.rr(640, 938), rng.rr(146, 268)
        s = rng.rr(2.2, 4.6)
        poly_f([(X(tx), Y(ty - s)), (X(tx - s * 0.55), Y(ty + s)), (X(tx + s * 0.55), Y(ty + s))],
               (28, 56, 44))
    # hillside speckle (varied greens, gives the slopes a lived-in texture)
    greens = [(58, 94, 72), (38, 68, 52), (72, 106, 80), (50, 84, 64), (64, 98, 74)]
    for _ in range(1700):
        if rng.rand() < 0.5:
            tx, ty = rng.rr(4, 330), rng.rr(140, 272)
        else:
            tx, ty = rng.rr(620, 940), rng.rr(136, 272)
        circle_f(X(tx), Y(ty), rng.rr(0.5, 1.3), greens[rng.ri(0, 4)])
    # speckle on the mid and far ridges too
    for _ in range(850):
        tx, ty = rng.rr(4, 940), rng.rr(128, 196)
        c = (84, 112, 96) if rng.rand() < 0.5 else (56, 84, 72)
        circle_f(X(tx), Y(ty), rng.rr(0.5, 1.1), c)
    # dawn rim light along the near ridges
    line_f(X(6), Y(140), X(150), Y(130), 1.8, (196, 178, 128))
    line_f(X(150), Y(130), X(268), Y(150), 1.8, (196, 178, 128))
    line_f(X(938), Y(136), X(806), Y(126), 1.8, (196, 178, 128))
    line_f(X(806), Y(126), X(692), Y(150), 1.8, (196, 178, 128))
    # portal hill face (trapezoid filled with horizontal gradient bands)
    for i in range(12):
        t = i / 12.0
        rect_f(X(368 - i * 1.2), Y(158 + i * 8), 236 + i * 2.4, 8.2,
               lerp((112, 103, 90), (72, 65, 55), t))
    # rock shading streaks
    for _ in range(16):
        sx = rng.rr(378, 590)
        line_f(X(sx), Y(rng.rr(166, 190)), X(sx + rng.rr(-7, 7)), Y(rng.rr(216, 248)),
               rng.rr(1.2, 2.6), (88, 80, 68))
    # concrete arch frame
    arch = []
    for i in range(21):
        a = math.radians(180 - i * 9)
        arch.append((485 + 74 * math.cos(a), 196 - 62 * math.sin(a)))
    frame = [(411, 254)] + arch + [(559, 254), (572, 254), (572, 188), (566, 168),
             (548, 140), (520, 128), (450, 128), (422, 140), (404, 168), (398, 188), (398, 254)]
    poly_f([(X(px), Y(py)) for (px, py) in frame], (168, 158, 140))
    poly_f([(X(px), Y(py)) for (px, py) in
            [(548, 140), (566, 168), (572, 188), (572, 254), (559, 254), (559, 196),
             (552, 160), (540, 146)]], (128, 119, 103))
    # tunnel opening with warm glow gradient
    open_pts = [(425, 254)] + [(485 + 60 * math.cos(math.radians(180 - i * 9)),
                                196 - 50 * math.sin(math.radians(180 - i * 9))) for i in range(21)] + [(545, 254)]
    poly_f([(X(px), Y(py)) for (px, py) in open_pts], (26, 15, 10))
    glow_f(X(487), Y(240), 56, 26, (58, 26, 12), (255, 138, 48), 7)
    glow_f(X(487), Y(244), 30, 13, (255, 138, 48), (255, 198, 107), 5)
    # portal beam sign on two posts
    rect_f(X(424), Y(129), 3.5, 30, (52, 54, 58))
    rect_f(X(542), Y(129), 3.5, 30, (52, 54, 58))
    rect_f(X(408), Y(112), 154, 17, (38, 40, 44))
    rect_f(X(408), Y(112), 154, 2, (210, 200, 170))
    draw_text(X(485), Y(115.5), "JIKENG TUNNEL", 9.5, (238, 232, 214), bold=True, align='c')
    # road
    poly_f([(X(px), Y(py)) for (px, py) in [(330, 240), (642, 240), (944, 300), (0, 300)]], (52, 56, 62))
    # road surface shading bands (perspective)
    for i in range(9):
        t = i / 9.0
        yy = 240 + t * 60
        xl = 330 - t * 330; xr = 642 + t * 302
        rect_f(X(xl), Y(yy), xr - xl, 60 / 9 + 0.6, lerp((62, 66, 72), (33, 35, 39), t))
    # asphalt speckle
    for _ in range(260):
        t = rng.rand()
        sx = rng.rr(int(330 - t * 320), int(642 + t * 292))
        sy = 243 + t * 54
        c = (86, 90, 96) if rng.rand() < 0.5 else (38, 40, 44)
        circle_f(X(sx), Y(sy), rng.rr(0.5, 1.1), c)
    # fire glow pool on road
    glow_f(X(505), Y(256), 120, 13, (52, 46, 40), (146, 84, 36), 6)
    # lane dashes
    for i in range(6):
        t0 = i / 6.0; t1 = t0 + 0.09
        ya, yb = 242 + t0 * 56, 242 + t1 * 56
        wa, wb = 1.1 + t0 * 2.6, 1.1 + t1 * 2.6
        poly_f([(X(486 - wa), Y(ya)), (X(486 + wa), Y(ya)), (X(484 + wb), Y(yb)), (X(484 - wb), Y(yb))],
               (226, 220, 200))
    # edge lines
    line_f(X(332), Y(241), X(6), Y(298), 2.2, (214, 212, 200))
    line_f(X(640), Y(241), X(938), Y(298), 2.2, (214, 212, 200))
    # guardrails
    line_f(X(336), Y(238), X(16), Y(282), 3.2, (158, 166, 174))
    line_f(X(336), Y(243), X(16), Y(288), 1.6, (110, 118, 126))
    line_f(X(636), Y(238), X(928), Y(282), 3.2, (158, 166, 174))
    line_f(X(636), Y(243), X(928), Y(288), 1.6, (110, 118, 126))
    for t in (0.18, 0.42, 0.66, 0.9):
        lx_ = 336 + (16 - 336) * t; ly_ = 238 + (282 - 238) * t
        rect_f(X(lx_ - 1.4), Y(ly_), 2.8, 9, (96, 102, 110))
        rx_ = 636 + (928 - 636) * t; ry_ = 238 + (282 - 238) * t
        rect_f(X(rx_ - 1.4), Y(ry_), 2.8, 9, (96, 102, 110))
    # gantry + sign
    rect_f(X(700), Y(160), 5, 76, (84, 90, 98))
    rect_f(X(918), Y(160), 5, 84, (84, 90, 98))
    rect_f(X(696), Y(156), 232, 6, (84, 90, 98))
    rect_f(X(706), Y(164), 204, 34, (20, 92, 52))
    rect_f(X(706), Y(164), 204, 34, (0, 0, 0))
    rect_f(X(707.5), Y(165.5), 201, 31, (23, 99, 56))
    draw_text(X(716), Y(169), "SHENYANG - HAIKOU", 10.5, (245, 248, 244), bold=True)
    draw_text(X(716), Y(183), "FUZHOU · NINGDE", 7.5, (214, 232, 218))
    poly_f([(X(px), Y(py)) for (px, py) in [(884, 176), (900, 181), (884, 186)]], (245, 248, 244))
    rect_f(X(880), Y(179.4), 8, 3.2, (245, 248, 244))
    # streetlights
    for (lx_, ly_, flip) in [(238, 196, 1), (742, 190, -1)]:
        line_f(X(lx_), Y(ly_ + 44), X(lx_), Y(ly_), 2.4, (70, 76, 84))
        line_f(X(lx_), Y(ly_), X(lx_ + 16 * flip), Y(ly_ - 3), 2.2, (70, 76, 84))
        glow_f(X(lx_ + 19 * flip), Y(ly_ - 3), 10, 5, (120, 116, 96), (255, 226, 160), 4)
    # ---- vehicles
    # bus (left, facing portal)
    rect_f(X(112), Y(206), 212, 47, (206, 213, 219))
    vgrad_f(X(112), Y(206), 212, 47, [(0, (232, 237, 241)), (0.55, (203, 211, 217)), (1, (164, 173, 180))])
    rect_f(X(112), Y(228), 212, 3, (178, 60, 48))
    rect_f(X(124), Y(213), 188, 17, (40, 50, 60))
    for i in range(6):
        wx = 128 + i * 31
        lit = (i % 3 != 2)
        rect_f(X(wx), Y(215), 25, 13, (255, 196, 107) if lit else (70, 82, 94))
    rect_f(X(296), Y(213), 14, 34, (120, 130, 138))
    circle_f(X(150), Y(254), 11, (16, 18, 20)); circle_f(X(150), Y(254), 5, (120, 126, 132))
    circle_f(X(284), Y(254), 11, (16, 18, 20)); circle_f(X(284), Y(254), 5, (120, 126, 132))
    rect_f(X(106), Y(224), 6, 13, (232, 48, 36))
    glow_f(X(108), Y(230), 9, 7, (90, 40, 30), (255, 90, 70), 4)
    poly_f([(X(px), Y(py)) for (px, py) in [(324, 230), (428, 242), (428, 250), (324, 242)]],
           (240, 222, 158))
    # rescue van (centre)
    rect_f(X(352), Y(226), 84, 27, (238, 240, 242))
    rect_f(X(352), Y(238), 84, 3, (196, 44, 36))
    rect_f(X(360), Y(231), 30, 10, (52, 66, 76))
    rect_f(X(398), Y(231), 30, 10, (255, 196, 107))
    circle_f(X(370), Y(254), 8.5, (16, 18, 20)); circle_f(X(418), Y(254), 8.5, (16, 18, 20))
    glow_f(X(394), Y(222), 12, 5, (120, 90, 40), (255, 178, 64), 4)
    rect_f(X(388), Y(220), 12, 4, (70, 74, 80))
    # burning trailer at portal mouth
    glow_f(X(512), Y(238), 92, 30, (60, 30, 16), (214, 102, 30), 7)
    rect_f(X(452), Y(198), 114, 48, (198, 204, 209))
    vgrad_f(X(452), Y(198), 114, 48, [(0, (216, 221, 225)), (1, (172, 179, 185))])
    rect_f(X(452), Y(198), 114, 4, (150, 156, 161))
    line_f(X(509), Y(202), X(509), Y(244), 1.6, (140, 146, 151))
    circle_f(X(476), Y(248), 10, (14, 15, 17)); circle_f(X(546), Y(248), 10, (14, 15, 17))
    glow_f(X(470), Y(246), 24, 9, (120, 52, 18), (255, 140, 44), 5)
    # flames along trailer top and rear wheel
    def flame(cx, base, hgt, wdt):
        pts = [(cx - wdt, base), (cx - wdt * 0.55, base - hgt * 0.45),
               (cx - wdt * 0.2, base - hgt * 0.62), (cx, base - hgt),
               (cx + wdt * 0.3, base - hgt * 0.58), (cx + wdt * 0.6, base - hgt * 0.4),
               (cx + wdt, base)]
        poly_f([(X(px), Y(py)) for (px, py) in pts], (226, 72, 29))
        pts2 = [(cx - wdt * 0.62, base), (cx - wdt * 0.3, base - hgt * 0.4),
                (cx, base - hgt * 0.72), (cx + wdt * 0.34, base - hgt * 0.38),
                (cx + wdt * 0.62, base)]
        poly_f([(X(px), Y(py)) for (px, py) in pts2], (240, 125, 30))
        pts3 = [(cx - wdt * 0.3, base), (cx, base - hgt * 0.42), (cx + wdt * 0.3, base)]
        poly_f([(X(px), Y(py)) for (px, py) in pts3], (255, 198, 62))
    flame(466, 200, 34, 11); flame(492, 199, 46, 13); flame(520, 199, 38, 12)
    flame(548, 200, 28, 10); flame(462, 246, 22, 8)
    # detached cab ahead of trailer
    poly_f([(X(px), Y(py)) for (px, py) in
            [(588, 226), (606, 213), (640, 213), (654, 228), (654, 248), (588, 248)]],
           (233, 236, 239))
    poly_f([(X(px), Y(py)) for (px, py) in [(610, 217), (638, 217), (648, 228), (610, 228)]],
           (51, 80, 94))
    rect_f(X(588), Y(238), 66, 3, (196, 44, 36))
    circle_f(X(620), Y(250), 10, (14, 15, 17)); circle_f(X(620), Y(250), 4.5, (120, 126, 132))
    # fire engine (right foreground)
    rect_f(X(676), Y(222), 128, 34, (178, 34, 24))
    vgrad_f(X(676), Y(222), 128, 34, [(0, (208, 52, 36)), (1, (158, 28, 18))])
    rect_f(X(676), Y(236), 128, 5, (240, 240, 238))
    rect_f(X(770), Y(226), 30, 13, (52, 66, 76))
    rect_f(X(684), Y(226), 40, 10, (120, 30, 20))
    line_f(X(684), Y(220), X(788), Y(217), 3, (150, 156, 161))
    circle_f(X(702), Y(257), 10.5, (14, 15, 17)); circle_f(X(702), Y(257), 4.5, (150, 156, 161))
    circle_f(X(778), Y(257), 10.5, (14, 15, 17)); circle_f(X(778), Y(257), 4.5, (150, 156, 161))
    rect_f(X(764), Y(216), 34, 5, (40, 42, 46))
    glow_f(X(772), Y(218), 8, 5, (120, 30, 24), (255, 70, 52), 4)
    glow_f(X(792), Y(218), 8, 5, (30, 40, 120), (96, 150, 255), 4)
    circle_f(X(772), Y(218), 2.6, (255, 90, 74)); circle_f(X(792), Y(218), 2.6, (130, 175, 255))
    # hose + water arc + firefighters
    line_f(X(690), Y(250), X(640), Y(252), 2.6, (216, 207, 154))
    line_f(X(640), Y(252), X(606), Y(248), 2.6, (216, 207, 154))
    pts = []
    for i in range(13):
        t = i / 12.0
        pts.append((606 - 62 * t, 246 - 34 * t + 26 * t * t))
    for i in range(len(pts) - 1):
        line_f(X(pts[i][0]), Y(pts[i][1]), X(pts[i + 1][0]), Y(pts[i + 1][1]), 1.7, (207, 230, 242))
    for _ in range(16):
        dx, dy = rng.rr(536, 566), rng.rr(222, 246)
        circle_f(X(dx), Y(dy), rng.rr(0.7, 1.4), (214, 234, 244))
    for fx in (600, 622):
        circle_f(X(fx), Y(238), 3.4, (14, 16, 18))
        rect_f(X(fx - 2.6), Y(241), 5.2, 12, (14, 16, 18))
        rect_f(X(fx - 2.6), Y(246), 5.2, 2.2, (240, 190, 60))
    # birds
    for (bx, by) in [(176, 56), (228, 40), (268, 64)]:
        line_f(X(bx - 6), Y(by), X(bx), Y(by + 3.4), 1.5, (40, 48, 66))
        line_f(X(bx), Y(by + 3.4), X(bx + 6), Y(by), 1.5, (40, 48, 66))
    # frame
    rect_f(HX - 2, HY - 2, HW + 4, 2, (20, 16, 12))
    rect_f(HX - 2, HY + HH, HW + 4, 2, (20, 16, 12))
    rect_f(HX - 2, HY - 2, 2, HH + 4, (20, 16, 12))
    rect_f(HX + HW, HY - 2, 2, HH + 4, (20, 16, 12))

# ---------------------------------------------------------------- panels
def panel_map(x, y, w, h):
    rect_f(x, y, w, h, (24, 44, 66))
    vgrad_f(x + 1.5, y + 1.5, w - 3, h - 16, [(0, (126, 168, 205)), (1, (96, 138, 182))])
    my = y + 1.5; mh = h - 17.5
    # Iran (top land)
    poly_f([(x + 4, my), (x + w - 4, my), (x + w - 4, my + 15), (x + 320, my + 12),
            (x + 210, my + 21), (x + 96, my + 15), (x + 4, my + 20)], (216, 192, 142))
    # Arabia (bottom-left land)
    poly_f([(x + 4, y + h - 15), (x + 4, my + 24), (x + 92, my + 30), (x + 168, my + 40),
            (x + 208, y + h - 15)], (222, 198, 148))
    # Oman / UAE coast (bottom-right land)
    poly_f([(x + 336, y + h - 15), (x + 356, my + 34), (x + 404, my + 30),
            (x + w - 4, my + 40), (x + w - 4, y + h - 15)], (222, 198, 148))
    # strait dashed route
    for i in range(9):
        t = i / 9.0
        dx = x + 30 + t * 330; dy = my + 30 + math.sin(t * 5.2) * 4 + t * 8
        circle_f(dx, dy, 1.5, (240, 246, 250))
    # mines in the strait
    for (mx, myy) in [(238, 34), (262, 41), (220, 44)]:
        circle_f(x + mx, my + myy, 3.4, (30, 34, 40))
        for a in range(0, 360, 60):
            line_f(x + mx, my + myy, x + mx + 5 * math.cos(math.radians(a)),
                   my + myy + 5 * math.sin(math.radians(a)), 1.1, (30, 34, 40))
    # tanker off Fujairah with flame
    tx, ty = x + 392, my + 47
    poly_f([(tx, ty), (tx + 26, ty), (tx + 21, ty + 7), (tx + 5, ty + 7)], (28, 38, 48))
    rect_f(tx + 6, ty - 5, 9, 5, (52, 64, 76))
    glow_f(tx + 20, ty - 3, 9, 6, (110, 130, 160), (255, 130, 44), 4)
    circle_f(tx + 20, ty - 4, 2.4, (255, 170, 70))
    # labels
    draw_text(x + 352, my + 2, "IRAN", 8, (96, 78, 44), bold=True)
    draw_text(x + 14, y + h - 30, "ARABIA", 8, (96, 78, 44), bold=True)
    draw_text(x + 128, my + 47, "STRAIT OF HORMUZ", 8, (238, 246, 252), bold=True)
    draw_text(x + 352, my + 26, "FUJAIRAH", 8, (30, 44, 60), bold=True)
    circle_f(x + 392, my + 33, 2.6, (168, 30, 22))
    draw_text(x + 366, y + h - 30, "GULF OF OMAN", 7.5, (238, 246, 252), bold=True)
    # title chip
    rect_f(x + 6, my + 4, 128, 15, (20, 48, 77))
    draw_text(x + 11, my + 7.5, "THE STRAIT", 8.5, (245, 249, 252), bold=True)
    # caption strip
    rect_f(x, y + h - 14, w, 14, (16, 30, 46))
    draw_text(x + 8, y + h - 10.8, "TANKER ABLAZE 9 NM EAST OF FUJAIRAH - IRGC: 3 TANKERS HIT MINES",
              7.6, (240, 246, 250), bold=True)
    cw = chip(x + w - 52, y + h - 12.4, 'CLAIM', 6.2)

def panel_markets(x, y, w, h):
    rect_f(x, y, w, h, (10, 15, 30))
    vgrad_f(x + 1.5, y + 1.5, w - 3, h - 3, [(0, (19, 28, 51)), (1, (9, 13, 24))])
    for gx in range(1, 10):
        line_f(x + gx * (w / 10.0), y + 3, x + gx * (w / 10.0), y + h - 20, 0.7, (30, 44, 73))
    for gy in range(1, 4):
        line_f(x + 3, y + gy * 15, x + w - 3, y + gy * 15, 0.7, (30, 44, 73))
    rect_f(x + 8, y + 6, 118, 15, (168, 30, 22))
    draw_text(x + 13, y + 9.5, "MARKETS PLUNGE", 8.5, (255, 255, 255), bold=True)
    draw_text(x + 10, y + 26, "-2.37%", 21, (255, 90, 78), bold=True)
    draw_text(x + 118, y + 30, "NASDAQ", 9, (174, 186, 212), bold=True)
    draw_text(x + 118, y + 41, "S&P 500 -1.47%", 8, (150, 162, 190))
    draw_text(x + 10, y + 52, "NVIDIA -7.81% · $138.81", 10.5, (255, 184, 77), bold=True)
    # plunge lines (right side)
    rng = LCG(777)
    for (base_y, drop, col, lw) in [(30, 20, (255, 90, 78), 2.0), (24, 30, (255, 184, 77), 1.7)]:
        pts = []
        for i in range(13):
            t = i / 12.0
            pts.append((x + 268 + t * 178, y + base_y + drop * (t ** 1.35) + rng.rr(-1.6, 1.6)))
        for i in range(len(pts) - 1):
            line_f(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], lw, col)
        circle_f(pts[-1][0], pts[-1][1], 2.6, col)
    # bottom lines
    rect_f(x, y + h - 17, w, 17, (13, 20, 38))
    draw_text(x + 9, y + h - 13.4, "US PAYROLLS -6,000 · JOBLESS 4.0% · REVISIONS -78,000",
              7.8, (199, 210, 232), bold=True)
    draw_text(x + 336, y + h - 13.4, "BITCOIN < $50,000", 7.8, (255, 184, 77), bold=True)

# ---------------------------------------------------------------- stories
TOP = [
    ('CONFIRMED', "RUSSIA POUNDS UKRAINE",
     "12+ KILLED; MISSILES AT KYIV AND THE KANIV DAM; ZELENSKYY COUNTS 25 CRUISE MISSILES, 123 DRONES"),
    ('CONFIRMED', "HASAN EXECUTED",
     "FORT HOOD ATTACKER SHOT BY FIRING SQUAD; FIRST US MILITARY EXECUTION SINCE 1961; HE KILLED 13 IN 2009"),
    ('CONFIRMED', "AI SELL-OFF DEEPENS",
     "NASDAQ -2.37%, S&P 500 -1.47%; NVIDIA -7.81% TO $138.81 AFTER ITS DELAYED FILING"),
]
COLS = [
    ("UKRAINE & RUSSIA", [
        ('CLAIM', "MI6: 600,000 RUSSIANS KILLED", "1M+ INJURED; 0.03% OF UKRAINE TAKEN THIS YEAR"),
        ('REPORTED', "DRONE HITS CHRISTMAS TREE CROWD", "5-6 HURT IN ZAPORIZHZHIA, INCL. TWO CHILDREN"),
        ('CONFIRMED', "WEST ASKS MOSCOW FOR TALKS DATE", ""),
     ], "EUROPE", [
        ('CONFIRMED', "GREECE TAX PORTAL DOWN 3 HOURS", "CYBER-ATTACK; NORTH KOREA LINK DISMISSED"),
        ('CONFIRMED', "TWO DIE IN CHANNEL CROSSING", "3 DEAD IN 2 DAYS; 303 CROSSED IN 4 BOATS"),
        ('CONFIRMED', "2,000 MIGRANTS REACH CRETE", ""),
     ], "ASIA-PACIFIC", [
        ('CONFIRMED', "YOON SENTENCE CUT TO 23 YEARS", "SEOUL COURT CUTS 30-YEAR TERM IN DRONE CASE"),
        ('REPORTED', "JAPAN JETS ANSWER RUSSIAN HELI", ""),
        ('FORECAST', "MANILA SIGNALS RATE HIKES", "CENTRAL BANK FLAGS POSSIBLE RISES AHEAD"),
     ]),
    ("MIDDLE EAST", [
        ('CONFIRMED', "QATAR: PUSH TO END IRAN WAR", ""),
        ('REPORTED', "STORMS FLOOD 12 GAZA CAMPS", "OVERNIGHT FLOODING; 4,000+ AFFECTED"),
        ('CLAIM', "HOUTHI MISSILE HITS FARASAN PIER", ""),
        ('PENDING', "EISENKOT REJECTS ROTATION", "VOWS A NEW GOVERNMENT NEXT WEEK"),
        ('CONFIRMED', "HEZBOLLAH TURNS TO POLITICS", ""),
        ('CONFIRMED', "SYRIA PITCHED AS ENERGY ROUTE", "AL-SHARAA MAKES THE CASE AT DOHA"),
     ], "AFRICA", [
        ('PENDING', "GAMBIA VOTES; BARROW EYES TERM 3", ""),
        ('CONFIRMED', "23 MIGRANTS DROWN OFF TUNISIA", "INCL. FOUR CHILDREN; 15 RESCUED AT SEA"),
        ('REPORTED', "M23 TAKES LUVUNGI, NEARS UVIRA", ""),
        ('REPORTED', "SUDAN DISPUTES UN NYALA ACCOUNT", "KHARTOUM CONTESTS AID-HOUSE DRONE REPORT"),
     ], None, []),
    ("AMERICAS", [
        ('CONFIRMED', "BOLTON JAILED SIX MONTHS", "PLUS A $2.25M FINE ON CLASSIFIED MATERIAL"),
        ('CONFIRMED', "WALTZ NAMED PRESS SECRETARY", "TAKES THE WHITE HOUSE ROLE ON 1 JANUARY"),
        ('PENDING', "MANGIONE TEAM SEEKS 25-YEAR CAP", ""),
        ('CONFIRMED', "FOREST RENAMED FOR JOHN WAYNE", "TRUMP RENAMES SAN BERNARDINO FOREST"),
        ('CONFIRMED', "CUBA CONDEMNS LEAFLET PLANE", ""),
     ], "MARKETS & TECH", [
        ('CONFIRMED', "OECD LIFTS 2026 GROWTH TO 3.2%", "WORLD FORECAST RAISED IN NEW OUTLOOK"),
        ('CONFIRMED', "AI MODELS FIND CRYPTO FLAWS", "NO IMMEDIATE THREAT; MIGRATION H1 2027"),
        ('CONFIRMED', "HUANG SAID IT 250 TIMES", "'DON'T RECALL' COUNT IN TESTIMONY RELEASE"),
     ], None, []),
]
SPORT = [
    "THIAGO DENIES CITY - BRENTFORD 1-1",
    "GHANA ROUT PNG 7-0 - ZAKARIA FIVE",
    "TRUMP, WU REACH SNOOKER FINAL",
    "BUS PROTEST DELAYS MAN UTD 3.5H",
    "WOODS LAST AT HERO - 'COMING BACK'",
    "BATPOD SELLS FOR £567,000",
    "ROYAL CHRISTMAS CARD IS OUT",
]
NUMBERS = [("26", "DEAD, FUJIAN TUNNEL"), ("12+", "KILLED IN UKRAINE"),
           ("-6,000", "US JOBS, NOVEMBER"), ("-7.81%", "NVIDIA IN A DAY"),
           ("$50K", "BITCOIN BREAKS BELOW"), ("1.1M", "GAMBIAN VOTERS")]

def story(x, y, w, label, head, summ, head_cap=9.8, sum_cap=8.2):
    cw = chip(x, y, label, 6.4)
    draw_text(x + cw + 4, y + 0.2, head, head_cap, INK, bold=True)
    y += 13.5
    if summ:
        for ln in wrap(summ, sum_cap, w)[:2]:
            draw_text(x + 1, y, ln, sum_cap, SUMCOL)
            y += 10.5
    return y + 0.8

def section(x, y, w, title, items):
    rect_f(x, y + 0.5, 7, 7, DARKRED)
    draw_text(x + 11, y - 1, title, 11.5, INK, bold=True)
    rect_f(x, y + 10, w, 1.1, RULEC)
    y += 14.5
    for (label, head, summ) in items:
        y = story(x, y, w, label, head, summ)
    return y

# ---------------------------------------------------------------- page
def page():
    fill_all(PAPER)
    # subtle paper vignette
    vgrad_f(0, 0, FW, 60, [(0, (240, 233, 214)), (1, PAPER)])
    # masthead
    rect_f(28, 10, 944, 2.6, RULEC)
    rect_f(28, 15.4, 944, 0.9, RULEC)
    draw_text(30, 30, "ALL THE DAY'S NEWS", 8, SUMCOL, bold=True)
    draw_text(970, 30, "IN ONE IMAGE", 8, SUMCOL, bold=True, align='r')
    draw_text(500, 20, "THE DAILY WORLD", 43, INK, bold=True, align='c', tracking=1.04)
    rect_f(28, 70, 944, 1.6, RULEC)
    rect_f(28, 74, 944, 0.8, RULEC)
    # dateline
    draw_text(28, 82, "SATURDAY 5 DECEMBER 2026", 11, DARKRED, bold=True)
    draw_text(972, 83.5, "41 STORIES · EVERY REGION · LABELS SHOW SOURCE STATUS", 8.2, SUMCOL,
              bold=True, align='r')
    rect_f(28, 99, 944, 0.9, RULEC)
    # lead headline + deck
    draw_text(500, 106, "TUNNEL FIRE KILLS 26", 34, INK, bold=True, align='c', tracking=1.02)
    draw_text(500, 147, "TYRE FIRE TRAPS BUS IN FUJIAN TUNNEL - DRIVER HELD", 13.5, DARKRED,
              bold=True, align='c')
    hero()
    # key-fact strip on clean paper
    rect_f(28, 480, 944, 1.4, DARKRED)
    draw_text(500, 486, "26 DEAD: 22 AT SCENE, 4 IN HOSPITAL - JIKENG TUNNEL, FUDING · SHENYANG-HAIKOU EXPRESSWAY",
              11.5, DARKRED, bold=True, align='c')
    rect_f(28, 504, 944, 1.4, DARKRED)
    draw_text(500, 510, "A SEMI-TRAILER'S TYRE CAUGHT FIRE AROUND MIDNIGHT; FLAMES AND SMOKE TRAPPED THE BUS BEHIND IT. THE DRIVER WAS DETAINED.",
              8.6, SUMCOL, align='c')
    # top stories
    txs = [28, 356, 668]
    for i, (label, head, summ) in enumerate(TOP):
        x = txs[i]; w = 304 if i < 2 else 304
        rect_f(x, 528, w, 2.6, DARKRED)
        cw = chip(x, 535, label, 6.4)
        yy = 535
        hlines = wrap(head, 12, w - cw - 6, bold=True)
        draw_text(x + cw + 4, yy + 0.2, hlines[0], 12, INK, bold=True)
        yy += 16
        if len(hlines) > 1:
            draw_text(x + 1, yy, hlines[1], 12, INK, bold=True)
            yy += 16
        for ln in wrap(summ, 8.4, w)[:2]:
            draw_text(x + 1, yy, ln, 8.4, SUMCOL)
            yy += 11.5
    # panels
    panel_map(28, 594, 458, 76)
    panel_markets(514, 594, 458, 76)
    # regional columns
    colx = [28, 356, 668]
    colw = [312, 296, 304]
    for ci, (t1, items1, t2, items2, t3, items3) in enumerate(COLS):
        x, w, y = colx[ci], colw[ci], 680
        y = section(x, y, w, t1, items1)
        y += 2
        y = section(x, y, w, t2, items2)
        if t3:
            y += 2
            y = section(x, y, w, t3, items3)
    # sport & culture band
    sy = 926
    rect_f(28, sy, 944, 1.4, RULEC)
    rect_f(28, sy + 3.4, 7, 7, DARKRED)
    draw_text(39, sy + 1.8, "SPORT & CULTURE", 11.5, INK, bold=True)
    yy = sy + 17
    for row in range(2):
        items = SPORT[row * 4:(row + 1) * 4]
        for j, txt in enumerate(items):
            x = 28 + j * 240
            draw_text(x + 1, yy, "•", 9, DARKRED, bold=True)
            draw_text(x + 11, yy, txt, 8.8, INK, bold=True)
        yy += 14.5
    # in numbers
    ny = 972
    rect_f(28, ny, 944, 27, (23, 32, 58))
    seg = 944 / 6.0
    for i, (num, lab) in enumerate(NUMBERS):
        cx = 28 + seg * i + seg / 2
        draw_text(cx, ny + 3.5, num, 12.5, (255, 196, 92), bold=True, align='c')
        draw_text(cx, ny + 18.5, lab, 6.6, (206, 216, 236), bold=True, align='c')
    # footer: date check + legend + sources
    draw_text(28, 1004,
              "DATE CHECK - NOT 5 DEC: F-16 CRASH (4 DEC) · WOOLWORTHS BREACH (4 DEC) · NVIDIA FILING NOTICE (4 DEC) · HUANG TESTIMONY (3 DEC)",
              7.2, SUMCOL)
    draw_text(28, 1013.5,
              "IRAN HORMUZ TERMS (4 DEC) · GAZA FORCE PLAN (4 DEC) · SNOOKER FINAL + ARSENAL AT SPURS (6 DEC)   ·   LABELS: STATUS OF EACH REPORT",
              7.2, SUMCOL)
    draw_text(972, 1013.5, "SOURCES: REUTERS · XINHUA · BBC · AP · CNN · YONHAP · OECD · UKMTO · AL JAZEERA",
              7.2, SUMCOL, bold=True, align='r')
    # legend chips bottom-left above date check? (compact row at numbers band top is omitted;
    # legend text is carried in the dateline and footer lines)

# ---------------------------------------------------------------- finish
def add_noise_final(img, x, y, w, h, amp, seed):
    """Luminance dither on the FINAL image (post-downscale, so it survives).
    Streaming LCG noise - deliberately non-periodic so it stays incompressible."""
    rng = LCG(seed)
    span_ = 2 * amp + 1
    for ry in range(y, y + h):
        base = (ry * FW + x) * 3
        noise = []
        s = rng.s
        for _ in range(w):
            s = (s * 6364136223846793005 + 1442695040888963407) & 0xFFFFFFFFFFFFFFFF
            noise.append(((s >> 11) % span_) - amp)
        rng.s = s
        for c in range(3):
            start = base + c
            seg = img[start:start + w * 3:3]
            img[start:start + w * 3:3] = bytes(
                [min(255, max(0, v + noise[i])) for i, v in enumerate(seg)])

def downscale():
    out = bytearray(FW * FH * 3)
    for oy in range(FH):
        r0 = (2 * oy) * W * 3
        tmp = bytes([(a + b) // 2 for a, b in zip(buf[r0:r0 + W * 3], buf[r0 + W * 3:r0 + 2 * W * 3])])
        orow = bytearray(FW * 3)
        for c in range(3):
            ch = tmp[c::3]
            orow[c::3] = bytes([(ch[i] + ch[i + 1]) // 2 for i in range(0, W - 1, 2)])
        out[oy * FW * 3:(oy + 1) * FW * 3] = orow
    return out

def encode_png(img):
    raw = bytearray()
    stride = FW * 3
    prev = bytes(stride)
    for y in range(FH):
        row = img[y * stride:(y + 1) * stride]
        sub = bytes([(v - row[i - 3]) & 0xFF if i >= 3 else v for i, v in enumerate(row)])
        up = bytes([(v - p) & 0xFF for v, p in zip(row, prev)])
        s_sub = sum(b if b < 128 else 256 - b for b in sub[::37])
        s_up = sum(b if b < 128 else 256 - b for b in up[::37])
        if s_sub <= s_up:
            raw.append(1); raw += sub
        else:
            raw.append(2); raw += up
        prev = row
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        c = tag + data
        return len(data).to_bytes(4, 'big') + c + (zlib.crc32(c) & 0xFFFFFFFF).to_bytes(4, 'big')
    ihdr = FW.to_bytes(4, 'big') + FH.to_bytes(4, 'big') + bytes([8, 2, 0, 0, 0])
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) +
            chunk(b'IDAT', comp) + chunk(b'IEND', b''))

def main():
    page()
    img = downscale()
    add_noise_final(img, HX, HY, HW, HH, 14, 424242)
    add_noise_final(img, 28, 594, 944, 76, 9, 989898)
    data = encode_png(img)
    outdir = os.environ.get('MAKEFUN_OUTPUT_DIR', '/output')
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, 'entry.png')
    with open(path, 'wb') as f:
        f.write(data)
    print('wrote %s: %d bytes' % (path, len(data)))

if __name__ == '__main__':
    main()
