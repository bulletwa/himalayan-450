#!/usr/bin/env python3
"""Turn the private catalogue extract into cad/parts.csv, one row per part number.

Base configuration: Euro 5+ standard bike, Hanle Black / Slate Poppy Blue, tubed wheels,
new cluster bracket. Other variants are kept but marked in_base=no.
"""
import collections
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "research/references/catalogue_repo/repo/all_parts_himalayan_450.csv"
OUT = ROOT / "cad/parts.csv"

# Diagrams that are alternatives to the base configuration, or not part of the bike.
VARIANT_DIAGRAMS = ("KAZA BROWN", "KAMET WHITE", "Kaza Brown", "Kamet White", "TUBELESS", "OLD Cluster")
NOT_FITTED = ("Special Tools", "Tool Kit", "Owners Manual")

# Standard metric bearing sizes, (bore, outside diameter, width) in mm (ISO 15 and HK needle cups).
BEARINGS = {
    "6000": (10, 26, 8), "6001": (12, 28, 8), "6002": (15, 32, 9), "6003": (17, 35, 10), "6004": (20, 42, 12),
    "6005": (25, 47, 12), "6200": (10, 30, 9), "6201": (12, 32, 10), "6202": (15, 35, 11), "6203": (17, 40, 12),
    "6204": (20, 47, 14), "6205": (25, 52, 15), "6301": (12, 37, 12), "6302": (15, 42, 13), "6303": (17, 47, 14),
    "6304": (20, 52, 15), "6305": (25, 62, 17), "16005": (25, 47, 8),
    "HK1412": (14, 20, 12), "HK2512": (25, 32, 12),
}
COARSE_PITCH = {4: 0.7, 5: 0.8, 6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75, 14: 2.0}

CATEGORIES = [  # first match wins
    ("bearing", r"BEARING"), ("seal", r"\bSEAL|O[ -]?RING|GASKET"),
    ("fastener", r"\bBOLT|SCREW|\bNUT\b|NUT-|WASHER|CIRCLIP|\bCLIP\b|DOWEL|STUD|RIVET|COTTER|KEY, WOODRUFF"),
    ("spring", r"SPRING"), ("gear", r"\bGEAR\b|SPROCKET"), ("electrical", r"SENSOR|LAMP|LED|HARNESS|SWITCH|BTRY|BATTERY|COIL|ECU|HORN|RELAY|FUSE|STATOR"),
    ("hose", r"HOSE|PIPE|CABLE"), ("rubber", r"RUBBER|GROMMET|DAMPER|CUSHION"), ("tyre", r"TYRE|\bTUBE\b"),
]


def category(name, is_assembly):
    if is_assembly:
        return "assembly"
    upper = name.upper()
    return next((cat for cat, pattern in CATEGORIES if re.search(pattern, upper)), "component")


def material(name, diagram, cat):
    upper = name.upper()
    if cat in ("fastener", "bearing", "spring", "gear"):
        return "steel_alloy_case" if cat in ("bearing", "gear") else "steel_tube"
    if cat in ("seal", "rubber", "hose", "tyre"):
        return "rubber"
    if cat == "electrical":
        return "mixed"
    if re.search(r"MUDGUARD|PANEL|COWL|GUARD|BOX|COVER.*PLASTIC|WINDSCREEN|SHIELD", upper):
        return "pp_plastic"
    if re.search(r"SILENCER|EXHAUST|CATALY", upper):
        return "stainless"
    if re.search(r"PISTON\b|LINK|HOLDER", upper):
        return "aluminium_forged"
    if re.search(r"CRANKCASE|CYLINDER|COVER|HUB|BARREL|CLUTCH HOUSING", upper):
        return "aluminium_cast"
    if re.search(r"SHAFT|CRANK|CAM\b|CAMSHAFT|VALVE|FRAME|SWING|SPINDLE|AXLE|DISC", upper):
        return "steel_alloy_case" if re.search(r"SHAFT|CRANK|CAM|VALVE", upper) else "steel_tube"
    return "unknown"


