"""Stress in the connecting rod, crank and suspension rocker with gmsh and CalculiX.

Run after structures.py: `.venv/bin/python fea/solids.py`. Dimensions are estimates; the shapes are
simplified and have no fillets, so peaks at sharp corners read high. The 99.5th percentile stress
and its change between two mesh sizes are reported beside the raw peak.
Units in the decks: mm, N, MPa, tonne.
"""

import json
import math
import subprocess
import sys

import gmsh
import numpy as np

from structures import CASES, L, OUT, ROCKER, JOINT, SHOCK_LOW, SHOCK_TOP, interface_forces, linkage, read_case, strength

WORK = OUT / "solids"
BORE = L.engine["geometry"]["bore"]["value"]
CRANK_R = L.STROKE / 2
PEAK_PRESSURE = 9.0  # MPa; the engine model reaches about 8.6 near peak power
GAS_FORCE = PEAK_PRESSURE * math.pi / 4 * BORE**2
ENGINE_MODEL = L.load("engine_model")
RECIPROCATING = next(t["reciprocating_mass"]["value"] for t in ENGINE_MODEL.values() if "reciprocating_mass" in t)
OVERSPEED = 9500 * math.pi / 30


# ---------------------------------------------------------------------------------------- shapes

def cyl_y(x, z, d, y0, y1):
    return (3, gmsh.model.occ.addCylinder(x, y0, z, 0, y1 - y0, 0, d / 2))


def prism(points, y0, y1):
    """Extrude a polygon given in x, z."""
    occ = gmsh.model.occ
    p = [occ.addPoint(x, y0, z) for x, z in points]
    loop = occ.addCurveLoop([occ.addLine(a, b) for a, b in zip(p, p[1:] + p[:1])])
    return next(e for e in occ.extrude([(2, occ.addPlaneSurface([loop]))], 0, y1 - y0, 0) if e[0] == 3)


def rod_shape():
    occ, n = gmsh.model.occ, L.ROD
    body, _ = occ.fuse([cyl_y(0, 0, 58, -11, 11)], [cyl_y(0, n, 34, -11, 11), prism([(-13, 20), (13, 20), (11, n - 12), (-11, n - 12)], -8, 8)])
    holes = [cyl_y(0, 0, 40, -15, 15), cyl_y(0, n, 20, -15, 15)]
    for y0, y1 in ((-8, -2.5), (2.5, 8)):  # I-beam pockets leave a 5 mm web
        holes.append(prism([(-8, 36), (8, 36), (6.5, n - 24), (-6.5, n - 24)], y0, y1))
    occ.cut(body, holes)


def crank_shape():
    occ, r = gmsh.model.occ, CRANK_R
    parts = [cyl_y(0, 0, 150, -37, -11), cyl_y(0, 0, 150, 11, 37), cyl_y(0, r, 40, -11.5, 11.5), cyl_y(0, 0, 35, -125, -36.5), cyl_y(0, 0, 35, 36.5, 125)]
    occ.fuse(parts[:1], parts[1:])


ARM_PTS = [(float(p[0]) * 1000, float(p[2]) * 1000) for p in (ROCKER, JOINT, SHOCK_LOW)]


def rocker_shape():
    """One of the two rocker plates."""
    half = L.ROCKER_THICKNESS / 2
    body = prism(L.rocker_outline(), -half, half)
    gmsh.model.occ.cut([body], [cyl_y(x, z, d, -half - 2, half + 2) for (x, z), d in zip(ARM_PTS, (20, 12, 12))])


