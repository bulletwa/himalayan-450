"""Stress, stiffness, natural frequencies and fatigue of the frame, swingarm and fork.

Run `cargo run --release --example loads` in sim/ first, then `.venv/bin/python fea/structures.py`.
Geometry is the estimated geometry of cad/layout.py, so read the results as those of a plausible
Himalayan-like structure, not of the real one.
"""

import csv
import json
import math
import sys
import tomllib
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfiltfilt

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "cad"), str(ROOT / "fea")]
import layout as L  # noqa: E402
from beams import Model, box, tube  # noqa: E402

OUT = ROOT / "fea" / "out"
STEEL = L.load("materials")["steel_tube"]
ALU = L.load("materials")["aluminium_cast"]
# Fully reversed fatigue strength at 2e6 cycles at a welded joint in mild steel tube (estimate).
WELD = 90e6


def strength(name):
    """Yield, ultimate and endurance strength in Pa."""
    mat = L.load("materials")[name]
    return tuple(mat[k]["value"] * 1e6 for k in ("yield_strength", "ultimate_strength", "endurance_limit"))


# Which material each member is, by name; everything else is mild steel tube.
MEMBER_MATERIAL = {"slider 43x3": "steel_alloy_case", "outer tube 56x3.5": "aluminium_forged"}
MASS = tomllib.load(open(ROOT / "params" / "mass_model.toml", "rb"))
CASES = ("standing", "braking", "launch", "cornering", "speed_bumps", "rough_track", "jump")


def m(p):
    return np.array(p, float) / 1000


HEAD, PIVOT, REAR, FRONT, OUTPUT = (m(p) for p in (L.HEAD, L.PIVOT, L.REAR, L.FRONT, L.OUTPUT))
UP = np.array(L.UP_FORK, float)
ARM, ROCKER, SHOCK_TOP, JOINT, SHOCK_LOW = (m(p) for p in L.rocker_points())
RIDER = 75.0


# ---------------------------------------------------------------------------------------- models

