# Sheep Buddy

A little flock of sheep living on your Windows desktop. A painted meadow becomes your wallpaper and rams, ewes and lambs live on it, under your open windows. They graze, wander, lie down, shake themselves off, buck and butt; lambs frolic and trot after the ewes. Press Win+D to visit. Needs only Python 3, nothing to install.

- **Run:** `pythonw sheep.py`. Only one runs at a time. Start with Windows: put a shortcut to `pythonw.exe "<path>\sheep.py"` in `shell:startup`.
- **Play:** click a sheep to say hello. Right-click a sheep and choose Quit; your own wallpaper comes back.
- **Tune:** at the top of `sheep.py`:
  - `FLOCK` is the size of the flock.
  - `ROUTINES` is what each kind does and how often.
  - `PASTURE` is the outline of the meadow the sheep keep their feet in.
  - `SPEED` and `STRIDE` set walking, in sheep heights.
- **Art** lives in `assets/`:
  - `source/` holds the paintings: `meadow.jpg` and the sheep sheets named in `SHEETS` in `tools/prep_assets.py`.
  - `farm.png` (the wallpaper) and `sheep.dat` (every frame, what the app loads) are built from them; `sheep/` has the same frames as PNGs to look at. Sheep have no eyes: the build paints out any it finds. Sheep size is `HEIGHT`, outline softness `FEATHER` and how it fades into the grass `RIM`, `RIM_DARKEN`, `RIM_FADE`, how far the legs fade into the grass `GRASS_FADE`, and the look (every sheet's wool matched to one colour, then `CONTRAST`, `SHARPEN`, `WARMTH`) in `tools/prep_assets.py`.

  To rebuild after changing a picture (needs Pillow, numpy and scipy; the app itself doesn't):
  - `python tools/prep_assets.py wallpaper assets/source/meadow.jpg`
  - `python tools/prep_assets.py sheep assets/source`

  To pick different poses, run `python tools/prep_assets.py cells assets/source/<sheet>.jpg cells.png`. It numbers every sprite on that sheet as row,col; then edit `POSES` in `tools/prep_assets.py`. The app picks up whatever poses are built, and a new pose needs a routine in `sheep.py` that uses it.
- **Tests:** `python -m unittest test_sheep`