def mesh(shape, size):
    gmsh.initialize()
    gmsh.option.setNumber("General.Verbosity", 0)
    shape()
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeMax", size)
    gmsh.option.setNumber("Mesh.MeshSizeMin", size / 2)
    gmsh.option.setNumber("Mesh.ElementOrder", 2)
    gmsh.option.setNumber("Mesh.HighOrderOptimize", 2)
    gmsh.model.mesh.generate(3)
    tags, coords, _ = gmsh.model.mesh.getNodes()
    xyz = dict(zip(tags.tolist(), coords.reshape(-1, 3)))
    types, elements, nodes = gmsh.model.mesh.getElements(3)
    tets = nodes[list(types).index(11)].reshape(-1, 10).astype(int)
    # gmsh and CalculiX number the last two mid-side nodes the other way round
    tets = tets[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]]
    gmsh.finalize()
    used = sorted(set(tets.ravel().tolist()))
    index = {t: i + 1 for i, t in enumerate(used)}
    return np.array([xyz[t] for t in used]), np.vectorize(index.get)(tets)


# ------------------------------------------------------------------------------------- CalculiX

def surface(X, centre, radius, y=None, tol=0.05):
    """Node numbers (from 1) on a cylinder along y."""
    r = np.hypot(X[:, 0] - centre[0], X[:, 2] - centre[1])
    hit = np.abs(r - radius) < tol
    if y is not None:
        hit &= (X[:, 1] >= y[0]) & (X[:, 1] <= y[1])
    return np.where(hit)[0] + 1


def cosine_weights(X, nodes, centre, towards):
    radial = X[nodes - 1][:, [0, 2]] - centre
    radial /= np.linalg.norm(radial, axis=1)[:, None]
    w = np.maximum(radial @ (np.asarray(towards, float) / np.linalg.norm(towards)), 0)
    return w / w.sum()


def load_lines(X, nodes, centre, force, on_side):
    """CLOAD lines: `force` (x, z) shared over the side of the surface facing `on_side`."""
    w = cosine_weights(X, nodes, centre, on_side)
    return "".join(f"{n},1,{force[0] * k:.6g}\n{n},3,{force[1] * k:.6g}\n" for n, k in zip(nodes, w) if k > 0)


def run(name, X, T, fixed, steps, material):
    WORK.mkdir(parents=True, exist_ok=True)
    mat = L.load("materials")[material]
    deck = "*NODE, NSET=ALL\n" + "".join(f"{i + 1},{p[0]:.6g},{p[1]:.6g},{p[2]:.6g}\n" for i, p in enumerate(X))
    deck += "*ELEMENT, TYPE=C3D10, ELSET=BODY\n" + "".join(f"{e + 1}," + ",".join(map(str, t)) + "\n" for e, t in enumerate(T))
    deck += f"*MATERIAL, NAME=M\n*ELASTIC\n{mat['youngs_modulus']['value'] * 1000:.6g},{mat['poisson_ratio']['value']}\n"
    deck += f"*DENSITY\n{mat['density']['value'] * 1e-12:.6g}\n*SOLID SECTION, ELSET=BODY, MATERIAL=M\n*BOUNDARY\n"
    deck += "".join(f"{n},{d}\n" for n, d in fixed)
    deck += f"{fixed[0][0]},2\n"  # one point held sideways, or the part is free to drift along its pins
    for kind, cload in steps:
        head = "*BUCKLE\n1\n" if kind == "buckle" else "*STATIC\n"
        deck += f"*STEP\n{head}*CLOAD, OP=NEW\n{cload}*NODE FILE\nU\n*EL FILE\nS\n*END STEP\n"
    (WORK / f"{name}.inp").write_text(deck)
    done = subprocess.run(["ccx_2.23", "-i", name], cwd=WORK, capture_output=True, text=True)
    if "Job finished" not in done.stdout:
        sys.exit(f"CalculiX failed on {name}:\n{done.stdout[-2000:]}")


def von_mises(name, count, block):
    """Von Mises stress (MPa) at every node from the given stress block of the .frd file."""
    found, out, inside = -1, np.zeros(count), False
    for line in open(WORK / f"{name}.frd"):
        if line.startswith(" -4  STRESS"):
            found += 1
            inside = found == block
        elif inside and line.startswith(" -3"):
            break
        elif inside and line.startswith(" -1"):
            n = int(line[3:13])
            xx, yy, zz, xy, yz, zx = (float(line[13 + 12 * k:25 + 12 * k]) for k in range(6))
            out[n - 1] = math.sqrt(0.5 * ((xx - yy)**2 + (yy - zz)**2 + (zz - xx)**2) + 3 * (xy * xy + yz * yz + zx * zx))
    return out