def thread(name):
    """Return (diameter, pitch, length) in mm read from a part name, blanks when absent."""
    m = re.search(r"\bM\s?(\d{1,2})(?:\s*[X×]\s*(\d+(?:\.\d+)?))?(?:\s*[X×]\s*(\d+(?:\.\d+)?))?", name.upper())
    if not m or int(m[1]) not in COARSE_PITCH:
        return "", "", ""
    d = int(m[1])
    a, b = (float(x) if x else None for x in (m[2], m[3]))
    if a is not None and b is not None:
        return d, a, b
    if a is not None:
        # A lone second number below 3 is a pitch, otherwise a length.
        return (d, a, "") if a <= 2 else (d, COARSE_PITCH[d], a)
    return d, COARSE_PITCH[d], ""


def bearing_size(name):
    upper = name.upper()
    for code, size in BEARINGS.items():
        if re.search(rf"(?<!\d){code}(?!\d)", upper):
            return (code, *size)
    return "", "", "", ""


def main():
    rows = list(csv.DictReader(SOURCE.open(encoding="utf-8-sig")))
    parts = collections.OrderedDict()
    for row in rows:
        sku = row["Part_Number_SKU"]
        diagram = row["Diagram_Name"]
        superseded = "superseded" in row["Notes"].lower()
        in_base = not superseded and not any(v in diagram for v in VARIANT_DIAGRAMS + NOT_FITTED)
        is_assembly = bool(re.fullmatch(r"A\d+", row["Position"]))
        qty = int(row["Quantity"] or 1)
        part = parts.setdefault(sku, {"name": " ".join(row["Part_Name"].split()), "qty": 0, "diagrams": [], "assembly": is_assembly})
        if diagram not in part["diagrams"]:
            part["diagrams"].append(diagram)
        if in_base:
            part["qty"] += qty

    fields = ["sku", "name", "qty", "in_base", "category", "material", "thread_d_mm", "pitch_mm", "length_mm",
              "bearing", "bore_mm", "od_mm", "width_mm", "diagrams", "geometry_source", "mass_g"]
    with OUT.open("w", newline="") as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        for sku, part in parts.items():
            cat = category(part["name"], part["assembly"])
            d, pitch, length = thread(part["name"]) if cat == "fastener" else ("", "", "")
            code, bore, od, width = bearing_size(part["name"]) if cat == "bearing" else ("", "", "", "")
            sized = bool(code) or (d != "" and length != "")
            writer.writerow({
                "sku": sku, "name": part["name"], "qty": part["qty"], "in_base": "yes" if part["qty"] else "no",
                "category": cat, "material": material(part["name"], part["diagrams"][0], cat),
                "thread_d_mm": d, "pitch_mm": pitch, "length_mm": length,
                "bearing": code, "bore_mm": bore, "od_mm": od, "width_mm": width,
                "diagrams": "; ".join(part["diagrams"]), "geometry_source": "catalogue size" if sized else "to model", "mass_g": "",
            })

    out = list(csv.DictReader(OUT.open()))
    base = [p for p in out if p["in_base"] == "yes"]
    print(f"{len(rows)} catalogue rows -> {len(out)} part numbers, {len(base)} in base configuration")
    print(f"pieces in base configuration (excluding assemblies): {sum(int(p['qty']) for p in base if p['category'] != 'assembly')}")
    print("by category:", dict(collections.Counter(p["category"] for p in base).most_common()))
    print("material unknown:", sum(p["material"] == "unknown" for p in base))
    print("dimensioned from catalogue text:", sum(p["geometry_source"] == "catalogue size" for p in base))
    print("bearings without a size:", [p["name"] for p in base if p["category"] == "bearing" and not p["bearing"]])

    assert thread("FLANGE HEX BOLT M12X1.25X45") == (12, 1.25, 45.0)
    assert thread("HEX SOCKET HEAD CAP SCREW (M6 X 35mm)") == (6, 1.0, 35.0)
    assert bearing_size("BEARING (#6305),DRIVE SHAFT LH")[1:] == (25, 62, 17)
    assert len(out) == len({r["Part_Number_SKU"] for r in rows})


if __name__ == "__main__":
    main()
