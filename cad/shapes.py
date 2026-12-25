"""Parametric part shapes (build123d). All dimensions in mm. Round parts have their axis on local Z."""

import math
from functools import lru_cache

import numpy as np

import surface as sf
from build123d import (Align, Axis, Box, Compound, Cone, Cylinder, Face, FontStyle, Location, Plane, Pos, RegularPolygon,
                       Rot, Solid, Sphere, Text, Torus, Vector, Wire, extrude, loft, revolve, scale)


def ring(od, bore, width):
    body = Cylinder(od / 2, width)
    return body - Cylinder(bore / 2, width * 1.1) if 0 < bore < od else body


@lru_cache(maxsize=None)
def bolt(d, length, head="hex"):
    """Head sits on top of z=0, shank points down."""
    d, length = float(d), float(length)
    shank = Pos(0, 0, -length / 2) * Cylinder(d / 2, length)
    if head == "hex":
        cap = extrude(RegularPolygon(0.9 * d, 6), 0.65 * d)
    elif head == "button":
        cap = Pos(0, 0, 0.3 * d) * Cone(0.95 * d, 0.55 * d, 0.6 * d)
    else:  # socket cap or countersunk
        cap = Pos(0, 0, 0.5 * d) * Cylinder(0.75 * d, d) - Pos(0, 0, 0.8 * d) * extrude(RegularPolygon(0.45 * d, 6), 0.6 * d)
    return Compound([shank, cap])


@lru_cache(maxsize=None)
def nut(d):
    return extrude(RegularPolygon(0.9 * d, 6), 0.8 * d) - Cylinder(d / 2, 3 * d)


@lru_cache(maxsize=None)
def washer(bore, od, thick):
    return ring(od, bore, thick)


@lru_cache(maxsize=None)
def oring(diameter, section):
    return Torus(diameter / 2 + section / 2, section / 2)


@lru_cache(maxsize=None)
def seal(bore, od, width):
    return ring(od, bore, width) - Pos(0, 0, width / 2) * ring(od - (od - bore) * 0.3, bore + (od - bore) * 0.3, width)


@lru_cache(maxsize=None)
def bearing(bore, od, width):
    """Two races and the balls."""
    wall = (od - bore) / 2
    races = [ring(od, od - 0.5 * wall, width), ring(bore + 0.5 * wall, bore, width)]
    pitch = (od + bore) / 4
    n = max(6, int(2 * math.pi * pitch / (wall * 0.75)))
    balls = [Pos(pitch * math.cos(a), pitch * math.sin(a), 0) * Sphere(min(wall * 0.27, width * 0.35))
             for a in (2 * math.pi * i / n for i in range(n))]
    return Compound(races + balls)


@lru_cache(maxsize=None)
def gear(teeth, module, width, bore):
    pitch = module * teeth / 2
    tip, root = pitch + module, pitch - 1.25 * module
    points = []
    for i in range(teeth):
        a = 2 * math.pi * i / teeth
        step = 2 * math.pi / teeth
        for frac, r in ((0.0, root), (0.18, tip), (0.42, tip), (0.6, root)):
            points.append((r * math.cos(a + frac * step), r * math.sin(a + frac * step)))
    face = Face(Wire.make_polygon([Vector(x, y, -width / 2) for x, y in points], close=True))
    body = extrude(face, width, dir=(0, 0, 1))
    return body - Cylinder(bore / 2, width * 2) if bore > 0 else body


@lru_cache(maxsize=None)
def spring(diameter, wire, length, turns):
    """Coil as straight segments, along +Z from z=0."""
    steps = int(turns * 12)
    pts = [(diameter / 2 * math.cos(2 * math.pi * turns * i / steps), diameter / 2 * math.sin(2 * math.pi * turns * i / steps),
            length * i / steps) for i in range(steps + 1)]
    out = tube(tuple(pts), wire)
    fine = [(diameter / 2 * math.cos(2 * math.pi * turns * i / (turns * 36)), diameter / 2 * math.sin(2 * math.pi * turns * i / (turns * 36)),
             length * i / (turns * 36)) for i in range(int(turns * 36) + 1)]
    out.visual = sf.sweep(np.array(fine), wire / 2, sides=10)
    return out


def cylinder_between(a, b, radius):
    a, b = Vector(*a), Vector(*b)
    d = b - a
    return Solid.make_cylinder(radius, d.length, Plane(origin=a, z_dir=d.normalized()))


@lru_cache(maxsize=None)
def tube(points, diameter, bore=0.0):
    """Round bar, pipe or hose through the points."""
    out = []
    for a, b in zip(points, points[1:]):
        if math.dist(a, b) < 0.1:
            continue
        piece = cylinder_between(a, b, diameter / 2)
        if bore:
            piece = piece - cylinder_between(a, b, bore / 2)
        out.append(piece)
    out += [Pos(*p) * Sphere(diameter / 2 - 0.05) for p in points[1:-1] if not bore]
    out = Compound(out)
    if len(points) > 1 and any(math.dist(points[0], q) > 0.5 for q in points[1:]):
        out.visual = sf.tube(np.array(points, float), diameter, sides=10 if diameter < 12 else 24)
    return out


