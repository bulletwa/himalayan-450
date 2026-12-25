"""Smooth display meshes (numpy), in mm. These are what the viewer and the renders draw; masses and STEP
files still come from the build123d solids, so restyling a part never moves the centre of mass."""

import math

import numpy as np


class Mesh:
    def __init__(self, v, t):
        self.v = np.asarray(v, float).reshape(-1, 3)
        self.t = np.asarray(t, np.int64).reshape(-1, 3)

    def moved(self, offset):
        return Mesh(self.v + np.asarray(offset, float), self.t)

    def mapped(self, f):
        """Every vertex array passed through f (N x 3 -> N x 3)."""
        return Mesh(f(self.v.copy()), self.t)

    def volume(self):
        a, b, c = (self.v[self.t[:, i]] for i in range(3))
        return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)

    def outward(self):
        return self if self.volume() >= 0 else Mesh(self.v, self.t[:, ::-1])


def merge(*meshes):
    meshes = [m for m in meshes if m is not None]
    offsets = np.cumsum([0] + [len(m.v) for m in meshes[:-1]])
    return Mesh(np.vstack([m.v for m in meshes]), np.vstack([m.t + o for m, o in zip(meshes, offsets)]))


def catmull(points, steps=8, closed=False):
    """A smooth curve through the points."""
    p = np.asarray(points, float)
    n = len(p)
    at = lambda i: p[i % n] if closed else p[min(max(i, 0), n - 1)]
    out = []
    for i in range(n if closed else n - 1):
        a, b, c, d = (at(i + k) for k in (-1, 0, 1, 2))
        for j in range(steps):
            f = j / steps
            out.append(0.5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (3 * b - a - 3 * c + d) * f ** 3))
    if not closed:
        out.append(p[-1])
    return np.array(out)


def rounded_path(points, radius, steps=8):
    """A polyline with each corner bent to `radius`, as a tube bender leaves it."""
    p = [np.asarray(q, float) for q in points]
    closed = len(p) > 3 and np.linalg.norm(p[0] - p[-1]) < 0.5
    if closed:
        p = p[:-1]
    n = len(p)
    out = [] if closed else [p[0]]
    for i in range(n) if closed else range(1, n - 1):
        a, b, c = p[i - 1], p[i], p[(i + 1) % n]
        u, v = a - b, c - b
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        if lu < 1e-6 or lv < 1e-6:
            continue
        u, v = u / lu, v / lv
        turn = math.pi - math.acos(float(np.clip(u @ v, -1, 1)))
        if turn < 0.03 or turn > 3.0:
            out.append(b)
            continue
        d = min(radius * math.tan(turn / 2), 0.45 * lu, 0.45 * lv)
        s, e = b + u * d, b + v * d
        for j in range(steps + 1):
            f = j / steps
            out.append((1 - f) ** 2 * s + 2 * f * (1 - f) * b + f * f * e)
    if closed:
        out.append(out[0])
    else:
        out.append(p[-1])
    keep = [out[0]]
    for q in out[1:]:
        if np.linalg.norm(q - keep[-1]) > 0.3:
            keep.append(q)
    return np.array(keep)


def rings(loops, cap=True, closed=False):
    """Skin over a list of equal-length vertex loops."""
    n, m = len(loops), len(loops[0])
    v = np.vstack(loops)
    t = []
    for i in range(n if closed else n - 1):
        a, b = i * m, ((i + 1) % n) * m
        for j in range(m):
            k = (j + 1) % m
            t += [(a + j, a + k, b + k), (a + j, b + k, b + j)]
    if cap and not closed:
        for loop, base, flip in ((loops[0], 0, True), (loops[-1], (n - 1) * m, False)):
            c = len(v)
            v = np.vstack([v, np.mean(loop, axis=0)])
            for j in range(m):
                k = (j + 1) % m
                t.append((c, base + k, base + j) if flip else (c, base + j, base + k))
    return Mesh(v, t).outward()


def sweep(path, radius, sides=20, cap=True):
    """Round section carried along a path. `radius` may be a number or one per path point."""
    path = np.asarray(path, float)
    n = len(path)
    closed = n > 3 and np.linalg.norm(path[0] - path[-1]) < 0.5
    if closed:
        path = path[:-1]
        n -= 1
    radius = np.broadcast_to(np.asarray(radius, float), (n,))
    tangents = []
    for i in range(n):
        a = path[(i - 1) % n] if closed or i else path[i]
        b = path[(i + 1) % n] if closed or i < n - 1 else path[i]
        d = b - a
        tangents.append(d / (np.linalg.norm(d) or 1))
    ref = np.array((0.0, 0, 1)) if abs(tangents[0][2]) < 0.9 else np.array((1.0, 0, 0))
    side = np.cross(tangents[0], ref)
    side /= np.linalg.norm(side)
    frames = []
    for t in tangents:  # carry the frame along without twisting it
        side = side - t * (side @ t)
        side /= np.linalg.norm(side) or 1
        frames.append((side, np.cross(t, side)))
    a = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    loops = [p + r * (np.outer(np.cos(a), u) + np.outer(np.sin(a), w)) for p, r, (u, w) in zip(path, radius, frames)]
    return rings(loops, cap=cap, closed=closed)


