"""Build the farm's assets/ from source images. A dev tool: needs Pillow (the app itself doesn't).

    python tools/prep_assets.py wallpaper <image> [WxH]   -> assets/farm.png at screen size (default: this screen)
    python tools/prep_assets.py sheep <character sheet>    -> assets/sheep/*.png, one file per frame and direction
    python tools/prep_assets.py props <props image>        -> assets/props/{trough,rack}_{0,1,2}.png (empty/some/full)

The sheep sheet is cut by the cell boxes in CELLS below (pixel boxes on the 1376x768 sheet). Each cell's beige
background and grid lines are flood-filled away from the cell edge, stopping at the sprite's dark outline, then the
sprite is shrunk onto a 2x pixel grid with a small fixed palette so it stays crisp and has hard, all-or-nothing
edges (the desktop layer can't show partial transparency).
"""
import os
import sys

from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

# Cell boxes on the character sheet (x0, y0, x1, y1). All sprites face right; left is mirrored.
CELLS = {
    "stand": (545, 130, 690, 255),
    "walk": [(40, 470, 185, 585), (205, 470, 345, 585), (370, 470, 515, 585), (545, 470, 690, 585)],
    "graze": [(40, 303, 180, 422), (205, 303, 340, 422)],
    "lying": (785, 470, 915, 585),
    "shorn_stand": (372, 635, 500, 748),
    "shorn_walk": [(205, 635, 335, 748), (372, 635, 500, 748)],  # the first sheared cell leaks background: skipped
    "shorn_graze": [(718, 635, 850, 748), (883, 635, 1015, 748)],
    "black": (1212, 470, 1345, 585),
    "black_shorn": (1075, 635, 1210, 748),
}
SHEET_TO_SCREEN = 0.32  # source sheet pixels -> screen pixels for an adult (sheep ~45px long on screen)
SIZE = {"ewe": 1.0, "ram": 1.1, "black": 1.0, "lamb": 0.62, "blacklamb": 0.62}
SHADOW = (58, 66, 20, 255)


def is_background(p):
    """The sheet's beige paper and its grid lines: warm (red well above blue) and fairly light."""
    r, g, b = p[:3]
    return r - b >= 18 and (r * 299 + g * 587 + b * 114) // 1000 >= 120


def cut(sheet, box):
    """Sprite from one cell, background flood-filled away from the cell edge (stops at the outline)."""
    im = sheet.crop(box).convert("RGBA")
    w, h = im.size
    px = im.load()
    stack = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    seen = set()
    while stack:
        x, y = stack.pop()
        if (x, y) in seen or not (0 <= x < w and 0 <= y < h) or not is_background(px[x, y]):
            continue
        seen.add((x, y))
        px[x, y] = (0, 0, 0, 0)
        stack += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    return im.crop(im.getbbox())


def shrink(im, scale):
    """Onto a 2x pixel grid: box-average down to art pixels, snap to a small palette, hard alpha, double up."""
    w, h = max(1, round(im.width * scale / 2)), max(1, round(im.height * scale / 2))
    small = im.resize((w, h), Image.BOX)
    alpha = small.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
    rgb = small.convert("RGB").quantize(16, method=Image.MEDIANCUT, dither=Image.NONE).convert("RGB")
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out.resize((w * 2, h * 2), Image.NEAREST)


