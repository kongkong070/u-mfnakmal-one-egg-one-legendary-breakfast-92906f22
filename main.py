#!/usr/bin/env python3
"""One Egg, One Legendary Breakfast.

Procedurally paints a single-egg shakshuka skillet: one glossy sunny egg
poached in a generous, bubbling tomato-pepper sauce with chickpeas, spinach,
feta and crusty bread for dipping -- plain kitchen staples stretching one
egg into a feast. Pure stdlib; deterministic; writes /output/entry.png
(1024x1024, under the 1 MiB gate).
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
rng = random.Random(20261206)
canvas = bytearray(W * H * 3)
# tileable grain, reused everywhere so texture is cheap and deterministic
GRAIN = bytes(rng.randrange(256) for _ in range(256 * 256))


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


CLIP = None        # optional (cx, cy, rx, ry): keep paint inside the pan


def put(x, y, col, alpha=1.0, grain=0.00):
    if CLIP is not None:
        dx, dy = (x - CLIP[0]) / CLIP[2], (y - CLIP[1]) / CLIP[3]
        if dx * dx + dy * dy > 1.0:
            return
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        g = (GRAIN[((y & 255) << 8) | (x & 255)] - 128) * grain
        if alpha >= 1.0:
            canvas[i] = clamp(col[0] + g)
            canvas[i + 1] = clamp(col[1] + g)
            canvas[i + 2] = clamp(col[2] + g)
        else:
            a = alpha
            canvas[i] = clamp(canvas[i] * (1 - a) + (col[0] + g) * a)
            canvas[i + 1] = clamp(canvas[i + 1] * (1 - a) + (col[1] + g) * a)
            canvas[i + 2] = clamp(canvas[i + 2] * (1 - a) + (col[2] + g) * a)


def ellipse(cx, cy, rx, ry, col, alpha=1.0, grain=0.00, shade=0.0, hi=None):
    """Filled ellipse; shade darkens toward the bottom, hi is a light centre."""
    x0, x1 = max(0, int(cx - rx)), min(W - 1, int(cx + rx))
    y0, y1 = max(0, int(cy - ry)), min(H - 1, int(cy + ry))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        span = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
        f = 1.0 + shade * dy
        row = (clamp(col[0] * f), clamp(col[1] * f), clamp(col[2] * f))
        for x in range(max(x0, int(cx - span)), min(x1, int(cx + span)) + 1):
            c = row
            if hi is not None:
                dx = (x - cx) / rx
                d = dx * dx + dy * dy
                if d < 0.55:
                    t = (0.55 - d) / 0.55 * 0.55
                    c = (clamp(row[0] + (hi[0] - row[0]) * t),
                         clamp(row[1] + (hi[1] - row[1]) * t),
                         clamp(row[2] + (hi[2] - row[2]) * t))
            if alpha >= 1.0 and CLIP is None:
                i = (y * W + x) * 3
                g = (GRAIN[((y & 255) << 8) | (x & 255)] - 128) * grain
                canvas[i] = clamp(c[0] + g)
                canvas[i + 1] = clamp(c[1] + g)
                canvas[i + 2] = clamp(c[2] + g)
            else:
                put(x, y, c, alpha, grain)


def blob(cx, cy, rx, ry, col, wobble=0.16, alpha=1.0, grain=0.00, shade=0.0, phase=0.0):
    """Organic blob: ellipse whose radius ripples with angle (egg white, leaves)."""
    x0, x1 = max(0, int(cx - rx * 1.3)), min(W - 1, int(cx + rx * 1.3))
    y0, y1 = max(0, int(cy - ry * 1.3)), min(H - 1, int(cy + ry * 1.3))
    edges = [1.0 + wobble * (0.6 * math.sin(3 * a + phase)
                             + 0.4 * math.sin(5 * a + phase * 2.1)
                             + 0.25 * math.sin(8 * a + 1.7))
             for a in (2 * math.pi * k / 720 for k in range(720))]
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            dx, dy = (x - cx) / rx, (y - cy) / ry
            d = math.hypot(dx, dy)
            if d > 1.25:
                continue
            edge = edges[int((math.atan2(dy, dx) % (2 * math.pi)) * 114.59) % 720]
            if d <= edge:
                f = 1.0 + shade * dy
                # soft rim: fade the last few percent into what is beneath
                al = alpha if d < edge - 0.045 else alpha * max(0.0, (edge - d) / 0.045)
                put(x, y, (col[0] * f, col[1] * f, col[2] * f), al, grain)


def thick_line(x1, y1, x2, y2, width, col, alpha=1.0, grain=0.00):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1)))
    r = width / 2.0
    for s in range(steps + 1):
        t = s / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, r, col, alpha, grain)


def poly(points, col, alpha=1.0, grain=0.00):
    ys = [p[1] for p in points]
    for y in range(max(0, int(min(ys))), min(H - 1, int(max(ys))) + 1):
        nodes = []
        for i in range(len(points)):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % len(points)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) / (y2 - y1) * (x2 - x1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            for x in range(max(0, int(nodes[i])), min(W - 1, int(nodes[i + 1])) + 1):
                put(x, y, col, alpha, grain)


def speckles(cx, cy, rx, ry, n, cols, rmin, rmax, alpha=1.0, avoid_r=0.0):
    for _ in range(n):
        a = rng.uniform(0, 2 * math.pi)
        d = math.sqrt(rng.uniform(0, 1))
        if d < avoid_r:
            continue
        x, y = cx + math.cos(a) * rx * d, cy + math.sin(a) * ry * d
        r = rng.uniform(rmin, rmax)
        ellipse(x, y, r, r * rng.uniform(0.55, 1.0), rng.choice(cols), alpha, 0.05)


# ---------------------------------------------------------------- table ----
def table():
    xlight = [1.14 - 0.34 * (x / W) for x in range(W)]
    for y in range(H):
        plank = (y // 171) % 2
        base = (92, 60, 38) if plank else (104, 69, 43)
        ydim = -0.18 * (y / H)
        grow = (y & 255) << 8
        i = y * W * 3
        for x in range(W):
            light = xlight[x] + ydim
            wave = 6 * math.sin(x * 0.011 + (y // 171) * 2.4 + math.sin(y * 0.05))
            g = (GRAIN[grow | (x & 255)] - 128) * 0.06
            canvas[i] = clamp(base[0] * light + wave + g)
            canvas[i + 1] = clamp(base[1] * light + wave * 0.7 + g)
            canvas[i + 2] = clamp(base[2] * light + wave * 0.4 + g)
            i += 3
    for y in range(170, H, 171):                      # plank seams
        thick_line(0, y, W, y, 4, (48, 30, 18), 0.75)
        thick_line(0, y + 4, W, y + 4, 2, (140, 98, 62), 0.35)
    # rumpled linen napkin, bottom right
    poly([(690, 1024), (1024, 800), (1024, 1024)], (214, 196, 168), 1.0, 0.05)
    poly([(760, 1024), (1024, 858), (1024, 1024)], (196, 176, 146), 0.8, 0.05)
    thick_line(700, 1012, 1012, 812, 5, (168, 74, 52), 0.8)   # woven stripe


# ---------------------------------------------------------------- skillet --
CX, CY = 492, 498          # skillet centre, nudged left for the handle


def skillet():
    # soft cast shadow, then handle, then pan
    for i in range(5, 0, -1):
        ellipse(CX + 26, CY + 40, 372 + i * 7, 356 + i * 7, (20, 12, 8), 0.13)
    poly([(CX + 300, CY - 42), (CX + 512, CY - 88), (CX + 532, CY - 30),
          (CX + 318, CY + 34)], (34, 32, 34), 1.0, 0.05)
    ellipse(CX + 492, CY - 58, 26, 17, (70, 44, 28), 1.0, 0.05)   # hanging hole
    ellipse(CX, CY, 372, 356, (38, 36, 38), 1.0, 0.06, shade=-0.25)
    ellipse(CX, CY, 344, 328, (24, 22, 24), 1.0, 0.05, shade=0.18)
    # rim light, top-left arc
    for deg in range(150, 315):
        a = math.radians(deg)
        ellipse(CX + 358 * math.cos(a), CY + 342 * math.sin(a), 7, 5,
                (150, 148, 152), 0.5)


def sauce():
    global CLIP
    CLIP = (CX, CY, 322, 306)
    ellipse(CX, CY, 326, 310, (168, 52, 26), 1.0, 0.08, shade=-0.16,
            hi=(196, 74, 32))
    # simmered tomato depth: overlapping pools of reds and orange oil
    speckles(CX, CY, 315, 300, 260, [(150, 40, 20), (186, 64, 28),
             (205, 92, 36), (132, 34, 18)], 14, 46, 0.55)
    speckles(CX, CY, 315, 300, 130, [(222, 122, 44), (232, 150, 58)],
             5, 15, 0.5)                                   # oil sheen pools
    # tomato chunks with a lit top face
    for _ in range(46):
        a, d = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(0.18, 1))
        x, y = CX + math.cos(a) * 300 * d, CY + math.sin(a) * 285 * d
        r = rng.uniform(13, 30)
        blob(x, y + 3, r, r * 0.72, (128, 38, 22), 0.22, 0.75, 0.06, rng.uniform(0, 6))
        blob(x, y, r * 0.92, r * 0.64, (204, 66, 34), 0.22, 1.0, 0.06, rng.uniform(0, 6))
        ellipse(x - r * 0.3, y - r * 0.25, r * 0.34, r * 0.18, (240, 128, 72), 0.65)
    # sweet pepper strips, green and gold, curving through the sauce
    for _ in range(30):
        a, d = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(0.22, 1))
        x, y = CX + math.cos(a) * 295 * d, CY + math.sin(a) * 280 * d
        col = rng.choice([(62, 118, 48), (78, 140, 56), (226, 158, 44), (198, 52, 30)])
        ang, ln = rng.uniform(0, 6.28), rng.uniform(34, 66)
        mx, my = x + math.cos(ang) * ln / 2, y + math.sin(ang) * ln / 2 - 10
        thick_line(x, y, mx, my, 11, col, 0.95, 0.04)
        thick_line(mx, my, x + math.cos(ang) * ln, y + math.sin(ang) * ln, 11, col, 0.95, 0.04)
        thick_line(x, y - 3, mx, my - 3, 3, (255, 240, 200), 0.28)
    # chickpeas: kitchen staple that makes one egg a meal
    for _ in range(38):
        a, d = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(0.25, 1))
        x, y = CX + math.cos(a) * 298 * d, CY + math.sin(a) * 282 * d
        r = rng.uniform(13, 19)
        ellipse(x, y + 3, r, r * 0.86, (120, 82, 40), 0.85)
        ellipse(x, y, r, r * 0.86, (226, 188, 128), 1.0, 0.05, shade=-0.2,
                hi=(246, 220, 168))
        ellipse(x - r * 0.32, y - r * 0.36, r * 0.3, r * 0.18, (255, 244, 214), 0.8)
    # wilted spinach leaves
    for _ in range(20):
        a, d = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(0.35, 1))
        x, y = CX + math.cos(a) * 292 * d, CY + math.sin(a) * 276 * d
        blob(x, y, rng.uniform(18, 30), rng.uniform(9, 15),
             rng.choice([(38, 92, 44), (48, 112, 52), (30, 76, 38)]),
             0.3, 0.92, 0.06, -0.15, rng.uniform(0, 6))
    # onion slivers, translucent and sweet
    for _ in range(24):
        a, d = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(0.25, 1))
        x, y = CX + math.cos(a) * 296 * d, CY + math.sin(a) * 280 * d
        ang, ln = rng.uniform(0, 6.28), rng.uniform(26, 48)
        thick_line(x, y, x + math.cos(ang) * ln, y + math.sin(ang) * ln,
                   6, (238, 214, 188), 0.55)
    # lazy bubbles at the simmering edge
    for _ in range(90):
        a = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(0.78, 0.99)
        x, y = CX + math.cos(a) * 318 * d, CY + math.sin(a) * 302 * d
        r = rng.uniform(3, 9)
        ellipse(x, y, r, r * 0.8, (238, 140, 78), 0.55)
        ellipse(x - r * 0.3, y - r * 0.3, r * 0.35, r * 0.25, (255, 214, 160), 0.7)


def egg():
    ex, ey = CX, CY - 14
    # sauce-stained halo where the white meets the pan sauce
    blob(ex, ey + 8, 212, 168, (146, 44, 22), 0.14, 0.85, 0.10, 0.0, 0.6)
    # the one egg's white, spread wide and just set
    blob(ex, ey, 198, 156, (250, 244, 228), 0.15, 1.0, 0.025, -0.10, 0.6)
    blob(ex - 18, ey - 16, 158, 118, (255, 252, 242), 0.13, 0.9, 0.02, 0.0, 2.0)
    # golden lacy crisping at the white's edge
    for _ in range(150):
        a = rng.uniform(0, 2 * math.pi)
        edge = 1.0 + 0.15 * (0.6 * math.sin(3 * a + 0.6) + 0.4 * math.sin(5 * a + 1.26)
                             + 0.25 * math.sin(8 * a + 1.7))
        d = rng.uniform(0.9, 1.0) * edge
        x, y = ex + math.cos(a) * 198 * d, ey + math.sin(a) * 156 * d
        ellipse(x, y, rng.uniform(3, 9), rng.uniform(2, 5),
                rng.choice([(216, 150, 74), (196, 118, 48), (232, 182, 104)]), 0.8)
    # yolk: domed, glossy, ready to spill
    ellipse(ex + 6, ey + 10, 86, 76, (196, 96, 10), 0.55)
    ellipse(ex, ey, 84, 74, (244, 148, 18), 1.0, 0.025, shade=-0.22,
            hi=(255, 196, 64))
    ellipse(ex - 30, ey - 34, 30, 17, (255, 236, 180), 0.85)   # window highlight
    ellipse(ex - 38, ey - 40, 12, 7, (255, 252, 238), 0.95)
    ellipse(ex + 34, ey + 38, 26, 12, (214, 104, 8), 0.5)      # warm bounce
    # chili oil droplets and cracked pepper over white and sauce
    speckles(ex, ey, 300, 268, 60, [(198, 44, 18), (222, 76, 24)], 3, 8, 0.85)
    speckles(ex, ey, 210, 170, 130, [(52, 40, 34), (70, 54, 42)], 1.2, 2.6, 0.9)
    # torn coriander and spring onion, scattered last
    for _ in range(56):
        a, d = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(0, 1))
        x, y = CX + math.cos(a) * 305 * d, CY + math.sin(a) * 288 * d
        blob(x, y, rng.uniform(6, 11), rng.uniform(3.5, 6.5),
             rng.choice([(52, 138, 62), (72, 162, 74), (40, 116, 54)]),
             0.35, 0.95, 0.04, 0.0, rng.uniform(0, 6))
    for _ in range(36):
        a, d = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(0, 1))
        x, y = CX + math.cos(a) * 300 * d, CY + math.sin(a) * 284 * d
        if math.hypot(x - ex, y - ey) < 108:      # keep the yolk clean and glossy
            continue
        ellipse(x, y, rng.uniform(5, 8), rng.uniform(3.5, 5.5), (150, 204, 110), 0.95)
        ellipse(x, y, rng.uniform(2, 3.4), rng.uniform(1.4, 2.4), (226, 246, 200), 0.95)
    # crumbled feta, salty snow over the red
    for _ in range(40):
        a, d = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(0.55, 1))
        x, y = CX + math.cos(a) * 300 * d, CY + math.sin(a) * 284 * d
        r = rng.uniform(4, 10)
        poly([(x - r, y), (x - r * 0.2, y - r * 0.8), (x + r, y - r * 0.3),
              (x + r * 0.5, y + r * 0.7), (x - r * 0.4, y + r * 0.6)],
             rng.choice([(252, 248, 236), (244, 236, 216)]), 0.97, 0.08)


def bread():
    global CLIP
    CLIP = None
    """Two crusty slices leaning at the skillet's edge, for the yolk."""
    for (bx, by, ang) in [(196, 836, -0.5), (318, 892, -0.28)]:
        ca, sa = math.cos(ang), math.sin(ang)

        def rot(px, py):
            return (bx + px * ca - py * sa, by + px * sa + py * ca)

        for i in range(4, 0, -1):                        # shadow
            ellipse(bx + 14, by + 22, 128 + i * 5, 92 + i * 5, (24, 14, 8), 0.12)
        outline = []
        for k in range(28):                      # domed top, flatter base
            a = 2 * math.pi * k / 28
            px = 124 * math.cos(a)
            py = 96 * math.sin(a) - 8
            if py > 58:
                py = 58 + (py - 58) * 0.45
            outline.append((px, py))
        crust = [rot(px, py) for px, py in outline]
        poly(crust, (146, 84, 36), 1.0, 0.06)
        crumb = [rot(px * 0.88, py * 0.86 - 4) for px, py in outline]
        poly(crumb, (240, 210, 160), 1.0, 0.06)
        speckles(bx, by, 96, 66, 60, [(214, 164, 102), (196, 138, 76),
                 (250, 228, 188)], 3, 10, 0.6)           # toast blush + crumb holes
        ellipse(bx - 26, by - 30, 44, 22, (252, 224, 140), 0.55)  # melting butter