def skin(T):
    """Outer triangles of a tet mesh (corner nodes), for drawing."""
    faces = {}
    for t in T:
        for f in ((0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)):
            tri = tuple(int(t[k]) - 1 for k in f)
            key = tuple(sorted(tri))
            faces[key] = None if key in faces else tri
    return [f for f in faces.values() if f]


def picture(X, T, stress):
    tris = skin(T)
    used = sorted({n for t in tris for n in t})
    index = {n: i for i, n in enumerate(used)}
    return dict(v=[round(float(c), 2) for n in used for c in X[n]], s=[round(float(stress[n]), 1) for n in used],
                i=[index[n] for t in tris for n in t])


# ------------------------------------------------------------------------------------- analyses

def rod(size):
    X, T = mesh(rod_shape, size)
    n = L.ROD
    small, big = surface(X, (0, n), 10), surface(X, (0, 0), 20)
    inertia = RECIPROCATING * CRANK_R / 1000 * OVERSPEED**2 * (1 + CRANK_R / n)
    out = {}
    for name, force, side in (("compression", -GAS_FORCE, -1), ("tension", inertia, 1)):
        held = big[(X[big - 1, 2] * -side) > 10]  # the crankpin bears on the far side of the big end
        fixed = [(k, "1,3") for k in held]
        cload = load_lines(X, small, (0, n), (0, force), (0, side))
        steps = [("static", cload)] + ([("buckle", cload)] if name == "compression" else [])
        run(f"rod_{name}", X, T, fixed, steps, "steel_alloy_case")
        stress = von_mises(f"rod_{name}", len(X), 0)
        out[name] = dict(force_n=abs(force), stress=stress)
    text = (WORK / "rod_compression.dat").read_text()
    table = text[text.index("B U C K L I N G"):].splitlines()
    out["buckling_factor"] = float(next(l.split()[1] for l in table if l.split()[:1] == ["1"]))
    return X, T, out


def crank(size):
    X, T = mesh(crank_shape, size)
    r = CRANK_R
    pin = surface(X, (0, r), 20, y=(-10.9, 10.9))
    bearings = np.r_[surface(X, (0, 0), 17.5, y=(50, 75)), surface(X, (0, 0), 17.5, y=(-75, -50))]
    end = np.where(X[:, 1] > 124.9)[0] + 1
    held = [(k, "1") for k in bearings] + [(k, "3") for k in bearings]
    out = {}
    cases = (("firing at top dead centre", (0, -GAS_FORCE), [(bearings[0], "2")]),
             # 30 degrees later, with the drive end holding the torque
             ("firing 30 degrees after", (0.62 * 0.85 * GAS_FORCE, -0.78 * 0.85 * GAS_FORCE), [(k, "1,3") for k in end]))
    for name, force, extra in cases:
        key = name.split()[-1]
        run(f"crank_{key}", X, T, held + extra, [("static", load_lines(X, pin, (0, r), force, (-force[0], -force[1])))], "steel_alloy_case")
        out[name] = dict(force_n=math.hypot(*force), stress=von_mises(f"crank_{key}", len(X), 0))
    return X, T, out


def rocker_loads():
    """The largest shock force in the rides and the link force that goes with it."""
    best = None
    for name in CASES:
        c = read_case(name)
        i = int(np.argmax(c["shock"]))
        if best is None or c["shock"][i] > best[0]:
            arm, joint, eye = linkage(c["rear"][i:i + 1])
            best = (c["shock"][i], name, arm[0], joint[0], eye[0])
    S, name, arm, joint, eye = best
    unit = lambda v: v / np.linalg.norm(v)
    us, ul = unit(eye - SHOCK_TOP), unit(joint - arm)
    turn = lambda p, f: (p[2] - ROCKER[2]) * f[0] - (p[0] - ROCKER[0]) * f[2]
    lam = -turn(eye, S * us) / turn(joint, ul)
    return name, S * us, lam * ul, float(S), float(lam)


