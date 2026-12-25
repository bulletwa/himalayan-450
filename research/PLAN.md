# Himalayan 450 digital twin

## Context
You want the Royal Enfield Himalayan 450 recreated part by part, with simulated materials, engine, suspension and chassis, working together as one bike.

**Decisions from the interview**
| Topic | Decision |
|---|---|
| References | No access to a bike |
| Goal | Engineering simulator with a 3D viewer (accuracy first) |
| Software | Free tools, with Godot as the front end |
| Materials | Every part gets a material and mass; stress and fatigue on key load-bearing parts |
| First stage | A rideable physics bike, detail parts afterwards |
| Paid data | None: no bought 3D scan or CAD model |

**What this can and cannot be**
- Royal Enfield publishes no part drawings. Part shapes will be estimates from diagrams, photos and specs. It will not be a manufacturable replica.
- Engine internals (valve sizes, cam timing, rod length, crank inertia), spring and damper rates, linkage geometry, tyre coefficients, centre of mass and torque values were not found. They will be estimated, then tuned to published results.
- "Real" means it matches the published figures and obeys the physics. No telemetry exists to check handling feel.

## Research baseline
**Official (Royal Enfield spec sheet and manual pages)**
- Engine: 84 x 81.5 mm, 451.65 cc, 11.5:1, DOHC 4-valve, 29.44 kW @ 8000, 40 Nm @ 5500, idle 1300, 42 mm ride-by-wire
- Drivetrain: primary 2.028; gears 3.083 / 2.059 / 1.600 / 1.286 / 1.087 / 0.958; final 3.133 (5/8 chain)
- Chassis: steel twin-spar, engine stressed; 43 mm USD fork and linkage monoshock, 200 mm travel each; wheelbase 1510 mm
- Brakes and tyres: 320 / 270 mm discs; 90/90-21 and 140/80R17; 32 psi
- Mass: 196 kg kerb, 181 kg dry, 394 kg gross; 17 L tank
- Fluids and electrics: oil 2.4 L dry fill; fork oil 589 mL right, 507 mL left; 12 V 8 Ah; 280 W alternator

**Press (not official)**
- Rake 26.5°, trail 127 mm (Cycle World; one source says 25.8°)
- Rear wheel 37.4 hp @ 7700, 27.4 lb-ft @ 5840 (Cycle World dyno)
- Rev limit 9000 (AMCN)

### Parts catalogue and part dimensions (second, deeper search)
| What | Found | Source |
|---|---|---|
| Full catalogue | 52 diagrams, 1,256 parts, part numbers, quantities; Euro 5 and Euro 5+ books | Hitchcocks partsbook, via a GitHub extract |
| Fastener sizes | Many in part names (e.g. M12x1.25x45) | Same extract |
| Sprockets and chain | 15T / 47T, 520 chain (retailers list 110, 116 or 118 links) | Aftermarket retailers |
| Fork | Seal 43x54x11; outer bush 43x47x15 | Teknik Motorsport |
| Rear wheel bearing | 17x40x12 (single listing) | Wemoto |
| Brake pads | EBC FA209/2 front, FA208 rear | Fitment listings |
| Factory owner's manual | On Royal Enfield's site | Not yet read in full (over the fetch limit) |

**Still missing:** dimensions of the frame, castings, gears, crank, cams, valves and bodywork; a genuine 450 torque table, clearances and shim data. A forum gives intake 0.08-0.10 mm and exhaust 0.23-0.25 mm, but the thread predates the 450, so it is not used.

The catalogue extract has no licence: private reference only, not redistributed. Hitchcocks refuses automated fetching, so I will not scrape it. Third-party "service manual" PDFs on sale look unauthorised; a Royal Enfield dealer is the proper source for torque and clearance pages, and if you get them they replace my estimates.

### How part shapes are derived, best source first
1. Official figures (wheelbase, travel, discs, tyres, overall size).
2. Catalogued standard parts: fasteners, bearings, seals, chain, sprockets, pads, looked up by size.
3. Proportions traced from the catalogue diagrams and side-on photos, scaled from known dimensions.
4. Engineering design calculations for hidden parts (rod length, valve size, gear centres), constrained by bore, stroke, ratios and measured output.

Every part records which of these it came from.

## Visual reference study (done) and first estimates

