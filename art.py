"""Sheep Buddy art: a tiny inked-pixel-art renderer, the Scottish Blackface sheep, props and the farm wallpaper.

Style: storybook ink. Dark brown ink outlines, flat cel shading in muted earthy colors, hatching in
the shadows, a pen-stroke sky and a faint paper grain. Lit from the top-left. Everything is drawn in
code; 1 art pixel = SCALE screen pixels.
"""
import math
import random
import tkinter as tk

SCALE = 2
_L = (-0.5, -0.65, 0.57)
LIGHT = tuple(c / math.sqrt(sum(v * v for v in _L)) for c in _L)
BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
INK = "#2b2219"

# Muted, earthy color ramps, dark -> light.
FLEECE = ("#857a68", "#b9ad95", "#ddd2bb", "#f3ead6")
FLEECE_SHORN = ("#7e735f", "#a69a80", "#c9bd9f", "#ddd3b8")
FACE = ("#1b1719", "#2b2628", "#433d3c", "#5f5855")
HORN = ("#6b5840", "#987f5e", "#c2aa82", "#e0d0ae")
WOOD = ("#4a3424", "#6b4c33", "#8c6a48", "#a8875f")
STRAW = ("#8a6a2a", "#b38f45", "#d4b465", "#ead28e")
WATER_R = ("#3a5a68", "#527584", "#7698a4", "#aec6cb")
STONE = ("#5d564f", "#7c736a", "#9b9186", "#bbb1a3")
ROCK = ("#6e4a42", "#946659", "#b48676", "#cfa694")
GRASS = ("#4b5a24", "#5f6e2e", "#728239", "#879746", "#9fab58")
FAR = ("#6c7a55", "#7f8d62", "#93a072", "#a9b486")
PATH_R = ("#7d6040", "#a08058", "#c0a070", "#d8bf8e")
ROOF = ("#6a2b23", "#8a382e", "#a84a3a", "#c26651")
RUST = ("#5a3424", "#7a4a30", "#9a6640", "#b8855a")
PLASTER = ("#9a8d78", "#bcae96", "#d8cbb2", "#ebe1cb")
LEAF = ("#3b4720", "#52612a", "#6a7b33", "#879845")
CYPRESS = ("#29361d", "#3a4b26", "#506430", "#6a7f3d")
BARK = ("#3a2a1f", "#56402f", "#73583f", "#8c7052")
SKY = ("#7a8bae", "#909fbd", "#aab3c9", "#c9c6cf", "#dccbc4")  # periwinkle overhead, warm haze at the horizon
CLOUD = ("#9e93ad", "#c4b6c4", "#e3cfcb", "#f6e6dc")  # lavender shade -> pink -> cream
CLOUD_INK = "#7d7088"
GLASS = ("#33434b", "#4d616a", "#7a9098", "#b8c9ca")
IRON = ("#2f3033", "#4a4b4f", "#6c6d70", "#929396")
HEATHER = ("#5a3352", "#7a4a6e", "#9c6890", "#bc8bb0")
FOXGLOVE = ("#7a2f4a", "#a5486a", "#c9708e", "#e3a3b8")
CLOTHES = ("#a84a3a", "#6f8aa0", "#e6dccb", "#c9a24a")
SPRITE_SHADOW = "#56632a"

WATER = WATER_R[2]  # the driver looks for this tone in a filled trough
SHORN_TONE = FLEECE_SHORN[2]  # ...and for this one on a freshly shorn sheep

PASTURE_TOP = 0.60  # sheep keep their feet below this line (fraction of screen height): the meadow
LAYOUT = {"trough": (0.30, 0.76), "feeder": (0.70, 0.73)}  # sprite centers, fractions of the screen


# ---------- renderer ----------

def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def pick(ramp, t, x, y, crisp=6.0):
    """Ramp color for brightness t: hard cel bands with a thin dithered seam between them."""
    v = clamp(t) * (len(ramp) - 1)
    i = int(v)
    if i < len(ramp) - 1 and clamp((v - i - 0.5) * crisp + 0.5) * 16 > BAYER[y & 3][x & 3] + 0.5:
        i += 1
    return ramp[i]


def lit(nx, ny):
    """Brightness 0..1 of a surface with normal (nx, ny) under the top-left light."""
    nz = math.sqrt(max(0.0, 1 - nx * nx - ny * ny))
    return 0.5 + 0.5 * (nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2])


_mixed = {}


def mix(a, b, t):
    key = (a, b, t)
    if key not in _mixed:
        ca, cb = (int(a[i:i + 2], 16) for i in (1, 3, 5)), (int(b[i:i + 2], 16) for i in (1, 3, 5))
        _mixed[key] = "#%02x%02x%02x" % tuple(round(p + (q - p) * t) for p, q in zip(ca, cb))
    return _mixed[key]


def shade(ramp, t, x, y, hatch=True):
    """Cel-shaded color; the deepest shadow gets diagonal ink hatching."""
    if hatch and t < 0.28 and (x + y) % 3 == 0:
        return mix(ramp[0], INK, 0.5)
    return pick(ramp, t, x, y)


class Pix:
    """A pixel buffer. c = colors (None = transparent); ink = whether a pixel gets an ink outline."""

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

    def ellipse(self, cx, cy, rx, ry, ramp, bias=0.0, wobble=0.0, seed=0.0, jitter=0.0, rnd=None, light=None, hatch=True):
        """Lit, cel-shaded ellipse. wobble = bumpy edge; light(x, y, t) -> t adjusts the lighting."""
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
                self.put(x, y, shade(ramp, t, x, y, hatch))

    def paste(self, src, ox, oy):
        for y, row in enumerate(src.c):
            for x, col in enumerate(row):
                if col is not None:
                    self.put(ox + x, oy + y, col, src.ink[y][x])

    def outline(self, color=INK):
        """Ink line around every shape: empty pixels touching an inked pixel turn ink."""
        add = []
        for y in range(self.h):
            for x in range(self.w):
                if self.c[y][x] is None:
                    for dx, dy in ((0, 1), (1, 0), (-1, 0), (0, -1)):
                        X, Y = x + dx, y + dy
                        if 0 <= X < self.w and 0 <= Y < self.h and self.ink[Y][X]:
                            add.append((x, y))
                            break
        for x, y in add:
            self.c[y][x] = color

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


# ---------- Scottish Blackface sheep ----------

SHEEP_W, SHEEP_H = 48, 36
SHEEP_CLICK = (22, 18)  # a point on the fleece whichever way it faces
GROUND = 33  # hoof row
STAGES = (  # wool stage: body half-width, half-height, fringe length, body center y
    (11.5, 6.0, 1, 18.5),  # shorn
    (13.0, 7.2, 2, 17.5),  # growing
    (14.5, 8.4, 3, 16.5),  # full
)
POSES = {"walk": 4, "idle": 1, "blink": 1, "graze": 2, "held": 1, "sick": 1}


