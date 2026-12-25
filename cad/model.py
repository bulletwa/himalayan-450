"""Builds every catalogue part: role, shape, material, mass and place. Writes

    cad/parts.csv                  one row per part number (private: catalogue data)
    godot/assets/bike.json         meshes and instances for the viewer (private)
    cad/out/<group>.step           solid models per group (private)
    params/mass_model.toml         totals per physics body, used by the simulator

    .venv/bin/python cad/model.py [--step]
"""

import collections
import csv
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from build123d import Compound, Location, Plane, Vector, export_step

sys.path.insert(0, str(Path(__file__).resolve().parent))
import camo  # noqa: E402
import finishes  # noqa: E402
import layout as L  # noqa: E402
import shapes as s  # noqa: E402
import surface as sf  # noqa: E402

ROOT = L.ROOT
MATERIALS = L.load("materials")
COLOURS = {
    "steel_tube": (0.09, 0.09, 0.1), "steel_alloy_case": (0.45, 0.46, 0.48), "aluminium_cast": (0.3, 0.31, 0.33),
    "aluminium_forged": (0.62, 0.63, 0.65), "stainless": (0.7, 0.68, 0.64), "pp_plastic": (0.12, 0.13, 0.15),
    "rubber": (0.04, 0.04, 0.04), "nylon": (0.2, 0.2, 0.18), "copper": (0.75, 0.45, 0.25), "glass": (0.6, 0.75, 0.85),
    "foam": (0.05, 0.05, 0.05), "electrical": (0.07, 0.08, 0.08), "battery": (0.08, 0.08, 0.1), "harness": (0.03, 0.03, 0.03),
    "friction": (0.4, 0.25, 0.1), "paper": (0.8, 0.6, 0.2), "gasket": (0.25, 0.4, 0.55), "ceramic": (0.9, 0.9, 0.86),
}
# Fluids bring the dry figure up to the kerb figure; (grams, position, body)
FLUIDS = {
    "fuel (90% of 17 L)": (11400, (820, 0, 950), 0), "engine oil": (1800, (L.CRANK[0] - 20, 0, L.CRANK[2] - 70), 0),
    "coolant": (1100, (990, 0, 690), 0), "fork oil": (950, L.fork(250), 3), "brake fluid": (150, (600, 0, 600), 0),
}
DRY_MASS = L.chassis["mass"]["dry"]["value"] * 1000

# Catalogue rows that are not one physical piece on this bike.
ASSEMBLY = re.compile(r"ENGINE COMPLETE|OVERHAULING|STARTER CLUTCH & STATOR|^CLUTCH ASSEMBLY|CENTER ASSY CLUTCH|^FORK ASSEMBLY|^(DRIVE|COUNTER) SHAFT ASSEMBLY"
                      r"|CHAIN & SPROCKET|CYLINDER HEAD SUB ASSY|WHEEL ASSEMBLY|WHEEL ASSY|^WHEEL, (FRONT|REAR)|^CALIPER ASSY|^HANDLEBAR ASSEMBLY$|^RADIATOR ASSEMBLY"
                      r"|^FAN ASSY|^LED HEADLAMP ASSY|OIL FILTER KIT|CLUTCH COVER GASKET KIT")
SERVICE = re.compile(r"\bKIT\b|MAJOR KIT|BOOT \(F Master|^M/C BOOT|PISTON ASSY$|CONNECTOR KIT|FORK KIT|Clip Kit", re.I)
SERVICE_KEEP = re.compile(r"CYLINDER BARREL WITH PISTON|BRAKE HOSE KIT|BRAKE LEVER KIT|BRACKET ASSEMBLY KIT|COMMON KEY|Banjo Bolt|PAD PIN", re.I)
OTHER_COLOUR = re.compile(r"SLATE|OLIVE|GOLD|KAZA|KAMET")
ALTERNATE = re.compile(r"GRADE[ -]?B\b|\(GRADE B\)|- B GRADE|^DRIVE CHAIN 520|^BARREL, MC|HIMALAYAN SALT$")


