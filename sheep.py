"""Sheep Buddy: a little Highland sheep farm living on your Windows desktop.

Run: pythonw sheep.py
- Click the farm sign to shear every sheep whose fleece is ready (sparkle above it). Fleeces sell for coins.
- Click a trough or hay rack to refill it (water is free, hay costs coins).
- Right-click the sign, a trough or a rack for the shop: ewes, rams, sheepdogs, bigger and extra troughs/racks,
  and dogs that refill everything themselves.
- Ewes have lambs while there's a ram, enough food and water, and room on the farm.
- Hungry or thirsty sheep get sick, and sick sheep run away, unless a dog catches them.
"""
import ctypes
import json
import math
import os
import random
import time
import tkinter as tk

import art

user32 = ctypes.windll.user32
HWND_BOTTOM, KEEP_POS = 1, 0x0001 | 0x0002 | 0x0010  # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
KEY = "#ff00ff"  # window colour made fully transparent
HOME = os.environ.get("SHEEPBUDDY_HOME") or os.path.join(os.environ["APPDATA"], "SheepBuddy")

# ---------- tuning: every rate is per second of running time ----------
HOUR = 3600
WATER_DRAIN, FOOD_DRAIN = 100 / (4 * HOUR), 100 / (6 * HOUR)
WOOL_GROW = 100 / (6 * HOUR)  # an adult grows a full fleece in 6h
LAMB_GROWS = 12 * HOUR  # lamb -> adult
BREED_EVERY = 10 * HOUR  # a well-fed ewe with a ram on the farm has a lamb about this often
SICK_AFTER, LEAVE_AFTER = 3 * HOUR, 12 * HOUR  # time spent with water or food at 0
LOW, GAIN, USE = 40, 60, 20  # go eat/drink below LOW; one drink/meal gives GAIN and takes USE from the stock
MAX_SHEEP = 50
OFFLINE_CAP = 8 * HOUR  # time away that still counts, gently
FLEECE_PRICE = 10  # coins per fleece
BLACK_FLEECE_PRICE = 20  # black wool is rarer and fetches more
BLACK_CHANCE = 0.1  # a lamb comes out black this often (half the time if its mother is black)
HAY_PRICE = 1  # coins per 10 units of hay
STOCK_SIZE = 200  # units per trough/rack size step
PRICES = {"ewe": 60, "ram": 100, "dog": 150, "auto_refill": 250, "extra": 120}
SELL = {"ram": 60, "ewe": 40, "lamb": 25}
GRASS_REGROW = 100 / (4 * HOUR)  # the meadow grows back from bare to lush in 4h...
GRASS_EATEN = 100 / (20 * HOUR)  # ...and each grazing sheep eats this much of it: about 9 sheep live off grass alone
GRAZE_FEED = 100 / (2.4 * HOUR)  # food a grazing sheep gains while there's grass
UPGRADE_PRICE = 80  # times the current size, for a bigger trough or rack
SPEED, DOG_SPEED = 40, 120  # px per second
TICK_MS = 50  # 20 frames a second is plenty for pixel art, and keeps the CPU quiet


# ---------- farm logic: pure functions, tested in test_sheep.py ----------

def new_sheep(sex="ewe", age=LAMB_GROWS, x=None, y=None, black=False):
    return {"sex": sex, "age": age, "x": x, "y": y, "water": 100.0, "food": 100.0, "wool": 0.0, "neglect": 0.0,
            "black": black}


def newborn(mother, rnd=random):
    """A lamb for this ewe: either sex, and now and then black (more likely from a black mother)."""
    black = rnd.random() < (0.5 if mother.get("black") else BLACK_CHANCE)
    return new_sheep(rnd.choice(("ewe", "ram")), 0.0, mother["x"], mother["y"], black)


def fleece_price(s):
    return BLACK_FLEECE_PRICE if s.get("black") else FLEECE_PRICE


def is_lamb(s):
    return s["age"] < LAMB_GROWS