@lru_cache(maxsize=None)
def box(x, y, z, radius=0.0):
    b = Box(x, y, z)
    if radius:
        try:
            return b.fillet(min(radius, 0.45 * min(x, y, z)), b.edges())
        except Exception:  # OpenCascade refuses some radii; the sharp box is close enough
            return b
    return b


@lru_cache(maxsize=None)
def cylinder(diameter, length, bore=0.0):
    out = ring(diameter, bore, length)
    r, h, c = diameter / 2, length / 2, min(1.6, diameter * 0.07, length * 0.3)
    inner = bore / 2 if 0 < bore < diameter else 0.0
    out.visual = sf.spin(((inner, -h), (r - c, -h), (r, -h + c), (r, h - c), (r - c, h), (inner, h)), 64)
    return out


@lru_cache(maxsize=None)
def lofted(sections):
    """Body through cross-sections ((x, z_centre, half_width, half_height), ...) running along X."""
    faces = []
    for x, z, w, h in sections:
        pts = [Vector(x, w * cy, z + h * cz) for cy, cz in
               ((1, -0.6), (1, 0.45), (0.62, 1), (-0.62, 1), (-1, 0.45), (-1, -0.6), (-0.65, -1), (0.65, -1))]
        faces.append(Face(Wire.make_polygon(pts, close=True)))
    return loft(faces, ruled=True)


@lru_cache(maxsize=None)
def disc(od, bore, thick, holes=0):
    body = ring(od, bore, thick)
    for i in range(holes):
        a = 2 * math.pi * i / holes
        body -= Pos(od * 0.43 * math.cos(a), od * 0.43 * math.sin(a), 0) * Cylinder(od * 0.018, thick * 2)
    if od - bore > 80:  # windows between the carrier spokes
        r = (bore / 2 + od * 0.36) / 2
        for i in range(6):
            a = 2 * math.pi * (i + 0.5) / 6
            body -= Pos(r * math.cos(a), r * math.sin(a), 0) * Cylinder(min(od * 0.36 - bore / 2, r * 0.8) * 0.45, thick * 2)
    return body


@lru_cache(maxsize=None)
def tyre(outer, rim, section):
    """Revolved around Z."""
    crown = section / 2
    body = Torus(outer / 2 - crown, crown)
    wall = ring(outer - section, rim, section * 0.55)
    # Block tread: two staggered rows of knobs.
    knobs = []
    count = int(math.pi * outer / 48)
    for i in range(count):
        for side in (-1, 1):
            a = 360 * (i + (0.5 if side > 0 else 0)) / count
            knobs.append(Rot(0, 0, a) * Pos(outer / 2 - crown * 0.22, 0, side * crown * 0.42) * (Rot(side * 0, 0, 0) * Box(crown * 0.34, 28, crown * 0.62)))
    return Compound([body, wall] + knobs)


@lru_cache(maxsize=None)
def rim(diameter, width):
    """Spoked rim: two flanges, the bead seats and the well, `diameter` at the bead seat."""
    r, w = diameter / 2, width / 2
    return turned(((r + 13, w), (r + 13, w - 5), (r, w - 5), (r, w / 2), (r - 10, w / 4), (r - 10, -w / 4), (r, -w / 2), (r, 5 - w),
                   (r + 13, 5 - w), (r + 13, -w), (r - 6, -w), (r - 18, -w / 2), (r - 18, w / 2), (r - 6, w)))


@lru_cache(maxsize=None)
def chain(path, pitch, links):
    """Roller chain laid along a closed path of points in the XZ plane."""
    points = [Vector(*p) for p in path] + [Vector(*path[0])]
    lengths = [(b - a).length for a, b in zip(points, points[1:])]
    total = sum(lengths)

    def at(s):
        s %= total
        for a, b, length in zip(points, points[1:], lengths):
            if s <= length:
                return a + (b - a) * (s / length)
            s -= length
        return points[0]

    out = []
    for i in range(links):
        a, b = at(i * total / links), at((i + 1) * total / links)
        d = b - a
        angle = math.degrees(math.atan2(d.Z, d.X))
        centre = (a + b) * 0.5
        side = 7.5 if i % 2 else 9.5
        for s in (-1, 1):
            out.append(Location((centre.X, centre.Y + s * side / 2, centre.Z), (0, -angle, 0)) * Box(pitch + 6, 2, 11))
        out.append(Pos(a.X, a.Y, a.Z) * (Rot(90, 0, 0) * Cylinder(5.1, 8)))
    return Compound(out)


@lru_cache(maxsize=None)
def rounded(sections, power=0.6):
    """Smooth-sided body along X from ((x, z_centre, half_width, half_height), ...). `power` < 1 squares the section."""
    faces = []
    bend = lambda c: math.copysign(abs(c) ** power, c)
    for x, z, w, h in sections:
        pts = [Vector(x, w * bend(math.cos(a)), z + h * bend(math.sin(a))) for a in (2 * math.pi * (i + 0.5) / 24 for i in range(24))]
        faces.append(Face(Wire.make_polygon(pts, close=True)))
    out = loft(faces, ruled=True)
    out.visual = sf.body(sections, power)
    return out


