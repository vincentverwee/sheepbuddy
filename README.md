# Sheep Buddy

Pixel-art sheep living on a farm on your Windows desktop. The farm becomes your wallpaper, and the sheep, water trough and hay feeder live on it, under your open windows. Press Win+D or minimize everything to visit. Needs only Python 3, nothing to install.

- **Run:** `pythonw sheep.py` (or double-click it). Use `python sheep.py` if you want to see errors. Only one farm runs at a time.
- **Sheep:** click for "Baa!", drag to move, right-click to see water/food/wool and to **Shear** (once wool is 50%+).
- **Trough / feeder:** click to refill. Right-click → **Get a new sheep**.
- **Needs** (count only while the app runs): water lasts ~4h, food ~6h (longer while grazing), and wool grows in ~24h. A sheep that's been out of water or food for 4h gets sick and lies down. Feed and water it to cure it. After 24h it leaves for good.
- **Quit** (right-click anything) saves the farm and puts your old wallpaper back.
- **Start with Windows:** press Win+R, type `shell:startup`, and put a shortcut to `pythonw.exe "<path>\sheep.py"` in that folder.
- Your farm is saved in `%APPDATA%\SheepBuddy\state.json`.
- **Art:** everything is drawn in code by `art.py`, a small pixel-art renderer with lit color ramps, dithering and outlines. That covers the Scottish Blackface sheep in 3 wool stages, the trough, the hay rack and the whole farm. Positions are fractions of the screen at the top of the farm section (`SHED_AT`, `PATHS`, `TREES`…). The wallpaper is redrawn automatically after `art.py` changes.
- **Tests:** `python -m unittest test_sheep`