def update_needs(s, dt, grazing=False, grass=True):
    s["age"] += dt
    s["water"] = max(0.0, s["water"] - WATER_DRAIN * dt)
    if grazing and grass:  # a sheep grazing a meadow that still has grass feeds itself
        s["food"] = min(100.0, s["food"] + GRAZE_FEED * dt)
    else:
        s["food"] = max(0.0, s["food"] - FOOD_DRAIN * dt)
    if not is_lamb(s):
        s["wool"] = min(100.0, s["wool"] + WOOL_GROW * dt)
    if s["water"] == 0 or s["food"] == 0:
        s["neglect"] += dt
    elif s["water"] > 50 and s["food"] > 50:
        s["neglect"] = 0.0


def status(s):
    if s["neglect"] >= LEAVE_AFTER:
        return "leaving"
    return "sick" if s["neglect"] >= SICK_AFTER else "ok"


def consume(s, need, stock):
    """One drink/meal from a trough/rack level. Returns the new level."""
    take = min(USE, stock)
    s[need] = min(100.0, s[need] + GAIN * take / USE)
    return stock - take


def grass_after(grass, grazers, dt):
    """The meadow: regrows on its own, eaten down by every grazing sheep."""
    return min(100.0, max(0.0, grass + (GRASS_REGROW - grazers * GRASS_EATEN) * dt))


def sale_pick(state, kind):
    """Which sheep goes when you sell one: a ram, the oldest ewe, or the youngest lamb."""
    if kind == "lamb":
        lambs = [s for s in state["sheep"] if is_lamb(s)]
        return min(lambs, key=lambda s: s["age"]) if lambs else None
    adults = [s for s in state["sheep"] if s["sex"] == kind and not is_lamb(s)]
    return max(adults, key=lambda s: s["age"]) if adults else None


def has_ram(state):
    return any(s["sex"] == "ram" and not is_lamb(s) for s in state["sheep"])


def breed_chance(s, dt, state):
    """Chance this sheep has a lamb in the next dt seconds."""
    if s["sex"] != "ewe" or is_lamb(s) or s["food"] < 60 or s["water"] < 60 or status(s) != "ok":
        return 0.0
    if len(state["sheep"]) >= MAX_SHEEP or not has_ram(state):
        return 0.0
    return 1 - math.exp(-dt / BREED_EVERY)


def hay_cost(level, capacity):
    return math.ceil((capacity - level) / 10) * HAY_PRICE


def capacity(stock):
    return STOCK_SIZE * stock["size"]


def catch_up(state, seconds, rnd=random):
    """Time the farm was closed: wool grows and lambs arrive, but needs never drop below 50, so nobody
    gets sick or leaves while you couldn't look after them. Returns how many lambs were born."""
    seconds = min(max(0.0, seconds), OFFLINE_CAP)
    state["grass"] = grass_after(state.get("grass", 100.0), 0, seconds)  # nobody grazed while you were away
    born = 0
    for s in list(state["sheep"]):
        s["age"] += seconds
        if not is_lamb(s):
            s["wool"] = min(100.0, s["wool"] + WOOL_GROW * seconds)
        s["water"] = max(min(s["water"], 50.0), s["water"] - WATER_DRAIN * seconds)
        s["food"] = max(min(s["food"], 50.0), s["food"] - FOOD_DRAIN * seconds)
    for s in list(state["sheep"]):
        if s["sex"] == "ewe" and not is_lamb(s) and has_ram(state) and len(state["sheep"]) < MAX_SHEEP \
                and rnd.random() < 1 - math.exp(-seconds / BREED_EVERY):
            state["sheep"].append(newborn(s, rnd))
            born += 1
    return born


def fresh_state():
    return {"sheep": [new_sheep("ewe") for _ in range(4)] + [new_sheep("ram")], "dogs": 0,
            "troughs": [{"level": STOCK_SIZE, "size": 1}], "racks": [{"level": STOCK_SIZE, "size": 1}],
            "coins": 60, "wool_total": 0, "auto_refill": False, "grass": 100.0, "original_wallpaper": None,
            "saved_at": time.time()}