### Sources looked at
| Source | What it shows |
|---|---|
| Side views (Royal Enfield, BikeWale via image search) | Outline, both sides, landmarks |
| Bare-frame and engine-in-frame renders (Team-BHP, Rushlane via image search) | Frame tube layout, engine mounting, exhaust |
| Linkage close-ups (Team-BHP, BikeWale, MCNews) | Rear shock, rocker, links |
| Show cutaway engines | Piston, chain cam drive with two equal sprockets, tensioner, magneto |
| [Rebuild video, On Two Wheels Ben](https://www.youtube.com/watch?v=xZZSDnJyoZ8) | Piston, clutch, cam chain, camshafts, head, shim measurement |
| Catalogue diagrams | Built-up crank with separate crankpin; rocker and link-plate linkage; bolt-on subframe; gearbox layout |

Images are private reference only.

### Seen in the rebuild video (one mechanic's work, not a factory table)
- Head bolts: 15 Nm, then 35 Nm, then 180°.
- A valve shim measured 1.984-1.985 mm.
- A workshop-manual figure for piston ring gap positions appears on screen.

### Measured from the official side view (1.59 mm per pixel, scaled from the 1510 mm wheelbase)
| Item | Estimate |
|---|---|
| Swingarm, pivot to rear axle | 585 mm |
| Clutch cover diameter | 235 mm |
| Cylinder forward lean | 20° ± 5° |
| Fork line in the photo | 29° (published rake 26.5°; use the published value) |

Accuracy check against known values: ground clearance 228 mm (official 224-230), tyre radii 2-8% low, seat low point 776 mm (official 825, though the measuring points differ). Treat single-photo sizes as **±5-8%**. Stage 0 fits a perspective camera in Blender to several views to tighten this.

### Gear teeth that reproduce the official ratios (derived, not counted)
| Drive | Teeth | Ratio |
|---|---|---|
| Primary | 73 / 36 | 2.028 |
| 1st to 3rd | 37/12, 35/17, 32/20 | 3.083, 2.059, 1.600 |
| 4th to 6th | 27/21, 25/23, 23/24 | 1.286, 1.087, 0.958 |
| Final | 47 / 15 (retailers agree) | 3.133 |

Multiples of these would also fit; check against gear close-ups before modelling.

### Hidden engine parts (engineering estimates, low confidence)
| Part | Starting value | Basis |
|---|---|---|
| Connecting rod, centre to centre | 140 mm (130-150) | Typical rod-to-stroke ratio |
| Intake / exhaust valve head | 33 / 28 mm | Typical fraction of an 84 mm bore |
| Cam lift, intake / exhaust | 9.5 / 8.5 mm | Typical for 40 hp at 8000 rpm |
| Cam duration | 250-260° | Flat torque curve; tuned in stage 2 |

Stage 2 tunes these until the simulated dyno matches the measured one. Several value sets can match, so a match does not prove them.

## Architecture
| Layer | Tool | Job |
|---|---|---|
| Parameters | TOML files | One source of truth. Each value tagged `official`, `press`, `derived`, `estimated` or `calibrated` |
| Physics core | Rust, no Godot dependency | Fixed step of 1 kHz or faster; headless, testable, logs to CSV |
| Front end | Godot 4.7 + godot-rust (gdext) | 3D view, controls, telemetry graphs, explode and cutaway |
| CAD | Python 3.12 + build123d | Parametric parts, exported as STEP and glTF |
| Surfaces | Blender, scripted | Tank, mudguards, seat, materials |
| Stress | gmsh + CalculiX | Static, modal and fatigue runs |

Godot's built-in physics is not used for the bike; it cannot model a motorcycle's tyres and steering well enough. Godot 4.7 is pinned because I found no confirmation that the Rust bindings support 4.8.

## Files to create (in `Himalayan 450/`, under git)
- `params/{engine,drivetrain,chassis,suspension,tyres,brakes,materials}.toml`
- `research/` (sources, notes, downloaded references)
- `sim/` Rust crate: `engine/`, `drivetrain/`, `chassis/`, `suspension/`, `tyre/`, `brakes/`, `rider/`, `telemetry/`
- `sim/tests/` manoeuvre tests
- `godot/` project and the gdext bridge
- `cad/` one module per catalogue diagram group, plus `parts.csv` mapping every part number to geometry, material and mass
- `fea/` mesh, load-case and report scripts

## Stages

### 0. Setup and data
- Install: rustup, Godot 4.7, Blender, a uv environment (build123d, numpy, scipy, gmsh), CalculiX. I will list sources and sizes and ask before downloading.
- Build a reference library (multiple views, video frames with timestamps) and trace each part against it; watch further service and teardown videos per assembly.
- Download the catalogue extract and owner's manual; read the manual in full.
- Turn all 1,256 catalogue rows into `cad/parts.csv`, de-duplicated (per-diagram counts add to 1,526).
- Research sweep for each missing value: bearing, seal and gasket cross-references per part number, linkage geometry, tyre data, weight split, rider and press photos.
- Build the parameter files.

### 1. Rideable physics bike (first deliverable)
- Multibody model: frame, steering, fork unsprung mass, swingarm and linkage, two wheels, rider, crank inertia.
- Tyres: Magic Formula with camber, combined slip and relaxation length. Parameters from published motorcycle models, scaled to these sizes.
- Suspension: progressive springs, speed-dependent damping, hydraulic bump stop, real linkage kinematics, preload.
- Drivetrain: chain pull and anti-squat, six gears, slip-and-assist clutch.
- Engine for this stage: a torque map fitted to the official and dyno curves, with engine braking.
- Brakes with dual-channel ABS (rear switchable), drag, slopes and rough terrain.
- Rider controller that balances by countersteering, with keyboard and gamepad input.
- Godot: simple body shape, test ground, live graphs.

### 2. Full engine
- Crank-angle model: valve flow, intake and exhaust, combustion (Wiebe), heat loss (Woschni), friction (Chen-Flynn).
- Slider-crank and balancer forces, giving vibration into the frame.
- Cooling, oil, ECU fuel and spark maps, ride modes, electrics, sound from exhaust pressure.
- Replaces the stage 1 torque map once it matches the dyno.

### 3. Every part
- Order: chassis and suspension, wheels and brakes, engine, bodywork, electrics, fasteners.
- Every catalogue line appears in `parts.csv` with geometry, material, mass and confidence. Fasteners are generated from the sizes in their names.
- Total mass is reconciled with 181 kg dry, and computed centre of mass and inertia feed back into the physics.
- Viewer: assembled, exploded and cutaway, with moving engine internals.

### 4. Materials and stress
- Frame, swingarm, linkage, fork, connecting rod and crank.
- Loads taken from ride logs (braking, landings, potholes, peak cylinder pressure).
- Stress, deflection, natural frequencies and fatigue, shown on the model. Frame and swingarm stiffness feeds back into stage 1.

### 5. Integration and validation
- Full-bike runs, a sensitivity study on the estimated values, and a report of what matches and what does not.

Each stage ends with something you can run. I will stop for your review after each.

## Verification
| Check | Target |
|---|---|
| Static geometry | 1510 mm wheelbase, 26.5° rake, 127 mm trail, 196 kg |
| Virtual dyno | Official crank and Cycle World wheel figures within 3% |
| Gearing | About 162 km/h at 8000 rpm in 6th (my calculation) |
| Fuel use | Near 3.59 L/100 km on a WMTC-like cycle |
| Suspension | 200 mm travel both ends; plausible sag with rider |
| Dynamics | Countersteers correctly, stable at speed, weave and wobble modes plausible, stoppie and wheelie limits match hand calculation |
| Numerics | Energy balance holds; halving the time step changes results under 1% |
| FEA | Mesh convergence; simple beam cases match theory |

Run with `cargo test` for physics, then launch in Godot and check screenshots and recorded telemetry.

## Sources
- [RE specifications PDF](https://www.royalenfield.com/content/dam/open-pdf/royal-enfield-himalayan-450-technical-specifications_english.pdf)
- [RE manual specification pages](https://www.royalenfield.com/content/dam/open-pdf/royal_enfield_himalayan_450_technical_specifications.pdf)
- [Cycle World dyno](https://www.cycleworld.com/bikes/royal-enfield-himalayan-450-dyno-test-2024/)
- [Cycle News review](https://www.cyclenews.com/2024/09/article/2024-royal-enfield-himalayan-450-review/)
- [AMCN review](https://amcn.com.au/editorial/royal-enfield-himalayan-450/)
- [Parts list extract](https://github.com/FernandoVeras/diagrama-explodido-himalayan-450)
- [Fork seal listing](https://www.teknikmotorsport.com/complist/royal-enfield/himalayan-450/)
- [Sprocket kits](https://sprocketcenter.com/c-1393234-street-royal-enfield-450-himalayan-2024-2026.html)
- [Rear bearing listing](https://www.wemoto.com/bike/royal-enfield/himalayan/450/2024/38481/rear-wheel-bearing-left)
- [godot-rust releases](https://github.com/godot-rust/gdext/releases)
- [Motorcycle weave and wobble paper](https://www.mdpi.com/2076-3417/10/19/6826)