def frame():
    model = Model()
    for group in L.frame_tubes().values():
        for path, od, bore in group:
            model.member([m(p) for p in path], tube(od / 1000, bore / 1000), f"tube {od}x{(od - bore) / 2:g}")
    tubes = list(range(len(model.nodes)))
    mount = tube(0.035, 0.029)
    brace = tube(0.040, 0.034)
    for y in (0.100, -0.100):  # shock cross member, its braces to the spars, and rocker brackets
        side = np.sign(y)
        model.member([SHOCK_TOP, SHOCK_TOP + (0, y, 0)], brace, "shock mount 40x3")
        model.member([SHOCK_TOP + (0, y, 0), m((640, 90 * side, 800))], brace, "shock mount 40x3")
        model.member([SHOCK_TOP + (0, y, 0), m((PIVOT[0] * 1000 + 5, 118 * side, PIVOT[2] * 1000 + 30))], brace, "shock mount 40x3")
        model.member([m((557, 60 * np.sign(y), 404)), ROCKER + (0, 0.45 * y, 0)], mount, "rocker bracket")
    model.member([ROCKER + (0, 0.045, 0), ROCKER + (0, -0.045, 0)], mount, "rocker bracket")

    # Join each member end that lies near another tube.
    ends = {}
    for i, j, *_ in model.elements:
        ends[i] = ends.get(i, 0) + 1
        ends[j] = ends.get(j, 0) + 1
    neighbours = {k: {k} for k in ends}
    for i, j, *_ in model.elements:
        neighbours[i].add(j)
        neighbours[j].add(i)
    for k in [k for k, n in ends.items() if n == 1]:
        near = set(neighbours[k])
        for _ in range(2):
            near |= {b for a in near for b in neighbours[a]}
        others = [q for q in tubes if q not in near]
        q = model.nearest(model.nodes[k], others)
        if np.linalg.norm(model.nodes[q] - model.nodes[k]) < 0.075:
            model.link(k, q)

    def at(p, count=1, stiff=True):
        """A node at p, held to the nearest `count` tube nodes."""
        near = sorted(tubes, key=lambda k: np.linalg.norm(model.nodes[k] - p))[:count]
        k = model.node(p)
        for q in near:
            model.link(k, q)
        return k

    points = {
        "pivot_l": at(PIVOT + (0, 0.118, 0), 2), "pivot_r": at(PIVOT - (0, 0.118, 0), 2),
        "head_low": model.nearest(HEAD - 0.080 * UP), "head_up": model.nearest(HEAD + 0.085 * UP),
        "shock": model.nearest(SHOCK_TOP), "rocker": model.nearest(ROCKER),
        "engine": model.node(m(L.CRANK)),
    }
    # The engine is a stressed member: a stiff block held at its mounts.
    for p in (m((900, 112, 690)), m((900, -112, 690)), m((700, 70, 720)), m((700, -70, 720))):
        model.link(points["engine"], model.nearest(p, tubes))
    for y in (0.118, -0.118):
        model.link(points["engine"], model.nearest(PIVOT + (0.010, y, -0.090), tubes))
    assert model.components() == 1, "frame is not one piece"

    # Carried mass: engine, tank and fuel, rider at seat and pegs, the rest spread along the tubes.
    total = MASS["frame"]["mass"]["value"] - 40.0 + RIDER  # the model's frame body includes 40 kg of rider
    for node, kg in ((points["engine"], 48.0),):
        model.masses[node] = model.masses.get(node, 0) + kg

    def spread(kg, positions):
        for p in positions:
            k = model.nearest(m(p), tubes)
            model.masses[k] = model.masses.get(k, 0) + kg / len(positions)

    spread(19.0, [(880, 105, 860), (880, -105, 860), (975, 75, 800), (975, -75, 800)])
    spread(0.7 * RIDER, [(420, 92, 840), (420, -92, 840), (520, 92, 820), (520, -92, 820)])
    spread(0.3 * RIDER, [(600, 85, 760), (600, -85, 760)])
    steel = sum(e[5] * e[2]["A"] * np.linalg.norm(model.nodes[e[1]] - model.nodes[e[0]]) for e in model.elements)
    rest = total - sum(model.masses.values()) - steel
    for k in tubes:
        model.masses[k] = model.masses.get(k, 0) + rest / len(tubes)
    return model, points


def swingarm():
    model = Model()
    main, rear = box(0.034, 0.075, 0.002), box(0.034, 0.055, 0.002)
    for y in (0.132, -0.132):
        model.member([PIVOT + (0, y, 0), m((430, y * 1000, 460))], main, "arm box 75x34x2")
        model.member([m((430, y * 1000, 460)), m((250, y * 1000, 425)), m((120, y * 1000, 390)), REAR + (0, y, 0)], rear, "arm box 55x34x2")
    model.member([m((430, 132, 460)), m((430, -132, 460))], tube(0.050, 0.045), "cross tube")
    model.member([m((250, 132, 425)), m((250, 48, 425)), m((250, -48, 425)), m((250, -132, 425))], tube(0.045, 0.040), "link cross tube")
    model.member([PIVOT + (0, 0.132, 0), PIVOT + (0, -0.132, 0)], tube(0.045, 0.032), "pivot tube")
    model.member([REAR + (0, 0.132, 0), REAR + (0, 0.055, 0), REAR, REAR - (0, 0.055, 0), REAR - (0, 0.132, 0)], tube(0.036, 0.012), "axle", stressed=False)
    for y in (0.048, -0.048):
        lug = model.node(ARM + (0, y, 0))
        model.link(lug, model.nearest(m((250, y * 1000, 425))))
    points = {"pivot_l": model.nearest(PIVOT + (0, 0.132, 0)), "pivot_r": model.nearest(PIVOT - (0, 0.132, 0)),
              "axle": model.nearest(REAR), "bearing_l": model.nearest(REAR + (0, 0.055, 0)), "bearing_r": model.nearest(REAR - (0, 0.055, 0)),
              "arm_l": model.nearest(ARM + (0, 0.048, 0)), "arm_r": model.nearest(ARM - (0, 0.048, 0))}
    return model, points


