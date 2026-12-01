"""Build the farm's assets/ from source images. A dev tool: needs Pillow, numpy and scipy (the app itself doesn't).

    python tools/prep_assets.py wallpaper <image> [WxH]  -> assets/farm.png at screen size (default: this screen)
    python tools/prep_assets.py sheep assets/source       -> assets/sheep.dat for the app (and assets/sheep/*.png
                                                             to look at), from SHEETS
    python tools/prep_assets.py cells <sheet> <out.png>   -> numbered contact sheet, to pick POSES by (row, col)

The sheep sheets are painted sprites on plain paper. Each sprite is found as one blob of ink (small blobs, like
handwritten frame numbers, are skipped) and blobs are grouped into rows by their ground line. Each sprite's paper
and painted shadow get a soft alpha, the paper is unmixed from the soft edge pixels, eyes are painted out, and after
scaling the outline is feathered a little. The app shows each sheep in its own per-pixel-alpha window, so soft edges
really fade into whatever is behind.
"""
import json
import os
import struct
import sys
import zlib

import numpy as np
from scipy import ndimage
from PIL import Image, ImageDraw, ImageFilter, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

SHEETS = {"p": "sheet_poses2.jpg", "w": "sheet_walks.jpg", "a": "sheet_actions.jpg",
          "l": "sheet_lifted.jpg"}  # in assets/source/
LEFT = {"l"}  # sheets painted facing left: mirrored on cutting, so every pose faces right
# Sheets painted bigger and more rendered than the rest: blurred down to the others' brush size and given the
# tones of the same kind's standing frame (see `restyle`).
RENDERED = {"l"}
RESTYLE_BLUR = 0.5  # px of blur per 1x the sheet is painted bigger than the standing frame's sheet
# (kind, pose) -> frames as (sheet, row, col), picked from `cells`. All face right; left is mirrored.
POSES = {
    ("ram", "stand"): [("p", 0, 0)],
    ("ram", "walk"): [("w", 0, c) for c in range(8)],
    ("ram", "graze"): [("p", 1, 3), ("p", 1, 4), ("a", 0, 3)],
    ("ram", "lie"): [("p", 1, 5)],
    ("ram", "front"): [("a", 0, 1)],
    ("ram", "lookback"): [("a", 0, 4)],
    ("ram", "shake"): [("a", 0, 5)],
    ("ram", "butt"): [("a", 0, 6)],
    ("ram", "buck"): [("a", 0, 7)],
    ("ewe", "stand"): [("a", 2, 0)],
    ("ewe", "walk"): [("a", 2, 1), ("a", 2, 2), ("a", 2, 3), ("a", 2, 2)],
    ("ewe", "graze"): [("a", 2, 4), ("a", 2, 7)],
    ("ewe", "shake"): [("a", 2, 5)],
    ("ewe", "scratch"): [("a", 2, 6)],
    ("ewe", "jump"): [("a", 2, 2)],  # no jumping ewe on the sheets: her widest stride reads as a skip in the air
    ("lamb", "stand"): [("p", 4, 9)],
    ("lamb", "walk"): [("w", 2, c) for c in reversed(range(8))],  # painted in walking-backwards order
    ("lamb", "hop"): [("p", 4, 0), ("p", 4, 2)],
    ("lamb", "lie"): [("p", 4, 3)],
    ("lamb", "front"): [("p", 4, 6)],
    ("ram", "lifted"): [("l", 1, 0)],  # held up by the user's cursor
    ("ewe", "lifted"): [("l", 1, 1)],
    ("lamb", "lifted"): [("l", 0, 0)],
}
# Sheets are painted at different sizes: each (sheet, kind) has a standing-ish reference frame scaled to HEIGHT.
REFS = {("p", "ram"): (0, 0), ("w", "ram"): (0, 0), ("a", "ram"): (0, 0), ("a", "ewe"): (2, 0),
        ("p", "lamb"): (4, 9), ("w", "lamb"): (2, 0),
        ("l", "ram"): (1, 0), ("l", "ewe"): (1, 1), ("l", "lamb"): (0, 0)}  # no standing frame: lifted ~ standing height