def tube(points, diameter, bend=None, smooth=False, sides=20):
    path = catmull(points, 10) if smooth else rounded_path(points, bend if bend is not None else diameter * 2.0)
    return sweep(path, diameter / 2, sides=sides)


def spin(profile, segments=96, axis="z"):
    """Solid of revolution from a closed (radius, height) outline."""
    a = np.linspace(0, 2 * math.pi, segments, endpoint=False)
    loops = []
    for r, h in profile:
        loop = np.column_stack((r * np.cos(a), r * np.sin(a), np.full(segments, float(h))))
        loops.append(loop)
    m = rings(loops, cap=False, closed=True)
    if axis == "y":
        m = m.mapped(lambda v: v[:, [0, 2, 1]] * (1, 1, 1))
    elif axis == "x":
        m = m.mapped(lambda v: v[:, [2, 1, 0]])
    return m.outward()


def body(sections, power=0.6, steps=8, around=64, shape=None):
    """Smooth body along X from (x, z_centre, half_width, half_height), ends rounded off.

    `shape(x, y, z, c, s)` may return altered (y, z); c and s are the section's cos and sin."""
    p = catmull(np.asarray(sections, float), steps)
    a = np.linspace(0, 2 * math.pi, around, endpoint=False)
    c, s = np.cos(a), np.sin(a)
    bend = lambda q: np.sign(q) * np.abs(q) ** power
    loops = []
    first, last = p[0], p[-1]
    ends = [(first - (p[1] - first) * 0.0, 0.55), *[(q, 1.0) for q in p], (last, 0.55)]
    for i, (q, k) in enumerate(ends):
        x, zc, w, h = q
        if i == 0:
            x -= 2.0
        if i == len(ends) - 1:
            x += 2.0
        x_arr = np.full(around, x)
        y = max(w, 0.5) * k * bend(c)
        z = zc + max(h, 0.5) * k * bend(s)
        if shape is not None:
            y, z = shape(x_arr, y, z, c, s)
        loops.append(np.column_stack((x_arr, y, z)))
    return rings(loops)


def inset(points, d):
    """The outline moved `d` inwards (mitred, mitre limited)."""
    p = np.asarray(points, float)
    n = len(p)
    area = sum(p[i][0] * p[(i + 1) % n][1] - p[(i + 1) % n][0] * p[i][1] for i in range(n))
    sign = 1 if area > 0 else -1
    normals = []
    for i in range(n):
        e = p[(i + 1) % n] - p[i]
        e = e / (np.linalg.norm(e) or 1)
        normals.append(sign * np.array((-e[1], e[0])))
    out = []
    for i in range(n):
        a, b = normals[i - 1], normals[i]
        m = (a + b) / max(1 + a @ b, 0.35)
        out.append(p[i] + m * d)
    return np.array(out)


def resample(points, spacing):
    p = np.asarray(points, float)
    out = []
    for a, b in zip(p, np.roll(p, -1, axis=0)):
        n = max(1, int(np.linalg.norm(b - a) / spacing))
        out += [a + (b - a) * j / n for j in range(n)]
    return np.array(out)


def plate(outline, levels, chamfer=2.5):
    """A casting or pressing: an XZ outline carried along Y through (y, scale) levels, with its edges broken."""
    p = np.asarray(outline, float)
    centre = p.mean(axis=0)
    levels = sorted(levels)
    span = levels[-1][0] - levels[0][0]
    c = min(chamfer, span * 0.3)
    loop = lambda y, k, d: (lambda q: np.column_stack((q[:, 0], np.full(len(q), y), q[:, 1])))(inset(centre + (p - centre) * k, d))
    y0, k0 = levels[0]
    y1, k1 = levels[-1]
    loops = [loop(y0, k0, c)] if c else []
    loops.append(loop(y0 + c * 0.3, k0, c * 0.3))
    loops.append(loop(y0 + c, k0, 0))
    loops += [loop(y, k, 0) for y, k in levels[1:-1]]
    loops.append(loop(y1 - c, k1, 0))
    loops.append(loop(y1 - c * 0.3, k1, c * 0.3))
    loops.append(loop(y1, k1, c))
    return rings(loops)


