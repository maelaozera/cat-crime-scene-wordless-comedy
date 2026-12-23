#!/usr/bin/env python3
"""Wordless comic: a proud cat beside the flowerpot it definitely
did not knock over. Pure-stdlib rasterizer, hand-written PNG encoder.
Renders at 2x and box-downsamples for clean cartoon edges."""
import math
import os
import struct
import zlib

S = 2                # supersampling factor
W = 1024             # final size
N = W * S            # render buffer size
buf = bytearray(N * N * 3)

INK = (58, 36, 28)        # warm dark-brown outline
CREAM = (255, 243, 214)
WALL_TOP = (253, 231, 188)
WALL_BOT = (250, 205, 150)
FLOOR = (196, 132, 82)
FLOOR_D = (172, 108, 62)
RUG = (38, 139, 140)
RUG_D = (27, 105, 110)
ORANGE = (244, 141, 52)
ORANGE_D = (214, 104, 30)
ORANGE_L = (255, 178, 92)
PINK = (244, 130, 145)
SOIL = (96, 62, 38)
SOIL_D = (72, 44, 26)
TERRA = (199, 92, 56)
TERRA_D = (164, 66, 38)
TERRA_L = (226, 128, 84)
LEAF = (66, 160, 78)
LEAF_D = (42, 122, 58)
TEAL = (24, 130, 140)
GOLD = (250, 196, 60)
WHITE = (255, 252, 246)


def _set(x, y, c):
    i = (y * N + x) * 3
    buf[i] = c[0]
    buf[i + 1] = c[1]
    buf[i + 2] = c[2]


def rect(x0, y0, x1, y1, c):
    x0, y0, x1, y1 = int(x0 * S), int(y0 * S), int(x1 * S), int(y1 * S)
    x0, x1 = max(0, x0), min(N, x1)
    row = bytes(c) * max(0, x1 - x0)
    for y in range(max(0, y0), min(N, y1)):
        i = (y * N + x0) * 3
        buf[i:i + len(row)] = row


def ellipse(cx, cy, rx, ry, c, rot=0.0, alpha=1.0):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    if rot == 0.0:
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            if yy < 0 or yy >= N:
                continue
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            xa, xb = max(0, int(cx - dx)), min(N - 1, int(cx + dx))
            if alpha >= 1.0:
                row = bytes(c) * (xb - xa + 1)
                i = (yy * N + xa) * 3
                buf[i:i + len(row)] = row
            else:
                for xx in range(xa, xb + 1):
                    i = (yy * N + xx) * 3
                    buf[i] = int(buf[i] * (1 - alpha) + c[0] * alpha)
                    buf[i + 1] = int(buf[i + 1] * (1 - alpha) + c[1] * alpha)
                    buf[i + 2] = int(buf[i + 2] * (1 - alpha) + c[2] * alpha)
        return
    cr, sr = math.cos(rot), math.sin(rot)
    ext = math.sqrt(rx * rx + ry * ry)
    for yy in range(int(cy - ext), int(cy + ext) + 1):
        if yy < 0 or yy >= N:
            continue
        for xx in range(int(cx - ext), int(cx + ext) + 1):
            if xx < 0 or xx >= N:
                continue
            px, py = xx - cx, yy - cy
            u = (px * cr + py * sr) / rx
            v = (-px * sr + py * cr) / ry
            if u * u + v * v <= 1.0:
                _set(xx, yy, c)


def poly(points, c):
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    for yy in range(max(0, int(min(ys))), min(N - 1, int(max(ys))) + 1):
        xs = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if y1 == y2:
                continue
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            xa, xb = max(0, int(xs[i])), min(N - 1, int(xs[i + 1]))
            if xb >= xa:
                row = bytes(c) * (xb - xa + 1)
                j = (yy * N + xa) * 3
                buf[j:j + len(row)] = row


def line(x1, y1, x2, y2, w, c):
    """Thick round-capped segment."""
    d = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(d / max(2.0, w * 0.4)))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, w / 2, c)