def steam_and_light():
    for (sx, sway) in [(430, 26), (512, -20), (592, 30)]:
        for i in range(46):
            t = i / 45
            x = sx + math.sin(t * 5.2 + sx) * sway * t
            y = 392 - t * 240
            r = 12 + t * 34
            ellipse(x, y, r, r * 0.62, (255, 250, 240), 0.05 * (1 - t * 0.55))
    # morning window light, falling from the top left, plus a soft vignette
    i = 0
    for y in range(H):
        for x in range(W):
            f = 1.10 - 0.30 * (x * 0.72 + y * 0.69) / (W * 1.41)
            edge = math.hypot(x - 512, y - 512) / 724
            if edge > 0.55:
                f *= 1.0 - 0.75 * (edge - 0.55) ** 2
            canvas[i] = clamp(canvas[i] * f)
            canvas[i + 1] = clamp(canvas[i + 1] * f)
            canvas[i + 2] = clamp(canvas[i + 2] * f)
            i += 3


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        row = canvas[y * W * 3:(y + 1) * W * 3]
        raw.extend(v & 0xF8 for v in row)      # gentle posterise: smaller file
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def validate(size):
    """Gate guard: whole PNG, at most 1024x1024 and 1 MiB, or fail loudly."""
    assert (W, H) == (1024, 1024), (W, H)
    assert 0 < size <= 1_048_576, f"entry.png is {size} bytes, over the 1 MiB gate"
    return size


def main():
    table()
    skillet()
    sauce()
    egg()
    bread()
    steam_and_light()
    out = "/output" if os.path.isdir("/output") else "output"
    os.makedirs(out, exist_ok=True)
    for name in os.listdir(out):               # clear children, never the dir
        os.remove(os.path.join(out, name))
    size = validate(write_png(os.path.join(out, "entry.png")))
    print(f"entry.png {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
