"""Sheep Buddy: pixel-art sheep living on a farm on your Windows desktop.

Run: pythonw sheep.py
Sheep: click for "Baa!", drag to move, right-click for needs / Shear / Quit.
Trough and feeder: click to refill, right-click for "Get a new sheep".
"""
import ctypes
import ctypes.wintypes as wt
import json
import math
import os
import random
import time
import tkinter as tk

import art

user32 = ctypes.windll.user32
HWND_BOTTOM, NOSIZE_NOACTIVATE = 1, 0x0001 | 0x0010
KEY = "#ff00ff"  # window color made fully transparent
HOME = os.environ.get("SHEEPBUDDY_HOME") or os.path.join(os.environ["APPDATA"], "SheepBuddy")

# Needs run 0-100 and only change while the app runs (rates are per second).
HOUR = 3600
WATER_DRAIN, FOOD_DRAIN, WOOL_GROW = 100 / (4 * HOUR), 100 / (6 * HOUR), 100 / (24 * HOUR)
SICK_AFTER, LEAVE_AFTER = 4 * HOUR, 24 * HOUR  # time spent with water or food at 0
LOW, GAIN, USE = 40, 60, 20  # go eat/drink below LOW; one drink/meal gives GAIN and takes USE from the stock
SPEED = 60  # px per second


# ---------- needs: pure logic, tested in test_sheep.py ----------

def new_sheep(x=None, y=None):
    return {"x": x, "y": y, "water": 100.0, "food": 100.0, "wool": 0.0, "neglect": 0.0}


def update_needs(s, dt, grazing=False):
    s["water"] = max(0.0, s["water"] - WATER_DRAIN * dt)
    s["food"] = max(0.0, s["food"] - FOOD_DRAIN * dt * (0.5 if grazing else 1))
    s["wool"] = min(100.0, s["wool"] + WOOL_GROW * dt)
    if s["water"] == 0 or s["food"] == 0:
        s["neglect"] += dt
    elif s["water"] > 50 and s["food"] > 50:
        s["neglect"] = 0.0


def status(s):
    if s["neglect"] >= LEAVE_AFTER:
        return "leaving"
    return "sick" if s["neglect"] >= SICK_AFTER else "ok"


def complaint(s):
    if status(s) == "sick":
        return "I feel sick..."
    if s["water"] < LOW:
        return "Thirsty!"
    if s["food"] < LOW:
        return "Hungry!"
    return "Too woolly!" if s["wool"] >= 100 else ""


def consume(s, need, stock):
    """One drink/meal from a trough/feeder level. Returns the new level."""
    take = min(USE, stock)
    s[need] = min(100.0, s[need] + GAIN * take / USE)
    return stock - take


# ---------- Windows plumbing ----------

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


# ---------- things on the desktop ----------