def role_of(name):
    if re.match(r"SHIM( VALVE)? \d", name):
        return "fitted" if name == "SHIM VALVE 1.98" else "alternative size"
    if ASSEMBLY.search(name):
        return "assembly of other rows"
    if SERVICE.search(name) and not SERVICE_KEEP.search(name):
        return "service kit"
    if ALTERNATE.search(name) and "ORNAMENTED" not in name:
        return "alternative"
    if OTHER_COLOUR.search(name) and not re.search(r"DECAL.*POPPY", name):
        return "other colour"
    if re.search(r"DECAL.*POPPY", name) is None and re.search(r"POPPY BLUE", name):
        return "other colour"
    return "fitted"


def size_from_name(name):
    """(thread diameter, length) from names such as 'M10 X 45' or '6.2 X 14 X 1'."""
    m = re.search(r"\bM(\d+(?:\.\d+)?)(?:\s*[xX×]\s*L?(\d+(?:\.\d+)?))?(?:\s*[xX×]\s*(\d+(?:\.\d+)?))?", name)
    if not m:
        return None, None
    d = float(m.group(1))
    second, third = (float(g) if g else None for g in (m.group(2), m.group(3)))
    if second is not None and second < 3 and third:  # M10 x 1.25 x 60
        second = third
    return d, second if second and second >= 4 else None


def numbers(name):
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", name)]


def generic(name, count, diagram, used):
    """Standard hardware and anything without its own rule: typed shape near its assembly."""
    key = next((k for k in L.ANCHORS if diagram.startswith(k)), "Frame")
    anchor, body, radius, half = L.ANCHORS[key]
    d, length = size_from_name(name)
    nums = numbers(name)
    conf, mass, colour = "nominal", None, None
    up = name.upper()
    if re.search(r"BOLT|SCREW|STUD|DOWEL PIN", up):
        d = d or 6.0
        head = "socket" if re.search(r"CAP|SOC|ALLEN", up) else "button" if re.search(r"BUT|PAN", up) else "hex"
        shape, material, conf = s.bolt(d, length or 3 * d, head), "steel_tube", "standard" if length else "nominal"
    elif re.search(r"\bNUT\b|LOCKNUT", up) and "NUT PLATE" not in up and "CLIP" not in up:
        shape, material, conf = s.nut(d or 6.0), "steel_tube", "standard" if d else "nominal"
    elif "WASHER" in up:
        d = d or 6.0
        sized = re.search(r"(\d+(?:\.\d+)?)\s*[xX]\s*(\d+(?:\.\d+)?)\s*[xX]\s*(\d+(?:\.\d+)?)", name)
        a, b, c = (float(g) for g in sized.groups()) if sized else (d, 2 * d, 1.5)
        shape, material, conf = s.washer(a, max(b, a + 1), c), "copper" if "COPPER" in up else "steel_tube", "standard" if sized else "nominal"
    elif re.search(r"O.?RING|'O' RING", up):
        material, shape = "rubber", s.oring(min(nums[0], 70) if nums else 14, min(nums[1], 4) if len(nums) > 1 and nums[1] < 6 else 2)
        conf = "standard" if nums else "nominal"
    elif "SEAL" in up:
        material, shape = "rubber", s.seal(14, 24, 5)
    elif re.search(r"CIRCLIP|E-CLIP", up):
        material, shape = "steel_alloy_case", s.washer(14, 18, 1)
    elif "BEARING" in up:
        material, shape = "steel_alloy_case", s.bearing(14, 22, 12)
    elif re.search(r"GROMMET|BUSH|DAMPER|BOOT|BUMPER|FOOT RUBBER|RUBBER", up):
        material, shape = "rubber", s.cylinder(20, 9, 8)
    elif re.search(r"CLAMP", up):
        material, shape = "stainless", s.cylinder(30, 10, 27)
    elif re.search(r"CLIP|STRAP|TIE|HOLDER|GUIDE", up):
        material, shape = "nylon", s.box(22, 14, 6, 1)
    elif re.search(r"SPRING", up):
        material, shape = "steel_alloy_case", s.spring(12, 1.6, 40, 9)
    elif re.search(r"SPACER|SLEEVE|TOP HAT|DOWEL|LIMITER|BOSS", up):
        material, shape = "aluminium_forged" if "DOWEL" not in up else "steel_tube", s.cylinder(16, 14, 9)
    elif re.search(r"BRACKET|PLATE|BRKT|MOUNT|RETAINER|HANGER|STOPPER|ARM|ADJUSTER|SHUNT|LOCK", up):
        material, shape = "steel_tube", s.box(46, 3, 30, 1)
    elif re.search(r"SENSOR|SWITCH|SOCKET|UNIT|CAP INJECTOR|CONNECTOR|INSERT|KEY", up):
        material, shape = "electrical", s.box(28, 18, 16, 3)
    elif re.search(r"HOSE|PIPE|TUBE|CABLE", up):
        material, shape = "rubber", s.tube(((0, 0, 0), (50, 0, 20), (90, 0, 20)), 10)
    elif "GASKET" in up or "LABEL" in up or "STICKER" in up or "DECAL" in up:
        material, shape = "gasket", s.washer(20, 36, 0.8)
    else:
        material, shape = "nylon", s.box(30, 20, 14, 3)
    out = []
    for _ in range(count):
        n = used[key]
        used[key] += 1
        a = n * 2.399963  # golden angle spreads them without overlap
        side = 0 if not half else (half if n % 2 else -half)
        y = anchor[1] + side
        axis = (0, 1 if y >= 0 else -1, 0)
        r = radius * (0.55 + 0.45 * ((n * 7) % 10) / 9)
        out.append(L.item(shape, (anchor[0] + r * math.cos(a), y, anchor[2] + r * math.sin(a)), material, body=body, axis=axis,
                          group=key.lower(), conf=conf, mass=mass, colour=colour))
        out[-1]["loose"] = True  # position is a stand-in, whatever the shape
    return out


