#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

A cream cat sits like a tiny saint, halo and all, gazing upward with huge
innocent eyes -- while a coffee moustache on its upper lip, a tipped-over mug
and a puddle reaching its paws tell the real story.

Pure Python standard library, fully deterministic (no randomness, no clock).
The scene is drawn supersampled at SS x resolution with a nonzero-winding
scanline rasterizer, box-filtered down to 1024 x 1024 and written as a PNG.
Output: $MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).
"""

import math
import os
import struct
import zlib

OUT = 1024          # final size
SS = 3              # supersampling factor (drawn at 3072 x 3072)
W = H = OUT * SS


# ---------------------------------------------------------------- canvas ---

class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)
        self._tabs = {}

    def _tab(self, c, a):
        key = (c, int(a * 1000))
        t = self._tabs.get(key)
        if t is None:
            t = bytes(min(255, max(0, int(v + (c - v) * a + 0.5))) for v in range(256))
            self._tabs[key] = t
        return t

    def _span(self, y, xa, xb, col, alpha):
        if xb <= xa:
            return
        base = (y * W) * 3
        if alpha >= 0.999:
            self.buf[base + xa * 3: base + xb * 3] = bytes(col) * (xb - xa)
        else:
            for k in range(3):
                s = base + xa * 3 + k
                e = base + xb * 3
                self.buf[s:e:3] = self.buf[s:e:3].translate(self._tab(col[k], alpha))

    def fill(self, contours, color, alpha=1.0):
        """Fill design-space contours (nonzero winding). color may be a
        tuple or a function of the design-space y coordinate."""
        if alpha <= 0.002:
            return
        rows = {}
        for pts in contours:
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                x0 *= SS; y0 *= SS; x1 *= SS; y1 *= SS
                if y0 == y1:
                    continue
                d = 1 if y1 > y0 else -1
                ya, yb = (y0, y1) if y0 < y1 else (y1, y0)
                r0 = max(0, math.ceil(ya - 0.5))
                r1 = min(H, math.ceil(yb - 0.5))
                if r1 <= r0:
                    continue
                k = (x1 - x0) / (y1 - y0)
                for y in range(r0, r1):
                    rows.setdefault(y, []).append((x0 + (y + 0.5 - y0) * k, d))
        const = not callable(color)
        for y, lst in rows.items():
            lst.sort()
            col = color if const else color((y + 0.5) / SS)
            col = tuple(int(c) for c in col)
            wind = 0
            start = 0.0
            for x, d in lst:
                if wind == 0:
                    start = x
                wind += d
                if wind == 0:
                    xa = max(0, math.ceil(start - 0.5))
                    xb = min(W, math.ceil(x - 0.5))
                    self._span(y, xa, xb, col, alpha)

    def downsample(self):
        L = W * 3
        out = bytearray()
        n = SS * SS
        half = n // 2
        for oy in range(OUT):
            rows = [self.buf[(oy * SS + i) * L:(oy * SS + i + 1) * L] for i in range(SS)]
            row = bytearray(OUT * 3)
            for k in range(3):
                sl = [r[k + 3 * j::3 * SS] for r in rows for j in range(SS)]
                row[k::3] = bytes([(s + half) // n for s in map(sum, zip(*sl))])
            out += row
        return out


def write_png(path, rgb, w, h):
    raw = bytearray()
    stride = w * 3
    prev = bytes(stride)
    for y in range(h):
        row = rgb[y * stride:(y + 1) * stride]
        up = bytes([(a - b) & 255 for a, b in zip(row, prev)])
        sub = bytes(row[:3]) + bytes([(a - b) & 255 for a, b in zip(row[3:], row)])
        cost_up = sum(v if v < 128 else 256 - v for v in up)
        cost_sub = sum(v if v < 128 else 256 - v for v in sub)
        if cost_up <= cost_sub:
            raw += b"\x02" + up
        else:
            raw += b"\x01" + sub
        prev = row

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


# ---------------------------------------------------------------- shapes ---

def ellipse(cx, cy, rx, ry, rot=0.0, n=None):
    if n is None:
        n = max(24, int((rx + ry) * 0.9))
    c, s = math.cos(rot), math.sin(rot)
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + x * c - y * s, cy + x * s + y * c))
    return pts


def circle(cx, cy, r):
    return ellipse(cx, cy, r, r)


def rrect(x0, y0, x1, y1, r):
    pts = []
    for cx, cy, a0 in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90),
                       (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
        for i in range(9):
            a = math.radians(a0 + i * 90 / 8)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def smooth_closed(ctrl, steps=14):
    """Closed Catmull-Rom spline through control points."""
    n = len(ctrl)
    pts = []
    for i in range(n):
        p0, p1, p2, p3 = ctrl[i - 1], ctrl[i], ctrl[(i + 1) % n], ctrl[(i + 2) % n]
        for s in range(steps):
            t = s / steps
            t2, t3 = t * t, t * t * t
            pts.append(tuple(0.5 * (2 * p1[k] + (-p0[k] + p2[k]) * t +
                                    (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 +
                                    (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                             for k in range(2)))
    return pts


def smooth_open(ctrl, steps=14):
    c = [ctrl[0]] + list(ctrl) + [ctrl[-1]]
    pts = []
    for i in range(1, len(c) - 2):
        p0, p1, p2, p3 = c[i - 1], c[i], c[i + 1], c[i + 2]
        for s in range(steps):
            t = s / steps
            t2, t3 = t * t, t * t * t
            pts.append(tuple(0.5 * (2 * p1[k] + (-p0[k] + p2[k]) * t +
                                    (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 +
                                    (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                             for k in range(2)))
    pts.append(ctrl[-1])
    return pts


def stroke(pts, w0, w1=None, cap=True):
    """Polygon outlining a polyline with width tapering w0 -> w1."""
    if w1 is None:
        w1 = w0
    n = len(pts)
    left, right = [], []
    for i in range(n):
        xa, ya = pts[max(0, i - 1)]
        xb, yb = pts[min(n - 1, i + 1)]
        dx, dy = xb - xa, yb - ya
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        hw = (w0 + (w1 - w0) * i / max(1, n - 1)) / 2
        x, y = pts[i]
        left.append((x + nx * hw, y + ny * hw))
        right.append((x - nx * hw, y - ny * hw))
    out = left[:]
    if cap:
        x, y = pts[-1]
        ex, ey = left[-1]
        a0 = math.atan2(ey - y, ex - x)
        r = w1 / 2
        for i in range(1, 8):
            a = a0 - math.pi * i / 8
            out.append((x + r * math.cos(a), y + r * math.sin(a)))
    out += right[::-1]
    if cap:
        x, y = pts[0]
        ex, ey = right[0]
        a0 = math.atan2(ey - y, ex - x)
        r = w0 / 2
        for i in range(1, 8):
            a = a0 - math.pi * i / 8
            out.append((x + r * math.cos(a), y + r * math.sin(a)))
    return out


def ring(pts, w):
    """Stroke of a closed contour (two opposite loops)."""
    n = len(pts)
    outer, inner = [], []
    for i in range(n):
        xa, ya = pts[i - 1]
        xb, yb = pts[(i + 1) % n]
        dx, dy = xb - xa, yb - ya
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        x, y = pts[i]
        outer.append((x + nx * w / 2, y + ny * w / 2))
        inner.append((x - nx * w / 2, y - ny * w / 2))
    return [outer, inner[::-1]]


def arc(cx, cy, rx, ry, a0, a1, n=40):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def mirror(pts, cx=512):
    return [(2 * cx - x, y) for x, y in pts]


def lerp(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def vgrad(y0, c0, y1, c1):
    return lambda y: lerp(c0, c1, (y - y0) / (y1 - y0))


def glow(cv, cx, cy, rx, ry, col, alpha, layers=40):
    """Soft radial light built from stacked translucent ellipses."""
    for i in range(layers):
        f = 1.0 - i / layers
        cv.fill([ellipse(cx, cy, rx * f, ry * f)], col, alpha / layers * 1.6)


# ----------------------------------------------------------------- scene ---

CREAM = (244, 224, 186)
CREAM_HI = (253, 243, 222)
CREAM_SH = (219, 188, 140)
LINE = (122, 82, 50)
COFFEE = (92, 50, 24)
COFFEE_DK = (58, 30, 14)
COFFEE_HI = (196, 140, 88)
MUG = (54, 128, 146)
MUG_DK = (32, 86, 102)
MUG_HI = (120, 186, 198)


def background(cv):
    # warm kitchen wall
    cv.fill([[(0, 0), (1024, 0), (1024, 620), (0, 620)]],
            vgrad(0, (236, 196, 146), 620, (247, 220, 178)))
    # window light falling on the wall (upper left)
    glow(cv, 230, 210, 330, 260, (255, 246, 222), 0.55)
    for x0, y0 in ((110, 80), (232, 80), (110, 212), (232, 212)):
        cv.fill([rrect(x0, y0, x0 + 108, y0 + 118, 6)], (255, 247, 226), 0.28)
    # tile backsplash
    cv.fill([[(0, 470), (1024, 470), (1024, 620), (0, 620)]], (250, 230, 196), 0.45)
    for y in (470, 520, 570):
        cv.fill([[(0, y - 1.5), (1024, y - 1.5), (1024, y + 1.5), (0, y + 1.5)]], (200, 160, 118), 0.35)
    for r, y in enumerate((470, 520, 570)):
        off = 0 if r % 2 == 0 else 50
        for x in range(off, 1024, 100):
            cv.fill([[(x - 1.5, y), (x + 1.5, y), (x + 1.5, y + 50), (x - 1.5, y + 50)]],
                    (200, 160, 118), 0.35)
    # soft light behind the saint
    glow(cv, 512, 330, 420, 360, (255, 245, 214), 0.5, layers=60)
    # table
    cv.fill([[(0, 620), (1024, 620), (1024, 1024), (0, 1024)]],
            vgrad(620, (214, 152, 98), 1024, (166, 102, 58)))
    cv.fill([[(0, 618), (1024, 618), (1024, 630), (0, 630)]], (120, 72, 40), 0.55)
    cv.fill([[(0, 630), (1024, 630), (1024, 650), (0, 650)]], (110, 64, 34), 0.18)
    # wood grain
    for i, (y, amp, ph) in enumerate(((680, 6, 0.0), (735, 8, 1.3), (800, 7, 2.1),
                                       (870, 10, 0.7), (950, 9, 2.8), (1000, 6, 1.9))):
        pts = [(x, y + amp * math.sin(x / 140.0 + ph) + (x / 1024.0) * (i - 2) * 4)
               for x in range(-20, 1050, 16)]
        cv.fill([stroke(pts, 3.0 + i * 0.4, cap=False)], (130, 78, 40), 0.18)
    # warm light pool on the table
    glow(cv, 520, 760, 460, 150, (255, 222, 170), 0.35)


def shadows(cv):
    glow(cv, 520, 815, 250, 46, (70, 36, 16), 0.45, layers=10)


def puddle(cv):
    blobs = [(712, 884, 40, 28), (660, 878, 70, 30), (590, 862, 86, 30), (520, 842, 120, 26),
             (420, 846, 50, 14), (640, 905, 60, 20), (720, 918, 44, 16), (560, 892, 40, 14)]
    rim = [ellipse(x, y, rx + 4, ry + 3) for x, y, rx, ry in blobs]
    body = [ellipse(x, y, rx, ry) for x, y, rx, ry in blobs]
    cv.fill(rim, COFFEE_DK, 0.95)
    cv.fill(body, vgrad(810, (78, 42, 20), 930, (104, 58, 28)), 0.96)
    # droplets
    for x, y, r in ((790, 955, 7), (812, 944, 4), (360, 858, 6), (342, 866, 3.5), (470, 880, 4)):
        cv.fill([ellipse(x, y, r * 1.6, r)], COFFEE, 0.95)
    # glossy highlights
    cv.fill([ellipse(612, 866, 40, 6, rot=-0.08)], COFFEE_HI, 0.55)
    cv.fill([ellipse(680, 876, 18, 4)], COFFEE_HI, 0.5)
    cv.fill([ellipse(520, 840, 50, 5)], COFFEE_HI, 0.35)
    cv.fill([ellipse(650, 908, 22, 3.5)], (230, 190, 140), 0.45)


def tail(cv):
    pts = smooth_open([(395, 770), (330, 812), (268, 806), (238, 768), (250, 726), (282, 712)], 10)
    cv.fill([stroke(pts, 54, 40)], LINE)
    cv.fill([stroke(pts, 47, 33)], vgrad(700, CREAM, 820, CREAM_SH))
    tip = pts[-14:]
    cv.fill([stroke(tip, 35, 31)], (226, 196, 150), 0.9)


def body(cv):
    ctrl = [(512, 455), (596, 470), (648, 540), (676, 640), (686, 740), (656, 806),
            (512, 820), (368, 806), (338, 740), (348, 640), (376, 540), (428, 470)]
    pts = smooth_closed(ctrl)
    cv.fill([pts], vgrad(470, CREAM_HI, 820, CREAM))
    # side shading
    cv.fill([ellipse(650, 690, 40, 120, rot=-0.15)], CREAM_SH, 0.35)
    cv.fill([ellipse(374, 690, 40, 120, rot=0.15)], CREAM_SH, 0.35)
    # haunches
    for cx in (408, 616):
        cv.fill([ellipse(cx, 752, 84, 66)], CREAM_SH, 0.35)
    cv.fill([stroke(arc(408, 752, 84, 66, 215, 300), 4, cap=True)], LINE, 0.55)
    cv.fill([stroke(arc(616, 752, 84, 66, 240, 325), 4, cap=True)], LINE, 0.55)
    # chest bib
    cv.fill([ellipse(512, 610, 92, 130)], CREAM_HI, 0.85)
    for i, y in enumerate((560, 600, 640)):
        cv.fill([stroke([(490 - i * 4, y), (512, y + 14), (534 + i * 4, y)], 3, cap=True)],
                (225, 200, 160), 0.6)
    cv.fill(ring(pts, 5), LINE)


def front_legs(cv):
    for x0 in (452, 522):
        leg = rrect(x0, 580, x0 + 50, 810, 24)
        cv.fill([leg], vgrad(580, CREAM_HI, 810, CREAM))
    # inner/outer leg contours
    for x in (452, 502, 522, 572):
        cv.fill([stroke([(x, 650), (x, 790)], 4)], LINE, 0.8)
    # paws, neatly together
    for cx in (476, 548):
        p = ellipse(cx, 806, 40, 23)
        cv.fill([p], CREAM_HI)
        cv.fill(ring(p, 4), LINE)
        for dx in (-12, 12):
            cv.fill([stroke([(cx + dx, 790), (cx + dx, 803)], 3.5)], LINE, 0.8)


def halo(cv):
    for i in range(10):
        f = 1 + i * 0.09
        cv.fill(ring(ellipse(512, 118, 104 * f, 26 * f), 14 + i * 5), (255, 236, 150), 0.06)
    e = ellipse(512, 118, 104, 26)
    cv.fill(ring(e, 17), (214, 160, 40))
    cv.fill(ring(e, 11), (255, 216, 92))
    cv.fill([stroke(arc(512, 118, 104, 26, 200, 300), 4)], (255, 248, 200), 0.9)


def head(cv):
    # ears
    for side in (1, -1):
        ear = [(512 + side * (x - 512), y) for x, y in
               smooth_closed([(352, 300), (336, 205), (350, 158), (390, 178), (462, 236)], 8)]
        inner = [(512 + side * (x - 512), y) for x, y in
                 smooth_closed([(368, 282), (358, 212), (366, 184), (394, 198), (440, 240)], 8)]
        cv.fill([ear], CREAM)
        cv.fill(ring(ear, 5), LINE)
        cv.fill([inner], (240, 176, 164))
        cv.fill([[(512 + side * (x - 512), y) for x, y in ellipse(378, 230, 12, 30, rot=-0.3)]],
                (252, 210, 196), 0.6)
    ctrl = [(512, 212), (604, 222), (670, 270), (704, 360), (694, 436), (642, 494),
            (512, 520), (382, 494), (330, 436), (320, 360), (354, 270), (420, 222)]
    pts = smooth_closed(ctrl)
    cv.fill([pts], vgrad(212, CREAM_HI, 520, CREAM))
    # cheek fluff tufts
    for side in (1, -1):
        tuft = [(512 + side * (x - 512), y) for x, y in
                [(694, 420), (722, 448), (690, 452), (708, 474), (672, 478), (680, 430)]]
        cv.fill([tuft], CREAM)
    cv.fill(ring(pts, 5), LINE)
    # forehead stripes
    for x0, x1 in ((486, 492), (512, 512), (538, 532)):
        cv.fill([stroke([(x0, 228), (x1, 276)], 11, 2)], (222, 180, 120), 0.8)
    # rosy cheeks
    for cx in (398, 626):
        glow(cv, cx, 452, 42, 22, (246, 160, 150), 0.45, layers=6)


def eyes(cv):
    for side in (1, -1):
        cx, cy = 512 + side * 72, 366
        # pleading brows (inner ends raised)
        brow = [(512 + side * 28, 292), (512 + side * 62, 288), (512 + side * 100, 302)]
        cv.fill([stroke(smooth_open(brow, 8), 8, 4)], (200, 150, 96), 0.85)
        cv.fill([ellipse(cx, cy, 60, 64)], (52, 34, 24))
        cv.fill([ellipse(cx, cy, 55, 59)], vgrad(cy - 59, (112, 160, 82), cy + 59, (190, 214, 118)))
        # big pupil, shifted up = gazing heavenward
        cv.fill([ellipse(cx + side * 2, cy - 18, 40, 42)], (28, 20, 18))
        # sparkles
        cv.fill([circle(cx - 16, cy - 38, 15)], (255, 255, 255))
        cv.fill([circle(cx + 15, cy - 6, 7)], (255, 255, 255))
        cv.fill([circle(cx - 4, cy + 34, 5)], (255, 255, 255), 0.7)
        # upper lid line
        cv.fill([stroke(arc(cx, cy, 61, 65, 200, 340), 6)], (52, 34, 24))


def muzzle(cv):
    for cx in (486, 538):
        cv.fill([ellipse(cx, 452, 36, 27)], (254, 247, 232))
    cv.fill([ellipse(512, 486, 28, 18)], (254, 247, 232))


def moustache(cv):
    # the incriminating coffee moustache (handlebar shaped)
    # smooth handlebar: thick under the nose, curling up at both tips
    half = [(546, 438), (584, 444), (610, 456), (626, 446), (630, 430), (642, 440),
            (634, 466), (604, 478), (568, 472), (536, 478)]
    ctrl = [(512, 446)] + half + [(512, 486)] + mirror(half)[::-1]
    shape = smooth_closed(ctrl, 10)
    cv.fill(ring(shape, 3), COFFEE_DK, 0.9)
    cv.fill([shape], vgrad(436, (118, 68, 34), 486, COFFEE), 0.94)
    cv.fill([stroke(smooth_open([(530, 450), (566, 452), (600, 466)], 6), 4, 1)], COFFEE_HI, 0.5)
    cv.fill([stroke(smooth_open([(494, 450), (458, 452), (424, 466)], 6), 4, 1)], COFFEE_HI, 0.5)
    # drips
    for x, y0, y1, r in ((474, 476, 500, 6), (556, 474, 494, 5), (522, 480, 512, 6.5)):
        cv.fill([stroke([(x, y0), (x + 1, y1)], 8, 6)], COFFEE, 0.9)
        cv.fill([ellipse(x + 1, y1 + 2, r, r * 1.15)], COFFEE, 0.92)
        cv.fill([circle(x - 1, y1, r * 0.35)], COFFEE_HI, 0.7)


def nose_mouth(cv):
    nose = smooth_closed([(494, 418), (530, 418), (512, 440)], 8)
    cv.fill([nose], (226, 132, 130))
    cv.fill([circle(506, 423, 4)], (250, 200, 196))
    for side in (1, -1):
        m = smooth_open([(512, 440), (512 + side * 6, 456), (512 + side * 22, 460),
                         (512 + side * 32, 452)], 8)
        cv.fill([stroke(m, 4.5)], (60, 34, 20))


def whiskers(cv):
    for side in (1, -1):
        for i, (ty, bend) in enumerate(((420, -14), (452, -4), (488, 8))):
            p = smooth_open([(512 + side * 70, 452 + i * 8),
                             (512 + side * 140, 444 + i * 10 + bend),
                             (512 + side * 214, ty)], 10)
            cv.fill([stroke(p, 5, 2)], (150, 112, 76), 0.6)
            cv.fill([stroke(p, 3, 1)], (255, 252, 244))
        # a coffee bead on a whisker tip
    cv.fill([ellipse(712, 426, 6, 7)], COFFEE, 0.92)


def mug(cv):
    # shadow
    glow(cv, 805, 936, 110, 16, (60, 30, 12), 0.6, layers=8)
    # lying on its side, open mouth facing the cat
    body = [(726, 820), (868, 820)] + arc(868, 876, 22, 56, -90, 90)[1:-1] + [(868, 932), (726, 932)]
    cv.fill([body], vgrad(820, MUG_HI, 932, MUG_DK))
    cv.fill([ellipse(868, 876, 22, 56)], vgrad(820, MUG, 932, MUG_DK))
    # cream stripe
    cv.fill([[(800, 820), (822, 820)] + arc(822, 876, 4, 56, -90, 90)[1:-1] +
             [(822, 932), (800, 932)] + arc(800, 876, 4, 56, 90, 270)[1:-1]],
            vgrad(820, (250, 238, 214), 932, (196, 176, 150)))
    # handle on top
    h = arc(842, 820, 34, 40, 180, 360, 30)
    cv.fill([stroke(h, 17)], MUG_DK)
    cv.fill([stroke(h, 9)], MUG)
    # body highlight
    cv.fill([stroke([(740, 838), (860, 838)], 7)], (220, 246, 250), 0.55)
    # outline
    cv.fill(ring(body, 4), (24, 60, 72))
    # rim and dark coffee interior
    cv.fill([ellipse(726, 876, 26, 57)], (236, 246, 246))
    cv.fill(ring(ellipse(726, 876, 26, 57), 4), (24, 60, 72))
    cv.fill([ellipse(728, 878, 19, 49)], (44, 22, 10))
    cv.fill([ellipse(722, 900, 12, 22)], COFFEE, 0.9)
    # coffee still pouring out of the lip
    pour = [(708, 896), (726, 904), (720, 926), (690, 932), (676, 914)]
    cv.fill([smooth_closed(pour, 6)], COFFEE)


def render():
    cv = Canvas()
    background(cv)
    shadows(cv)
    puddle(cv)
    tail(cv)
    body(cv)
    front_legs(cv)
    head(cv)
    eyes(cv)
    muzzle(cv)
    moustache(cv)
    nose_mouth(cv)
    whiskers(cv)
    halo(cv)
    mug(cv)
    return cv.downsample()


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    write_png(path, render(), OUT, OUT)
    print(path)


if __name__ == "__main__":
    main()
