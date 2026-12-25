"""A small 3D frame solver: Euler-Bernoulli beam elements, static and modal.

SI units. Tubes and boxes only. CalculiX handles the solid parts; this handles the tube structures,
where internal forces at joints of several members have to come out right. `verify.py` checks it
against theory and against CalculiX.
"""

import numpy as np
from scipy.linalg import eigh, lu_factor, lu_solve


def tube(od, bore):
    """Section properties of a round tube: area, second moments, torsion constant, section moduli."""
    area = np.pi / 4 * (od**2 - bore**2)
    i = np.pi / 64 * (od**4 - bore**4)
    z = i / (od / 2)
    return dict(A=area, Iy=i, Iz=i, J=2 * i, Zy=z, Zz=z, Zt=2 * z, round=True)


def box(width, height, wall):
    """Thin rectangular box, width across the bike (local y), height in local z."""
    b, h, t = width, height, wall
    area = b * h - (b - 2 * t) * (h - 2 * t)
    iy = (b * h**3 - (b - 2 * t) * (h - 2 * t)**3) / 12
    iz = (h * b**3 - (h - 2 * t) * (b - 2 * t)**3) / 12
    bm, hm = b - t, h - t
    return dict(A=area, Iy=iy, Iz=iz, J=2 * t * bm**2 * hm**2 / (bm + hm), Zy=iy / (h / 2), Zz=iz / (b / 2),
                Zt=2 * bm * hm * t, round=False)