def fork():
    model = Model()
    inner, outer = tube(0.043, 0.037), tube(0.056, 0.049)
    at = lambda t, y=0.0: FRONT + t / 1000 * UP + (0, y, 0)
    head_t = float((HEAD - FRONT) @ UP) * 1000
    lower, upper = head_t - 110, min(head_t + 120, 854)
    for y in (0.100, -0.100):
        model.member([at(0, y), at(350, y)], inner, "slider 43x3")
        model.member([at(350, y), at(520, y), at(lower, y), at(upper, y)], outer, "outer tube 56x3.5", E=72e9, nu=0.33, density=2680)
    yoke = box(0.035, 0.070, 0.012)
    stem_low, stem_up = HEAD - 0.080 * UP, HEAD + 0.085 * UP
    for t, stem in ((lower, stem_low), (upper, stem_up)):
        model.member([at(t, 0.100), at(t), at(t, -0.100)], yoke, "yoke", E=75e9, nu=0.33, density=2700, stressed=False)
        model.link(model.nearest(at(t)), model.node(stem))
    model.member([stem_low, stem_up], tube(0.030, 0.020), "steering stem")
    model.member([at(0, 0.100), at(0), at(0, -0.100)], tube(0.032, 0.010), "axle", stressed=False)
    points = {"stem_low": model.nearest(stem_low), "stem_up": model.nearest(stem_up), "axle": model.nearest(at(0))}
    return model, points


# ----------------------------------------------------------------------------------------- loads

def read_case(name):
    rows = list(csv.DictReader(open(OUT / "loads" / f"{name}.csv")))
    case = {k: np.array([float(r[k]) for r in rows]) for k in rows[0]}
    # The simulator has no cush drive, so engine torque pulses reach the chain unsoftened.
    # Smooth them out as the rubber in the rear hub would (25 Hz, zero phase).
    case["chain"] = sosfiltfilt(butter(4, 25, fs=1000, output="sos"), case["chain"])
    return case


def linkage(travel):
    """Arm point, link joint and shock eye at each rear wheel travel (arrays of vectors)."""
    link = {k: v["value"] for k, v in L.model["linkage"].items()}
    a, b, length = link["rocker_link_arm"] / 1000, link["rocker_shock_arm"] / 1000, link["link_length"] / 1000
    rel = REAR - PIVOT
    radius, start = math.hypot(rel[0], rel[2]), math.atan2(rel[2], -rel[0])
    swing = np.arcsin(np.clip((radius * math.sin(start) + travel) / radius, -1, 1)) - start
    n = len(travel)
    offset = ARM - PIVOT
    arm = np.tile(PIVOT, (n, 1))
    # compression turns the arm so that points behind the pivot rise
    arm[:, 0] += offset[0] * np.cos(swing) + offset[2] * np.sin(swing)
    arm[:, 2] += -offset[0] * np.sin(swing) + offset[2] * np.cos(swing)
    d = arm - ROCKER
    dist = np.hypot(d[:, 0], d[:, 2])
    angle = np.arctan2(d[:, 2], d[:, 0]) + np.arccos(np.clip((a * a + dist**2 - length**2) / (2 * a * dist), -1, 1))
    at = lambda r, ang: ROCKER + r * np.stack([np.cos(ang), np.zeros(n), np.sin(ang)], axis=1)
    return arm, at(a, angle), at(b, angle + link["rocker_angle"])