HEIGHT = {"ram": 124, "ewe": 100, "lamb": 84}  # screen px, hooves to top of the head/horns
FEATHER = 0.8  # screen px: how softly the outline fades out
GRASS_FADE = 0.16  # bottom fraction of a sheep that fades into the grass, as if standing in it...
POSE_FADE = {"lie": 0.4}  # ...more for a sheep lying down, sunk into the grass
GRASS_FLOOR = 0.4  # ...down to this much opacity at the hooves...
GRASS = np.array([170, 159, 64], float)  # ...while taking on the meadow's colour (its median in the pasture band),
# so where a sheep stands in front of another, its legs look hidden by grass rather than see-through
AIRBORNE = {"hop", "buck", "jump", "lifted"}  # feet off the ground: no fade
# The look: every frame's wool colour is matched to LOOK_REF's, so all sheets read as one flock, then given punch.
LOOK_REF = ("ram", "stand")
CONTRAST = 1.12  # 1 = as painted
SHARPEN = 70  # % unsharp mask: brings out the brush strokes
RIM = 4  # screen px: the band inside the outline that fades into the grass...
RIM_DARKEN = 0.18  # ...getting this much darker at the very edge...
RIM_FADE = 0.3  # ...and this much more see-through
WARMTH = 8  # colour levels of late-sun warmth added to the reference wool (red up, blue down), to sit in the meadow's light
SOFT, HARD = 14, 46  # colour distance from paper: below SOFT is paper, above HARD is fully sprite
SHADOW_BAND = 24  # sheet px above the lowest hoof where the painted shadow can be
EYE = 17  # sheet px: lighter features up to this size inside a dark face are eyes
MIN_SPRITE = 70  # sheet px: anything smaller across or tall is a handwritten frame number, not a sheep


def paper_distance(rgb, paper):
    return np.sqrt(((rgb - paper) ** 2).sum(-1))


def find_cells(rgb, paper):
    """[[(x0, y0, x1, y1), ...] per row]: each sprite's box, with a little paper margin."""
    ink = ndimage.binary_dilation(paper_distance(rgb, paper) > HARD, iterations=4)  # join a sprite's brush strokes
    labels, _ = ndimage.label(ink)
    boxes = []
    for sl in ndimage.find_objects(labels):
        y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
        if x1 - x0 >= MIN_SPRITE and y1 - y0 >= MIN_SPRITE:  # skips handwritten frame numbers and specks
            boxes.append((max(0, x0 - 4), max(0, y0 - 4), min(rgb.shape[1], x1 + 4), min(rgb.shape[0], y1 + 4)))
    rows = []  # group into rows: a box joins the row whose bottom edge (the ground line) is close to its own
    for b in sorted(boxes, key=lambda b: b[3]):
        if rows and b[3] - rows[-1][-1][3] < 60:
            rows[-1].append(b)
        else:
            rows.append([b])
    return [sorted(r) for r in rows]


