"""Sheep Buddy: a little flock of sheep living on your Windows desktop.

Run: pythonw sheep.py
- The meadow becomes your wallpaper and a flock of rams, ewes and lambs lives on it, under your windows.
- Click a sheep to say hello; right-click one to quit (your old wallpaper comes back).
"""
import ctypes
import ctypes.wintypes as wt
import json
import math
import os
import random
import struct
import time
import tkinter as tk
import zlib

user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
HWND_BOTTOM, KEEP_POS = 1, 0x0001 | 0x0002 | 0x0010  # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
WS_EX_LAYERED, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80000, 0x80, 0x08000000
HOME = os.environ.get("SHEEPBUDDY_HOME") or os.path.join(os.environ["APPDATA"], "SheepBuddy")
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
WALLPAPER = os.path.join(ASSETS, "farm.png")
PACK = os.path.join(ASSETS, "sheep.dat")  # every frame, built by tools/prep_assets.py

FLOCK = {"ram": 1, "ewe": 1, "lamb": 1}
# Where sheep keep their feet: the open meadow in front of the trees and along the fence, as (x, y) fractions of
# the screen (the wallpaper fills it), going round the outline.
# The tall foreground grass stalks in both bottom corners are left out: a sheep standing among them looks pasted on.
PASTURE = [(0.19, 0.664), (0.991, 0.660), (0.993, 0.715), (0.865, 0.722), (0.865, 0.803), (0.777, 0.804),
           (0.516, 0.816), (0.256, 0.826), (0.19, 0.82)]
# Walking, in sheep heights so it still fits if the art is rebuilt bigger or smaller:
SPEED = {"ram": 0.24, "ewe": 0.24, "lamb": 0.30}  # heights per second at a walk
STRIDE = {"ram": 0.12, "ewe": 0.22, "lamb": 0.12}  # heights walked per walk frame, so hooves don't slide
# What each kind does when it's free, and how often (weights). Each routine is a Sheep method. Routines last very
# different times (a lie is ~80 s, a wander ~9 s), so weights are tuned for time spent, by simulating the step queue:
# ram ~ walk 34%, graze 34%, lie 15% (+15% standing between things); ewe ~ walk 38%, graze 31%, stand 29%.
ROUTINES = {
    "ram": {"graze": 20, "wander": 65, "lie": 3, "lookback": 2, "shake": 1, "buck": 1, "butt": 1, "front": 2},
    "ewe": {"graze": 10, "stand": 14, "wander": 41, "shake": 2, "scratch": 3},  # no front: the only one is mid-step
    "lamb": {"stand": 22, "wander": 10, "lie": 26, "frolic": 7, "follow": 15, "front": 4},
}
JUMP = {"ram": "buck", "ewe": "jump", "lamb": "hop"}  # the feet-off-the-ground pose a clicked sheep jumps with
TICK_MS = 50
DEPTH = 0.42  # size change from the pasture's middle line to its back/front edge: smaller going back, bigger coming forward
DEPTH_STEP = 0.02  # sizes are quantised so each frame is resampled at most once per step
BOB = 0.015  # in sheep heights: a walking sheep's body rises a little mid-stride
EASE = 0.4  # seconds a walk takes to get up to speed, and to slow to a stop
LEGS = 0.6, 0.75  # fractions of a walk frame's height: blending in-betweens fades in from here to fully on (legs)


def read_pack(path=PACK):
    """{(kind, pose, frame, direction): (w, h, premultiplied BGRA bytes)} from sheep.dat."""
    with open(path, "rb") as f:
        data = f.read()
    n = struct.unpack("<I", data[:4])[0]
    index, pixels, at = json.loads(data[4:4 + n]), zlib.decompress(data[4 + n:]), 0
    frames = {}
    for kind, pose, i, d, w, h in index:
        frames[(kind, pose, i, d)] = (w, h, pixels[at:at + w * h * 4])
        at += w * h * 4
    return frames


