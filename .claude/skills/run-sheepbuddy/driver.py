"""Launch the real farm (with a throwaway save) and check it on the real desktop.

Usage (from repo root):  python .claude/skills/run-sheepbuddy/driver.py [out_dir]
Prints PASS/FAIL per step, saves PNGs to out_dir (default %TEMP%/sheepbuddy-run), exits 1 on any FAIL.
Presses Win+D twice, about 10s in all. Closes the user's own farm first and restarts it at the end.
"""
import ctypes
import ctypes.wintypes as wt
import os
import shutil
import subprocess
import sys
import tempfile
import time

from PIL import ImageGrab  # Pillow, only needed by this driver

ctypes.windll.shcore.SetProcessDpiAwareness(1)  # must match sheep.py, or window rects and cursor coords disagree
u = ctypes.windll.user32
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)
import sheep  # noqa: E402  (wallpaper path, work area)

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


if not u.OpenInputDesktop(0, False, 0x0100):  # DESKTOP_SWITCHDESKTOP fails on the lock screen
    sys.exit("The PC is locked: clicks would land on the lock screen. Unlock it and run again.")

# --- close the user's own farm (WM_CLOSE -> restores their wallpaper) ---
user_farm = u.FindWindowW("TkTopLevel", "Sheep Buddy")
if user_farm:
    u.PostMessageW(user_farm, 0x10, 0, 0)
    for _ in range(50):
        if not u.FindWindowW("TkTopLevel", "Sheep Buddy"):
            break
        time.sleep(0.1)
    time.sleep(0.5)
original = get_wallpaper()

home = tempfile.mkdtemp(prefix="sheepbuddy-")
area = sheep.work_area()
proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "sheep.py")], env=dict(os.environ, SHEEPBUDDY_HOME=home))
try:
    time.sleep(4)  # painting the wallpaper can take a moment
    check("farm is the wallpaper", os.path.normcase(get_wallpaper()) == os.path.normcase(sheep.WALLPAPER), get_wallpaper())
    show_desktop()  # the farm lives under app windows, so uncover it
    found = find(proc.pid, "Sheep")
    inside = found and area[0] <= found[0][0] and area[1] <= found[0][1] and found[0][2] <= area[2] + 200
    check("a sheep window is on the meadow", inside, f"{found and found[0]} in {area}")
    layered = found and u.GetWindowLongW(found[1], -20) & 0x80000  # WS_EX_LAYERED: soft per-pixel alpha
    check("sheep windows use per-pixel alpha", bool(layered))
    check("sheep sit on the desktop, under apps", found and below_is_desktop(found[1]) in ("Progman", "WorkerW"),
          found and below_is_desktop(found[1]))
    time.sleep(3)  # let the flock move a little
    ImageGrab.grab(all_screens=True).save(os.path.join(OUT, "1_farm.png"))

    u.PostMessageW(u.FindWindowW("TkTopLevel", "Sheep Buddy"), 0x10, 0, 0)  # WM_CLOSE runs the same quit as the menu
    time.sleep(1.5)
    check("quit exits cleanly", proc.poll() == 0, f"exit code {proc.poll()}")
    check("quit restores the old wallpaper", get_wallpaper() == original, get_wallpaper())
finally:
    if proc.poll() is None:
        proc.kill()
    if get_wallpaper() != original:  # a killed test farm can't restore it
        u.SystemParametersInfoW(0x14, 0, original, 3)
    show_desktop()  # bring the user's windows back
    shutil.rmtree(home, ignore_errors=True)
    if user_farm:  # restart the user's farm the way Windows would
        lnk = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup\Sheep Buddy.lnk")
        if os.path.exists(lnk):
            os.startfile(lnk)

print("screenshots:", OUT)
sys.exit(1 if failed else 0)