def interface_forces(c):
    """What each part of the structure does to the others, per sample."""
    n = len(c["t"])
    vec = lambda k: np.stack([c[k + "x"], c[k + "y"], c[k + "z"]], axis=1)
    Ff, Fr, pf, pr = vec("ff"), vec("fr"), vec("fp"), vec("rp")
    M = sum(MASS[k]["mass"]["value"] for k in ("frame", "fork_upper", "fork_lower", "front_wheel", "swingarm", "rear_wheel")) + 35.0
    m_front = sum(MASS[k]["mass"]["value"] for k in ("fork_upper", "fork_lower", "front_wheel"))
    m_rear = MASS["swingarm"]["mass"]["value"] + MASS["rear_wheel"]["mass"]["value"]
    specific = (Ff + Fr) / M  # acceleration minus gravity

    T = c["chain"]
    out_sprocket, rear_sprocket = OUTPUT + (0, 0.112, 0.030), REAR + (0, 0.112, 0.096)
    u = rear_sprocket - out_sprocket
    u /= np.linalg.norm(u)
    chain_front = T[:, None] * u
    chain_rear = -chain_front

    arm, joint, eye = linkage(c["rear"])
    unit = lambda v: v / np.linalg.norm(v, axis=1)[:, None]
    us, ul = unit(eye - SHOCK_TOP), unit(joint - arm)
    S = c["shock"][:, None]
    cross_y = lambda a, b: (a[:, 2] * b[:, 0] - a[:, 0] * b[:, 2])
    lam = -cross_y(eye - ROCKER, S * us) / cross_y(joint - ROCKER, ul)
    link_on_arm = -lam[:, None] * ul
    rocker_on_frame = S * us + lam[:, None] * ul
    shock_on_frame = -S * us

    weight = lambda mass: -mass * specific
    on_pivot = Fr + chain_rear + link_on_arm + weight(m_rear)  # swingarm on the frame
    pivot_moment = (np.cross(pr - PIVOT, Fr) + np.cross(rear_sprocket - PIVOT, chain_rear) + np.cross(arm - PIVOT, link_on_arm))
    pivot_moment[:, 1] = 0  # the pivot turns freely
    head_force = Ff + weight(m_front)
    parts = [(MASS[k]["mass"]["value"], k) for k in ("fork_upper", "fork_lower", "front_wheel")]
    com = sum(kg * (FRONT + t * UP) for (kg, _), t in zip(parts, (0.55, 0.25, 0.0))) / m_front
    head_moment = np.cross(pf - HEAD, Ff) + np.cross(com - HEAD, weight(m_front))
    return dict(n=n, Ff=Ff, Fr=Fr, pf=pf, pr=pr, arm=arm, chain_rear=chain_rear, chain_front=chain_front, rear_sprocket=rear_sprocket,
                link_on_arm=link_on_arm, rocker_on_frame=rocker_on_frame, shock_on_frame=shock_on_frame,
                on_pivot=on_pivot, pivot_moment=pivot_moment, head_force=head_force, head_moment=head_moment,
                specific=specific, M=M)


def put(loads, node, force=None, moment=None):
    if force is not None:
        loads[6 * node:6 * node + 3] += force.T
    if moment is not None:
        loads[6 * node + 3:6 * node + 6] += moment.T


def inertia_relief(model, loads):
    """Balance the applied loads with the inertia of the carried masses (rigid-body motion)."""
    masses = np.zeros(len(model.nodes))
    for k, kg in model.masses.items():
        masses[k] += kg
    for e in model.elements:
        kg = e[5] * e[2]["A"] * np.linalg.norm(model.nodes[e[1]] - model.nodes[e[0]])
        masses[e[0]] += kg / 2
        masses[e[1]] += kg / 2
    X = np.array(model.nodes)
    com = masses @ X / masses.sum()
    r = X - com
    F = loads[0::6], loads[1::6], loads[2::6]
    force = np.stack([f.sum(axis=0) for f in F])
    moment = np.stack([loads[3 + k::6].sum(axis=0) for k in range(3)])
    moment += sum(np.cross(r[n], np.stack([F[0][n], F[1][n], F[2][n]]).T).T for n in range(len(X)))
    inertia = sum(kg * (np.dot(v, v) * np.eye(3) - np.outer(v, v)) for kg, v in zip(masses, r))
    a = force / masses.sum()
    alpha = np.linalg.solve(inertia, moment)
    out = loads.copy()
    for n, kg in enumerate(masses):
        out[6 * n:6 * n + 3] -= kg * (a + np.cross(alpha.T, r[n]).T)
    return out