def migrate(state):
    """Bring a save from the one-sheep version (v2/v3) up to the farm format."""
    if "troughs" in state:
        state.setdefault("grass", 100.0)  # farms saved before the meadow had grass
        return state
    new = fresh_state()
    old = [s for s in state.get("sheep", []) if isinstance(s, dict)]
    if old:
        new["sheep"] = [dict(new_sheep("ewe"), wool=s.get("wool", 0.0)) for s in old] + [new_sheep("ram")]
    new["troughs"][0]["level"] = min(STOCK_SIZE, 2 * state.get("trough", 100))
    new["racks"][0]["level"] = min(STOCK_SIZE, 2 * state.get("feeder", 100))
    new["wool_total"] = state.get("wool_total", 0)
    new["original_wallpaper"] = state.get("original_wallpaper")
    return new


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


# ---------- things on the farm: canvas items on one transparent desktop layer ----------

class Sprite:
    """One image on the farm layer, anchored at its feet (x, y)."""

    def __init__(self, farm, x, y, image):
        self.farm, self.x, self.y = farm, x, y
        self.item = farm.canvas.create_image(x, y, image=image, anchor="s")
        self.shown, self.placed = image, (round(x), round(y))

    def show(self, image):
        if image is not self.shown:  # Tk calls are the expensive part: skip them when nothing changed
            self.shown = image
            self.farm.canvas.itemconfigure(self.item, image=image)

    def place(self):
        s = art.SCALE  # snap to the art's pixel grid: crisper, and half as many redraws while walking
        pos = (round(self.x / s) * s, round(self.y / s) * s)
        if pos != self.placed:
            self.placed = pos
            self.farm.canvas.coords(self.item, *pos)

    def say(self, text, ms=1800):
        self.farm.bubble(self.x, self.y - 34, text, ms)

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


class Stock(Sprite):
    """A water trough or hay rack. Click to refill; right-click for the shop."""

    def __init__(self, farm, kind, idx):
        self.kind, self.data = kind, farm.state[kind + "s"][idx]
        super().__init__(farm, *farm.at(*art.SPOTS[kind][idx]), farm.stock_images[kind][2])
        c = farm.canvas
        c.tag_bind(self.item, "<Button-1>", lambda e: self.refill())
        c.tag_bind(self.item, "<Button-3>", farm.shop)
        self.refresh()

    @property
    def need(self):
        return "water" if self.kind == "trough" else "food"

    @property
    def capacity(self):
        return capacity(self.data)

    def refresh(self):
        f = self.data["level"] / self.capacity
        self.show(self.farm.stock_images[self.kind][0 if f <= 0 else 1 if f <= 0.5 else 2])

    def refill_cost(self):
        return 0 if self.kind == "trough" else hay_cost(self.data["level"], self.capacity)

    def refill(self):
        cost = self.refill_cost()
        if cost > self.farm.state["coins"]:
            self.say(f"Hay costs {cost}c")
            return False
        self.farm.state["coins"] -= cost
        self.data["level"] = self.capacity
        self.refresh()
        self.say("Filled!" if not cost else f"Filled! -{cost}c")
        return True

    def drink_spot(self):
        return self.x + random.uniform(-22, 22), self.y + random.uniform(4, 10)


class Sign(Sprite):
    """The farm board: shows the numbers. Click to shear the ready sheep; right-click for the shop."""

    def __init__(self, farm):
        super().__init__(farm, *farm.at(*art.SPOTS["sign"]), farm.frames["sign"])
        c = farm.canvas
        self.text = c.create_text(self.x, self.y - 54, text="", fill="#f5ead2", font=("Segoe UI", 7, "bold"), justify="center")
        self.shown_text = ""
        for item in (self.item, self.text):
            c.tag_bind(item, "<Button-1>", lambda e: farm.shear())
            c.tag_bind(item, "<Button-3>", farm.shop)

    def update(self):
        st, f = self.farm.state, self.farm
        lambs = sum(is_lamb(s) for s in st["sheep"])
        ready = sum(1 for v in f.flock if v.ready())
        water = sum(t["level"] for t in st["troughs"]) * 100 // max(1, sum(capacity(t) for t in st["troughs"]))
        hay = sum(r["level"] for r in st["racks"]) * 100 // max(1, sum(capacity(r) for r in st["racks"]))
        text = (f"{st['coins']} coins · {st['wool_total']} fleeces\n"
                f"{len(st['sheep'])}/{MAX_SHEEP} sheep · {lambs} lambs · {st['dogs']} dogs\n"
                f"grass {st['grass']:.0f}%  water {water}%\n"
                f"hay {hay}%  ready to shear {ready}")
        if text != self.shown_text:
            self.shown_text = text
            self.farm.canvas.itemconfigure(self.text, text=text)

    def shear_spot(self):
        return self.x - 46 + random.uniform(-14, 14), self.y + random.uniform(-6, 6)