def resample(w, h, bgra, scale):
    """Nearest-neighbour resize of BGRA bytes; keeps premultiplied alpha valid."""
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    cols = [min(w - 1, int(x / scale)) * 4 for x in range(nw)]
    rows = []
    for y in range(nh):
        src = bgra[min(h - 1, int(y / scale)) * w * 4:]
        rows.append(b"".join(src[c:c + 4] for c in cols))
    return nw, nh, b"".join(rows)


assert resample(2, 2, bytes(range(16)), 2.0)[2][:8] == bytes([0, 1, 2, 3, 0, 1, 2, 3])


def blend(a, b):
    """The halfway picture between two same-size BGRA frames, legs only: the head and body stay as in `a`.
    Averaging keeps premultiplied alpha valid."""
    w, h, x = a
    out, row = bytearray(x), w * 4
    for r in range(h):
        k = round(128 * min(1.0, max(0.0, (r / h - LEGS[0]) / (LEGS[1] - LEGS[0]))))  # 128 = halfway
        if k:
            out[r * row:(r + 1) * row] = bytes((p * (256 - k) + q * k) >> 8
                                               for p, q in zip(x[r * row:(r + 1) * row], b[2][r * row:(r + 1) * row]))
    return w, h, bytes(out)


assert blend((1, 4, bytes([0, 10, 20, 255] * 4)), (1, 4, bytes([10, 20, 30, 255] * 4)))[2] ==     bytes([0, 10, 20, 255] * 3 + [5, 15, 25, 255])  # top rows untouched, bottom row halfway


def inside(poly, x, y):
    """Point in polygon (ray casting)."""
    hit = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            hit = not hit
    return hit


def nearest_on(a, b, x, y):
    """The point on segment a-b nearest to (x, y)."""
    (x0, y0), (x1, y1) = a, b
    dx, dy = x1 - x0, y1 - y0
    t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / ((dx * dx + dy * dy) or 1)))
    return x0 + t * dx, y0 + t * dy


# ---------- Windows plumbing ----------

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte), ("SourceConstantAlpha", ctypes.c_ubyte),
                ("AlphaFormat", ctypes.c_ubyte)]


gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi32.CreateDIBSection.restype = ctypes.c_void_p
gdi32.CreateDIBSection.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p),
                                   ctypes.c_void_p, wt.DWORD]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.UpdateLayeredWindow.argtypes = [wt.HWND, ctypes.c_void_p, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE),
                                       ctypes.c_void_p, ctypes.POINTER(wt.POINT), wt.DWORD,
                                       ctypes.POINTER(BLENDFUNCTION), wt.DWORD]
MEMDC = gdi32.CreateCompatibleDC(None)
BLEND = BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER, use the bitmap's own (premultiplied) alpha


