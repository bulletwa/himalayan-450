"""Where each catalogue part goes and what it looks like.

Bike coordinates in mm: x forward from the rear axle, y to the left, z up from the ground, with the
suspension fully extended. Shapes and positions are estimates from diagrams and photos, not drawings.

A rule is (name regex, function). The function returns a list of items for one catalogue row.
"""

import math
import tomllib
from pathlib import Path

import dress as D
import shapes as s

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    return tomllib.load(open(ROOT / "params" / f"{name}.toml", "rb"))


chassis, tyres, model, engine, drive = (load(n) for n in ("chassis", "tyres", "model", "engine", "drivetrain"))
RF = tyres["front"]["nominal_radius"]["value"] * 1000
RR = tyres["rear"]["nominal_radius"]["value"] * 1000
WB = chassis["geometry"]["wheelbase"]["value"]
RAKE = math.radians(chassis["geometry"]["rake"]["value"])
TRAIL = chassis["geometry"]["trail"]["value"]
PIVOT = (model["layout"]["swingarm_pivot_x"]["value"], 0, model["layout"]["swingarm_pivot_z"]["value"])
HEAD_Z = model["layout"]["steering_head_z"]["value"]
HEAD = (WB + TRAIL - HEAD_Z * math.tan(RAKE), 0, HEAD_Z)
REAR = (0, 0, RR)
FRONT = (WB, 0, RF)
OUTPUT = (PIVOT[0] + model["layout"]["countershaft_ahead_of_pivot"]["value"], 0, PIVOT[2] + model["layout"]["countershaft_above_pivot"]["value"])
CRANK = (PIVOT[0] + model["layout"]["crank_ahead_of_pivot"]["value"], 0, PIVOT[2] + model["layout"]["crank_above_pivot"]["value"])
LEAN = math.radians(engine["geometry"]["cylinder_lean"]["value"])
AXIS = (math.sin(LEAN), 0, math.cos(LEAN))      # cylinder
FWD = (math.cos(LEAN), 0, -math.sin(LEAN))      # across the cylinder, towards the front
UP_FORK = (-math.sin(RAKE), 0, math.cos(RAKE))
STROKE = engine["geometry"]["stroke"]["value"]
ROD = engine["geometry"]["rod_length"]["value"]
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)

# body numbers of the physics model
FRAME, FORK, LOWER, FWHEEL, SWING, RWHEEL = 0, 2, 3, 4, 5, 6


def add(a, *terms):
    for k, v in terms:
        a = tuple(p + k * q for p, q in zip(a, v))
    return a


def cyl(along, forward=0.0, y=0.0):
    """Point in the engine: distance up the cylinder axis from the crank, forward of it, and lateral."""
    return add(CRANK, (along, AXIS), (forward, FWD), (y, Y))


def fork(t, y=0.0):
    """Point along a fork leg, t mm up from the front axle."""
    return add(FRONT, (t, UP_FORK), (y, Y))


def shaft_between(a, ra, rb, centres_b, b):
    """Point at distance ra from a and rb from b in the XZ plane (the upper solution)."""
    dx, dz = b[0] - a[0], b[2] - a[2]
    d = math.hypot(dx, dz)
    along = (ra * ra - rb * rb + d * d) / (2 * d)
    h = math.sqrt(max(ra * ra - along * along, 0))
    return (a[0] + along * dx / d - h * dz / d, 0, a[2] + along * dz / d + h * dx / d)


# Primary reduction 73/36 at module 2 and a 65 mm gearbox fix the clutch shaft position.
CLUTCH = shaft_between(CRANK, 109.0, 65.0, None, OUTPUT)


def item(shape, at, material, body=FRAME, axis=Z, group="misc", mass=None, shell=None, conf="estimated", cut=False, motion=None, spin=0.0, colour=None,
         visual=None, finish=None, hide=False):
    """One physical piece. `mass` in grams overrides volume times density; `shell` is a wall thickness in mm.

    `visual` (a surface.Mesh in bike coordinates) and `finish` (see finishes.py) change only how it looks."""
    return dict(shape=shape, at=at, material=material, body=body, axis=axis, group=group, mass=mass, shell=shell,
                conf=conf, cut=cut, motion=motion, spin=spin, colour=colour,
                visual=visual, finish=finish, hide=hide)


def both(shape, at, material, **kw):
    """A mirrored pair."""
    x, y, z = at
    return [item(shape, (x, y, z), material, **kw), item(shape, (x, -y, z), material, **kw)]


def ring_of(shape, centre, radius, count, material, axis=Y, phase=0.0, **kw):
    """`count` copies on a circle in the plane normal to Y."""
    return [item(shape, (centre[0] + radius * math.cos(phase + 2 * math.pi * i / count), centre[1],
                         centre[2] + radius * math.sin(phase + 2 * math.pi * i / count)), material, axis=axis, **kw)
            for i in range(count)]


def wheel(r):
    """Catalogue rows shared by both wheels are written per wheel."""
    body, c = (FWHEEL, FRONT) if r == "front" else (RWHEEL, REAR)
    return body, c, "front wheel" if r == "front" else "rear wheel"


