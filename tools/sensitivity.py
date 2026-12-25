#!/usr/bin/env python3
"""How much the answers depend on the estimated values.

Each value is moved down and up on its own and the whole bike measured again.

    cargo build --release --manifest-path sim/Cargo.toml --example validate
    cargo run --release --manifest-path sim/Cargo.toml --example loads
    .venv/bin/python tools/sensitivity.py        # writes research/sensitivity.csv
"""

import csv
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "fea"), str(ROOT / "cad")]
from modes import summary  # noqa: E402

BINARY = ROOT / "sim" / "target" / "release" / "examples" / "validate"

# (label, keys, low, high). "*k" scales the value, "+d" shifts it.
ASSUMED = [
    ("machine centre of mass forward +-30 mm", ["mass_model.frame.com_x"], "+-30", "+30"),
    ("machine centre of mass height +-50 mm", ["mass_model.frame.com_z"], "+-50", "+50"),
    ("rider mass +-20%", ["model.mass.rider_lower", "model.mass.rider_upper"], "*0.8", "*1.2"),
    ("drag area +-20%", ["chassis.aero.drag_area"], "*0.8", "*1.2"),
    ("rake +-1.5 deg", ["chassis.geometry.rake"], "+-1.5", "+1.5"),
    ("trail +-10 mm", ["chassis.geometry.trail"], "+-10", "+10"),
    ("front spring rate +-20%", ["model.springs.front_rate"], "*0.8", "*1.2"),
    ("front preload +-20%", ["model.springs.front_preload"], "*0.8", "*1.2"),
    ("rear spring rate +-20%", ["model.springs.rear_shock_rate"], "*0.8", "*1.2"),
    ("rear preload +-20%", ["model.springs.rear_shock_preload"], "*0.8", "*1.2"),
    ("damping, all four +-30%", ["model.springs.front_compression", "model.springs.front_rebound", "model.springs.rear_compression", "model.springs.rear_rebound"], "*0.7", "*1.3"),
    ("tyre grip +-15%", ["tyres.front.peak_mu", "tyres.rear.peak_mu"], "*0.85", "*1.15"),
    ("tyre cornering stiffness +-25%", ["tyres.front.cornering_stiffness", "tyres.rear.cornering_stiffness"], "*0.75", "*1.25"),
    ("tyre camber stiffness +-15%", ["tyres.front.camber_stiffness", "tyres.rear.camber_stiffness"], "*0.85", "*1.15"),
    ("tyre relaxation length +-30%", ["tyres.front.relaxation_length", "tyres.rear.relaxation_length"], "*0.7", "*1.3"),
    ("pneumatic trail +-30%", ["model.tyre.pneumatic_trail"], "*0.7", "*1.3"),
    ("rolling resistance +-30%", ["model.tyre.rolling_resistance"], "*0.7", "*1.3"),
    ("steering damping x0.5 / x2", ["model.controls.steering_damping"], "*0.5", "*2"),
    ("frame and swingarm stiffness +-40%", ["stiffness.structure.frame_twist", "stiffness.structure.swingarm_twist"], "*0.6", "*1.4"),
    ("front brake torque +-20%", ["model.controls.front_brake_torque"], "*0.8", "*1.2"),
    ("crank inertia +-30%", ["model.inertia.crank"], "*0.7", "*1.3"),
    ("connecting rod length 130 / 150 mm", ["engine.geometry.rod_length"], "+-10", "+10"),
    ("valve sizes +-5%", ["engine.geometry.intake_valve_diameter", "engine.geometry.exhaust_valve_diameter"], "*0.95", "*1.05"),
    ("cam lift +-10%", ["engine.cams.intake_lift", "engine.cams.exhaust_lift"], "*0.9", "*1.1"),
    ("intake cam duration +-10 deg", ["engine_model.breathing.intake_duration"], "+-10", "+10"),
    ("engine friction +-25%", ["engine_model.friction.constant", "engine_model.friction.speed"], "*0.75", "*1.25"),
    ("cylinder heat loss +-25%", ["engine_model.combustion.heat_loss_scale"], "*0.75", "*1.25"),
    ("reciprocating mass +-20%", ["engine_model.mechanism.reciprocating_mass"], "*0.8", "*1.2"),
]