class Frame:
    """One sheep picture as a Windows bitmap, ready to hand to a layered window."""

    def __init__(self, w, h, bgra):
        self.w, self.h = w, h
        header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0)  # negative height: top-down
        bits = ctypes.c_void_p()
        self.bitmap = gdi32.CreateDIBSection(None, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
        ctypes.memmove(bits, bgra, len(bgra))


def pin_to_desktop(top):
    """Owned by the desktop (Progman) = always just above the wallpaper, so it survives Win+D."""
    top.update_idletasks()
    hwnd = user32.GetAncestor(top.winfo_id(), 2)  # GA_ROOT: Tk's outer window, not the inner widget
    set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
    set_long(hwnd, -8, user32.FindWindowW("Progman", None))  # GWL_HWNDPARENT sets the owner
    return hwnd


def work_area():
    r = wt.RECT()
    user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA: screen minus taskbar
    return r.left, r.top, r.right, r.bottom


def get_wallpaper():
    buf = ctypes.create_unicode_buffer(520)
    user32.SystemParametersInfoW(0x73, 520, buf, 0)  # SPI_GETDESKWALLPAPER
    return buf.value


def set_wallpaper(path):
    user32.SystemParametersInfoW(0x14, 0, path, 3)  # SPI_SETDESKWALLPAPER, save + broadcast


# ---------- the flock: each sheep is its own small per-pixel-alpha window on the desktop ----------

def step(pose, t=0.0, frame=0, fps=0.0, move=None, speed=0.0, hop=0.0, shake=0.0):
    """One beat of a routine: show `pose` for `t` seconds (or until `move` (x, y) is reached at `speed` px/s),
    cycling frames at `fps`, jumping `hop` px high along the way, jittering `shake` px side to side."""
    return {"pose": pose, "t": t, "frame": frame, "fps": fps, "move": move, "speed": speed, "hop": hop, "shake": shake}


class Sheep:
    """One sheep, anchored at its feet (x, y). Runs a queue of steps; when it empties, picks a new routine."""

    def __init__(self, farm, kind):
        self.farm, self.kind = farm, kind
        self.x, self.y = farm.random_spot()
        self.dir = random.choice((1, -1))
        self.count = {p: n for (k, p), n in farm.counts.items() if k == kind}  # frames per pose
        self.size = farm.frames[(kind, "stand", 0, 1)].h  # walking speeds are in sheep heights
        self.steps, self.now = [step("stand", random.uniform(0.5, 4))], None
        self.elapsed, self.travel, self.span = 0.0, 0.0, 1.0
        self.shown, self.placed = None, None
        self.held, self.press = False, None  # carried by the cursor; where the mouse went down
        top = tk.Toplevel(farm.root)
        top.title("Sheep")  # the driver finds sheep by this title
        top.overrideredirect(True)
        self.hwnd = pin_to_desktop(top)
        ex = user32.GetWindowLongW(self.hwnd, -20)  # GWL_EXSTYLE: per-pixel alpha, no taskbar button, no focus
        user32.SetWindowLongW(self.hwnd, -20, ex | WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        top.bind("<ButtonPress-1>", self.grab)  # see-through pixels let clicks through to the desktop
        top.bind("<B1-Motion>", self.carry)  # Tk keeps sending these to this window while the button is down
        top.bind("<ButtonRelease-1>", self.drop)
        top.bind("<Button-3>", farm.menu)

    def pace(self, k=1.0):
        return SPEED[self.kind] * self.size * k

    # --- the step queue ---
    def tick(self, dt):
        if self.held:
            return self.draw(step("lifted"))
        if self.now is None:
            if not self.steps:
                self.choose()
            self.start(self.steps.pop(0))
        st = self.now
        self.elapsed += dt
        if st["move"]:
            x, y = self.x, self.y
            speed = st["speed"]
            if st["pose"] == "walk":  # ease into the walk and slow to a stop; legs follow, as frames track distance
                left = math.hypot(st["move"][0] - x, st["move"][1] - y)
                speed *= max(0.3, min(1.0, self.elapsed / EASE, left / (speed * EASE)))
            done = self.step_to(*st["move"], speed * dt)
            self.travel += math.hypot(self.x - x, self.y - y)
        else:
            done = self.elapsed >= st["t"]
        self.draw(st)
        if done:
            self.now = None

    def start(self, st):
        """Begin a step; a sheep that has to turn around for it shows its front for a moment first."""
        if st["move"]:
            d = 1 if st["move"][0] > self.x else -1
            if d != self.dir and abs(st["move"][0] - self.x) > 4:
                self.dir = d
                if "front" in self.count:
                    self.steps.insert(0, st)
                    st = step("front", 0.35)
        self.now, self.elapsed = st, 0.0
        if st["move"]:
            self.span = max(0.1, math.hypot(st["move"][0] - self.x, st["move"][1] - self.y) / st["speed"])

    def draw(self, st):
        pose = st["pose"]
        n = self.count[pose]
        if pose == "walk":  # frames follow the ground covered, so hooves don't slide
            f = self.travel / (STRIDE[self.kind] * self.size)
            frame = round(f * 2) / 2 % n  # x.5 = the blended in-between of frames x and x + 1
        elif st["fps"]:
            frame = int(self.elapsed * st["fps"]) % n
        else:
            frame = st["frame"] % n
        ox = oy = 0
        if pose == "walk":
            oy = -BOB * self.size * abs(math.sin(2 * math.pi * f / n))  # two steps, so two rises, per cycle
        if st["hop"]:
            k = min(1.0, self.elapsed / (self.span if st["move"] else st["t"] or 1))
            oy = -st["hop"] * math.sin(math.pi * k)
        if st["shake"]:
            ox = st["shake"] * (1 if int(self.elapsed * 8) % 2 else -1)
        depth_y = self.farm.ref_y if self.held else self.y  # feet y, so a hop doesn't resize; carried = natural size
        image = self.farm.frame((self.kind, pose, frame, self.dir), depth_y)
        pos = (round(self.x + ox), round(self.y + oy))
        if image is self.shown and pos == self.placed:
            return  # nothing changed: skip the window update
        self.shown, self.placed = image, pos
        left, top = self.farm.area[0] + pos[0] - image.w // 2, self.farm.area[1] + pos[1] - image.h  # feet at pos
        gdi32.SelectObject(MEMDC, image.bitmap)
        user32.UpdateLayeredWindow(self.hwnd, None, ctypes.byref(wt.POINT(left, top)),
                                   ctypes.byref(wt.SIZE(image.w, image.h)), MEMDC, ctypes.byref(wt.POINT(0, 0)),
                                   0, ctypes.byref(BLEND), 2)  # ULW_ALPHA

    # --- routines: what a free sheep does next ---
    def choose(self):
        routines = ROUTINES[self.kind]
        getattr(self, random.choices(list(routines), list(routines.values()))[0])()

    def near(self, dx, dy):
        return self.farm.clamp(self.x + random.uniform(-dx, dx), self.y + random.uniform(-dy, dy))

    def stand(self):
        self.steps.append(step("stand", random.uniform(4, 10)))

    def graze(self):
        """Nibble in bouts, now and then lifting the head to chew, or shuffling a step to fresh grass."""
        for _ in range(random.randint(2, 4)):
            self.steps.append(step("graze", random.uniform(5, 10), frame=random.randrange(self.count["graze"])))
            r = random.random()
            if r < 0.35:
                self.steps.append(step("stand", random.uniform(2.5, 5)))
            elif r < 0.6:
                target = self.farm.clamp(self.x + self.dir * self.size * random.uniform(0.1, 0.25),
                                         self.y + random.uniform(-4, 4))
                self.steps.append(step("walk", move=target, speed=self.pace(0.6)))

    def wander(self):
        self.steps += [step("walk", move=self.near(3 * self.size, 0.5 * self.size), speed=self.pace(
            random.uniform(0.8, 1.0))), step("stand", random.uniform(1, 2.5))]

    def lie(self):
        self.steps += [step("stand", 1.5), step("lie", random.uniform(45, 120)), step("stand", 2)]

    def front(self):
        self.steps += [step("front", random.uniform(2.5, 4.5)), step("stand", 2)]

    def lookback(self):
        self.steps += [step("lookback", random.uniform(2, 3.5)), step("stand", 2)]

    def shake(self):
        self.steps += [step("shake", 1.0, shake=2), step("stand", 1.5)]

    def scratch(self):
        self.steps += [step("scratch", random.uniform(1.5, 2.5), shake=1), step("stand", 1.2)]

    def buck(self):
        """A happy kick-up on the spot, sometimes twice."""
        for _ in range(random.randint(1, 2)):
            self.steps += [step("buck", 0.6, hop=0.1 * self.size), step("stand", 0.5)]
        self.steps.append(step("stand", 1.5))

    def butt(self):
        """Head down, a short charge at nothing in particular."""
        target = self.farm.clamp(self.x + self.dir * self.size * random.uniform(0.5, 0.8), self.y)
        self.steps += [step("stand", 0.6), step("butt", move=target, speed=self.size * 1.0), step("stand", 2)]

    def frolic(self):
        """Lambs: a fit of hops this way and that."""
        x, y, d = self.x, self.y, self.dir
        for i in range(random.randint(2, 4)):
            if random.random() < 0.3:
                d = -d
            x, y = self.farm.clamp(x + d * self.size * random.uniform(0.4, 0.65), y + random.uniform(-10, 10))
            self.steps.append(step("hop", frame=i, move=(x, y), speed=self.size * 0.7,
                                   hop=self.size * random.uniform(0.08, 0.15)))
        self.steps.append(step("stand", 1.5))

    def follow(self):
        """Lambs: trot after a ewe and stand by her."""
        ewes = [s for s in self.farm.flock if s.kind == "ewe"]
        if not ewes:
            return self.wander()
        mum = min(ewes, key=lambda s: math.hypot(s.x - self.x, s.y - self.y) + random.uniform(0, 300))
        target = self.farm.clamp(mum.x - mum.dir * mum.size * random.uniform(0.4, 0.7), mum.y + random.uniform(-6, 10))
        self.steps += [step("walk", move=target, speed=self.pace(1.0)), step("stand", random.uniform(4, 8))]

    def poke(self):
        """Clicked: a startled little jump on the spot."""
        self.steps = [step(JUMP[self.kind], 0.6, hop=0.2 * self.size), step("stand", 1.5)]
        self.now = None

    # --- picking up: drag to carry, let go to drop; a click without dragging still pokes ---
    def grab(self, e):
        self.press = (e.x_root, e.y_root)

    def carry(self, e):
        if not self.held and (self.press is None or math.hypot(e.x_root - self.press[0], e.y_root - self.press[1]) < 6):
            return
        self.held, self.steps, self.now = True, [], None
        # hand on the back, feet dangling below
        self.x, self.y = e.x_root - self.farm.area[0], e.y_root - self.farm.area[1] + 0.7 * self.size
        self.draw(step("lifted"))

    def drop(self, e):
        self.press = None
        if not self.held:
            return self.poke()
        self.held = False
        land = self.farm.clamp(self.x, self.y)
        settle = step("shake", 1.0, shake=2) if "shake" in self.count else step(JUMP[self.kind], 0.5, hop=0.1 * self.size)
        self.steps = [step("lifted", move=land, speed=6 * self.size), settle, step("stand", 1.5)]
        self.now = None

    def step_to(self, tx, ty, dist):
        """Move toward (tx, ty); True once there."""
        dx, dy = tx - self.x, ty - self.y
        d = math.hypot(dx, dy)
        if abs(dx) > 1:
            self.dir = 1 if dx > 0 else -1
        if d <= dist:
            self.x, self.y = tx, ty
            return True
        self.x += dx / d * dist
        self.y += dy / d * dist
        return False


class Farm:
    def __init__(self, root):
        self.root = root
        root.title("Sheep Buddy")  # hidden, but the driver finds the app by this title
        root.withdraw()
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.path = os.path.join(HOME, "state.json")
        self.state = self.load()
        self.screen = (user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
        self.area = work_area()
        self.set_farm_wallpaper()
        l, t, r, b = self.area
        self.w, self.h = r - l, b - t  # sheep positions are in work-area coordinates

        self.raw = read_pack()
        self.frames = {key: Frame(*f) for key, f in self.raw.items()}
        self.scaled = {}
        ys = [p[1] for p in self.pasture]
        self.ref_y, self.half_depth = (min(ys) + max(ys)) / 2, (max(ys) - min(ys)) / 2 or 1
        self.counts = {}
        for kind, pose, _, d in self.frames:
            if d == 1:
                self.counts[(kind, pose)] = self.counts.get((kind, pose), 0) + 1
        self.flock = [Sheep(self, kind) for kind, n in FLOCK.items() for _ in range(n)]
        self.last = time.monotonic()
        self.ticks, self.order = 0, []
        self.tick()

    # --- the wallpaper, and remembering the user's own across a crash ---
    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                state = json.load(f)
            if isinstance(state, dict):
                return state
        except (OSError, ValueError):
            pass  # missing or corrupt: start fresh
        return {"original_wallpaper": None}

    def save(self):
        os.makedirs(HOME, exist_ok=True)
        with open(self.path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=1)
        os.replace(self.path + ".tmp", self.path)  # never leave a half-written state.json

    def set_farm_wallpaper(self):
        current = get_wallpaper()
        if os.path.normcase(current) != os.path.normcase(WALLPAPER):  # after a crash it's already the farm
            self.state["original_wallpaper"] = current
            self.save()
        set_wallpaper(WALLPAPER)

    def frame(self, key, y):
        """The frame for a sheep with its feet at y, sized by depth (built once per size step)."""
        level = round(DEPTH * max(-1.0, min(1.0, (y - self.ref_y) / self.half_depth)) / DEPTH_STEP)
        if key not in self.raw:  # (kind, pose, i + 0.5, dir): halfway between frames i and i + 1, built on first use
            kind, pose, i, d = key
            n = self.counts[(kind, pose)]
            self.raw[key] = blend(self.raw[(kind, pose, int(i), d)], self.raw[(kind, pose, (int(i) + 1) % n, d)])
            self.frames[key] = Frame(*self.raw[key])
        if not level:
            return self.frames[key]
        if (key, level) not in self.scaled:
            self.scaled[(key, level)] = Frame(*resample(*self.raw[key], 1 + level * DEPTH_STEP))
        return self.scaled[(key, level)]

    # --- geometry helpers ---
    @property
    def pasture(self):
        """PASTURE in work-area pixels."""
        return [(fx * self.screen[0] - self.area[0], fy * self.screen[1] - self.area[1]) for fx, fy in PASTURE]

    def clamp(self, x, y):
        """The nearest spot in the pasture, and not so near the screen's sides that the sheep is cut off."""
        x = min(max(x, 80), self.w - 80)
        poly = self.pasture
        if inside(poly, x, y):
            return x, y
        nx, ny = min((nearest_on(a, b, x, y) for a, b in zip(poly, poly[1:] + poly[:1])),
                     key=lambda p: math.hypot(p[0] - x, p[1] - y))
        return min(max(nx, 80), self.w - 80), ny

    def random_spot(self):
        poly = self.pasture
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        while True:
            x, y = random.uniform(max(80, min(xs)), min(self.w - 80, max(xs))), random.uniform(min(ys), max(ys))
            if inside(poly, x, y):
                return x, y

    def menu(self, e):
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="Quit", command=self.quit, underline=0)
        m.tk_popup(e.x_root, e.y_root)

    # --- the loop ---
    def tick(self):
        now = time.monotonic()
        dt, self.last = min(now - self.last, 1.0), now  # cap: time asleep doesn't count here
        for s in self.flock:
            s.tick(dt)
        self.ticks += 1
        order = sorted(self.flock, key=lambda s: (not s.held, -s.y))  # a carried sheep goes over everything  # nearest first: lower on screen = nearer = on top
        if order != self.order or self.ticks % 5 == 0:  # restack the moment two sheep pass, and now and then
            self.order = order  # anyway to stay under app windows (a click raises a sheep)
            # The farthest goes to the bottom, then each nearer sheep is slotted directly above the one behind it.
            # No move ever puts a near sheep behind a far one, not even for the moment between two calls (Windows
            # may draw in between, and a sheep would flash behind another).
            user32.SetWindowPos(order[-1].hwnd, HWND_BOTTOM, 0, 0, 0, 0, KEEP_POS)
            for near, behind in reversed(list(zip(order, order[1:]))):
                above = user32.GetWindow(behind.hwnd, 3)  # GW_HWNDPREV: the window just above
                if above != near.hwnd:
                    user32.SetWindowPos(near.hwnd, above or 0, 0, 0, 0, 0, KEEP_POS)  # 0 = HWND_TOP
        self.root.after(TICK_MS, self.tick)

    def quit(self):
        original = self.state.get("original_wallpaper")
        if original is not None and os.path.normcase(get_wallpaper()) == os.path.normcase(WALLPAPER):
            set_wallpaper(original)  # only if the user didn't pick a new wallpaper meanwhile
        self.root.destroy()


def main():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    mutex = kernel32.CreateMutexW(None, False, "SheepBuddyInstance")  # noqa: F841 - held until exit
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS: one farm at a time
        return
    try:  # map 1:1 to real pixels on scaled (125%+) displays instead of letting Windows blur them
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    Farm(root)
    root.mainloop()


if __name__ == "__main__":
    main()