def _leg(p, x0, y0, foot_dx, y1, far, hind, idx):
    n = max(1.0, y1 - y0)
    for k in range(int(y0), int(y1) + 1):
        f = (k - y0) / n
        x = round(x0 + foot_dx * f - (1.3 * math.sin(f * math.pi) if hind else 0))  # hind legs kink at the hock
        for j in (0, 1):
            if k >= y1 - 1:
                col = INK  # hoof
            elif far:
                col = FACE[1 - j]
            else:
                col = FACE[3 - j * 2]
                if (idx * 7 + k * 5 + j) % 9 == 0:
                    col = "#8a8380"  # the breed's speckled legs
            p.put(x + j, k, col, ink=False)  # dark already: no outline keeps them slim


def _head(p, hx, hy, closed, chew=0):
    p.ellipse(hx - 3.4, hy + 0.8, 2.6, 1.1, FACE, bias=-0.05)  # ear sticking out sideways
    p.ellipse(hx, hy, 3.8, 3.3, FACE)
    p.ellipse(hx + 3.4, hy + 2.3 + chew, 3.1, 2.2, FACE, bias=0.08)  # long Roman-nosed muzzle
    ix, iy = int(hx), int(hy + chew)
    p.put(ix + 2, int(hy) - 2, FACE[3])  # nose bridge catches the light
    p.put(ix + 3, int(hy) - 1, FACE[3])
    for dx, dy in ((5, 3), (4, 4), (6, 2)):  # grey mottling on the muzzle
        p.put(ix + dx, iy + dy, "#9a928c")
    p.put(ix + 6, iy + 3, INK)  # nostril
    hcx, hcy = hx - 1.8, hy + 1.3  # the curled horn: over the crown and down round the cheek
    for y in range(int(hcy - 5), int(hcy + 6)):
        for x in range(int(hcx - 5), int(hcx + 6)):
            dx, dy = x + 0.5 - hcx, y + 0.5 - hcy
            r, a = math.hypot(dx, dy), math.atan2(dy, dx)
            turn = ((a + math.pi * 0.5) % (2 * math.pi)) / (2 * math.pi)
            outer = 3.7 - 1.5 * turn
            if outer - 1.7 <= r <= outer:
                if int(turn * 12) % 2:
                    p.put(x, y, mix(HORN[0], INK, 0.4))  # ink ridge lines
                else:
                    p.put(x, y, pick(HORN, lit(dx / 4.6, dy / 4.6), x, y))
    ex, ey = int(hx + 1.5), int(hy - 0.6)
    if closed:
        p.put(ex, ey, FACE[3])
        p.put(ex + 1, ey, FACE[3])
    else:
        p.put(ex, ey, "#d39a3a")  # amber eye, dark slot pupil
        p.put(ex + 1, ey, INK)


def draw_sheep(pose, frame=0, stage=2):
    """One sheep frame facing right: a boxy barrel body, raised rump, deep chest and ragged wool."""
    rx, ry, fringe, cy = STAGES[stage]
    fleece = FLEECE_SHORN if stage == 0 else FLEECE
    p = Pix(SHEEP_W, SHEEP_H)
    cx = 19.0
    if pose == "walk":
        cy -= frame % 2  # bob
    elif pose == "sick":
        cy = GROUND - ry + 1  # lying down
    elif pose == "held":
        cy -= 2

    if pose != "sick":
        legs = ((cx - 9, True, True, math.pi), (cx + 7, True, False, 0.0),
                (cx - 6.5, False, True, 0.0), (cx + 9.5, False, False, math.pi))
        for i, (lx, far, hind, off) in enumerate(legs):
            ph = frame * math.pi / 2 + off
            swing = 2.2 * math.sin(ph) if pose == "walk" else 0.0
            lift = 1 if pose == "walk" and math.cos(ph) > 0.5 else 0
            if pose == "held":
                swing = -1.5 if hind else 1.5
            _leg(p, lx, cy + ry - 3, swing, GROUND - lift - (1 if pose == "held" else 0), far, hind, i)

    rnd = random.Random(40 + stage)  # same wool every frame, so it doesn't flicker
    seeds = [rnd.uniform(0, 6.3) for _ in range(2)]
    parts = ((cx, cy, rx, ry, 3.2),  # barrel
             (cx - rx * 0.55, cy - ry * 0.2, rx * 0.5, ry * 0.95, 2.4),  # rump
             (cx + rx * 0.55, cy + ry * 0.15, rx * 0.5, ry * 0.95, 2.4))  # chest
    body = set()
    for y in range(SHEEP_H):
        for x in range(SHEEP_W):
            for px_, py_, ax, ay, e in parts:
                nx, ny = (x + 0.5 - px_) / ax, (y + 0.5 - py_) / ay
                a = math.atan2(ny, nx)
                if abs(nx) ** e + abs(ny) ** e <= 1 + 0.08 * math.sin(a * 11 + seeds[0]) + 0.05 * math.sin(a * 17 + seeds[1]):
                    body.add((x, y))
                    nx, ny = clamp((x + 0.5 - cx) / (rx * 1.1), -1, 1), clamp((y + 0.5 - cy) / (ry * 1.1), -1, 1)
                    p.put(x, y, shade(fleece, lit(nx * 0.85, ny * 0.85) + 0.05 - 0.15 * (ny > 0.55), x, y))
                    break
    for x in range(int(cx - rx * 0.95), int(cx + rx * 0.95)):  # jagged wool fringe hanging off the belly
        ys = [y for (bx, y) in body if bx == x]
        if ys:
            yb = max(ys)
            for k in range(1, int(fringe * (0.3 + 0.7 * abs(math.sin(x * 2.3 + stage * 1.7)))) + 1):
                p.put(x, yb + k, fleece[0] if k > 1 else fleece[1])
    for _ in range(int(rx * ry / 7)):  # little curl strokes in the fleece
        x, y = int(cx + rnd.uniform(-rx * 0.85, rx * 0.7)), int(cy + rnd.uniform(-ry * 0.75, ry * 0.4))
        if (x, y) in body and (x + 3, y) in body:
            for dx, dy in ((0, 0), (1, -1), (2, -1), (3, 0)):
                p.put(x + dx, y + dy, fleece[1])

    if pose == "graze":
        hx, hy = cx + rx + 2.5, GROUND - 5.0
    elif pose == "sick":
        hx, hy = cx + rx + 2.0, GROUND - 4.5
    else:
        hx, hy = cx + rx + 3.0, cy - ry * 0.6 - 1.5

    def neck_light(x, y, t):
        return t + 0.05

    p.ellipse((cx + rx * 0.75 + hx) / 2 - 1, (cy - ry * 0.2 + hy) / 2, 4.2, 4.8, fleece, wobble=0.15, seed=7, light=neck_light)
    _head(p, hx, hy, closed=pose in ("blink", "sick"), chew=frame % 2 if pose == "graze" else 0)
    p.outline()
    if pose != "held":
        p.shadow(cx + 2, GROUND + 1.6, rx + 5, 2.0)
    return p