class SheepView(Sprite):
    def __init__(self, farm, s):
        if s["x"] is None:
            s["x"], s["y"] = farm.random_spot()
        self.s = s
        self.dir = random.choice((1, -1))
        self.mode, self.timer, self.action, self.target = "idle", random.uniform(0.5, 3), None, None
        self.anim, self.nag, self.escorted, self.sold = random.uniform(0, 5), random.uniform(20, 60), False, False
        super().__init__(farm, s["x"], s["y"], farm.frames[("ewe", True, "stand", 0, 1)])
        self.mark = farm.canvas.create_image(self.x, self.y - 30, image=farm.frames["ready"], state="hidden", tags="mark")
        self.mark_at = None
        farm.canvas.tag_bind(self.item, "<Button-1>", lambda e: self.report())

    # position lives in the saved sheep record
    x = property(lambda self: self.s["x"], lambda self, v: self.s.__setitem__("x", v))
    y = property(lambda self: self.s["y"], lambda self, v: self.s.__setitem__("y", v))

    def ready(self):
        return not is_lamb(self.s) and self.s["wool"] >= 100 and self.mode not in ("to_shear", "leave")

    def report(self):
        s = self.s
        kind = "lamb" if is_lamb(s) else s["sex"]
        self.say(f"{kind}: wool {s['wool']:.0f}% water {s['water']:.0f}% food {s['food']:.0f}%", 2500)

    def tick(self, dt):
        s, f = self.s, self.farm
        update_needs(s, dt, self.mode == "graze", f.state["grass"] > 0)
        st = status(s)
        if st == "leaving" and self.mode != "leave":
            self.leave()
        if random.random() < breed_chance(s, dt, f.state):
            f.add_lamb(self)
        speed = SPEED * (0.5 if st == "sick" else 1) * (2.2 if self.escorted else 1) * (1.15 if is_lamb(s) else 1)
        if self.mode in ("walk", "to_shear", "leave"):
            if self.step_to(*self.target, speed * dt):
                if self.mode == "leave":
                    return f.remove(self)
                if self.mode == "to_shear":
                    self.shear()
                elif self.action:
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
            self.nag = random.uniform(40, 90)
            msg = "I feel sick..." if st == "sick" else "Thirsty!" if s["water"] < LOW else "Hungry!" if s["food"] < LOW else ""
            if msg:
                self.say(msg)
        self.anim += dt
        self.draw(st)

    def draw(self, st):
        s, f = self.s, self.farm
        lamb = is_lamb(s)
        kind = ("blacklamb" if lamb else "black") if s.get("black") else "lamb" if lamb else s["sex"]
        woolly = not lamb and s["wool"] >= 50
        if self.mode in ("walk", "to_shear", "leave"):
            pose, frame = "walk", int(self.anim * 8) % art.POSES["walk"]
        elif self.mode in ("graze", "drink", "eat"):
            pose, frame = "graze", int(self.anim * 1.2) % art.POSES["graze"]  # nibble, lift, nibble
        else:
            pose, frame = ("sick" if st == "sick" else "stand"), 0
        self.show(f.frames[(kind, woolly, pose, frame, self.dir)])
        self.place()
        top = round(self.y) - self.shown.height() - 4  # just above this sprite, however tall the art is
        mark = (round(self.x), top - (int(self.anim * 2) % 2) * 2) if self.ready() else None
        if mark != self.mark_at:  # the ready sparkle bobs above the sheep
            self.mark_at = mark
            if mark:
                f.canvas.coords(self.mark, *mark)
            f.canvas.itemconfigure(self.mark, state="normal" if mark else "hidden")

    def choose(self):
        s, f = self.s, self.farm
        self.action, self.escorted = None, False
        meadow = f.state["grass"] > 15
        trough = f.nearest(f.troughs, self) if s["water"] < LOW else None
        rack = f.nearest(f.racks, self) if s["food"] < LOW and not meadow else None  # hay only once the grass is gone
        if trough:
            self.go(trough.drink_spot(), "drink")
        elif rack:
            self.go(rack.drink_spot(), "eat")
        elif s["food"] < LOW and meadow:
            self.mode, self.timer = "graze", random.uniform(10, 20)
        elif status(s) == "sick" and random.random() < 0.6:
            self.mode, self.timer = "idle", random.uniform(5, 10)
        elif random.random() < 0.6:  # sheep mostly graze...
            self.mode, self.timer = "graze", random.uniform(6, 18)
        elif random.random() < 0.5:  # ...or stand about
            self.mode, self.timer = "idle", random.uniform(3, 8)
        else:  # ...and now and then amble a short way
            x, y = f.clamp(self.x + random.uniform(-110, 110), self.y + random.uniform(-45, 45))
            self.go((x, y))

    def go(self, target, action=None):
        self.mode, self.target, self.action = "walk", target, action

    def finish(self):
        drink = self.mode == "drink"
        stock = self.farm.nearest(self.farm.troughs if drink else self.farm.racks, self, any_level=True)
        if stock:
            stock.data["level"] = consume(self.s, stock.need, stock.data["level"])
            stock.refresh()

    def send_to_shear(self):
        self.mode, self.action, self.target = "to_shear", None, self.farm.sign.shear_spot()

    def shear(self):
        price = fleece_price(self.s)
        self.s["wool"] = 0.0
        self.escorted = False
        self.farm.state["coins"] += price
        self.farm.state["wool_total"] += 1
        self.say(f"+{price}c", 1200)
        self.choose()

    def leave(self, sold=False):
        self.mode, self.action, self.sold = "leave", None, sold
        self.target = (self.farm.w + 60, self.y) if sold else (-60 if self.x < self.farm.w / 2 else self.farm.w + 60, self.y)
        self.say(f"Sold! +{SELL['lamb' if is_lamb(self.s) else self.s['sex']]}c" if sold else "Bye...", 3000)

    def caught(self):
        """A dog brought this runaway back: still poorly, but home."""
        self.s["neglect"] = SICK_AFTER
        self.say("Caught!")
        x, y = self.farm.flock_centre()
        self.go((x, y))


