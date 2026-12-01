---
name: run-sheepbuddy
description: Run, launch, test, drive or screenshot Sheep Buddy, the desktop sheep flock (sheep.py). Use to check that a change works in the real app (the flock wandering on the desktop, the wallpaper swap and restore) or to measure performance.
---

# Run Sheep Buddy

Sheep Buddy is a tkinter desktop toy:
- `sheep.py` holds everything: the flock, the sheep windows and the Windows plumbing.
- `tools/prep_assets.py` builds `assets/` from `assets/source/` (needs Pillow, numpy, scipy). The app loads `assets/sheep.dat` (premultiplied BGRA frames); `assets/sheep/*.png` are the same frames, for looking at.
- `test_sheep.py` holds the unit tests.

Each sheep is its own small borderless `Toplevel` titled "Sheep", made a per-pixel-alpha layered window and drawn with `UpdateLayeredWindow`, so soft edges really fade. All are pinned just above the desktop. The hidden Tk root is titled "Sheep Buddy". Paths are relative to the repo root. Windows only; verified on Windows 11 with Python 3.9.9 at 1920×1080.

## Test (no windows)

```
python -m unittest test_sheep
```

## Check a change without touching the user's desktop

Run `Farm` in-process with a throwaway `SHEEPBUDDY_HOME` and the wallpaper calls stubbed out. **Set DPI awareness first** like `main()` does, or screen sizes come back scaled and sheep land in the sky. Then:
- call `s.poke()` on a sheep in `f.flock`, or queue a routine with `s.frolic()`, `s.butt()` and so on
- composite each sheep's `shown` frame at `placed` (feet, bottom-centre) onto `assets/farm.png` with Pillow to *see* it. Map frames back to files with `{id(v): k for k, v in f.frames.items()}`; the file is `assets/sheep/%s_%s_%d_%d.png` % key.

This is the safe default; use it often.

```
SHEEPBUDDY_HOME="$(mktemp -d)" python -c "import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(1); import tkinter as tk, sheep; sheep.set_wallpaper=lambda p: None; sheep.get_wallpaper=lambda: 'X'; r=tk.Tk(); f=sheep.Farm(r); r.after(3000, lambda: (print([(s.kind, s.now and s.now['pose']) for s in f.flock]), r.destroy())); r.mainloop()"
```

## Run (agent path, real desktop)

```
python .claude/skills/run-sheepbuddy/driver.py
```

It takes about 10 seconds and presses Win+D twice, so only run it when the user says they're away from the PC. What it does:
1. Closes the user's own farm and starts one with a throwaway save.
2. Checks:
   - the farm is the wallpaper
   - a sheep window is on the meadow, is layered (per-pixel alpha) and sits under apps
3. Closes it with WM_CLOSE (the same quit as the right-click menu), then checks it exits cleanly and the old wallpaper is back.
4. Restores the user's wallpaper and restarts their farm.

Screenshots go to `%TEMP%\sheepbuddy-run`. **Look at them.**

## Performance

Measure with `time.process_time()` over about 20s. Reference: 8 painterly sheep (2 rams, 3 ewes, 3 lambs) use about 5% of one core. Keep these in place:
- `Sheep.draw` skips `UpdateLayeredWindow` when neither frame nor position changed.
- Bitmaps are made once at startup (`Frame`); a draw only selects one into the shared memory DC.
- `TICK_MS` is 50.
- Sheep mostly graze, stand or lie, and walk frames follow distance walked.

## Gotchas

- **Clicks on see-through pixels go through to the desktop** (layered windows hit-test on alpha).
- **Staying on the desktop:** each sheep window is owned by `Progman`, and every 5 ticks all are pushed to `HWND_BOTTOM`, nearest first, which also stacks them back to front. Without the owner they would sit behind the wallpaper.
- **Never move sheep windows with Tk's `geometry()`.** Position and size come only from `UpdateLayeredWindow`; Tk doesn't know about it.
- **Walking speed and stride are in sheep heights** (`SPEED`, `STRIDE`), so rebuilding the art at another `HEIGHT` keeps the legs matched to the ground.
- **If a driver run fails, look at `1_farm.png` first.** In past sessions it showed the lock screen or a maximised Edge window; the app was fine both times. The driver refuses to run while the PC is locked, and always restores the user's wallpaper.
- **Only one instance can run** (mutex `SheepBuddyInstance`), which is why the driver closes the user's farm first.
