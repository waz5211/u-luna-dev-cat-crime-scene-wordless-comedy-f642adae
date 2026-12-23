#!/usr/bin/env python3
"""Cat Crime Scene: Wordless Comedy.

Writes a 1024x1024 wordless comic illustration to /output/entry.png
(falling back to ./entry.png). Pure Python standard library only:
a tiny raster canvas, shape helpers, and a minimal PNG encoder.
The scene is rendered at 2x and box-downsampled for smooth edges.
"""
import math
import os
import struct
import zlib

OUT_W = 1024
OUT_H = 1024
SS = 2  # supersampling factor
W = OUT_W * SS
H = OUT_H * SS


class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(bytes(bg) * (w * h))

    def _set(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(color)

    def rect(self, x0, y0, x1, y1, color):
        x0, y0 = int(x0 * SS), int(y0 * SS)
        x1, y1 = int(x1 * SS), int(y1 * SS)
        row = bytes(color) * max(0, x1 - x0)
        for y in range(max(0, y0), min(self.h, y1)):
            i = (y * self.w + max(0, x0)) * 3
            self.px[i:i + len(row)] = row

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry) + 1
        for y in range(max(0, y0), min(self.h, y1)):
            t = (y + 0.5 - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            xa, xb = int(cx - dx), int(cx + dx) + 1
            xa = max(0, xa)
            xb = min(self.w, xb)
            if xb <= xa:
                continue
            i = (y * self.w + xa) * 3
            self.px[i:i + (xb - xa) * 3] = bytes(color) * (xb - xa)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, pts, color):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys)) + 1
        n = len(pts)
        for y in range(max(0, y0), min(self.h, y1)):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    nodes.append(x1 + (yc - yy1) / (yy2 - yy1) * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                xa = max(0, int(nodes[i]))
                xb = min(self.w, int(nodes[i + 1]) + 1)
                if xb > xa:
                    j = (y * self.w + xa) * 3
                    self.px[j:j + (xb - xa) * 3] = bytes(color) * (xb - xa)

    def line(self, x1, y1, x2, y2, width, color):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist * SS * 2))
        r = width / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color)

    def polyline(self, pts, width, color):
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color):
        steps = 48
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, color)

    def leaf(self, cx, cy, length, width, angle_deg, color):
        """Pointed leaf shape centred at (cx, cy), tip toward angle."""
        a = math.radians(angle_deg)
        ux, uy = math.cos(a), math.sin(a)
        vx, vy = -uy, ux
        pts = []
        for i in range(21):
            t = i / 20.0  # 0 at base, 1 at tip
            along = (t - 0.5) * length
            half = width * 0.5 * math.sin(math.pi * t) ** 0.8
            pts.append((cx + ux * along + vx * half,
                        cy + uy * along + vy * half))
        for i in range(20, -1, -1):
            t = i / 20.0
            along = (t - 0.5) * length
            half = width * 0.5 * math.sin(math.pi * t) ** 0.8
            pts.append((cx + ux * along - vx * half,
                        cy + uy * along - vy * half))
        self.polygon(pts, color)


def downsample(canvas):
    """Box-downsample SS x SS blocks to OUT_W x OUT_H RGB bytes."""
    src = canvas.px
    out = bytearray(OUT_W * OUT_H * 3)
    area = SS * SS
    for y in range(OUT_H):
        for x in range(OUT_W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += src[i]
                    g += src[i + 1]
                    b += src[i + 2]
            j = (y * OUT_W + x) * 3
            out[j] = r // area
            out[j + 1] = g // area
            out[j + 2] = b // area
    return bytes(out)


def write_png(path, rgb, w, h):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)  # filter: none
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        c += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return c

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


# Palette
WALL = (246, 224, 188)
WALL_SHADE = (238, 208, 164)
FLOOR = (176, 116, 72)
FLOOR_DARK = (152, 96, 58)
BASEBOARD = (250, 240, 220)
RUG = (64, 145, 150)
RUG_RING = (240, 198, 110)
RUG_INNER = (84, 165, 168)
CAT = (240, 145, 60)        # ginger
CAT_DARK = (205, 105, 38)
CAT_CREAM = (255, 238, 214)
PINK = (244, 150, 155)
INK = (62, 42, 32)
TERRA = (190, 92, 58)
TERRA_DARK = (158, 72, 44)
TERRA_LIGHT = (212, 118, 78)
SOIL = (84, 56, 36)
SOIL_DARK = (62, 40, 26)
LEAF = (74, 158, 82)
LEAF_DARK = (52, 128, 64)
LEAF_LIGHT = (110, 190, 105)
SHADOW = (140, 88, 52)


