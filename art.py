"""Sheep Buddy art: the hand-made farm wallpaper and sheep from assets/, plus a tiny pixel-art renderer
for the rest (dogs, sign). Troughs and hay racks are PNGs too.

Sheep, props and wallpaper are built from assets/source/ by tools/prep_assets.py. The code-drawn props follow the
same golden-hour look: lit from the right, flat tone bands blended by a checkerboard halftone, and a darker
edge of each shape's own colour instead of a black outline. 1 art pixel = SCALE screen pixels.
"""
import json
import math
import os
import tkinter as tk

SCALE = 2
_L = (0.6, -0.55, 0.58)
LIGHT = tuple(c / math.sqrt(sum(v * v for v in _L)) for c in _L)
EDGE = "#140d0a"  # what outlines are darkened toward

# Colour ramps, dark -> light.
WOOD = ("#2e1a0c", "#4f321a", "#704a24", "#8f6432", "#b8854a")
SPRITE_SHADOW = "#3e4014"

WATER = "#534f4c"  # the driver looks for this tone in a filled trough (printed by prep_assets.py props)

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
WALLPAPER = os.path.join(ASSETS, "farm.png")
with open(os.path.join(ASSETS, "layout.json"), encoding="utf-8") as _f:
    _layout = json.load(_f)
PASTURE_TOP = _layout["pasture_top"]  # sheep keep their feet below this line (fraction of screen height)
SPOTS = {k: _layout[k] for k in ("trough", "rack", "sign")}  # feet / base points, fractions of the screen


# ---------- renderer ----------

def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def pick(ramp, t, x, y, band=0.3):
    """Ramp colour for brightness t: flat bands, blended by a checkerboard halftone `band` wide."""
    v = clamp(t) * (len(ramp) - 1)
    i = int(v)
    f = v - i
    if i < len(ramp) - 1 and (f > 0.5 + band / 2 or (f > 0.5 - band / 2 and (x + y) & 1)):
        i += 1
    return ramp[i]


def lit(nx, ny):
    """Brightness 0..1 of a surface with normal (nx, ny) under the low sun on the right."""
    nz = math.sqrt(max(0.0, 1 - nx * nx - ny * ny))
    return 0.5 + 0.5 * (nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2])


_mixed = {}


def mix(a, b, t):
    key = (a, b, t)
    if key not in _mixed:
        ca, cb = (int(a[i:i + 2], 16) for i in (1, 3, 5)), (int(b[i:i + 2], 16) for i in (1, 3, 5))
        _mixed[key] = "#%02x%02x%02x" % tuple(round(p + (q - p) * t) for p, q in zip(ca, cb))
    return _mixed[key]