def no_eyes(cell, alpha):
    """Sheep here have no eyes: inside the dark face, wipe out small features lighter than the face (eyes, glints,
    eye rims) with a greyscale opening, keeping the face's broad shading."""
    lum = cell @ [0.299, 0.587, 0.114]
    dark = (lum < 75) & (alpha >= 0.5)
    face = ndimage.binary_fill_holes(ndimage.binary_closing(dark, iterations=3))
    face = ndimage.binary_opening(face, iterations=EYE // 2)  # heads, not thin legs
    face = ndimage.binary_erosion(face, iterations=2)  # leave the face's own edge alone
    if face.any():
        flat = np.dstack([ndimage.grey_opening(cell[..., i], size=(EYE, EYE)) for i in range(3)])
        cell[face] = flat[face]
    # Eyes at the face's edge (tucked against a horn) aren't surrounded by face: small bright spots whose
    # surroundings are mostly dark face get the face's colour too.
    spots, _ = ndimage.label((lum > 150) & (alpha >= 0.5))
    for i, sl in enumerate(ndimage.find_objects(spots), 1):
        if (spots[sl] == i).sum() > EYE * EYE:
            continue
        box = (slice(max(0, sl[0].start - 8), sl[0].stop + 8), slice(max(0, sl[1].start - 8), sl[1].stop + 8))
        me = spots[box] == i
        ring = ndimage.binary_dilation(me, iterations=5) & ~me
        if dark[box][ring].mean() >= 0.4:
            grown = ndimage.binary_dilation(me, iterations=2) & ~dark[box]  # the eye and its pale rim
            cell[box][grown] = np.median(cell[box][ring & dark[box]], 0)


def cut(rgb, paper, box):
    """RGBA float sprite: paper and the painted ground shadow get soft alpha by their distance from paper."""
    x0, y0, x1, y1 = box
    cell = rgb[y0:y1, x0:x1].copy()  # no_eyes paints into it: never into the sheet, or a second cut differs
    d = paper_distance(cell, paper)
    alpha = np.clip((d - SOFT) / (HARD - SOFT), 0, 1)
    # The painted shadow (neutral mid grey around the feet) would turn into a solid grey disc: drop it.
    lum = cell @ [0.299, 0.587, 0.114]
    dark_rows = np.nonzero((lum < 70).sum(1) >= 3)[0]
    feet = dark_rows.max() if len(dark_rows) else len(lum)
    shadow = (lum > 95) & (lum < 225) & (np.ptp(cell, -1) < 40)
    shadow[:max(0, feet - SHADOW_BAND)] = False
    alpha[shadow] = 0
    # Only the sheep itself: drop bits of neighbouring cells or frame numbers caught in the box.
    blobs, n = ndimage.label(alpha >= 0.5)
    if n > 1:
        sizes = ndimage.sum(np.ones_like(alpha), blobs, range(1, n + 1))
        alpha[np.isin(blobs, 1 + np.nonzero(sizes < 0.05 * sizes.max())[0])] = 0
    # Background = not-fully-sprite regions touching the edge or holding real paper (gaps between legs).
    # Paper-ish spots inside the wool that hold no paper stay solid.
    no_eyes(cell, alpha)
    labels, n = ndimage.label(alpha < 1)
    keep = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])))
    keep |= set(np.unique(labels[alpha == 0]))
    outside = np.isin(labels, [k for k in keep if k])
    alpha = np.where(outside, alpha, 1.0)
    a = np.maximum(alpha, 0.05)[..., None]
    cell = np.clip((cell - paper * (1 - a)) / a, 0, 255)  # a soft edge pixel is sheep * a + paper * (1 - a)
    return np.dstack([cell, alpha])


def restyle(sp, ref, blur):
    """Make a more detailed sprite read like `ref`: soften fine strokes, then remap its brightness so it has the
    same spread of tones as `ref` (keeping each pixel's hue), with the dark face and legs turned neutral charcoal."""
    a = sp[..., 3]
    _, (iy, ix) = ndimage.distance_transform_edt(~(a > 0.5), return_indices=True)
    rgb = sp[iy, ix, :3]  # filled outside, so the blur doesn't pull paper into the edge
    rgb = np.dstack([ndimage.gaussian_filter(rgb[..., i], blur) for i in range(3)])
    lum = rgb @ [0.299, 0.587, 0.114]
    q = np.linspace(0, 100, 101)
    new = np.interp(lum, np.percentile(lum[a > 0.9], q), np.percentile((ref[..., :3] @ [0.299, 0.587, 0.114])[ref[..., 3] > 0.9], q))
    rgb = rgb * (new / np.maximum(lum, 1))[..., None]
    grey = np.clip((120 - new) / 40, 0, 1)[..., None]  # 1 at the darkest: no brown tint on faces and legs
    rgb = rgb * (1 - grey) + new[..., None] * grey
    return np.dstack([np.clip(rgb, 0, 255), a])