class Dog(Sprite):
    """Border Collie. Catches runaways, herds sheep to shearing, refills stock (if trained), rounds up strays."""

    def __init__(self, farm):
        x, y = farm.sign.x - 70 + random.uniform(-20, 20), farm.sign.y + random.uniform(-4, 8)
        self.dir, self.task, self.anim, self.rest = -1, None, 0.0, (x, y)
        super().__init__(farm, x, y, farm.frames[("dog", "sit", 0, -1)])

    def tick(self, dt):
        f = self.farm
        if self.task is None:
            self.task = f.dog_task(self)
        kind = self.task[0] if self.task else None
        moving = True
        if kind == "catch":
            sheep = self.task[1]
            if sheep not in f.flock or self.step_to(sheep.x - 10 * sheep.dir, sheep.y, DOG_SPEED * dt):
                if sheep in f.flock:
                    sheep.caught()
                self.done()
        elif kind == "herd":
            sheep = self.task[1]
            if sheep not in f.flock or sheep.mode != "to_shear":
                self.done()
            else:
                tx, ty = sheep.target
                d = math.hypot(sheep.x - tx, sheep.y - ty) or 1
                bx, by = sheep.x + (sheep.x - tx) / d * 18, sheep.y + (sheep.y - ty) / d * 6  # behind the sheep
                if self.step_to(bx, by, DOG_SPEED * dt * (1 if not sheep.escorted else 0.7)):
                    sheep.escorted = True
        elif kind == "refill":
            stock, leg = self.task[1], self.task[2]
            tx, ty = (f.sign.x - 40, f.sign.y) if leg == 0 else (stock.x + 24, stock.y + 6)
            if self.step_to(tx, ty, DOG_SPEED * dt):
                if leg == 0:
                    self.task = ("refill", stock, 1)  # fetched the bucket/hay, now carry it over
                else:
                    stock.refill()
                    self.done()
        elif kind == "stray":
            sheep = self.task[1]
            if sheep not in f.flock or self.step_to(sheep.x - 14, sheep.y, DOG_SPEED * dt):
                if sheep in f.flock:
                    sheep.go(f.flock_centre())
                self.done()
        else:  # nothing to do: trot back and sit by the sign
            moving = not self.step_to(*self.rest, DOG_SPEED * 0.5 * dt)
        self.anim += dt
        pose = ("run", int(self.anim * 8) % 2) if moving else ("sit", 0)
        self.show(f.frames[("dog",) + pose + (self.dir,)])
        self.place()

    def done(self):
        if self.task and len(self.task) > 1:
            self.farm.claims.discard(id(self.task[1]))
        self.task = None