def frame_loads(model, points, f):
    loads = np.zeros((6 * len(model.nodes), f["n"]))
    low, up = points["head_low"], points["head_up"]
    d = np.linalg.norm(model.nodes[up] - model.nodes[low])
    e = (model.nodes[up] - model.nodes[low]) / d
    # moment about the lower bearing, carried as a couple between the two bearings
    moment = f["head_moment"] + np.cross(HEAD - model.nodes[low], f["head_force"])
    axial = (moment @ e)[:, None] * e
    couple = np.cross(moment - axial, e) / d
    put(loads, up, couple)
    put(loads, low, f["head_force"] - couple, axial)
    left, right = points["pivot_l"], points["pivot_r"]
    span = 0.236
    Mx, Mz = f["pivot_moment"][:, 0], f["pivot_moment"][:, 2]
    side = np.zeros((f["n"], 3))
    side[:, 2], side[:, 0] = Mx / span, -Mz / span  # pair of forces at +y (left) and -y
    put(loads, left, f["on_pivot"] / 2 + side)
    put(loads, right, f["on_pivot"] / 2 - side)
    put(loads, points["shock"], f["shock_on_frame"])
    put(loads, points["rocker"], f["rocker_on_frame"])
    # The chain's sideways offset from the centre plane also twists the frame.
    put(loads, points["engine"], f["chain_front"], np.cross(np.array([0, 0.112, 0]), f["chain_front"])
        + np.cross(OUTPUT - model.nodes[points["engine"]], f["chain_front"]))
    return inertia_relief(model, loads)


def swingarm_loads(model, points, f):
    loads = np.zeros((6 * len(model.nodes), f["n"]))
    moment = np.cross(f["pr"] - REAR, f["Fr"]) + np.cross(f["rear_sprocket"] - REAR, f["chain_rear"])
    for k in ("bearing_l", "bearing_r"):
        put(loads, points[k], (f["Fr"] + f["chain_rear"]) / 2, moment / 2)
    for k in ("arm_l", "arm_r"):
        put(loads, points[k], f["link_on_arm"] / 2)
    return loads


def swingarm_support(model, points):
    fixed = []
    for k in ("pivot_l", "pivot_r"):
        fixed += [6 * points[k] + d for d in (0, 1, 2)]
    # The drag link stops the arm turning about the pivot.
    u = (JOINT - ARM) / np.linalg.norm(JOINT - ARM)
    springs = [(points[k], u, 2e8) for k in ("arm_l", "arm_r")]
    return fixed, springs


def fork_loads(model, points, f):
    loads = np.zeros((6 * len(model.nodes), f["n"]))
    moment = np.cross(f["pf"] - FRONT, f["Ff"])
    put(loads, points["axle"], f["Ff"], moment)
    return loads


def fork_support(model, points):
    fixed = [6 * points["stem_low"] + d for d in (0, 1, 2)] + [6 * points["stem_up"] + d for d in (0, 1, 2)]
    # The rider holds the bars: no spin about the steering axis.
    fixed.append(6 * points["stem_low"] + 5)
    return fixed, []


def frame_support(model, points):
    # Any six restraints do: after inertia relief they carry nothing.
    a, b = points["pivot_l"], points["pivot_r"]
    c = points["head_up"]
    return [6 * a, 6 * a + 1, 6 * a + 2, 6 * b, 6 * b + 2, 6 * c + 2], []


# --------------------------------------------------------------------------------------- results

def rainflow(x):
    """(range, mean, count) of the cycles in a history."""
    d = np.diff(x)
    keep = np.r_[True, d[:-1] * d[1:] < 0, True]
    stack, out = [], []
    for v in x[keep]:
        stack.append(v)
        while len(stack) >= 3:
            last, before = abs(stack[-1] - stack[-2]), abs(stack[-2] - stack[-3])
            if last < before:
                break
            mean = (stack[-2] + stack[-3]) / 2
            if len(stack) == 3:
                out.append((before, mean, 0.5))
                stack.pop(0)
            else:
                out.append((before, mean, 1.0))
                del stack[-3:-1]
    out += [(abs(b - a), (a + b) / 2, 0.5) for a, b in zip(stack, stack[1:])]
    return out