def finish(sprite, scale):
    """Scale, then a smooth, softly faded outline. Returns a PIL RGBA image cropped to the sprite."""
    h, w = sprite.shape[:2]
    im = Image.fromarray(np.uint8(np.dstack([sprite[..., :3], sprite[..., 3] * 255]).round()))
    im = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)  # premultiplies RGBA itself
    px = np.pad(np.asarray(im, float), ((4, 4), (4, 4), (0, 0)))
    a = px[..., 3] / 255
    a *= np.clip(ndimage.gaussian_filter(a, FEATHER), 0, 1)  # the inside stays solid, the rim fades
    core = px[..., 3] > 240  # the old soft rim is paler than the sheep (paper left in it): edge pixels take colour
    _, (iy, ix) = ndimage.distance_transform_edt(~core, return_indices=True)  # from just inside instead
    px[..., :3] = px[iy, ix, :3]
    im = Image.fromarray(np.dstack([px[..., :3], a * 255]).round().astype(np.uint8))
    return im.crop(Image.fromarray((a > 0.02).astype(np.uint8) * 255).getbbox())


def wool_stats(im):
    """Per-channel mean and spread of the wool (light, solid pixels): what makes two sheets look alike or not."""
    px = np.asarray(im, float)
    wool = (px[..., 3] > 128) & (px[..., :3] @ [0.299, 0.587, 0.114] > 110)
    return px[wool][:, :3].mean(0), px[wool][:, :3].std(0) + 1e-6


def match_wool(im, ref):
    """Shift and scale each channel so this frame's wool matches the reference wool; face and legs follow along."""
    px = np.asarray(im, float).copy()
    mean, std = wool_stats(im)
    gain = np.clip(ref[1] / std, 0.7, 1.4)
    px[..., :3] = np.clip((px[..., :3] - mean) * gain + ref[0], 0, 255)
    return Image.fromarray(px.round().astype(np.uint8))


def punchy(im):
    """A little contrast, the brush strokes inside the wool sharpened, and the rim faded into the grass."""
    px = np.asarray(im, float).copy()
    solid = px[..., 3] > 128
    # Fill the see-through area with the nearest sheep colour first: sharpening against the black there is what
    # put a bright white ring round the wool.
    _, (iy, ix) = ndimage.distance_transform_edt(~solid, return_indices=True)
    px[..., :3] = px[iy, ix, :3]
    rgb = Image.fromarray(px[..., :3].round().astype(np.uint8))
    px[..., :3] = np.asarray(rgb.filter(ImageFilter.UnsharpMask(radius=1.5, percent=SHARPEN, threshold=2)), float)
    px[..., :3] = np.clip((px[..., :3] - 128) * CONTRAST + 128, 0, 255)
    # The outer RIM px get a bit darker and more see-through, so the wool softens into the grass instead of ending
    # on its brightest colour.
    t = np.clip(1 - ndimage.distance_transform_edt(solid) / RIM, 0, 1)[..., None]
    px[..., :3] *= 1 - RIM_DARKEN * t
    px[..., 3:] *= 1 - RIM_FADE * t
    return Image.fromarray(px.round().astype(np.uint8))


def in_grass(im, fade=GRASS_FADE):
    """Fade the bottom `fade` of the picture (hooves, lower legs) so the sheep seems to stand in the grass."""
    px = np.asarray(im, float).copy()
    h = px.shape[0]
    t = np.clip((np.arange(h) - h * (1 - fade)) / (h * fade), 0, 1)  # 0 above the band, 1 at the hooves
    t = (t * t * (3 - 2 * t))[:, None, None]  # smoothstep: no visible line where the fade starts
    px[..., :3] += (GRASS - px[..., :3]) * t * 0.85
    px[..., 3:] *= 1 - t * (1 - GRASS_FLOOR)
    return Image.fromarray(px.round().astype(np.uint8))


def pad(frames):
    """Pad one pose's frames to a common size: feet on the bottom row, body centred.
    The body is the top 60% of the sprite, so swinging legs don't make the sheep slide back and forth."""
    def body_x(f):
        a = np.asarray(f)[: int(f.height * 0.6), :, 3] > 128
        return np.nonzero(a)[1].mean()
    half = max(max(body_x(f), f.width - body_x(f)) for f in frames)
    w, h = int(2 * half) + 2, max(f.height for f in frames)
    out = []
    for f in frames:
        c = Image.new("RGBA", (w, h))
        c.paste(f, (round(w / 2 - body_x(f)), h - f.height))
        out.append(c)
    return out