class Model:
    def __init__(self):
        self.nodes = []
        self.elements = []  # (i, j, section, E, G, density, name, stressed)
        self.masses = {}

    def node(self, p, merge=1e-3):
        p = np.asarray(p, float)
        for k, q in enumerate(self.nodes):
            if np.linalg.norm(p - q) < merge:
                return k
        self.nodes.append(p)
        return len(self.nodes) - 1

    def add(self, i, j, section, name, E=205e9, nu=0.29, density=7850.0, stressed=True):
        if i != j:
            self.elements.append((i, j, section, E, E / (2 * (1 + nu)), density, name, stressed))

    def member(self, points, section, name, size=0.04, **kw):
        """A polyline split into elements no longer than `size`."""
        for a, b in zip(points, points[1:]):
            a, b = np.asarray(a, float), np.asarray(b, float)
            n = max(int(np.ceil(np.linalg.norm(b - a) / size)), 1)
            ids = [self.node(a + (b - a) * k / n) for k in range(n + 1)]
            for i, j in zip(ids, ids[1:]):
                self.add(i, j, section, name, **kw)

    def nearest(self, p, among=None):
        among = range(len(self.nodes)) if among is None else among
        return min(among, key=lambda k: np.linalg.norm(self.nodes[k] - np.asarray(p, float)))

    def link(self, i, j):
        """A very stiff connector standing in for a gusset or lug. Not stress checked."""
        self.add(i, j, tube(0.08, 0.04), "lug", density=1.0, stressed=False)

    def components(self):
        parent = list(range(len(self.nodes)))

        def root(k):
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        for i, j, *_ in self.elements:
            parent[root(i)] = root(j)
        return len({root(k) for k in range(len(self.nodes))})

    def _element(self, e):
        i, j, s, E, G, rho, _, _ = e
        d = self.nodes[j] - self.nodes[i]
        L = np.linalg.norm(d)
        x = d / L
        if e[6] == "lug":  # a very short connector would be so stiff that the matrix loses accuracy
            E, G = E * min(1.0, L / 0.05)**2, G * min(1.0, L / 0.05)**2
        # local y is as close to the bike's lateral axis as the member allows
        ref = np.array([0.0, 1.0, 0.0]) if abs(x[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
        y = ref - x * (ref @ x)
        y /= np.linalg.norm(y)
        R = np.array([x, y, np.cross(x, y)])
        T = np.zeros((12, 12))
        for k in range(4):
            T[3 * k:3 * k + 3, 3 * k:3 * k + 3] = R
        k = np.zeros((12, 12))

        def put(idx, m):
            k[np.ix_(idx, idx)] += m

        put([0, 6], E * s["A"] / L * np.array([[1, -1], [-1, 1]]))
        put([3, 9], G * s["J"] / L * np.array([[1, -1], [-1, 1]]))

        def bend(I, sign):
            a, b, c, f = 12 / L**3, 6 / L**2 * sign, 4 / L, 2 / L
            return E * I * np.array([[a, b, -a, b], [b, c, -b, f], [-a, -b, a, -b], [b, f, -b, c]])

        put([1, 5, 7, 11], bend(s["Iz"], 1))
        put([2, 4, 8, 10], bend(s["Iy"], -1))
        m = np.zeros((12, 12))
        mass = rho * s["A"] * L
        m[np.ix_([0, 6], [0, 6])] += mass / 6 * np.array([[2, 1], [1, 2]])
        ip = rho * s["J"] * L
        m[np.ix_([3, 9], [3, 9])] += ip / 6 * np.array([[2, 1], [1, 2]])

        def bend_mass(sign):
            c = mass / 420
            return c * np.array([[156, 22 * L * sign, 54, -13 * L * sign], [22 * L * sign, 4 * L**2, 13 * L * sign, -3 * L**2],
                                 [54, 13 * L * sign, 156, -22 * L * sign], [-13 * L * sign, -3 * L**2, -22 * L * sign, 4 * L**2]])

        for idx, sign in (([1, 5, 7, 11], 1), ([2, 4, 8, 10], -1)):
            m[np.ix_(idx, idx)] += bend_mass(sign)
        return k, m, T, L

    def assemble(self):
        n = 6 * len(self.nodes)
        K, M = np.zeros((n, n)), np.zeros((n, n))
        self.cache = []
        for e in self.elements:
            k, m, T, _ = self._element(e)
            dof = np.r_[6 * e[0]:6 * e[0] + 6, 6 * e[1]:6 * e[1] + 6]
            K[np.ix_(dof, dof)] += T.T @ k @ T
            M[np.ix_(dof, dof)] += T.T @ m @ T
            self.cache.append((dof, k @ T))
        for node, mass in self.masses.items():
            for a in range(3):
                M[6 * node + a, 6 * node + a] += mass
        self.K, self.M = K, M
        return K, M

    def solve(self, loads, fixed, springs=()):
        """Displacements for load columns `loads` (ndof, ncases). `fixed` lists dof numbers;
        `springs` are (node, direction, stiffness) restraints."""
        K = self.K.copy()
        for node, u, k in springs:
            d = np.r_[6 * node:6 * node + 3]
            K[np.ix_(d, d)] += k * np.outer(u, u)
        free = np.setdiff1d(np.arange(len(K)), fixed)
        u = np.zeros_like(loads)
        u[free] = lu_solve(lu_factor(K[np.ix_(free, free)]), loads[free])
        return u

    def forces(self, u):
        """End forces of every element in its own axes: (elements, 2 ends, N T My Mz, cases)."""
        out = np.empty((len(self.elements), 2, 4) + u.shape[1:])
        for n, (dof, kT) in enumerate(self.cache):
            f = kT @ u[dof]
            out[n, 0] = -f[0], -f[3], -f[4], -f[5]
            out[n, 1] = f[6], f[9], f[10], f[11]
        return out

    def stresses(self, u, points=8):
        """Normal stress at points round each element end and the torsional shear there.

        Returns (normal, shear) with shapes (elements, 2, points, cases) and (elements, 2, cases)."""
        f = self.forces(u)
        normal = np.empty((len(self.elements), 2, points) + u.shape[1:])
        shear = np.empty((len(self.elements), 2) + u.shape[1:])
        angle = 2 * np.pi * np.arange(points) / points
        for n, e in enumerate(self.elements):
            s = e[2]
            if s["round"]:
                cy, cz = np.cos(angle), np.sin(angle)
            else:  # the four corners and four face centres of a box
                cy, cz = np.round(np.cos(angle)), np.round(np.sin(angle))
            for end in (0, 1):
                N, T, My, Mz = f[n, end]
                for p in range(points):
                    normal[n, end, p] = N / s["A"] + My * cz[p] / s["Zy"] - Mz * cy[p] / s["Zz"]
                shear[n, end] = np.abs(T) / s["Zt"]
        return normal, shear

    def frequencies(self, count=6, fixed=()):
        free = np.setdiff1d(np.arange(len(self.K)), fixed)
        # A tiny shift keeps the free-free problem positive definite.
        w, v = eigh(self.K[np.ix_(free, free)], self.M[np.ix_(free, free)] + 1e-9 * np.eye(len(free)),
                    subset_by_index=[0, count + 5])
        f = np.sqrt(np.maximum(w, 0)) / (2 * np.pi)
        keep = np.where(f > 1.0)[0][:count]
        shapes = np.zeros((len(self.K), len(keep)))
        shapes[free] = v[:, keep]
        return f[keep], shapes
