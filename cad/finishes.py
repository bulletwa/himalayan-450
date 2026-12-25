"""Surface finishes, shared by the viewer and the renders (copied into bike.json).

Colours are sRGB, read off the official picture. `grain` is the size in mm of a surface texture and
`depth` its height; `wear` varies the roughness a little so large faces do not look like one flat value."""

F = lambda colour=None, metal=0.0, rough=0.5, coat=0.0, coat_rough=0.1, grain=0.0, depth=0.0, wear=0.08, alpha=1.0, camo=False, spec=0.5: dict(
    colour=colour, metal=metal, rough=rough, coat=coat, coat_rough=coat_rough, grain=grain, depth=depth, wear=wear, alpha=alpha,
    camo=camo, spec=spec)

FINISHES = {
    # painted bodywork: satin base under a clear coat
    "paint": F((0.665, 0.675, 0.595), metal=0.35, rough=0.40, coat=0.55, coat_rough=0.14, camo=True),
    "olive": F((0.27, 0.29, 0.22), metal=0.45, rough=0.42, coat=0.25),
    "powder": F((0.075, 0.078, 0.082), metal=0.3, rough=0.46, grain=0.7, depth=0.03),
    "gloss_black": F((0.028, 0.030, 0.034), metal=0.2, rough=0.22, coat=0.8, coat_rough=0.06),
    "engine_black": F((0.165, 0.17, 0.18), metal=0.68, rough=0.35, grain=1.6, depth=0.10),
    "fin": F((0.20, 0.205, 0.21), metal=0.72, rough=0.30, grain=1.6, depth=0.08),
    "plastic": F((0.070, 0.073, 0.077), rough=0.48, grain=1.1, depth=0.07),
    "plate_plastic": F((0.17, 0.18, 0.185), rough=0.55, grain=1.0, depth=0.05),
    "rubber": F((0.052, 0.053, 0.055), rough=0.74, grain=1.8, depth=0.05, spec=0.35),
    "tyre": F((0.068, 0.070, 0.073), rough=0.66, grain=1.4, depth=0.10, wear=0.16, spec=0.35),
    "tyre_mark": F((0.135, 0.137, 0.14), rough=0.42, spec=0.45),
    "seat": F((0.12, 0.123, 0.126), rough=0.46, grain=3.2, depth=0.35, spec=0.4),
    "stitch": F((0.16, 0.165, 0.16), rough=0.7),
    "chain": F((0.30, 0.29, 0.28), metal=1.0, rough=0.42),
    "chrome": F((0.86, 0.87, 0.88), metal=1.0, rough=0.16),
    "zinc": F((0.66, 0.68, 0.70), metal=1.0, rough=0.34),
    "alu": F((0.60, 0.61, 0.62), metal=1.0, rough=0.44, grain=1.2, depth=0.05),
    "disc": F((0.52, 0.50, 0.53), metal=1.0, rough=0.30, wear=0.2),
    "muffler": F((0.66, 0.655, 0.63), metal=0.9, rough=0.42, grain=0.9, depth=0.03),
    "header": F((0.64, 0.57, 0.45), metal=1.0, rough=0.24, wear=0.22),
    "cat_shield": F((0.72, 0.64, 0.49), metal=1.0, rough=0.36, wear=0.18),
    "sump": F((0.56, 0.575, 0.575), metal=0.85, rough=0.42, grain=1.0, depth=0.06),
    "hub": F((0.17, 0.19, 0.14), metal=0.7, rough=0.38),
    "decal_white": F((0.86, 0.87, 0.88), rough=0.35, coat=0.5),
    "decal_accent": F((0.50, 0.54, 0.40), metal=0.3, rough=0.4),
    "decal_grey": F((0.30, 0.31, 0.30), metal=0.6, rough=0.4),
    "red": F((0.78, 0.09, 0.09), rough=0.12, coat=1.0, coat_rough=0.03),
    "purple": F((0.45, 0.14, 0.33), rough=0.25, coat=0.8),
    "mirror": F((0.90, 0.92, 0.94), metal=1.0, rough=0.03, wear=0.0),
    "smoked": F((0.10, 0.12, 0.14), rough=0.04, coat=1.0, coat_rough=0.02, alpha=0.42, wear=0.0),
    "lens": F((0.86, 0.90, 0.94), rough=0.02, coat=1.0, coat_rough=0.01, alpha=0.16, wear=0.0),
    "led": F((0.93, 0.95, 0.97), metal=0.3, rough=0.15),
    "amber_lens": F((0.80, 0.82, 0.84), metal=0.5, rough=0.12, coat=1.0),
    "screen_dark": F((0.015, 0.018, 0.022), rough=0.05, coat=1.0, wear=0.0),
    "copper": F((0.75, 0.45, 0.28), metal=1.0, rough=0.35),
    "hidden": F(rough=0.55),
}