def load(sheet_path):
    rgb = np.asarray(Image.open(sheet_path).convert("RGB"), float)
    paper = np.median(rgb[:20, :20].reshape(-1, 3), 0)
    return rgb, paper, find_cells(rgb, paper)


def build_cells(sheet_path, out):
    """Contact sheet with every found cell boxed and numbered row,col."""
    im = Image.open(sheet_path).convert("RGB")
    _, _, rows = load(sheet_path)
    d = ImageDraw.Draw(im)
    for r, row in enumerate(rows):
        for c, box in enumerate(row):
            d.rectangle(box, outline=(220, 0, 0), width=3)
            d.text((box[0] + 6, box[1] + 4), f"{r},{c}", fill=(220, 0, 0))
    im.save(out)
    print(f"{len(rows)} rows: {[len(r) for r in rows]} cells -> {out}")


def build_sheep(src_dir):
    sheets = {k: load(os.path.join(src_dir, f)) for k, f in SHEETS.items()}

    def height(sp):
        ys = np.nonzero((sp[..., 3] >= 0.5).any(1))[0]
        return ys[-1] - ys[0] + 1

    def sprite(key, r, c, kind):
        rgb, paper, rows = sheets[key]
        sp = cut(rgb, paper, rows[r][c])
        if key in LEFT:
            sp = sp[:, ::-1]
        if key in RENDERED:
            ref = sprite(*POSES[(kind, "stand")][0], kind)
            sp = restyle(sp, ref, RESTYLE_BLUR * height(sp) / height(ref))
        return sp

    scale = {(k, kind): HEIGHT[kind] / height(sprite(k, r, c, kind)) for (k, kind), (r, c) in REFS.items()}
    out_dir = os.path.join(ASSETS, "sheep")
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        os.remove(os.path.join(out_dir, f))
    k, r, c = POSES[LOOK_REF][0]
    ref = wool_stats(finish(sprite(k, r, c, LOOK_REF[0]), scale[(k, LOOK_REF[0])]))
    ref = (ref[0] + [WARMTH, WARMTH * 0.3, -WARMTH], ref[1])
    index, pixels = [], []
    for (kind, pose), cells in POSES.items():
        frames = [finish(sprite(k, r, c, kind), scale[(k, kind)]) for k, r, c in cells]
        for i, im in enumerate(pad(frames)):
            im = punchy(match_wool(im, ref))
            if pose not in AIRBORNE:
                im = in_grass(im, POSE_FADE.get(pose, GRASS_FADE))
            for d, img in ((1, im), (-1, ImageOps.mirror(im))):
                img.save(os.path.join(out_dir, f"{kind}_{pose}_{i}_{d}.png"))
                px = np.asarray(img, float)
                bgra = np.dstack([px[..., 2::-1] * px[..., 3:] / 255, px[..., 3]])  # premultiplied, as Windows wants
                index.append([kind, pose, i, d, img.width, img.height])
                pixels.append(bgra.round().astype(np.uint8).tobytes())
    head = json.dumps(index).encode()
    with open(os.path.join(ASSETS, "sheep.dat"), "wb") as f:
        f.write(struct.pack("<I", len(head)) + head + zlib.compress(b"".join(pixels), 9))
    print(f"wrote {len(index)} frames to {out_dir} and assets/sheep.dat")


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
    im.resize((W, H), Image.LANCZOS).save(os.path.join(ASSETS, "farm.png"))
    print(f"wrote {os.path.join(ASSETS, 'farm.png')} at {W}x{H}")


if __name__ == "__main__":
    what, src = sys.argv[1], sys.argv[2]
    if what == "wallpaper":
        build_wallpaper(src, tuple(int(v) for v in sys.argv[3].split("x")) if len(sys.argv) > 3 else None)
    elif what == "sheep":
        build_sheep(src)
    elif what == "cells":
        build_cells(src, sys.argv[3])
    else:
        sys.exit(__doc__)
