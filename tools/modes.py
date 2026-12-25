#!/usr/bin/env python3
"""Frequencies and damping of the hands-off steering response (weave and wobble).

    cargo run --release --example validate -- --response DIR
    .venv/bin/python tools/modes.py DIR

Fits damped sinusoids to steer angle and yaw rate together (matrix pencil method).
"""

import sys
from pathlib import Path

import numpy as np
from scipy.signal import decimate


def modes(path, start=0.15, seconds=2.5, order=10):
    """(frequency Hz, damping ratio, relative size) of the oscillations, largest first."""
    data = np.genfromtxt(path, delimiter=",", names=True)
    dt = (data["t"][1] - data["t"][0]) * 4
    keep = slice(int(start / dt), int((start + seconds) / dt))
    blocks, signals = [], []
    for name in ("steer", "yaw_rate"):
        x = decimate(data[name], 4)[keep]
        x = (x - x.mean()) / (np.abs(x - x.mean()).max() or 1.0)
        signals.append(x)
        half = len(x) // 3
        blocks.append(np.array([x[i:i + half + 1] for i in range(len(x) - half)]))
    Y = np.vstack(blocks)
    _, _, vh = np.linalg.svd(Y, full_matrices=False)
    v = vh[:order].T
    z = np.linalg.eigvals(np.linalg.pinv(v[:-1]) @ v[1:])
    s = np.log(z.astype(complex)) / dt
    basis = np.exp(np.outer(np.arange(len(signals[0])) * dt, s))
    size = sum(np.abs(np.linalg.lstsq(basis, x.astype(complex), rcond=None)[0]) * np.linalg.norm(basis, axis=0) for x in signals)
    found = [(float(w.imag / (2 * np.pi)), float(-w.real / abs(w)), float(a)) for w, a in zip(s, size) if 0.7 < w.imag / (2 * np.pi) < 15]
    top = max((a for *_, a in found), default=1.0)
    return sorted(((f, d, a / top) for f, d, a in found if a > 0.08 * top), key=lambda m: -m[2])


def summary(folder):
    """{speed: {"weave": (Hz, damping), "wobble": (Hz, damping)}}: the least damped mode in each band."""
    out = {}
    for path in sorted(Path(folder).glob("speed_*.csv")):
        found = modes(path)
        bands = {}
        for name, low, high in (("weave", 0.7, 4.5), ("wobble", 4.5, 15.0)):
            band = [m for m in found if low <= m[0] < high]
            if band:
                f, d, _ = min(band, key=lambda m: m[1])
                bands[name] = (f, d)
        out[int(path.stem.split("_")[1])] = bands
    return out


if __name__ == "__main__":
    for speed, bands in summary(sys.argv[1]).items():
        text = "   ".join(f"{k} {f:4.1f} Hz, damping {d:5.2f}" for k, (f, d) in bands.items())
        print(f"{speed:3d} m/s ({speed * 3.6:3.0f} km/h)   {text or 'no oscillation found'}")
