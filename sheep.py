"""Sheep Buddy: a little flock of sheep living on your Windows desktop.

Run: pythonw sheep.py
- The meadow becomes your wallpaper and a flock of rams, ewes and lambs lives on it, under your windows.
- Click a sheep to say hello; right-click one to quit (your old wallpaper comes back).
"""
import ctypes
import json
import math
import os
import random
import time
import tkinter as tk

user32 = ctypes.windll.user32
HWND_BOTTOM, KEEP_POS = 1, 0x0001 | 0x0002 | 0x0010  # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
KEY = "#ff00ff"  # window colour made fully transparent
HOME = os.environ.get("SHEEPBUDDY_HOME") or os.path.join(os.environ["APPDATA"], "SheepBuddy")
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
WALLPAPER = os.path.join(ASSETS, "farm.png")

FLOCK = {"ram": 2, "ewe": 3, "lamb": 3}
PASTURE_TOP = 0.68  # sheep keep their feet below this line (fraction of screen height): the open meadow
SPEED = {"ram": 28, "ewe": 28, "lamb": 38}  # px per second at a walk
STRIDE = {"ram": 7.5, "ewe": 12, "lamb": 6}  # px walked per walk frame, so hooves don't slide over the grass
# What each kind does when it's free, and how often (weights). Each routine is a Sheep method.
ROUTINES = {
    "ram": {"graze": 40, "stand": 12, "wander": 18, "lie": 6, "lookback": 5, "shake": 4, "buck": 3, "butt": 3,
            "front": 4},
    "ewe": {"graze": 45, "stand": 12, "wander": 20, "shake": 5, "scratch": 6, "front": 5},
    "lamb": {"stand": 14, "wander": 14, "lie": 16, "frolic": 18, "follow": 16, "front": 5},
}
TICK_MS = 50


def load_frames():
    """{(kind, pose, frame, direction): image} for every file in assets/sheep/ (built by tools/prep_assets.py)."""
    frames = {}
    for f in os.listdir(os.path.join(ASSETS, "sheep")):
        kind, pose, i, d = f[:-4].split("_")
        frames[(kind, pose, int(i), int(d))] = tk.PhotoImage(file=os.path.join(ASSETS, "sheep", f))
    return frames


# ---------- Windows plumbing ----------

def pin_to_desktop(top):
    """Owned by the desktop (Progman) = always just above the wallpaper, so it survives Win+D."""
    top.update_idletasks()
    hwnd = user32.GetAncestor(top.winfo_id(), 2)  # GA_ROOT: Tk's outer window, not the inner widget
    set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
    set_long(hwnd, -8, user32.FindWindowW("Progman", None))  # GWL_HWNDPARENT sets the owner
    return hwnd


def work_area():
    import ctypes.wintypes as wt
    r = wt.RECT()
    user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA: screen minus taskbar
    return r.left, r.top, r.right, r.bottom


def get_wallpaper():
    buf = ctypes.create_unicode_buffer(520)
    user32.SystemParametersInfoW(0x73, 520, buf, 0)  # SPI_GETDESKWALLPAPER
    return buf.value


def set_wallpaper(path):
    user32.SystemParametersInfoW(0x14, 0, path, 3)  # SPI_SETDESKWALLPAPER, save + broadcast


# ---------- the flock: canvas items on one transparent desktop layer ----------

def step(pose, t=0.0, frame=0, fps=0.0, move=None, speed=0.0, hop=0.0, shake=0.0):
    """One beat of a routine: show `pose` for `t` seconds (or until `move` (x, y) is reached at `speed`),
    cycling frames at `fps`, jumping `hop` px high along the way, jittering `shake` px side to side."""
    return {"pose": pose, "t": t, "frame": frame, "fps": fps, "move": move, "speed": speed, "hop": hop, "shake": shake}