def spokes(centre, body, group, rim_radius, hub_radius, hub_half, mass):
    out = []
    for i in range(36):
        a = 2 * math.pi * i / 36
        side = 1 if i % 2 else -1
        b = a + (1.2 if (i // 2) % 2 else -1.2)  # nearly tangent to the hub, alternate spokes opposed
        hub = (centre[0] + hub_radius * math.cos(b), side * hub_half, centre[2] + hub_radius * math.sin(b))
        outer = (centre[0] + rim_radius * math.cos(a), side * 8, centre[2] + rim_radius * math.sin(a))
        rel = tuple(round(o - h, 2) for o, h in zip(outer, hub))
        out.append(item(s.tube(((0, 0, 0), rel), 4.8), hub, "steel_tube", body=body, group=group, axis=Z, mass=mass, colour=(0.82, 0.83, 0.85), finish="chrome"))
    return out


def hub_heads(centre, body, group, radius, half):
    """The bright spoke heads round each hub flange."""
    return [item(s.cylinder(8, 4), (centre[0] + radius * math.cos(a), k * half, centre[2] + radius * math.sin(a)), "steel_tube",
                 body=body, group=group, axis=Y, mass=1, colour=BRIGHT) for k in (1, -1) for a in (2 * math.pi * i / 18 for i in range(18))]


def nipples(centre, body, group, rim_radius):
    return [item(s.cylinder(7, 14, 3.5), (centre[0] + rim_radius * math.cos(a), 8 if i % 2 else -8, centre[2] + rim_radius * math.sin(a)),
                 "steel_tube", body=body, group=group, axis=(math.cos(a), 0, math.sin(a)))
            for i, a in enumerate(2 * math.pi * k / 36 for k in range(36))]


def rel_tube(points, diameter, material, bore=0.0, **kw):
    """Tube given in bike coordinates."""
    origin = points[0]
    local = tuple(tuple(round(p - o, 2) for p, o in zip(point, origin)) for point in points)
    return item(s.tube(local, diameter, bore), origin, material, **kw)


def mirrored_tube(points, diameter, material, bore=0.0, **kw):
    return [rel_tube([(x, k * y, z) for x, y, z in points], diameter, material, bore, **kw) for k in (1, -1)]


def panel(sections, material, shell, group, body=FRAME, **kw):
    """Lofted bodywork given in bike coordinates."""
    x0, z0 = sections[0][0], sections[0][1]
    local = tuple((x - x0, z - z0, w, h) for x, z, w, h in sections)
    return item(s.lofted(local), (x0, 0, z0), material, body=body, group=group, shell=shell, **kw)


def side_panel(points, y, thick, material, group, body=FRAME, **kw):
    """A flat pressing on one side, outline given as XZ points."""
    from build123d import Face, Vector, Wire, extrude
    x0, z0 = points[0]
    face = Face(Wire.make_polygon([Vector(x - x0, -thick / 2, z - z0) for x, z in points], close=True))
    return item(extrude(face, thick, dir=(0, 1, 0)), (x0, y, z0), material, body=body, group=group, **kw)


# The official side picture (research/references/views/spec-0.png) maps onto bike coordinates through the
# wheelbase: the rear axle is at pixel (545, 770) and the front axle 860 px to its right.
PX_PER_MM = 860 / 1510
PAINT, BLACK, TRIM = (0.66, 0.68, 0.60), (0.045, 0.045, 0.05), (0.09, 0.09, 0.095)
SILVER, SEAT, ENGINE_BLACK = (0.66, 0.66, 0.63), (0.07, 0.07, 0.075), (0.06, 0.06, 0.065)


def px(u, v, y=0.0):
    """Bike point for pixel (u, v) of the side picture, at lateral offset y."""
    return (round((u - 545) / PX_PER_MM, 1), y, round(RR + (770 - v) / PX_PER_MM, 1))


def traced(sections, colour, shell=3.0, power=0.6, material="pp_plastic", body=FRAME, group="bodywork", **kw):
    """Rounded bodywork from picture sections (u, v_top, v_bottom, half_width_mm), rear to front."""
    world = [(px(u, 0)[0], (px(u, a)[2] + px(u, b)[2]) / 2, w, (px(u, a)[2] - px(u, b)[2]) / 2) for u, a, b, w in sections]
    x0, z0 = world[0][0], world[0][1]
    local = tuple((round(x - x0, 1), round(z - z0, 1), w, round(h, 1)) for x, z, w, h in world)
    return item(s.rounded(local, power), (x0, kw.pop("y", 0.0), z0), material, body=body, group=group, shell=shell, colour=colour, **kw)


def outline(points, y, thick, colour, material="pp_plastic", group="bodywork", body=FRAME, **kw):
    """A flat pressing whose outline is given in picture pixels."""
    return side_panel([(px(u, v)[0], px(u, v)[2]) for u, v in points], y, thick, material, group, body=body, colour=colour, **kw)


def trace_tube(points, diameter, material="steel_tube", bore=0.0, **kw):
    """Tube through picture points (u, v, y_mm)."""
    return rel_tube([px(u, v, y) for u, v, y in points], diameter, material, bore, **kw)


def arc_guard(centre, radius, start, end, half_width, colour, body, group="bodywork", **kw):
    return item(s.fender(radius, start, end, half_width, 3.0), centre, "pp_plastic", body=body, group=group, shell=3.0, colour=colour, **kw)


def screen_sheet():
    rows = []
    for u, v, half, bow in ((1352, 398, 120, 70), (1330, 320, 105, 55), (1292, 236, 68, 30)):
        x, _, z = px(u, v)
        rows.append(tuple((round(x - bow * k * k, 1), round(half * k, 1), z) for k in (-1, -0.7, -0.35, 0, 0.35, 0.7, 1)))
    origin = rows[0][3]
    local = tuple(tuple(tuple(round(a - b, 1) for a, b in zip(q, origin)) for q in row) for row in rows)
    return item(s.sheet(local, 4.0), origin, "glass", group="bodywork", shell=3.0, colour=(0.20, 0.25, 0.29), visual=D.screen(), finish="smoked")


# Engine and fork finishes, and the parts shaped from the side picture. Widths (y) are estimates.
CASE, BOSS, FIN, MARK = (0.105, 0.108, 0.114), (0.13, 0.133, 0.14), (0.16, 0.163, 0.17), (0.27, 0.28, 0.28)
TYRE, LIP = (0.075, 0.078, 0.082), (0.27, 0.28, 0.3)
BRIGHT, DARK, LETTERS, SUMP = (0.62, 0.63, 0.64), (0.05, 0.05, 0.055), (0.86, 0.87, 0.88), (0.56, 0.57, 0.58)


def smooth(points, closed=True, steps=4):
    """Round a traced polyline off: a Catmull-Rom curve through the same points."""
    n, out = len(points), []
    at = lambda i: points[i % n] if closed else points[min(max(i, 0), n - 1)]
    for i in range(n if closed else n - 1):
        a, b, c, d = (at(i + k) for k in (-1, 0, 1, 2))
        for j in range(steps):
            f = j / steps
            out.append(tuple(round(0.5 * (2 * q + (r - p) * f + (2 * p - 5 * q + 4 * r - w) * f * f + (3 * q - p - 3 * r + w) * f ** 3), 2)
                             for p, q, r, w in zip(a, b, c, d)))
    return out if closed else out + [points[-1]]


def mould(pixels, levels, colour, mass, material="aluminium_cast", group="engine", body=FRAME, cut=None, **kw):
    """A casting or moulding: an outline in picture pixels carried across the bike through ((y, scale), ...)."""
    pts = [px(u, v) for u, v in pixels]
    x0, z0 = pts[0][0], pts[0][2]
    local = tuple((round(x - x0, 1), round(z - z0, 1)) for x, _, z in pts)
    return item(s.slab(local, tuple(levels)), (x0, 0, z0), material, body=body, group=group, mass=mass, colour=colour,
                cut=group == "engine" if cut is None else cut, **kw)


def boss(u, v, diameter, y0, y1, colour, mass, material="aluminium_cast", group="engine", body=FRAME, cut=None, **kw):
    """A round boss, plug or bolt head standing across the bike between y0 and y1."""
    return item(s.cylinder(diameter, abs(y1 - y0)), px(u, v, (y0 + y1) / 2), material, body=body, group=group, mass=mass,
                colour=colour, axis=Y, cut=group == "engine" if cut is None else cut, **kw)


def screws(pixels, y0, y1, diameter=11.0, **kw):
    """Bright screw heads seen on a cover."""
    return [boss(u, v, diameter, y0, y1, BRIGHT, 3, material="steel_tube", **kw) for u, v in pixels]


def letters(string, u, v, y, width, height, angle, colour, mass, group="bodywork", body=FRAME, **kw):
    """Raised lettering facing out of whichever side y is on."""
    return item(s.lettering(string, width, height, angle, y > 0), px(u, v, y), "pp_plastic", body=body, group=group,
                mass=mass, colour=colour, **kw)


def teeth_pair(gear_no):
    t = drive["teeth"]
    a, b = ((37, 12), (35, 17), (32, 20), (27, 21), (25, 23), (23, 24))[gear_no - 1]
    return a, b, 2 * 65.0 / (a + b)


def gearbox_gear(which, n, y):
    driven, drv, module = teeth_pair(n)
    teeth, centre = (driven, OUTPUT) if which == "driven" else (drv, CLUTCH)
    return [item(s.gear(teeth, round(module, 3), 11, 22), (centre[0], y, centre[2]), "steel_alloy_case", axis=Y, group="transmission",
                 motion={"kind": "spin", "centre": centre, "ratio": "output" if which == "driven" else "clutch"}, conf="estimated")]


GEAR_Y = {1: -38, 2: 34, 3: -6, 4: 8, 5: -22, 6: 20}


def spin(centre, ratio):
    return {"kind": "spin", "centre": centre, "ratio": ratio}


def engine_group(motion):
    return dict(group="engine", motion=motion)


def linkage_points():
    link = {k: v["value"] for k, v in model["linkage"].items()}
    rel = lambda x, z: (PIVOT[0] + link[x], 0, PIVOT[2] + link[z])
    return rel("arm_point_x", "arm_point_z"), rel("rocker_pivot_x", "rocker_pivot_z"), rel("shock_top_x", "shock_top_z"), link


def rocker_points():
    """Rocker arm joints with the suspension extended (same construction as the physics linkage)."""
    arm, pivot, top, link = linkage_points()
    a, b, length = link["rocker_link_arm"], link["rocker_shock_arm"], link["link_length"]
    d = (arm[0] - pivot[0], arm[2] - pivot[2])
    dist = math.hypot(*d)
    ang = math.atan2(d[1], d[0]) + math.acos((a * a + dist * dist - length * length) / (2 * a * dist))
    joint = (pivot[0] + a * math.cos(ang), 0, pivot[2] + a * math.sin(ang))
    ang2 = ang + link["rocker_angle"]
    shock = (pivot[0] + b * math.cos(ang2), 0, pivot[2] + b * math.sin(ang2))
    return arm, pivot, top, joint, shock


def frame_tubes():
    """Frame tubes as (path, outside diameter, bore), used here and by the stress analysis."""
    head_u = lambda t: add(HEAD, (t, UP_FORK))
    top, bottom = head_u(75), head_u(-85)

    def pair(points, od, bore):
        return [([(x, k * y, z) for x, y, z in points], od, bore) for k in (1, -1)]

    cross = [([(x, -118, z), (x, 118, z)], 30, 25) for x, z in ((PIVOT[0] + 10, PIVOT[2] - 90), (640, 800), (660, 690))]
    return {
        "main": [([head_u(-95), head_u(90)], 62, 55)]
        + pair([(top[0] - 10, 28, top[2] - 15), (880, 105, 860), (650, 125, 720), (PIVOT[0] + 5, 118, PIVOT[2] + 30), (PIVOT[0] + 10, 118, PIVOT[2] - 90)], 48, 43)
        + pair([(bottom[0] - 10, 25, bottom[2]), (975, 75, 800), (900, 112, 690)], 34, 30)
        + pair([(880, 105, 860), (640, 90, 800), (600, 85, 760), (650, 125, 720)], 28, 24)
        + cross,
        "rear subframe": pair([(640, 90, 800), (420, 92, 840), (140, 80, 905), (-40, 70, 920)], 28, 24)
        + pair([(PIVOT[0] + 20, 110, 640), (380, 100, 740), (140, 80, 900)], 25, 21),
    }


ROCKER_THICKNESS = 10.0
ROCKER_BOSSES = (72.0, 40.0, 40.0)  # diameters at the pivot, link joint and shock eye


def rocker_outline():
    """Outline of a rocker plate in the XZ plane: the hull of its three bosses, sized by the stress check."""
    _, pivot, _, joint, shock = rocker_points()
    points = sorted((p[0] + d / 2 * math.cos(a * math.pi / 12), p[2] + d / 2 * math.sin(a * math.pi / 12))
                    for p, d in zip((pivot, joint, shock), ROCKER_BOSSES) for a in range(24))

    def half(seq):
        out = []
        for p in seq:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]

    return half(points) + half(points[::-1])


# ---------------------------------------------------------------------------------------------
# Rules. Order matters: the first match wins.

def rules():
    arm, rocker, shock_top, joint, shock_low = rocker_points()
    head_u = lambda t: add(HEAD, (t, UP_FORK))
    R = []

    def rule(pattern, make):
        R.append((pattern, make))

    # ---- wheels, tyres, brakes ----------------------------------------------------------------
    rule(r"^TYRE.*FRONT", lambda: [item(s.tyre(round(2 * RF), 533, 90), FRONT, "rubber", body=FWHEEL, axis=Y, group="front wheel", mass=4300, colour=TYRE, visual=D.tyre("front"), finish="tyre")])
    rule(r"^TYRE.*REAR", lambda: [item(s.tyre(round(2 * RR), 432, 138), REAR, "rubber", body=RWHEEL, axis=Y, group="rear wheel", mass=6800, colour=TYRE, visual=D.tyre("rear"), finish="tyre")])
    rule(r"^INNER TUBE", lambda: [item(s.oring(540, 40), FRONT, "rubber", body=FWHEEL, axis=Y, group="front wheel", mass=700)])
    rule(r"^RIM TAPE, 20", lambda: [item(s.cylinder(522, 30, 519), FRONT, "rubber", body=FWHEEL, axis=Y, group="front wheel")])
    rule(r"^RIM TAPE 17", lambda: [item(s.cylinder(421, 70, 418), REAR, "rubber", body=RWHEEL, axis=Y, group="rear wheel")])
    rule(r"^RIM FRONT", lambda: [item(s.rim(533, 55), FRONT, "aluminium_cast", body=FWHEEL, axis=Y, group="front wheel", mass=2900, colour=(0.17, 0.18, 0.19), finish="gloss_black")])
    rule(r"^RIM 17", lambda: [item(s.rim(432, 89), REAR, "aluminium_cast", body=RWHEEL, axis=Y, group="rear wheel", mass=3600, colour=(0.17, 0.18, 0.19), finish="gloss_black")])
    rule(r"^HUB FRONT", lambda: [item(s.turned(((22, -60), (40, -60), (40, -50), (74, -46), (74, -39), (34, -34), (34, 34), (74, 39), (74, 46), (40, 50), (40, 60), (22, 60))),
                                     FRONT, "aluminium_cast", body=FWHEEL, axis=Y, group="front wheel", mass=1464, colour=(0.09, 0.11, 0.09), finish="hub")] + hub_heads(FRONT, FWHEEL, "front wheel", 66, 47))
    rule(r"^HUB SPOKED", lambda: [item(s.turned(((27, -75), (48, -75), (48, -62), (88, -58), (88, -50), (46, -42), (46, 42), (88, 50), (88, 58), (48, 62), (48, 75), (27, 75))),
                                      REAR, "aluminium_cast", body=RWHEEL, axis=Y, group="rear wheel", mass=2364, colour=(0.09, 0.11, 0.09), finish="hub")] + hub_heads(REAR, RWHEEL, "rear wheel", 79, 59))
    rule(r"^SPOKE FRONT", lambda: spokes(FRONT, FWHEEL, "front wheel", 252, 70, 43, 656.9 / 36))
    rule(r"^SPOKE WHEEL", lambda: spokes(REAR, RWHEEL, "rear wheel", 200, 84, 54, 489.8 / 36))
    rule(r"^NIPPLE", lambda: nipples(FRONT, FWHEEL, "front wheel", 250) + nipples(REAR, RWHEEL, "rear wheel", 198))
    rule(r"FRONT BRAKE DISC", lambda: [item(s.brake_band(320, 220, 5, 36), add(FRONT, (68, Y)), "stainless", body=FWHEEL, axis=Y, group="brakes", mass=1800, colour=(0.72, 0.69, 0.73), finish="disc"),
                                             item(s.carrier(222, 100, 4, 9), add(FRONT, (68, Y)), "stainless", body=FWHEEL, axis=Y, group="brakes", mass=532.8, colour=DARK, visual=D.carrier(FRONT, 68, 111, 50, 9), finish="gloss_black")])
    rule(r"REAR BRAKE DISC", lambda: [item(s.brake_band(270, 180, 5, 30), add(REAR, (-90, Y)), "stainless", body=RWHEEL, axis=Y, group="brakes", mass=1300, colour=(0.72, 0.69, 0.73), finish="disc"),
                                            item(s.carrier(182, 90, 4, 8), add(REAR, (-90, Y)), "stainless", body=RWHEEL, axis=Y, group="brakes", mass=367.3, colour=DARK, visual=D.carrier(REAR, -90, 91, 45, 6), finish="gloss_black")])
    rule(r"^TONER RING", lambda: [item(s.disc(112, 88, 3, 0), add(FRONT, (-64, Y)), "stainless", body=FWHEEL, axis=Y, group="brakes", colour=(0.14, 0.15, 0.15), visual=D.tone_ring(FRONT, -64, 44, 56), finish="powder"),
                                  item(s.disc(150, 120, 3, 0), add(REAR, (-78, Y)), "stainless", body=RWHEEL, axis=Y, group="brakes", visual=D.tone_ring(REAR, -82, 56, 75), finish="powder")])
    rule(r"BOLT.*M8 x 1.25 x 21", lambda: ring_of(s.bolt(8, 21, "button"), add(FRONT, (72, Y)), 70, 6, "stainless", body=FWHEEL, group="front wheel", conf="standard"))
    rule(r"^CALIPER 32", lambda: [mould([(1296, 718), (1322, 714), (1336, 730), (1334, 770), (1322, 786), (1300, 781), (1293, 750)], ((62, 0.9), (72, 1), (96, 1), (104, 0.8)),
                                        (0.1, 0.1, 0.11), 900, group="brakes", body=LOWER),
                                  mould([(566, 700), (580, 690), (598, 703), (600, 728), (584, 736), (570, 722)], ((-112, 0.85), (-102, 1), (-80, 1), (-74, 0.9)),
                                        (0.1, 0.1, 0.11), 650, group="brakes", body=SWING)])
    rule(r"BRAKE PAD ASSEMBLY", lambda: [item(s.box(48, 8, 38, 2), px(1313, 750, 68 + k), "steel_tube", body=LOWER, group="brakes", mass=90) for k in (-9, 9)]
         + [item(s.box(40, 8, 36, 2), px(583, 713, -90 + k), "steel_tube", body=SWING, group="brakes", mass=80) for k in (-9, 9)])
    rule(r"BRACKET ASSEMBLY KIT FRONT", lambda: [item(s.box(130, 8, 40, 3), add(FRONT, (-95, X), (50, Z), (90, Y)), "aluminium_forged", body=LOWER, group="brakes")])
    rule(r"BRACKET ASSEMBLY KIT REAR", lambda: [item(s.box(130, 8, 45, 3), add(REAR, (80, X), (30, Z), (-108, Y)), "aluminium_forged", body=SWING, group="brakes")])
    rule(r"^MASTER CYLINDER FRONT", lambda: [item(s.box(70, 45, 45, 10), add(HEAD, (115, Z), (-60, X), (-260, Y)), "aluminium_cast", body=FORK, group="brakes", mass=350, finish="powder")])
    rule(r"^MASTER CYLINDER REAR", lambda: [item(s.cylinder(34, 95), (PIVOT[0] - 40, -135, 520), "aluminium_cast", group="brakes", mass=250)])
    rule(r"^ABS MODULATOR", lambda: [item(s.box(100, 75, 110, 10), (820, 0, 760), "aluminium_cast", group="brakes", mass=1500)])
    rule(r"BRAKE HOSE KIT 1", lambda: [rel_tube([add(HEAD, (115, Z), (-60, X), (-255, Y)), (1150, -90, 1040), (1000, -40, 880), (840, 0, 800)], 9, "rubber", group="brakes", body=FRAME, visual=D.brake_hoses())])
    rule(r"BRAKE HOSE KIT 2", lambda: [rel_tube([(830, 20, 790), (1050, 70, 900), fork(560, 100), fork(150, 110), add(FRONT, (-126, X), (100, Z), (80, Y))], 9, "rubber", group="brakes", body=FRAME, hide=True)])
    rule(r"BRAKE HOSE KIT 3", lambda: [rel_tube([(PIVOT[0] - 40, -130, 560), (650, -100, 700), (800, -20, 760)], 9, "rubber", group="brakes")])
    rule(r"BRAKE HOSE KIT 4", lambda: [rel_tube([(780, -20, 740), (600, -110, 540), add(PIVOT, (-10, Z), (-125, Y)), add(REAR, (112, X), (80, Z), (-100, Y))], 9, "rubber", group="brakes")])
    rule(r"WHEEL SPEED SENSOR", lambda: [item(s.cylinder(18, 45), add(FRONT, (55, X), (-30, Z), (-70, Y)), "electrical", body=LOWER, axis=Y, group="brakes", mass=60)])
    rule(r"BEARING WHEEL 6004", lambda: [item(s.bearing(20, 42, 12), add(FRONT, (k, Y)), "steel_alloy_case", body=FWHEEL, axis=Y, group="front wheel", conf="standard") for k in (45, -45)])
    rule(r"^BEARING, WHEEL \(RAT", lambda: [item(s.bearing(25, 52, 15), add(REAR, (-52, Y)), "steel_alloy_case", body=RWHEEL, axis=Y, group="rear wheel", conf="standard")])
    rule(r"BEARING, FULL WIDTH HUBS", lambda: [item(s.bearing(25, 52, 15), add(REAR, (k, Y)), "steel_alloy_case", body=RWHEEL, axis=Y, group="rear wheel", conf="standard") for k in (0, 50, 68)])
    rule(r"SEAL WHEEL 44", lambda: [item(s.seal(30, 44, 6), add(FRONT, (k, Y)), "rubber", body=FWHEEL, axis=Y, group="front wheel", conf="standard") for k in (58, -58)])
    rule(r"SEAL WHEEL 42", lambda: [item(s.seal(30, 42, 6), add(REAR, (-68, Y)), "rubber", body=RWHEEL, axis=Y, group="rear wheel", conf="standard")])
    rule(r"SPINDLE - FRONT", lambda: [item(s.cylinder(20, 250, 10), FRONT, "steel_alloy_case", body=LOWER, axis=Y, group="front wheel", mass=473.8)]
         + [boss(1405, 759, 30, k * 120, k * 130, BRIGHT, 14, material="steel_tube", group="front wheel", body=LOWER) for k in (1, -1)]
         + [boss(1405, 759, 13, k * 130, k * 132, DARK, 3, material="steel_tube", group="front wheel", body=LOWER) for k in (1, -1)])
    rule(r"SPINDLE - LONG", lambda: [item(s.cylinder(25, 300, 12), REAR, "steel_alloy_case", body=SWING, axis=Y, group="rear wheel", mass=935)]
         + [boss(545, 770, 32, k * 148, k * 158, BRIGHT, 21, material="steel_tube", group="rear wheel", body=SWING, finish="chrome") for k in (1, -1)])
    rule(r"SPACER WHEEL INTERNAL", lambda: [item(s.cylinder(30, 78, 21), FRONT, "steel_tube", body=FWHEEL, axis=Y, group="front wheel"),
                                           item(s.cylinder(34, 80, 26), REAR, "steel_tube", body=RWHEEL, axis=Y, group="rear wheel")])
    rule(r"SPACER WHEEL STEEL", lambda: [item(s.cylinder(30, 30, 21), add(FRONT, (-78, Y)), "steel_tube", body=LOWER, axis=Y, group="front wheel")])
    rule(r"SPACER WHEEL 17", lambda: [item(s.cylinder(35, 17, 26), add(REAR, (k, Y)), "steel_tube", body=SWING, axis=Y, group="rear wheel") for k in (-112, 122)])
    rule(r"SPACER CUSH", lambda: [item(s.cylinder(34, 20, 26), add(REAR, (88, Y)), "steel_tube", body=RWHEEL, axis=Y, group="rear wheel")])
    rule(r"^CUSH DRIVE BLACK", lambda: [item(s.cylinder(165, 30, 60), add(REAR, (86, Y)), "aluminium_cast", body=RWHEEL, axis=Y, group="rear wheel", mass=900)])
    rule(r"^CUSH RUBBER", lambda: ring_of(s.box(34, 24, 30, 6), add(REAR, (72, Y)), 52, 6, "rubber", body=RWHEEL, group="rear wheel"))
    rule(r"DUST SEAL - RD", lambda: [item(s.seal(45, 62, 6), add(REAR, (102, Y)), "rubber", body=RWHEEL, axis=Y, group="rear wheel")])
    rule(r"^STUD M10", lambda: ring_of(s.bolt(10, 30), add(REAR, (110, Y)), 62, 5, "steel_alloy_case", body=RWHEEL, group="rear wheel", conf="standard"))
    rule(r"^DECAL, WHEEL, FRONT", lambda: [item(s.cylinder(548, 1, 532), add(FRONT, (k, Y)), "pp_plastic", body=FWHEEL, axis=Y, group="front wheel", mass=3, colour=LIP, finish="decal_grey") for k in (29, -29)])
    rule(r"^DECAL, WHEEL, REAR", lambda: [item(s.cylinder(448, 1, 434), add(REAR, (k, Y)), "pp_plastic", body=RWHEEL, axis=Y, group="rear wheel", mass=1.5, colour=LIP, finish="decal_grey") for k in (46, -46)])

    # ---- final drive ---------------------------------------------------------------------------
    pitch = drive["chain"]["pitch"]["value"]
    r_front = pitch / (2 * math.sin(math.pi / 15))
    r_rear = pitch / (2 * math.sin(math.pi / 47))
    rule(r"^SPROCKET 47T", lambda: [item(s.gear(47, round(2 * r_rear / 47, 3), 6, 100), add(REAR, (112, Y)), "steel_alloy_case", body=RWHEEL, axis=Y, group="final drive", conf="standard", visual=D.sprocket(r_rear), finish="powder")])
    rule(r"^FD SPROCKET", lambda: [item(s.gear(15, round(2 * r_front / 15, 3), 6, 22), add(OUTPUT, (112, Y)), "steel_alloy_case", axis=Y, group="final drive", conf="standard", motion=spin(OUTPUT, "output"))])

    def chain_item():
        centre_a, centre_b = (OUTPUT[0], OUTPUT[2]), (REAR[0], REAR[2])
        d = (centre_a[0] - centre_b[0], centre_a[1] - centre_b[1])
        base = math.atan2(d[1], d[0])
        tilt = math.acos((r_rear - r_front) / math.hypot(*d))
        path = [(centre_a[0] + r_front * math.cos(base + a), 0, centre_a[1] + r_front * math.sin(base + a))
                for a in [-tilt + 2 * tilt * i / 8 for i in range(9)]]
        path += [(centre_b[0] + r_rear * math.cos(base + a), 0, centre_b[1] + r_rear * math.sin(base + a))
                 for a in [tilt + (2 * math.pi - 2 * tilt) * i / 18 for i in range(19)]]
        local = tuple(tuple(round(p - o, 2) for p, o in zip(q, path[0])) for q in path)
        return [item(s.chain(local, pitch, 115), add(path[0], (112, Y)), "steel_alloy_case", body=SWING, axis=Z, group="final drive", mass=1900, conf="standard", colour=(0.17, 0.17, 0.18), finish="chain")]

    rule(r"^CHAIN, 520", chain_item)
    rule(r"TAB WASHER M20", lambda: [item(s.washer(21, 36, 1.5), add(OUTPUT, (118, Y)), "steel_tube", axis=Y, group="final drive")])
    rule(r"^NUT M20", lambda: [item(s.nut(20), add(OUTPUT, (126, Y)), "steel_alloy_case", axis=Y, group="final drive", conf="standard")])
    rule(r"^SPACER-ENGINE SPROCKET", lambda: [item(s.cylinder(34, 12, 26), add(OUTPUT, (103, Y)), "steel_tube", axis=Y, group="final drive")])

    # ---- front suspension and steering --------------------------------------------------------
    rule(r"OUTER CASING FORK", lambda: [item(s.cylinder(52, 420, 45), fork(560, k), "aluminium_forged", body=FORK, axis=UP_FORK, group="front suspension", mass=719, colour=DARK) for k in (100, -100)])
    lug = [(1376, 733), (1397, 738), (1428, 752), (1431, 772), (1422, 781), (1400, 778), (1380, 748)]
    for word, k in (("LH", 1), ("RH", -1)):
        rule(rf"SLIDE PIPE ASSEMBLY {word}", lambda k=k: [item(s.cylinder(43, 520, 38), fork(260, k * 100), "stainless", body=LOWER, axis=UP_FORK, group="front suspension", mass=1400),
                                                          mould(lug, ((k * 80, 0.85), (k * 90, 1), (k * 112, 1), (k * 120, 0.82)), (0.09, 0.09, 0.1), 461,
                                                                group="front suspension", body=LOWER)])
    rule(r"^SPRING$", lambda: [item(s.spring(32, 4.5, 420, 30), fork(260, -100), "steel_alloy_case", body=LOWER, axis=UP_FORK, group="front suspension")])
    rule(r"REBOUND SPRING FORK", lambda: [item(s.spring(20, 3, 60, 8), fork(330, 100), "steel_alloy_case", body=LOWER, axis=UP_FORK, group="front suspension")])
    rule(r"DAMPER CARTRIDGE", lambda: [item(s.cylinder(28, 320, 24), fork(400, 100), "aluminium_forged", body=FORK, axis=UP_FORK, group="front suspension")])
    rule(r"PISTON ROD FORK", lambda: [item(s.cylinder(12, 340), fork(230, 100), "stainless", body=LOWER, axis=UP_FORK, group="front suspension")])
    rule(r"^FORK BOLT", lambda: [item(s.bolt(40, 18), fork(775, k), "aluminium_forged", body=FORK, axis=UP_FORK, group="front suspension") for k in (100, -100)])

    def stacked(shape, heights, material, body):
        return lambda: [item(shape, fork(t, k), material, body=body, axis=UP_FORK, group="front suspension", conf="standard") for k in (100, -100) for t in heights]

    rule(r"FORK OIL SEAL", stacked(s.seal(43, 54, 11), (358, 345), "rubber", FORK))
    rule(r"FORK DUST SEAL", stacked(s.seal(43, 55, 6), (337, 332), "rubber", FORK))
    rule(r"FORK SLIDE BUSH", stacked(s.cylinder(47, 15, 43), (375, 470), "steel_tube", FORK))
    rule(r"FORK GUIDE BUSH", stacked(s.cylinder(47, 15, 43), (500, 520), "steel_tube", LOWER))
    rule(r"FORK SEAL SPACER", stacked(s.washer(44, 54, 2), (366, 352), "steel_tube", FORK))
    rule(r"FORK STOPPER RING", stacked(s.oring(43, 2), (380, 384), "steel_alloy_case", FORK))
    rule(r"OIL SEAL STOPPER", stacked(s.oring(52, 2), (363, 341), "steel_alloy_case", FORK))
    rule(r"FORK CAP O-RING", stacked(s.oring(38, 2), (765, 758), "rubber", FORK))
    rule(r"^FORK STOPPER", lambda: [item(s.cylinder(50, 10, 44), fork(520, k), "aluminium_forged", body=FORK, axis=UP_FORK, group="front suspension") for k in (100, -100)])
    rule(r"HEXAGON NUT FORK", lambda: [item(s.nut(12), fork(30, k), "steel_tube", body=LOWER, axis=UP_FORK, group="front suspension") for k in (100, -100)])
    rule(r"HEX SOC HD CAP SCREW, FORK", lambda: [item(s.bolt(8, 25, "socket"), fork(-25, 100), "steel_alloy_case", body=LOWER, axis=(0, 0, -1), group="front suspension", conf="standard")])
    rule(r"COPPER PACKING", lambda: [item(s.washer(8, 14, 1), fork(-18, 100), "copper", body=LOWER, axis=UP_FORK, group="front suspension")])
    rule(r"YOKE LOWER", lambda: [item(s.box(80, 260, 34, 12), head_u(-110), "aluminium_forged", body=FORK, axis=UP_FORK, group="front suspension", mass=1400),
                                 item(s.cylinder(30, 250, 20), head_u(20), "steel_tube", body=FORK, axis=UP_FORK, group="front suspension")])
    rule(r"^YOKE UPPER", lambda: [item(s.box(70, 260, 28, 10), head_u(120), "aluminium_forged", body=FORK, axis=UP_FORK, group="front suspension", mass=800, finish="powder")])
    rule(r"BEARING TAPER ROLLER", lambda: [item(s.bearing(30, 55, 17), head_u(t), "steel_alloy_case", body=FORK, axis=UP_FORK, group="front suspension", conf="standard") for t in (-80, 85)])
    rule(r"LOCKNUT M30", lambda: [item(s.washer(30, 46, 8), head_u(t), "steel_tube", body=FORK, axis=UP_FORK, group="front suspension") for t in (97, 106)])
    rule(r"HEADSTOCK|SEAL STEERING|WASHER TABBED|SPACER RUBBER", lambda: [item(s.washer(31, 56, 3), head_u(-60), "steel_tube", body=FORK, axis=UP_FORK, group="front suspension")])

    # ---- handlebar and controls ---------------------------------------------------------------
    bar_z = HEAD_Z + 125
    bar_x = HEAD[0] - 75
    rule(r"HANDLEBAR VARIABLE", lambda: [rel_tube([(bar_x - 45, -390, bar_z + 40), (bar_x - 20, -190, bar_z + 35), (bar_x, -90, bar_z),
                                                  (bar_x, 90, bar_z), (bar_x - 20, 190, bar_z + 35), (bar_x - 45, 390, bar_z + 40)], 26, "steel_tube", bore=22, body=FORK, group="controls")])
    rule(r"HANDLEBAR ASSEMBLY", lambda: [])
    rule(r"^HAND GRIP|GRIP LH", lambda: [item(s.cylinder(33, 120, 22), (bar_x - 42, k, bar_z + 39), "rubber", body=FORK, axis=Y, group="controls") for k in (340, -340)])
    rule(r"BAR END WEIGHT", lambda: [item(s.cylinder(30, 18), (bar_x - 45, k, bar_z + 40), "steel_alloy_case", body=FORK, axis=Y, group="controls", mass=180, visual=D.bar_end(1 if k > 0 else -1), finish="powder") for k in (400, -400)])
    rule(r"^CLUTCH LEVER( ASSEMBLY)?$", lambda: [rel_tube([(bar_x, 255, bar_z + 35), (bar_x + 55, 290, bar_z + 30), (bar_x + 35, 390, bar_z + 30)], 12, "aluminium_forged", body=FORK, group="controls", finish="powder")])
    rule(r"BRAKE LEVER KIT", lambda: [rel_tube([(bar_x, -255, bar_z + 35), (bar_x + 55, -290, bar_z + 30), (bar_x + 35, -390, bar_z + 30)], 12, "aluminium_forged", body=FORK, group="controls", finish="powder")])
    rule(r"SWITCH CUBE RH|HANDLEBAR SWITCH", lambda: [item(s.box(48, 45, 48, 10), (bar_x - 35, -270, bar_z + 37), "pp_plastic", body=FORK, group="controls", mass=180)])
    rule(r"LEVER BRACKET|HOLDER CLUTCH LEVER|CLAMP LEVER", lambda: [item(s.box(30, 36, 40, 8), (bar_x - 5, 262, bar_z + 35), "aluminium_cast", body=FORK, group="controls")])
    rule(r"MIRROR ASSEMBLY LH", lambda: [rel_tube([(bar_x - 10, 1 * 250, bar_z + 55), px(1128, 180, 1 * 330)], 12, "steel_tube", body=FORK, group="controls", visual=D.mirror_stalk(1), finish="powder"),
                                        item(s.cylinder(105, 28), px(1102, 165, 1 * 345), "pp_plastic", axis=X, body=FORK, group="controls", shell=3, mass=250, colour=BLACK, visual=D.mirror_shell(1), finish="gloss_black")])
    rule(r"MIRROR ASSEMBLY RH", lambda: [rel_tube([(bar_x - 10, -1 * 250, bar_z + 55), px(1128, 180, -1 * 330)], 12, "steel_tube", body=FORK, group="controls", visual=D.mirror_stalk(-1), finish="powder"),
                                        item(s.cylinder(105, 28), px(1102, 165, -1 * 345), "pp_plastic", axis=X, body=FORK, group="controls", shell=3, mass=250, colour=BLACK, visual=D.mirror_shell(-1), finish="gloss_black")])
    rule(r"^RISER|CLAMP UPPER", lambda: [item(s.box(45, 40, 45, 10), (bar_x, k, bar_z - 15), "aluminium_forged", body=FORK, group="controls", finish="powder") for k in (60, -60)])
    rule(r"CABLE CLUTCH", lambda: [rel_tube([(bar_x, 250, bar_z + 30), (1150, 110, 1000), (960, -40, 850), px(1006, 622, -120), px(1000, 645, -165), px(979, 646, -168)], 6, "rubber", group="controls")])
    rule(r"^USB", lambda: [item(s.box(30, 45, 22, 5), (bar_x + 30, 130, bar_z - 10), "electrical", body=FORK, group="electrics", mass=60)])

    # ---- frame and subframe ---------------------------------------------------------------------
    tubes = lambda name, finish=None: lambda: [rel_tube(path, od, "steel_tube", bore=bore, group="frame", finish=finish, visual=D.frame_tube(path, od)) for path, od, bore in frame_tubes()[name]]
    rule(r"MAIN FRAME", tubes("main"))
    rule(r"SUBFRAME REAR", tubes("rear subframe", "olive"))
    rule(r"FRONT SUBFRAME", lambda: mirrored_tube([(HEAD[0] + 40, 30, HEAD_Z + 40), (HEAD[0] + 150, 110, HEAD_Z + 20), (HEAD[0] + 140, 130, HEAD_Z + 190), (HEAD[0] + 90, 90, HEAD_Z + 260)], 18, "steel_tube", bore=14, group="frame", hide=True))
    rule(r"SIDE BAR LH", lambda: [trace_tube([(u, v, 1 * y) for u, v, y in ((1128, 446, 175), (1160, 398, 188), (1215, 384, 200), (1345, 424, 165), (1335, 452, 180),
                                  (1265, 500, 205), (1180, 548, 200), (1135, 540, 165), (1112, 485, 150), (1128, 446, 175))], 24, bore=20, group="frame", mass=450, visual=D.guard(1), finish="powder")])
    rule(r"SIDE BAR RH", lambda: [trace_tube([(u, v, -1 * y) for u, v, y in ((1128, 446, 175), (1160, 398, 188), (1215, 384, 200), (1345, 424, 165), (1335, 452, 180),
                                  (1265, 500, 205), (1180, 548, 200), (1135, 540, 165), (1112, 485, 150), (1128, 446, 175))], 24, bore=20, group="frame", mass=450, visual=D.guard(-1), finish="powder")])
    rule(r"GRAB RAIL ASSY", lambda: [trace_tube([(690, 478, 128), (620, 468, 130), (520, 436, 135), (425, 408, 130), (412, 418, 60), (412, 418, -60),
                                                 (425, 408, -130), (520, 436, -135), (620, 468, -130), (690, 478, -128)], 22, bore=18, group="frame", visual=D.grab_rail(), finish="powder")])
    rule(r"TOP PLATE - GRAB", lambda: [traced([(416, 408, 420, 80), (450, 407, 421, 105), (515, 420, 434, 100)], TRIM, shell=2.0, power=0.35, material="aluminium_cast", group="frame", visual=D.rack_top(), finish="powder")])
    rule(r"SPINDLE SWINGARM", lambda: [item(s.cylinder(18, 290, 9), PIVOT, "steel_alloy_case", axis=Y, group="frame")])
    for word, k in (("RH", -1), ("LH", 1)):
        rule(rf"BRACKET CYL\. HEAD REAR {word}", lambda k=k: [mould([(965, 590), (992, 570), (1032, 566), (1032, 585), (978, 604)], ((k * 116, 1), (k * 123, 1)), DARK, 126.2,
                                                                material="steel_tube", group="frame")] + screws([(992, 580), (1010, 580), (980, 594)], k * 122, k * 129, 16, group="frame"))

    # ---- swingarm, linkage, shock ---------------------------------------------------------------
    rule(r"SWINGARM ASSEMBLY", lambda: [side_panel([(PIVOT[0] + 30, PIVOT[2] + 30), (300, 450), (-35, 355), (-35, 300), (120, 300), (330, 385), (PIVOT[0] + 20, PIVOT[2] - 40)], k, 34, "steel_tube", "rear suspension", body=SWING, shell=2.0) for k in (132, -132)]
         + [rel_tube([(x, -132, z), (x, 132, z)], 50, "steel_tube", bore=45, body=SWING, group="rear suspension") for x, z in ((430, 450),)]
         + [rel_tube([(PIVOT[0], -140, PIVOT[2]), (PIVOT[0], 140, PIVOT[2])], 45, "steel_tube", bore=32, body=SWING, group="rear suspension")])
    rule(r"ASSEMBLY ROCKER", lambda: [side_panel(rocker_outline(), k, ROCKER_THICKNESS, "aluminium_forged", "rear suspension", motion={"kind": "rocker"}, mass=420) for k in (32, -32)])
    rule(r"DRAG LINK", lambda: [rel_tube([(joint[0], k, joint[2]), (arm[0], k, arm[2])], 20, "aluminium_forged", group="rear suspension", motion={"kind": "link"}) for k in (48, -48)])
    rule(r"SHOCK ABSORBER", lambda: [rel_tube([shock_low, shock_top], 46, "aluminium_forged", group="rear suspension", motion={"kind": "shock"}, mass=2600),
                                     item(s.spring(78, 12, round(math.dist(shock_low, shock_top) * 0.62), 8), add(shock_low, (0.2, tuple(b - a for a, b in zip(shock_low, shock_top)))), "steel_alloy_case",
                                          axis=tuple(b - a for a, b in zip(shock_low, shock_top)), group="rear suspension", motion={"kind": "shock"}, mass=1500, colour=SILVER, finish="chrome")])
    rule(r"CHAIN GUARD UPPER", lambda: [side_panel([(560, 560), (300, 520), (20, 510), (20, 495), (300, 500), (560, 540)], 135, 14, "pp_plastic", "final drive", body=SWING, shell=2.5)])
    rule(r"CHAIN GUARD LOWER", lambda: [side_panel([(520, 440), (330, 370), (330, 350), (520, 420)], 135, 14, "pp_plastic", "final drive", body=SWING, shell=2.5)])
    rule(r"HUGGER", lambda: [arc_guard(REAR, RR + 38, 38, 92, 85, BLACK, SWING, group="rear suspension", visual=D.hugger())])
    rule(r"RUBBING STRIP CHAIN|CHAIN RUBBING STRIP|RUBBING BLOCK", lambda: [item(s.box(150, 22, 40, 8), add(PIVOT, (-40, X), (5, Z), (112, Y)), "nylon", body=SWING, group="final drive")])
    rule(r"^ADJUSTER CHAIN", lambda: [item(s.box(60, 14, 22, 4), add(REAR, (-10, X), (k, Y)), "steel_tube", body=SWING, group="rear suspension") for k in (148, -148)])
    rule(r"NEEDLE ROLLER BEARING, 35mm", lambda: [item(s.bearing(25, 35, 16), add(PIVOT, (k, Y)), "steel_alloy_case", body=SWING, axis=Y, group="rear suspension", conf="standard") for k in (105, -105)])
    rule(r"NEEDLE ROLLER BEARING, 29mm", lambda: [item(s.bearing(20, 29, 18), (rocker[0], k, rocker[2]), "steel_alloy_case", axis=Y, group="rear suspension", conf="standard") for k in (20, -20)])
    rule(r"NEEDLE ROLLER BEARING, 26mm", lambda: [item(s.bearing(18, 26, 16), (p[0], 0, p[2]), "steel_alloy_case", axis=Y, group="rear suspension", conf="standard") for p in (arm, joint)])
    rule(r"SLEEVE ROCKER", lambda: [item(s.cylinder(20, 69, 12), rocker, "steel_alloy_case", axis=Y, group="rear suspension", conf="standard")])
    rule(r"SLEEVE DRAG LINK", lambda: [item(s.cylinder(18, 62, 12), joint, "steel_alloy_case", axis=Y, group="rear suspension")])
    rule(r"SEAL ROCKER", lambda: [item(s.seal(20, 26, 4), (rocker[0], k, rocker[2]), "rubber", axis=Y, group="rear suspension", conf="standard") for k in (34, -34, 12, -12)])
    rule(r"BOLT HHF M12 x L183", lambda: [item(s.bolt(12, 183), add(PIVOT, (110, Y)), "steel_alloy_case", axis=Y, group="rear suspension", conf="standard")])
    rule(r"BOLT HHF M12 x 105", lambda: [item(s.bolt(12, 105), (rocker[0], 55, rocker[2]), "steel_alloy_case", axis=Y, group="rear suspension", conf="standard")])

    # ---- engine: bottom end ---------------------------------------------------------------------
    half = STROKE / 2
    pin_at = lambda: cyl(half)
    crank_motion = {"kind": "spin", "centre": CRANK, "ratio": "crank"}
    rule(r"CRANKSHAFT ASSY", lambda: [item(s.disc(150, 30, 26, 0), cyl(0, 0, k), "steel_alloy_case", axis=Y, **engine_group(crank_motion), mass=3400) for k in (30, -30)]
         + [item(s.cylinder(40, 36), pin_at(), "steel_alloy_case", axis=Y, **engine_group(crank_motion))]
         + [item(s.cylinder(35, 110), cyl(0, 0, k), "steel_alloy_case", axis=Y, **engine_group(crank_motion)) for k in (98, -98)]
         + [item(s.tube(((0, 0, 0), (0, 0, ROD)), 26), pin_at(), "steel_alloy_case", axis=AXIS, **engine_group({"kind": "rod"}), mass=450)])
    piston_at = lambda: cyl(half + ROD)
    def fins(heights, half, y, mass):
        """Thin plates across the cylinder, at `heights` pixels up its axis from the crankcase."""
        up, across = (math.sin(LEAN), -math.cos(LEAN)), (math.cos(LEAN), math.sin(LEAN))
        out = []
        for h in heights:
            u, v = 1040 + up[0] * h, 668 + up[1] * h
            quad = [(u + a * across[0] + b * up[0], v + a * across[1] + b * up[1]) for a, b in ((-half, 0), (half, 0), (half, 2.6), (-half, 2.6))]
            out.append(mould(quad, ((-y, 1), (y, 1)), FIN, mass, finish="fin"))
        return out

    barrel = [(1006, 662), (1017, 606), (1090, 634), (1072, 688)]
    rule(r"CYLINDER BARREL WITH PISTON", lambda: [mould(barrel, ((-72, 0.95), (-62, 1), (62, 1), (72, 0.95)), CASE, 2600)] + fins((8, 22, 36, 50), 37, 80, 75)
         + [item(s.cylinder(83.9, 56, 0), cyl(half + ROD + 4), "aluminium_forged", axis=AXIS, **engine_group({"kind": "piston"}), mass=330)])
    rule(r"RING-PISTON \(1ST\)", lambda: [item(s.washer(77, 84, 1), add(piston_at(), (26, AXIS)), "steel_alloy_case", axis=AXIS, **engine_group({"kind": "piston"}))])
    rule(r"RING-PISTON \(2ND\)", lambda: [item(s.washer(77, 84, 1.2), add(piston_at(), (21, AXIS)), "steel_alloy_case", axis=AXIS, **engine_group({"kind": "piston"}))])
    rule(r"RING-PISTON \(OIL\)", lambda: [item(s.washer(77, 84, 2), add(piston_at(), (15, AXIS)), "steel_alloy_case", axis=AXIS, **engine_group({"kind": "piston"}))])
    rule(r"GUDGEON PIN", lambda: [item(s.cylinder(20, 62, 12), piston_at(), "steel_alloy_case", axis=Y, **engine_group({"kind": "piston"}))])
    rule(r"CIRCLIP PISTON", lambda: [item(s.oring(19, 1.2), add(piston_at(), (k, Y)), "steel_alloy_case", axis=Y, **engine_group({"kind": "piston"})) for k in (33, -33)])
    case = [(862, 668), (878, 648), (900, 680), (920, 652), (960, 643), (998, 660), (1012, 665), (1042, 690), (1080, 705), (1078, 735), (1062, 768), (1022, 780), (960, 787), (915, 785), (875, 772), (860, 740)]
    rule(r"CRANKCASE BOX", lambda: [mould(smooth(case), ((-112, 0.95), (-95, 1), (95, 1), (112, 0.95)), CASE, 3206.9)])
    # Covers, traced on the right side; the left ones are not in the picture and are estimates.
    clutch_cover = [(900, 685), (915, 658), (935, 646), (960, 645), (985, 654), (1012, 668), (1038, 688), (1044, 705), (1042, 722), (1032, 737), (1020, 757), (992, 775), (955, 780), (922, 775), (892, 750), (885, 725), (888, 705)]
    clutch_screws = [(917, 657), (952, 647), (988, 657), (1011, 670), (1037, 690), (1036, 722), (1019, 756), (990, 773), (955, 777), (924, 774), (888, 724), (898, 690)]
    rule(r"COVER ASSEMBLY CLUTCH", lambda: [mould(smooth(clutch_cover), ((-112, 1), (-146, 1), (-157, 0.93)), CASE, 1210),
                                            boss(955, 700, 114, -156, -167, BOSS, 120),
                                            boss(1011, 706, 68, -156, -165, BOSS, 50), boss(1011, 706, 17, -165, -166, DARK, 2),
                                            boss(934, 650, 32, -138, -166, DARK, 25), boss(972, 662, 20, -150, -172, DARK, 20),
                                            trace_tube([(974, 655, -168), (978, 645, -168), (998, 650, -168)], 9, group="engine", mass=14, colour=BRIGHT, cut=True),
                                            letters("ROYAL", 954, 693, -167.2, 62, 15, 0, MARK, 2, group="engine", cut=True, finish="decal_grey",
                                                    visual=D.side_text(D.small_caps("ROYAL", 15), 954, 692, -167.2, 0)),
                                            letters("ENFIELD", 954, 705, -167.2, 74, 15, 0, MARK, 2, group="engine", cut=True, finish="decal_grey",
                                                    visual=D.side_text(D.small_caps("ENFIELD", 15), 954, 706, -167.2, 0))]
         + [mould([(u0, v), (u1, v), (u1, v + 2.5), (u0, v + 2.5)], ((-150, 1), (-160, 1)), FIN, 4) for u0, u1, v in ((927, 984, 744), (925, 988, 752), (930, 984, 761))]
         + screws(clutch_screws, -144, -160))
    acg_cover = [(915, 672), (945, 650), (985, 645), (1025, 660), (1048, 695), (1040, 745), (1005, 775), (955, 778), (920, 755), (905, 715)]
    rule(r"ENGINE COVER, ACG", lambda: [mould(smooth(acg_cover), ((112, 1), (146, 1), (160, 0.91)), CASE, 888), boss(985, 710, 100, 159, 170, BOSS, 80)]
         + screws([(930, 665), (985, 650), (1030, 668), (1043, 715), (1015, 764), (955, 773), (915, 738)], 146, 162))
    rule(r"SPROCKET COVER", lambda: [mould([(897, 645), (941, 648), (969, 672), (961, 704), (924, 712), (895, 690)], ((126, 1), (148, 1), (156, 0.88)), CASE, 116.6, material="pp_plastic")])
    pump = [(1042, 700), (1060, 696), (1081, 710), (1077, 730), (1065, 761), (1042, 763), (1032, 747), (1043, 724)]
    rule(r"COVER, WATER PUMP", lambda: [mould(smooth(pump), ((-105, 1), (-148, 1), (-158, 0.88)), CASE, 190),
                                        trace_tube([(1073, 710, -162), (1062, 724, -166), (1047, 747, -162)], 32, group="engine", mass=45, colour=BOSS, cut=True)]
         + screws([(1067, 702), (1048, 723), (1076, 732), (1061, 761), (1033, 752)], -150, -164))
    rule(r"LENS OIL LEVEL", lambda: [boss(910, 750, 30, -140, -158, BOSS, 7), boss(910, 750, 17, -158, -160, (0.55, 0.45, 0.22), 3)])
    rule(r"^STATOR ASSEMBLY", lambda: [item(s.gear(18, 5.0, 28, 40), add(CRANK, (128, Y)), "copper", axis=Y, group="electrics", mass=900)])
    rule(r"^GEAR STARTER ASSY", lambda: [item(s.gear(60, 2.0, 9, 36), add(CRANK, (100, Y)), "steel_alloy_case", axis=Y, group="engine", motion=crank_motion),
                                        item(s.cylinder(140, 36, 120), add(CRANK, (130, Y)), "steel_alloy_case", axis=Y, **engine_group(crank_motion), mass=1500)])
    rule(r"GEAR PRIMARY DRIVE", lambda: [item(s.gear(36, 2.0, 14, 35), add(CRANK, (-70, Y)), "steel_alloy_case", axis=Y, **engine_group(crank_motion))])
    rule(r"BALANCER SHAFT", lambda: [item(s.cylinder(26, 150), cyl(-10, 105), "steel_alloy_case", axis=Y, **engine_group({"kind": "spin", "centre": cyl(-10, 105), "ratio": "balancer"})),
                                    item(s.box(40, 60, 34, 14), cyl(-24, 105), "steel_alloy_case", **engine_group({"kind": "spin", "centre": cyl(-10, 105), "ratio": "balancer"}), mass=700)])
    rule(r"BEARING CRANK BALANCER", lambda: [item(s.bearing(20, 47, 14), cyl(-10, 105, k), "steel_alloy_case", axis=Y, group="engine") for k in (60, -60)])
    rule(r"COUNTER SHAFT\(R 6304", lambda: [item(s.bearing(20, 52, 15), (CLUTCH[0], 52, CLUTCH[2]), "steel_alloy_case", axis=Y, group="transmission", conf="standard")])
    rule(r"DRIVE SHAFT LH", lambda: [item(s.bearing(25, 62, 17), add(OUTPUT, (58, Y)), "steel_alloy_case", axis=Y, group="transmission", conf="standard")])
    rule(r"GEAR SHIFT DRUM RH", lambda: [item(s.bearing(25, 47, 8), (OUTPUT[0] + 40, -55, OUTPUT[2] - 62), "steel_alloy_case", axis=Y, group="transmission", conf="standard")])
    rule(r"IMPELLER", lambda: [item(s.gear(8, 4.6, 12, 10), (CLUTCH[0] + 10, -130, CLUTCH[2] - 85), "nylon", axis=Y, group="cooling", motion=spin((CLUTCH[0] + 10, -130, CLUTCH[2] - 85), "crank"))])
    rule(r"OIL PUMP ASSY", lambda: [item(s.box(70, 30, 70, 14), (CRANK[0] - 30, -92, CRANK[2] - 70), "aluminium_cast", group="engine", mass=450)])
    rule(r"COVER OIL FILTER", lambda: [item(s.cylinder(82, 16), cyl(-30, 135, -40), "aluminium_cast", axis=FWD, group="engine", cut=True, colour=CASE)])
    rule(r"OIL FILTER ELEMENT", lambda: [item(s.cylinder(55, 65, 20), cyl(-30, 95, -40), "paper", axis=FWD, group="engine")])
    rule(r"OIL STRAINER", lambda: [item(s.cylinder(45, 18), (CRANK[0] - 10 + k, 0, CRANK[2] - 100), "stainless", group="engine", shell=1) for k in (0, 60)])

    # ---- clutch and gearbox -----------------------------------------------------------------------
    cm = spin(CLUTCH, "clutch")
    cy = lambda y: (CLUTCH[0], y, CLUTCH[2])
    rule(r"^OUTER COMP CLUTCH", lambda: [item(s.cylinder(160, 44, 146), cy(-95), "aluminium_cast", axis=Y, group="transmission", motion=cm),
                                        item(s.gear(73, 2.0, 13, 40), cy(-70), "steel_alloy_case", axis=Y, group="transmission", motion=cm)])
    rule(r"^CENTER CLUTCH", lambda: [item(s.gear(30, 3.2, 40, 24), cy(-95), "aluminium_cast", axis=Y, group="transmission", motion=cm, mass=400)])
    rule(r"DISK CLUTCH FRICTION", lambda: [item(s.washer(108, 144, 3), cy(-112 + 6 * i), "friction", axis=Y, group="transmission", motion=cm) for i in range(6)])
    rule(r"PLATE, [AB] CLUTCH", lambda: [item(s.washer(104, 132, 1.6), cy(-109 + 6 * i), "steel_tube", axis=Y, group="transmission", motion=cm) for i in range(5)])
    rule(r"PLATE COMP CLUTCH PRESSURE", lambda: [item(s.disc(140, 30, 10, 0), cy(-122), "aluminium_cast", axis=Y, group="transmission", motion=cm)])
    rule(r"^SPRING CLUTCH$", lambda: [item(s.spring(20, 3.2, 30, 5), (CLUTCH[0] + 40 * math.cos(a), -148, CLUTCH[2] + 40 * math.sin(a)), "steel_alloy_case", axis=Y, group="transmission", motion=cm) for a in (0, 2.09, 4.19)])
    rule(r"SHAFT COUNTER \(INPUT\)", lambda: [item(s.cylinder(24, 195, 8), cy(-32), "steel_alloy_case", axis=Y, group="transmission", motion=cm)])
    rule(r"SHAFT-DRIVE \(OUTPUT\)", lambda: [item(s.cylinder(26, 190, 8), add(OUTPUT, (28, Y)), "steel_alloy_case", axis=Y, group="transmission", motion=spin(OUTPUT, "output"))])
    for n, word in enumerate(("1ST", "2ND", "3RD", "4TH", "5TH", "6TH"), 1):
        if n != 4:
            rule(rf"GEAR(?: COMP -)? {word} DRIVEN", lambda n=n: gearbox_gear("driven", n, GEAR_Y[n]))
    rule(r"GEAR 4TH DRIVEN", lambda: gearbox_gear("driven", 4, GEAR_Y[4]))
    rule(r"GEAR 2ND DRIVE\b", lambda: gearbox_gear("drive", 2, GEAR_Y[2]))
    rule(r"GEAR 3RD & 4TH DRIVE\b", lambda: gearbox_gear("drive", 3, GEAR_Y[3]) + gearbox_gear("drive", 4, GEAR_Y[4]))
    rule(r"GEAR 5TH DRIVE\b", lambda: gearbox_gear("drive", 5, GEAR_Y[5]))
    rule(r"GEAR 6TH DRIVE\b", lambda: gearbox_gear("drive", 6, GEAR_Y[6]) + gearbox_gear("drive", 1, GEAR_Y[1]))
    drum = (OUTPUT[0] + 40, 0, OUTPUT[2] - 62)
    rule(r"CAM GEAR SHIFT", lambda: [item(s.cylinder(46, 115, 30), drum, "steel_alloy_case", axis=Y, group="transmission", mass=500)])
    rule(r"SHAFT GEAR SHIFT FORK", lambda: [item(s.cylinder(12, 130), (drum[0] + 25, 0, drum[2] + 28), "steel_alloy_case", axis=Y, group="transmission")])
    rule(r"FORK GEAR SHIFT", lambda: [side_panel([(drum[0] + 20, drum[2] + 30), (OUTPUT[0] - 28, OUTPUT[2] - 10), (OUTPUT[0] - 10, OUTPUT[2] - 30), (drum[0] + 30, drum[2] + 24)], -15, 7, "steel_alloy_case", "transmission")])
    rule(r"SHIFTER SHAFT", lambda: [item(s.cylinder(14, 240), (CRANK[0] - 115, 30, CRANK[2] - 75), "steel_alloy_case", axis=Y, group="transmission")])
    rule(r"GEAR POSITION SENSOR", lambda: [item(s.cylinder(40, 14), (drum[0], 66, drum[2]), "electrical", axis=Y, group="electrics", mass=60)])

    # ---- starter ------------------------------------------------------------------------------------
    rule(r"^STARTER MOTOR", lambda: [item(s.cylinder(68, 130), cyl(70, -95, 35), "steel_tube", axis=Y, group="electrics", mass=1900)])
    rule(r"GEAR STARTER IDLER|GEAR, IDLER", lambda: [item(s.gear(30, 2.0, 9, 10), cyl(45, -55, 100), "steel_alloy_case", axis=Y, group="engine")])
    rule(r"SHAFT IDLER", lambda: [item(s.cylinder(10, 40), cyl(45, -55, 100), "steel_alloy_case", axis=Y, group="engine")])

    # ---- top end ---------------------------------------------------------------------------------
    cam_at = lambda side: cyl(272, side * 38)
    valve_tilt = math.radians(13)

    def valve_axis(side):
        return tuple(math.cos(valve_tilt) * a + side * math.sin(valve_tilt) * f for a, f in zip(AXIS, FWD))

    def valve_points(side, along):
        """Both valves of one kind; side is +1 exhaust (front), -1 intake (rear)."""
        return [add(cyl(214, side * 19, y), (along, valve_axis(side))) for y in (19, -19)]

    def valve_motion(side):
        return {"kind": "valve", "exhaust": side > 0, "axis": valve_axis(side)}

    def per_valve(shape, along, material, moving=True, **kw):
        return [item(shape, p, material, axis=valve_axis(side), group="engine", motion=valve_motion(side) if moving else None, **kw)
                for side in (-1, 1) for p in valve_points(side, along)]

    rule(r"VALVE INTAKE", lambda: [item(s.cylinder(33, 4), p, "steel_alloy_case", axis=valve_axis(-1), **engine_group(valve_motion(-1))) for p in valve_points(-1, 0)]
         + [item(s.cylinder(5, 80), p, "steel_alloy_case", axis=valve_axis(-1), **engine_group(valve_motion(-1))) for p in valve_points(-1, 41)])
    rule(r"VALVE EXHAUST", lambda: [item(s.cylinder(28, 4), p, "stainless", axis=valve_axis(1), **engine_group(valve_motion(1))) for p in valve_points(1, 0)]
         + [item(s.cylinder(5, 80), p, "stainless", axis=valve_axis(1), **engine_group(valve_motion(1))) for p in valve_points(1, 41)])
    rule(r"SPRING VALVE|^SPRING VALVE", lambda: per_valve(s.spring(20, 3, 34, 6), 36, "steel_alloy_case", moving=False))
    rule(r"RETAINER VALVE", lambda: per_valve(s.washer(5, 23, 3), 72, "steel_alloy_case"))
    rule(r"COTTER, VALVE", lambda: per_valve(s.washer(5, 9, 5), 76, "steel_alloy_case"))
    rule(r"BUCKET TAPPET", lambda: per_valve(s.cylinder(30, 22, 26), 80, "steel_alloy_case"))
    rule(r"SEAT, VALVE SPRING", lambda: per_valve(s.washer(8, 23, 1), 34, "steel_tube", moving=False))
    rule(r"VALVE STEM SEAL", lambda: per_valve(s.seal(5, 9, 8), 33, "rubber", moving=False))
    rule(r"SHIM VALVE 1\.98", lambda: per_valve(s.cylinder(9.5, 1.98), 92, "steel_alloy_case"))

    def cam(side, name_axis=Y):
        motion = {"kind": "spin", "centre": cam_at(side), "ratio": "cam"}
        lobes = [item(s.box(34, 14, 24, 11), add(cam_at(side), (y, Y)), "steel_alloy_case", axis=Z, **engine_group(motion), spin=(40 if side < 0 else -40) + (180 if y < 0 else 0) * 0) for y in (19, -19)]
        return [item(s.cylinder(23, 130, 10), cam_at(side), "steel_alloy_case", axis=Y, **engine_group(motion))] + lobes

    rule(r"CAMSHAFT COMPLETE INT", lambda: cam(-1))
    rule(r"CAMSHAFT COMPLETE EXH", lambda: cam(1))
    r_cam = 6.35 / (2 * math.sin(math.pi / 36))
    rule(r"SPROCKET, CAMSHAFT", lambda: [item(s.gear(36, round(2 * r_cam / 36, 3), 4, 24), add(cam_at(k), (-58, Y)), "steel_alloy_case", axis=Y, **engine_group({"kind": "spin", "centre": cam_at(k), "ratio": "cam"}), conf="standard") for k in (-1, 1)])
    rule(r"^CHAIN CAM$", lambda: [rel_tube([add(CRANK, (-24, X), (-58, Y)), add(cam_at(-1), (-36, FWD), (-58, Y)), add(cam_at(-1), (36, AXIS), (-58, Y)), add(cam_at(1), (36, AXIS), (-58, Y)),
                                           add(cam_at(1), (36, FWD), (-58, Y)), add(CRANK, (24, X), (-58, Y)), add(CRANK, (-24, X), (-58, Y))], 6, "steel_alloy_case", group="engine", mass=260)])
    rule(r"TENSIONER BLADE|^GUIDE CAMCHAIN", lambda: [rel_tube([cyl(20, -48, -58), cyl(140, -52, -58), cyl(245, -62, -58)], 9, "nylon", group="engine")])
    rule(r"TOP GUIDE CAMCHAIN", lambda: [item(s.box(60, 12, 8, 3), add(cyl(318), (-58, Y)), "nylon", group="engine")])
    rule(r"TENSIONER CAMCHAIN", lambda: [item(s.cylinder(24, 55), cyl(140, -82, -58), "aluminium_cast", axis=FWD, group="engine", mass=150)])
    rule(r"GASKET CYLINDER HEAD|GASKET BARREL", lambda: [item(s.washer(86, 122, 0.8), cyl(212), "gasket", axis=AXIS, group="engine"),
                                                        item(s.washer(86, 122, 0.8), cyl(98), "gasket", axis=AXIS, group="engine")])
    rule(r"COVER CAM", lambda: [mould([(1028, 563), (1035, 540), (1095, 548), (1101, 566)], ((-80, 0.92), (-66, 1), (66, 1), (80, 0.92)), CASE, 693.5)])
    rule(r"BOLT CYLINDER HEAD M10", lambda: [item(s.bolt(10, 160, "socket"), cyl(245, f, y), "steel_alloy_case", axis=AXIS, group="engine", conf="standard") for f in (48, -48) for y in (48, -48)])
    rule(r"SPARK PLUG ALLOY|SPARK PLUG$|ASPARK", lambda: [item(s.tube(((0, 0, 0), (0, 0, 62)), 14), cyl(236), "ceramic", axis=AXIS, group="engine", mass=45)])
    rule(r"Spark Plug Cap", lambda: [item(s.cylinder(24, 50), cyl(322), "rubber", axis=AXIS, group="electrics")])
    rule(r"IGNITION COIL ASSEMBLY", lambda: [item(s.box(65, 40, 45, 8), (880, 30, 840), "electrical", group="electrics", mass=220)])
    rule(r"HOUSING THERMOSTAT", lambda: [item(s.cylinder(62, 45), cyl(250, 80, 40), "aluminium_cast", axis=FWD, group="cooling", shell=3)])
    rule(r"^THERMOSTAT", lambda: [item(s.disc(44, 8, 14, 0), cyl(250, 80, 40), "copper", axis=FWD, group="cooling")])
    rule(r"ENGINE COOLANT TEMPERATURE", lambda: [item(s.bolt(10, 30), cyl(262, 70, y), "copper", axis=FWD, group="electrics", mass=30) for y in (15, 30)])
    head = [(1017, 606), (1029, 560), (1102, 566), (1107, 604), (1090, 636)]

    def head_shape():
        ribs = [trace_tube([(u, v, k * 80) for u, v in line], 11, group="engine", mass=60, colour=FIN, cut=True)
                for line in (((1047, 652), (1060, 592), (1069, 568)), ((1070, 660), (1086, 602), (1095, 574))) for k in (1, -1)]
        return ([mould(head, ((-78, 0.93), (-66, 1), (66, 1), (78, 0.93)), CASE, 3300), boss(1095, 632, 56, -20, -62, BOSS, 60)]
                + fins((70, 86), 40, 82, 100) + ribs + screws([(1062, 597)], -82, -92, 18))

    R.append((r"^CYLINDER HEAD AND BARREL OVERHAULING", lambda: []))
    R.append((r"__HEAD__", head_shape))

    # ---- induction, fuel, exhaust ------------------------------------------------------------------
    rule(r"ADAPTOR THROTTLEBODY", lambda: [rel_tube([cyl(245, -70), cyl(262, -105), (CRANK[0] - 55, 0, CRANK[2] + 290)], 50, "rubber", bore=42, group="fuel and air")])
    rule(r"THROTTLEBODY DBW", lambda: [item(s.cylinder(64, 75, 42), (CRANK[0] - 90, 0, CRANK[2] + 292), "aluminium_cast", axis=X, group="fuel and air", mass=900)])
    rule(r"INJECTOR FUEL", lambda: [item(s.cylinder(16, 62), cyl(285, -88), "stainless", axis=(AXIS[0] - FWD[0], 0, AXIS[2] - FWD[2]), group="fuel and air", mass=60)])
    rule(r"AIR FILTER BOX", lambda: [panel([(330, 750, 70, 60), (450, 770, 105, 85), (610, 765, 80, 65)], "pp_plastic", 3, "fuel and air")])
    rule(r"AIR FILTER ELEMENT", lambda: [item(s.box(130, 140, 60, 8), (450, 0, 775), "paper", group="fuel and air", mass=250)])
    rule(r"BELLOW AIR FILTER", lambda: [rel_tube([(590, 0, 765), (CRANK[0] - 125, 0, CRANK[2] + 290)], 58, "rubber", bore=50, group="fuel and air")])
    rule(r"^FUEL TANK, PAINTED, HANLE", lambda: [traced([(903, 508, 545, 55), (935, 468, 556, 120), (975, 432, 560, 150), (1025, 385, 556, 178),
                                                        (1068, 360, 552, 180), (1125, 366, 535, 165), (1175, 388, 500, 120), (1195, 420, 480, 70)],
                                                       PAINT, shell=0.9, material="steel_tube", cut=True, visual=D.tank(), finish="paint")])
    rule(r"PUMP ASSEMBLY FUEL|MODULE FUEL PUMP", lambda: [item(s.cylinder(75, 90), px(1045, 478), "nylon", group="fuel and air", mass=450)])
    rule(r"SENSOR ASSEMBLY FUEL|MODULE FUEL GAUGE", lambda: [item(s.cylinder(30, 80), px(1085, 465, -60), "electrical", group="electrics", mass=90)])
    rule(r"COVER FUEL TANK", lambda: [traced([(1040, 362, 374, 45), (1080, 350, 366, 62), (1135, 360, 376, 50)], TRIM, shell=2.5, visual=D.filler_cap(), finish="gloss_black")])
    rule(r"HOSE FUEL DRAIN|^FUEL HOSE", lambda: [rel_tube([(720, -30, 860), (680, -60, 800), cyl(300, -90, -20)], 10, "rubber", group="fuel and air")])
    header = lambda: [cyl(232, 72), px(1093, 630, -45), px(1112, 637, -62), px(1121, 653, -74), px(1118, 686, -82), px(1107, 715, -90),
                      px(1091, 748, -97), px(1074, 774, -106), px(1047, 788, -114), px(1010, 790, -118), px(930, 798, -125)]
    rule(r"EXHAUST PIPE MAIN", lambda: [rel_tube(header(), 37, "stainless", bore=34, group="exhaust", mass=1201.8, colour=(0.62, 0.53, 0.34), finish="header")])
    rule(r"CAT BOX", lambda: [trace_tube([(930, 798, -125), (850, 800, -130)], 80, "stainless", bore=76, group="exhaust", mass=2200, finish="cat_shield"),
                              trace_tube([(850, 800, -130), (800, 790, -145), (750, 755, -165)], 50, "stainless", bore=47, group="exhaust", finish="cat_shield")])
    rule(r"SILENCER ASSY", lambda: [traced([(575, 645, 692, 40), (610, 643, 715, 55), (665, 668, 748, 60), (715, 705, 772, 55), (765, 745, 775, 32)],
                                          SILVER, power=0.35, material="stainless", group="exhaust", mass=3800, y=-170.0, visual=D.silencer(), finish="muffler")])
    rule(r"HEAT SHIELD ASSEMBLY", lambda: [outline([(585, 655), (640, 662), (690, 700), (735, 738), (715, 748), (640, 722), (590, 688)], -238, 3, (0.5, 0.5, 0.48), material="stainless", group="exhaust", shell=1.5, visual=D.silencer_trim(), finish="zinc")])
    rule(r"GUARD PRE CAT", lambda: [outline([(760, 728), (835, 762), (825, 806), (752, 770)], -188, 3, SILVER, material="stainless", group="exhaust", visual=D.heat_shield(), finish="cat_shield")])
    rule(r"OXYGEN SENSOR", lambda: [item(s.tube(((0, 0, 0), (0, 0, 40)), 18), p, "stainless", axis=(0, -1, 0.3), group="electrics", mass=70) for p in (px(1122, 648, -88), (CRANK[0] - 140, -130, CRANK[2] - 180))])

    # ---- cooling ---------------------------------------------------------------------------------
    rad_x = 1000
    rule(r"^RADIATOR K1G", lambda: [item(s.box(34, 300, 250, 6), (rad_x, 0, 690), "aluminium_cast", axis=(-0.17, 0, 1), group="cooling", mass=1700, colour=TRIM, finish="powder")])
    rule(r"RADIATOR ASSEMBLY", lambda: [])
    rule(r"^FAN ASSY", lambda: [])
    rule(r"SHROUD FAN", lambda: [item(s.cylinder(230, 30, 222), (rad_x - 38, 0, 685), "nylon", axis=X, group="cooling")])
    rule(r"MOTOR FAN", lambda: [item(s.cylinder(75, 40), (rad_x - 55, 0, 685), "electrical", axis=X, group="cooling", mass=380)])
    rule(r"FAN WITH INSERT", lambda: [item(s.gear(7, 24.0, 8, 30), (rad_x - 32, 0, 685), "nylon", axis=X, group="cooling", mass=160)])
    rule(r"GUARD RADIATOR", lambda: [side_panel([(1035, 560), (1055, 690), (1012, 820), (1008, 818), (1048, 690), (1028, 560)], 0, 290, "stainless", "cooling", shell=1.2, colour=BLACK, hide=True)])
    rule(r"EXPANSION TANK$", lambda: [item(s.box(70, 45, 120, 18), (935, 120, 760), "pp_plastic", group="cooling", shell=2)])
    rule(r"CAP (EXPANSION|RADIATOR)", lambda: [item(s.cylinder(36, 18), (990, 100, 830), "nylon", group="cooling")])
    rule(r"HOSE FLOW", lambda: [rel_tube([cyl(250, 105, 40), (970, 90, 800), (rad_x, 110, 790)], 30, "rubber", bore=24, group="cooling")])
    rule(r"HOSE ASSY RETURN", lambda: [rel_tube([(rad_x, -110, 575), (930, -130, 500), (CLUTCH[0] + 40, -140, CLUTCH[2] - 85)], 30, "rubber", bore=24, group="cooling")])
    rule(r"HOSE (FILLER|EXPANSION|OVERFLOW)", lambda: [rel_tube([(990, 100, 820), (940, 125, 830), (930, 130, 700)], 9, "rubber", group="cooling")])
    rule(r"FILLER COOLANT", lambda: [item(s.cylinder(30, 60, 24), (990, 100, 800), "aluminium_cast", group="cooling")])

    # ---- electrics ---------------------------------------------------------------------------------
    rule(r"BTRY|BATTERY, ", lambda: [item(s.box(151, 87, 105, 6), (330, 0, 790), "battery", group="electrics", mass=3000)])
    rule(r"WIRING HARNESS", lambda: [rel_tube([(1180, 0, 1060), (1100, 70, 960), (900, 90, 880), (640, 85, 800), (360, 80, 830), (60, 60, 900)], 22, "harness", group="electrics", mass=1600)])
    rule(r"REGULATOR RECTIFIER", lambda: [item(s.box(90, 40, 80, 6), (540, 120, 740), "aluminium_cast", group="electrics", mass=350, finish="powder")])
    rule(r"HORN", lambda: [item(s.cylinder(95, 45), (1060, 60, 800), "steel_tube", axis=X, group="electrics", mass=320, visual=D.horn(), finish="powder")])
    rule(r"RELAY", lambda: [item(s.box(26, 26, 30, 3), (270, -40 + 28 * i, 840), "electrical", group="electrics", mass=35) for i in range(4)])
    rule(r"STARTER RELAY CABLE", lambda: [rel_tube([(280, 60, 800), (500, 110, 700), cyl(70, -110, 95)], 10, "harness", group="electrics")])
    rule(r"BATTERY NEGATIVE", lambda: [rel_tube([(260, -40, 800), (450, -80, 700), cyl(40, -100, -60)], 10, "harness", group="electrics")])
    rule(r"FUSE, ", lambda: [item(s.box(14, 5, 18, 1), (250, 40, 850), "electrical", group="electrics", mass=3)])
    rule(r"CANISTER EVAP", lambda: [item(s.cylinder(70, 140), (PIVOT[0] - 70, 0, 620), "nylon", axis=Y, group="fuel and air", mass=350)])
    rule(r"PURGE CONTROL VALVE", lambda: [item(s.cylinder(34, 60), (700, 80, 800), "electrical", group="fuel and air", mass=80)])
    rule(r"(HOSE.*EVAP|OSE EVAP|HOSE EVAP)", lambda: [rel_tube([(PIVOT[0] - 70, 60, 620), (600, 90, 720), (700, 80, 800)], 9, "rubber", group="fuel and air")])

    # ---- lights and instruments ----------------------------------------------------------------------
    lamp = px(1308, 405)
    rule(r"^LED HEADLAMP WITHOUT RIM", lambda: [item(s.cylinder(160, 85), lamp, "glass", axis=X, group="lighting", shell=3, mass=750, visual=D.headlamp_housing(), finish="gloss_black")])
    rule(r"^LED HEADLAMP ASSY", lambda: [])
    rule(r"BEZEL ASSY HEADLAMP|MOUNTING RING ASSY HEADLAMP", lambda: [item(s.cylinder(190, 30, 160), add(lamp, (35, X)), "pp_plastic", axis=X, group="lighting", visual=D.headlamp_bezel(), finish="powder")])
    rule(r"INSTRUMENT CLUSTER", lambda: [item(s.cylinder(110, 38), px(1215, 295), "electrical", axis=(-0.85, 0, 0.5), group="lighting", colour=BLACK, mass=350, visual=D.dash_face()[0], finish="plastic")])
    rule(r"INDICATOR LED FRONT", lambda: [item(s.box(35, 70, 35, 10), px(1315, 462, k), "pp_plastic", group="lighting", mass=110, finish="amber_lens",
                                                   visual=D.front_indicator(1 if k > 0 else -1)[0], hide=False) for k in (185, -185)])
    rule(r"INDICATOR LED COMBINED", lambda: [item(s.box(45, 75, 35, 10), px(378, 505, k), "pp_plastic", group="lighting", mass=130, finish="amber_lens",
                                                      visual=D.indicator(1 if k > 0 else -1, px(380, 505, 170), (30, 45, 4))[0]) for k in (135, -135)])
    rule(r"LICENSE PLATE ILLUMINATOR", lambda: [item(s.box(20, 60, 20, 5), (-260, 0, 800), "pp_plastic", group="lighting")])
    rule(r"TAIL LAMP HARNESS", lambda: [rel_tube([(60, 40, 900), (-200, 0, 860)], 8, "harness", group="lighting")])
    rule(r"REFLECTOR ASSY", lambda: [item(s.box(10, 60, 40, 3), (-250, k, 760), "pp_plastic", group="lighting", hide=True) for k in (80, -80)])
    rule(r"REFLECTOR FRONT", lambda: [mould([(1342, 650), (1347, 645), (1353, 647), (1358, 652), (1377, 687), (1376, 694), (1370, 697), (1363, 693), (1342, 656)],
                                              ((k * 136, 1), (k * 139, 0.9)), (0.8, 0.16, 0.2), 15, material="pp_plastic", group="lighting", body=LOWER, finish="red") for k in (1, -1)])
    rule(r"INTAKE AIR TEMPERATURE", lambda: [item(s.cylinder(14, 40), (340, 75, 760), "electrical", axis=Y, group="electrics")])

    # ---- bodywork ---------------------------------------------------------------------------------
    black = (0.05, 0.05, 0.06)
    accent = (0.47, 0.5, 0.4)

    def name_plate(k):
        """The maker's plate on the guard rail: dark, with a pale border and the name."""
        border = [(1159, 446), (1171, 431), (1183, 432), (1272, 445), (1263, 456), (1250, 457), (1161, 450), (1159, 446)]
        stripes = ([(1167, 437), (1176, 438), (1175, 441), (1165, 440)], [(1233, 447), (1254, 450), (1250, 453), (1234, 451)])
        return ([mould([(1140, 454), (1155, 426), (1168, 423), (1289, 441), (1294, 452), (1280, 465), (1141, 455)], ((k * 192, 1), (k * 197, 0.97)), (0.15, 0.16, 0.17), 35,
                       material="pp_plastic", group="bodywork", visual=D.name_plate(k), finish="plate_plastic"),
                 trace_tube([(u, v, k * 197) for u, v in border], 2.2, material="pp_plastic", group="bodywork", mass=2, colour=accent, visual=D.name_border(k), finish="decal_accent"),
                 letters("ROYAL ENFIELD", 1204.5, 443.5, k * 197.2, 94, 11, 9 if k > 0 else -9, accent, 2,
                         visual=D.tank_pad(D.wordmark(1204.5, 443.5, k * 242, 96, 12, 9 if k > 0 else -9), k), finish="decal_accent")]
                + [mould(q, ((k * 197, 1), (k * 198.4, 1)), accent, 2, material="pp_plastic", group="bodywork", hide=True) for q in stripes])

    rule(r"MUDGUARD, LOWER, ASSY, HANLE", lambda: [arc_guard(FRONT, RF + 30, 62, 148, 72, BLACK, LOWER)])
    rule(r"MUDGUARD, FRONT, UPPER, BLACK", lambda: [traced([(1232, 468, 520, 62), (1290, 455, 498, 92), (1345, 455, 486, 92), (1425, 470, 498, 62), (1503, 497, 507, 16)], PAINT, body=FORK, visual=D.mudguard_front())])
    rule(r"BRACKET FRONT MUDGUARD", lambda: [mould([(1224, 668), (1240, 662), (1300, 690), (1362, 722), (1368, 742), (1350, 738), (1298, 712), (1236, 690)],
                                                   ((k * 92, 1), (k * 100, 1)), (0.09, 0.09, 0.1), 17.7, material="pp_plastic", group="bodywork", body=LOWER) for k in (1, -1)])
    rule(r"EXTENSION MUDGUARD", lambda: [arc_guard(FRONT, RF + 30, 146, 188, 58, BLACK, LOWER)])
    guard = [(1338, 572), (1347, 578), (1356, 592), (1368, 612), (1431, 740), (1427, 751), (1411, 749), (1397, 742), (1384, 737), (1363, 708), (1325, 607), (1330, 588)]
    for word, k in (("RHS", -1), ("LHS", 1)):
        # Read downwards on the right, as in the picture; upwards on the left (assumed).
        rule(rf"PROTECTORS FORKS BOLT ON {word}", lambda k=k: [mould(guard, ((k * 110, 1), (k * 130, 1), (k * 136, 0.93)), DARK, 746, material="pp_plastic", group="bodywork", body=LOWER),
                                                              letters("HIMALAYAN", 1374, 655, k * 136.2, 152, 17, 61 if k > 0 else -61, LETTERS, 3, body=LOWER, finish="decal_white",
                                                                      visual=D.model_name(1374, 655, k * 136.4, 150, 19, 61 if k > 0 else -61))]
             + screws([(1389, 725)], k * 134, k * 139, group="bodywork", body=LOWER))
    rule(r"^SEAT, RIDER, ASSY$", lambda: [traced([(668, 462, 490, 85), (715, 476, 522, 105), (790, 493, 552, 112), (850, 490, 556, 128),
                                                  (900, 470, 548, 118), (938, 452, 505, 70)], SEAT, shell=None, material="foam", group="seat", mass=1800, visual=D.seat_rider(), finish="seat")])
    rule(r"^SEAT, PILLION, ASSY$", lambda: [traced([(475, 426, 452, 80), (560, 427, 466, 100), (640, 430, 472, 105), (708, 436, 466, 90)],
                                                    SEAT, shell=None, material="foam", group="seat", mass=1100, visual=D.seat_pillion(), finish="seat")])
    rule(r"MUDGUARD, REAR, HANLE", lambda: [traced([(438, 463, 478, 45), (505, 458, 494, 88), (585, 464, 505, 108), (680, 468, 530, 112), (725, 490, 545, 95)], PAINT, visual=D.tail())])
    rule(r"HANGER NUMBER PLATE", lambda: [outline([(520, 478), (455, 490), (392, 500), (355, 508), (352, 520), (392, 520), (372, 560), (338, 604), (348, 612),
                                                    (392, 566), (418, 522), (520, 505)], 0, 130, BLACK, shell=2.5, visual=D.number_hanger(), finish="plastic")])
    rule(r"COVER NUMBER PLATE", lambda: [outline([(400, 488), (445, 478), (452, 505), (408, 512)], 0, 100, TRIM, shell=2, visual=D.number_board()[0], finish="plate_plastic")])
    rule(r"TRAY BATTERY", lambda: [item(s.box(190, 120, 120, 8), (330, 0, 785), "pp_plastic", group="bodywork", shell=2.5)])
    for side, k, word in (("LH", 1, "LH"), ("RH", -1, "RH")):
        rule(rf"SIDE PANEL ASSY, {word}, HANLE", lambda k=k: [outline([(700, 512), (850, 528), (975, 545), (968, 580), (900, 615), (820, 590), (745, 545)], k * 112, 6, TRIM, shell=3, visual=D.side_panel_carrier(k), finish="plastic")])
        rule(rf"SIDE PANEL, OUTER, {word},\s?HANLE", lambda k=k: [outline([(812, 562), (850, 548), (962, 562), (950, 584), (902, 606), (855, 600)], k * 128, 8, PAINT, shell=3, visual=D.side_panel_outer(k))])
        rule(rf"SIDE PANEL INNER {word}", lambda k=k: [outline([(840, 575), (940, 578), (900, 620), (855, 612)], k * 100, 3, BLACK, shell=2)])
        rule(rf"FRONT COVER OUTER {word}", lambda k=k: [outline([(1122, 432), (1165, 400), (1225, 392), (1335, 425), (1318, 452), (1262, 488), (1175, 528), (1150, 500)], k * 158, 6, PAINT, shell=3, visual=D.front_cover(k))])
        rule(rf"FRONT COVER INNER {word}", lambda k=k: [outline([(1215, 290), (1290, 262), (1355, 385), (1345, 432), (1280, 420), (1225, 380)], k * 98, 6, BLACK, shell=2.5, visual=D.front_cover_inner(k), finish="plastic")])
        rule(rf"ORNAMENTED COVER,? ?{word},? HIMA?LAYAN SALT|ORNAMENTED COVER {word} HIMALYAN", lambda k=k: name_plate(k))
    rule(r"^SCREEN$", lambda: [screen_sheet()])
    rule(r"MOUNT WINDSCREEN|H/L BRACKET, TOP", lambda: [rel_tube([(HEAD[0] + 100, -95, HEAD_Z + 150), (HEAD[0] + 130, 0, HEAD_Z + 170), (HEAD[0] + 100, 95, HEAD_Z + 150)], 12, "steel_tube", group="frame")])
    sump_side = [(930, 806), (933, 803), (975, 788), (1010, 788), (1032, 794), (1048, 780), (1082, 772), (1097, 750), (1115, 738), (1118, 765), (1108, 790), (1085, 805), (1035, 818), (933, 818)]
    rule(r"^SUMPGUARD$", lambda: [traced([(932, 808, 819, 128), (1040, 806, 819, 134), (1085, 790, 807, 126), (1112, 745, 778, 100)], SUMP, power=0.4, material="aluminium_forged", mass=1100, visual=D.sump(), finish="sump")]
         + [mould(sump_side, ((k * 134, 1), (k * 142, 0.97)), SUMP, 275.6, material="aluminium_forged", group="bodywork", hide=True) for k in (1, -1)])
    rule(r"BRACKET SUMP(GUARD)?|BRKT SUMP|INSERT PANEL SUMP", lambda: [item(s.box(60, 180, 4, 1), px(1010, 790), "steel_tube", group="bodywork")])
    rule(r"^DECAL, TANK", lambda: [item(s.box(60, 1, 20, 0), px(1060, 470, k), "pp_plastic", group="bodywork", mass=5, colour=PAINT) for k in (120, -120)])  # under the paint: the pictured tank has no panel

    # ---- stands, foot controls ----------------------------------------------------------------------
    peg = px(882, 778)
    rule(r"CENTER STAND COATED", lambda: mirrored_tube([(PIVOT[0] + 10, 100, 395), (430, 130, 345), (250, 170, 300)], 28, "steel_tube", bore=23, group="stands", hide=True)
         + [rel_tube([(430, -130, 345), (430, 130, 345)], 28, "steel_tube", bore=23, group="stands", hide=True)])
    rule(r"SIDE STAND FORGED", lambda: [rel_tube([(PIVOT[0] + 40, 150, 390), (PIVOT[0] - 110, 220, 300), (PIVOT[0] - 250, 265, 250)], 30, "steel_tube", bore=22, group="stands", visual=D.side_stand())])
    rule(r"SPRING.*SIDE STAND|SPRING ASSY SIDE|SPRING, CENTRE STAND", lambda: [item(s.spring(16, 2.5, 110, 20), (PIVOT[0] - 40, 140, 380), "steel_alloy_case", axis=(1, 0, 0.2), group="stands")])
    rule(r"^FOOTREST, RIDER, RH", lambda: [rel_tube([(peg[0], -150, peg[2]), (peg[0], -260, peg[2])], 26, "steel_tube", group="controls")])
    rule(r"^FOOTREST, RIDER, LH", lambda: [rel_tube([(peg[0], 150, peg[2]), (peg[0], 260, peg[2])], 26, "steel_tube", group="controls")])
    rule(r"FOOT PEG, PILLION, RH", lambda: [rel_tube([(360, -170, 520), (360, -280, 520)], 26, "aluminium_cast", group="controls", visual=D.pillion_peg(-1), finish="powder")])
    rule(r"FOOT PEG, PILLION, LH", lambda: [rel_tube([(360, 170, 520), (360, 280, 520)], 26, "aluminium_cast", group="controls", visual=D.pillion_peg(1), finish="powder")])
    rule(r"FOOTPEG, RUBBER", lambda: [item(s.cylinder(38, 80, 28), (peg[0], k, peg[2]), "rubber", axis=Y, group="controls") for k in (215, -215)])
    plate = [(867, 737), (893, 742), (952, 782), (946, 793), (920, 773), (878, 766), (861, 800), (845, 800), (848, 775)]
    for word, k in (("RH", -1), ("LH", 1)):
        rule(rf"^PLATE, FOOTREST, {word}|CONTROL PLATE, {word}", lambda k=k: [mould(plate, ((k * 142, 1), (k * 150, 1)), DARK, 242.5, group="controls")]
             + screws([(867, 790), (858, 745)], k * 148, k * 154, group="controls"))
    rule(r"HEELGUARD", lambda: [outline([(812, 694), (850, 688), (862, 702), (850, 742), (822, 752), (808, 722)], -140, 4, DARK, material="aluminium_cast", group="controls")])
    rule(r"^PEDAL, GEAR", lambda: [rel_tube([(peg[0], 175, peg[2] - 5), (peg[0] + 90, 180, peg[2] + 10), (peg[0] + 140, 180, peg[2] + 30), (peg[0] + 140, 230, peg[2] + 30)], 14, "steel_tube", group="controls")])
    rule(r"^PEDAL, BRAKE", lambda: [trace_tube([(866, 790, -158), (915, 772, -165), (944, 782, -172), (962, 783, -205)], 16, group="controls", colour=DARK)])

    return R


# Where unmatched small hardware of each diagram sits: (anchor, body, spread radius, half width).
ANCHORS = {
    "ABS": ((830, 0, 770), FRAME, 60, 50), "Alternator": (add(CRANK, (150, Y)), FRAME, 60, 0),
    "Balancer": (cyl(-10, 105), FRAME, 30, 65), "Cam Chain": (cyl(180, -70, -58), FRAME, 60, 0),
    "Clutch ASSEMBLY": ((CLUTCH[0], -125, CLUTCH[2]), FRAME, 30, 0), "Common Key": ((700, 0, 1060), FRAME, 40, 20),
    "Cooling System": ((985, 0, 690), FRAME, 140, 130), "Covers": ((CLUTCH[0], -178, CLUTCH[2]), FRAME, 108, 0),
    "Crankcase": (cyl(0, -20), FRAME, 100, 112), "Crankshaft": (add(CRANK, (-90, Y)), FRAME, 20, 0),
    "Cylinder Head": (cyl(290), FRAME, 55, 75), "Electrical": ((450, 0, 760), FRAME, 130, 90),
    "Evaporative Emissions": ((PIVOT[0] - 70, 0, 640), FRAME, 60, 50), "Foot Rests and Controls": ((PIVOT[0] + 70, 0, 400), FRAME, 55, 165),
    "Frame": ((720, 0, 720), FRAME, 170, 122), "Front Caliper": (add(FRONT, (-126, X), (68, Z), (68, Y)), LOWER, 45, 20),
    "Front Master Cylinder": ((HEAD[0] - 130, -260, HEAD_Z + 150), FORK, 30, 0),
    "Front Mudguard": ((WB - 40, 0, RF + 340), LOWER, 70, 60), "Front Suspension": (add(HEAD, (-20, Z)), FORK, 50, 100),
    "Front Wheel": (add(FRONT, (76, Y)), FWHEEL, 62, 0), "Fuel Tank": ((800, 0, 990), FRAME, 110, 130),
    "Gear Change": ((OUTPUT[0] + 40, 0, OUTPUT[2] - 62), FRAME, 28, 58), "Handle Bar": ((HEAD[0] - 70, 0, HEAD_Z + 120), FORK, 45, 230),
    "Induction": ((450, 0, 770), FRAME, 90, 105), "Lighting and Instrument Cluster": ((HEAD[0] + 120, 0, HEAD_Z + 75), FRAME, 85, 70),
    "Lubrication System": ((CRANK[0], -80, CRANK[2] - 95), FRAME, 50, 0), "Piston and Cylinder Barrel": (cyl(155), FRAME, 40, 0),
    "Rear Caliper": (add(REAR, (112, X), (52, Z), (-90, Y)), SWING, 35, 20), "Rear Master Cylinder": ((PIVOT[0] - 40, -135, 540), FRAME, 40, 0),
    "Rear Mudguard": ((40, 0, 850), FRAME, 130, 100), "Rear Suspension": (add(PIVOT, (-120, X), (-60, Z)), SWING, 110, 130),
    "Rear Wheel": (add(REAR, (90, Y)), RWHEEL, 70, 0), "Seat Assembly": ((300, 0, 850), FRAME, 110, 80),
    "Side Panels": ((520, 0, 760), FRAME, 110, 135), "Silencer and Exhaust Pipe": ((180, -175, 580), FRAME, 90, 0),
    "Stand Assembly": ((PIVOT[0] - 60, 0, 350), FRAME, 60, 130), "Starter Drive": (cyl(70, -100, 40), FRAME, 40, 60),
    "Throttle Body": ((CRANK[0] - 90, 0, CRANK[2] + 300), FRAME, 45, 35), "Transmission": ((OUTPUT[0], 45, OUTPUT[2]), FRAME, 25, 0),
    "Vehicle Identification": ((-250, 0, 730), FRAME, 40, 50), "Windscreen": ((HEAD[0] + 90, 0, HEAD_Z + 100), FRAME, 90, 110),
}


# ---------------------------------------------------------------------------------------------
# Pieces that exist only on screen: no mass, not in parts.csv or the STEP files.

def extras():
    """(name, group, body, mesh, finish) for details the catalogue rows do not draw."""
    out = []

    def add_(name, mesh, finish, group="bodywork", body=FRAME, colour=None):
        out.append((name, group, body, mesh, finish))

    add_("Tyre lettering, front", D.tyre_marks("front"), "tyre_mark", "front wheel", FWHEEL)
    add_("Tyre lettering, rear", D.tyre_marks("rear"), "tyre_mark", "rear wheel", RWHEEL)
    add_("Disc bolts, front", D.carrier_bolts(FRONT, 71, 57, 6, 1), "zinc", "front wheel", FWHEEL)
    add_("Disc bolts, rear", D.carrier_bolts(REAR, -93, 52, 6, -1), "zinc", "rear wheel", RWHEEL)
    for k in (1, -1):
        add_("Chain adjuster plate", D.adjuster(k), "alu", "rear suspension", SWING)
        add_("Footrest hanger", D.hanger(k), "olive", "frame")
        add_("Engine mounting plate", D.engine_mounts(k), "powder", "frame")
        add_("Radiator side shroud", D.radiator_shroud(k), "plastic", "cooling")
        add_("Side panel marker", D.side_marker(k), "purple")
        add_("Mirror glass", D.mirror_glass(k), "mirror", "controls", FORK)
        add_("Indicator face, front", D.front_indicator(k)[1], "lens", "lighting")
        add_("Indicator lamps, front", D.front_indicator(k)[2], "chrome", "lighting")
        add_("Indicator stalk, rear", D.indicator(k, px(380, 505, 170), (30, 45, 4))[1], "rubber", "lighting")
    add_("Bash plate slots and screws", D.sump_slots(), "screen_dark")
    add_("Clutch cover joint", D.cover_lip([(900, 685), (915, 658), (935, 646), (960, 645), (985, 654), (1012, 668), (1038, 688), (1044, 705), (1042, 722), (1032, 737),
                                            (1020, 757), (992, 775), (955, 780), (922, 775), (892, 750), (885, 725), (888, 705)], -153), "engine_black", "engine")
    add_("Alternator cover joint", D.cover_lip([(915, 672), (945, 650), (985, 645), (1025, 660), (1048, 695), (1040, 745), (1005, 775), (955, 778), (920, 755), (905, 715)], 150), "engine_black", "engine")
    add_("Barrel and head screws", D.barrel_bolts(), "zinc", "engine")
    add_("Tail undertray", D.undertray(), "plastic")
    for k in (1, -1):
        add_("Seat base moulding", D.seat_base(k), "plastic", "seat")
    add_("Footrest hanger screws", D.hanger_screws(), "zinc", "frame")
    add_("Radiator grille", D.radiator_grille(), "powder", "cooling")
    add_("Horn face", D.horn_face(), "chrome", "electrics")
    add_("Headlamp chrome band", D.headlamp_band(), "chrome", "lighting")
    add_("Cylinder block relief", D.cylinder_block(), "engine_black", "engine")
    add_("Gasket faces", D.cylinder_joints(), "alu", "engine")
    add_("Clutch cover face", D.cover_face([(900, 685), (915, 658), (935, 646), (960, 645), (985, 654), (1012, 668), (1038, 688), (1044, 705), (1042, 722), (1032, 737),
                                            (1020, 757), (992, 775), (955, 780), (922, 775), (892, 750), (885, 725), (888, 705)], -154, -10), "engine_black", "engine")
    add_("Clutch cover bosses", D.clutch_relief(), "engine_black", "engine")
    add_("Alternator cover face", D.cover_face([(915, 672), (945, 650), (985, 645), (1025, 660), (1048, 695), (1040, 745), (1005, 775), (955, 778), (920, 755), (905, 715)], 156, 9), "engine_black", "engine")
    add_("Alternator cover boss", D.alternator_relief(), "engine_black", "engine")
    add_("Case bolt bosses", D.case_bolt_bosses(), "engine_black", "engine")
    add_("Case bolt heads", D.case_bolt_heads(), "zinc", "engine")
    add_("Frame and engine mounting bolts", D.mount_bolts(), "zinc", "frame")
    add_("Bash plate, left cheek", D.sump_side_dark(), "plastic")
    add_("Headlamp reflector", D.headlamp_reflector(), "chrome", "lighting")
    add_("Headlamp lens", D.headlamp_lens(), "lens", "lighting")
    add_("Headlamp LED units", D.headlamp_led(), "screen_dark", "lighting")
    add_("Screen screws", D.screen_screws(), "zinc")
    add_("Instrument mount", D.cluster_mount(), "powder")
    add_("Instrument glass", D.dash_face()[1], "screen_dark", "lighting")
    add_("Switch buttons", D.switch_buttons(), "red", "controls", FORK)
    add_("Seat stitching", D.seat_stitch(), "stitch", "seat")
    add_("Control cables", D.cables(), "rubber", "controls")
    add_("Hose guide loops", D.guide_wires(), "zinc", "front suspension", LOWER)
    add_("Rear brake reservoir", D.reservoir()[0], "smoked", "brakes")
    add_("Rear brake reservoir cap", D.reservoir()[1], "plastic", "brakes")
    add_("Silencer stamp", D.muffler_stamp(), "decal_grey", "exhaust")
    add_("Silencer outlet", D.outlet(), "screen_dark", "exhaust")
    add_("Number plate badge", D.number_badge(), "decal_white")
    add_("Rear reflector", D.reflector_rear(), "red", "lighting")
    return out