# column, label, format
METRICS = [
    ("front_load_fraction", "front share", "{:.3f}"), ("sag_front_mm", "sag front mm", "{:.0f}"), ("sag_rear_mm", "sag rear mm", "{:.0f}"),
    ("torque_5500_nm", "torque Nm", "{:.1f}"), ("power_8000_kw", "power kW", "{:.1f}"), ("top_speed_kmh", "top km/h", "{:.0f}"),
    ("zero_to_100_s", "0-100 s", "{:.1f}"), ("braking_100_0_m", "brake m", "{:.1f}"), ("cycle_l_per_100km", "L/100km", "{:.2f}"),
    ("weave_damping", "weave damp", "{:.2f}"), ("wobble_damping", "wobble damp", "{:.2f}"),
]


def measure(overrides):
    with tempfile.TemporaryDirectory() as d:
        run = subprocess.run([str(BINARY), *overrides, "--response", d], capture_output=True, text=True)
        if run.returncode:
            return {"failed": run.stderr.strip().splitlines()[-1]}
        out = {k: float(v) for k, v in (line.split() for line in run.stdout.splitlines())}
        at_35 = summary(d).get(35, {})
        out["weave_damping"] = at_35.get("weave", (0, float("nan")))[1]
        out["wobble_damping"] = at_35.get("wobble", (0, float("nan")))[1]
        out["modes"] = summary(d)
    return out


def main():
    jobs = [[]] + [[f"{k}{change}" for k in keys] for _, keys, low, high in ASSUMED for change in (low, high)]
    with ThreadPoolExecutor(max(os.cpu_count() - 2, 1)) as pool:
        results = list(pool.map(measure, jobs))
    base = results[0]
    with open(ROOT / "research" / "sensitivity.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["change", "direction", *[m[1] for m in METRICS]])
        writer.writerow(["as built", "", *[fmt.format(base[k]) for k, _, fmt in METRICS]])
        for i, (label, *_) in enumerate(ASSUMED):
            for direction, r in zip(("down", "up"), results[1 + 2 * i:3 + 2 * i]):
                if "failed" in r:
                    writer.writerow([label, direction, r["failed"]])
                else:
                    writer.writerow([label, direction, *[fmt.format(r[k]) for k, _, fmt in METRICS]])

    print("largest movers per figure (change from as built at either end):")
    for key, name, fmt in METRICS:
        moves = []
        for i, (label, *_) in enumerate(ASSUMED):
            ends = [r[key] - base[key] for r in results[1 + 2 * i:3 + 2 * i] if "failed" not in r and r[key] == r[key]]
            if ends:
                moves.append((max(ends, key=abs), label))
        moves.sort(key=lambda m: -abs(m[0]))
        print(f"  {name:13} {fmt.format(base[key]):>6}: " + "; ".join(f"{label} ({d:+.3g})" for d, label in moves[:3]))

    structural()


def structural():
    """The same question for the tube structures: wall thickness was guessed."""
    import structures as s
    from beams import tube
    from beams import box

    cases = {name: s.interface_forces(s.read_case(name)) for name in ("rough_track", "jump")}
    print("\nworst stress (MPa) with every tube wall scaled:")
    for scale in (0.8, 1.0, 1.25):
        s.tube = lambda od, bore: tube(od, od - (od - bore) * scale)
        s.box = lambda w, h, wall: box(w, h, wall * scale)
        row = []
        for name, build, load, support in (("frame", s.frame, s.frame_loads, s.frame_support),
                                           ("swingarm", s.swingarm, s.swingarm_loads, s.swingarm_support),
                                           ("fork", s.fork, s.fork_loads, s.fork_support)):
            model, points = build()
            r = s.analyse(name, model, points, load, support, cases)[0]
            row.append(f"{name} rough {r['rough_track']['peak_mpa']:.0f}, jump {r['jump']['peak_mpa']:.0f}")
        print(f"  x{scale}: " + "; ".join(row))


if __name__ == "__main__":
    main()
