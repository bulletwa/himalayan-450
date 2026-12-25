#!/usr/bin/env python3
"""Fit a pinhole camera to the official side picture, then measure landmarks on the bike.

World frame (mm): x forward from the rear axle, y to the bike's left (the camera is on the right, at -y),
z up from the ground. Tyres are tori, so their outlines are modelled properly.
Image points were read by eye from research/references/views/spec-0.png (1920x1080).
"""
import tomllib
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parent.parent
chassis = tomllib.loads((ROOT / "params/chassis.toml").read_text())["geometry"]
tyres = tomllib.loads((ROOT / "params/tyres.toml").read_text())
WHEELBASE = chassis["wheelbase"]["value"]
RF, RR = (tyres[e]["nominal_radius"]["value"] * 1000 for e in ("front", "rear"))
CENTRE = np.array([960.0, 540.0])

FIT = {  # measurements used to solve for the camera
    "rear_axle": (548.1, 769.6), "front_axle": (1407.2, 759.2),
    "rear_left": (375.0, None), "rear_top": (None, 580.6), "rear_bottom": (None, 947.5),
    "front_right": (1599.8, None), "front_bottom": (None, 949.8),
}

u = np.linspace(0, 2 * np.pi, 180)
v = np.linspace(0, 2 * np.pi, 48)
U, V = np.meshgrid(u, v)


def torus(cx, radius, section):
    ring = radius - section + section * np.cos(V)
    return np.stack([cx + ring * np.cos(U), section * np.sin(V), radius + ring * np.sin(U)], -1).reshape(-1, 3)


REAR_TYRE, FRONT_TYRE = torus(0, RR, 70), torus(WHEELBASE, RF, 45)


def project(cam, points):
    rot, trans, focal = Rotation.from_rotvec(cam[:3]), cam[3:6], cam[6]
    p = rot.apply(points) + trans
    return focal * p[:, :2] / p[:, 2:] + CENTRE


def predict(cam):
    rear, front = project(cam, REAR_TYRE), project(cam, FRONT_TYRE)
    axles = project(cam, np.array([[0, 0, RR], [WHEELBASE, 0, RF]]))
    return {
        "rear_axle": axles[0], "front_axle": axles[1],
        "rear_left": (rear[:, 0].min(), 0), "rear_top": (0, rear[:, 1].min()), "rear_bottom": (0, rear[:, 1].max()),
        "front_right": (front[:, 0].max(), 0), "front_bottom": (0, front[:, 1].max()),
    }


def residuals(cam):
    got = predict(cam)
    return [got[k][i] - want[i] for k, want in FIT.items() for i in (0, 1) if want[i] is not None]


def fit():
    # Start side-on: camera x = world x, camera y = world down, camera looking towards -y.
    start = Rotation.from_matrix([[1, 0, 0], [0, 0, -1], [0, 1, 0]]).as_rotvec()
    x0 = np.r_[start, -750.0, 600.0, 6000.0, 3300.0]
    return least_squares(residuals, x0, loss="soft_l1", x_scale=[0.1, 0.1, 0.1, 100, 100, 1000, 500])


def on_plane(cam, pixel, y=0.0):
    """World point where the ray through `pixel` crosses the plane at lateral offset y."""
    rot, trans, focal = Rotation.from_rotvec(cam[:3]), cam[3:6], cam[6]
    origin = rot.inv().apply(-trans)
    ray = rot.inv().apply(np.r_[(np.array(pixel) - CENTRE) / focal, 1.0])
    return origin + ray * (y - origin[1]) / ray[1]


def main():
    sol = fit()
    cam = sol.x
    rms = float(np.sqrt(np.mean(np.square(residuals(cam)))))
    eye = Rotation.from_rotvec(cam[:3]).inv().apply(-cam[3:6])
    yaw = np.degrees(np.arctan2(eye[0] - WHEELBASE / 2, -eye[1]))
    print(f"fit rms {rms:.1f} px, camera {np.linalg.norm(eye) / 1000:.1f} m away, {yaw:.0f} deg towards the front")

    # Lateral offsets (y, mm) are assumptions about how far each feature sits from the centre plane.
    at = lambda px, y=0.0: on_plane(cam, px, y)
    pivot = at((871.5, 688.5), -150)
    upper, axle = at((1265, 510), -110), at((1407.2, 759.2), -110)
    rake = np.degrees(np.arctan2(axle[0] - upper[0], upper[2] - axle[2]))
    values = {
        "swingarm, pivot to rear axle": np.hypot(pivot[0], pivot[2] - RR),
        "swingarm pivot height": pivot[2],
        "swingarm pivot ahead of rear axle": pivot[0],
        "clutch cover diameter": np.linalg.norm(at((1045, 705), -180) - at((892, 705), -180)),
    }
    print("\nmeasured (mm)")
    for name, value in values.items():
        print(f"  {name}: {value:.0f}")
    print(f"  fork angle from vertical: {rake:.1f} deg (published rake 26.5)")

    print("\nchecks against official figures not used in the fit")
    checks = {
        "overall length": (at((1599.8, 759))[0] - at((340, 600))[0], chassis["length"]["value"]),
        "seat height (low setting)": (at((815, 505))[2], chassis["seat_height_low"]["value"]),
        "ground clearance": (at((990, 817))[2], chassis["ground_clearance"]["value"]),
    }
    for name, (got, want) in checks.items():
        print(f"  {name}: {got:.0f} vs {want:.0f} ({(got - want) / want:+.1%})")
    assert rms < 6, "camera fit is poor"


if __name__ == "__main__":
    main()