def mesh_of(shape, cache):
    key = id(shape)
    if key not in cache:
        v, t = shape.tessellate(*((0.2, 0.3) if getattr(shape, "fine", False) else (1.0, 0.5)))
        verts = np.array([(p.X, p.Y, p.Z) for p in v], dtype=float)
        tris = np.array(t, dtype=np.int64).reshape(-1, 3)
        cache[key] = (len(cache), verts, tris, shape)
    return cache[key]


def mass_properties(verts, tris):
    """Volume, area, centroid and unit-density inertia about the centroid of a closed mesh."""
    a, b, c = (verts[tris[:, i]] for i in range(3))
    vol6 = np.einsum("ij,ij->i", a, np.cross(b, c))
    volume = vol6.sum() / 6
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2
    if abs(volume) < 1e-9:
        return 0.0, area, verts.mean(axis=0), np.zeros((3, 3))
    centroid = ((a + b + c) / 4 * vol6[:, None]).sum(axis=0) / (6 * volume)
    a, b, c = a - centroid, b - centroid, c - centroid
    vol6 = np.einsum("ij,ij->i", a, np.cross(b, c))
    total = a + b + c
    second = sum(np.einsum("n,ni,nj->ij", vol6, p, p) for p in (a, b, c, total)) / 120
    second *= np.sign(volume)
    return abs(volume), area, centroid, np.trace(second) * np.eye(3) - second


