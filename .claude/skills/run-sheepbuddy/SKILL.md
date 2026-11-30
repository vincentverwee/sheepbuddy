---
name: run-sheepbuddy
description: Run, launch, test, drive or screenshot Sheep Buddy, the desktop sheep farm (sheep.py, art.py). Use to check that a change works in the real app (shearing at the sign, refilling troughs and racks, the shop, dogs, the wallpaper) or to measure performance.
---

# Run Sheep Buddy

Sheep Buddy is a tkinter farm game:
- `sheep.py` holds the logic and the farm layer.
- `art.py` holds the sprites and the code-drawn wallpaper.
- `test_sheep.py` holds the unit tests.

The whole farm (flock, dogs, troughs, racks, the sign) is drawn on **one** borderless, transparent, screen-sized `Toplevel` titled "Farm". It's pinned just above the desktop. The hidden Tk root is titled "Sheep Buddy". Paths are relative to the repo root. Windows only; verified on Windows 11 with Python 3.9.9 at 1920×1080.

## Test the logic (no windows)

```
python -m unittest test_sheep
```

## Check a change without touching the user's desktop

Run `Farm` in-process with a throwaway `SHEEPBUDDY_HOME` and the wallpaper calls stubbed out. There's no mouse input and no wallpaper change. Raise `sheep.SPEED`/`DOG_SPEED` to fast-forward. Then:
- call `f.shear()`, `f.buy_dog()`, `f.sell("ram")` and so on
- read `f.state`
- composite `sprite.shown` at `sprite.placed` onto `f.farm_png` with Pillow to *see* the layout

This is the safe default; use it often.

```
SHEEPBUDDY_HOME="$(mktemp -d)" python -c "import tkinter as tk, sheep; sheep.set_wallpaper=lambda p: None; sheep.get_wallpaper=lambda: 'X'; r=tk.Tk(); f=sheep.Farm(r); r.after(3000, lambda: (print(f.state['coins'], len(f.flock)), r.destroy())); r.mainloop()"
```

## Run (agent path, real input)

```
python .claude/skills/run-sheepbuddy/driver.py
```

It takes about 20 seconds and **takes over the real mouse and keyboard**. Only run it when the user says they're away from the PC. What it does:
1. Closes the user's farm and seeds a throwaway save: three ready ewes by the sign, an empty trough, a dog and 500 coins.
2. Presses Win+D, then checks:
   - the farm is the wallpaper
   - the layer covers the work area and sits under apps
   - clicking the sign shows the "Shearing" bubble
   - clicking the trough fills it with water
3. Right-clicks the sign for the shop, presses Q to quit, and checks the wallpaper is restored and the save has 3 fleeces sold and a full trough.
4. Restores the user's wallpaper and restarts their farm.

Screenshots go to `%TEMP%\sheepbuddy-run`. **Look at them.**

## Performance

Measure with `time.process_time()` over about 20s of a settled flock. Reference numbers:
- **5 sheep:** about 4% of one core.
- **50 sheep:** about 8% of one core.

Almost all of the cost is Tk repainting the transparent layer when a sprite changes. The Python logic is around 2%. Keep these in place:
- `Sprite.show`/`place` skip Tk calls when nothing changed.
- Positions snap to the 2px art grid.
- Restacking only starts from the first sprite whose place in the order changed.
- `TICK_MS` is 50.
- Sheep mostly graze.

## Gotchas

- **Clicks on transparent pixels go through to the desktop.** That's what keeps desktop icons usable under the screen-sized farm layer, but it also means the driver must click on a sprite's solid pixels.
- **Staying on the desktop:** the owner is `Progman`, and the layer is pushed to `HWND_BOTTOM` every 5 ticks. Without the owner it would sit behind the wallpaper.
- **Never move windows with Tk's `geometry()` while also calling `SetWindowPos`.** Tk drops the move. The farm layer is placed once at startup and then never moves.
- **Positions are screen fractions** (`art.SPOTS`, `art.PASTURE_TOP`), matching the wallpaper. Convert with `Farm.at()`, which subtracts the work-area origin.
- **If a driver run fails, look at `1_farm.png` first.** In past sessions it showed the lock screen or a maximised Edge window; the app was fine both times. The driver refuses to run while the PC is locked, and always restores the user's wallpaper.
- **Only one instance can run** (mutex `SheepBuddyInstance`), which is why the driver closes the user's farm first.
- **Saves from older versions** (one-sheep v2/v3) are upgraded by `migrate()`: the sheep become ewes and a ram is added.
