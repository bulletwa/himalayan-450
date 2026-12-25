"""Puts the results of structures.py and solids.py where the viewer can show them."""

import json
from pathlib import Path

from structures import OUT, strength

ASSETS = Path(__file__).resolve().parent.parent / "godot" / "assets"


def godot(p):
    """Bike metres (x forward, y left, z up) to Godot axes."""
    return [round(-p[1], 4), round(p[2], 4), round(-p[0], 4)]


def main():
    beams = json.load(open(OUT / "structures.json"))
    solids = json.load(open(OUT / "solids.json"))
    views = []
    for name in ("frame", "swingarm", "fork"):
        r = beams[name]
        jump = r["cases"]["jump"]
        rough = r["cases"]["rough_track"]
        lines = [f"first natural frequency {r['modes_hz'][0]:.0f} Hz",
                 f"worst on the rough track {rough['peak_mpa']:.0f} MPa, yield factor {rough['yield_factor']:.1f}",
                 f"worst landing the jump {jump['peak_mpa']:.0f} MPa, yield factor {jump['yield_factor']:.1f}"]
        views.append(dict(name=name, lines=lines, segments=[
            dict(a=godot(s["a"]), b=godot(s["b"]), d=s["d"], f=round(max(s["s"]) / s["y"], 3)) for s in r["segments"]]))
    for key, title in (("rod", "connecting rod"), ("crank", "crank"), ("rocker", "rocker plate")):
        r = solids[key]
        yield_mpa = strength(r["material"])[0] / 1e6
        lines = [f"{case}: {c['p995_mpa']:.0f} MPa, yield factor {c['yield_factor']:.1f}" for case, c in r["cases"].items()]
        if key == "rod":
            lines.append(f"buckles at {r['buckling_factor']:.1f} times the gas load, fatigue factor {r['fatigue_factor']:.1f}")
        p = r["picture"]
        xyz = [p["v"][i:i + 3] for i in range(0, len(p["v"]), 3)]
        mid = [(min(c) + max(c)) / 2 for c in zip(*xyz)]
        scale = 0.9 / max(max(c) - min(c) for c in zip(*xyz))  # shown about 0.9 m across
        v = [c for q in xyz for c in godot([(q[k] - mid[k]) * scale for k in range(3)])]
        tris = [p["i"][i + k] for i in range(0, len(p["i"]), 3) for k in (0, 2, 1)]  # Godot winds clockwise
        views.append(dict(name=title, lines=lines, v=v, i=tris, f=[round(s / yield_mpa, 3) for s in p["s"]]))
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "stress.json").write_text(json.dumps(views))
    print(f"wrote {ASSETS / 'stress.json'}")


if __name__ == "__main__":
    main()
