"""Puts the studio renders (transparent, with their floor shadow) on a soft white sweep, in place.

    .venv/bin/python tools/backdrop.py renders/*.png"""

import sys

import numpy as np
from PIL import Image

for path in sys.argv[1:]:
    im = Image.open(path).convert("RGBA")
    w, h = im.size
    y = np.linspace(0, 1, h)[:, None]
    x = np.linspace(-1, 1, w)[None, :]
    shade = 249 - 22 * np.clip(y - 0.45, 0, 1) - 8 * x * x
    back = Image.fromarray(np.dstack([shade, shade, shade + 1]).clip(0, 255).astype(np.uint8), "RGB").convert("RGBA")
    back.alpha_composite(im)
    back.convert("RGB").save(path)
