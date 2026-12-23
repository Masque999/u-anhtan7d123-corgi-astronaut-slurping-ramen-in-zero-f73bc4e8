#!/usr/bin/env python3
"""Programmatic picture: a cheerful corgi astronaut slurping ramen in
zero gravity beside a porthole window overlooking Earth.

Pure Python standard library only. Renders at 2x and box-downsamples
for anti-aliasing, then writes a PNG with zlib/struct by hand.
Deterministic: fixed seed, no clock, no network.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor
CW, CH = W * SS, H * SS


def hx(s):
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


# palette
INK = hx("26324a")
WALL_A = hx("2c4a6b")
WALL_B = hx("1d3350")
PANEL = hx("35597e")
METAL = hx("c9d6e2")
METAL_D = hx("8fa6ba")
SPACE = hx("0a1430")
EARTH = hx("2f7fd0")
EARTH_L = hx("63b3e8")
LAND = hx("4fbf7a")
LAND_D = hx("35a05e")
CLOUD = hx("f4faff")
ORANGE = hx("e8933c")
ORANGE_D = hx("c96f22")
CREAM = hx("fff4e0")
PINK = hx("f6a8b8")
PINK_D = hx("e57b96")
SUIT = hx("f2f5f8")
SUIT_SH = hx("cdd9e4")
RED = hx("d64545")
RED_D = hx("a92f35")
TEAL = hx("2bb3a3")
YELLOW = hx("ffc93c")
BROTH = hx("f2a541")
NOODLE = hx("ffd97a")
NOODLE_D = hx("e8b84b")
BROWN = hx("7a4a2b")


class Canvas:
    def __init__(self):
        self.buf = bytearray(CW * CH * 3)

    def px(self, x, y, col, alpha=1.0):
        if 0 <= x < CW and 0 <= y < CH:
            i = (y * CW + x) * 3
            if alpha >= 1.0:
                self.buf[i], self.buf[i + 1], self.buf[i + 2] = col
            else:
                b = self.buf
                b[i] = int(b[i] * (1 - alpha) + col[0] * alpha)
                b[i + 1] = int(b[i + 1] * (1 - alpha) + col[1] * alpha)
                b[i + 2] = int(b[i + 2] * (1 - alpha) + col[2] * alpha)

    def span(self, y, x0, x1, col, alpha=1.0):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        if alpha >= 1.0:
            i = (y * CW + x0) * 3
            n = x1 - x0 + 1
            self.buf[i:i + n * 3] = bytes(col) * n
        else:
            for x in range(x0, x1 + 1):
                self.px(x, y, col, alpha)

    # --- shapes; coordinates are in final-image units, scaled by SS ---
    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0, clip=None):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry)
        for y in range(y0, y1 + 1):
            t = (y - cy) / ry if ry else 0
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            if clip is None:
                self.span(y, int(cx - dx), int(cx + dx), col, alpha)
            else:
                ccx, ccy, cr = clip[0] * SS, clip[1] * SS, clip[2] * SS
                for x in range(int(cx - dx), int(cx + dx) + 1):
                    if (x - ccx) ** 2 + (y - ccy) ** 2 <= cr * cr:
                        self.px(x, y, col, alpha)

    def circle(self, cx, cy, r, col, alpha=1.0, clip=None):
        self.ellipse(cx, cy, r, r, col, alpha, clip)

    def ring(self, cx, cy, r_out, r_in, col, alpha=1.0):
        cx, cy = cx * SS, cy * SS
        ro, ri = r_out * SS, r_in * SS
        for y in range(int(cy - ro), int(cy + ro) + 1):
            dy = y - cy
            if abs(dy) > ro:
                continue
            dxo = math.sqrt(ro * ro - dy * dy)
            if abs(dy) < ri:
                dxi = math.sqrt(ri * ri - dy * dy)
                self.span(y, int(cx - dxo), int(cx - dxi), col, alpha)
                self.span(y, int(cx + dxi), int(cx + dxo), col, alpha)
            else:
                self.span(y, int(cx - dxo), int(cx + dxo), col, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, col, alpha=1.0):
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        R = max(rx, ry)
        for yy in range(int((cy - R) * SS), int((cy + R) * SS) + 1):
            for xx in range(int((cx - R) * SS), int((cx + R) * SS) + 1):
                dx, dy = xx / SS - cx, yy / SS - cy
                u = dx * ca + dy * sa
                v = -dx * sa + dy * ca
                if (u / rx) ** 2 + (v / ry) ** 2 <= 1:
                    self.px(xx, yy, col, alpha)

    def polygon(self, pts, col, alpha=1.0):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, int(nodes[i]), int(nodes[i + 1]), col, alpha)

    def line(self, x1, y1, x2, y2, width, col, alpha=1.0):
        # thick line as a capsule, distance-checked in its bounding box
        r = width / 2
        minx, maxx = min(x1, x2) - r - 1, max(x1, x2) + r + 1
        miny, maxy = min(y1, y2) - r - 1, max(y1, y2) + r + 1
        vx, vy = x2 - x1, y2 - y1
        L2 = vx * vx + vy * vy or 1
        for yy in range(int(miny * SS), int(maxy * SS) + 1):
            for xx in range(int(minx * SS), int(maxx * SS) + 1):
                px_, py_ = xx / SS, yy / SS
                t = max(0.0, min(1.0, ((px_ - x1) * vx + (py_ - y1) * vy) / L2))
                dx, dy = px_ - (x1 + t * vx), py_ - (y1 + t * vy)
                if dx * dx + dy * dy <= r * r:
                    self.px(xx, yy, col, alpha)

    def polyline(self, pts, width, col, alpha=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, col, alpha)

    def curve(self, p0, p1, p2, width, col, alpha=1.0, steps=60):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            pts.append((x, y))
        self.polyline(pts, width, col, alpha)

    def arc(self, cx, cy, r, a0, a1, width, col, alpha=1.0):
        pts = []
        steps = max(8, int(abs(a1 - a0) / 4))
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.polyline(pts, width, col, alpha)

    def rrect(self, x, y, w, h, r, col, alpha=1.0):
        self.polygon([(x + r, y), (x + w - r, y), (x + w, y + r),
                      (x + w, y + h - r), (x + w - r, y + h),
                      (x + r, y + h), (x, y + h - r), (x, y + r)], col, alpha)
        for cx, cy in [(x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)]:
            self.circle(cx, cy, r, col, alpha)
        self.polygon([(x + r, y), (x + w - r, y), (x + w - r, y + h),
                      (x + r, y + h)], col, alpha)
        self.polygon([(x, y + r), (x + w, y + r), (x + w, y + h - r),
                      (x, y + h - r)], col, alpha)


# tiny 5x7 bitmap font for the caption / speech bubble
FONT = {
    "Z": ["11111", "00010", "00100", "01000", "10000", "10000", "11111"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    "-": ["00000", "00000", "00000", "01110", "00000", "00000", "00000"],
    " ": ["00000"] * 7,
}


def draw_text(c, text, cx, cy, scale, col):
    w = len(text) * 6 * scale - scale
    x0 = cx - w / 2
    y0 = cy - 7 * scale / 2
    for i, ch in enumerate(text):
        glyph = FONT.get(ch, FONT[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    x = x0 + (i * 6 + gx) * scale
                    y = y0 + gy * scale
                    c.polygon([(x, y), (x + scale, y), (x + scale, y + scale),
                               (x, y + scale)], col)


def star(c, cx, cy, r, col, alpha=1.0):
    c.polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
               (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
               (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
               (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)], col, alpha)


def draw_wall(c, rng):
    # vertical gradient spaceship wall
    for y in range(H):
        t = y / H
        col = tuple(int(WALL_A[i] * (1 - t) + WALL_B[i] * t) for i in range(3))
        c.span(y * SS, 0, CW - 1, col)
        c.span(y * SS + 1, 0, CW - 1, col)
    # wall panels + rivets
    for x in (60, 300, 940):
        c.line(x, 0, x, H, 4, PANEL, 0.7)
    c.line(0, 880, W, 880, 4, PANEL, 0.7)
    for x in range(90, W, 120):
        for y in (46, 852):
            c.circle(x, y, 6, METAL_D)
            c.circle(x - 2, y - 2, 2.5, METAL)
    # a small blinking-looking status light strip, top left
    for i, col in enumerate([RED, YELLOW, TEAL]):
        c.circle(84 + i * 44, 104, 13, col)
        c.circle(80 + i * 44, 100, 4, CLOUD, 0.8)


def draw_window(c, rng):
    cx, cy, r_in = 688, 322, 238
    # porthole frame
    c.circle(cx, cy, r_in + 44, METAL_D)
    c.circle(cx, cy, r_in + 34, METAL)
    c.circle(cx, cy, r_in + 8, METAL_D)
    c.circle(cx, cy, r_in, SPACE)
    clip = (cx, cy, r_in)
    # stars inside the window
    for _ in range(90):
        a = rng.uniform(0, 2 * math.pi)
        rr = r_in * math.sqrt(rng.uniform(0, 1))
        x, y = cx + rr * math.cos(a), cy + rr * math.sin(a)
        c.circle(x, y, rng.uniform(1.2, 3.2), CLOUD, rng.uniform(0.5, 1.0))
    star(c, cx - 168, cy - 150, 13, YELLOW)
    star(c, cx + 180, cy - 118, 10, CLOUD)
    # Earth, low in the window, clipped by the glass
    ex, ey, er = cx + 6, cy + 196, 218
    c.circle(ex, ey, er, EARTH, clip=clip)
    c.ellipse(ex - 60, ey - 70, 150, 90, EARTH_L, 0.55, clip=clip)
    # continents: clusters of overlapping blobs, irregular coastlines
    for (x, y, rx, ry, col) in [
            (ex - 132, ey - 104, 52, 34, LAND), (ex - 96, ey - 84, 46, 40, LAND),
            (ex - 74, ey - 44, 34, 46, LAND_D), (ex - 118, ey - 52, 30, 26, LAND_D),
            (ex + 18, ey - 132, 58, 30, LAND), (ex + 72, ey - 116, 52, 36, LAND),
            (ex + 118, ey - 84, 40, 44, LAND_D), (ex + 62, ey - 76, 36, 28, LAND_D),
            (ex - 16, ey - 34, 42, 26, LAND), (ex + 148, ey - 22, 34, 24, LAND),
            (ex - 160, ey - 66, 26, 20, LAND_D)]:
        c.ellipse(x, y, rx, ry, col, clip=clip)
    # clouds: puffy clusters, not flat streaks
    for (x, y, s) in [(ex - 128, ey - 138, 0.72), (ex + 6, ey - 104, 0.9),
                      (ex + 128, ey - 148, 0.65), (ex - 44, ey - 52, 0.8),
                      (ex + 98, ey - 44, 0.7)]:
        for dx, dy, r in [(-34, 4, 20), (-12, -6, 26), (14, -4, 24),
                          (36, 5, 18), (0, 8, 22)]:
            c.circle(x + dx * s, y + dy * s, r * s, CLOUD, 0.92, clip=clip)
    # atmosphere rim
    c.arc(cx, cy, r_in - 4, 118, 232, 7, EARTH_L, 0.8)
    # bolts around the frame
    for i in range(12):
        a = i * math.pi / 6 + 0.26
        x, y = cx + (r_in + 21) * math.cos(a), cy + (r_in + 21) * math.sin(a)
        c.circle(x, y, 9, METAL_D)
        c.circle(x - 3, y - 3, 3, CLOUD)


def draw_corgi(c):
    # backpack peeking out behind the suit
    c.rrect(168, 560, 120, 210, 34, TEAL)
    c.rrect(188, 592, 80, 60, 16, hx("1f8a7d"))
    c.circle(228, 700, 17, YELLOW)
    c.circle(228, 700, 8, RED)
    c.line(240, 560, 268, 470, 9, METAL_D)          # antenna
    c.circle(270, 464, 13, RED)
    c.circle(266, 460, 4, CLOUD)

    # stubby floating legs + boots (drawn before torso)
    c.rot_ellipse(330, 806, 52, 86, 24, SUIT)
    c.rot_ellipse(500, 822, 52, 86, -32, SUIT)
    c.rot_ellipse(300, 878, 58, 34, 18, RED)        # boots
    c.rot_ellipse(548, 876, 58, 34, -24, RED)
    c.rot_ellipse(300, 866, 58, 16, 18, CREAM)
    c.rot_ellipse(548, 864, 58, 16, -24, CREAM)

    # round little suit torso, tilted as if drifting
    c.rot_ellipse(414, 668, 178, 158, -8, SUIT)
    c.rot_ellipse(414, 716, 168, 116, -8, SUIT_SH, 0.55)
    c.rot_ellipse(400, 640, 150, 128, -8, SUIT)
    # belly patch + chest control panel
    c.ellipse(404, 736, 92, 62, CREAM)
    c.rrect(340, 636, 128, 80, 18, hx("dfe9f2"))
    for i, col in enumerate([RED, TEAL, YELLOW]):
        c.circle(372 + i * 34, 664, 12, col)
        c.circle(368 + i * 34, 660, 4, CLOUD, 0.85)
    c.rrect(360, 688, 88, 14, 7, METAL_D)
    # mission patch: tiny ramen bowl, clear of both arms
    c.circle(296, 724, 30, RED)
    c.circle(296, 724, 24, CREAM)
    c.polygon([(278, 722), (314, 722), (306, 738), (286, 738)], RED)
    c.ellipse(296, 721, 18, 6, BROTH)
    c.arc(296, 712, 11, 180, 360, 4, NOODLE_D)
    # belt
    c.arc(414, 668, 158, 24, 156, 20, TEAL)

    # left arm waving behind, right arm reaching to the chopsticks
    c.curve((292, 640), (206, 610), (176, 522), 62, SUIT)
    c.circle(176, 514, 34, ORANGE)                  # paw
    for dx, dy in [(-24, -22), (0, -32), (24, -22)]:
        c.circle(176 + dx, 514 + dy, 13, ORANGE)
    c.ellipse(176, 520, 16, 13, PINK)               # paw pad
    c.curve((528, 630), (588, 592), (612, 536), 60, SUIT)
    c.circle(616, 528, 32, ORANGE)                  # chopstick paw

    # ---- head inside the helmet ----
    # ears first (big corgi triangles)
    c.polygon([(300, 392), (272, 238), (392, 318)], ORANGE)
    c.polygon([(500, 392), (528, 238), (408, 318)], ORANGE)
    c.polygon([(306, 362), (292, 272), (364, 322)], PINK)
    c.polygon([(494, 362), (508, 272), (436, 322)], PINK)
    # face
    c.ellipse(400, 446, 152, 130, ORANGE)
    c.ellipse(400, 420, 152, 104, ORANGE)
    # white blaze + muzzle
    c.polygon([(372, 330), (428, 330), (446, 470), (354, 470)], CREAM)
    c.ellipse(400, 508, 102, 72, CREAM)
    c.ellipse(318, 486, 52, 40, CREAM, 0.9)
    c.ellipse(482, 486, 52, 40, CREAM, 0.9)
    # cheeks
    c.ellipse(300, 496, 30, 19, PINK, 0.85)
    c.ellipse(500, 496, 30, 19, PINK, 0.85)
    # happy eyes glancing right toward the noodles
    for ex in (336, 464):
        c.ellipse(ex, 438, 25, 31, INK)
        c.circle(ex + 9, 426, 9, CLOUD)
        c.circle(ex - 7, 450, 4.5, CLOUD)
    # raised brows
    c.arc(336, 402, 30, 200, 320, 9, ORANGE_D)
    c.arc(464, 402, 30, 220, 340, 9, ORANGE_D)
    # nose
    c.ellipse(400, 488, 27, 19, INK)
    c.ellipse(390, 481, 9, 6, CLOUD, 0.85)
    # open slurping mouth (noodle strand lands here later)
    c.ellipse(428, 542, 40, 30, hx("8c2f39"))
    c.ellipse(428, 556, 28, 16, PINK_D)
    c.ellipse(414, 526, 15, 9, CLOUD)               # tooth
    c.arc(386, 516, 26, 20, 130, 7, INK, 0.75)      # smile crease

    # ---- glass helmet over everything ----
    c.circle(400, 428, 212, hx("bfe3f7"), 0.20)
    c.ring(400, 428, 216, 200, METAL)
    c.ring(400, 428, 200, 194, METAL_D, 0.7)
    c.rot_ellipse(268, 322, 104, 20, -42, CLOUD, 0.34)  # glass shine
    c.rot_ellipse(302, 282, 58, 11, -42, CLOUD, 0.28)
    c.circle(560, 300, 10, CLOUD, 0.75)
    # helmet base: reinforce the lower rim only, chest stays visible
    c.arc(400, 428, 208, 42, 138, 15, METAL_D)
    c.circle(596, 452, 20, YELLOW)
    c.circle(596, 452, 12, hx("ffe89a"))
    # re-draw the chopstick paw over the glass edge so the grip reads
    c.circle(616, 528, 32, ORANGE)
    c.ellipse(616, 536, 15, 12, PINK)


def draw_ramen(c, rng):
    # floating instant-ramen cup, front right
    cx, top, bot = 712, 664, 812
    c.polygon([(cx - 118, top), (cx + 118, top), (cx + 86, bot),
               (cx - 86, bot)], CREAM)
    c.polygon([(cx - 118, top), (cx + 118, top), (cx + 110, top + 52),
               (cx - 110, top + 52)], RED)
    c.polygon([(cx - 94, bot - 34), (cx + 94, bot - 34), (cx + 86, bot),
               (cx - 86, bot)], RED)
    # cup label: sun + wave
    c.circle(cx, 752, 34, YELLOW)
    c.circle(cx, 752, 25, hx("ffd97a"))
    c.arc(cx, 752, 44, 15, 165, 8, TEAL)
    # broth surface + noodle mound
    c.ellipse(cx, top, 118, 30, RED_D)
    c.ellipse(cx, top - 2, 108, 26, BROTH)
    for i in range(7):
        x = cx - 78 + i * 26
        c.arc(x, top - 8, 17, 180, 360, 9, NOODLE if i % 2 else NOODLE_D)
    # toppings in the cup
    c.circle(cx - 62, top - 12, 17, CREAM)           # narutomaki
    c.arc(cx - 62, top - 12, 9, 0, 300, 5, PINK_D)
    c.ellipse(cx + 58, top - 10, 22, 15, CREAM)      # egg
    c.circle(cx + 58, top - 12, 9, YELLOW)
    for dx in (-24, 6, 34):
        c.ring(cx + dx, top - 14, 8, 4, LAND_D)      # spring onion

    # chopsticks from the paw down to the lifted noodles
    c.line(596, 500, 724, 640, 11, BROWN)
    c.line(632, 496, 756, 626, 11, hx("96603a"))
    # lifted noodle bundle hanging from the chopstick tips
    for i in range(6):
        x = 700 + i * 11
        sway = 14 if i % 2 else -10
        c.curve((x, 618), (x + sway, 668), (x - 6, 716), 8,
                NOODLE if i % 2 else NOODLE_D)
    c.ellipse(728, 620, 40, 17, NOODLE)
    c.arc(716, 612, 16, 180, 360, 8, NOODLE_D)
    c.arc(742, 612, 16, 180, 360, 8, NOODLE)

    # the heroic slurp strand: bundle -> mouth, with a wobble
    c.curve((700, 612), (580, 520), (452, 536), 10, NOODLE_D)
    c.curve((700, 612), (580, 520), (452, 536), 6, NOODLE)
    c.curve((694, 630), (584, 556), (458, 552), 6, NOODLE)
    # broth droplets flying off the strand
    for (x, y, r) in [(560, 520, 11), (616, 566, 8), (512, 566, 7),
                      (652, 516, 6), (742, 700, 9), (636, 716, 7)]:
        c.circle(x, y, r, BROTH)
        c.circle(x - r * 0.35, y - r * 0.35, r * 0.35, CLOUD, 0.9)

    # escaped toppings drifting in zero gravity
    c.circle(846, 560, 30, CREAM)                    # narutomaki
    c.arc(846, 560, 19, 0, 320, 9, PINK_D)
    c.arc(846, 560, 9, 40, 360, 7, PINK)
    c.ellipse(880, 688, 40, 30, CREAM)               # egg half
    c.circle(880, 688, 18, YELLOW)
    c.circle(874, 682, 6, hx("ffe89a"))
    for (x, y) in [(812, 440), (896, 612), (612, 806), (838, 800)]:
        c.ring(x, y, 14, 7, LAND_D)
        c.ring(x, y, 7, 3.5, LAND)
    # a lone noodle doing a loop-de-loop
    c.arc(858, 352, 34, 0, 360, 8, NOODLE)
    c.curve((892, 352), (930, 392), (916, 438), 8, NOODLE_D)
    # steam curls that have given up on rising
    for (x, y) in [(640, 600), (792, 612)]:
        c.arc(x, y, 18, 90, 330, 7, CLOUD, 0.55)


def draw_extras(c, rng):
    # drifting sparkles + motion arcs around the corgi
    for (x, y, r) in [(128, 300, 16), (150, 700, 12), (920, 168, 15),
                      (96, 512, 11), (940, 880, 13)]:
        star(c, x, y, r, YELLOW)
    c.arc(400, 560, 330, 130, 196, 8, CLOUD, 0.35)
    c.arc(400, 560, 372, 140, 190, 8, CLOUD, 0.22)
    # speech bubble
    c.ellipse(196, 176, 118, 62, CLOUD)
    c.polygon([(252, 222), (306, 268), (214, 232)], CLOUD)
    draw_text(c, "SLURP!", 196, 178, 6, RED_D)
    # caption banner
    c.rrect(252, 918, 520, 76, 38, INK)
    draw_text(c, "ZERO-G RAMEN!", 512, 957, 7, YELLOW)


def render():
    rng = random.Random(20261223)
    c = Canvas()
    draw_wall(c, rng)
    draw_window(c, rng)
    draw_corgi(c)
    draw_ramen(c, rng)
    draw_extras(c, rng)
    # box-downsample SS x SS -> final pixels
    out = bytearray(W * H * 3)
    src = c.buf
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * CW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += src[i]
                    g += src[i + 1]
                    b += src[i + 2]
            o = (y * W + x) * 3
            n = SS * SS
            out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
    return bytes(out)


def png_bytes(pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)  # filter: none
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    data = png_bytes(render())
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    # read back and verify the PNG signature + size gate
    with open(path, "rb") as f:
        back = f.read()
    assert back[:8] == b"\x89PNG\r\n\x1a\n", "bad PNG signature"
    assert back == data, "read-back mismatch"
    assert len(back) <= 1048576, "over the 1 MiB gate"
    print(f"wrote {path}: {W}x{H}, {len(back)} bytes")


if __name__ == "__main__":
    main()