def sheep_frames():
    """{(pose, frame, direction, wool stage): image} for every sheep frame."""
    frames = {}
    for pose, n in POSES.items():
        for f in range(n):
            for stage in range(3):
                p = draw_sheep(pose, f, stage)
                frames[(pose, f, 1, stage)] = p.image()
                frames[(pose, f, -1, stage)] = p.mirror().image()
    return frames


# ---------- trough and hay feeder ----------

TROUGH_W, TROUGH_H = 44, 26
TROUGH_CLICK = (22, 16)  # on the front planks
FEEDER_W, FEEDER_H = 40, 36
FEEDER_CLICK = (20, 28)


def draw_trough(level):
    """Plank trough with iron bands. level 0 = empty, 1 = half, 2 = full."""
    p = Pix(TROUGH_W, TROUGH_H)
    for fx in (4, 36):  # feet
        p.rect(fx, 21, fx + 3, 23, WOOD[1])
    for y in range(11, 22):  # two front planks
        for x in range(2, 42):
            t = 0.5 - (0.12 if y >= 16 else 0) + (0.15 if y in (11, 16) else 0) - (0.3 if y in (15, 21) else 0)
            if (x * 13 + y * 7) % 11 == 0:
                t -= 0.25  # grain
            p.put(x, y, shade(WOOD, t, x, y))
    for y in range(5, 11):  # rim
        for x in range(1, 43):
            if not (4 <= x <= 39 and 6 <= y <= 10):
                p.put(x, y, pick(WOOD, 0.85 - 0.05 * (y - 5), x, y))
    for y in range(6, 11):  # inside
        for x in range(4, 40):
            p.put(x, y, shade(WOOD, 0.1 + 0.05 * (y - 6), x, y))
    top = {2: 6, 1: 8}.get(level)
    if top:
        for y in range(top, 11):
            for x in range(4, 40):
                p.put(x, y, pick(WATER_R, 0.35 + 0.15 * (y - top), x, y))
        for x in range(15, 21):
            p.put(x, top + 2, WATER_R[3])  # ripple
        for x, y in ((9, top + 1), (10, top + 1), (28, top + 2), (31, top + 1)):
            p.put(x, y, "#eef2ee")  # glints
    else:
        for x, y in ((12, 9), (13, 9), (25, 10), (26, 10), (27, 10)):
            p.put(x, y, WATER_R[1])  # last damp puddles
    for bx in (6, 36):  # iron bands with rivets
        for y in range(5, 22):
            p.put(bx, y, IRON[3] if y < 11 else IRON[2])
            p.put(bx + 1, y, IRON[1])
        for y in (13, 18):
            p.put(bx, y, "#c8c9cb")
    p.outline()
    p.shadow(23, 23.5, 22, 2.4)
    return p


def draw_feeder(level):
    """Wooden hay rack. level 0 = empty, 1 = some, 2 = full."""
    p = Pix(FEEDER_W, FEEDER_H)
    rnd = random.Random(5)
    if level:
        top = 3 if level == 2 else 13
        p.ellipse(20, (top + 25) / 2, 14, (25 - top) / 2 + 1, STRAW, wobble=0.18, seed=2, jitter=0.15, rnd=rnd)
        for _ in range(70 if level == 2 else 30):  # straw poking out every way
            x, y = rnd.randint(6, 33), rnd.randint(top - 2, 24)
            dx, dy = rnd.choice(((1, -1), (-1, -1), (1, 0), (0, -1), (-1, 1)))
            col = STRAW[rnd.choice((0, 2, 3))]
            for k in range(rnd.randint(2, 4)):
                p.put(x + dx * k, y + dy * k, col)
    for x in range(9, 32, 5):  # slats
        for y in range(5, 23):
            p.put(x, y, WOOD[3])
            p.put(x + 1, y, WOOD[1])
    for x0 in (3, 34):  # end posts
        for y in range(1, 33):
            for j in range(3):
                p.put(x0 + j, y, pick(WOOD, 0.8 - 0.3 * j - 0.15 * (y > 28), x0 + j, y))
    for x in range(3, 37):  # top rail
        p.put(x, 2, WOOD[3])
        p.put(x, 3, WOOD[2])
        p.put(x, 4, WOOD[0])
    if level == 2:  # a full rack heaps up over the top rail
        p.ellipse(20, 2.5, 14, 3.8, STRAW, wobble=0.3, seed=4, jitter=0.15, rnd=rnd, bias=0.1)
        for _ in range(25):
            x, y = rnd.randint(7, 33), rnd.randint(0, 3)
            dx = rnd.choice((-1, 0, 1))
            for k in range(rnd.randint(2, 3)):
                p.put(x + dx * k, y - k, STRAW[rnd.choice((1, 3))])
    for y in range(23, 32):  # base box
        for x in range(4, 36):
            if y == 23:
                col = STRAW[2] if level else WOOD[0]
            else:
                col = shade(WOOD, 0.5 - (0.3 if y in (27, 31) else 0) - (0.25 if (x * 7 + y) % 13 == 0 else 0), x, y)
            p.put(x, y, col)
    p.outline()
    p.shadow(21, 33.5, 19, 2.4)
    return p


def trough_images():
    return [draw_trough(level).image() for level in range(3)]


def feeder_images():
    return [draw_feeder(level).image() for level in range(3)]


# ---------- farm props: each its own inked Pix, pasted onto the wallpaper ----------

def _rubble(p, x0, y0, x1, y1, rnd, n):
    """Stones showing through old plaster, drawn as little ink rings."""
    for _ in range(n):
        x, y = rnd.randint(x0, x1), rnd.randint(y0, y1)
        if p.filled(x, y) and p.filled(x + 2, y + 1):
            for dx, dy in ((0, 0), (1, -1), (2, 0), (1, 1)):
                p.put(x + dx, y + dy, mix(PLASTER[0], INK, 0.35))
            p.put(x + 1, y, PLASTER[1])


def _window(p, x0, y0, x1, y1, frame=PLASTER):
    for X in range(x0, x1 + 1):
        for Y in range(y0, y1 + 1):
            if X in (x0, x1) or Y in (y0, y1):
                p.put(X, Y, frame[3] if X == x0 or Y == y0 else frame[1])
            else:
                t = 0.1 + 0.5 * ((X - x0) + (y1 - Y)) / ((x1 - x0) + (y1 - y0))
                if (X - x0) - (y1 - Y) in (1, 2):
                    t += 0.5  # reflection
                p.put(X, Y, pick(GLASS, t, X, Y))
    mx, my = (x0 + x1) // 2, (y0 + y1) // 2
    for X in range(x0, x1 + 1):
        p.put(X, my, frame[2])
    for Y in range(y0, y1 + 1):
        p.put(mx, Y, frame[2])
    for X in range(x0 - 1, x1 + 2):  # sill
        p.put(X, y1 + 1, STONE[3])