def damage(history, welded, material):
    """Miner damage of one pass through a stress history."""
    _, ultimate, endurance = strength(material)
    limit, slope = (WELD, 3.0) if welded else (endurance, 5.0)
    total = 0.0
    for span, mean, count in rainflow(history):
        amplitude = span / 2 / max(1 - max(mean, 0) / ultimate, 0.05)  # Goodman
        if amplitude > 0.3 * limit:  # smaller cycles do no measurable damage
            total += count / (2e6 * (limit / amplitude)**slope)
    return total


def joints(model):
    """Nodes where members meet, which are welds."""
    count = {}
    for e in model.elements:
        for k in e[:2]:
            count.setdefault(k, set()).add(e[6])
            count[k].add(("n", e[0] + e[1] - k))
    return {k for k, v in count.items() if sum(isinstance(x, tuple) for x in v) > 2}


def analyse(title, model, points, load_fn, support, cases):
    model.assemble()
    fixed, springs = support(model, points)
    welded = joints(model) if title != "fork" else set()  # the fork is clamped, not welded
    materials = [MEMBER_MATERIAL.get(e[6], "steel_tube") for e in model.elements]
    yields = np.array([strength(mat)[0] for mat in materials])
    stressed = np.array([e[7] for e in model.elements])
    results, peak_end = {}, np.zeros((len(model.elements), 2))
    for name, forces in cases.items():
        loads = load_fn(model, points, forces)
        u = model.solve(loads, fixed, springs)
        normal, shear = model.stresses(u)
        vm = np.sqrt(np.abs(normal).max(axis=2)**2 + 3 * shear**2)  # elements, ends, samples
        vm[~stressed] = 0
        worst = np.unravel_index(np.argmax(vm / yields[:, None, None]), vm.shape)  # closest to yield
        peak_end = np.maximum(peak_end, vm.max(axis=2))
        # fatigue at the thirty highest-ranging points
        swing = (normal.max(axis=3) - normal.min(axis=3))
        swing[~stressed] = 0
        total = 0.0
        if name != "standing":
            for flat in np.argsort(swing, axis=None)[-60:]:
                e, end, p = np.unravel_index(flat, swing.shape)
                total = max(total, damage(normal[e, end, p], model.elements[e][end] in welded, materials[e]))
        results[name] = dict(peak_mpa=float(vm[worst]) / 1e6, where=model.elements[worst[0]][6],
                             at_mm=[round(float(v) * 1000) for v in model.nodes[model.elements[worst[0]][worst[1]]]],
                             yield_factor=float(yields[worst[0]] / vm[worst]), repeats_to_failure=1 / total if total else None,
                             deflection_mm=float(np.abs(u[np.arange(len(u)) % 6 < 3]).max()) * 1000)
        if title == "frame":
            residual = float(np.abs(model.K[fixed] @ u - loads[fixed]).max())
            assert residual < 50, f"inertia relief left {residual} N at the supports"
    segments = [dict(a=[round(float(v), 4) for v in model.nodes[e[0]]], b=[round(float(v), 4) for v in model.nodes[e[1]]],
                     d=e[2].get("Zy", 0) and round(2 * e[2]["Iy"] / e[2]["Zy"], 4),
                     s=[round(float(peak_end[i, 0]) / 1e6, 1), round(float(peak_end[i, 1]) / 1e6, 1)], y=float(yields[i]) / 1e6)
                for i, e in enumerate(model.elements) if e[7] or e[6] == "yoke"]
    return results, segments


def rotation_stiffness(model, points, fixed, node, moment_axis):
    """Nm per radian for a moment about `moment_axis` applied at `node`."""
    loads = np.zeros((6 * len(model.nodes), 1))
    loads[6 * node + 3:6 * node + 6, 0] = 1000 * moment_axis
    u = model.solve(loads, fixed)
    return 1000 / float(u[6 * node + 3:6 * node + 6, 0] @ moment_axis)