def tint_shorn(im, shorn_ref):
    """A shorn-looking copy of a fleece sprite: light wool pixels take the sheared fleece's colour."""
    light = [p for p in shorn_ref.getdata() if p[3] and sum(p[:3]) > 330]
    ref = tuple(sorted(light, key=sum)[len(light) // 2][:3]) if light else (165, 155, 160)
    out = im.copy()
    px = out.load()
    for y in range(out.height):
        for x in range(out.width):
            r, g, b, a = px[x, y]
            if a and r + g + b > 450:
                k = (r + g + b) / 690
                px[x, y] = tuple(min(255, int(c * k)) for c in ref) + (255,)
    return out


def frame_canvas(sprites):
    """Pad every frame of an animal to one size, feet on the bottom row, centred, with a shadow under them."""
    w = max(s.width for s in sprites) + 4
    h = max(s.height for s in sprites) + 4
    out = []
    for s in sprites:
        c = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sx, sy = (w - s.width) // 2, h - 2 - s.height
        sw = int(s.width * 0.9)  # flat shadow: a 2px-tall ellipse under the feet
        for x in range(sw):
            for dy in range(2):
                c.putpixel(((w - sw) // 2 + x, h - 2 + dy), SHADOW)
        c.alpha_composite(s, (sx, sy))
        out.append(c)
    return out


def build_sheep(sheet_path):
    sheet = Image.open(sheet_path).convert("RGB")
    raw = {}
    for name, box in CELLS.items():
        raw[name] = [cut(sheet, b) for b in box] if isinstance(box, list) else cut(sheet, box)
    raw["shorn_lying"] = tint_shorn(raw["lying"], raw["shorn_stand"])

    poses = {  # (woolly, pose) -> source frames, 4 walk frames / 2 graze frames like the game expects
        (1, "stand"): [raw["stand"]], (1, "walk"): raw["walk"], (1, "graze"): raw["graze"], (1, "sick"): [raw["lying"]],
        (0, "stand"): [raw["shorn_stand"]], (0, "walk"): raw["shorn_walk"] * 2,
        (0, "graze"): raw["shorn_graze"], (0, "sick"): [raw["shorn_lying"]],
    }
    black = {(1, p): [raw["black"]] * len(f) for (w, p), f in poses.items() if w}  # one pose: it slides and bobs
    black.update({(0, p): [raw["black_shorn"]] * len(f) for (w, p), f in poses.items() if not w})
    os.makedirs(os.path.join(ASSETS, "sheep"), exist_ok=True)
    count = 0
    for kind, size in SIZE.items():
        table = black if kind.startswith("black") else poses
        lamb = kind.endswith("lamb")
        for (woolly, pose), frames in table.items():
            if lamb and not woolly:
                continue  # lambs are never sheared: they use the woolly art, filed under woolly=0 like the game asks
            sized = frame_canvas([shrink(f, SHEET_TO_SCREEN * size) for f in frames])
            for i, img in enumerate(sized):
                for d, im in ((1, img), (-1, ImageOps.mirror(img))):
                    im.save(os.path.join(ASSETS, "sheep", f"{kind}_{0 if lamb else woolly}_{pose}_{i}_{d}.png"))
                    count += 1
    print(f"wrote {count} frames to {os.path.join(ASSETS, 'sheep')}")


# Prop boxes on the 1376x768 props image (x0, y0, x1, y1); the art there is already 1x pixel art with hard alpha.
PROPS = {"trough": (285, 370, 336, 420), "rack": (336, 370, 372, 410)}


def is_fill(kind, p):
    """The water surface (cool grey) or the hay (warm and light): what empties out as the stock runs down."""
    r, g, b = p[:3]
    lum = (r * 299 + g * 587 + b * 114) // 1000
    return r - b < 15 and lum > 70 if kind == "trough" else r - b > 60 and lum > 110


def prop_levels(kind, full):
    """[empty, some, full]: fill pixels take the prop's darkest tone; 'some' keeps only the lower half of the fill."""
    px = full.load()
    fill = [(x, y) for y in range(full.height) for x in range(full.width) if px[x, y][3] and is_fill(kind, px[x, y])]
    dark = min((px[x, y] for y in range(full.height) for x in range(full.width) if px[x, y][3]), key=lambda c: sum(c[:3]))
    mid = sorted(y for _, y in fill)[len(fill) // 2]
    out = []
    for keep in (lambda y: False, lambda y: y >= mid):
        im = full.copy()
        for x, y in fill:
            if not keep(y):
                im.putpixel((x, y), dark)
        out.append(im)
    return out + [full]


def build_props(src):
    sheet = Image.open(src).convert("RGBA")
    os.makedirs(os.path.join(ASSETS, "props"), exist_ok=True)
    for kind, box in PROPS.items():
        im = sheet.crop(box)
        im = im.crop(im.getbbox())
        alpha = im.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
        im = im.convert("RGB").quantize(16, method=Image.MEDIANCUT, dither=Image.NONE).convert("RGBA")
        im.putalpha(alpha)
        for level, lv in enumerate(prop_levels(kind, im)):
            lv.resize((lv.width * 2, lv.height * 2), Image.NEAREST).save(os.path.join(ASSETS, "props", f"{kind}_{level}.png"))
        if kind == "trough":  # art.WATER must be this, the driver counts it to see a filled trough
            px = im.load()
            water = [px[x, y][:3] for y in range(im.height) for x in range(im.width) if px[x, y][3] and is_fill(kind, px[x, y])]
            print("commonest water tone: #%02x%02x%02x" % max(set(water), key=water.count))
    print(f"wrote 6 props to {os.path.join(ASSETS, 'props')}")


def build_wallpaper(src, size=None):
    if size is None:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        size = (ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1))
    im = Image.open(src).convert("RGB")
    W, H = size
    if im.width * H > im.height * W:  # crop the source to the screen's shape, from the centre
        cw = im.height * W // H
        im = im.crop(((im.width - cw) // 2, 0, (im.width + cw) // 2, im.height))
    else:
        ch = im.width * H // W
        im = im.crop((0, (im.height - ch) // 2, im.width, (im.height + ch) // 2))
    os.makedirs(ASSETS, exist_ok=True)
    im.resize((W, H), Image.NEAREST).save(os.path.join(ASSETS, "farm.png"))  # nearest keeps pixel art crisp
    print(f"wrote {os.path.join(ASSETS, 'farm.png')} at {W}x{H}")


if __name__ == "__main__":
    what, src = sys.argv[1], sys.argv[2]
    if what == "wallpaper":
        build_wallpaper(src, tuple(int(v) for v in sys.argv[3].split("x")) if len(sys.argv) > 3 else None)
    elif what == "sheep":
        build_sheep(src)
    elif what == "props":
        build_props(src)
    else:
        sys.exit(__doc__)