def cushion(outline, y_base, bulge, edge=18.0, steps=7):
    """A domed pressing: flat at y_base round the outline and swelling by `bulge` (signed) inside it."""
    p = resample(outline, 9.0)
    loops = []
    wall = -np.sign(bulge) * 5.0
    centre = p.mean(axis=0)
    reach = np.linalg.norm(p - centre, axis=1)[:, None]
    # points are drawn towards the middle, which (unlike offsetting the outline) cannot fold over itself
    shrunk = lambda d: centre + (p - centre) * np.clip(1 - d / np.maximum(reach, 1e-6), 0.04, 1)
    loop = lambda d, y: (lambda q: np.column_stack((q[:, 0], np.full(len(q), y), q[:, 1])))(shrunk(d))
    loops.append(loop(1.5, y_base + wall))
    for i in range(steps + 1):
        a = i / steps * math.pi / 2
        loops.append(loop(edge * (1 - math.cos(a)), y_base + bulge * math.sin(a)))
    return rings(loops)


def grid(rows, thick, axis=(1.0, 0, 0)):
    """A thin curved sheet through a grid of points, thickened against `axis`."""
    front = np.asarray(rows, float)
    back = front - np.asarray(axis, float) * thick
    n, m, _ = front.shape
    v = np.vstack([front.reshape(-1, 3), back.reshape(-1, 3)])
    at = lambda i, j, side=0: side * n * m + i * m + j
    t = []
    for i in range(n - 1):
        for j in range(m - 1):
            t += [(at(i, j), at(i, j + 1), at(i + 1, j + 1)), (at(i, j), at(i + 1, j + 1), at(i + 1, j))]
            t += [(at(i, j, 1), at(i + 1, j + 1, 1), at(i, j + 1, 1)), (at(i, j, 1), at(i + 1, j, 1), at(i + 1, j + 1, 1))]
    edge = [(0, j) for j in range(m)] + [(i, m - 1) for i in range(1, n)] + [(n - 1, j) for j in range(m - 2, -1, -1)] + [(i, 0) for i in range(n - 2, 0, -1)]
    for k, a in enumerate(edge):
        b = edge[(k + 1) % len(edge)]
        t += [(at(*a), at(*b, 1), at(*b)), (at(*a), at(*a, 1), at(*b, 1))]
    return Mesh(v, t).outward()


def box(x, y, z, radius=3.0):
    """A box with rounded edges, centred on the origin."""
    r = min(radius, 0.45 * min(x, y, z))
    hx, hy, hz = x / 2, y / 2, z / 2
    loops = []
    corners = lambda d, zz: np.array([(cx + (r - d) * math.cos(a0 + k * math.pi / 8), cy + (r - d) * math.sin(a0 + k * math.pi / 8), zz)
                                      for cx, cy, a0 in ((hx - r, hy - r, 0), (r - hx, hy - r, math.pi / 2), (r - hx, r - hy, math.pi), (hx - r, r - hy, 1.5 * math.pi))
                                      for k in range(5)])
    for i in range(5):
        a = math.pi / 2 * (1 - i / 4)
        loops.append(corners(r * (1 - math.cos(a)), -(hz - r) - r * math.sin(a)))
    for i in range(5):
        a = math.pi / 2 * i / 4
        loops.append(corners(r * (1 - math.cos(a)), (hz - r) + r * math.sin(a)))
    return rings(loops)


def smooth_normals(v, t, crease=40.0):
    """Weld equal points, then split them again wherever faces meet at more than `crease` degrees."""
    keys, inverse = np.unique(np.round(v, 2), axis=0, return_inverse=True)
    t = inverse.reshape(-1)[t]
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
    welded = np.zeros((len(keys), 3))
    welded[inverse.reshape(-1)] = v
    a, b, c = (welded[t[:, i]] for i in range(3))
    face = np.cross(b - a, c - a)
    length = np.linalg.norm(face, axis=1)
    t, face, length = t[length > 1e-9], face[length > 1e-9], length[length > 1e-9]
    unit = face / length[:, None]
    limit = math.cos(math.radians(crease))
    corners = [[] for _ in range(len(keys))]
    for i, tri in enumerate(t.tolist()):
        for k in range(3):
            corners[tri[k]].append((i, k))
    units = unit.tolist()
    faces = face.tolist()
    out_v, out_n = [], []
    out_t = np.zeros_like(t)
    for vertex, around in enumerate(corners):
        groups = []  # [seed normal, summed normal, output index]
        for i, k in around:
            u = units[i]
            for g in groups:
                s = g[0]
                if s[0] * u[0] + s[1] * u[1] + s[2] * u[2] >= limit:
                    break
            else:
                g = [u, [0.0, 0.0, 0.0], len(out_v)]
                groups.append(g)
                out_v.append(vertex)
            f = faces[i]
            g[1][0] += f[0]
            g[1][1] += f[1]
            g[1][2] += f[2]
            out_t[i, k] = g[2]
        out_n += [g[1] for g in groups]
    n = np.array(out_n)
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    return welded[out_v], n, out_t
