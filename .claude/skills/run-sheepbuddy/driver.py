"""Launch the real farm (with a seeded, throwaway save) and drive it with real Win32 mouse/keyboard input.

Usage (from repo root):  python .claude/skills/run-sheepbuddy/driver.py [out_dir]
Prints PASS/FAIL per step, saves PNGs to out_dir (default %TEMP%/sheepbuddy-run), exits 1 on any FAIL.
Takes over mouse + keyboard for ~20s. Closes the user's own farm first and restarts it at the end.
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
import art  # noqa: E402  (where things stand)
import sheep  # noqa: E402  (save format and prices)

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), "sheepbuddy-run")
os.makedirs(OUT, exist_ok=True)
failed = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name, detail)
    if not ok:
        failed.append(name)


def find(pid, title):
    """(rect, hwnd) of the visible window of pid with this exact title, or None."""
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(h, _):
        p, text = wt.DWORD(), ctypes.create_unicode_buffer(64)
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        u.GetWindowTextW(h, text, 64)
        if p.value == pid and u.IsWindowVisible(h) and text.value == title:
            r = wt.RECT()
            u.GetWindowRect(h, ctypes.byref(r))
            found.append(((r.left, r.top, r.right, r.bottom), h))
        return True

    u.EnumWindows(cb, 0)
    return found[0] if found else None


def below_is_desktop(h):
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
    u.SetCursorPos(int(x), int(y))
    u.mouse_event(down, 0, 0, 0, 0)
    time.sleep(0.05)
    u.mouse_event(up, 0, 0, 0, 0)


def count_near(img, rgb, tol=0):
    return sum(1 for p in img.getdata() if all(abs(a - b) <= tol for a, b in zip(p[:3], rgb)))


def rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


if not u.OpenInputDesktop(0, False, 0x0100):  # DESKTOP_SWITCHDESKTOP fails on the lock screen
    sys.exit("The PC is locked: clicks would land on the lock screen. Unlock it and run again.")

# --- close the user's own farm (WM_CLOSE -> saves + restores their wallpaper) ---
user_farm = u.FindWindowW("TkTopLevel", "Sheep Buddy")
if user_farm:
    u.PostMessageW(user_farm, 0x10, 0, 0)
    for _ in range(50):
        if not u.FindWindowW("TkTopLevel", "Sheep Buddy"):
            break
        time.sleep(0.1)
    time.sleep(0.5)
original = get_wallpaper()

# --- seed a throwaway farm: three ready ewes standing by the sign, an empty trough, a dog, some coins ---
home = tempfile.mkdtemp(prefix="sheepbuddy-")
sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
area = sheep.work_area()
sign_x, sign_y = art.SPOTS["sign"][0] * sw - area[0], art.SPOTS["sign"][1] * sh - area[1]  # layer coordinates
state = sheep.fresh_state()
for s in state["sheep"][:3]:
    s.update(wool=100.0, x=sign_x - 60, y=sign_y)
state["troughs"][0]["level"] = 0
state.update(dogs=1, coins=500, saved_at=time.time())
with open(os.path.join(home, "state.json"), "w") as f:
    json.dump(state, f)

proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "sheep.py")], env=dict(os.environ, SHEEPBUDDY_HOME=home))
try:
    time.sleep(4)  # painting the wallpaper can take a moment
    check("farm is the wallpaper", os.path.normcase(get_wallpaper()) == os.path.normcase(os.path.join(home, "farm.png")))
    show_desktop()  # the farm lives under app windows, so uncover it
    found = find(proc.pid, "Farm")
    check("farm layer covers the work area", found and found[0] == area, f"{found and found[0]} vs {area}")
    (L, T, _, _), hwnd = found
    check("farm layer sits on the desktop, under apps", below_is_desktop(hwnd) in ("Progman", "WorkerW"), below_is_desktop(hwnd))
    ImageGrab.grab(all_screens=True).save(os.path.join(OUT, "1_farm.png"))

    sx, sy = L + sign_x, T + sign_y - 50  # middle of the sign board
    click(sx, sy)  # shear!
    time.sleep(0.4)
    img = ImageGrab.grab((int(sx) - 120, int(sy) - 120, int(sx) + 120, int(sy)), all_screens=True)
    img.save(os.path.join(OUT, "2_shear_bubble.png"))
    check("click sign -> 'Shearing' bubble", count_near(img, rgb("#fbf4e4")) > 300)
    check("click doesn't raise the farm over apps", below_is_desktop(hwnd) in ("Progman", "WorkerW"))

    tx, ty = art.SPOTS["trough"][0][0] * sw, art.SPOTS["trough"][0][1] * sh - 14  # on the trough's stone front
    click(tx, ty)  # refill the empty trough
    time.sleep(0.4)
    img = ImageGrab.grab((int(tx) - 50, int(ty) - 40, int(tx) + 50, int(ty) + 20), all_screens=True)
    img.save(os.path.join(OUT, "3_trough.png"))
    check("click trough -> water", count_near(img, rgb(art.WATER)) > 40)

    time.sleep(6)  # let the three ready sheep reach the shearing spot
    ImageGrab.grab(all_screens=True).save(os.path.join(OUT, "4_after_shearing.png"))

    click(sx, sy, RDOWN, RUP)  # right-click the sign -> shop
    time.sleep(0.6)
    ImageGrab.grab(all_screens=True).save(os.path.join(OUT, "5_shop.png"))
    key(0x51)  # Q(uit)
    time.sleep(1.5)
    check("Quit exits cleanly", proc.poll() == 0, f"exit code {proc.poll()}")
    check("Quit restores the old wallpaper", get_wallpaper() == original, get_wallpaper())
    with open(os.path.join(home, "state.json")) as f:
        st = json.load(f)
    check("saved: 3 fleeces sold, trough full",
          st["wool_total"] == 3 and st["coins"] == 500 + 3 * sheep.FLEECE_PRICE and st["troughs"][0]["level"] == sheep.STOCK_SIZE,
          f"fleeces {st['wool_total']} coins {st['coins']} trough {st['troughs'][0]['level']}")
finally:
    if proc.poll() is None:
        proc.kill()
    if get_wallpaper() != original:  # a killed test farm can't restore it, and its farm.png is about to be deleted
        u.SystemParametersInfoW(0x14, 0, original, 3)
    show_desktop()  # bring the user's windows back
    shutil.rmtree(home, ignore_errors=True)
    if user_farm:  # restart the user's farm the way Windows would
        lnk = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup\Sheep Buddy.lnk")
        if os.path.exists(lnk):
            os.startfile(lnk)

print("screenshots:", OUT)
sys.exit(1 if failed else 0)