@lru_cache(maxsize=None)
def sheet(rows, thick):
    """Thin curved sheet through rows of ((x, y, z), ...), bottom to top, thickened along X."""
    faces = []
    for row in rows:
        pts = [Vector(*p) for p in row] + [Vector(p[0] - thick, p[1], p[2]) for p in reversed(row)]
        faces.append(Face(Wire.make_polygon(pts, close=True)))
    return loft(faces, ruled=True)


@lru_cache(maxsize=None)
def fender(radius, start, end, half_width, thick, drop=28.0):
    """Arched mudguard about the Y axis, angles in degrees from +X towards +Z, edges curled towards the axle."""
    faces = []
    steps = max(4, int(abs(end - start) / 7))
    across = [-1, -0.72, -0.35, 0, 0.35, 0.72, 1]
    for i in range(steps + 1):
        a = math.radians(start + (end - start) * i / steps)
        ring_at = lambda r, k: Vector(r * math.cos(a), k * half_width, r * math.sin(a))
        outer = [ring_at(radius - drop * k * k, k) for k in across]
        inner = [ring_at(radius - drop * k * k - thick, k) for k in reversed(across)]
        faces.append(Face(Wire.make_polygon(outer + inner, close=True)))
    out = loft(faces, ruled=True)
    loops = []
    for a in np.radians(np.linspace(start, end, 64)):
        at = lambda r, k: (r * math.cos(a), k * half_width, r * math.sin(a))
        ks = np.linspace(-1, 1, 19)
        loops.append(np.array([at(radius - drop * k * k, k) for k in ks] + [at(radius - drop * k * k - thick, k) for k in ks[::-1]]))
    out.visual = sf.rings(loops)
    return out


@lru_cache(maxsize=None)
def finned(od, bore, length, fins):
    """Air-cooled style barrel: a core with thin fins."""
    core = ring(od * 0.82, bore, length)
    plates = [Pos(0, 0, -length / 2 + length * (i + 0.5) / fins) * ring(od, od * 0.8, length / fins * 0.4) for i in range(fins)]
    return Compound([core] + plates)


@lru_cache(maxsize=None)
def slab(points, levels):
    """A moulding or casting: the XZ outline `points` lofted along Y through ((y, scale about the middle), ...)."""
    cx, cz = (sum(p[i] for p in points) / len(points) for i in (0, 1))
    faces = [Face(Wire.make_polygon([Vector(cx + (x - cx) * k, y, cz + (z - cz) * k) for x, z in points], close=True)) for y, k in levels]
    out = loft(faces, ruled=True)
    pts = np.array(points, float)
    nxt = np.roll(pts, -1, axis=0)
    area = abs(float(np.sum(pts[:, 0] * nxt[:, 1] - nxt[:, 0] * pts[:, 1]))) / 2
    thickness = 2 * area / float(np.linalg.norm(nxt - pts, axis=1).sum())
    out.visual = sf.plate(pts, levels, min(2.5, 0.3 * thickness))
    return out


@lru_cache(maxsize=None)
def turned(profile):
    """Solid of revolution about Z from a closed ((radius, z), ...) outline."""
    face = Face(Wire.make_polygon([Vector(r, 0, z) for r, z in profile], close=True))
    out = revolve(face, axis=Axis.Z)
    out.visual = sf.spin(profile, 128)
    return out


@lru_cache(maxsize=None)
def lettering(string, width, height, angle, left=False, depth=1.5):
    """Raised letters centred on the origin, facing out of the right side (-Y) or the left (+Y).

    `angle` turns them in the plane as the viewer of that side sees it, anticlockwise from level."""
    flat = Text(string, font_size=100, font="Arial", font_style=FontStyle.BOLD)
    size = flat.bounding_box().size
    word = extrude(scale(flat, (width / size.X, height / size.Y, 1)), depth)
    out = Rot(90, 0, 0) * (Rot(0, 0, angle) * word)
    if left:
        out = Rot(0, 0, 180) * out
    out.fine = out.crisp = True  # mesh it finely enough for the letters to stay readable
    return out


@lru_cache(maxsize=None)
def brake_band(od, bore, thick, holes):
    """The drilled friction ring of a brake disc."""
    body = ring(od, bore, thick)
    for i in range(holes):
        a = 2 * math.pi * i / holes
        r = (od + bore) / 4 + (7 if i % 2 else -4)
        body -= Pos(r * math.cos(a), r * math.sin(a), 0) * Cylinder(3.2, thick * 2)
    body.crisp = True
    return body


@lru_cache(maxsize=None)
def carrier(od, bore, thick, windows):
    """The black centre the band is riveted to."""
    body = ring(od, bore, thick)
    r = (od + bore) / 4
    for i in range(windows):
        a = 2 * math.pi * i / windows
        body -= Pos(r * math.cos(a), r * math.sin(a), 0) * Cylinder(min((od - bore) * 0.19, r * math.pi / windows * 0.8), thick * 2)
    body.crisp = True
    return body