class Pix:
    """A pixel buffer. c = colours (None = transparent); ink = whether a pixel gets an outline."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.c = [[None] * w for _ in range(h)]
        self.ink = [[False] * w for _ in range(h)]

    def put(self, x, y, color, ink=True):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.c[y][x] = color
            self.ink[y][x] = ink

    def filled(self, x, y):
        return 0 <= x < self.w and 0 <= y < self.h and self.c[y][x] is not None

    def rect(self, x0, y0, x1, y1, color, ink=True):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.put(x, y, color, ink)

    def line(self, x0, y0, x1, y1, color, ink=True):
        n = max(abs(x1 - x0), abs(y1 - y0), 1)
        for k in range(n + 1):
            self.put(round(x0 + (x1 - x0) * k / n), round(y0 + (y1 - y0) * k / n), color, ink)

    def ellipse(self, cx, cy, rx, ry, ramp, bias=0.0, wobble=0.0, seed=0.0, jitter=0.0, rnd=None, light=None, band=0.3):
        """Lit, banded ellipse. wobble = bumpy edge; light(x, y, t) -> t adjusts the lighting."""
        grow = 1 + wobble
        for y in range(math.floor(cy - ry * grow) - 1, math.ceil(cy + ry * grow) + 1):
            for x in range(math.floor(cx - rx * grow) - 1, math.ceil(cx + rx * grow) + 1):
                nx, ny = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry
                k = 1.0
                if wobble:
                    a = math.atan2(ny, nx)
                    k = 1 + wobble * (0.6 * math.sin(a * 5 + seed) + 0.4 * math.sin(a * 9 + seed * 2))
                if nx * nx + ny * ny > k * k:
                    continue
                t = lit(nx / k, ny / k) + bias
                if jitter:
                    t += rnd.uniform(-jitter, jitter)
                if light:
                    t = light(x, y, t)
                self.put(x, y, pick(ramp, t, x, y, band))

    def paste(self, src, ox, oy):
        for y, row in enumerate(src.c):
            for x, col in enumerate(row):
                if col is not None:
                    self.put(ox + x, oy + y, col, src.ink[y][x])

    def outline(self, strength=0.6):
        """Selective outline: empty pixels touching a shape take a darkened copy of its colour."""
        add = []
        for y in range(self.h):
            for x in range(self.w):
                if self.c[y][x] is None:
                    for dx, dy in ((0, 1), (-1, 0), (1, 0), (0, -1)):
                        X, Y = x + dx, y + dy
                        if 0 <= X < self.w and 0 <= Y < self.h and self.ink[Y][X]:
                            add.append((x, y, mix(self.c[Y][X], EDGE, strength)))
                            break
        for x, y, col in add:
            self.c[y][x] = col

    def shadow(self, cx, cy, rx, ry, color=SPRITE_SHADOW):
        """Flat cast shadow under a sprite, only where nothing is drawn."""
        for y in range(int(cy - ry), int(cy + ry) + 1):
            for x in range(int(cx - rx), int(cx + rx) + 1):
                if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1:
                    if 0 <= x < self.w and 0 <= y < self.h and self.c[y][x] is None:
                        self.c[y][x] = color

    def mirror(self):
        m = Pix(self.w, self.h)
        m.c = [row[::-1] for row in self.c]
        m.ink = [row[::-1] for row in self.ink]
        return m

    def image(self, scale=SCALE):
        img = tk.PhotoImage(width=self.w, height=self.h)  # unset pixels stay transparent
        for y, row in enumerate(self.c):
            x = 0
            while x < self.w:
                if row[x] is None:
                    x += 1
                    continue
                x0 = x
                while x < self.w and row[x] is not None:
                    x += 1
                img.put("{" + " ".join(row[x0:x]) + "}", to=(x0, y))
        return img.zoom(scale) if scale > 1 else img


# ---------- the flock: small, low-detail Blackface sheep, lambs and Border Collies ----------

MINI_W, MINI_H = 20, 14  # art pixels; on screen that's 40x28
POSES = {"stand": 1, "walk": 4, "graze": 2, "sick": 1}
KINDS = ("ewe", "ram", "lamb", "black", "blacklamb")  # black sheep: a rare dark fleece
DOG_POSES = {"run": 2, "sit": 1}


def draw_dog(pose, frame=0):
    """A small Border Collie facing right: black coat, white chest, blaze and tail tip."""
    p = Pix(MINI_W, MINI_H)
    g = MINI_H - 2
    black, white = ("#1a1616", "#2e2a28", "#3e3834"), ("#bdb5aa", "#e6e0d6")
    if pose == "sit":
        p.ellipse(8, g - 3, 3.2, 3.0, black)  # haunches
        p.rect(10, g - 6, 11, g, white[1])  # chest
        hx, hy = 11.5, g - 7
        p.line(5, g - 1, 3, g - 1, black[1])  # tail on the ground
        p.put(2, g - 1, white[1])
    else:
        bx, by = 9, g - 4 - (frame % 2)
        for i, lx in enumerate((6, 12)):  # galloping legs
            reach = (2 if (i + frame) % 2 else -1)
            p.line(lx, by + 1, lx + reach, g, black[0], ink=False)
            p.line(lx + 1, by + 1, lx + 1 - reach, g, black[1], ink=False)
        p.ellipse(bx, by, 4.6, 2.2, black)
        p.rect(12, by, 13, by + 2, white[1])  # chest
        p.line(5, by - 1, 2, by - 3 + 2 * (frame % 2), black[1])  # tail streaming out behind
        p.put(1, by - 3 + 2 * (frame % 2), white[1])
        hx, hy = 14.5, by - 2
    p.ellipse(hx, hy, 2.2, 1.8, black)
    p.put(round(hx) + 2, round(hy) + 1, black[0])  # nose
    p.put(round(hx), round(hy) - 1, white[1])  # white blaze
    p.put(round(hx), round(hy), white[0])
    p.put(round(hx) - 1, round(hy) - 2, black[2])  # ear
    p.outline(0.5)
    p.shadow(9, g + 1, 6, 1.1)
    return p


def draw_ready_mark():
    """Little sparkling tuft that floats over a sheep whose fleece is ready to shear."""
    p = Pix(7, 7)
    for x, y in ((3, 0), (3, 1), (0, 3), (1, 3), (5, 3), (6, 3), (3, 5), (3, 6)):
        p.put(x, y, "#f4e08a")
    p.rect(2, 2, 4, 4, "#fff6d0")
    p.outline(0.5)
    return p


SIGN_W, SIGN_H = 80, 44


def draw_sign():
    """The farm board: two posts and a plank sign. The numbers are written on it at run time."""
    p = Pix(SIGN_W, SIGN_H)
    for x0 in (8, SIGN_W - 11):  # posts
        for y in range(4, SIGN_H - 1):
            for j in range(3):
                p.put(x0 + j, y, WOOD[3 - j])
    for y in range(3, SIGN_H - 10):  # planks
        for x in range(2, SIGN_W - 2):
            t = 0.55 + (0.15 if y % 7 == 0 else 0) - (0.3 if y % 7 == 6 else 0) - (0.12 if (x * 7 + y * 3) % 13 == 0 else 0)
            p.put(x, y, pick(WOOD, t, x, y))
    p.outline(0.6)
    p.shadow(SIGN_W / 2 - 3, SIGN_H - 1, 18, 1.4)
    return p


def flock_frames():
    """{(kind, woolly, pose, frame, direction): image} for every sheep, plus dogs and the ready mark.
    Sheep come from assets/sheep/<kind>_<woolly>_<pose>_<frame>_<direction>.png (built by tools/prep_assets.py)."""
    frames = {}
    sheep_dir = os.path.join(ASSETS, "sheep")
    for kind in KINDS:
        lamb = kind.endswith("lamb")
        for woolly in ((False,) if lamb else (True, False)):
            for pose, n in POSES.items():
                for f in range(n):
                    for d in (1, -1):
                        path = os.path.join(sheep_dir, f"{kind}_{int(woolly)}_{pose}_{f}_{d}.png")
                        frames[(kind, woolly, pose, f, d)] = tk.PhotoImage(file=path)
    for pose, n in DOG_POSES.items():
        for f in range(n):
            p = draw_dog(pose, f)
            frames[("dog", pose, f, 1)] = p.image()
            frames[("dog", pose, f, -1)] = p.mirror().image()
    frames["ready"] = draw_ready_mark().image()
    frames["sign"] = draw_sign().image()
    return frames


# ---------- water trough and hay rack ----------

def _props(kind):
    """[empty, some, full] from assets/props/ (built by tools/prep_assets.py)."""
    return [tk.PhotoImage(file=os.path.join(ASSETS, "props", f"{kind}_{level}.png")) for level in range(3)]


def trough_images():
    return _props("trough")


def feeder_images():
    return _props("rack")
