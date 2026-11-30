---
name: run-sheepbuddy
description: Run, launch, test, drive or screenshot Sheep Buddy (the pixel-art desktop sheep farm in sheep.py/art.py). Use to check that a change works in the real app: farm wallpaper, sheep walking/drinking/shearing, trough and feeder, drag, menus, Quit.
---

# Run Sheep Buddy

Sheep Buddy is a tkinter app made of `sheep.py` (logic and windows), `art.py` (sprites and the farm wallpaper) and `test_sheep.py`. Every sheep, the trough and the feeder is its own borderless, transparent window pinned just above the desktop. The farm is painted and set as the Windows wallpaper. Paths are relative to the repo root.

**Windows only.** It uses `-transparentcolor`, user32 wallpaper and z-order calls, and a named mutex. This was verified on Windows 11 with Python 3.9.9 at 1920×1080.

## Prerequisites

- Python 3 with tkinter. The app needs nothing else.
- Pillow, for the driver's screenshots only: `python -m pip install pillow`.

## Test (logic only, no windows)

```
python -m unittest test_sheep
```

## Run (agent path)

```
python .claude/skills/run-sheepbuddy/driver.py
```

It takes about 40 seconds and **takes over the real mouse and keyboard**. Ask the user not to touch anything while it runs. What it does:

1. Closes the user's own farm, if one is running, by sending `WM_CLOSE` to the hidden "Sheep Buddy" window. That saves the farm and restores the user's wallpaper.
2. Seeds a throwaway `SHEEPBUDDY_HOME` (in `%TEMP%`) with a thirsty, woolly sheep and an empty trough. It never touches the user's `%APPDATA%\SheepBuddy`.
3. Launches `sheep.py` and presses Win+D. Then it checks each of these:
   - the farm is the wallpaper
   - the sheep is under app windows
   - clicking the trough refills it
   - the sheep walks there in 2D and drinks
   - clicking the sheep shows "Baa!"
   - Shear gives the pink sprite
   - dragging moves the sheep
   - a sheep can't be dropped in the sky (the wallpaper is a side-view landscape; sheep stay below `art.PASTURE_TOP`)
   - "Get a new sheep" adds one
   - Quit exits and restores the wallpaper
   - the saved state.json matches
4. Presses Win+D again, and restarts the user's farm through the Startup shortcut if it closed one in step 1.

It prints PASS/FAIL per step and exits 1 on any FAIL. Screenshots go to `%TEMP%\sheepbuddy-run`. `1_farm.png` and `5_two_sheep.png` are full-screen; the others are zoomed crops of one window. **Look at them.**

## Run (human path)

`pythonw sheep.py`. The user has a Startup shortcut, `Sheep Buddy.lnk`, that does this at login. Right-click any farm object → Quit to stop it.

## Previewing art without the app

All art is drawn in code by `art.py`, using `Pix`, lit ramps, Bayer dither and an outline pass. To check an art change, paste frames onto a `Pix` and write a zoomed PNG. This needs a Tk root, but no windows or wallpaper change:

```
python -c "import tkinter as tk, art; r = tk.Tk(); r.withdraw(); art.draw_sheep('idle', 0, 2).image(scale=8).write('sheep.png', format='png'); art.draw_farm(1920, 1080, 1032, 'farm.png')"
```

The farm takes about 1s at 1080p. The app caches `farm.png` keyed on screen size and the modification time of `art.py`, so editing `art.py` redraws it on the next start.

## Gotchas

- **Never move these windows with Tk's `geometry()`.** Tk applies it later, at idle time. Meanwhile the per-tick `SetWindowPos(HWND_BOTTOM)` makes Tk re-read the window's position, which cancels the move. The symptom: the sheep "walks" in state.json while its window sits frozen at (0,0). Every move goes through the one `SetWindowPos` in `Farm.tick`.
- **Staying on the desktop:** the owner is set to `Progman`, and windows are pushed to `HWND_BOTTOM` every tick. Without the owner, `HWND_BOTTOM` puts them *behind* the wallpaper. Without the per-tick push, clicking raises them over apps. Windows are pushed in order of their bottom edge, so lower things are drawn in front.
- **Clicks on transparent pixels go through to the desktop or whatever is behind.** The driver clicks the wool, `sheep_point()`, or the box interior. A miss opens Explorer's menu, and the driver's next keypress lands there instead. That's dangerous, so if a menu step FAILs, check the screenshot first.
- **Menus are driven by keyboard:** right-click, then press the item's first letter (S = Shear, G = Get a new sheep, Q = Quit). `Thing.popup` sets `underline=0` for this.
- **Only one instance can run** (mutex `SheepBuddyInstance`). A second `sheep.py` exits silently. That's why the driver closes the user's farm first.
- **First run:** the app must create `%APPDATA%\SheepBuddy` before writing `farm.png`. The driver's temp home always exists, so it can't catch a regression here. After touching startup code, also start it once with the real home: `Start-Process "$([Environment]::GetFolderPath('Startup'))\Sheep Buddy.lnk"`.
- **The user moving the mouse during a run breaks steps.** If something fails, ask about that before debugging.
- **Desktop icons:** in one session, "Show desktop icons" turned out to be off (`HideIcons = 1` under `HKCU\...\Explorer\Advanced`). It's unclear whether the user or a stray keypress did it. The app never changes it. Don't toggle it without asking.