def placement(item):
    """Rotation matrix whose local Z follows the item's axis, and the position."""
    z = np.array(item["axis"], dtype=float)
    z /= np.linalg.norm(z)
    ref = np.array((1.0, 0, 0)) if abs(z[0]) < 0.9 else np.array((0, 1.0, 0))
    x = ref - z * ref.dot(z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.column_stack((x, y, z))
    if item["spin"]:
        a = math.radians(item["spin"])
        R = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]]) @ R
    return R, np.array(item["at"], dtype=float)


def build():
    # Rows this script adds itself (the head casting) are written to parts.csv too: drop them, or each run adds another.
    rows = [r for r in csv.DictReader(open(ROOT / "cad" / "parts.csv")) if r["sku"] != "(casting)"]
    rules = [(re.compile(p, re.I), f) for p, f in L.rules() if f is not None]
    head_rule = next(f for p, f in L.rules() if p == r"__HEAD__")
    used = collections.defaultdict(int)
    meshes, instances = {}, []
    matched_once = set()

    for row in rows:
        name = row["name"]
        row["role"] = role_of(name) if row["in_base"] == "yes" else "other market or variant"
        row.update(pieces="", mass_g="", confidence="", model_material="")
        if row["role"] != "fitted":
            continue
        count = max(1, int(float(row["qty"] or 1)))
        diagram = row["diagrams"].split(";")[0]
        items = None
        for pattern, make in rules:
            if pattern.search(name):
                # A rule builds every copy of the part, so apply it for the first row only.
                items = make() if pattern.pattern not in matched_once else generic(name, count, diagram, used)
                matched_once.add(pattern.pattern)
                break
        if items is None:
            items = generic(name, min(count, 40), diagram, used)
        for item in items:
            instances.append((row, item))
    # The catalogue has no plain "cylinder head" row (only a sub-assembly), so add its casting.
    head_row = dict.fromkeys(rows[0], "")
    head_row.update(sku="(casting)", name="CYLINDER HEAD CASTING", qty="1", in_base="yes", role="added, not a catalogue row", diagrams="Cylinder Head")
    rows.append(head_row)
    instances.extend((head_row, piece) for piece in head_rule())
    return rows, instances, meshes


def evaluate(instances, meshes):
    """Mass and inertia of every instance, then scale the guessed masses to the official dry mass."""
    done = []
    for row, item in instances:
        index, verts, tris, _ = mesh_of(item["shape"], meshes)
        volume, area, centroid, inertia = mass_properties(verts, tris)
        density = MATERIALS[item["material"]]["density"]["value"] * 1e-6  # g/mm^3
        if item["mass"] is not None:
            grams, fixed = float(item["mass"]), True
        else:
            solid = volume if not item["shell"] else min(volume, area * item["shell"])
            grams, fixed = solid * density, item["conf"] == "standard"
        R, at = placement(item)
        done.append(dict(row=row, item=item, mesh=index, grams=grams, fixed=fixed, R=R, at=at,
                         com=at + R @ centroid, inertia=R @ (inertia * (grams / volume if volume else 0)) @ R.T))
    # A row's quoted mass rule may describe several pieces; split it so the row is not counted twice.
    groups = collections.defaultdict(list)
    for d in done:
        if d["item"]["mass"] is not None:
            groups[(d["row"]["sku"], d["item"]["mass"])].append(d)
    for members in groups.values():
        total = members[0]["item"]["mass"]
        if len({m["mesh"] for m in members}) == 1 and len(members) > 1 and total > 1000:
            for m in members:
                m["inertia"] *= 1 / len(members)
                m["grams"] = total / len(members)
    fixed = sum(d["grams"] for d in done if d["fixed"])
    free = sum(d["grams"] for d in done if not d["fixed"])
    scale = (DRY_MASS - fixed) / free
    for d in done:
        if not d["fixed"]:
            d["grams"] *= scale
            d["inertia"] *= scale
    return done, fixed, free, scale


