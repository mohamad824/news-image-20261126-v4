#!/usr/bin/env python3
"""news-image-20261126 v4 — one-page broadsheet, 1024x1024 PNG.
Stdlib only. Inputs (atlas PNGs + metrics) resolve from this file's own
directory; the PNG is written to MAKEFUN_OUTPUT_DIR (fallback /output).
"""
import json
import math
import os
import struct
import sys
import zlib

BASE = os.path.dirname(os.path.abspath(__file__))
W, H = 1024, 1024

# ---------------------------------------------------------------- PNG decode
def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def read_png_gray(path):
    """Minimal PNG decoder: 8-bit, non-interlaced, colour types 0/2/6.
    Returns (width, height, bytearray of gray values)."""
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a png"
    pos, w, h, bitd, ctype, idat = 8, 0, 0, 0, 0, b""
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            w, h, bitd, ctype = struct.unpack(">IIBB", chunk[:10])
            assert bitd == 8, "need 8-bit png"
        elif typ == b"IDAT":
            idat += chunk
        elif typ == b"IEND":
            break
        pos += 12 + ln
    assert ctype in (0, 2, 6), "unsupported colour type %d" % ctype
    bpp = {0: 1, 2: 3, 6: 4}[ctype]
    raw = zlib.decompress(idat)
    stride = w * bpp
    out = bytearray(w * h)
    prev = bytearray(stride)
    p = 0
    for y in range(h):
        f = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                line[i] = (line[i] + _paeth(a, b, c)) & 255
        for x in range(w):
            if ctype == 0:
                out[y * w + x] = line[x]
            elif ctype == 2:
                out[y * w + x] = line[x * 3]
            else:
                out[y * w + x] = line[x * 4 + 3]  # alpha channel
        prev = line
    return w, h, out


