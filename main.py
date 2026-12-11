#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M. -- the egg-and-spoon race.

A program that writes ONE image: the inside of a fridge at 3 a.m., where
the food is living its secret night life. Tonight's secret: the eggs are
holding an egg-and-spoon race across the middle shelf, the milk carton
referees with a checkered flag, and the jars on the top shelf cheer them on.

Pure Python standard library only (os, sys, zlib, struct, math). No
network, no clock, no randomness: the same input always draws the same
pixels, so the two grader runs are byte-identical.

Writes /output/entry.png (or $MAKEFUN_OUTPUT_DIR/entry.png).
"""

import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------------------
# Framebuffer: RGBA bytearray, origin top-left.
# ---------------------------------------------------------------------------
FB = bytearray(W * H * 4)


def _row_bytes(r, g, b, a=255):
    return bytes((r, g, b, a)) * W


def fill_rect(x0, y0, x1, y1, color):
    """Fill an axis-aligned rectangle (clipped). color = (r, g, b[, a])."""
    x0 = max(0, int(x0))
    y0 = max(0, int(y0))
    x1 = min(W, int(x1))
    y1 = min(H, int(y1))
    if x1 <= x0 or y1 <= y0:
        return
    r, g, b = color[0], color[1], color[2]
    a = color[3] if len(color) > 3 else 255
    span = bytes((r, g, b, a)) * (x1 - x0)
    for y in range(y0, y1):
        off = (y * W + x0) * 4
        FB[off:off + len(span)] = span


def blend(fg, bg, alpha):
    """Pre-blend fg over bg (both (r, g, b)) by alpha 0..1 -> (r, g, b)."""
    return tuple(int(round(fg[i] * alpha + bg[i] * (1.0 - alpha))) for i in range(3))


def fill_ellipse(cx, cy, rx, ry, color):
    """Fill an axis-aligned ellipse (clipped)."""
    if rx <= 0 or ry <= 0:
        return
    y0 = max(0, int(math.floor(cy - ry)))
    y1 = min(H - 1, int(math.ceil(cy + ry)))
    r, g, b = color[0], color[1], color[2]
    a = color[3] if len(color) > 3 else 255
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        if abs(dy) > 1.0:
            continue
        dx = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
        xa = max(0, int(math.ceil(cx - dx)))
        xb = min(W - 1, int(math.floor(cx + dx)))
        if xb < xa:
            continue
        span = bytes((r, g, b, a)) * (xb - xa + 1)
        off = (y * W + xa) * 4
        FB[off:off + len(span)] = span


def fill_polygon(points, color):
    """Fill a polygon given as [(x, y), ...] (clipped, scanline)."""
    if len(points) < 3:
        return
    ys = [p[1] for p in points]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(H - 1, int(math.ceil(max(ys))))
    r, g, b = color[0], color[1], color[2]
    a = color[3] if len(color) > 3 else 255
    n = len(points)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1p = points[i]
            x2, y2p = points[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                if y2p != y1p:
                    xs.append(x1 + (y - y1p) * (x2 - x1) / (y2p - y1p))
        if len(xs) < 2:
            continue
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa = max(0, int(math.ceil(xs[k])))
            xb = min(W - 1, int(math.floor(xs[k + 1])))
            if xb < xa:
                continue
            span = bytes((r, g, b, a)) * (xb - xa + 1)
            off = (y * W + xa) * 4
            FB[off:off + len(span)] = span


def ellipse_points(cx, cy, rx, ry, angle_deg=0.0, steps=48):
    """Points of a (possibly rotated) ellipse outline."""
    th = math.radians(angle_deg)
    ct, st = math.cos(th), math.sin(th)
    pts = []
    for i in range(steps):
        t = 2.0 * math.pi * i / steps
        x = rx * math.cos(t)
        y = ry * math.sin(t)
        pts.append((cx + x * ct - y * st, cy + x * st + y * ct))
    return pts


def fill_rot_ellipse(cx, cy, rx, ry, angle_deg, color):
    fill_polygon(ellipse_points(cx, cy, rx, ry, angle_deg), color)


def thick_line(x0, y0, x1, y1, width, color):
    """Draw a thick line as a quad."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L == 0:
        fill_ellipse(x0, y0, width / 2.0, width / 2.0, color)
        return
    nx, ny = -dy / L * width / 2.0, dx / L * width / 2.0
    fill_polygon([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                  (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color)
    fill_ellipse(x0, y0, width / 2.0, width / 2.0, color)
    fill_ellipse(x1, y1, width / 2.0, width / 2.0, color)


# ---------------------------------------------------------------------------
# PNG encoder (stdlib zlib only, filter 0, RGBA).
# ---------------------------------------------------------------------------
def _chunk(tag, data):
    out = struct.pack(">I", len(data)) + tag + data
    out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return out


def write_png(path, width, height, fb):
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter: none
        raw += fb[y * width * 4:(y + 1) * width * 4]
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", ihdr)
    png += _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += _chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------
NAVY_TOP = (11, 27, 51)
NAVY_BOT = (18, 41, 74)
WALL_LINE = (28, 58, 96)
SHELF_TOP = (61, 106, 153)
SHELF_FACE = (36, 72, 110)
SHELF_EDGE = (92, 140, 185)
BULB_CORE = (255, 246, 216)
BULB = (255, 220, 130)
GLOW = (255, 214, 120)
EGG = (253, 253, 244)
EGG_SHADE = (214, 210, 190)
WOOD = (176, 122, 63)
WOOD_DARK = (140, 94, 44)
INK = (24, 28, 38)
WHITE = (255, 255, 255)
MILK = (248, 249, 252)
MILK_BLUE = (46, 110, 190)
CHECK_DARK = (16, 18, 24)
PICKLE = (104, 160, 74)
JAM = (178, 52, 66)
YOGURT = (244, 238, 244)
MUSTARD = (232, 178, 44)


def background():
    """Night fridge interior: vertical gradient + wall seams + floor shade."""
    for y in range(H):
        t = y / (H - 1)
        r = int(round(NAVY_TOP[0] + (NAVY_BOT[0] - NAVY_TOP[0]) * t))
        g = int(round(NAVY_TOP[1] + (NAVY_BOT[1] - NAVY_TOP[1]) * t))
        b = int(round(NAVY_TOP[2] + (NAVY_BOT[2] - NAVY_TOP[2]) * t))
        span = bytes((r, g, b, 255)) * W
        off = y * W * 4
        FB[off:off + len(span)] = span
    # back-wall seams
    fill_rect(298, 0, 302, H, WALL_LINE)
    fill_rect(700, 0, 704, H, WALL_LINE)
    # cold floor shade at the bottom
    for y in range(950, H):
        t = (y - 950) / 73.0
        c = blend((4, 10, 22), NAVY_BOT, min(1.0, t * 0.9))
        fill_rect(0, y, W, y + 1, c)


def shelf(x0, x1, y, thick=22):
    """A fridge shelf board: light top edge, darker face."""
    fill_rect(x0, y, x1, y + 4, SHELF_EDGE)
    fill_rect(x0, y + 4, x1, y + thick, SHELF_FACE)
    fill_rect(x0, y + thick - 3, x1, y + thick, (24, 48, 78))


def jar_face(cx, cy, r, mouth_open=True):
    """Two eyes + a cheering mouth on a jar at (cx, cy), radius r."""
    fill_ellipse(cx - r * 0.35, cy - r * 0.15, r * 0.11, r * 0.14, INK)
    fill_ellipse(cx + r * 0.35, cy - r * 0.15, r * 0.11, r * 0.14, INK)
    fill_ellipse(cx - r * 0.35, cy - r * 0.22, r * 0.04, r * 0.05, WHITE)
    fill_ellipse(cx + r * 0.35, cy - r * 0.22, r * 0.04, r * 0.05, WHITE)
    if mouth_open:
        fill_ellipse(cx, cy + r * 0.35, r * 0.20, r * 0.26, (90, 30, 40))
    else:
        thick_line(cx - r * 0.18, cy + r * 0.35, cx + r * 0.18, cy + r * 0.35,
                   max(2, r * 0.07), INK)


def arm_up(x, y, dx, length, color=INK, width=5):
    thick_line(x, y, x + dx, y - length, width, color)
    fill_ellipse(x + dx, y - length, width * 0.9, width * 0.9, color)


def crowd():
    """The top shelf: jars cheering the race on."""
    shelf(60, 964, 170)
    # pickle jar
    fill_rect(210, 84, 286, 170, PICKLE)
    fill_rect(210, 84, 286, 100, (70, 116, 48))
    fill_ellipse(248, 84, 38, 10, (70, 116, 48))
    jar_face(248, 132, 34)
    arm_up(212, 120, -14, 34)
    arm_up(284, 120, 14, 34)
    # jam jar
    fill_rect(342, 96, 406, 170, JAM)
    fill_rect(342, 96, 406, 110, (140, 36, 48))
    fill_ellipse(374, 96, 32, 9, (140, 36, 48))
    jar_face(374, 138, 30)
    arm_up(344, 128, -12, 30)
    arm_up(404, 128, 12, 30)
    # yogurt cup
    fill_polygon([(462, 108), (522, 108), (516, 170), (468, 170)], YOGURT)
    fill_rect(458, 100, 526, 110, (214, 92, 130))
    jar_face(492, 142, 26)
    arm_up(464, 130, -12, 26)
    arm_up(520, 130, 12, 26)
    # mustard bottle
    fill_polygon([(582, 118), (618, 118), (614, 170), (586, 170)], MUSTARD)
    fill_ellipse(600, 116, 18, 12, MUSTARD)
    fill_rect(592, 96, 608, 108, (200, 40, 40))
    jar_face(600, 146, 24)
    arm_up(584, 136, -11, 24)
    arm_up(616, 136, 11, 24)
    # little cheese wedge watching, quieter
    fill_polygon([(670, 170), (738, 170), (738, 122)], (240, 196, 74))
    fill_ellipse(710, 148, 5, 6, INK)
    fill_ellipse(722, 148, 5, 6, INK)


def mid_shelf():
    """A quiet middle shelf: background bottles, asleep, not racing."""
    shelf(60, 560, 400, 18)
    # small ketchup bottle
    fill_polygon([(118, 344), (148, 344), (146, 400), (120, 400)], (150, 44, 54))
    fill_rect(124, 330, 142, 346, (210, 210, 210))
    # small green jar
    fill_rect(196, 358, 238, 400, (88, 138, 66))
    fill_rect(196, 358, 238, 368, (60, 100, 46))
    # a lone orange, asleep in the dark
    fill_ellipse(300, 384, 20, 18, (216, 120, 44))
    fill_ellipse(296, 378, 6, 5, (240, 150, 70))


def glow():
    """Bulb glow rings + light cone. Drawn BEFORE the jars and clock so
    the opaque pre-blended rings tint only the back wall, never the food."""
    bg = (16, 36, 66)
    for rx, ry, a in ((320, 224, 0.03), (280, 196, 0.04), (240, 168, 0.05),
                      (200, 140, 0.07), (160, 112, 0.09), (120, 84, 0.12),
                      (85, 60, 0.16), (55, 40, 0.22)):
        fill_ellipse(800, 78, rx, ry, blend(GLOW, bg, a))
    # light cone down to the track (soft, narrow)
    fill_polygon([(782, 96), (818, 96), (900, 700), (700, 700)],
                 blend(GLOW, bg, 0.06))


def bulb():
    """The fridge bulb itself: socket + glowing bulb."""
    fill_rect(782, 0, 818, 34, (60, 66, 78))
    fill_rect(788, 30, 812, 44, (120, 126, 138))
    fill_ellipse(800, 78, 34, 44, BULB)
    fill_ellipse(800, 70, 22, 30, BULB_CORE)
    fill_ellipse(792, 62, 7, 10, WHITE)


def clock():
    """Round wall clock reading 3:00."""
    cx, cy, r = 120, 100, 52
    fill_ellipse(cx, cy, r + 6, r + 6, (30, 36, 48))
    fill_ellipse(cx, cy, r, r, (240, 242, 246))
    for k in range(12):
        a = math.radians(k * 30)
        x0 = cx + (r - 8) * math.sin(a)
        y0 = cy - (r - 8) * math.cos(a)
        x1 = cx + (r - 2) * math.sin(a)
        y1 = cy - (r - 2) * math.cos(a)
        thick_line(x0, y0, x1, y1, 3 if k % 3 == 0 else 2, INK)
    # minute hand up (12), hour hand right (3)
    thick_line(cx, cy, cx, cy - r + 16, 5, INK)
    thick_line(cx, cy, cx + r - 24, cy, 6, INK)
    fill_ellipse(cx, cy, 6, 6, (178, 52, 66))


# ---------------------------------------------------------------------------
# The race
# ---------------------------------------------------------------------------
def checkered(x0, y0, cols, rows, cell):
    """A checkered patch (finish line / flag)."""
    for r in range(rows):
        for c in range(cols):
            if (r + c) % 2 == 0:
                fill_rect(x0 + c * cell, y0 + r * cell,
                          x0 + (c + 1) * cell, y0 + (r + 1) * cell, WHITE)
            else:
                fill_rect(x0 + c * cell, y0 + r * cell,
                          x0 + (c + 1) * cell, y0 + (r + 1) * cell,
                          CHECK_DARK)


def speed_lines(x, y, n=3, gap=16, length=46):
    for i in range(n):
        yy = y + i * gap
        thick_line(x, yy, x + length, yy, 5, (200, 220, 240))


def egg_face(cx, cy, s, mood):
    """Face on an egg centred at (cx, cy), scale s. mood: lead/mid/back."""
    # eyes
    fill_ellipse(cx - 20 * s, cy - 8 * s, 7 * s, 10 * s, INK)
    fill_ellipse(cx + 20 * s, cy - 8 * s, 7 * s, 10 * s, INK)
    fill_ellipse(cx - 22 * s, cy - 12 * s, 2.5 * s, 3.5 * s, WHITE)
    fill_ellipse(cx + 18 * s, cy - 12 * s, 2.5 * s, 3.5 * s, WHITE)
    if mood == "lead":
        # determined brows + big grin
        thick_line(cx - 30 * s, cy - 26 * s, cx - 10 * s, cy - 20 * s, 5, INK)
        thick_line(cx + 30 * s, cy - 26 * s, cx + 10 * s, cy - 20 * s, 5, INK)
        fill_ellipse(cx, cy + 22 * s, 16 * s, 9 * s, (90, 30, 40))
        fill_rect(cx - 16 * s, cy + 16 * s, cx + 16 * s, cy + 20 * s, WHITE)
    elif mood == "mid":
        # gritted teeth
        thick_line(cx - 30 * s, cy - 24 * s, cx - 10 * s, cy - 20 * s, 5, INK)
        thick_line(cx + 30 * s, cy - 24 * s, cx + 10 * s, cy - 20 * s, 5, INK)
        fill_rect(cx - 14 * s, cy + 14 * s, cx + 14 * s, cy + 26 * s, WHITE)
        fill_rect(cx - 14 * s, cy + 14 * s, cx + 14 * s, cy + 17 * s, INK)
        for k in (-7, 0, 7):
            fill_rect(cx + k * s - 1, cy + 17 * s, cx + k * s + 1,
                      cy + 26 * s, INK)
    else:
        # worried, wobbling
        thick_line(cx - 28 * s, cy - 24 * s, cx - 12 * s, cy - 28 * s, 4, INK)
        thick_line(cx + 28 * s, cy - 24 * s, cx + 12 * s, cy - 28 * s, 4, INK)
        fill_ellipse(cx, cy + 22 * s, 7 * s, 9 * s, (90, 30, 40))


def racer(cx, base_y, s, tilt, mood):
    """One egg riding its spoon. base_y = where the spoon meets the shelf."""
    # spoon: handle trailing left, bowl under the egg
    hx, hy = cx - 118 * s, base_y - 6 * s
    bx, by = cx, base_y - 16 * s
    thick_line(hx, hy, bx, by, 13 * s, WOOD_DARK)
    fill_ellipse(bx, by, 62 * s, 20 * s, WOOD)
    fill_ellipse(bx, by - 3 * s, 52 * s, 14 * s, (196, 142, 82))
    # egg, leaning forward (rotated), sitting in the bowl
    ex, ey = cx + 6 * s, base_y - 16 * s - 52 * s
    fill_rot_ellipse(ex, ey, 52 * s, 68 * s, tilt, EGG_SHADE)
    fill_rot_ellipse(ex - 3 * s, ey - 3 * s, 48 * s, 64 * s, tilt, EGG)
    # arms reaching back down to the spoon handle
    thick_line(ex - 34 * s, ey + 6 * s, hx + 26 * s, hy - 4 * s, 7 * s, EGG)
    thick_line(ex + 30 * s, ey + 10 * s, hx + 44 * s, hy - 2 * s, 7 * s, EGG)
    egg_face(ex, ey - 4 * s, s, mood)
    # motion
    speed_lines(cx - 190 * s, base_y - 44 * s, 3, 16 * s, 44 * s)
    if mood == "back":
        # sweat drops flying off the wobbling egg
        fill_ellipse(cx - 62 * s, ey - 52 * s, 7 * s, 10 * s, (170, 210, 240))
        fill_ellipse(cx - 84 * s, ey - 30 * s, 5 * s, 8 * s, (170, 210, 240))


def track():
    """The middle shelf is the racetrack: a road band, 3 dashed lanes."""
    # road band the eggs race on (the shelf's top surface, seen from front)
    fill_rect(40, 640, 984, 880, (30, 58, 96))
    fill_rect(40, 640, 984, 646, SHELF_EDGE)  # shelf lip
    fill_rect(40, 876, 984, 880, (18, 36, 64))  # front edge shadow
    # dashed lane lines
    for y in (700, 770, 840):
        x = 60
        while x < 820:
            fill_rect(x, y, min(x + 34, 820), y + 5, (220, 232, 244))
            x += 62
    # checkered finish strip crossing all three lanes
    fill_rect(828, 600, 868, 868, WHITE)
    checkered(828, 600, 2, 13, 20)


def referee():
    """The milk carton, refereeing with a checkered flag."""
    x0, y0 = 892, 610  # top-left of the carton body
    # raised arm + flag pole
    thick_line(946, 668, 986, 566, 9, MILK)
    thick_line(986, 566, 986, 470, 6, WOOD_DARK)
    checkered(922, 470, 4, 3, 16)
    # carton body: gable top, white with a blue band
    fill_polygon([(892, 668), (966, 668), (966, 860), (892, 860)], MILK)
    fill_polygon([(892, 668), (929, 610), (966, 668)], MILK)
    fill_rect(892, 668, 966, 676, MILK_BLUE)
    fill_rect(892, 740, 966, 776, MILK_BLUE)
    fill_rect(900, 786, 958, 852, (214, 228, 244))
    # cap
    fill_rect(918, 598, 940, 612, MILK_BLUE)
    # face: whistle + determined eyes
    fill_ellipse(914, 700, 6, 8, INK)
    fill_ellipse(944, 700, 6, 8, INK)
    thick_line(906, 688, 922, 684, 4, INK)
    thick_line(952, 688, 936, 684, 4, INK)
    fill_ellipse(929, 726, 9, 7, INK)
    thick_line(938, 726, 962, 726, 4, INK)
    # other arm on hip
    thick_line(896, 700, 872, 748, 8, MILK)
    thick_line(872, 748, 892, 786, 8, MILK)


def mist_and_vignette():
    bg = (16, 36, 66)
    for cx, cy, rx, ry in ((220, 940, 190, 34), (560, 962, 230, 30),
                           (860, 936, 180, 32)):
        fill_ellipse(cx, cy, rx, ry, blend((200, 220, 240), bg, 0.07))
    # darken only the extreme corners for the 3 a.m. mood (subtle: the
    # bulb, clock, crowd and referee must stay readable)
    for cx, cy in ((-140, -140), (1164, -140), (-140, 1164), (1164, 1164)):
        fill_ellipse(cx, cy, 260, 260, blend((2, 6, 14), bg, 0.12))


def draw():
    background()
    glow()
    mid_shelf()
    crowd()
    bulb()
    clock()
    track()
    # three racers, leader closest to the finish line
    racer(300, 668, 0.78, -12, "back")
    racer(470, 742, 1.00, -4, "mid")
    racer(640, 826, 1.18, 8, "lead")
    referee()
    mist_and_vignette()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main(argv):
    if "--check" in argv:
        return self_check()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    draw()
    path = os.path.join(out_dir, "entry.png")
    n = write_png(path, W, H, FB)
    print("wrote %s (%d bytes, %dx%d)" % (path, n, W, H))
    return 0


def self_check():
    """Verify the written PNG the way the gate does (no render needed)."""
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    path = os.path.join(out_dir, "entry.png")
    try:
        data = open(path, "rb").read()
    except OSError as e:
        print("SELF-CHECK FAIL: cannot read %s: %s" % (path, e))
        return 1
    ok = True
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        print("SELF-CHECK FAIL: not a PNG")
        ok = False
    w, h = struct.unpack(">II", data[16:24])
    print("PNG %dx%d, %d bytes (limit 1048576, max 1024x1024)" % (w, h, len(data)))
    if len(data) > 1048576:
        print("SELF-CHECK FAIL: over 1 MiB")
        ok = False
    if w > 1024 or h > 1024:
        print("SELF-CHECK FAIL: over 1024x1024")
        ok = False
    if w != W or h != H:
        print("SELF-CHECK FAIL: expected %dx%d" % (W, H))
        ok = False
    print("SELF-CHECK OK" if ok else "SELF-CHECK FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
