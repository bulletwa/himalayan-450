"""The official side picture beside the render framed the same way, then the other renders: renders/real_vs_model.png.
With the maker's 360 degree frames and the t<n> renders present, also renders/turntable_vs_model.png.

    .venv/bin/python tools/compare.py"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
R = ROOT / "renders"
W = 2000
font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf", 34)

real = Image.open(ROOT / "research" / "references" / "views" / "spec-0.png").convert("RGBA")
flat = Image.new("RGBA", real.size, "white")
flat.alpha_composite(real)
real = flat.convert("RGB")
model = Image.open(R / "side.png").convert("RGB").resize(real.size)
rows = []


def label(im, text):
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, d.textlength(text, font) + 24, 46), fill=(255, 255, 255))
    d.text((12, 5), text, font=font, fill=(190, 20, 20))
    return im


def pair(box):
    height = round((box[3] - box[1]) * (W // 2) / (box[2] - box[0]))
    row = Image.new("RGB", (W, height), "white")
    row.paste(label(real.crop(box).resize((W // 2, height), Image.LANCZOS), "Official picture"), (0, 0))
    row.paste(label(model.crop(box).resize((W // 2, height), Image.LANCZOS), "Model"), (W // 2, 0))
    return row


def strip(names):
    ims = [Image.open(R / f"{n}.png").convert("RGB") for n in names]
    height = round(W / sum(i.width / i.height for i in ims))
    row = Image.new("RGB", (W, height), "white")
    at = 0
    for name, im in zip(names, ims):
        im = im.resize((round(height * im.width / im.height), height), Image.LANCZOS)
        row.paste(label(im, name), (at, 0))
        at += im.width
    return row


rows = [pair((280, 120, 1640, 970)), pair((560, 500, 1140, 850)), pair((1100, 230, 1660, 950)), pair((360, 380, 860, 950)),
        strip(["front", "rear"]), strip(["three", "back"]), strip(["left", "nose"]), strip(["engine"])]
sheet = Image.new("RGB", (W, sum(r.height for r in rows) + 8 * len(rows)), (200, 30, 30))
y = 0
for row in rows:
    sheet.paste(row, (0, y))
    y += row.height + 8
sheet.save(R / "real_vs_model.png")
print(sheet.size)


def turntable(frames=(28, 33, 1, 5, 10, 15, 19, 23)):
    """Each 360 degree frame beside the render taken with its camera."""
    source = ROOT / "research" / "references" / "turntable"
    have = [n for n in frames if (source / f"kamet-white{n}.png").exists() and (R / f"t{n}.png").exists()]
    if not have:
        return
    out = Image.new("RGB", (1600, 509 * len(have)), (200, 30, 30))
    for row, n in enumerate(have):
        for side, (path, name) in enumerate(((source / f"kamet-white{n}.png", f"Royal Enfield, frame {n}"), (R / f"t{n}.png", "Model"))):
            im = Image.open(path).convert("RGBA").resize((800, 501), Image.LANCZOS)
            back = Image.new("RGBA", im.size, (245, 245, 245, 255))
            back.alpha_composite(im)
            out.paste(label(back.convert("RGB"), name), (800 * side, 509 * row))
    out.save(R / "turntable_vs_model.png")
    print(out.size)


turntable()