def totals(done):
    """Mass, centre of mass and inertia tensor of each physics body, fluids included."""
    parts = collections.defaultdict(list)
    for d in done:
        parts[d["item"]["body"]].append((d["grams"], d["com"], d["inertia"]))
    for grams, at, body in FLUIDS.values():
        parts[body].append((grams, np.array(at, dtype=float), np.zeros((3, 3))))
    out = {}
    for body, items in parts.items():
        mass = sum(m for m, _, _ in items)
        com = sum(m * c for m, c, _ in items) / mass
        inertia = sum(I + m * (np.dot(c - com, c - com) * np.eye(3) - np.outer(c - com, c - com)) for m, c, I in items)
        out[body] = (mass / 1000, com / 1000, inertia / 1e9)
    return out


BODY_NAMES = {0: "frame", 2: "fork_upper", 3: "fork_lower", 4: "front_wheel", 5: "swingarm", 6: "rear_wheel"}


def write_mass_model(body_totals):
    lines = ["# Generated by cad/model.py: totals of all modelled parts and fluids per physics body.",
             "# Positions in mm (x forward from the rear axle, z up), design pose. Shapes are estimates.", ""]
    for body, name in BODY_NAMES.items():
        mass, com, I = body_totals[body]
        lines.append(f"[{name}]")
        for key, value, unit in (("mass", mass, "kg"), ("com_x", com[0] * 1000, "mm"), ("com_z", com[2] * 1000, "mm"),
                                 ("ixx", I[0, 0], "kg*m^2"), ("iyy", I[1, 1], "kg*m^2"), ("izz", I[2, 2], "kg*m^2"), ("ixz", I[0, 2], "kg*m^2")):
            lines.append(f'{key} = {{ value = {value:.4f}, unit = "{unit}", source = "derived" }}')
        lines.append("")
    (ROOT / "params" / "mass_model.toml").write_text("\n".join(lines))


def to_godot(p):
    return [round(-p[1] / 1000, 5), round(p[2] / 1000, 5), round(-p[0] / 1000, 5)]


C = np.array([[0, -1, 0], [0, 0, 1], [-1, 0, 0]], dtype=float)  # bike axes -> Godot axes


METALS = ("steel", "alumin", "stainless", "copper")


def finish_of(item, colour):
    """The finish of a piece that did not name one."""
    if item["finish"]:
        return item["finish"]
    material, group = item["material"], item["group"]
    if group in ("engine", "transmission") and not item["cut"]:
        return "hidden"
    if tuple(colour) == L.PAINT:
        return "paint"
    if tuple(colour) == L.BRIGHT:
        return "zinc"
    if tuple(colour) == L.SUMP:
        return "sump"
    if material == "rubber":
        return "rubber"
    if material == "glass":
        return "smoked"
    if material == "foam":
        return "seat"
    if material.startswith(METALS):
        if max(colour) < 0.25:
            return "engine_black" if group in ("engine", "covers", "transmission") else "powder"
        return "copper" if material == "copper" else "zinc" if material.startswith("steel") else "alu"
    return "plastic"


def display_mesh(d):
    """The mesh to draw, in the item's own coordinates."""
    item = d["item"]
    if item["visual"] is not None:  # authored in bike coordinates at the design pose
        return sf.Mesh((item["visual"].v - d["at"]) @ d["R"], item["visual"].t)
    visual = getattr(item["shape"], "visual", None)
    if visual is not None:
        return visual
    fine = getattr(item["shape"], "fine", False)
    v, t = item["shape"].tessellate(*((0.1, 0.2) if fine else (0.25, 0.2)))
    return sf.Mesh(np.array([(p.X, p.Y, p.Z) for p in v]), t)


def camo_uv(world):
    """Where each point of a painted panel falls on the official picture; tops unfold downwards."""
    u = 545 + world[:, 0] * L.PX_PER_MM
    v = 770 - (world[:, 2] - L.RR) * L.PX_PER_MM + np.clip(150 - np.abs(world[:, 1]), 0, None) * np.clip((world[:, 2] - 960) / 60, 0, 1) * 0.35
    return np.column_stack((u / 1920, v / 2160))  # the atlas: right side above, left side below