# ---------------------------------------------------------------- PNG encode
def write_png(path, w, h, rgb):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += rgb[y * w * 3:(y + 1) * w * 3]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(typ, payload):
        c = struct.pack(">I", len(payload)) + typ + payload
        return c + struct.pack(">I", zlib.crc32(typ + payload) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)
        self.fill_rect(0, 0, w, h, bg)

    def set(self, x, y, rgb):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(rgb)

    def blend(self, x, y, rgb, a):
        """a in 0..255"""
        if a <= 0 or not (0 <= x < self.w and 0 <= y < self.h):
            return
        if a >= 255:
            self.set(x, y, rgb)
            return
        i = (y * self.w + x) * 3
        for k in range(3):
            self.px[i + k] = (rgb[k] * a + self.px[i + k] * (255 - a)) // 255

    def fill_rect(self, x, y, w, h, rgb):
        x0, y0 = max(0, int(x)), max(0, int(y))
        x1, y1 = min(self.w, int(x + w)), min(self.h, int(y + h))
        for yy in range(y0, y1):
            base = (yy * self.w + x0) * 3
            row = bytes(rgb) * (x1 - x0)
            self.px[base:base + (x1 - x0) * 3] = row

    def rect(self, x, y, w, h, rgb, t=1):
        self.fill_rect(x, y, w, t, rgb)
        self.fill_rect(x, y + h - t, w, t, rgb)
        self.fill_rect(x, y, t, h, rgb)
        self.fill_rect(x + w - t, y, t, h, rgb)

    def hline(self, x, y, w, rgb, t=1):
        self.fill_rect(x, y, w, t, rgb)

    def vline(self, x, y, h, rgb, t=1):
        self.fill_rect(x, y, t, h, rgb)

    def circle(self, cx, cy, r, rgb):
        r = int(r)
        for dy in range(-r, r + 1):
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            self.fill_rect(cx - dx, cy + dy, dx * 2 + 1, 1, rgb)

    def ring(self, cx, cy, r, rgb, t=2):
        for k in range(t):
            rr = r - k
            for dy in range(-rr, rr + 1):
                dx = int(math.sqrt(max(0, rr * rr - dy * dy)))
                self.set(cx - dx, cy + dy, rgb)
                self.set(cx + dx, cy + dy, rgb)

    def ellipse(self, cx, cy, rx, ry, rgb):
        for dy in range(-int(ry), int(ry) + 1):
            if abs(dy) > ry:
                continue
            dx = int(rx * math.sqrt(max(0.0, 1.0 - (dy / ry) ** 2)))
            self.fill_rect(cx - dx, cy + dy, dx * 2 + 1, 1, rgb)

    def polygon(self, pts, rgb):
        """Scanline fill of a simple polygon (list of (x, y))."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    t = (y - y1) / (y2 - y1)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.fill_rect(int(xs[i]), y, max(1, int(xs[i + 1]) - int(xs[i])), 1, rgb)

    def line(self, x1, y1, x2, y2, rgb, t=1):
        steps = int(max(abs(x2 - x1), abs(y2 - y1))) + 1
        for i in range(steps + 1):
            f = i / max(1, steps)
            x = int(x1 + (x2 - x1) * f)
            y = int(y1 + (y2 - y1) * f)
            if t <= 1:
                self.set(x, y, rgb)
            else:
                self.circle(x, y, t // 2, rgb)

    def polyline(self, pts, rgb, t=1):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], rgb, t)


# ---------------------------------------------------------------- text engine
class Fonts:
    def __init__(self, base):
        with open(os.path.join(base, "metrics.json")) as f:
            self.meta = json.load(f)
        self.atlas = {}
        self.asc = {}
        for face in ("regular", "bold"):
            w, h, g = read_png_gray(os.path.join(base, "atlas-%s.png" % face))
            self.atlas[face] = (w, h, g)
            self.asc[face] = self.meta["faces"][face]["ascent"]
        self.size = self.meta["size"]
        self._cache = {}

    def _glyph_bitmap(self, face, ch, size):
        key = (face, ch, size)
        if key in self._cache:
            return self._cache[key]
        g = self.meta["faces"][face]["glyphs"].get(ch)
        if g is None:
            g = self.meta["faces"][face]["glyphs"]["?"]
        aw, ah, data = self.atlas[face]
        sc = size / self.size
        w = max(1, int(round(g["w"] * sc)))
        h = max(1, int(round(g["h"] * sc)))
        bmp = bytearray(w * h)
        if g["w"] > 0 and g["h"] > 0:
            for dy in range(h):
                sy = (dy + 0.5) / sc - 0.5
                y0 = int(math.floor(sy))
                fy = sy - y0
                for dx in range(w):
                    sx = (dx + 0.5) / sc - 0.5
                    x0 = int(math.floor(sx))
                    fx = sx - x0

                    def at(xx, yy):
                        xx = min(max(0, xx), g["w"] - 1)
                        yy = min(max(0, yy), g["h"] - 1)
                        return data[(g["y"] + yy) * aw + (g["x"] + xx)]

                    v = (at(x0, y0) * (1 - fx) * (1 - fy)
                         + at(x0 + 1, y0) * fx * (1 - fy)
                         + at(x0, y0 + 1) * (1 - fx) * fy
                         + at(x0 + 1, y0 + 1) * fx * fy)
                    bmp[dy * w + dx] = int(v)
        res = (w, h, bmp, g["ox"] * sc, (g["oy"] - self.asc[face]) * sc, g["adv"] * sc)
        self._cache[key] = res
        return res

    def width(self, text, size, face="regular"):
        return sum(self._glyph_bitmap(face, ch, size)[5] for ch in text)

    def draw(self, cv, x, y_baseline, text, size, face, rgb):
        """x = left pen position (float ok); returns end x."""
        pen = float(x)
        for ch in text:
            w, h, bmp, ox, oy, adv = self._glyph_bitmap(face, ch, size)
            gx = int(round(pen + ox))
            gy = int(round(y_baseline + oy))
            for dy in range(h):
                row = gy + dy
                if row < 0 or row >= cv.h:
                    continue
                for dx in range(w):
                    a = bmp[dy * w + dx]
                    if a:
                        cv.blend(gx + dx, row, rgb, a)
            pen += adv
        return pen

    def wrap(self, text, width, size, face="regular"):
        """Greedy word wrap; returns list of lines, each fits width."""
        lines = []
        for para in text.split("\n"):
            words = para.split(" ")
            cur = ""
            for wd in words:
                trial = wd if not cur else cur + " " + wd
                if self.width(trial, size, face) <= width or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = wd
            if cur:
                lines.append(cur)
        return lines


# ---------------------------------------------------------------- palette
PAGE = (253, 253, 249)
INK = (17, 17, 17)
SCARLET = (193, 18, 31)
TEAL = (14, 95, 92)
TEAL_DK = (10, 74, 71)
TEAL_LT = (226, 239, 236)
GOLD = (176, 120, 20)
GREY = (102, 102, 100)
LGREY = (216, 216, 210)
WHITE = (255, 255, 255)
PANEL = (255, 255, 255)
NAVY = (27, 42, 74)
CREAM = (247, 232, 213)
PALE_AMBER = (250, 238, 220)
PALE_RED = (250, 228, 228)
PALE_GREEN = (228, 240, 232)
LAND = (31, 122, 109)


# ---------------------------------------------------------------- illustrations
def star(cv, cx, cy, r, rgb):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    cv.polygon(pts, rgb)


def person(cv, x, y, s, suit, skin=(214, 178, 140), hair=(40, 40, 40)):
    """Simple seated/standing figure: head circle + torso trapezoid."""
    cv.circle(x, y, int(5 * s), skin)
    cv.polygon([(x - int(6 * s), y + int(5 * s)), (x + int(6 * s), y + int(5 * s)),
                (x + int(8 * s), y + int(20 * s)), (x - int(8 * s), y + int(20 * s))], suit)
    cv.ellipse(x, y - int(2 * s), int(5 * s), int(3 * s), hair)


def draw_eu_summit(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, TEAL_LT)
    # EU circle of gold stars on a teal disc, top right
    cx, cy, r = x + w - 42, y + 34, 30
    cv.circle(cx, cy, r, TEAL)
    for i in range(12):
        a = -math.pi / 2 + i * math.pi / 6
        star(cv, int(cx + 21 * math.cos(a)), int(cy + 21 * math.sin(a)), 4, (255, 209, 0))
    # long summit table
    cv.fill_rect(x + 18, y + 58, w - 36, 10, (122, 84, 52))
    cv.fill_rect(x + 18, y + 68, w - 36, 3, (90, 60, 36))
    # leaders seated behind the table
    suits = [(30, 60, 130), (120, 40, 40), (60, 60, 60), (150, 90, 30),
             (40, 90, 120), (100, 100, 100)]
    for i, s in enumerate(suits):
        px = x + 30 + i * 42
        person(cv, px, y + 44, 1.0, s)
    # name plates + papers on the table
    for i in range(6):
        cv.fill_rect(x + 26 + i * 42, y + 60, 14, 5, WHITE)
    # figures integrated into the picture
    cv.fill_rect(x + 8, y + 6, 74, 16, SCARLET)
    cv.fill_rect(x + w - 96, y + h - 20, 88, 14, INK)
    return "euros"


def draw_brent(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, PALE_AMBER)
    # refinery: towers, tanks, flare
    cv.fill_rect(x + 14, y + h - 46, 16, 46, (90, 90, 95))
    cv.fill_rect(x + 34, y + h - 34, 20, 34, (120, 120, 126))
    cv.fill_rect(x + 58, y + h - 26, 26, 26, (150, 150, 156))
    cv.fill_rect(x + 88, y + h - 40, 10, 40, (90, 90, 95))
    cv.ellipse(x + 22, y + h - 50, 8, 5, (90, 90, 95))
    cv.ellipse(x + 44, y + h - 38, 10, 6, (120, 120, 126))
    cv.ellipse(x + 71, y + h - 30, 13, 8, (150, 150, 156))
    # flare flame
    cv.polygon([(x + 90, y + h - 42), (x + 96, y + h - 56), (x + 102, y + h - 42)],
               (255, 140, 0))
    cv.polygon([(x + 93, y + h - 42), (x + 96, y + h - 50), (x + 99, y + h - 42)],
               (255, 210, 0))
    # smoke
    cv.circle(x + 22, y + h - 56, 5, (190, 190, 190))
    cv.circle(x + 30, y + h - 62, 6, (200, 200, 200))
    # rising Brent chart
    pts = [(x + 130, y + 62), (x + 165, y + 52), (x + 195, y + 56),
           (x + 230, y + 38), (x + 265, y + 40), (x + 300, y + 16)]
    cv.polyline(pts, SCARLET, 3)
    cv.polygon([(x + 300, y + 16), (x + 288, y + 14), (x + 296, y + 26)], SCARLET)
    # chart grid dots
    for gy in (y + 20, y + 40, y + 60):
        cv.hline(x + 130, gy, 178, (220, 205, 185), 1)


def draw_kyiv(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, NAVY)
    # stars
    for sx, sy in [(30, 12), (70, 22), (120, 10), (180, 18), (240, 12), (290, 24),
                   (50, 34), (150, 30), (210, 34), (270, 8)]:
        cv.circle(x + sx, y + sy, 1, (255, 255, 255))
    # moon
    cv.circle(x + w - 30, y + 16, 9, (250, 240, 190))
    # skyline
    heights = [34, 52, 40, 62, 46, 70, 38, 56, 44, 66, 36, 50]
    bx = x + 6
    for i, hh in enumerate(heights):
        bw = 22
        cv.fill_rect(bx, y + h - hh, bw, hh, (12, 20, 44))
        for wy in range(y + h - hh + 6, y + h - 6, 9):
            for wx in (bx + 5, bx + 13):
                if (wx + wy) % 3 == 0:
                    cv.fill_rect(wx, wy, 3, 4, (255, 200, 90))
        bx += bw + 3
    # mall silhouette (low wide block, centre-right) with lit sign
    cv.fill_rect(x + 150, y + h - 26, 96, 26, (20, 32, 64))
    cv.fill_rect(x + 150, y + h - 30, 96, 4, (255, 200, 90))
    for wx in range(x + 158, x + 240, 12):
        cv.fill_rect(wx, y + h - 20, 6, 8, (255, 200, 90))
    # defence streaks: bright interceptors rising
    cv.line(x + 60, y + h - 10, x + 90, y + 18, (255, 220, 120), 2)
    cv.line(x + 200, y + h - 8, x + 235, y + 12, (255, 220, 120), 2)
    cv.line(x + 270, y + h - 12, x + 285, y + 30, (255, 180, 80), 2)
    # burst flashes
    star(cv, x + 92, y + 16, 7, (255, 240, 160))
    star(cv, x + 237, y + 10, 6, (255, 240, 160))
    # smoke trails (thin grey arcs)
    cv.line(x + 40, y + 40, x + 70, y + 26, (140, 150, 180), 1)
    cv.line(x + 180, y + 44, x + 215, y + 28, (140, 150, 180), 1)


def draw_bank(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, PALE_GREEN)
    # bank building
    cv.polygon([(x + 8, y + 14), (x + w // 2, y + 2), (x + w - 8, y + 14)], TEAL_DK)
    cv.fill_rect(x + 12, y + 16, w - 24, 4, TEAL_DK)
    for i in range(4):
        cv.fill_rect(x + 18 + i * 14, y + 20, 6, h - 22, TEAL)
    cv.fill_rect(x + 8, y + h - 4, w - 16, 4, TEAL_DK)
    # up arrow + 3.25%
    cv.line(x + w - 46, y + 22, x + w - 30, y + 8, SCARLET, 3)
    cv.polygon([(x + w - 30, y + 6), (x + w - 38, y + 12), (x + w - 24, y + 12)], SCARLET)


def draw_markets(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, PALE_GREEN)
    # rising bars
    vals = [10, 16, 14, 22, 30, 38]
    for i, v in enumerate(vals):
        cv.fill_rect(x + 10 + i * 12, y + h - 4 - v, 8, v, TEAL if i % 2 == 0 else SCARLET)
    # arrow line
    cv.polyline([(x + 84, y + 30), (x + 104, y + 22), (x + 122, y + 24),
                 (x + 142, y + 12), (x + 168, y + 8)], SCARLET, 2)
    cv.polygon([(x + 168, y + 8), (x + 156, y + 6), (x + 164, y + 16)], SCARLET)


def draw_tariff(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, PALE_RED)
    bars = [("TW", 15, TEAL), ("CN", 20, GOLD), ("VN", 35, SCARLET)]
    for i, (lab, v, col) in enumerate(bars):
        bh = int(v * 0.75)
        bx = x + 22 + i * 52
        cv.fill_rect(bx, y + h - 6 - bh, 34, bh, col)
        cv.fill_rect(bx, y + h - 6 - bh - 2, 34, 2, INK)


def draw_storm(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (222, 232, 240))
    # storm cloud
    cv.ellipse(x + 40, y + 12, 26, 12, (90, 100, 115))
    cv.ellipse(x + 62, y + 8, 22, 13, (70, 80, 95))
    cv.ellipse(x + 84, y + 13, 20, 10, (90, 100, 115))
    # rain
    for i in range(8):
        rx = x + 30 + i * 12
        cv.line(rx, y + 26, rx - 3, y + 36, (60, 110, 160), 1)
    # lightning
    cv.polygon([(x + 150, y + 8), (x + 142, y + 24), (x + 149, y + 24),
                (x + 142, y + 38), (x + 158, y + 18), (x + 151, y + 18)], (255, 200, 0))
    # parade balloon (round, red)
    cv.circle(x + 160, y + 26, 10, SCARLET)
    cv.fill_rect(x + 158, y + 36, 4, 6, SCARLET)


def draw_gold(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (250, 242, 214))
    # gold bars stack
    for i, (bx, by) in enumerate([(16, 22), (34, 22), (25, 12)]):
        cv.polygon([(x + bx, y + by + 8), (x + bx + 3, y + by), (x + bx + 15, y + by),
                    (x + bx + 18, y + by + 8)], (212, 160, 20))
        cv.fill_rect(x + bx, y + by + 8, 18, 3, (170, 125, 10))
    # watch/price line
    cv.polyline([(x + 90, y + 28), (x + 110, y + 20), (x + 128, y + 26),
                 (x + 148, y + 14), (x + 172, y + 16)], (150, 110, 10), 2)
    cv.circle(x + 172, y + 16, 3, SCARLET)


def draw_fire(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (40, 36, 34))
    # road
    cv.fill_rect(x, y + h - 12, w, 12, (70, 70, 70))
    cv.fill_rect(x + 10, y + h - 7, 16, 2, (255, 255, 255))
    cv.fill_rect(x + 60, y + h - 7, 16, 2, (255, 255, 255))
    cv.fill_rect(x + 110, y + h - 7, 16, 2, (255, 255, 255))
    # tanker truck
    cv.fill_rect(x + 60, y + h - 26, 56, 12, (180, 180, 180))
    cv.ellipse(x + 88, y + h - 26, 28, 7, (200, 200, 200))
    cv.fill_rect(x + 116, y + h - 26, 18, 12, (200, 60, 40))
    cv.circle(x + 70, y + h - 12, 4, INK)
    cv.circle(x + 106, y + h - 12, 4, INK)
    cv.circle(x + 126, y + h - 12, 4, INK)
    # flames
    cv.polygon([(x + 66, y + h - 26), (x + 76, y + 4), (x + 86, y + h - 26)], (255, 140, 0))
    cv.polygon([(x + 72, y + h - 26), (x + 78, y + 12), (x + 84, y + h - 26)], (255, 210, 0))
    cv.polygon([(x + 130, y + h - 26), (x + 136, y + 12), (x + 142, y + h - 26)], (255, 140, 0))


def draw_court(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, PALE_GREEN)
    cv.polygon([(x + 20, y + 10), (x + w // 2, y + 2), (x + w - 20, y + 10)], TEAL_DK)
    for i in range(4):
        cv.fill_rect(x + 26 + i * 16, y + 12, 6, h - 16, TEAL)
    cv.fill_rect(x + 18, y + h - 5, w - 36, 4, TEAL_DK)
    # gavel
    cv.line(x + 130, y + 12, x + 152, y + 26, (120, 80, 40), 3)
    cv.fill_rect(x + 146, y + 8, 16, 7, (90, 60, 30))


def draw_tokyo(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, PALE_AMBER)
    # freight ship
    cv.polygon([(x + 14, y + 22), (x + 90, y + 22), (x + 80, y + 32), (x + 24, y + 32)],
               (60, 60, 70))
    cv.fill_rect(x + 58, y + 10, 18, 12, (120, 60, 50))
    cv.fill_rect(x + 30, y + 14, 12, 8, SCARLET)
    cv.fill_rect(x + 44, y + 14, 12, 8, TEAL)
    # waves
    for i in range(4):
        cv.line(x + 10 + i * 22, y + 34, x + 24 + i * 22, y + 34, (60, 110, 160), 2)
    # rising arrow
    cv.line(x + 120, y + 28, x + 150, y + 10, SCARLET, 3)
    cv.polygon([(x + 150, y + 8), (x + 140, y + 10), (x + 148, y + 18)], SCARLET)


def draw_cpi(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, PALE_AMBER)
    vals = [12, 18, 16, 24, 32]
    for i, v in enumerate(vals):
        cv.fill_rect(x + 14 + i * 15, y + h - 4 - v, 10, v, GOLD if i < 4 else SCARLET)
    cv.polyline([(x + 100, y + 26), (x + 122, y + 18), (x + 144, y + 20),
                 (x + 166, y + 10)], SCARLET, 2)
    cv.polygon([(x + 166, y + 10), (x + 154, y + 8), (x + 162, y + 18)], SCARLET)


def draw_nuke(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (30, 30, 36))
    # missile rising
    cv.polygon([(x + 60, y + 30), (x + 66, y + 8), (x + 72, y + 30)], (200, 200, 205))
    cv.polygon([(x + 60, y + 30), (x + 54, y + 36), (x + 62, y + 32)], SCARLET)
    cv.polygon([(x + 72, y + 30), (x + 78, y + 36), (x + 70, y + 32)], SCARLET)
    cv.circle(x + 66, y + 34, 4, (255, 140, 0))
    # flame
    cv.polygon([(x + 62, y + 36), (x + 66, y + h - 4), (x + 70, y + 36)], (255, 180, 40))
    # stars
    for sx, sy in [(20, 10), (110, 12), (150, 8), (30, 26), (140, 30)]:
        star(cv, x + sx, y + sy, 3, (255, 255, 255))
    # ground line
    cv.hline(x + 20, y + h - 4, w - 40, (120, 120, 130), 2)


# ---------------------------------------------------------------- world map
CONTINENTS = [
    # North America
    [(-168, 66), (-165, 60), (-158, 58), (-152, 60), (-140, 60), (-135, 57),
     (-130, 54), (-125, 49), (-124, 42), (-120, 34), (-114, 29), (-110, 24),
     (-105, 20), (-97, 16), (-94, 17), (-90, 14), (-86, 12), (-83, 9),
     (-80, 8), (-77, 7), (-79, 9), (-82, 10), (-84, 13), (-87, 16),
     (-90, 21), (-91, 19), (-96, 19), (-97, 26), (-93, 30), (-89, 30),
     (-84, 30), (-81, 25), (-80, 32), (-76, 35), (-74, 40), (-70, 42),
     (-68, 45), (-65, 44), (-60, 47), (-55, 52), (-60, 55), (-65, 58),
     (-68, 58), (-72, 62), (-78, 62), (-85, 66), (-92, 66), (-95, 69),
     (-110, 68), (-125, 70), (-140, 70), (-155, 71), (-165, 68)],
    # Greenland
    [(-58, 64), (-52, 60), (-44, 60), (-40, 64), (-32, 68), (-22, 70),
     (-20, 74), (-25, 78), (-35, 80), (-55, 80), (-60, 76), (-58, 70)],
    # South America
    [(-77, 7), (-72, 11), (-64, 10), (-60, 8), (-55, 6), (-52, 5),
     (-50, 0), (-44, -3), (-35, -8), (-38, -15), (-40, -22), (-48, -28),
     (-52, -33), (-58, -38), (-62, -41), (-65, -45), (-68, -50),
     (-70, -54), (-73, -50), (-73, -44), (-72, -37), (-71, -30),
     (-70, -20), (-75, -15), (-80, -6), (-81, 0), (-80, 4)],
    # Africa
    [(-17, 15), (-16, 20), (-15, 27), (-10, 31), (-5, 35), (0, 36),
     (10, 37), (11, 34), (20, 32), (30, 31), (32, 31), (34, 28),
     (35, 23), (37, 18), (39, 15), (43, 11), (48, 11), (51, 10),
     (46, 5), (41, 0), (40, -5), (40, -10), (36, -18), (33, -26),
     (28, -33), (20, -35), (17, -32), (15, -27), (13, -18), (12, -12),
     (13, -6), (9, -1), (9, 4), (-8, 4), (-13, 8), (-17, 12)],
    # Europe
    [(-10, 36), (-9, 38), (-9, 43), (-2, 44), (-1, 46), (-4, 48),
     (-2, 50), (0, 51), (3, 53), (5, 53), (8, 55), (8, 57), (10, 59),
     (5, 60), (5, 62), (10, 64), (12, 66), (18, 69), (25, 71),
     (30, 70), (32, 68), (35, 66), (40, 64), (44, 62), (45, 60),
     (42, 58), (40, 56), (35, 55), (30, 56), (28, 58), (24, 58),
     (21, 55), (19, 54), (16, 54), (12, 54), (8, 52), (5, 51),
     (3, 49), (7, 46), (10, 44), (12, 44), (14, 42), (16, 40),
     (19, 38), (22, 37), (23, 36), (20, 38), (16, 38), (12, 38),
     (8, 39), (5, 40), (0, 38), (-2, 37), (-6, 36)],
    # Asia
    [(30, 36), (35, 36), (36, 33), (38, 30), (42, 28), (45, 26),
     (48, 26), (50, 29), (52, 27), (54, 26), (56, 26), (58, 25),
     (60, 25), (62, 25), (66, 25), (67, 23), (70, 22), (72, 20),
     (75, 18), (77, 15), (80, 13), (80, 10), (82, 8), (85, 10),
     (88, 12), (90, 15), (92, 16), (94, 17), (97, 16), (98, 14),
     (100, 12), (101, 10), (103, 8), (104, 6), (105, 2), (104, -2),
     (106, -5), (108, -6), (110, -7), (112, -8), (114, -9), (116, -10),
     (118, -11), (120, -10), (122, -8), (124, -6), (126, -4), (128, -2),
     (130, 0), (132, 2), (134, 4), (136, 6), (138, 8), (140, 10),
     (141, 14), (142, 18), (141, 22), (140, 26), (139, 30), (140, 34),
     (141, 38), (142, 42), (143, 46), (144, 50), (146, 54), (148, 58),
     (150, 60), (155, 60), (158, 58), (160, 55), (162, 56), (165, 58),
     (168, 60), (170, 62), (170, 66), (178, 65), (178, 68), (173, 68),
     (170, 66), (166, 66), (162, 64), (158, 62), (155, 60), (150, 59),
     (145, 59), (140, 58), (135, 57), (130, 56), (125, 55), (120, 54),
     (115, 53), (110, 52), (105, 52), (100, 51), (95, 50), (90, 50),
     (85, 49), (80, 48), (75, 48), (70, 47), (65, 46), (60, 46),
     (55, 45), (50, 45), (45, 44), (40, 43), (35, 42), (32, 40), (30, 38)],
    # Australia
    [(114, -22), (114, -30), (115, -35), (118, -35), (124, -33),
     (129, -32), (132, -32), (135, -35), (138, -35), (140, -38),
     (145, -38), (150, -37), (153, -32), (153, -27), (150, -23),
     (146, -19), (142, -15), (142, -11), (137, -12), (135, -15),
     (132, -12), (130, -13), (126, -14), (122, -17), (118, -20)],
    # Japan
    [(130, 31), (132, 33), (135, 34), (137, 35), (139, 37), (140, 39),
     (141, 41), (142, 43), (144, 44), (143, 42), (141, 39), (139, 36),
     (136, 34), (133, 33), (130, 32)],
    # UK
    [(-5, 50), (-3, 53), (-5, 56), (-3, 58), (-1, 57), (0, 53), (1, 51), (-2, 50)],
]

PINS = [
    (1, "Brussels", 50.85, 4.35), (2, "Ras Tanura", 26.64, 50.16),
    (3, "Riyadh", 24.71, 46.68), (4, "Hormuz", 26.60, 56.50),
    (5, "Taipei", 25.03, 121.56), (6, "Seoul", 37.57, 126.98),
    (7, "Tokyo", 35.68, 139.69), (8, "New Delhi", 28.61, 77.21),
    (9, "Kyiv", 50.45, 30.52), (10, "Oslo", 59.91, 10.75),
    (11, "Kinshasa", -4.32, 15.31), (12, "Accra", 5.60, -0.19),
    (13, "Pyongyang", 39.03, 125.75),
]
LON0, LON1, LAT0, LAT1 = -170.0, 190.0, 84.0, -55.0


def draw_map(cv, f, x, y, w, h):
    def px(lon, lat):
        return (x + (lon - LON0) / (LON1 - LON0) * w,
                y + (LAT0 - lat) / (LAT0 - LAT1) * h)
    for cont in CONTINENTS:
        cv.polygon([px(lon, lat) for lon, lat in cont], LAND)
    # dotted graticule
    for lat in range(-40, 81, 20):
        for lon in range(-160, 181, 10):
            gx, gy = px(lon, lat)
            cv.set(int(gx), int(gy), (200, 210, 205))
    # pins: dot at the true lat/lon, number in a small chip offset with a
    # leader line, so clustered pins (Brussels/Oslo, Ras Tanura/Riyadh/
    # Hormuz, Seoul/Pyongyang/Tokyo) stay legible.
    OFF = {1: (-14, -8), 2: (-18, 2), 3: (0, 14), 4: (14, -8), 5: (-14, 10),
           6: (-14, -12), 7: (12, 6), 8: (12, -10), 9: (10, 6), 10: (8, -12),
           11: (-14, 4), 12: (-12, -8), 13: (8, -12)}
    for num, name, lat, lon in PINS:
        gx, gy = px(lon, lat)
        gx, gy = int(gx), int(gy)
        dx, dy = OFF[num]
        cw = 15 if num >= 10 else 12
        cx, cy = gx + dx, gy + dy
        cv.circle(gx, gy, 4, SCARLET)
        cv.ring(gx, gy, 4, WHITE, 1)
        cv.line(gx, gy, cx, cy, SCARLET, 1)
        cv.fill_rect(cx - cw // 2, cy - 5, cw, 11, SCARLET)
        cv.rect(cx - cw // 2, cy - 5, cw, 11, WHITE, 1)
        tw = f.width(str(num), 7, "bold")
        f.draw(cv, cx - tw / 2, cy + 3, str(num), 7, "bold", WHITE)


# ---------------------------------------------------------------- page helpers
M = 12
CW = 1000  # content width


def tag(cv, f, x_right, y_top, text, color):
    w = int(f.width(text, 8, "bold")) + 10
    h = 13
    cv.fill_rect(x_right - w, y_top, w, h, color)
    f.draw(cv, x_right - w + 5, y_top + 10, text, 8, "bold", WHITE)
    return w


TAG_COLORS = {"CONFIRMED": TEAL, "REPORTED": GOLD, "PROPOSED": SCARLET,
              "CLAIM": SCARLET, "FORECAST": (90, 90, 90)}


def section_label(cv, f, y, text):
    f.draw(cv, M, y, text, 11, "bold", SCARLET)
    cv.hline(M, y + 5, CW, INK, 2)


def wrap_max(f, text, width, size, face, max_lines):
    lines = f.wrap(text, width, size, face)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        # trim last line with ellipsis until it fits with it
        while lines and f.width(lines[-1] + " …", size, face) > width:
            words = lines[-1].split(" ")
            if len(words) <= 1:
                lines[-1] = ""
                break
            lines[-1] = " ".join(words[:-1])
        if lines:
            lines[-1] = lines[-1] + " …"
    return lines


LEADS = [
    dict(num="1", kicker="BRUSSELS — EU SUMMIT", art="eu",
         head="EU summit day one ends with no deal",
         body="Special European Council day one: leaders wrestle over the €1.582tn "
              "2028–2034 budget (Costa compromise after €40bn cuts) and the €45bn "
              "Ukraine loan for 2027 — up to €25bn military + €20bn budget support, "
              "~2/3 of Ukraine's ~€70bn gap. Meloni: “We're light-years away.”",
         src="Reuters, AP", status="CONFIRMED",
         overlay=("€1.582tn", "€45bn UKRAINE LOAN")),
    dict(num="2", kicker="GULF — OIL", art="brent",
         head="Brent settles $96.57 as Gulf attacks widen",
         body="Brent settled Thu at $96.57 (+$1.96, ~+2.1%); WTI ~$84.37. Houthis "
              "claim drones hit Ras Tanura (550,000 bpd) and Riyadh; coalition says "
              "4 drones destroyed, no hit confirmed — CLAIM, NOT CONFIRMED. Jeddah "
              "and Jazan also hit; IRGC claim 2 tankers mined in Hormuz. OPEC+ "
              "meets Sun 29 Nov.",
         src="Reuters", status="REPORTED",
         overlay=("BRENT $96.57", None)),
    dict(num="3", kicker="KYIV — WAR", art="kyiv",
         head="Kyiv ballistic strike wounds 7",
         body="Ballistic missiles (Iskander-M, Zircon, S-400) plus 113 Shahed drones "
              "overnight; defences downed 87. A missile hit a Kyiv shopping mall: 7 "
              "wounded, 2 seriously — corrected from the early figure of 4. A drone "
              "hit a Kharkiv block, killing 2. Zelensky warned of a NEW mass strike.",
         src="Reuters, Kyiv Independent", status="CONFIRMED",
         overlay=("87 / 113 DOWNED", None)),
]

GRID = [
    dict(num="4", kicker="SEOUL — BANK OF KOREA", art="bank",
         head="Bank of Korea hikes to 3.25%",
         body="BOK raised its rate 25 bps to 3.25% Thu, highest since Nov 2024; "
              "vote 5–2. Growth up to 3.9% in 2026, 4.1% in 2027.",
         src="Reuters, MoneyToday", status="CONFIRMED"),
    dict(num="5", kicker="ASIA — MARKETS", art="markets",
         head="Markets rally for a second day",
         body="Kospi +1.9%, Nikkei +1.6%, Taiex +1.4%, Hang Seng +2.2%; Sensex "
              "+0.46% to 84,328.59, Nifty +0.25% to 25,884.50. Chips led.",
         src="Reuters, WSJ", status="CONFIRMED"),
    dict(num="6", kicker="WASHINGTON — TRADE", art="tariff",
         head="USTR: Taiwan 15%, Vietnam 35%",
         body="Proposed: 15% for EU, Japan, Korea, Switzerland, Taiwan; China 20%; "
              "Vietnam 35% (highest). PROPOSED, not in effect; comments due 5 Jan 2027.",
         src="USTR", status="PROPOSED"),
    dict(num="7", kicker="NEW YORK — PARADE", art="storm",
         head="Nor'easter cuts power; parade moved",
         body="Power out for 250,000+ from New Jersey to North Carolina; gusts "
              "60–65 mph in NYC. 100th Macy's parade moved to Sat 28 Nov — a first.",
         src="WSJ, CNN, Reuters", status="CONFIRMED"),
    dict(num="8", kicker="GOLD — MARKETS", art="gold",
         head="Gold steadies near $3,580",
         body="Spot gold ~$3,580–3,584 Thu after Wed's crash below $3,500. Silver "
              "$41.64 (+1%), platinum $1,301.33 (+1.6%), palladium $880.50 (+2.1%).",
         src="Reuters, MarketWatch", status="CONFIRMED"),
    dict(num="9", kicker="CAIRO — DISASTER", art="fire",
         head="Fuel tanker fire kills 31",
         body="31 killed, 21 wounded after a vehicle carrying petroleum products "
              "overturned and caught fire on a ring road in Giza, Wed 25 Nov.",
         src="Reuters", status="CONFIRMED"),
    dict(num="10", kicker="JERUSALEM — TRIAL", art="court",
         head="Judges urge dropping Netanyahu charges",
         body="Judges urged removing the gravest charges in PM Netanyahu's "
              "corruption trial; he called for the trial to end.",
         src="news wires", status="REPORTED"),
    dict(num="11", kicker="TOKYO — ECONOMY", art="tokyo",
         head="Japan services PPI +4.2% since 1990",
         body="Services producer prices rose 4.2% y/y in Oct, above 3.6% consensus, "
              "fastest since 1990; ocean freight +120.4% on the Iran war.",
         src="investingLive", status="CONFIRMED"),
    dict(num="12", kicker="CANBERRA — INFLATION", art="cpi",
         head="Australia CPI 3.8%; RBA hike on table",
         body="Trimmed mean CPI rose to 3.8% y/y, above forecasts; December looks a "
              "hold but hikes stay on the table into 2027. ASX 200 −0.39%.",
         src="investingLive", status="CONFIRMED"),
    dict(num="13", kicker="PYONGYANG — NUCLEAR", art="nuke",
         head="Kim orders wider nuclear deployment",
         body="Kim Jong Un said the country should focus on deploying tactical "
              "nuclear weapons across multiple domains. Switzerland told to close "
              "its new Pyongyang office.",
         src="Reuters summary", status="REPORTED"),
]

ART = {"eu": draw_eu_summit, "brent": draw_brent, "kyiv": draw_kyiv,
       "bank": draw_bank, "markets": draw_markets, "tariff": draw_tariff,
       "storm": draw_storm, "gold": draw_gold, "fire": draw_fire,
       "court": draw_court, "tokyo": draw_tokyo, "cpi": draw_cpi,
       "nuke": draw_nuke}

STATS = [
    ("$96.57", "BRENT CRUDE", "THU SETTLE, +$1.96"),
    ("3.25%", "BANK OF KOREA RATE", "HIKE, VOTE 5–2"),
    ("€45bn", "UKRAINE FUNDING LOAN", "2/3 OF €70bn GAP"),
    ("15%", "TAIWAN TARIFF", "LOWEST TIER; VIETNAM 35%"),
    ("250,000+", "WITHOUT POWER", "US NOR'EASTER"),
    ("7", "WOUNDED IN KYIV", "BALLISTIC STRIKE, 2 SERIOUSLY"),
]

TIMELINE = [
    ("19:00 UTC 25 NOV", "Fed Beige Book: modest growth, price pressure."),
    ("20:46 UTC 25 NOV", "Kyiv air alert; missiles follow, mall hit, 7 hurt."),
    ("22:00 UTC 25 NOV", "Brent settles $94.61, +3.5% on Gulf fallout."),
    ("01:00 UTC 26 NOV", "Bank of Korea hikes to 3.25%, outlook raised."),
    ("02:00 UTC 26 NOV", "Asia rebounds: Taiex +2.0%, Kospi +2.3%, Nikkei +1.5%."),
    ("05:00 UTC 26 NOV", "Thanksgiving Day begins in the US; markets closed."),
    ("~12:00 UTC 26 NOV", "EU summit day one: no deal; Meloni “light-years away”."),
    ("~14:25 UTC 26 NOV", "Brent tops $96 intraday ($96.25)."),
    ("~17:41 UTC 26 NOV", "Brent $96.48 (+$1.87) late in the session."),
    ("~21:00 UTC 26 NOV", "Brent settles $96.57; Zelensky warns of a new mass strike."),
]

WIRES = [
    "Washington — Fed Beige Book: modest growth, wage gains.",
    "Brussels — EU–Balkans summit Wed; Serbia absent.",
    "Brussels — Costa's €40bn cuts hit defence, external aid.",
    "Moscow — Russian losses hit 55,629 in Nov's first 25 days.",
    "Kyiv — Ukraine and Hungary renew economic cooperation.",
    "Gaza — Israeli strike kills Hamas official (25 Nov).",
    "Paris — France seeks independence in critical minerals.",
    "London — RAF jets moved into hangars amid drone fears.",
    "Warsaw — Poland asks NATO to down Russian missiles.",
    "Brasília — Petrobras unveils US$122bn investment plan.",
    "Caracas — Venezuela reveals US$237.5bn public debt.",
    "San Salvador — El Salvador allocates US$860m debt cover.",
    "Bridgetown — Barbados sets Feb deadline for AI framework.",
    "Bogotá — Colombia marks 10 years since peace deal.",
    "Beijing — First Pakistani astronaut aboard Tiangong.",
    "Darmstadt/Tokyo — BepiColombo reached Mercury orbit 21 Nov.",
    "Canberra/Honiara — Australia–Solomon Islands security pact.",
    "Hanoi — Vietnam advances sustainable agriculture.",
    "Seoul — South Korea to reinforce its EV industry.",
    "Addis Ababa — Ethiopia champions healthcare independence.",
    "Cairo — Egypt hails gradual Suez Canal revenue recovery.",
    "Tehran — Iran war hits day 271; US weighs targeting leaders.",
    "Space — ESA's Hera to probe asteroid impact; Voyager 1 calls home.",
]

DATE_CHECK = ("DATE CHECK — FULL-DAY EDITION. Cut-off ~21:30 UTC, Thursday 26 "
              "November 2026. CORRECTED from the mid-day edition: the Kyiv toll is "
              "7 wounded (not 4) and Brent's Thursday settle is $96.57 (not $94.61, "
              "Wednesday's). LEFT OUT (covered 25 Nov): Kospi −6.16% close, Nasdaq "
              "−0.62% close, US Q3 GDP 4.3%, Oct core PCE 3.3%, Shenzhou-24 docking, "
              "Cartagena rescue, Dell's $132.3bn backlog. STILL TO COME: EU summit "
              "conclusions (Fri 27 Nov), OPEC+ (Sun 29 Nov), US markets reopen Friday.")


# ---------------------------------------------------------------- render
def render():
    f = Fonts(BASE)
    cv = Canvas(W, H, PAGE)
    cv.rect(M - 2, 8, CW + 4, 1008, INK, 1)

    # top strip
    f.draw(cv, M, 20, "THE WORLD IN ONE PAGE — FULL-DAY EDITION", 11, "bold", SCARLET)
    right = "36 STORIES · 7 REGIONS · THURSDAY 26 NOVEMBER 2026"
    f.draw(cv, M + CW - f.width(right, 11, "bold"), 20, right, 11, "bold", INK)
    cv.hline(M, 26, CW, SCARLET, 2)

    # masthead
    f.draw(cv, M, 62, "Thursday 26 November 2026", 40, "bold", INK)
    cv.hline(M, 68, CW, INK, 1)

    # sub-deck
    deck = ["EU summit ends day one with no deal — Meloni: “light-years away”",
            "Brent settles at $96.57 as Gulf attacks widen to Jeddah and Jazan",
            "Kyiv ballistic strike wounds 7; Zelensky warns of a new mass strike"]
    for i, line in enumerate(deck):
        f.draw(cv, M, 82 + i * 14, line, 13, "bold", INK)

    # stats strip
    sy = 112
    cellw = CW // 6
    for i, (num, cap, sub) in enumerate(STATS):
        x = M + i * cellw
        cv.hline(x, sy, cellw - 8, SCARLET, 2)
        f.draw(cv, x, sy + 21, num, 21, "bold", SCARLET)
        f.draw(cv, x, sy + 33, cap, 8.5, "bold", INK)
        f.draw(cv, x, sy + 43, sub, 8.5, "regular", GREY)

    # UTC timeline band
    ty = 160
    cv.fill_rect(M, ty, CW, 64, TEAL)
    f.draw(cv, M + 8, ty + 14, "UTC TIMELINE", 10, "bold", WHITE)
    for i, (t, txt) in enumerate(TIMELINE):
        col = i // 5
        row = i % 5
        x = M + 8 + col * 500
        yb = ty + 26 + row * 9
        f.draw(cv, x, yb, t + " — ", 8.5, "bold", (255, 220, 120))
        tw = f.width(t + " — ", 8.5, "bold")
        f.draw(cv, x + tw, yb, txt, 8.5, "regular", WHITE)

    # ---- leads
    section_label(cv, f, 238, "TOP STORIES")
    lw, lgap = 326, 11
    ly = 242
    for i, lead in enumerate(LEADS):
        x = M + i * (lw + lgap)
        cv.fill_rect(x, ly, lw, 206, PANEL)
        cv.rect(x, ly, lw, 206, INK, 1)
        ART[lead["art"]](cv, x + 1, ly + 1, lw - 2, 74)
        # scarlet numeral badge
        cv.fill_rect(x + 1, ly + 1, 30, 30, SCARLET)
        f.draw(cv, x + 9, ly + 24, lead["num"], 18, "bold", WHITE)
        # overlay figure boxes inside the illustration
        o1, o2 = lead["overlay"]
        if lead["art"] == "eu":
            bw = int(f.width(o1, 11, "bold")) + 10
            cv.fill_rect(x + 36, ly + 6, bw, 18, SCARLET)
            f.draw(cv, x + 41, ly + 19, o1, 11, "bold", WHITE)
            bw2 = int(f.width(o2, 9, "bold")) + 10
            cv.fill_rect(x + lw - bw2 - 6, ly + 74 - 20, bw2, 15, INK)
            f.draw(cv, x + lw - bw2 - 1, ly + 74 - 9, o2, 9, "bold", WHITE)
        elif o1:
            bw = int(f.width(o1, 11, "bold")) + 10
            bg = TEAL if lead["art"] == "kyiv" else WHITE
            fg = WHITE if lead["art"] == "kyiv" else SCARLET
            cv.fill_rect(x + lw - bw - 6, ly + 6, bw, 18, bg)
            f.draw(cv, x + lw - bw - 1, ly + 19, o1, 11, "bold", fg)
        # kicker
        f.draw(cv, x + 8, ly + 88, lead["num"] + "  " + lead["kicker"], 10, "bold", SCARLET)
        # headline
        hl = wrap_max(f, lead["head"], lw - 16, 15, "bold", 2)
        yb = ly + 106
        for line in hl:
            f.draw(cv, x + 8, yb, line, 15, "bold", INK)
            yb += 17
        # body
        bl = wrap_max(f, lead["body"], lw - 16, 9.5, "regular", 5)
        yb = ly + 136
        for line in bl:
            f.draw(cv, x + 8, yb, line, 9.5, "regular", INK)
            yb += 12
        # source + tag
        f.draw(cv, x + 8, ly + 200, lead["src"], 7.5, "regular", GREY)
        tag(cv, f, x + lw - 8, ly + 189, lead["status"], TAG_COLORS[lead["status"]])

    # ---- grid
    section_label(cv, f, 462, "MORE TOP STORIES")
    gw, ggap = 193, 9
    gh = 120
    for r in range(2):
        for c in range(5):
            g = GRID[r * 5 + c]
            x = M + c * (gw + ggap)
            y = 466 + r * (gh + 8)
            cv.fill_rect(x, y, gw, gh, PANEL)
            cv.rect(x, y, gw, gh, INK, 1)
            ART[g["art"]](cv, x + 1, y + 1, gw - 2, 36)
            tag(cv, f, x + gw - 6, y + 2, g["status"], TAG_COLORS[g["status"]])
            f.draw(cv, x + 6, y + 46, g["num"] + " · " + g["kicker"], 8, "bold", SCARLET)
            hl = wrap_max(f, g["head"], gw - 12, 11, "bold", 2)
            yb = y + 58
            for line in hl:
                f.draw(cv, x + 6, yb, line, 11, "bold", INK)
                yb += 12
            bl = wrap_max(f, g["body"], gw - 12, 8.5, "regular", 4)
            yb = y + 80
            for line in bl:
                f.draw(cv, x + 6, yb, line, 8.5, "regular", INK)
                yb += 9
            f.draw(cv, x + 6, y + 117, g["src"], 7.5, "regular", GREY)

    # ---- also in + map
    section_label(cv, f, 728, "ALSO IN — 23 MORE STORIES")
    ax, ay = M, 732
    mapx = 664
    # wires, two columns
    for col in range(2):
        x = ax + col * 324
        yb = ay + 12
        for j in range(12):
            idx = col * 12 + j
            if idx >= len(WIRES):
                break
            num = str(14 + idx)
            f.draw(cv, x, yb, num + ". ", 8.5, "bold", SCARLET)
            nw = f.width(num + ". ", 8.5, "bold")
            lines = f.wrap(WIRES[idx], 316 - nw, 8.5, "regular")
            yy = yb
            for line in lines:
                f.draw(cv, x + nw, yy, line, 8.5, "regular", INK)
                yy += 10.5
            yb = yy + 1.5
    # map panel
    cv.fill_rect(mapx, ay, 1012 - mapx, 168, PANEL)
    cv.rect(mapx, ay, 1012 - mapx, 168, INK, 1)
    f.draw(cv, mapx + 8, ay + 13, "WHERE IT HAPPENED", 10, "bold", SCARLET)
    draw_map(cv, f, mapx + 29, ay + 16, 290, 112)
    # legend: 4 columns x 4 rows, clear of the bottom rule
    lx, ly2 = mapx + 10, ay + 136
    colw = (1012 - mapx - 20) // 4
    for ci in range(4):
        for ri in range(4):
            idx = ci * 4 + ri
            if idx >= len(PINS):
                break
            num, name, lat, lon = PINS[idx]
            px = lx + ci * colw
            py = ly2 + ri * 10
            cv.circle(px + 4, py - 3, 5, SCARLET)
            f.draw(cv, px + 1, py, str(num), 7, "bold", WHITE)
            f.draw(cv, px + 12, py, name, 8, "regular", INK)

    # ---- date check
    dy = 904
    cv.fill_rect(M, dy, CW, 60, PALE_RED)
    cv.rect(M, dy, CW, 60, SCARLET, 1)
    lines = wrap_max(f, DATE_CHECK, CW - 16, 9.5, "regular", 4)
    yb = dy + 15
    for line in lines:
        # bold the leading label on the first line
        f.draw(cv, M + 8, yb, line, 9.5, "regular", INK)
        yb += 12

    # sources line
    f.draw(cv, M, 974, "Sources: Reuters, AP, WSJ, Consilium (EU), USTR, Kyiv Independent, "
           "MoneyToday, CNN, MarketWatch. Cut-off ~21:30 UTC, Thursday 26 November 2026.",
           8.5, "regular", GREY)

    # footer
    cv.fill_rect(M, 980, CW, 34, INK)
    f.draw(cv, M + 8, 1002, "THE WORLD IN ONE DAY", 10, "bold", WHITE)
    fr = "THURSDAY 26 NOVEMBER 2026 · ONE PAGE"
    f.draw(cv, M + CW - 8 - f.width(fr, 10, "bold"), 1002, fr, 10, "bold", WHITE)
    return cv


def main():
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(outdir, exist_ok=True)
    cv = render()
    out = os.path.join(outdir, "entry.png")
    write_png(out, W, H, cv.px)
    print("wrote", out)


if __name__ == "__main__":
    main()