def rocker(size):
    X, T = mesh(rocker_shape, size)
    case, shock, link, S, lam = rocker_loads()
    pivot, joint, eye = ARM_PTS
    bore = surface(X, pivot, 10)
    cload = load_lines(X, surface(X, joint, 6), joint, (link[0] / 2, link[2] / 2), (link[0], link[2]))
    cload += load_lines(X, surface(X, eye, 6), eye, (shock[0] / 2, shock[2] / 2), (shock[0], shock[2]))
    run("rocker", X, T, [(k, "1,3") for k in bore], [("static", cload)], "aluminium_forged")
    return X, T, {f"peak shock force ({case})": dict(force_n=S, stress=von_mises("rocker", len(X), 0))}, lam


def summarise(title, coarse, fine, material):
    X, T, cases = fine[:3]
    yield_mpa, _, endurance = (v / 1e6 for v in strength(material))
    report = dict(nodes=len(X), elements=len(T), material=material, cases={})
    worst = np.zeros(len(X))
    print(f"\n{title}: {len(T)} elements ({len(coarse[1])} coarse)")
    for name, r in cases.items():
        if name == "buckling_factor":
            continue
        high, low = np.percentile(r["stress"], 99.5), np.percentile(coarse[2][name]["stress"], 99.5)
        worst = np.maximum(worst, r["stress"])
        report["cases"][name] = dict(force_n=round(r["force_n"]), peak_mpa=float(r["stress"].max()), p995_mpa=float(high),
                                     mesh_change=float(high / low - 1), yield_factor=float(yield_mpa / high))
        print(f"  {name:36} {r['force_n'] / 1000:5.1f} kN  99.5% {high:5.0f} MPa (peak {r['stress'].max():5.0f})  "
              f"mesh change {100 * (high / low - 1):+4.1f}%  yield factor {yield_mpa / high:4.1f}")
    report["picture"] = picture(X, T, worst)
    return report


def main():
    report = {}
    coarse, fine = rod(3.2), rod(2.2)
    report["rod"] = summarise("connecting rod", coarse, fine, "steel_alloy_case")
    c, t = fine[2]["compression"]["stress"], fine[2]["tension"]["stress"]
    # one compression and one tension every two revolutions, at the 99.5th percentile
    amplitude, mean = (np.percentile(c, 99.5) + np.percentile(t, 99.5)) / 2, (np.percentile(t, 99.5) - np.percentile(c, 99.5)) / 2
    _, ultimate, endurance = (v / 1e6 for v in strength("steel_alloy_case"))
    report["rod"]["fatigue_factor"] = float(1 / (amplitude / endurance + max(mean, 0) / ultimate))
    report["rod"]["buckling_factor"] = fine[2]["buckling_factor"]
    print(f"  buckling at {fine[2]['buckling_factor']:.1f} times the gas load; fatigue factor {report['rod']['fatigue_factor']:.1f}")

    coarse, fine = crank(6.0), crank(4.5)
    report["crank"] = summarise("crank", coarse, fine, "steel_alloy_case")

    coarse, fine = rocker(3.0), rocker(2.0)
    report["rocker"] = summarise("rocker plate", coarse, fine, "aluminium_forged")
    lam = fine[3]
    # drag link: two round rods of 20 mm sharing the load
    length, d = L.model["linkage"]["link_length"]["value"], 20.0
    stress = abs(lam) / 2 / (math.pi * d * d / 4)
    euler = math.pi**2 * 75000 * (math.pi * d**4 / 64) / length**2
    report["drag_link"] = dict(force_n=abs(lam), stress_mpa=stress, buckling_factor=euler / (abs(lam) / 2))
    print(f"\ndrag link: {abs(lam) / 1000:.1f} kN, {stress:.0f} MPa, buckling factor {euler / (abs(lam) / 2):.1f}")
    (OUT / "solids.json").write_text(json.dumps(report))


if __name__ == "__main__":
    sys.path.insert(0, str(OUT.parent))
    main()
