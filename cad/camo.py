"""Lifts the camouflage off the maker's pictures into godot/assets/camo.png (colour + coverage): the right side
from the official side picture (top half), the left from the 360 degree view of that side (bottom half), both
registered to the official picture so painted panels can sample them where they sit. Private: not committed."""

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "research" / "references" / "views" / "spec-0.png"

# painted panels on the picture, and what lies over them (guard rail and maker's plate)
PAINTED = [[(903, 525), (925, 465), (975, 420), (1040, 372), (1070, 360), (1130, 368), (1185, 396), (1215, 450), (1190, 530), (1160, 552), (1080, 556), (980, 545)],
           [(812, 558), (850, 546), (965, 562), (948, 585), (900, 606), (852, 600)],
           [(436, 458), (520, 455), (640, 473), (715, 488), (705, 520), (640, 512), (560, 494), (450, 482)]]
GUARD = [(1130, 523), (1120, 463), (1147, 417), (1190, 392), (1267, 397), (1313, 413), (1343, 427), (1340, 448), (1310, 462), (1267, 478),
         (1230, 510), (1197, 537), (1157, 540), (1130, 523)]
PLATE = [(1138, 455), (1154, 424), (1170, 421), (1292, 439), (1298, 452), (1282, 468), (1140, 459)]


LEFT_SOURCE = ROOT / "research" / "references" / "turntable" / "kamet-white19.png"
LEFT_DEPTH = (180, 120, 95)  # how far out to the left each painted panel stands, mm


def left_picture(size):
    """Frame 19 of the maker's 360 degree views (the left side), redrawn point for point in the coordinates
    of the official side picture, so both sides are sampled the same way."""
    f, d, h, phi, cu, cv, x0, yaw0 = json.loads((ROOT / "tools" / "turntable.json").read_text())["cam"]
    source = np.array(Image.open(LEFT_SOURCE).convert("RGB").resize((1600, 1002), Image.LANCZOS)
                      .filter(ImageFilter.UnsharpMask(2, 90, 2)))
    width, height = size
    u, v = np.meshgrid(np.arange(width), np.arange(height))
    depth_of = np.full((height, width), float(LEFT_DEPTH[0]))
    for polygon, depth in zip(PAINTED, LEFT_DEPTH):
        region = Image.new("L", size, 0)
        ImageDraw.Draw(region).polygon(polygon, fill=255, outline=255, width=30)
        depth_of[np.array(region) > 0] = depth
    x, z = (u - 545) * 1510 / 860 - x0, 328 + (770 - v) * 1510 / 860 - h
    t = math.radians(180) + yaw0
    away = d + x * math.sin(t) + depth_of * math.cos(t)
    across = x * math.cos(t) - depth_of * math.sin(t)
    ahead = away * math.cos(phi) - z * math.sin(phi)
    up = z * math.cos(phi) + away * math.sin(phi)
    su = np.clip(((cu + f * across / ahead) * 2).round().astype(int), 0, 1599)
    sv = np.clip(((cv - f * up / ahead) * 2).round().astype(int), 0, 1001)
    return Image.fromarray(source[sv, su])


def lift(im, rail, greenness, trim=1):
    """One side's camouflage (colour + coverage) off a picture in the official coordinates."""
    rgb = np.array(im, float)
    where = Image.new("L", im.size, 0)
    draw = ImageDraw.Draw(where)
    for polygon in PAINTED:
        draw.polygon(polygon, fill=255)
    draw.line(GUARD, fill=0, width=rail)
    draw.polygon(PLATE, fill=0)
    lum = rgb @ (0.3, 0.6, 0.1)
    green = rgb[..., 1] - rgb[..., 2]
    # The camouflage is darker than the paint around it. Shading changes slowly, so compare each pixel with
    # the brightest paint nearby rather than with one level.
    if trim > 1:  # stay off the shaded edges of each panel
        where = where.filter(ImageFilter.MinFilter(trim))
    inside = np.array(where) > 0
    paint = Image.fromarray(np.where(inside, lum, 0).astype(np.uint8))
    paint = paint.filter(ImageFilter.MaxFilter(31)).filter(ImageFilter.MinFilter(31)).filter(ImageFilter.GaussianBlur(6))
    ratio = lum / np.maximum(np.array(paint, float), 1)
    mask = inside & (ratio < 0.83) & (lum > 42) & (green > greenness)
    alpha = Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(3))
    alpha = alpha.resize((im.width * 2, im.height * 2), Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.7))
    # two inks, as sampled: an olive and a darker grey green
    broad = np.array(Image.fromarray(np.where(mask, lum, 100).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5)).resize(alpha.size))
    colour = Image.fromarray(np.where((broad < 100)[..., None], np.array((66, 72, 58)), np.array((98, 110, 80))).astype(np.uint8))
    colour.putalpha(alpha)
    return colour


def build(path=ROOT / "godot" / "assets" / "camo.png"):
    im = Image.open(SOURCE).convert("RGB")
    right = lift(im, 17, 2)
    # without the downloaded views, the left side repeats the right
    left = lift(left_picture(im.size), 26, -4, 13) if LEFT_SOURCE.exists() else right
    atlas = Image.new("RGBA", (right.width, right.height * 2))
    atlas.paste(right, (0, 0))
    atlas.paste(left, (0, right.height))
    path.parent.mkdir(exist_ok=True)
    atlas.save(path)
    return path


if __name__ == "__main__":
    print(build())
