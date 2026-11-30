# Sheep Buddy

A little Highland sheep farm on your Windows desktop. The farm is your wallpaper, and the flock, the dogs, the troughs, the hay racks and the farm sign live on it, under your open windows. Press Win+D to visit. Needs only Python 3, nothing to install.

- **Run:** `pythonw sheep.py`. Only one farm runs at a time. Start with Windows: put a shortcut to `pythonw.exe "<path>\sheep.py"` in `shell:startup`.
- **Shear:** a sparkle over a sheep means its fleece is ready. Click the **farm sign** and the ready sheep go to be sheared; dogs herd them there faster. Each fleece earns 10 coins.
- **Feed and water:** click a trough or hay rack to refill it. Water is free, hay costs coins. Sheep that run out of food or water get sick, and sick sheep run away, unless a dog catches them.
- **Grow the flock:** ewes have lambs while there's a ram, plenty of food and water, and room (up to 50 sheep). Lambs grow up in 12 hours.
- **Shop:** right-click the sign, a trough or a rack. Buy ewes, rams and sheepdogs, bigger troughs and racks, a second of each, and train the dogs to refill everything themselves.
- **Dogs** catch runaways, herd sheep to shearing, refill stock once trained, and round up strays.
- **While you're away** (up to 8h), wool grows and lambs are born, but nobody gets sick or leaves.
- **Your farm** is saved in `%APPDATA%\SheepBuddy\state.json`. Tune prices and rates at the top of `sheep.py`.
- **Art:** hand-made art lives in `assets/`:
  - `farm.png` is the wallpaper.
  - `sheep/` holds every sheep frame (ewe, ram, lamb, black sheep; woolly and shorn; standing, walking, grazing, lying).
  - `layout.json` says where the meadow starts and where the troughs, racks and sign stand.
  - `source/` keeps the original pictures.

  To rebuild after changing a picture: `python tools/prep_assets.py wallpaper assets/source/wallpaper.png`, `python tools/prep_assets.py sheep assets/source/sheep_sheet.png` and `python tools/prep_assets.py props assets/source/props.png`. This needs Pillow; the app itself doesn't. Dogs and the sign are still drawn in `art.py`.
- **Black sheep:** about 1 lamb in 10 is born black (half of them, if the mother is black). Black fleeces sell for 20 coins.
- **Tests:** `python -m unittest test_sheep`