def make_house(rnd):
    """Whitewashed stone cottage, gable to the front, red tiled roof, stone chimney."""
    p = Pix(66, 84)
    x0, x1, wall_top, base = 9, 53, 44, 82
    ax, ay = 31, 12  # roof apex
    for y in range(ay + 6, base + 1):  # walls and plastered gable
        for x in range(x0, x1 + 1):
            if y < wall_top and abs(x - ax) > (y - ay - 6) * (ax - x0) / (wall_top - ay - 6):
                continue
            t = 0.75 - 0.2 * (y > base - 6) - 0.35 * (x > x1 - 4)
            p.put(x, y, shade(PLASTER, t + 0.05 * math.sin(x * 0.7 + y * 0.3), x, y))
    _rubble(p, x0, ay + 10, x1, base, rnd, 45)
    for y in range(ay - 2, wall_top + 2):  # roof: two tiled slopes over the gable
        half = (y - ay + 2) * (ax - x0 + 5) / (wall_top + 2 - ay + 2)
        for x in range(int(ax - half), int(ax + half) + 1):
            inner = (y - ay - 6) * (ax - x0) / (wall_top - ay - 6) if y >= ay + 6 else -1
            if inner >= 0 and abs(x - ax) <= inner - 1:
                continue
            left = x < ax
            t = (0.7 if left else 0.35) - (0.3 if (y - ay) % 3 == 0 else 0) - (0.2 if (x + (y // 3) % 2 * 2) % 4 == 0 else 0)
            p.put(x, y, shade(ROOF, t, x, y))
    for y in range(4, 24):  # chimney stack
        for x in range(41, 47):
            if y > ay + (x - ax) * (wall_top - ay) / (x1 + 5 - ax) + 2:
                continue
            p.put(x, y, shade(STONE, 0.75 - 0.35 * (x > 44) - (0.3 if y % 3 == 0 else 0), x, y))
    p.rect(40, 3, 47, 4, STONE[3])
    p.rect(42, 1, 43, 2, ROOF[1])  # chimney pots
    p.rect(45, 1, 46, 2, ROOF[2])
    for X in range(24, 39):  # arched door
        for Y in range(62, base + 1):
            r = math.hypot(X + 0.5 - 31, Y + 0.5 - 69)
            if Y >= 69 or r <= 7:
                frame = abs(X - 31) >= 6 or (Y < 69 and r > 5.8)
                p.put(X, Y, STONE[3] if frame else shade(WOOD, 0.45 - (0.3 if X % 3 == 0 else 0), X, Y))
    p.put(35, 74, IRON[3])
    _window(p, 13, 54, 20, 61)
    _window(p, 42, 54, 49, 61)
    _window(p, 28, 30, 34, 36)  # gable window
    for k in range(20):  # ivy up the right corner
        x, y = x1 - rnd.randint(0, 5), base - rnd.randint(0, 30)
        p.put(x, y, LEAF[rnd.choice((1, 2, 3))])
    for px_, col in ((20, FOXGLOVE[2]), (41, CLOTHES[3])):  # flower pots by the door
        p.rect(px_, 78, px_ + 2, 81, ROOF[2])
        p.put(px_, 76, LEAF[2])
        p.put(px_ + 2, 76, LEAF[1])
        p.put(px_ + 1, 75, col)
    p.outline()
    return p, 31, base  # anchor: the doorstep


def make_doocot(rnd):
    """Round stone dovecote with a conical tiled roof and a weathervane."""
    p = Pix(32, 80)
    cx, r, top, base = 16, 10, 38, 78
    for y in range(top, base + 1):
        for x in range(cx - r, cx + r + 1):
            nx = (x + 0.5 - cx) / (r + 0.5)
            t = lit(nx, -0.15) - 0.1 - (0.3 if y in (50, 51) else 0)
            p.put(x, y, shade(PLASTER, t, x, y))
    for x in range(cx - r - 1, cx + r + 2):  # rat ledge
        p.put(x, 49, STONE[3])
    _rubble(p, cx - r, top + 2, cx + r, base, rnd, 25)
    for hx in (cx - 5, cx, cx + 5):  # dove holes
        p.rect(hx - 1, 42, hx, 44, INK)
    p.rect(cx - 2, 66, cx + 2, base, shade(WOOD, 0.4, 0, 0))  # little door
    for y in range(6, top + 2):  # concave cone roof
        f = (y - 6) / (top - 6)
        half = (r + 3) * f ** 1.3
        for x in range(int(cx - half), int(cx + half) + 1):
            nx = (x + 0.5 - cx) / max(half, 1)
            t = lit(nx * 0.9, -0.3) - (0.3 if y % 3 == 0 else 0) - (0.15 if (x + (y // 3) % 2) % 3 == 0 else 0)
            p.put(x, y, shade(ROOF, t, x, y))
    p.line(cx, 0, cx, 6, INK)  # weathervane
    p.line(cx - 2, 2, cx + 2, 2, INK)
    p.put(cx + 1, 0, INK)
    p.put(cx + 2, 1, INK)
    p.outline()
    return p, cx, base


def make_shed(rnd):
    """Plank shed with a rusty corrugated lean-to roof."""
    p = Pix(48, 42)
    x0, x1, base = 5, 41, 40
    for x in range(x0, x1 + 1):
        top = 16 + (x - x0) * 6 // (x1 - x0)
        for y in range(top, base + 1):
            m = (x - x0) % 4
            t = 0.45 - (0.3 if m == 0 else 0) + (0.12 if m == 1 else 0) - 0.15 * (y > base - 4)
            p.put(x, y, shade(WOOD, t, x, y))
    for x in range(x0 - 3, x1 + 4):  # roof sloping down to the right
        y0 = 11 + (x - x0) * 6 // (x1 - x0)
        for y in range(y0, y0 + 5):
            t = 0.6 - (0.35 if x % 3 == 0 else 0) - 0.25 * (y == y0 + 4)
            p.put(x, y, shade(RUST, t, x, y))
    for X in range(10, 24):  # double doors with a cross brace
        for Y in range(25, base + 1):
            p.put(X, Y, shade(WOOD, 0.25 - (0.25 if X == 17 else 0), X, Y))
    p.line(10, 25, 16, base, WOOD[3])
    p.line(23, 25, 18, base, WOOD[3])
    _window(p, 29, 24, 36, 30, WOOD)
    p.outline()
    return p, 24, base


def make_tree(rnd):
    """Round, clumpy storybook tree on a twisting trunk."""
    p = Pix(66, 80)
    bx, by = 33, 78
    trunk = [(bx, by), (bx - 1, by - 10), (bx + 2, by - 20), (bx, by - 32)]
    for (ax, ay), (cx, cy) in zip(trunk, trunk[1:]):
        for k in range(ay - cy + 1):
            x = round(ax + (cx - ax) * k / (ay - cy))
            w = 3 if ay - k > by - 6 else 2
            for j in range(-w, w + 1):
                p.put(x + j, ay - k, shade(BARK, 0.7 - 0.2 * (j + w) / w - (0.25 if (k + j) % 4 == 0 else 0), x + j, ay - k))
    p.line(bx + 1, by - 26, bx + 9, by - 36, BARK[2])  # a branch
    cy = by - 48
    clumps = [(0, 0, 13), (-12, 4, 10), (12, 3, 10), (-7, -10, 10), (7, -11, 10), (0, -16, 8),
              (-17, -4, 7), (17, -5, 7), (-4, 10, 9), (8, 9, 8)]

    def canopy(x, y, t):
        return 0.55 * t + 0.45 * lit(clamp((x - bx) / 24, -1, 1), clamp((y - cy) / 22, -1, 1)) - 0.05

    for dx, dy, r in sorted(clumps, key=lambda c: c[1]):
        p.ellipse(bx + dx, cy + dy, r, r * 0.85, LEAF, wobble=0.16, seed=rnd.uniform(0, 9), light=canopy)
        for _ in range(int(r)):  # leaf marks: dark ticks low right, light dabs up left
            a = rnd.uniform(-0.4, 2.0)
            x, y = int(bx + dx + math.cos(a) * r * 0.7), int(cy + dy + math.sin(a) * r * 0.6)
            p.put(x, y, mix(LEAF[0], INK, 0.4))
            p.put(x + 1, y, mix(LEAF[0], INK, 0.4))
            p.put(int(bx + dx - r * 0.4 + rnd.randint(-2, 2)), int(cy + dy - r * 0.4 + rnd.randint(-2, 2)), LEAF[3])
    p.outline()
    return p, bx, by


def make_cypress(rnd):
    """Tall flame-shaped Italian cypress / poplar, like in the old paintings."""
    h = rnd.randint(44, 58)
    p = Pix(18, h + 3)
    cx = 9
    for y in range(h):
        f = y / h
        half = 7.5 * f ** 0.6 * (1 - 0.35 * f ** 6)
        for x in range(int(cx - half), int(cx + half) + 1):
            nx = (x + 0.5 - cx) / max(half, 1)
            t = lit(nx * 0.9, -0.2) - 0.1 - (0.25 if (x * 3 + y) % 7 == 0 else 0)
            p.put(x, y, shade(CYPRESS, t, x, y))
    p.rect(cx - 1, h, cx, h + 2, BARK[1])
    p.outline()
    return p, cx, h + 2


def make_rock(rnd, big=False):
    s = rnd.uniform(9, 14) if big else rnd.uniform(3.5, 7.5)
    p = Pix(int(s * 2) + 6, int(s * 1.3) + 6)
    cx, cy = s + 3, s * 0.65 + 3
    p.ellipse(cx, cy, s, s * 0.62, ROCK, wobble=0.12, seed=rnd.uniform(0, 9), bias=0.05)
    if s > 6:  # a crack
        x, y = int(cx + rnd.uniform(-2, 2)), int(cy - s * 0.4)
        for k in range(int(s * 0.5)):
            p.put(x + (k % 2), y + k, mix(ROCK[0], INK, 0.5))
    p.outline()
    return p, round(cx), round(cy + s * 0.62)


def make_bush(rnd):
    p = Pix(28, 20)
    bx, by = 14, 18
    for dx, dy, r in ((-6, -5, 5.5), (6, -5, 5.5), (0, -8, 7), (0, -12, 5)):
        p.ellipse(bx + dx, by + dy, r, r * 0.85, LEAF, wobble=0.25, seed=rnd.uniform(0, 9))
    p.outline()
    return p, bx, by


def make_foxglove(rnd):
    h = rnd.randint(16, 24)
    p = Pix(9, h + 4)
    for y in range(2, h + 3):
        p.put(4, y, LEAF[1])
    for k, y in enumerate(range(3, h - 4, 2)):  # bells hanging down the spike
        x = 5 if k % 2 else 2
        p.put(x, y, FOXGLOVE[3])
        p.put(x + 1, y, FOXGLOVE[2])
        p.put(x, y + 1, FOXGLOVE[1])
        p.put(x + 1, y + 1, FOXGLOVE[0])
    for dx, dy in ((-3, 0), (-2, 0), (-1, -1), (1, -1), (2, 0), (3, 0)):  # leaves
        p.put(4 + dx, h + 2 + dy, LEAF[2])
    p.outline()
    return p, 4, h + 3


def make_thistle(rnd):
    p = Pix(9, 15)
    b = 4
    for y in range(5, 15):
        p.put(b, y, LEAF[2])
    for dx, y in ((-1, 11), (-2, 10), (1, 9), (2, 8), (-1, 8), (-3, 9), (2, 12), (3, 11)):
        p.put(b + dx, y, LEAF[3] if dx < 0 else LEAF[1])
    for x, y, col in ((b - 1, 4, LEAF[3]), (b, 4, LEAF[2]), (b + 1, 4, LEAF[1]),
                      (b - 1, 2, HEATHER[2]), (b, 1, HEATHER[3]), (b + 1, 2, HEATHER[1]), (b, 2, HEATHER[2]),
                      (b - 1, 3, HEATHER[1]), (b, 3, HEATHER[2]), (b + 1, 3, HEATHER[0])):
        p.put(x, y, col)
    p.outline()
    return p, b, 14


def make_cloud(rnd, w, h, tower=0.62):
    """Towering cumulus: layers of puffs, wide at the base and narrowing upward. Pink-cream where the
    sun hits, lavender in the shade, dithered soft, with a dusky outline and a few curl strokes."""
    p = Pix(w, h)
    puffs = []
    layers = 6
    for L in range(layers):
        f = L / (layers - 1)
        span = w * (0.42 - 0.27 * f)
        cy = h * (0.86 - tower * f)
        for _ in range(max(1, int(8 - 5 * f))):
            x = w / 2 + rnd.uniform(-span, span) + w * 0.06 * f  # leans a little to the right as it climbs
            r = h * (0.17 - 0.06 * f) * rnd.uniform(0.8, 1.25)
            y = cy + rnd.uniform(-0.04, 0.04) * h
            r = min(r, x - 1, w - x - 1, y - 1, h * 0.95 - y + r * 0.5)  # stay inside the buffer
            if r > 2:
                puffs.append((x, y, r))
                for _ in range(3):  # cauliflower: small puffs budding off the upper edge
                    a = rnd.uniform(math.pi * 1.05, math.pi * 1.95)
                    bx, by, br = x + math.cos(a) * r * 0.85, y + math.sin(a) * r * 0.8, r * rnd.uniform(0.3, 0.45)
                    if br > 2 and br < bx < w - br - 1 and by > br + 1:
                        puffs.append((bx, by, br))

    def light(x, y, t):  # bright crowns, shadowed undersides
        return 0.55 * t + 0.5 * (1 - y / h) - 0.05

    for x, y, r in sorted(puffs, key=lambda c: c[1], reverse=True):
        for Y in range(int(y - r) - 1, int(y + r * 0.9) + 2):
            for X in range(int(x - r) - 1, int(x + r) + 2):
                nx, ny = (X + 0.5 - x) / r, (Y + 0.5 - y) / (r * 0.9)
                if nx * nx + ny * ny <= 1:
                    p.put(X, Y, pick(CLOUD, light(X, Y, lit(nx, ny)), X, Y, 2))
    base = int(h * 0.94)
    for y in range(base, h):  # flat base
        for x in range(w):
            p.c[y][x] = None
            p.ink[y][x] = False
    p.outline(CLOUD_INK)
    return p


def make_fence(rnd, ax, ay, bx, by):
    """Crooked post-and-rail fence from (ax, ay) to (bx, by); posts grow taller toward the viewer."""
    x0, y0 = min(ax, bx) - 4, min(ay, by) - 30
    p = Pix(abs(bx - ax) + 10, abs(by - ay) + 36)
    posts = []
    n = max(2, int(math.hypot(bx - ax, by - ay) / 26))
    for k in range(n + 1):
        f = k / n
        x, y = ax + (bx - ax) * f - x0, ay + (by - ay) * f - y0
        h = 12 + 14 * (y / p.h)
        posts.append((int(x), int(y), h, rnd.uniform(-1.5, 1.5)))
    for (xa, ya, ha, _), (xb, yb, hb, _) in zip(posts, posts[1:]):  # two rails
        for frac in (0.25, 0.65):
            p.line(xa, int(ya - ha * frac), xb, int(yb - hb * frac), WOOD[2])
            p.line(xa, int(ya - ha * frac) + 1, xb, int(yb - hb * frac) + 1, WOOD[0])
    for x, y, h, lean in posts:
        for k in range(int(h)):
            X = x + round(lean * k / h)
            p.put(X, y - k, WOOD[3])
            p.put(X + 1, y - k, WOOD[1])
            p.put(X + 2, y - k, WOOD[0])
    p.outline()
    return p, x0, y0


# ---------- farm wallpaper ----------

HOUSE_X, DOOCOT_X, SHED_X, TREE_X = 0.60, 0.73, 0.49, 0.39
CYPRESSES = (0.53, 0.555, 0.80, 0.83, 0.30)
ICON_ZONE = 0.16  # keep the left edge, where desktop icons sit, free of big things


def _noise(gw, gh, cell, rnd):
    cols, rows = gw // cell + 3, gh // cell + 3
    g = [[rnd.random() for _ in range(cols)] for _ in range(rows)]
    xs = []
    for x in range(gw):
        f = x / cell
        i = int(f)
        t = f - i
        xs.append((i, t * t * (3 - 2 * t)))
    out = []
    for y in range(gh):
        f = y / cell
        j = int(f)
        ty = f - j
        ty = ty * ty * (3 - 2 * ty)
        r0, r1 = g[j], g[j + 1]
        row = [0.0] * gw
        for x, (i, tx) in enumerate(xs):
            a = r0[i] + (r0[i + 1] - r0[i]) * tx
            row[x] = a + (r1[i] + (r1[i + 1] - r1[i]) * tx - a) * ty
        out.append(row)
    return out


def draw_farm(w, h, ground, path):
    """Paint the farm landscape at 1/SCALE resolution, blow it up to exactly w x h and save it as a PNG."""
    gw, gh = -(-w // SCALE), -(-h // SCALE)
    rnd = random.Random(7)  # fixed seed: the farm looks the same every start
    n1, n2 = _noise(gw, gh, 60, rnd), _noise(gw, gh, 13, rnd)
    p = Pix(gw, gh)
    C = p.c
    far = [gh * (0.43 + 0.022 * math.sin(x / gw * 7 + 1) + 0.012 * math.sin(x / gw * 19 + 2)) for x in range(gw)]
    mid = [gh * (0.585 - 0.10 * math.exp(-((x / gw - 0.63) / 0.19) ** 2) - 0.025 * math.exp(-((x / gw - 0.12) / 0.1) ** 2)
                 + 0.006 * math.sin(x / gw * 31)) for x in range(gw)]

    def darken(x, y, t):
        if 0 <= x < gw and 0 <= y < gh and t > 0:
            C[y][x] = mix(C[y][x], "#232611", t)

    def cast_shadow(cx, cy, rx, ry, t=0.35):  # flat, hard-edged like an ink-and-wash shadow
        for y in range(int(cy - ry), int(cy + ry) + 1):
            for x in range(int(cx - rx), int(cx + rx) + 1):
                if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1:
                    darken(x, y, t)

    # sky with horizontal pen strokes, far hills, then the farm hill and meadow
    pen = {}
    for y in range(0, gh, 3):
        segs, x = [], rnd.randint(-30, 0)
        while x < gw:
            ln = rnd.randint(10, 70)
            segs.append((x, x + ln))
            x += ln + rnd.randint(2, 9)
        pen[y] = segs
    for y in range(gh):
        row = C[y]
        segs = pen.get(y, ())
        for x in range(gw):
            f = clamp(y / far[x])
            col = pick(SKY, 0.1 + 0.9 * f ** 1.4, x, y, 1.5)  # wide dither bands, like old pixel skies
            if segs and rnd.random() > 0.35 + f * 0.6 and any(a <= x < b for a, b in segs):
                col = mix(col, "#5d6c8c", 0.3)  # pen strokes
            row[x] = col

    # towering clouds, sitting behind the hills
    for cxf, cw, ch, tower in ((0.03, 0.42, 0.42, 0.62), (0.60, 0.30, 0.33, 0.6), (0.90, 0.09, 0.09, 0.35), (0.46, 0.08, 0.06, 0.3)):
        cl = make_cloud(rnd, int(cw * gw), int(ch * gh), tower)
        ox = int(cxf * gw)
        oy = int(far[min(gw - 1, ox + cl.w // 2)]) + 8 - cl.h if ch > 0.2 else int(gh * (0.07 if cxf > 0.8 else 0.04))
        for y, crow in enumerate(cl.c):
            for x, col in enumerate(crow):
                X, Y = ox + x, oy + y
                if col is not None and 0 <= X < gw and 0 <= Y < far[X]:
                    C[Y][X] = col

    for y in range(gh):
        row = C[y]
        for x in range(gw):
            if y < far[x]:
                continue
            elif y < mid[x]:
                d = (y - far[x]) / max(1, mid[x] - far[x])
                col = pick(FAR, 0.8 - 0.45 * d + 0.2 * (n2[y][x] - 0.5), x, y, 3)
                if int(y - far[x] + 4 * n1[y][x] * 3) % 9 == 0 and n2[y][x] > 0.45:
                    col = mix(FAR[0], INK, 0.2)  # distant field boundaries
                row[x] = col
            else:
                d = (y - mid[x]) / max(1, gh - mid[x])
                t = 0.7 - 0.3 * d + 0.3 * (n1[y][x] - 0.5) + 0.15 * (n2[y][x] - 0.5)
                if y - mid[x] < 6:
                    t += 0.15  # sunlit crest
                col = pick(GRASS, t, x, y, 3)
                if t < 0.35 and (x + 2 * y) % 5 == 0:
                    col = mix(GRASS[0], INK, 0.35)  # hatched shadow
                row[x] = col
    for x in range(gw):  # ink ridge lines; the far one fades with distance
        C[int(far[x])][x] = mix(FAR[0], INK, 0.35)
        C[int(mid[x])][x] = INK
    for _ in range(70):  # distant cypresses and hedges along the far hills
        x = rnd.randrange(gw - 1)
        y = int(far[x] + rnd.uniform(2, 0.6 * (mid[x] - far[x])))
        if y < mid[x] - 6:
            hgt = rnd.randint(3, 7)
            for k in range(hgt):
                C[y - k][x] = mix(FAR[0], INK, 0.3)
                if k < hgt - 2:
                    C[y - k][x + 1] = FAR[0]

    for _ in range(7):  # birds
        x, y = rnd.randint(int(gw * 0.4), int(gw * 0.9)), rnd.randint(int(gh * 0.05), int(gh * 0.28))
        for dx, dy in ((-2, -1), (-1, 0), (0, 0), (1, 0), (2, -1)):
            C[y + dy][x + dx] = INK if dx else C[y][x]

    def ground_y(fx):
        return int(mid[min(gw - 1, int(fx * gw))])

    # the farm on the hill: built first so the path can start at the cottage door
    things = []

    def place(maker_out, fx, sink=5, shadow=None):
        tp, ax, ay = maker_out
        x, y = int(fx * gw), ground_y(fx) + sink
        things.append((tp, x - ax, y - ay, y, shadow))
        return x, y

    for fx in CYPRESSES:
        place(make_cypress(rnd), fx, 4, (6, 1, 7, 2))
    door = place(make_house(rnd), HOUSE_X, 6, (18, 0, 30, 3))
    place(make_doocot(rnd), DOOCOT_X, 6, (10, 0, 14, 3))
    place(make_shed(rnd), SHED_X, 8, (12, 0, 22, 3))
    place(make_tree(rnd), TREE_X, 16, (12, 1, 26, 4))

    # cobbled path from the cottage door winding down out of the picture, widening as it nears
    pts = [door, (0.575 * gw, 0.60 * gh), (0.50 * gw, 0.68 * gh), (0.45 * gw, 0.80 * gh), (0.42 * gw, gh + 6)]
    pd = [[99.0] * gw for _ in range(gh)]
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        vx, vy = bx - ax, by - ay
        ll = vx * vx + vy * vy or 1
        for y in range(max(0, int(min(ay, by)) - 22), min(gh, int(max(ay, by)) + 22)):
            for x in range(max(0, int(min(ax, bx)) - 26), min(gw, int(max(ax, bx)) + 26)):
                t = clamp(((x - ax) * vx + (y - ay) * vy) / ll)
                d = math.hypot(x - ax - vx * t, y - ay - vy * t)
                if d < pd[y][x]:
                    pd[y][x] = d

    def path_half(y):
        return 2 + 16 * clamp((y - door[1]) / (gh - door[1])) ** 1.1

    on_path = []
    for y in range(door[1] - 2, gh):
        half = path_half(y)
        for x in range(gw):
            e = pd[y][x] - (n2[y][x] - 0.5) * 3
            if e < half:
                C[y][x] = pick(PATH_R, 0.5 + 0.35 * (n2[y][x] - 0.5) + 0.1 * (n1[y][x] - 0.5), x, y, 3)
                on_path.append((x, y))
            elif e < half + 1 and n1[y][x] > 0.35:
                C[y][x] = mix(GRASS[0], INK, 0.4)  # broken ink edge
    for _ in range(len(on_path) // 7):  # loose cobbles: little inked ovals, bigger toward the viewer
        x, y = rnd.choice(on_path)
        d = clamp((y - door[1]) / (gh - door[1]))
        rx, ry = 1 + 2.5 * d * rnd.uniform(0.7, 1.2), 0.8 + 1.3 * d
        for k in range(16):
            a = k / 16 * 2 * math.pi
            X, Y = round(x + math.cos(a) * rx), round(y + math.sin(a) * ry)
            if 0 <= X < gw and 0 <= Y < gh and pd[Y][X] < path_half(Y):
                C[Y][X] = mix(PATH_R[0], INK, 0.35) if a < 0.3 or a > 3.3 else PATH_R[3]  # shadowed below, lit above

    # dry-stone walls terracing the hill, with a gap where the path goes through
    def dyke(f, xa, xb):
        top = int(min(f(x) for x in range(xa, xb))) - 8
        wp = Pix(xb - xa + 8, int(max(f(x) for x in range(xa, xb))) - top + 6)
        for row in range(2):
            x = xa + rnd.randint(0, 3)
            while x < xb:
                sw = rnd.randint(3, 6)
                gx = x + sw // 2
                if pd[min(gh - 1, int(f(gx)))][gx] > path_half(f(gx)) + 2:
                    wp.ellipse(gx - xa + 4, f(gx) - top - 1.5 - row * 2.6, sw / 2, 1.5, STONE, bias=rnd.uniform(-0.1, 0.1))
                x += sw
        wp.outline()
        p.paste(wp, xa - 4, top)
        for x in range(xa, xb):
            if wp.filled(x - xa + 4, int(f(x)) - top):
                darken(x, int(f(x)) + 1, 0.3)
                darken(x, int(f(x)) + 2, 0.15)

    dyke(lambda x: mid[x] + 16 + 3 * math.sin(x * 0.02), int(0.33 * gw), int(0.95 * gw))
    dyke(lambda x: mid[x] + 34 + 4 * math.sin(x * 0.015 + 1), int(0.20 * gw), int(0.82 * gw))

    # meadow detail: grass strokes (denser and longer toward the viewer), flowers
    for _ in range(gw * gh // 30):
        x = rnd.randrange(gw)
        y = int(mid[x] + (gh - mid[x]) * math.sqrt(rnd.random()))
        if y >= gh or pd[y][x] < path_half(y) - 1:
            continue
        d = (y - mid[x]) / (gh - mid[x])
        ln = 1 + int(4 * d + rnd.random() * 2)
        lean = rnd.choice((-1, 0, 0, 1))
        dark = rnd.random() < 0.7
        for k in range(ln):
            X = x + (lean if k > ln // 2 else 0)
            if 0 <= X < gw and y - k > mid[X] + 1:
                C[y - k][X] = mix(GRASS[0], INK, 0.3) if dark else GRASS[4]
    for _ in range(gw * gh // 400):  # small white and pink meadow flowers
        x = rnd.randrange(gw)
        y = rnd.randrange(int(mid[x]) + 4, gh)
        if pd[y][x] > path_half(y) + 1:
            C[y][x] = rnd.choice(("#efe6d6", "#efe6d6", "#e3a3b8", "#e6c75a"))
            darken(x, y + 1, 0.3)

    # pond with reeds on the right of the meadow
    pcx, pcy, prx, pry = int(0.88 * gw), int(0.67 * gh), 36, 10
    pond = Pix(prx * 2 + 4, pry * 2 + 4)
    for y in range(pond.h):
        for x in range(pond.w):
            d = ((x + 0.5 - prx - 2) / prx) ** 2 + ((y + 0.5 - pry - 2) / pry) ** 2
            if d <= 1:
                pond.put(x, y, pick(WATER_R, 0.3 + 0.5 * (y / pond.h) + (0.3 if (y % 4 == 1 and (x // 7) % 3 == 0) else 0), x, y))
    pond.outline()
    p.paste(pond, pcx - prx - 2, pcy - pry - 2)
    for _ in range(26):
        a = rnd.uniform(math.pi, 2 * math.pi)
        x, y = pcx + int(math.cos(a) * prx * 0.95), pcy + int(math.sin(a) * pry) + 1
        for k in range(rnd.randint(4, 10)):
            C[y - k][x] = LEAF[1] if k % 2 else mix(LEAF[0], INK, 0.3)
        if rnd.random() < 0.4:
            C[y - k - 1][x] = BARK[1]
            C[y - k - 2][x] = BARK[1]

    # mud trodden round the trough and feeder
    for name in ("trough", "feeder"):
        fx, fy = LAYOUT[name]
        cx, cy = int(fx * gw), int(fy * gh) + 8
        for y in range(cy - 10, cy + 11):
            for x in range(cx - 30, cx + 31):
                d = ((x - cx) / 28) ** 2 + ((y - cy) / 8) ** 2 - (n2[y][x] - 0.5) * 0.6
                if d < 1 and rnd.random() < 0.85 - 0.6 * d:  # patchy: trodden in the middle, grassy at the edge
                    C[y][x] = pick(PATH_R, 0.2 + 0.35 * n1[y][x], x, y, 3)

    # meadow things: boulders, bushes, foxgloves, thistles, a fence in the corner
    blocked = [(int(LAYOUT[n][0] * gw) - 34, int(LAYOUT[n][1] * gh) - 20, int(LAYOUT[n][0] * gw) + 34,
                int(LAYOUT[n][1] * gh) + 22) for n in LAYOUT] + [(pcx - prx - 6, pcy - pry - 14, pcx + prx + 6, pcy + pry + 4)]

    def free(x, y, room):
        if not (ICON_ZONE * gw < x < gw - 8 and mid[x] + 40 < y < gh - 8):
            return False
        if pd[y][x] < path_half(y) + room:
            return False
        return all(not (a - room < x < b + room and c - room < y < d + room) for a, c, b, d in blocked)

    for maker, count, room, shadow in ((lambda r: make_rock(r, True), 4, 14, (8, 1, 14, 3)),
                                       (make_rock, 12, 6, (3, 1, 7, 2)), (make_bush, 7, 12, (4, 1, 12, 3)),
                                       (make_thistle, 14, 4, (1, 0, 3, 1)), (make_foxglove, 10, 4, (2, 0, 4, 1))):
        for _ in range(count * 8):
            if count == 0:
                break
            x, y = rnd.randrange(gw), rnd.randrange(gh)
            if free(x, y, room):
                tp, ax, ay = maker(rnd)
                things.append((tp, x - ax, y - ay, y, shadow))
                blocked.append((x - room, y - room, x + room, y + 2))
                count -= 1
    for k in range(7):  # a clump of foxgloves in the bottom-right corner, as in a picture frame
        tp, ax, ay = make_foxglove(rnd)
        x, y = int(gw * 0.95) + k * 4 - 12, int(ground // SCALE) - rnd.randint(2, 10)
        things.append((tp, x - ax, y - ay, y + 500, None))
    fence, fx0, fy0 = make_fence(rnd, int(0.74 * gw), int(ground // SCALE) + 4, gw + 6, int(0.86 * gh))
    things.append((fence, fx0, fy0, gh + 400, None))

    for tp, x, y, base, sh in sorted(things, key=lambda t: t[3]):
        if sh:
            sdx, sdy, srx, sry = sh
            cast_shadow(x + tp.w // 2 + sdx, base + sdy, srx, sry)
        p.paste(tp, x, y)

    # washing line from the cottage to a pole, and chimney smoke
    hx, hy = door
    pole_x, line_y = hx - 52, hy - 30
    for k in range(32):
        C[min(gh - 1, line_y + k)][pole_x] = WOOD[1]
        C[min(gh - 1, line_y + k)][pole_x + 1] = INK
    lx1 = hx - 23
    for x in range(pole_x + 1, lx1):
        f = (x - pole_x) / (lx1 - pole_x)
        C[int(line_y + 6 * math.sin(math.pi * f))][x] = INK
    for k, col in enumerate(CLOTHES + CLOTHES[:2]):
        x = pole_x + 4 + k * 4
        y = int(line_y + 6 * math.sin(math.pi * (x - pole_x) / (lx1 - pole_x))) + 1
        cloth = Pix(4, 7)
        cloth.rect(0, 0, 2, 3 + k % 3, col)
        cloth.outline()
        p.paste(cloth, x - 1, y - 1)
    sx, sy = hx + 13, hy - 84
    for k in range(5):  # smoke curling away to the right
        puff = Pix(12, 10)
        puff.ellipse(6, 5, 2 + k * 0.6, 1.6 + k * 0.4, CLOUD, hatch=False)
        puff.outline(mix(CLOUD[0], INK, 0.5))
        p.paste(puff, sx + k * 5 - 6, sy - k * 5 - 5)

    # paper grain over everything
    for y in range(gh):
        row = C[y]
        for x in range(gw):
            r = rnd.random()
            if r < 0.1:
                row[x] = mix(row[x], INK, 0.07)
            elif r < 0.2:
                row[x] = mix(row[x], "#fff4e0", 0.07)

    img = tk.PhotoImage(width=gw, height=gh)
    img.put(" ".join("{" + " ".join(row) + "}" for row in C))
    img.zoom(SCALE).write(path, format="png", from_coords=(0, 0, w, h))