def curve(p0, p1, p2, w, c):
    """Quadratic bezier, thick."""
    prev = p0
    for i in range(1, 25):
        t = i / 24
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        line(prev[0], prev[1], x, y, w, c)
        prev = (x, y)


def arc(cx, cy, rx, ry, a0, a1, w, c):
    prev = None
    for i in range(33):
        a = a0 + (a1 - a0) * i / 32
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev[0], prev[1], p[0], p[1], w, c)
        prev = p


def blob(cx, cy, rx, ry, c, outline=7):
    ellipse(cx, cy, rx + outline, ry + outline, INK)
    ellipse(cx, cy, rx, ry, c)


def shape(points, c, outline=7):
    poly(points, c)
    for i in range(len(points)):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % len(points)]
        line(x1, y1, x2, y2, outline, INK)


def flower(cx, cy, r, petal):
    for k in range(5):
        a = k * 2 * math.pi / 5 - math.pi / 2
        ellipse(cx + r * 0.85 * math.cos(a), cy + r * 0.85 * math.sin(a),
                r * 0.62, r * 0.62, petal)
    ellipse(cx, cy, r * 0.5, r * 0.5, GOLD)
    ellipse(cx, cy, r * 0.22, r * 0.22, ORANGE_D)


def paw_print(cx, cy, r, rot=0.0):
    ellipse(cx, cy, r, r * 0.8, SOIL_D, rot=rot)
    for dx, dy in ((-1.05, -0.75), (-0.38, -1.05), (0.38, -1.05), (1.05, -0.75)):
        ca, sa = math.cos(rot), math.sin(rot)
        ellipse(cx + (dx * ca - dy * sa) * r, cy + (dx * sa + dy * ca) * r,
                r * 0.34, r * 0.42, SOIL_D, rot=rot)


def room():
    # wall gradient
    for y in range(0, 712, 4):
        t = y / 712
        c = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                  for i in range(3))
        rect(0, y, W, y + 4, c)
    # floor with plank seams
    rect(0, 712, W, W, FLOOR)
    for i, y in enumerate(range(712, W, 62)):
        rect(0, y, W, y + 5, FLOOR_D)
        for x in range((i * 173) % 340, W, 340):
            rect(x, y, x + 5, y + 62, FLOOR_D)
    rect(0, 688, W, 716, CREAM)          # baseboard
    rect(0, 688, W, 694, (222, 190, 150))
    # rug
    ellipse(512, 888, 468, 112, RUG_D)
    ellipse(512, 884, 448, 102, RUG)
    ellipse(512, 884, 392, 82, RUG_D)
    ellipse(512, 884, 372, 74, RUG)


def window_and_frame():
    # window, top right: where the plant used to live
    rect(716, 56, 968, 336, INK)
    rect(730, 70, 954, 322, (168, 220, 245))
    ellipse(884, 138, 44, 44, GOLD)                      # sun
    ellipse(884, 138, 34, 34, (255, 224, 110))
    ellipse(782, 128, 52, 24, WHITE)                     # cloud
    ellipse(820, 112, 40, 26, WHITE)
    rect(834, 70, 848, 322, INK)
    rect(730, 188, 954, 200, INK)
    rect(700, 330, 984, 352, (150, 96, 58))              # sill
    rect(700, 330, 984, 338, (178, 122, 76))
    # one small survivor pot still on the sill
    shape([(928, 330), (936, 292), (972, 292), (980, 330)], TERRA, 5)
    rect(932, 282, 976, 296, TERRA_D)
    for dx, dy, r in ((-14, -34, 17), (4, -46, 20), (20, -30, 15)):
        ellipse(954 + dx, 292 + dy, r, r * 0.62, LEAF, rot=dx * 0.03)
    # shocked bird on the sill, staring down at the crime
    ellipse(762, 300, 30, 26, (86, 150, 220))
    ellipse(742, 276, 21, 20, (86, 150, 220))
    ellipse(748, 306, 17, 14, WHITE)
    poly([(724, 276), (704, 284), (726, 290)], GOLD)
    ellipse(736, 270, 10, 11, WHITE)
    ellipse(733, 274, 4.5, 5, INK)                       # pupil looks down-left
    line(756, 324, 756, 334, 5, ORANGE_D)
    line(772, 324, 772, 334, 5, ORANGE_D)
    # crooked picture frame, top left: collateral damage
    shape([(66, 96), (252, 66), (282, 238), (96, 270)], (150, 96, 58), 6)
    poly([(86, 110), (238, 84), (264, 224), (112, 250)], (198, 232, 240))
    # little fish in the picture, also tilted
    ellipse(176, 168, 46, 24, (240, 120, 90), rot=-0.16)
    poly([(216, 150), (244, 132), (242, 176)], (240, 120, 90))
    ellipse(152, 160, 6, 6, INK)