def force_stiffness(model, fixed, node, direction):
    loads = np.zeros((6 * len(model.nodes), 1))
    loads[6 * node:6 * node + 3, 0] = 1000 * direction
    u = model.solve(loads, fixed)
    return 1000 / float(u[6 * node:6 * node + 3, 0] @ direction)


def stiffnesses(models):
    X, Y = np.array([1.0, 0, 0]), np.array([0.0, 1, 0])
    out = {}
    model, p = models["frame"]
    pivots = [6 * p[k] + d for k in ("pivot_l", "pivot_r") for d in range(6)]
    mid = model.nearest(HEAD)
    across = np.cross(UP, Y)  # square to the steering axis, in the bike's plane
    out["frame_twist_nm_per_rad"] = rotation_stiffness(model, p, pivots, mid, across)
    out["frame_lateral_n_per_m"] = force_stiffness(model, pivots, mid, Y)
    model, p = models["swingarm"]
    pivots = [6 * p[k] + d for k in ("pivot_l", "pivot_r") for d in range(6)]
    out["swingarm_twist_nm_per_rad"] = rotation_stiffness(model, p, pivots, p["axle"], X)
    out["swingarm_lateral_n_per_m"] = force_stiffness(model, pivots, p["axle"], Y)
    model, p = models["fork"]
    held = [6 * p[k] + d for k in ("stem_low", "stem_up") for d in range(6)]
    out["fork_lateral_n_per_m"] = force_stiffness(model, held, p["axle"], Y)
    out["fork_bending_n_per_m"] = force_stiffness(model, held, p["axle"], across)
    out["fork_twist_nm_per_rad"] = rotation_stiffness(model, p, held, p["axle"], UP)
    return out


def main():
    cases = {name: interface_forces(read_case(name)) for name in CASES}
    models = {"frame": frame(), "swingarm": swingarm(), "fork": fork()}
    support = {"frame": frame_support, "swingarm": swingarm_support, "fork": fork_support}
    load = {"frame": frame_loads, "swingarm": swingarm_loads, "fork": fork_loads}
    report = {}
    for name, (model, points) in models.items():
        results, segments = analyse(name, model, points, load[name], support[name], cases)
        modes = model.frequencies(4)[0] if name == "frame" else model.frequencies(4, fixed=support[name](model, points)[0])[0]
        report[name] = dict(cases=results, segments=segments, modes_hz=[round(float(v), 1) for v in modes])
        print(f"\n{name}: {len(model.nodes)} nodes, natural frequencies {report[name]['modes_hz']} Hz")
        for case, r in results.items():
            life = f"{r['repeats_to_failure']:.3g}" if r["repeats_to_failure"] and r["repeats_to_failure"] < 1e9 else "no damage"
            print(f"  {case:12} peak {r['peak_mpa']:6.0f} MPa  yield factor {r['yield_factor']:5.1f}  repeats to failure {life:>9}"
                  f"  deflection {r['deflection_mm']:5.2f} mm  {r['where']} at {r['at_mm']}")
    report["stiffness"] = stiffnesses(models)
    print("\nstiffness:", {k: f"{v:.3g}" for k, v in report["stiffness"].items()})
    s = report["stiffness"]
    (ROOT / "params" / "stiffness.toml").write_text(
        "# Written by fea/structures.py from the estimated frame and swingarm geometry.\n[structure]\n"
        f'frame_twist = {{ value = {s["frame_twist_nm_per_rad"]:.0f}, unit = "N*m/rad", source = "derived" }}\n'
        f'swingarm_twist = {{ value = {s["swingarm_twist_nm_per_rad"]:.0f}, unit = "N*m/rad", source = "derived" }}\n')
    OUT.mkdir(exist_ok=True)
    (OUT / "structures.json").write_text(json.dumps(report))


if __name__ == "__main__":
    main()