def paw_print(c, cx, cy, scale, angle_deg, color):
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)
    vx, vy = -uy, ux
    # main pad
    c.ellipse(cx, cy, 13 * scale, 11 * scale, color)
    # round toes in an arc ahead of the pad (middle toes furthest)
    for off in (-1.0, -0.34, 0.34, 1.0):
        fwd = (25 - 9 * abs(off)) * scale
        tx = cx + ux * fwd + vx * off * 18 * scale
        ty = cy + uy * fwd + vy * off * 18 * scale
        c.circle(tx, ty, 7.5 * scale, color)


def draw():
    c = Canvas(W, H, WALL)

    # --- room: wall, floor, baseboard ---
    c.rect(0, 0, 1024, 648, WALL)
    # soft wall panel stripes
    for x in range(64, 1024, 128):
        c.rect(x, 0, x + 34, 648, WALL_SHADE)
    c.rect(0, 648, 1024, 1024, FLOOR)
    # floor planks
    for y in (716, 792, 876, 968):
        c.rect(0, y, 1024, y + 6, FLOOR_DARK)
    for x, y in ((180, 648), (560, 648), (900, 648), (90, 722),
                 (470, 722), (820, 722), (300, 798), (700, 798),
                 (140, 882), (560, 882), (920, 882)):
        c.rect(x, y, x + 6, y + 68, FLOOR_DARK)
    c.rect(0, 622, 1024, 652, BASEBOARD)
    c.rect(0, 622, 1024, 630, (226, 205, 172))

    # --- crooked picture frame (collateral damage) ---
    cx, cy, ang = 205, 215, math.radians(-9)
    def rot(x, y):
        return (cx + x * math.cos(ang) - y * math.sin(ang),
                cy + x * math.sin(ang) + y * math.cos(ang))
    c.polygon([rot(-118, -92), rot(118, -92), rot(118, 92), rot(-118, 92)],
              (146, 96, 58))
    c.polygon([rot(-98, -72), rot(98, -72), rot(98, 72), rot(-98, 72)],
              (196, 226, 232))
    # simple hills + sun inside the picture
    sx, sy = rot(52, -34)
    c.circle(sx, sy, 24, (250, 196, 84))
    c.polygon([rot(-98, 72), rot(-30, -6), rot(28, 72)], LEAF_DARK)
    c.polygon([rot(-6, 72), rot(58, 2), rot(98, 72)], LEAF)

    # --- round wall clock, hands askew (no numerals) ---
    c.circle(838, 196, 86, (250, 240, 220))
    c.circle(838, 196, 86, (250, 240, 220))
    c.arc(838, 196, 80, 80, 0, math.tau, 10, (146, 96, 58))
    for k in range(12):
        a = k * math.tau / 12
        c.circle(838 + 64 * math.cos(a), 196 + 64 * math.sin(a), 4, INK)
    c.line(838, 196, 838 + 40, 196 - 30, 9, INK)
    c.line(838, 196, 838 - 14, 196 + 54, 7, INK)
    c.circle(838, 196, 8, TERRA)

    # --- rug ---
    c.ellipse(512, 856, 448, 148, RUG)
    c.ellipse(512, 856, 404, 126, RUG_RING)
    c.ellipse(512, 856, 366, 110, RUG_INNER)
    c.ellipse(512, 856, 300, 84, RUG)

    # soft shadows (kept small so the paw-print trail stays readable)
    c.ellipse(690, 916, 190, 26, SHADOW)
    c.ellipse(270, 846, 170, 26, SHADOW)

    # ================= overturned pot + soil + plant =================
    # spilled soil mound pouring out of the mouth, spreading toward the cat
    c.ellipse(408, 838, 196, 52, SOIL)
    c.ellipse(472, 818, 132, 46, SOIL)
    c.ellipse(386, 800, 104, 46, SOIL_DARK)
    c.ellipse(462, 792, 82, 38, SOIL)
    c.ellipse(540, 846, 74, 30, SOIL)
    # scattered soil clumps
    for x, y, r in ((588, 812, 12), (616, 848, 9), (306, 884, 12),
                    (228, 872, 9), (500, 884, 11), (648, 876, 7),
                    (188, 836, 8), (420, 872, 9), (566, 782, 7),
                    (350, 900, 8)):
        c.ellipse(x, y, r, r * 0.62, SOIL_DARK)

    # flopped plant: stem curving out of the soil, leaves sprawled flat
    c.polyline([(380, 784), (440, 734), (508, 732), (560, 766)],
               12, LEAF_DARK)
    c.leaf(486, 700, 168, 62, -42, LEAF)
    c.leaf(556, 752, 152, 56, 14, LEAF_LIGHT)
    c.leaf(430, 688, 142, 54, -82, LEAF_DARK)
    c.leaf(576, 812, 126, 48, 48, LEAF)
    c.leaf(386, 726, 118, 46, -124, LEAF_LIGHT)
    c.leaf(470, 806, 132, 50, 168, LEAF_DARK)
    # leaf veins
    c.line(430, 744, 542, 660, 4, LEAF_DARK)
    c.line(492, 738, 620, 766, 4, LEAF_DARK)
    c.line(520, 820, 420, 792, 4, LEAF)

    # pot body on its side: mouth facing right toward the soil
    c.polygon([(168, 716), (168, 836), (330, 812), (330, 740)], TERRA)
    c.polygon([(168, 716), (330, 740), (330, 762), (168, 742)], TERRA_LIGHT)
    c.polygon([(168, 806), (330, 790), (330, 812), (168, 836)], TERRA_DARK)
    # base disc (left end)
    c.ellipse(168, 776, 26, 62, TERRA_DARK)
    c.ellipse(164, 776, 18, 50, TERRA)
    # rim at the mouth (right end)
    c.polygon([(322, 726), (366, 732), (366, 820), (322, 826)], TERRA_DARK)
    c.ellipse(366, 776, 22, 46, SOIL_DARK)
    c.ellipse(362, 776, 15, 36, SOIL)
    # crack lines on the pot
    c.polyline([(214, 730), (238, 762), (228, 792), (252, 818)], 5, TERRA_DARK)
    c.polyline([(238, 762), (268, 752)], 5, TERRA_DARK)

    # ================= the culprit: proud sitting cat =================
    cat_x = 678

    # haunches + body (chest puffed)
    c.ellipse(cat_x - 118, 792, 86, 118, CAT)
    c.ellipse(cat_x + 118, 792, 86, 118, CAT)
    c.ellipse(cat_x, 700, 148, 196, CAT)
    # cream chest / belly
    c.ellipse(cat_x, 726, 88, 158, CAT_CREAM)
    # body stripes on the flanks
    for sx, sy, ex, ey in ((-140, 640, -104, 656), (-148, 706, -110, 718),
                           (140, 640, 104, 656), (148, 706, 110, 718)):
        c.line(cat_x + sx, sy, cat_x + ex, ey, 14, CAT_DARK)
    # haunch stripes
    c.arc(cat_x - 128, 800, 52, 74, math.radians(120), math.radians(215),
          12, CAT_DARK)
    c.arc(cat_x + 128, 800, 52, 74, math.radians(-35), math.radians(60),
          12, CAT_DARK)

    # front legs: left planted, right raised mid-lick (utterly unbothered)
    c.line(cat_x - 52, 764, cat_x - 52, 884, 52, CAT)
    c.ellipse(cat_x - 52, 900, 42, 21, CAT_CREAM)
    for dx in (-18, 0, 18):
        c.line(cat_x - 52 + dx, 888, cat_x - 52 + dx, 904, 4, CAT_DARK)
    # raised foreleg bent up over the cream belly so it reads clearly,
    # paw held high mid-lick
    c.polyline([(cat_x + 96, 796), (cat_x + 104, 700), (cat_x + 76, 622)],
               48, CAT)
    c.ellipse(cat_x + 74, 604, 34, 38, CAT_CREAM)  # raised paw
    for dx in (-16, 0, 16):
        c.line(cat_x + 74 + dx, 580, cat_x + 74 + dx, 600, 4, CAT_DARK)
    c.line(cat_x + 106, 694, cat_x + 74, 708, 12, CAT_DARK)

    # tail curled around the front of the paws, striped, pale tip
    # pointing back toward the crime scene
    c.arc(cat_x, 838, 208, 84, math.radians(18), math.radians(166),
          44, CAT)
    for a_deg in (36, 64, 92, 120, 148):
        a = math.radians(a_deg)
        tx = cat_x + 208 * math.cos(a)
        ty = 838 + 84 * math.sin(a)
        c.line(tx - 15 * math.cos(a), ty - 15 * math.sin(a),
               tx + 15 * math.cos(a), ty + 15 * math.sin(a), 14, CAT_DARK)
    tip_a = math.radians(158)
    c.circle(cat_x + 208 * math.cos(tip_a), 838 + 84 * math.sin(tip_a),
             21, CAT_CREAM)

    # head, held high
    head_y = 428
    # ears
    c.polygon([(cat_x - 108, head_y - 62), (cat_x - 128, head_y - 168),
               (cat_x - 28, head_y - 112)], CAT)
    c.polygon([(cat_x + 108, head_y - 62), (cat_x + 128, head_y - 168),
               (cat_x + 28, head_y - 112)], CAT)
    c.polygon([(cat_x - 96, head_y - 84), (cat_x - 108, head_y - 142),
               (cat_x - 48, head_y - 106)], PINK)
    c.polygon([(cat_x + 96, head_y - 84), (cat_x + 108, head_y - 142),
               (cat_x + 48, head_y - 106)], PINK)
    c.ellipse(cat_x, head_y, 138, 122, CAT)
    # cream muzzle
    c.ellipse(cat_x, head_y + 56, 76, 52, CAT_CREAM)
    # forehead stripes
    for dx in (-44, 0, 44):
        c.line(cat_x + dx, head_y - 112, cat_x + dx, head_y - 72,
               13, CAT_DARK)
    # cheek stripes
    c.line(cat_x - 130, head_y + 6, cat_x - 92, head_y + 18, 11, CAT_DARK)
    c.line(cat_x + 130, head_y + 6, cat_x + 92, head_y + 18, 11, CAT_DARK)

    # smug closed eyes (happy arcs), raised brows
    c.arc(cat_x - 58, head_y - 6, 30, 22, math.radians(195),
          math.radians(345), 9, INK)
    c.arc(cat_x + 58, head_y - 6, 30, 22, math.radians(195),
          math.radians(345), 9, INK)
    # nose + smug little mouth, tongue tip out after the paw-lick
    c.polygon([(cat_x - 15, head_y + 34), (cat_x + 15, head_y + 34),
               (cat_x, head_y + 52)], PINK)
    c.arc(cat_x - 17, head_y + 52, 18, 14, math.radians(15),
          math.radians(150), 6, INK)
    c.arc(cat_x + 17, head_y + 52, 18, 14, math.radians(30),
          math.radians(165), 6, INK)
    c.ellipse(cat_x + 26, head_y + 74, 13, 18, PINK)
    # rosy cheeks
    c.ellipse(cat_x - 92, head_y + 44, 24, 14, (248, 178, 150))
    c.ellipse(cat_x + 92, head_y + 44, 24, 14, (248, 178, 150))
    # whiskers
    for sgn in (-1, 1):
        for dy, tilt in ((-8, -16), (8, 0), (24, 16)):
            c.line(cat_x + sgn * 52, head_y + 44 + dy,
                   cat_x + sgn * 168, head_y + 44 + dy + tilt, 5,
                   (255, 250, 240))

    # paw-print trail in soil: from the spill, across the rug,
    # straight to the culprit's planted paw. Drawn last (foreground).
    paw_print(c, 404, 918, 1.35, -58, SOIL_DARK)
    paw_print(c, 484, 950, 1.35, -48, SOIL_DARK)
    paw_print(c, 432, 972, 1.2, -64, SOIL)
    paw_print(c, 556, 924, 1.3, -52, SOIL_DARK)

    return c


def main():
    canvas = draw()
    rgb = downsample(canvas)
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        write_png(out, rgb, OUT_W, OUT_H)
    except OSError:
        out = os.path.join(os.getcwd(), "entry.png")
        write_png(out, rgb, OUT_W, OUT_H)
    print(out)


if __name__ == "__main__":
    main()