def shadows():
    ellipse(380, 892, 258, 44, (70, 40, 20), alpha=0.28)
    ellipse(792, 884, 238, 42, (70, 40, 20), alpha=0.28)


def cat():
    # tail curling round the side, tip pointing at the evidence
    curve((540, 800), (668, 838), (636, 912), 58, INK)
    curve((540, 800), (668, 838), (636, 912), 44, ORANGE)
    curve((612, 876), (640, 892), (634, 910), 46, ORANGE_D)
    # haunches and body, sitting tall and proud
    blob(380, 768, 232, 142, ORANGE)
    blob(380, 604, 186, 232, ORANGE)
    ellipse(380, 668, 116, 172, CREAM)                   # chest / belly
    # tabby stripes on the flanks
    for y in (556, 622, 688):
        line(214, y, 252, y + 26, 15, ORANGE_D)
        line(546, y, 508, y + 26, 15, ORANGE_D)
    # hind paws splayed at the base
    blob(204, 868, 64, 38, ORANGE)
    blob(556, 868, 64, 38, ORANGE)
    for x in (184, 210, 536, 562):
        line(x, 850, x, 872, 6, INK)
    # front legs planted neatly together, chest out
    shape([(308, 640), (366, 640), (362, 856), (312, 856)], ORANGE, 7)
    shape([(394, 640), (452, 640), (448, 856), (398, 856)], ORANGE, 7)
    blob(337, 862, 40, 26, ORANGE_L)
    blob(423, 862, 40, 26, ORANGE_L)
    for x in (324, 350, 410, 436):
        line(x, 848, x, 868, 5, INK)
    # incriminating soil smudged on the right front paw
    ellipse(438, 852, 22, 15, SOIL)
    ellipse(420, 868, 15, 10, SOIL_D)
    ellipse(452, 868, 11, 8, SOIL)
    # ears, perked high
    shape([(248, 262), (268, 92), (378, 196)], ORANGE, 8)
    shape([(512, 262), (492, 92), (382, 196)], ORANGE, 8)
    poly([(272, 232), (284, 138), (348, 198)], PINK)
    poly([(488, 232), (476, 138), (412, 198)], PINK)
    # head held high
    blob(380, 336, 178, 158, ORANGE)
    # forehead stripes
    for x, tilt in ((322, -14), (380, 0), (438, 14)):
        line(x, 196, x + tilt, 246, 16, ORANGE_D)
    for y in (330, 372):                                 # cheek stripes
        line(216, y, 262, y + 10, 13, ORANGE_D)
        line(544, y, 498, y + 10, 13, ORANGE_D)
    # muzzle
    ellipse(380, 424, 98, 64, CREAM)
    # eyes: wide, innocent, gazing up and AWAY from the mess
    for cx in (298, 462):
        blob(cx, 322, 44, 50, WHITE, outline=6)
        ellipse(cx - 20, 302, 24, 28, (62, 160, 92))     # iris, up-left
        ellipse(cx - 23, 300, 11, 16, INK)               # pupil
        ellipse(cx - 29, 288, 7, 7, WHITE)               # sparkle
        # smug half-lidded eyelid across the top
        ellipse(cx, 274, 46, 22, ORANGE)
        arc(cx, 290, 44, 28, math.pi * 1.08, math.pi * 1.92, 7, INK)
    # raised brows: who, me?
    arc(298, 246, 38, 22, math.pi * 1.18, math.pi * 1.82, 9, INK)
    arc(462, 246, 38, 22, math.pi * 1.18, math.pi * 1.82, 9, INK)
    # nose and smug little mouth, chin up
    poly([(358, 398), (402, 398), (380, 424)], PINK)
    line(358, 398, 402, 398, 6, INK)
    line(380, 424, 380, 438, 6, INK)
    arc(356, 432, 26, 20, 0.15, math.pi * 0.85, 7, INK)
    arc(404, 432, 26, 20, math.pi * 0.15, math.pi * 0.85, 7, INK)
    # whiskers
    for dy, tilt in ((-16, -22), (2, 0), (20, 22)):
        line(292, 416 + dy, 176, 416 + dy + tilt, 5, (120, 84, 60))
        line(468, 416 + dy, 584, 416 + dy + tilt, 5, (120, 84, 60))
    # soil smudge on the cheek: the cat was nowhere near it, honest
    ellipse(524, 458, 17, 11, SOIL)
    ellipse(540, 472, 10, 8, SOIL_D)
    ellipse(506, 474, 9, 7, SOIL)
    # collar and bell
    arc(380, 452, 128, 74, math.pi * 0.18, math.pi * 0.82, 26, TEAL)
    blob(380, 532, 24, 24, GOLD, outline=6)
    ellipse(380, 540, 6, 6, INK)
    line(368, 524, 392, 524, 5, INK)


