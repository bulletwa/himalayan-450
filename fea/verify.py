"""Checks of the beam solver against theory and CalculiX. Run: .venv/bin/python fea/verify.py"""

import subprocess
import tempfile
from pathlib import Path

import numpy as np

from beams import Model, tube

L, OD, BORE, E, RHO, P = 0.5, 0.04, 0.036, 205e9, 7850.0, 1000.0


def calculix_cantilever():
    """Tip deflection (m) and first frequency (Hz) of the same tube, by CalculiX."""
    n = 10
    deck = "*NODE, NSET=ALL\n" + "".join(f"{i + 1},{1000 * L * i / (2 * n)},0,0\n" for i in range(2 * n + 1))
    deck += "*ELEMENT, TYPE=B32R, ELSET=B\n" + "".join(f"{e + 1},{2 * e + 1},{2 * e + 2},{2 * e + 3}\n" for e in range(n))
    deck += f"*MATERIAL, NAME=S\n*ELASTIC\n{E / 1e6:.6g},0.29\n*DENSITY\n{RHO * 1e-12:.6g}\n"
    deck += f"*BEAM SECTION, ELSET=B, MATERIAL=S, SECTION=PIPE\n{OD * 500:.6g},{(OD - BORE) * 500:.6g}\n0,1,0\n"
    deck += f"*BOUNDARY\n1,1,6\n*STEP\n*STATIC\n*CLOAD\n{2 * n + 1},3,{-P}\n*NODE PRINT, NSET=ALL\nU\n*END STEP\n*STEP\n*FREQUENCY\n2\n*END STEP\n"
    with tempfile.TemporaryDirectory() as d:
        Path(d, "c.inp").write_text(deck)
        subprocess.run(["ccx_2.23", "-i", "c"], cwd=d, check=True, capture_output=True)
        dat = Path(d, "c.dat").read_text()
    tip = next(float(l.split()[3]) for l in dat.splitlines() if l.split()[:1] == [str(2 * n + 1)])
    table = dat[dat.index("E I G E N V A L U E   O U T P U T"):].splitlines()
    freq = float(next(l.split()[3] for l in table if l.split()[:1] == ["1"]))
    return abs(tip) / 1000, freq


def main():
    s = tube(OD, BORE)
    m = Model()
    m.member([(0, 0, 0), (L, 0, 0)], s, "beam", size=L / 20)
    m.assemble()
    tip = m.nearest((L, 0, 0))
    load = np.zeros((6 * len(m.nodes), 1))
    load[6 * tip + 2] = -P
    u = m.solve(load, np.arange(6))
    normal, _ = m.stresses(u)
    f1 = m.frequencies(2, fixed=np.arange(6))[0][0]
    ours = dict(deflection=-u[6 * tip + 2, 0], stress=normal[0, 0].max(), frequency=f1)
    theory = dict(deflection=P * L**3 / (3 * E * s["Iy"]), stress=P * L / s["Zy"],
                  frequency=1.875104**2 / (2 * np.pi * L**2) * np.sqrt(E * s["Iy"] / (RHO * s["A"])))
    ccx_tip, ccx_f = calculix_cantilever()
    for k in ours:
        other = {"deflection": ccx_tip, "frequency": ccx_f}.get(k)
        print(f"{k:11} solver {ours[k]:.5g}  theory {theory[k]:.5g}" + (f"  CalculiX {other:.5g}" if other else ""))
        assert abs(ours[k] / theory[k] - 1) < 0.01, k
        assert other is None or abs(ours[k] / other - 1) < 0.03, k
    print("beam solver checks passed")


if __name__ == "__main__":
    main()