def on_screen(done):
    """The catalogue pieces that are drawn, then the pieces that exist only on screen."""
    pieces = [(d["row"]["name"], d["row"]["sku"], d) for d in done if not d["item"]["hide"]]
    for name, group, body, mesh, finish in L.extras():
        item = L.item(None, (0, 0, 0), "pp_plastic", body=body, group=group, visual=mesh, finish=finish)
        pieces.append((name, "(display)", dict(item=item, grams=0.0, R=np.eye(3), at=np.zeros(3))))
    return pieces


def write_viewer(done):
    """bike.json (what is where) and bike.bin (float32 positions, normals and picture coordinates, int32 corners)."""
    out_meshes, instances, index = [], [], {}
    blob = bytearray()

    def pack(array, kind):
        offset = len(blob)
        blob.extend(np.ascontiguousarray(array, dtype=kind).tobytes())
        return [offset, int(array.size)]

    for name, sku, d in on_screen(done):
        item = d["item"]
        colour = item["colour"] or COLOURS[item["material"]]
        finish = finish_of(item, colour)
        look = finishes.FINISHES[finish]
        shown = item["visual"] if item["visual"] is not None else getattr(item["shape"], "visual", item["shape"])
        uv = look["camo"]
        key = (id(shown), id(item["shape"]) if item["visual"] is None else (id(shown), tuple(d["at"])), tuple(d["at"]) if uv else None)
        if key not in index:
            mesh = display_mesh(d)
            v, n, t = sf.smooth_normals(mesh.v, mesh.t)
            if uv:
                # each side of a panel samples its own half of the atlas, so corners shared across the middle are doubled
                left = (v @ d["R"].T + d["at"])[t].mean(axis=1)[:, 1] > 0
                v, n, t = np.vstack((v, v)), np.vstack((n, n)), t + len(v) * left[:, None]
            entry = {"v": pack((v @ C.T) / 1000, "<f4"), "n": pack(n @ C.T, "<f4"), "i": pack(t[:, [0, 2, 1]], "<i4")}
            if uv:
                at = camo_uv(v @ d["R"].T + d["at"])
                at[len(v) // 2:, 1] += 0.5
                entry["uv"] = pack(at, "<f4")
            index[key] = len(out_meshes)
            out_meshes.append(entry)
        motion = item["motion"]
        if motion:
            motion = dict(motion)
            if "centre" in motion:
                motion["centre"] = to_godot(motion["centre"])
            if "axis" in motion:
                motion["axis"] = [-motion["axis"][1], motion["axis"][2], -motion["axis"][0]]
        R = C @ d["R"] @ C.T
        instances.append({
            "name": name, "sku": sku, "mesh": index[key], "body": item["body"], "group": item["group"],
            "at": to_godot(d["at"]), "basis": np.round(R, 5).T.ravel().tolist(), "mass": round(d["grams"], 1),
            "material": item["material"], "confidence": item["conf"], "cut": item["cut"], "finish": finish,
            "colour": look["colour"] or colour, "motion": motion, "loose": item.get("loose", False),
        })
    arm, rocker, top, joint, shock = L.rocker_points()
    meta = {
        "finishes": finishes.FINISHES,
        "pivot": to_godot(L.PIVOT), "arm": to_godot(arm), "rocker": to_godot(rocker), "shock_top": to_godot(top),
        "joint": to_godot(joint), "shock_low": to_godot(shock), "crank": to_godot(L.CRANK),
        "axis": [0.0, L.AXIS[2], -L.AXIS[0]], "forward": [0.0, L.FWD[2], -L.FWD[0]], "stroke": L.STROKE / 1000, "rod": L.ROD / 1000,
        "linkage": {k: L.model["linkage"][k]["value"] / (1 if k == "rocker_angle" else 1000) for k in ("rocker_link_arm", "rocker_shock_arm", "link_length", "rocker_angle")},
        "cams": {**{k: v["value"] for k, v in L.load("engine_model")["breathing"].items() if k.endswith(("_centre", "_duration"))},
                 "intake_lift": L.engine["cams"]["intake_lift"]["value"] / 1000, "exhaust_lift": L.engine["cams"]["exhaust_lift"]["value"] / 1000},
    }
    path = ROOT / "godot" / "assets" / "bike.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"meta": meta, "meshes": out_meshes, "instances": instances}, separators=(",", ":")))
    path.with_suffix(".bin").write_bytes(bytes(blob))
    if camo.SOURCE.exists():
        camo.build(path.parent / "camo.png")
    return path


def write_csv(rows, done):
    by_row = collections.defaultdict(list)
    for d in done:
        by_row[d["row"]["sku"]].append(d)
    for row in rows:
        items = by_row.get(row["sku"])
        if items:
            row["pieces"] = len(items)
            row["mass_g"] = round(sum(d["grams"] for d in items), 1)
            row["confidence"] = items[0]["item"]["conf"]
            row["model_material"] = items[0]["item"]["material"]
            row["geometry_source"] = "cad/model.py"
    fields = list(rows[0])
    for extra in ("role", "pieces", "confidence", "model_material"):
        if extra not in fields:
            fields.append(extra)
    with open(ROOT / "cad" / "parts.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def write_step(done):
    out = ROOT / "cad" / "out"
    out.mkdir(exist_ok=True)
    groups = collections.defaultdict(list)
    for d in done:
        R, at = d["R"], d["at"]
        plane = Plane(origin=Vector(*at), x_dir=Vector(*R[:, 0]), z_dir=Vector(*R[:, 2]))
        groups[d["item"]["group"]].append(d["item"]["shape"].moved(plane.location))
    for name, shapes in groups.items():
        export_step(Compound(shapes), str(out / f"{name.replace(' ', '_')}.step"))


def main():
    rows, instances, meshes = build()
    done, fixed, free, scale = evaluate(instances, meshes)
    body_totals = totals(done)
    # Self-checks
    assert all(d["grams"] > 0 for d in done), [d["row"]["name"] for d in done if d["grams"] <= 0][:10]
    assert abs(sum(d["grams"] for d in done) - DRY_MASS) < 1, "dry mass not reconciled"
    missing = [r["name"] for r in rows if r.get("role") == "fitted" and not any(d["row"] is r for d in done)]
    write_csv(rows, done)
    write_mass_model(body_totals)
    path = write_viewer(done)
    if "--step" in sys.argv:
        write_step(done)

    roles = collections.Counter(r["role"] for r in rows)
    conf = collections.Counter(d["item"]["conf"] for d in done)
    print("catalogue rows by role:", dict(roles))
    print(f"{len(done)} pieces, {len(meshes)} distinct meshes; confidence {dict(conf)}")
    print(f"pieces with a stand-in position: {sum(bool(d['item'].get('loose')) for d in done)}")
    print(f"mass: {fixed / 1000:.1f} kg fixed, {free / 1000:.1f} kg estimated, scaled by {scale:.2f} to reach {DRY_MASS / 1000:.0f} kg dry")
    print("fitted rows without a piece (folded into another part):", len(missing), missing[:12])
    total = sum(m for m, _, _ in body_totals.values())
    com = sum(m * c for m, c, _ in body_totals.values()) / total
    print(f"kerb {total:.1f} kg, centre of mass x {com[0]:.3f} m ({com[0] / (L.WB / 1000):.1%} on the front), height {com[2]:.3f} m")
    for body, name in BODY_NAMES.items():
        print(f"  {name:12s} {body_totals[body][0]:6.1f} kg")
    print(f"viewer data {(path.stat().st_size + path.with_suffix('.bin').stat().st_size) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