class Thing:
    """A borderless, desktop-pinned window showing one sprite, with a speech bubble above it."""

    def __init__(self, farm, title, w, h):
        self.farm, self.w, self.h = farm, w, h
        self.top = top = tk.Toplevel(farm.root)
        top.title(title)
        top.overrideredirect(True)
        top.attributes("-transparentcolor", KEY)
        top.config(bg=KEY)
        self.canvas = c = tk.Canvas(top, width=w, height=h, bg=KEY, highlightthickness=0)
        c.pack()
        self.sprite = c.create_image(0, h, anchor="sw")
        self.bubble = [c.create_rectangle(2, 1, w - 3, 19, fill="white", outline="black"),
                       c.create_text(w // 2, 10, font=("Segoe UI", 8, "bold"))]
        self.hide_job = None
        self.say("")
        self.hwnd = pin_to_desktop(top)

    def say(self, text, ms=1500):
        if self.hide_job:
            self.top.after_cancel(self.hide_job)
            self.hide_job = None
        for item in self.bubble:
            self.canvas.itemconfigure(item, state="normal" if text else "hidden")
        self.canvas.itemconfigure(self.bubble[1], text=text)
        if text:
            self.hide_job = self.top.after(ms, self.say, "")

    def popup(self, e, items):
        menu = tk.Menu(self.top, tearoff=0)
        for label, command in items:
            if label == "-":
                menu.add_separator()
            else:  # underline=0 makes the first letter a keyboard shortcut (the driver uses it)
                menu.add_command(label=label, command=command, underline=0 if command else -1,
                                 state="normal" if command else "disabled")
        menu.tk_popup(e.x_root, e.y_root)


class Stock(Thing):
    """Water trough or hay feeder. Click to refill."""

    def __init__(self, farm, key, title, images):
        w, h = images[0].width(), images[0].height()
        self.W, self.H = w, h + 22  # room for the bubble on top
        super().__init__(farm, title, self.W, self.H)
        self.key, self.images = key, images
        fx, fy = art.LAYOUT[key]
        self.x, self.y = fx * farm.screen[0] - w / 2, fy * farm.screen[1] - 22 - h / 2  # centered on its mud patch
        self.cx, self.bottom = self.x + self.W / 2, self.y + self.H
        self.refresh()
        self.canvas.bind("<Button-1>", self.refill)
        self.canvas.bind("<Button-3>", lambda e: self.popup(e, [
            ("Get a new sheep", farm.add_sheep), ("-", None), ("Quit", farm.quit)]))

    def refresh(self):
        level = self.farm.state[self.key]
        self.canvas.itemconfigure(self.sprite, image=self.images[0 if level <= 0 else 1 if level <= 50 else 2])

    def refill(self, _e=None):
        self.farm.state[self.key] = 100
        self.refresh()
        self.say("Filled!")


class Sheep(Thing):
    W, H = art.SHEEP_W * art.SCALE, art.SHEEP_H * art.SCALE + 22  # sprite + bubble

    def __init__(self, farm, s):
        super().__init__(farm, "Sheep", self.W, self.H)
        self.s = s
        if s["x"] is None:
            s["x"], s["y"] = farm.random_spot(self.W, self.H)
        self.dir, self.mode, self.timer, self.action, self.target = random.choice((1, -1)), "idle", 1.0, None, None
        self.anim, self.nag, self.moved = 0.0, random.uniform(10, 30), False
        c = self.canvas
        c.bind("<ButtonPress-1>", self.press)
        c.bind("<B1-Motion>", self.drag)
        c.bind("<ButtonRelease-1>", self.release)
        c.bind("<Button-3>", self.menu)

    @property
    def x(self):
        return self.s["x"]

    @property
    def y(self):
        return self.s["y"]

    @property
    def bottom(self):
        return self.s["y"] + self.H

    def tick(self, dt):
        s = self.s
        update_needs(s, dt, self.mode == "graze")
        if self.mode == "held":
            return self.show("held")
        st = status(s)
        if st == "leaving" and self.mode != "leave":
            self.leave()
        speed = SPEED * (0.5 if st == "sick" or s["wool"] >= 100 else 1)
        if self.mode in ("walk", "leave"):
            if self.step(speed * dt):
                if self.mode == "leave":
                    return self.farm.remove(self)
                if self.action:
                    self.mode, self.timer = self.action, 3.0
                else:
                    self.choose()
        else:
            self.timer -= dt
            if self.timer <= 0:
                if self.mode in ("drink", "eat"):
                    self.finish()
                self.choose()
        self.nag -= dt
        if self.nag <= 0:
            self.nag = random.uniform(20, 40)
            self.say(complaint(s), 2500)
        self.anim += dt
        if self.mode in ("walk", "leave"):
            self.show("walk", int(self.anim * 6) % 4)
        elif self.mode == "idle" and st == "sick":
            self.show("sick")
        elif self.mode in ("graze", "drink", "eat"):
            self.show("graze", int(self.anim * 2) % 2)  # chewing
        else:
            self.show("blink" if self.anim % 4 < 0.15 else "idle")

    def show(self, pose, frame=0):
        wool = self.s["wool"]
        stage = 0 if wool < 33 else 1 if wool < 66 else 2
        self.canvas.itemconfigure(self.sprite, image=self.farm.frames[(pose, frame, self.dir, stage)])

    def step(self, dist):
        """Walk toward the target; True once there."""
        dx, dy = self.target[0] - self.s["x"], self.target[1] - self.s["y"]
        d = math.hypot(dx, dy)
        if abs(dx) > 1:
            self.dir = 1 if dx > 0 else -1
        if d <= dist:
            self.s["x"], self.s["y"] = self.target
            return True
        self.s["x"] += dx / d * dist
        self.s["y"] += dy / d * dist
        return False

    def choose(self):
        s, f = self.s, self.farm
        self.action = None
        if s["water"] < LOW and f.state["trough"] > 0:
            self.go_to(f.trough, "drink")
        elif s["food"] < LOW and f.state["feeder"] > 0:
            self.go_to(f.feeder, "eat")
        elif status(s) == "sick" and random.random() < 0.6:
            self.mode, self.timer = "idle", random.uniform(5, 10)
        elif random.random() < 0.35:
            self.mode, self.timer = "graze", random.uniform(4, 10)
        elif random.random() < 0.2:
            self.mode, self.timer = "idle", random.uniform(2, 5)
        else:
            self.mode, self.target = "walk", f.random_spot(self.W, self.H)

    def go_to(self, stock, action):
        self.mode, self.action = "walk", action
        self.target = (stock.cx - self.W / 2 + random.uniform(-15, 15), stock.bottom - self.H + 10)

    def finish(self):
        drink = self.mode == "drink"
        stock = self.farm.trough if drink else self.farm.feeder
        self.farm.state[stock.key] = consume(self.s, "water" if drink else "food", self.farm.state[stock.key])
        stock.refresh()
        self.say("Ahh!" if drink else "Yum!")

    def leave(self):
        sw = self.farm.screen[0]
        self.mode, self.action = "leave", None
        self.target = (-self.W - 10 if self.s["x"] < sw / 2 else sw + 10, self.s["y"])
        self.say("Bye...", 4000)

    def shear(self):
        self.s["wool"] = 0.0
        self.farm.state["wool_total"] += 1
        self.say("Snip!")

    def menu(self, e):
        s, f = self.s, self.farm
        self.popup(e, [
            (f"Water {s['water']:.0f}%", None), (f"Food {s['food']:.0f}%", None), (f"Wool {s['wool']:.0f}%", None),
            ("-", None),
            ("Shear", self.shear) if s["wool"] >= 50 else ("Shear (wool not grown yet)", None),
            (f"Wool sheared: {f.state['wool_total']}", None),
            ("-", None), ("Quit", f.quit)])

    def press(self, e):
        self.grab, self.start, self.moved = (e.x, e.y), (e.x_root, e.y_root), False

    def drag(self, e):
        if not self.moved and abs(e.x_root - self.start[0]) + abs(e.y_root - self.start[1]) <= 3:
            return  # a click with a jittery hand, not a drag
        self.moved, self.mode = True, "held"
        self.s["x"], self.s["y"] = e.x_root - self.grab[0], e.y_root - self.grab[1]

    def release(self, _e):
        if not self.moved:
            return self.say("Baa!")
        l, t, r, b = self.farm.area
        self.s["x"] = min(max(self.s["x"], l), r - self.W)
        self.s["y"] = min(max(self.s["y"], self.farm.pasture_top(self.H)), b - self.H)  # no sheep in the sky
        self.choose()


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

        os.makedirs(HOME, exist_ok=True)  # first run: %APPDATA%\SheepBuddy doesn't exist yet
        self.farm_png = os.path.join(HOME, "farm.png")
        key = f"{self.screen} {self.area[3]} {os.path.getmtime(art.__file__)}"  # redraw only when these change
        try:
            with open(self.farm_png + ".key", encoding="utf-8") as f:
                cached = f.read() == key and os.path.exists(self.farm_png)
        except OSError:
            cached = False
        if not cached:
            art.draw_farm(*self.screen, self.area[3], self.farm_png)
            with open(self.farm_png + ".key", "w", encoding="utf-8") as f:
                f.write(key)
        current = get_wallpaper()
        if os.path.normcase(current) != os.path.normcase(self.farm_png):  # after a crash it's already the farm
            self.state["original_wallpaper"] = current
        set_wallpaper(self.farm_png)

        self.frames = art.sheep_frames()
        self.trough = Stock(self, "trough", "Water trough", art.trough_images())
        self.feeder = Stock(self, "feeder", "Hay feeder", art.feeder_images())
        self.sheep = [Sheep(self, s) for s in self.state["sheep"]]
        self.last = self.saved = time.monotonic()
        self.tick()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                state = json.load(f)
            if isinstance(state.get("sheep"), list):
                return {"trough": 100, "feeder": 100, "wool_total": 0, "original_wallpaper": None, **state}
        except (OSError, ValueError, AttributeError):
            pass  # missing or corrupt: start a fresh farm
        return {"sheep": [new_sheep()], "trough": 100, "feeder": 100, "wool_total": 0, "original_wallpaper": None}

    def save(self):
        os.makedirs(HOME, exist_ok=True)
        with open(self.path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=1)
        os.replace(self.path + ".tmp", self.path)  # never leave a half-written state.json

    def pasture_top(self, h):
        """Highest window y that keeps a sprite's feet in the meadow, below the hill."""
        return max(self.area[1], art.PASTURE_TOP * self.screen[1] - h * 0.8)

    def random_spot(self, w, h):
        l, t, r, b = self.area
        return random.uniform(l + 10, r - w - 10), random.uniform(self.pasture_top(h), b - h - 5)

    def add_sheep(self):
        s = new_sheep()
        self.state["sheep"].append(s)
        sheep = Sheep(self, s)
        self.sheep.append(sheep)
        sheep.say("Hello!", 2500)

    def remove(self, sheep):
        sheep.top.destroy()
        self.sheep.remove(sheep)
        self.state["sheep"] = [s for s in self.state["sheep"] if s is not sheep.s]

    def tick(self):
        now = time.monotonic()
        dt, self.last = min(now - self.last, 1.0), now  # cap: time asleep or off doesn't count
        for sheep in list(self.sheep):
            sheep.tick(dt)
        # Move + keep under app windows in one call. Not Tk's geometry(): Tk applies that at idle time, and
        # this SetWindowPos makes Tk re-read the old position first, so the move never happened.
        # The lowest-standing thing is pushed to the bottom first, so it ends up drawn in front.
        for thing in sorted(self.sheep + [self.trough, self.feeder], key=lambda t: -t.bottom):
            user32.SetWindowPos(thing.hwnd, HWND_BOTTOM, int(thing.x), int(thing.y), 0, 0, NOSIZE_NOACTIVATE)
        if now - self.saved > 60:
            self.save()
            self.saved = now
        self.root.after(30, self.tick)

    def quit(self):
        self.save()
        original = self.state.get("original_wallpaper")
        if original is not None and os.path.normcase(get_wallpaper()) == os.path.normcase(self.farm_png):
            set_wallpaper(original)  # only if the user didn't pick a new wallpaper meanwhile
        self.root.destroy()


def main():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    mutex = kernel32.CreateMutexW(None, False, "SheepBuddyInstance")  # noqa: F841 - held until exit
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS: one farm at a time
        return
    try:  # keep pixels crisp on scaled (125%+) displays instead of letting Windows blur them
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    Farm(root)
    root.mainloop()


if __name__ == "__main__":
    main()
