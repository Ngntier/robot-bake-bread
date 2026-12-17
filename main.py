#!/usr/bin/env python3
"""A tiny flour-dusted kitchen robot proudly presenting a lopsided sourdough.

Pure-stdlib procedural illustration rendered to a 1024x1024 PNG.
The scene is built from scanline-filled ellipses (including rotated ones),
capsules and polygons on a small raster canvas, then encoded with zlib.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------- palette
CREAM_TOP = (255, 238, 205)
CREAM_BOT = (255, 205, 155)
GLOW = (255, 248, 220)
COUNTER = (176, 108, 66)
COUNTER_DARK = (140, 80, 46)
INK = (74, 44, 34)
TEAL = (84, 186, 178)
TEAL_DARK = (52, 140, 140)
TEAL_LIGHT = (150, 226, 214)
CREAM_METAL = (244, 248, 240)
CORAL = (255, 112, 96)
CHEEK = (255, 150, 140)
CRUST = (214, 138, 62)
CRUST_DARK = (172, 96, 38)
CRUST_LIGHT = (244, 184, 96)
CRUMB = (255, 226, 168)
FLOUR = (255, 252, 244)
EYE = (46, 34, 40)
GOLD = (255, 196, 64)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


class Canvas:
    """Tiny RGB raster with alpha-blended scanline primitives."""

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def blend(self, x, y, color, alpha=255):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 255:
                self.px[i:i + 3] = bytes(color)
            elif alpha > 0:
                inv = 255 - alpha
                self.px[i] = (color[0] * alpha + self.px[i] * inv) // 255
                self.px[i + 1] = (color[1] * alpha + self.px[i + 1] * inv) // 255
                self.px[i + 2] = (color[2] * alpha + self.px[i + 2] * inv) // 255

    def hline(self, x0, x1, y, color, alpha=255):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(math.ceil(x0)))
        x1 = min(self.w - 1, int(math.floor(x1)))
        if x1 < x0:
            return
        if alpha >= 255:
            start = (y * self.w + x0) * 3
            self.px[start:start + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)
        else:
            for x in range(x0, x1 + 1):
                self.blend(x, y, color, alpha)

    def vgradient(self, top, bottom, y0=0, y1=None):
        y1 = self.h - 1 if y1 is None else y1
        span = max(1, y1 - y0)
        for y in range(y0, y1 + 1):
            self.hline(0, self.w - 1, y, lerp(top, bottom, (y - y0) / span))

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, angle=0.0,
                shade_top=None, shade_bottom=None):
        """Filled ellipse, optionally rotated / vertically shaded.

        For each scanline the x-interval is solved analytically, which
        gives clean silhouettes without per-pixel distance tests.
        """
        ca, sa = math.cos(angle), math.sin(angle)
        reach = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2)
        reach_y = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2)
        y_lo = max(0, int(math.floor(cy - reach_y)))
        y_hi = min(self.h - 1, int(math.ceil(cy + reach_y)))
        for y in range(y_lo, y_hi + 1):
            dy = y - cy
            # Quadratic in dx for the rotated ellipse boundary.
            a = (ca / rx) ** 2 + (sa / ry) ** 2
            b = 2.0 * dy * ca * sa * (1.0 / rx ** 2 - 1.0 / ry ** 2)
            c = (sa * dy / rx) ** 2 + (ca * dy / ry) ** 2 - 1.0
            disc = b * b - 4.0 * a * c
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = cx + (-b - root) / (2.0 * a)
            x1 = cx + (-b + root) / (2.0 * a)
            col = color
            if shade_top is not None:
                t = min(1.0, max(0.0, (y - (cy - reach_y)) / (2.0 * reach_y)))
                col = lerp(shade_top, shade_bottom, t)
            self.hline(x0, x1, y, col, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def rounded_rect(self, x, y, w, h, r, color, alpha=255,
                     shade_top=None, shade_bottom=None):
        r = min(r, w / 2.0, h / 2.0)
        for yy in range(int(math.floor(y)), int(math.ceil(y + h)) + 1):
            if yy < y + r:
                dy = (y + r) - yy
                inset = r - math.sqrt(max(0.0, r * r - dy * dy))
            elif yy > y + h - r:
                dy = yy - (y + h - r)
                inset = r - math.sqrt(max(0.0, r * r - dy * dy))
            else:
                inset = 0.0
            col = color
            if shade_top is not None:
                t = min(1.0, max(0.0, (yy - y) / h))
                col = lerp(shade_top, shade_bottom, t)
            self.hline(x + inset, x + w - inset, yy, col, alpha)

    def capsule(self, x0, y0, x1, y1, r, color, alpha=255):
        """Thick round-capped line segment."""
        lo_x = max(0, int(math.floor(min(x0, x1) - r)))
        hi_x = min(self.w - 1, int(math.ceil(max(x0, x1) + r)))
        lo_y = max(0, int(math.floor(min(y0, y1) - r)))
        hi_y = min(self.h - 1, int(math.ceil(max(y0, y1) + r)))
        dx, dy = x1 - x0, y1 - y0
        length2 = dx * dx + dy * dy or 1.0
        for y in range(lo_y, hi_y + 1):
            for x in range(lo_x, hi_x + 1):
                t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / length2))
                px, py = x0 + t * dx, y0 + t * dy
                if (x - px) ** 2 + (y - py) ** 2 <= r * r:
                    self.blend(x, y, color, alpha)

    def polygon(self, points, color, alpha=255):
        ys = [p[1] for p in points]
        for y in range(max(0, int(math.floor(min(ys)))),
                       min(self.h - 1, int(math.ceil(max(ys)))) + 1):
            nodes = []
            n = len(points)
            for i in range(n):
                x0, y0 = points[i]
                x1, y1 = points[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.hline(nodes[i], nodes[i + 1], y, color, alpha)

    def sparkle(self, cx, cy, r, color=GOLD, alpha=230):
        pts = []
        for i in range(8):
            ang = math.pi / 4.0 * i - math.pi / 2.0
            rad = r if i % 2 == 0 else r * 0.32
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        self.polygon(pts, color, alpha)


def flour_puff(cv, cx, cy, scale, alpha=210):
    """A soft cluster of overlapping white blobs = a puff of flour."""
    blobs = [(0, 0, 34), (-30, 8, 24), (30, 10, 26), (-12, -16, 22),
             (16, -14, 20), (0, 16, 26)]
    for ox, oy, r in blobs:
        cv.circle(cx + ox * scale, cy + oy * scale, r * scale, FLOUR, alpha)


def draw_background(cv):
    cv.vgradient(CREAM_TOP, CREAM_BOT)
    # One big soft window glow behind the hero, nothing else to compete.
    for r, a in ((430, 60), (380, 70), (330, 90)):
        cv.circle(512, 430, r, GLOW, a)
    cv.circle(512, 430, 300, (255, 250, 230), 120)
    # Simple counter the robot stands on.
    cv.hline(0, W - 1, 852, COUNTER_DARK)
    for y in range(853, H):
        t = (y - 853) / (H - 853)
        cv.hline(0, W - 1, y, lerp(COUNTER, COUNTER_DARK, t))
    cv.rounded_rect(0, 838, W, 18, 8, (196, 128, 80))
    # A few quiet flour footprints trailing across the counter.
    for i, (fx, fy) in enumerate(((300, 930), (360, 962), (660, 958), (724, 926))):
        cv.ellipse(fx, fy, 26, 10, FLOUR, 90)
        cv.ellipse(fx + 14, fy - 12, 12, 6, FLOUR, 80)


def draw_loaf(cv):
    """Hilariously lopsided sourdough: one huge proud dome, one sad flop."""
    tilt = -0.16
    # Dark outline pass, slightly larger than every crust shape.
    cv.ellipse(478, 300, 322, 196, INK, angle=tilt)
    cv.ellipse(766, 436, 124, 96, INK, angle=0.62)
    cv.ellipse(238, 392, 104, 78, INK, angle=-0.35)
    # Main crust with a baked vertical gradient.
    cv.ellipse(478, 296, 310, 184, CRUST, angle=tilt,
               shade_top=CRUST_LIGHT, shade_bottom=CRUST_DARK)
    # The droopy right-hand end that gives up and flops downward.
    cv.ellipse(764, 430, 112, 86, CRUST, angle=0.62,
               shade_top=CRUST_LIGHT, shade_bottom=CRUST_DARK)
    # Smaller left shoulder, so the silhouette is gloriously uneven.
    cv.ellipse(242, 386, 94, 68, CRUST, angle=-0.35,
               shade_top=CRUST_LIGHT, shade_bottom=CRUST)
    # Golden highlight sweeping over the big dome.
    cv.ellipse(430, 208, 210, 82, (255, 205, 120), 110, angle=tilt)
    cv.ellipse(392, 186, 120, 44, (255, 226, 160), 120, angle=tilt)
    # Scoring slashes: pale crumb crescents bursting through the crust.
    # Each slash is a crumb ellipse partly covered by a crust-coloured
    # ellipse offset upward, leaving a curved smile of pale crumb.
    for cx, cy, rx, ang in ((330, 252, 74, -0.5), (478, 214, 88, -0.42),
                            (618, 246, 70, -0.34), (748, 398, 46, 0.4)):
        cv.ellipse(cx, cy + 4, rx, 18, CRUST_DARK, 170, angle=ang)
        cv.ellipse(cx, cy, rx - 6, 15, CRUMB, 255, angle=ang)
        cv.ellipse(cx - 4, cy - 13, rx - 14, 13, CRUST_LIGHT, 235, angle=ang)
    # Flour dusting settled on top of the loaf, kept bold and readable.
    for cx, cy, rx, ry, a in ((392, 160, 128, 28, 205), (566, 182, 94, 22, 180),
                              (288, 322, 62, 18, 130), (706, 348, 56, 17, 150),
                              (470, 132, 70, 18, 170)):
        cv.ellipse(cx, cy, rx, ry, FLOUR, a, angle=tilt)
    # A couple of crumbs escaping the flop.
    cv.circle(852, 540, 13, CRUST_LIGHT)
    cv.circle(818, 580, 9, CRUST)
    cv.circle(878, 498, 8, CRUMB)


def draw_robot(cv):
    """Tiny earnest robot, chest out, holding the loaf overhead like a trophy."""
    cx = 512
    # Grounding shadow.
    cv.ellipse(cx, 880, 170, 30, (120, 62, 34), 120)

    # Raised arms first, so the hands tuck under the loaf.
    for side in (-1, 1):
        shoulder = (cx + side * 78, 668)
        elbow = (cx + side * 150, 580)
        hand = (cx + side * 138, 478)
        cv.capsule(shoulder[0], shoulder[1], elbow[0], elbow[1], 27, INK)
        cv.capsule(elbow[0], elbow[1], hand[0], hand[1], 24, INK)
        cv.capsule(shoulder[0], shoulder[1], elbow[0], elbow[1], 19, TEAL_DARK)
        cv.capsule(elbow[0], elbow[1], hand[0], hand[1], 16, TEAL)
        # Round mitten hands gripping the crust.
        cv.circle(hand[0], hand[1], 34, INK)
        cv.circle(hand[0], hand[1], 27, CREAM_METAL)
        cv.circle(hand[0] - 8, hand[1] - 9, 9, FLOUR, 220)

    # Stubby legs and big proud feet.
    for side in (-1, 1):
        cv.capsule(cx + side * 42, 790, cx + side * 52, 842, 20, INK)
        cv.capsule(cx + side * 42, 790, cx + side * 52, 842, 13, TEAL_DARK)
        cv.ellipse(cx + side * 58, 858, 52, 24, INK)
        cv.ellipse(cx + side * 58, 854, 45, 19, CORAL)
        cv.ellipse(cx + side * 44, 846, 18, 7, (255, 170, 155), 200)

    # Pear-shaped body, chest puffed out.
    cv.ellipse(cx, 716, 108, 112, INK)
    cv.ellipse(cx, 712, 99, 104, TEAL,
               shade_top=TEAL_LIGHT, shade_bottom=TEAL_DARK)
    # Cream belly panel with a glowing heart-light.
    cv.ellipse(cx, 742, 62, 66, CREAM_METAL)
    cv.circle(cx - 16, 724, 17, CORAL)
    cv.circle(cx + 16, 724, 17, CORAL)
    cv.polygon([(cx - 31, 730), (cx + 31, 730), (cx, 778)], CORAL)
    cv.circle(cx - 10, 718, 6, (255, 190, 175), 220)
    # Rivets down the belly.
    for ry in (796, 818):
        cv.circle(cx, ry, 5, TEAL_DARK)

    # Head: a friendly dome, tilted up toward its masterpiece.
    cv.ellipse(cx, 586, 104, 92, INK)
    cv.ellipse(cx, 582, 95, 84, CREAM_METAL,
               shade_top=(255, 255, 250), shade_bottom=(214, 232, 224))
    # Teal cap band across the top of the head.
    cv.ellipse(cx, 528, 88, 40, TEAL, angle=0.0)
    cv.ellipse(cx, 540, 92, 34, CREAM_METAL)
    # Ear dials.
    for side in (-1, 1):
        cv.circle(cx + side * 100, 592, 24, INK)
        cv.circle(cx + side * 100, 592, 17, GOLD)
        cv.circle(cx + side * 100, 592, 7, CORAL)
    # Coral neckerchief, knotted with a flourish under the chin.
    cv.polygon([(cx - 52, 670), (cx + 52, 670), (cx, 722)], INK)
    cv.polygon([(cx - 44, 668), (cx + 44, 668), (cx, 712)], CORAL)
    cv.circle(cx, 676, 13, INK)
    cv.circle(cx, 676, 9, (255, 140, 120))

    # Beaming face: huge eyes gazing up at the loaf, open delighted smile.
    for side in (-1, 1):
        ex = cx + side * 40
        cv.ellipse(ex, 588, 21, 27, EYE)
        cv.circle(ex - 6, 572, 8, (255, 255, 255))
        cv.circle(ex + 7, 594, 4, (255, 255, 255), 220)
        # Arched, delighted brows: inner ends lifted high.
        cv.capsule(ex - side * 20, 542, ex + side * 4, 532, 6, INK)
        cv.capsule(ex + side * 4, 532, ex + side * 20, 542, 6, INK)
    cv.ellipse(cx - 68, 626, 20, 12, CHEEK, 190)
    cv.ellipse(cx + 68, 626, 20, 12, CHEEK, 190)
    # Open smile.
    cv.ellipse(cx, 630, 30, 24, INK)
    cv.ellipse(cx, 624, 30, 20, CREAM_METAL)
    cv.ellipse(cx, 638, 24, 15, (120, 52, 48))
    cv.ellipse(cx, 646, 15, 8, (255, 130, 130))

    # Flour everywhere: on the cap, one cheek, the chest, a handprint.
    cv.ellipse(cx - 44, 516, 40, 16, FLOUR, 225, angle=-0.25)
    cv.ellipse(cx + 58, 606, 22, 14, FLOUR, 200, angle=0.4)
    cv.ellipse(cx - 66, 690, 30, 18, FLOUR, 180, angle=0.5)
    cv.circle(cx + 70, 752, 15, FLOUR, 190)
    cv.circle(cx + 88, 736, 8, FLOUR, 190)
    cv.circle(cx + 54, 734, 8, FLOUR, 190)


def draw_scene(cv):
    draw_background(cv)
    # Flour puffs drifting at the sides, kept clear of the hero.
    flour_puff(cv, 150, 640, 0.9, 170)
    flour_puff(cv, 884, 618, 0.8, 160)
    flour_puff(cv, 196, 300, 0.55, 120)
    draw_robot(cv)
    draw_loaf(cv)
    # Hands re-drawn over the crust edge so the grip reads clearly.
    for side in (-1, 1):
        hand = (512 + side * 138, 478)
        cv.circle(hand[0], hand[1] + 16, 30, INK)
        cv.circle(hand[0], hand[1] + 16, 23, CREAM_METAL)
        cv.circle(hand[0] - 7, hand[1] + 8, 8, FLOUR, 220)
    # Warm steam curls rising off the fresh crust: gentle S-curves.
    for sx, sway in ((360, -18), (512, 16), (656, -14)):
        pts = [(sx, 92), (sx + sway, 68), (sx - sway // 2, 44),
               (sx + sway // 2, 22)]
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            cv.capsule(ax, ay, bx, by, 6, FLOUR, 95)
    # Pride sparkles around the loaf.
    cv.sparkle(140, 150, 34)
    cv.sparkle(902, 196, 40)
    cv.sparkle(826, 96, 24)
    cv.sparkle(196, 470, 22)
    # A final dusting of flour motes in the warm light.
    for mx, my, mr in ((250, 180, 6), (760, 140, 5), (880, 360, 6),
                       (128, 430, 5), (660, 90, 4), (330, 96, 5)):
        cv.circle(mx, my, mr, FLOUR, 200)


def encode_png(cv):
    raw = bytearray()
    stride = cv.w * 3
    for y in range(cv.h):
        raw.append(0)
        raw.extend(cv.px[y * stride:(y + 1) * stride])

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    cv = Canvas(W, H)
    draw_scene(cv)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as fh:
        fh.write(encode_png(cv))


if __name__ == "__main__":
    main()