def crime_scene():
    # spilled soil mound spreading from the pot mouth toward the cat
    ellipse(640, 872, 215, 58, SOIL_D)
    ellipse(630, 862, 196, 50, SOIL)
    ellipse(560, 848, 110, 34, SOIL)
    for x, y, r in ((500, 876, 13), (586, 892, 16), (700, 894, 14),
                    (770, 876, 11), (640, 838, 12), (452, 862, 9)):
        ellipse(x, y, r, r * 0.62, SOIL_D)
    # the overturned pot, lying on its side, mouth facing the cat
    shape([(668, 636), (902, 678), (902, 852), (668, 856)], TERRA, 8)
    poly([(668, 636), (902, 678), (902, 716), (668, 688)], TERRA_L)
    line(806, 662, 806, 854, 10, TERRA_D)                # pot bands
    line(862, 670, 862, 852, 10, TERRA_D)
    ellipse(668, 746, 58, 118, INK)                      # rim outline
    ellipse(668, 746, 50, 110, TERRA_D)
    ellipse(664, 746, 36, 94, SOIL_D)                    # dark soil inside
    ellipse(656, 716, 24, 52, SOIL)
    # crack zig-zagging down the pot
    pts = [(742, 668), (724, 716), (752, 752), (730, 800), (748, 846)]
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], 6, INK)
    # uprooted plant sprawling out of the mouth
    curve((652, 730), (566, 690), (500, 724), 11, LEAF_D)
    curve((648, 766), (556, 786), (486, 760), 11, LEAF_D)
    curve((656, 700), (600, 632), (532, 622), 11, LEAF_D)
    leaves = [(500, 724, -0.5), (538, 688, -0.9), (486, 760, 0.4),
              (540, 792, 0.9), (532, 622, -0.3), (584, 650, -1.1),
              (604, 726, 0.2), (566, 756, 1.2)]
    for x, y, rot in leaves:
        ellipse(x, y, 42, 19, LEAF, rot=rot)
        ellipse(x, y, 30, 12, (92, 190, 104), rot=rot)
    flower(486, 716, 26, PINK)
    flower(548, 612, 24, (250, 120, 110))
    flower(520, 806, 22, (196, 140, 240))
    # scattered fallen flowers and petals on the rug
    flower(700, 922, 20, PINK)
    flower(884, 908, 18, (250, 120, 110))
    flower(428, 930, 17, (196, 140, 240))
    for x, y, rot in ((612, 930, 0.4), (792, 940, -0.6), (352, 944, 0.9),
                      (928, 856, 0.2), (560, 948, -0.3)):
        ellipse(x, y, 17, 9, PINK, rot=rot)
    # terracotta shards
    shape([(872, 892), (928, 884), (906, 922)], TERRA, 5)
    shape([(646, 918), (692, 908), (678, 940)], TERRA_L, 5)
    shape([(936, 812), (976, 838), (934, 852)], TERRA, 5)
    # the smoking gun: muddy paw prints from the pot to the cat
    paw_print(596, 916, 17, rot=0.5)
    paw_print(520, 940, 17, rot=0.9)
    paw_print(452, 922, 16, rot=1.2)
    paw_print(640, 946, 15, rot=0.2)