class Sheep:
    """One sheep, anchored at its feet (x, y). Runs a queue of steps; when it empties, picks a new routine."""

    def __init__(self, farm, kind):
        self.farm, self.kind = farm, kind
        self.x, self.y = farm.random_spot()
        self.dir = random.choice((1, -1))
        self.count = {p: n for (k, p), n in farm.counts.items() if k == kind}  # frames per pose
        self.steps, self.now = [step("stand", random.uniform(0.5, 4))], None
        self.elapsed, self.travel, self.span = 0.0, 0.0, 1.0
        self.shown = farm.frames[(kind, "stand", 0, 1)]
        self.item = farm.canvas.create_image(self.x, self.y, image=self.shown, anchor="s")
        self.placed = None
        farm.canvas.tag_bind(self.item, "<Button-1>", lambda e: self.poke())
        farm.canvas.tag_bind(self.item, "<Button-3>", farm.menu)

    # --- the step queue ---
    def tick(self, dt):
        if self.now is None:
            if not self.steps:
                self.choose()
            self.start(self.steps.pop(0))
        st = self.now
        self.elapsed += dt
        if st["move"]:
            x, y = self.x, self.y
            done = self.step_to(*st["move"], st["speed"] * dt)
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
                    st = step("front", 0.2)
        self.now, self.elapsed = st, 0.0
        if st["move"]:
            self.span = max(0.1, math.hypot(st["move"][0] - self.x, st["move"][1] - self.y) / st["speed"])

    def draw(self, st):
        pose = st["pose"]
        n = self.count[pose]
        if pose == "walk":  # frames follow the ground covered, so hooves don't slide
            frame = int(self.travel / STRIDE[self.kind]) % n
        elif st["fps"]:
            frame = int(self.elapsed * st["fps"]) % n
        else:
            frame = st["frame"] % n
        ox = oy = 0
        if st["hop"]:
            k = min(1.0, self.elapsed / (self.span if st["move"] else st["t"] or 1))
            oy = -st["hop"] * math.sin(math.pi * k)
        if st["shake"]:
            ox = st["shake"] * (1 if int(self.elapsed * 14) % 2 else -1)
        image = self.farm.frames[(self.kind, pose, frame, self.dir)]
        if image is not self.shown:  # Tk calls are the expensive part: skip them when nothing changed
            self.shown = image
            self.farm.canvas.itemconfigure(self.item, image=image)
        pos = (round(self.x + ox), round(self.y + oy))
        if pos != self.placed:
            self.placed = pos
            self.farm.canvas.coords(self.item, *pos)

    # --- routines: what a free sheep does next ---
    def choose(self):
        routines = ROUTINES[self.kind]
        getattr(self, random.choices(list(routines), list(routines.values()))[0])()

    def near(self, dx, dy):
        return self.farm.clamp(self.x + random.uniform(-dx, dx), self.y + random.uniform(-dy, dy))

    def stand(self):
        self.steps.append(step("stand", random.uniform(2, 6)))

    def graze(self):
        """Nibble in bouts, now and then lifting the head to chew, or shuffling a step to fresh grass."""
        for _ in range(random.randint(2, 4)):
            self.steps.append(step("graze", random.uniform(2.5, 6), frame=random.randrange(self.count["graze"])))
            r = random.random()
            if r < 0.35:
                self.steps.append(step("stand", random.uniform(1, 2.5)))
            elif r < 0.6:
                target = self.farm.clamp(self.x + self.dir * random.uniform(10, 25), self.y + random.uniform(-4, 4))
                self.steps.append(step("walk", move=target, speed=SPEED[self.kind] * 0.6))

    def wander(self):
        self.steps += [step("walk", move=self.near(170, 45), speed=SPEED[self.kind] * random.uniform(0.8, 1.2)),
                       step("stand", random.uniform(0.5, 2))]

    def lie(self):
        self.steps += [step("stand", 0.6), step("lie", random.uniform(25, 70)), step("stand", 1)]

    def front(self):
        self.steps += [step("front", random.uniform(1.5, 3)), step("stand", 1)]

    def lookback(self):
        self.steps += [step("lookback", random.uniform(1.2, 2.5)), step("stand", 1)]

    def shake(self):
        self.steps += [step("shake", 0.9, shake=2), step("stand", 1.5)]

    def scratch(self):
        self.steps += [step("scratch", random.uniform(1.2, 2.2), shake=1), step("stand", 1)]

    def buck(self):
        """A happy kick-up on the spot, sometimes twice."""
        for _ in range(random.randint(1, 2)):
            self.steps += [step("buck", 0.5, hop=12), step("stand", 0.4)]
        self.steps.append(step("stand", 1.5))

    def butt(self):
        """Head down, a short charge at nothing in particular."""
        target = self.farm.clamp(self.x + self.dir * random.uniform(50, 90), self.y)
        self.steps += [step("stand", 0.5), step("butt", move=target, speed=140), step("stand", 2)]

    def frolic(self):
        """Lambs: a fit of hops this way and that."""
        x, y, d = self.x, self.y, self.dir
        for i in range(random.randint(3, 7)):
            if random.random() < 0.3:
                d = -d
            x, y = self.farm.clamp(x + d * random.uniform(35, 60), y + random.uniform(-12, 12))
            self.steps.append(step("hop", frame=i, move=(x, y), speed=120, hop=random.uniform(10, 20)))
        self.steps.append(step("stand", 1.5))

    def follow(self):
        """Lambs: trot after a ewe and stand by her."""
        ewes = [s for s in self.farm.flock if s.kind == "ewe"]
        if not ewes:
            return self.wander()
        mum = min(ewes, key=lambda s: math.hypot(s.x - self.x, s.y - self.y) + random.uniform(0, 300))
        target = self.farm.clamp(mum.x - mum.dir * random.uniform(30, 60), mum.y + random.uniform(-6, 10))
        self.steps += [step("walk", move=target, speed=SPEED["lamb"] * 1.3), step("stand", random.uniform(2, 5))]

    def poke(self):
        """Clicked: a lamb skips, a grown sheep stops and looks at you."""
        self.farm.bubble(self.x, self.y - self.shown.height() - 10, "Baa!", 1500)
        self.steps = [step("hop", 0.5, hop=16) if self.kind == "lamb" else step("front", 2.5), step("stand", 1)]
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
        self.w, self.h = r - l, b - t
        top = tk.Toplevel(root)  # one transparent layer over the whole desktop holds the flock
        top.title("Farm")
        top.overrideredirect(True)
        top.attributes("-transparentcolor", KEY)
        top.geometry(f"{self.w}x{self.h}+{l}+{t}")
        self.canvas = tk.Canvas(top, width=self.w, height=self.h, bg=KEY, highlightthickness=0)
        self.canvas.pack()
        self.hwnd = pin_to_desktop(top)

        self.frames = load_frames()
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

    # --- geometry helpers ---
    def clamp(self, x, y):
        top = PASTURE_TOP * self.screen[1] - self.area[1]
        return min(max(x, 60), self.w - 60), min(max(y, top), self.h - 6)

    def random_spot(self):
        return self.clamp(random.uniform(0, self.w), random.uniform(0, self.h))

    def bubble(self, x, y, text, ms):
        c = self.canvas
        t = c.create_text(x, y, text=text, font=("Segoe UI", 9, "bold"), fill="#2a2018")
        x0, y0, x1, y1 = c.bbox(t)
        r = c.create_rectangle(x0 - 5, y0 - 2, x1 + 5, y1 + 2, fill="#fbf6ea", outline="#2a2018")
        c.tag_raise(t)
        self.root.after(ms, lambda: (c.delete(t), c.delete(r)))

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
        if self.ticks % 5 == 0:  # stay under app windows (a click raises the layer; this puts it back)
            user32.SetWindowPos(self.hwnd, HWND_BOTTOM, 0, 0, 0, 0, KEEP_POS)
        if self.ticks % 10 == 0:  # paint back to front: lower on screen = nearer = on top
            order = [s.item for s in sorted(self.flock, key=lambda s: s.y)]
            if order != self.order:  # restack only from the first sheep whose place in the order changed
                first = next((i for i, (a, b) in enumerate(zip(order, self.order)) if a != b), len(self.order))
                self.order = order
                for item in order[first:]:  # each raise repaints that sprite, so touch as few as possible
                    self.canvas.tag_raise(item)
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
