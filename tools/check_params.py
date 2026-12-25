#!/usr/bin/env python3
"""Check that the parameter files parse, are tagged, and agree with each other."""
import math
import sys
import tomllib
from pathlib import Path

PARAMS = Path(__file__).resolve().parent.parent / "params"
TAGS = {"official", "press", "catalogue", "retailer", "video", "photo", "handbook", "derived", "estimated", "calibrated"}

p = {f.stem: tomllib.loads(f.read_text()) for f in PARAMS.glob("*.toml")}
failures = []


def v(file, section, key):
    return p[file][section][key]["value"]


def check(name, got, want, tol):
    ok = abs(got - want) <= tol * abs(want)
    print(f"{'ok  ' if ok else 'FAIL'} {name}: {got:.4g} (expected {want:.4g}, within {tol:.1%})")
    if not ok:
        failures.append(name)


for file, sections in p.items():
    for section, entries in sections.items():
        for key, entry in entries.items():
            if entry.get("source") not in TAGS or "unit" not in entry:
                failures.append(f"{file}.{section}.{key}: missing unit or unknown source")

bore, stroke = v("engine", "geometry", "bore") / 1000, v("engine", "geometry", "stroke") / 1000
check("displacement cc", math.pi / 4 * bore**2 * stroke * 1e6, 451.65, 0.001)

t = lambda k: v("drivetrain", "teeth", k)
r = lambda k: v("drivetrain", "ratios", k)
check("primary teeth", t("primary_driven") / t("primary_drive"), r("primary"), 0.0005)
for n in range(1, 7):
    check(f"gear {n} teeth", t(f"gear_{n}_driven") / t(f"gear_{n}_drive"), r(f"gear_{n}"), 0.0006)
check("final teeth", t("rear_sprocket") / t("front_sprocket"), r("final"), 0.0005)

for end, width, aspect in (("front", 90, 0.90), ("rear", 140, 0.80)):
    radius = (v("tyres", end, "rim_diameter") / 2 + width * aspect) / 1000
    check(f"{end} tyre radius m", v("tyres", end, "nominal_radius"), radius, 0.001)

perf = lambda k: v("engine", "performance", k)
torque_at_power = perf("max_power") * 1000 / (perf("max_power_rpm") * math.pi / 30)
check("torque at power peak Nm", torque_at_power, 35.14, 0.001)

wheel_kw = perf("dyno_wheel_power") * 0.7457
efficiency = wheel_kw / perf("max_power")
print(f"info driveline efficiency implied by dyno vs claim: {efficiency:.1%}")

overall = r("primary") * r("gear_6") * r("final")
kmh = perf("max_power_rpm") / overall * 2 * math.pi / 60 * v("tyres", "rear", "nominal_radius") * 3.6
check("speed in 6th at 8000 rpm, km/h", kmh, 162.5, 0.01)

trail_radius = v("tyres", "front", "nominal_radius") * 1000
rake = math.radians(v("chassis", "geometry", "rake"))
offset = trail_radius * math.sin(rake) - v("chassis", "geometry", "trail") * math.cos(rake)
print(f"info fork offset implied by rake, trail and tyre radius: {offset:.0f} mm")

if failures:
    sys.exit(f"{len(failures)} check(s) failed: {failures}")
print("all checks passed")
