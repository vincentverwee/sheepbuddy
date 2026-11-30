"""Launch sheep.py for real (with a seeded, throwaway farm) and drive it with real Win32 mouse/keyboard input.

Usage (from repo root):  python .claude/skills/run-sheepbuddy/driver.py [out_dir]
Prints PASS/FAIL per step, saves PNGs to out_dir (default %TEMP%/sheepbuddy-run), exits 1 on any FAIL.
Takes over mouse + keyboard for ~40s. Closes the user's own running farm first and restarts it at the end.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

from PIL import ImageGrab  # Pillow, only needed by this driver

ctypes.windll.shcore.SetProcessDpiAwareness(1)  # must match sheep.py, or window rects and cursor coords disagree
u = ctypes.windll.user32
DOWN, UP, RDOWN, RUP = 2, 4, 8, 16
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)
import art  # noqa: E402  (for LAYOUT, so the driver knows where the trough stands)

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), "sheepbuddy-run")
os.makedirs(OUT, exist_ok=True)
failed = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name, detail)
    if not ok:
        failed.append(name)


def windows(pid, title):
    """[(rect, hwnd)] of visible windows of pid with this exact title."""
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(h, _):
        p = wt.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        text = ctypes.create_unicode_buffer(64)
        u.GetWindowTextW(h, text, 64)
        if p.value == pid and u.IsWindowVisible(h) and text.value == title:
            r = wt.RECT()
            u.GetWindowRect(h, ctypes.byref(r))
            found.append(((r.left, r.top, r.right, r.bottom), h))
        return True

    u.EnumWindows(cb, 0)
    return found


def rect(title):
    return windows(proc.pid, title)[0][0]


def below_is_desktop(h):
    """First visible window under h that isn't ours should be the desktop."""
    name, p = ctypes.create_unicode_buffer(64), wt.DWORD()
    while True:
        h = u.GetWindow(h, 2)  # GW_HWNDNEXT
        if not h:
            return None
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        if u.IsWindowVisible(h) and p.value != proc.pid:
            u.GetClassNameW(h, name, 64)
            return name.value


def get_wallpaper():
    buf = ctypes.create_unicode_buffer(520)
    u.SystemParametersInfoW(0x73, 520, buf, 0)
    return buf.value


def key(*vks):  # press keys down in order, release in reverse
    for vk in vks:
        u.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        u.keybd_event(vk, 0, 2, 0)


def show_desktop():  # Win+D toggles: first call shows the desktop, second restores the user's windows
    key(0x5B, 0x44)
    time.sleep(1)


def click(x, y, down=DOWN, up=UP):
    u.SetCursorPos(x, y)
    u.mouse_event(down, 0, 0, 0, 0)
    time.sleep(0.05)
    u.mouse_event(up, 0, 0, 0, 0)


S, BUBBLE = art.SCALE, 22  # every window has a 22px speech-bubble strip above its sprite


def sheep_point(r):  # on the fleece; transparent pixels would pass the click through
    return r[0] + art.SHEEP_CLICK[0] * S, r[1] + BUBBLE + art.SHEEP_CLICK[1] * S


def trough_point(r):  # on the front planks
    return r[0] + art.TROUGH_CLICK[0] * S, r[1] + BUBBLE + art.TROUGH_CLICK[1] * S


def rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def menu_key(point, vk):
    """Right-click at point, then press a menu item's first letter."""
    click(*point, RDOWN, RUP)
    time.sleep(0.6)
    key(vk)
    time.sleep(0.5)


def grab(name, r, pad=20):
    img = ImageGrab.grab((r[0] - pad, r[1] - pad, r[2] + pad, r[3] + pad), all_screens=True)
    img.resize((img.width * 3, img.height * 3), 0).save(os.path.join(OUT, name + ".png"))
    return img


def count(img, box, rgb):
    l, t, r, b = box
    return sum(1 for x in range(l, r) for y in range(t, b) if img.getpixel((x, y))[:3] == rgb)


# --- close the user's own farm (WM_CLOSE -> saves + restores their wallpaper) ---
user_farm = u.FindWindowW("TkTopLevel", "Sheep Buddy")
if user_farm:
    u.PostMessageW(user_farm, 0x10, 0, 0)
    for _ in range(50):
        if not u.FindWindowW("TkTopLevel", "Sheep Buddy"):
            break
        time.sleep(0.1)
original = get_wallpaper()

# --- seed a throwaway farm: thirsty, woolly sheep 300px left of / 150px above an empty trough ---
home = tempfile.mkdtemp(prefix="sheepbuddy-")
sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
tx, ty = art.LAYOUT["trough"][0] * sw, art.LAYOUT["trough"][1] * sh
with open(os.path.join(home, "state.json"), "w") as f:
    json.dump({"sheep": [{"x": tx - 350, "y": ty - 220, "water": 10.0, "food": 100.0, "wool": 80.0, "neglect": 0.0}],
               "trough": 0, "feeder": 100, "wool_total": 0, "original_wallpaper": None}, f)

proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "sheep.py")], env=dict(os.environ, SHEEPBUDDY_HOME=home))
try:
    time.sleep(4)  # painting the wallpaper takes a moment
    farm_png = os.path.join(home, "farm.png")
    check("farm is the wallpaper", os.path.normcase(get_wallpaper()) == os.path.normcase(farm_png), get_wallpaper())
    show_desktop()  # everything lives under app windows, so uncover it
    ImageGrab.grab(all_screens=True).save(os.path.join(OUT, "1_farm.png"))

    (s0, sheep_h), = windows(proc.pid, "Sheep")
    trough = rect("Water trough")
    check("sheep sits on desktop, under apps", below_is_desktop(sheep_h) in ("Progman", "WorkerW"), below_is_desktop(sheep_h))

    click(*trough_point(trough))  # refill the empty trough
    time.sleep(0.3)
    img = grab("2_trough_filled", trough, pad=0)
    check("trough click refills (Filled! + water)", count(img, (0, 0, img.width, 20), (255, 255, 255)) > 150
          and count(img, (0, BUBBLE, img.width, img.height), rgb(art.WATER)) > 100)

    path, there = [], False
    for _ in range(100):  # up to 30s: it may finish grazing first
        r = rect("Sheep")
        path.append(r)
        if abs((r[0] + r[2]) / 2 - (trough[0] + trough[2]) / 2) < 30 and abs(r[3] - (trough[3] + 10)) < 5:
            there = True
            break
        time.sleep(0.3)
    check("thirsty sheep walks to trough", there, f"{s0} -> {path[-1]}")
    check("walks in 2D (x and y)", path[-1][0] != s0[0] and path[-1][1] != s0[1])
    time.sleep(3.5)  # drinking

    r = rect("Sheep")
    click(*sheep_point(r))
    time.sleep(0.3)
    img = grab("3_baa", rect("Sheep"), pad=0)
    check("click sheep -> Baa! bubble", count(img, (0, 0, img.width, 20), (255, 255, 255)) > 200)
    check("click doesn't raise it over apps", below_is_desktop(sheep_h) in ("Progman", "WorkerW"))

    time.sleep(1.6)
    menu_key(sheep_point(rect("Sheep")), 0x53)  # right-click -> S(hear)
    img = grab("4_shorn", rect("Sheep"), pad=0)
    check("Shear -> shorn fleece sprite", count(img, (0, BUBBLE, img.width, img.height), rgb(art.SHORN_TONE)) > 100)

    r = rect("Sheep")
    cx, cy = sheep_point(r)
    u.SetCursorPos(cx, cy)
    u.mouse_event(DOWN, 0, 0, 0, 0)
    for i in range(1, 21):  # drag left and a bit up (staying in the meadow)
        u.SetCursorPos(cx - i * 10, cy - i * 2)
        time.sleep(0.02)
    u.mouse_event(UP, 0, 0, 0, 0)
    time.sleep(0.3)
    dropped = rect("Sheep")
    check("drag moves it and it stays there", abs(dropped[0] - (r[0] - 200)) < 30 and abs(dropped[1] - (r[1] - 40)) < 30,
          f"{r} -> {dropped}")
    u.SetCursorPos(*sheep_point(dropped))
    u.mouse_event(DOWN, 0, 0, 0, 0)
    for i in range(1, 21):  # now try to drag it up into the sky
        u.SetCursorPos(dropped[0] + 48, dropped[1] + 58 - i * 30)
        time.sleep(0.02)
    u.mouse_event(UP, 0, 0, 0, 0)
    time.sleep(0.3)
    check("can't be dropped in the sky", rect("Sheep")[3] > art.PASTURE_TOP * sh, f"bottom {rect('Sheep')[3]}")

    menu_key(trough_point(rect("Water trough")), 0x47)  # trough right-click -> G(et a new sheep)
    time.sleep(0.5)
    check("Get a new sheep adds one", len(windows(proc.pid, "Sheep")) == 2)
    ImageGrab.grab(all_screens=True).save(os.path.join(OUT, "5_two_sheep.png"))

    menu_key(trough_point(rect("Water trough")), 0x51)  # Q(uit)
    time.sleep(1.5)
    check("Quit exits cleanly", proc.poll() == 0, f"exit code {proc.poll()}")
    check("Quit restores the old wallpaper", get_wallpaper() == original, get_wallpaper())
    with open(os.path.join(home, "state.json")) as f:
        st = json.load(f)
    s = st["sheep"][0]
    check("saved state: drank, sheared, 2 sheep",
          s["water"] > 10 and st["trough"] < 100 and s["wool"] < 1 and st["wool_total"] == 1 and len(st["sheep"]) == 2,
          f"water {s['water']:.0f} trough {st['trough']} wool {s['wool']:.1f} sheared {st['wool_total']} sheep {len(st['sheep'])}")
finally:
    if proc.poll() is None:
        proc.kill()
    show_desktop()  # bring the user's windows back
    shutil.rmtree(home, ignore_errors=True)
    if user_farm:  # restart the user's farm the way Windows would
        lnk = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup\Sheep Buddy.lnk")
        if os.path.exists(lnk):
            os.startfile(lnk)

print("screenshots:", OUT)
sys.exit(1 if failed else 0)