class Farm:
    def __init__(self, root):
        self.root = root
        root.title("Sheep Buddy")  # hidden, but the driver finds the app by this title
        root.withdraw()
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.path = os.path.join(HOME, "state.json")
        self.state = self.load()
        catch_up(self.state, time.time() - self.state.get("saved_at", time.time()))
        self.screen = (user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
        self.area = work_area()
        self.set_farm_wallpaper()

        l, t, r, b = self.area
        self.w, self.h = r - l, b - t
        top = tk.Toplevel(root)  # one transparent layer over the whole desktop holds the farm
        top.title("Farm")
        top.overrideredirect(True)
        top.attributes("-transparentcolor", KEY)
        top.geometry(f"{self.w}x{self.h}+{l}+{t}")
        self.canvas = tk.Canvas(top, width=self.w, height=self.h, bg=KEY, highlightthickness=0)
        self.canvas.pack()
        self.hwnd = pin_to_desktop(top)

        self.frames = art.flock_frames()
        self.stock_images = {"trough": art.trough_images(), "rack": art.feeder_images()}
        self.claims = set()
        self.sign = Sign(self)
        self.troughs = [Stock(self, "trough", i) for i in range(len(self.state["troughs"]))]
        self.racks = [Stock(self, "rack", i) for i in range(len(self.state["racks"]))]
        self.flock = [SheepView(self, s) for s in self.state["sheep"]]
        self.dogs = [Dog(self) for _ in range(self.state["dogs"])]
        self.last = self.saved = time.monotonic()
        self.ticks, self.order = 0, []
        self.tick()

    # --- saving and the wallpaper ---
    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                state = json.load(f)
            if isinstance(state.get("sheep"), list):
                return migrate(state)
        except (OSError, ValueError, AttributeError):
            pass  # missing or corrupt: start a fresh farm
        return fresh_state()

    def save(self):
        os.makedirs(HOME, exist_ok=True)
        self.state["saved_at"] = time.time()
        with open(self.path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=1)
        os.replace(self.path + ".tmp", self.path)  # never leave a half-written state.json

    def set_farm_wallpaper(self):
        self.farm_png = art.WALLPAPER
        current = get_wallpaper()
        if os.path.normcase(current) != os.path.normcase(self.farm_png):  # after a crash it's already the farm
            self.state["original_wallpaper"] = current
        set_wallpaper(self.farm_png)

    # --- geometry helpers ---
    def at(self, fx, fy):
        """A point given as fractions of the screen (like the wallpaper uses), in this layer's coordinates."""
        return fx * self.screen[0] - self.area[0], fy * self.screen[1] - self.area[1]

    def clamp(self, x, y):
        top = self.at(0, art.PASTURE_TOP)[1]
        return min(max(x, 20), self.w - 20), min(max(y, top + 10), self.h - 6)

    def random_spot(self):
        return self.clamp(random.uniform(0, self.w), random.uniform(0, self.h))

    def flock_centre(self):
        if not self.flock:
            return self.random_spot()
        return (sum(v.x for v in self.flock) / len(self.flock), sum(v.y for v in self.flock) / len(self.flock))

    def nearest(self, stocks, who, any_level=False):
        ok = [s for s in stocks if any_level or s.data["level"] > 0]
        return min(ok, key=lambda s: math.hypot(s.x - who.x, s.y - who.y)) if ok else None

    def bubble(self, x, y, text, ms):
        c = self.canvas
        t = c.create_text(x, y, text=text, font=("Segoe UI", 8, "bold"), fill="#1a1410")
        x0, y0, x1, y1 = c.bbox(t)
        r = c.create_rectangle(x0 - 4, y0 - 2, x1 + 4, y1 + 2, fill="#fbf4e4", outline="#1a1410")
        c.tag_raise(t)
        self.root.after(ms, lambda: (c.delete(t), c.delete(r)))

    # --- the farm's actions ---
    def shear(self):
        ready = [v for v in self.flock if v.ready()]
        if not ready:
            self.sign.say("No fleeces ready yet")
            return
        for v in ready:
            v.send_to_shear()
        self.sign.say(f"Shearing {len(ready)}!")

    def add_lamb(self, mother):
        if len(self.state["sheep"]) >= MAX_SHEEP:
            return
        s = newborn(mother.s)
        s["x"], s["y"] = self.clamp(mother.x + 18 * mother.dir, mother.y + 4)
        self.state["sheep"].append(s)
        lamb = SheepView(self, s)
        self.flock.append(lamb)
        lamb.say("A black lamb!" if s["black"] else "A lamb!", 2500)

    def buy_sheep(self, sex):
        if self.charge(PRICES[sex]) and len(self.state["sheep"]) < MAX_SHEEP:
            s = new_sheep(sex, LAMB_GROWS, *self.clamp(self.w - 40, self.h * 0.9))  # walks in from the right
            self.state["sheep"].append(s)
            v = SheepView(self, s)
            v.go(self.random_spot())
            self.flock.append(v)

    def sell(self, kind):
        s = sale_pick(self.state, kind)
        view = next((v for v in self.flock if v.s is s and v.mode != "leave"), None)
        if view is None:
            self.sign.say(f"No {kind} to sell")
            return
        self.state["coins"] += SELL[kind]
        view.leave(sold=True)  # walks off the farm to its new owner

    def buy_dog(self):
        if self.charge(PRICES["dog"]):
            self.state["dogs"] += 1
            self.dogs.append(Dog(self))

    def upgrade(self, kind, idx):
        data = self.state[kind + "s"][idx]
        if self.charge(UPGRADE_PRICE * data["size"]):
            data["size"] += 1
            (self.troughs if kind == "trough" else self.racks)[idx].refresh()

    def add_stock(self, kind):
        if self.charge(PRICES["extra"]):
            self.state[kind + "s"].append({"level": STOCK_SIZE, "size": 1})
            lst = self.troughs if kind == "trough" else self.racks
            lst.append(Stock(self, kind, len(lst)))

    def train_dogs(self):
        if self.charge(PRICES["auto_refill"]):
            self.state["auto_refill"] = True

    def charge(self, cost):
        if self.state["coins"] < cost:
            self.sign.say(f"Need {cost} coins")
            return False
        self.state["coins"] -= cost
        return True

    def shop(self, e):
        st = self.state
        menu = tk.Menu(self.root, tearoff=0)

        def item(label, cost, command, ok=True):
            menu.add_command(label=f"{label}  ({cost}c)", command=command,
                             state="normal" if ok and st["coins"] >= cost else "disabled")

        room = len(st["sheep"]) < MAX_SHEEP
        item("Buy a ewe", PRICES["ewe"], lambda: self.buy_sheep("ewe"), room)
        item("Buy a ram", PRICES["ram"], lambda: self.buy_sheep("ram"), room)
        item("Buy a sheepdog", PRICES["dog"], self.buy_dog)
        menu.add_separator()
        for kind in ("ram", "ewe", "lamb"):
            menu.add_command(label=f"Sell a {kind}  (+{SELL[kind]}c)", command=lambda k=kind: self.sell(k),
                             state="normal" if sale_pick(st, kind) else "disabled")
        menu.add_separator()
        for kind, lst, name in (("trough", st["troughs"], "trough"), ("rack", st["racks"], "hay rack")):
            for i, data in enumerate(lst):
                item(f"Bigger {name} {i + 1} (size {data['size'] + 1})", UPGRADE_PRICE * data["size"],
                     lambda k=kind, i=i: self.upgrade(k, i))
            if len(lst) < len(art.SPOTS[kind]):
                item(f"Second {name}", PRICES["extra"], lambda k=kind: self.add_stock(k))
        if not st["auto_refill"]:
            item("Train dogs to refill", PRICES["auto_refill"], self.train_dogs, st["dogs"] > 0)
        menu.add_separator()
        menu.add_command(label="Shear ready sheep", command=self.shear, underline=0)
        menu.add_command(label="Quit", command=self.quit, underline=0)
        menu.tk_popup(e.x_root, e.y_root)

    def remove(self, view):
        self.canvas.delete(view.item)
        self.canvas.delete(view.mark)
        self.flock.remove(view)
        self.state["sheep"] = [s for s in self.state["sheep"] if s is not view.s]
        self.claims.discard(id(view))

    def dog_task(self, dog):
        """The most urgent unclaimed job for a free dog."""
        def claim(task):
            self.claims.add(id(task[1]))
            return task

        free = [v for v in self.flock if id(v) not in self.claims]
        for v in free:
            if v.mode == "leave" and not v.sold:
                return claim(("catch", v))
        for v in free:
            if v.mode == "to_shear" and not v.escorted:
                return claim(("herd", v))
        if self.state["auto_refill"]:
            for stock in self.troughs + self.racks:
                if id(stock) not in self.claims and stock.data["level"] < 0.25 * stock.capacity \
                        and stock.refill_cost() <= self.state["coins"]:
                    return claim(("refill", stock, 0))
        if random.random() < 0.01 and len(free) > 3:
            cx, cy = self.flock_centre()
            far = max(free, key=lambda v: math.hypot(v.x - cx, v.y - cy))
            if math.hypot(far.x - cx, far.y - cy) > 0.3 * self.w and far.mode in ("idle", "graze", "walk") and not far.action:
                return claim(("stray", far))
        return None

    # --- the loop ---
    def tick(self):
        now = time.monotonic()
        dt, self.last = min(now - self.last, 1.0), now  # cap: time asleep doesn't count here
        for v in list(self.flock):
            v.tick(dt)
        grazers = sum(1 for v in self.flock if v.mode == "graze")
        self.state["grass"] = grass_after(self.state["grass"], grazers, dt)
        for d in self.dogs:
            d.tick(dt)
        self.ticks += 1
        if self.ticks % 5 == 0:  # stay under app windows (a click raises the layer; this puts it back)
            user32.SetWindowPos(self.hwnd, HWND_BOTTOM, 0, 0, 0, 0, KEEP_POS)
        if self.ticks % 10 == 0:  # paint back to front: lower on screen = nearer = on top
            things = sorted(self.flock + self.dogs + self.troughs + self.racks + [self.sign], key=lambda t: t.y)
            order = [t.item for t in things]
            if order != self.order:  # restack only from the first sprite whose place in the order changed
                first = next((i for i, (a, b) in enumerate(zip(order, self.order)) if a != b), min(len(order), len(self.order)))
                self.order = order
                for item in order[first:]:  # each raise repaints that sprite, so touch as few as possible
                    self.canvas.tag_raise(item)
                if first < len(order):
                    self.canvas.tag_raise(self.sign.text)
                    self.canvas.tag_raise("mark")
            self.sign.update()
        if now - self.saved > 60:
            self.save()
            self.saved = now
        self.root.after(TICK_MS, self.tick)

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
