# Stage 4: materials and stress

All geometry here is estimated (cad/layout.py, fea/solids.py). These results describe a plausible
Himalayan-like structure. They are **not** evidence about the strength of the real motorcycle.

## Method
- Loads: seven simulated rides (sim/examples/loads.rs), forces passed to each structure by free-body
  balance, the frame balanced by the inertia of the carried masses.
- Frame, swingarm, fork: own beam solver (fea/beams.py), checked against theory and CalculiX
  (deflection within 1%, first frequency within 0.2%).
- Rod, crank, rocker: CalculiX with 10-node tetrahedra, at two mesh sizes.
- Chain load filtered to 25 Hz, standing in for the hub's cush drive, which the simulator lacks.

## Tube structures (worst von Mises, MPa; factor on yield in brackets)
| | standing | braking | speed bumps | rough track | jump landing | first mode |
|---|---|---|---|---|---|---|
| Frame | 46 (7.6) | 138 (2.5) | 275 (1.3) | 254 (1.4) | **702 (0.5)** | 32 Hz |
| Swingarm | 53 (6.6) | 115 (3.0) | **407 (0.9)** | 268 (1.3) | **731 (0.5)** | 199 Hz |
| Fork | 56 (6.2) | 188 (1.9) | 284 (1.2) | 329 (1.1) | **710 (0.5)** | 55 Hz |

Bold is past yield. The likeliest reasons are my guessed tube sizes and grades (mild steel for the
steering stem, 2 mm swingarm walls) and a very hard simulated landing (13 kN per wheel). The landing
loads depend strongly on the guessed suspension end stop: stiffening it in stage 5 raised the frame
peak from 573 to about 730 MPa (before the engine was moved forward).

The swingarm braking figure comes from a chain jerk as the simulated bike comes to rest, at about
3 m/s, not from the braking itself. It depends on clutch timing and should not be read closely.

Fatigue: the shortest lives are on the rough track (frame, about 5,200 passes of the 9 s ride) and
over the speed bumps (swingarm, about 13,000). Welded joints are taken at 90 MPa for 2 million cycles,
which is an estimate. No mix of riding was assumed, so there is no life in kilometres.

## Solid parts (99.5th percentile stress)
| Part | Load | Stress | Factor on yield | Change with finer mesh |
|---|---|---|---|---|
| Connecting rod | 49.9 kN gas | 270 MPa | 3.3 | under 1% |
| Connecting rod | 25 kN inertia, 9500 rpm | 336 MPa | 2.7 | under 1% |
| Crank | firing | 92 to 146 MPa | 6 to 10 | 5 to 6% |
| Rocker plate | 44 kN shock force | 239 MPa | 1.6 | 2% |
| Drag link | 45 kN | 71 MPa | buckling 7.9 | hand calculation |

Rod: buckles at 3.2 times the gas load, fatigue factor 1.6. The rod section and the rocker outline
were **chosen using these calculations** (the first guesses failed), so their factors are design
targets, not findings. The solid shapes have no fillets, so raw peaks at corners read higher.

## Stiffness
| | Computed | Published, 1990s BMW |
|---|---|---|
| Frame twist at the head | 140 kN m/rad | 163 |
| Swingarm twist | 92 kN m/rad | 64 |
| Fork bending | 275 kN/m | |
| Fork twist | 34 kN m/rad | 16 |

Frame and swingarm twist are now sprung joints in the simulator (params/stiffness.toml). They bend
0.17 and 0.28 degrees at most on the rough track. Their effect on weave and wobble is not analysed,
and fork flex is not in the simulator.