def evidence():
    """Foreground mess, drawn over the rug and the cat's tail tip so the
    story reads at thumbnail size: soil, sprawled plant, paw prints."""
    # dust puff: it only just fell, seconds ago
    for x, y, r in ((676, 620, 30), (724, 592, 22), (640, 578, 18)):
        ellipse(x, y, r, r * 0.7, (238, 214, 178), alpha=0.75)
    # soil spilling out of the pot mouth, across the rug to the cat
    ellipse(716, 902, 222, 46, SOIL_D)
    ellipse(706, 894, 204, 40, SOIL)
    ellipse(604, 882, 104, 30, SOIL)
    for x, y, r in ((548, 900, 14), (660, 916, 16), (812, 914, 14),
                    (884, 896, 11), (716, 872, 12)):
        ellipse(x, y, r, r * 0.6, SOIL_D)
    # lighter clods so the spill reads as soil, not a puddle
    for x, y, r in ((596, 884, 15), (742, 890, 18), (852, 884, 13),
                    (676, 906, 12), (786, 908, 11), (540, 878, 10)):
        ellipse(x, y, r, r * 0.55, (140, 98, 60))
    arc(706, 894, 150, 30, math.pi * 1.12, math.pi * 1.55, 7, (140, 98, 60))
    # plant sprawling out of the mouth toward the cat
    curve((668, 752), (600, 820), (528, 838), 11, LEAF_D)
    curve((664, 716), (592, 742), (540, 796), 11, LEAF_D)
    for x, y, rot in ((528, 838, 0.5), (566, 812, 0.9), (540, 796, -0.4),
                      (584, 764, 0.2), (618, 806, 1.1)):
        ellipse(x, y, 44, 20, LEAF, rot=rot)
        ellipse(x, y, 31, 12, (92, 190, 104), rot=rot)
    flower(512, 856, 25, PINK)
    flower(588, 736, 23, (250, 120, 110))
    flower(650, 852, 21, (196, 140, 240))
    # the smoking gun: big muddy paw prints, pot to cat
    paw_print(624, 944, 20, rot=0.4)
    paw_print(540, 962, 20, rot=0.9)
    paw_print(462, 944, 19, rot=1.25)


def downsample():
    out = bytearray(W * W * 3)
    for y in range(W):
        r0 = (2 * y) * N * 3
        r1 = (2 * y + 1) * N * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1]
                          + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2]
                          + buf[i1 + 5]) >> 2
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def main():
    room()
    window_and_frame()
    shadows()
    crime_scene()
    cat()
    evidence()
    pixels = downsample()
    try:
        os.makedirs("/output", exist_ok=True)
        write_png("/output/entry.png", pixels)
    except OSError:
        write_png(os.path.join(os.getcwd(), "entry.png"), pixels)


if __name__ == "__main__":
    main()
