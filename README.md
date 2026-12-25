# Himalayan 450 Digital Twin

Part-by-part engineering simulator and 3D viewer for the Himalayan 450, built with a custom **Rust** physics core, **Godot 4.7** front end, parametric **CAD**, and **CalculiX** finite-element analysis.

**[Try the browser version → bulletwa.github.io/himalayan-450-web](https://bulletwa.github.io/himalayan-450-web/)** · [Plan](research/PLAN.md) · [Parameters](params/) · [Validation](research/validation.md) · [Stress report](research/stress-report.md) · [Reference data](research/reference-data.md)

## Overview

- **Physics engine (`sim/`)** — Pure-Rust multibody motorcycle simulation with no Godot dependency: crank-angle engine model, slip-and-assist clutch, 1-N-2-3-4-5-6 gearbox, suspension with linkage kinematics, tyres, dual-channel ABS (rear switchable), rider countersteering controller, drag, slopes, and rough terrain.
- **3D viewer & audio (`godot/`)** — Godot 4.7 + `gdext` (`godot` 0.5) front end with live telemetry graphs, round instrument cluster, convex mirrors (1.2 m radius, per UN Reg 81), first-person helmet audio and wind effects, animated rider/controls, and an interactive Garage mode.
- **Parametric CAD (`cad/`)** — Part catalogue pipeline generating shapes, placement, mass properties (`params/mass_model.toml`), finishes, and optional STEP exports.
- **Stress analysis (`fea/`)** — Beam and solid solvers verified against theory and CalculiX across frame, swingarm, fork, con-rod, and crank, writing stiffness back into `params/stiffness.toml`.
- **Single source of truth (`params/`)** — TOML parameter files where every value carries a provenance tag (`official`, `catalogue`, `press`, `retailer`, `video`, `photo`, `handbook`, `derived`, `estimated`, `calibrated`).

## Validation Snapshot

From [research/validation.md](research/validation.md) (against published figures, theory, and hand calculations; no real-bike telemetry available):

| Metric | Model | Reference |
|---|---|---|
| Crank torque @ 5,500 rpm | 40.0 Nm | 40 Nm (fitted) |
| Crank power @ 8,000 rpm | 29.21 kW | 29.44 kW (−0.8%, fitted) |
| Wheel torque @ 5,840 rpm | 28.1 lbf·ft | 27.4 lbf·ft (+2.5%, Cycle World) |
| Kerb mass | 196.4 kg | 196 kg (+0.2%) |
| Fuel economy | 3.53 L/100 km | 3.59 L/100 km (−2%, custom cycle) |
| 0–100 km/h | 7.2 s | 6.35 s (Autocar India) |
| Beam solver vs theory / CalculiX | within 1% | — |

## Quick Start

### Prerequisites
- **Rust** (Homebrew `rustup`, stable toolchain)
- **Godot 4.7.2** in `~/Applications/Godot.app` (override with `GODOT`)
- **Blender 5.3.1** in `~/Applications` *(for studio renders)*
- **Python 3.12** virtual environment in `.venv` *(for `cad/`, `fea/`, `tools/`)*
- **CalculiX** *(for FEA)*: `brew install costerwi/calculix/calculix-ccx`

### Build & Run

```bash
export PATH="$(brew --prefix rustup)/bin:$PATH"
cargo build --release --manifest-path godot/bridge/Cargo.toml
~/Applications/Godot.app/Contents/MacOS/Godot --path godot
```

To package a standalone double-clickable macOS app (`~/Applications/Himalayan 450.app` with a Desktop symlink):

```bash
./tools/package_app.sh
```

To record a scripted ride from the rider's eyes frame by frame (append `side` to watch the gear pedal):

```bash
~/Applications/Godot.app/Contents/MacOS/Godot --path godot --script record_ride.gd -- <folder>
```

## Controls

### Ride mode

| Input | Action |
|---|---|
| `W` | Throttle |
| `Space` | Front brake |
| `S` / `Down` | Rear brake |
| `A` / `D` or `Left` / `Right` | Steer |
| `Q` / `E` | Shift down / up (`1-N-2-3-4-5-6`) |
| `N` | Neutral (half press) |
| `F` | Hold clutch |
| `C` | Toggle auto shift |
| `B` | Toggle rear ABS |
| `M` | Toggle ECO / Performance mode |
| `1`–`6` | Rear preload notch (restarts) |
| `V` | Cycle camera view (includes first-person helmet view) |
| Drag / Scroll / `Z` | Look / zoom / reset view |
| `H` | Show / hide rider |
| `R` | Restart |
| `G` | Open Garage |

Gamepad input is also supported. Rider animations (throttle, levers, pedals, bracing, standing on pegs over rough ground) are visual only and do not alter bike physics.

### Garage mode

| Input | Action |
|---|---|
| Drag / Right-drag / Scroll | Orbit / pan / zoom |
| Click / Double-click | Select / centre on part |
| `L` | Parts list (search, scroll, jump to part; prices from `research/prices.csv`) |
| `X` | Toggle exploded view |
| `K` | Toggle cutaway |
| `T` | Toggle engine turning |
| `N` | Show loose / placeholder parts |
| `F` | Toggle stress overlay (after running `fea/export.py`) |
| `[` / `]` | Cycle system filter |
| `Z` | Reset view |
| `G` | Return to Ride mode |

## Engineering Pipelines

### Part model & renders

```bash
.venv/bin/python cad/build_parts.py     # catalogue extract -> cad/parts.csv
.venv/bin/python cad/model.py           # shapes, placement, mass -> params/mass_model.toml (add --step for STEP files)
~/Applications/Godot.app/Contents/MacOS/Godot --path godot --script check.gd
```

Studio renders (outputs to gitignored `renders/`):

```bash
~/Applications/Blender.app/Contents/MacOS/Blender -b -P tools/render.py -- \
  side left front rear three back engine nose t1 t5 t10 t15 t19 t23 t28 t33 --samples 160
.venv/bin/python tools/backdrop.py renders/*.png
.venv/bin/python tools/compare.py       # renders/real_vs_model.png, turntable_vs_model.png
```

Display meshes (`cad/surface.py`, `cad/dress.py`) and finishes (`cad/finishes.py`) carry no mass, so restyling does not shift the centre of mass; STEP files hold the simpler solids.

### Stress analysis (FEA)

Run in order (results and limits in [research/stress-report.md](research/stress-report.md)):

```bash
cargo run --release --manifest-path sim/Cargo.toml --example loads   # forces from seven rides
.venv/bin/python fea/verify.py        # beam solver vs theory and CalculiX
.venv/bin/python fea/structures.py    # frame, swingarm, fork -> params/stiffness.toml
.venv/bin/python fea/solids.py        # rod, crank, rocker (~90 s)
.venv/bin/python fea/export.py        # export stress overlays for Garage mode (press F)
```

### Validation & checks

```bash
cargo test --release --manifest-path sim/Cargo.toml                       # physics and riding tests
cargo run --release --manifest-path sim/Cargo.toml --example dyno         # virtual dyno
cargo run --release --manifest-path sim/Cargo.toml --example ride_report  # fuel, temperatures, shake
cargo run --release --manifest-path sim/Cargo.toml --example calibrate    # refit engine unknowns
cargo run --release --manifest-path sim/Cargo.toml --example validate     # validation suite
cargo run --release --manifest-path sim/Cargo.toml --example log > research/ride-log.csv
.venv/bin/python tools/sensitivity.py                                     # ~3 minutes
python3 tools/check_params.py                                             # parameter consistency check
.venv/bin/python tools/fit_camera.py                                      # camera fit from reference photo
```

## Repository Structure

| Path | Description |
|---|---|
| `sim/` | Pure-Rust physics crate, CLI examples, and integration tests |
| `params/` | Single-source-of-truth TOML parameter files |
| `godot/` | Godot 4.7 project and `godot/bridge/` Rust GDExtension crate |
| `cad/` | Parametric CAD parts, display surfaces, finishes, and layout scripts |
| `fea/` | Beam/solid stress analysis, CalculiX verification, and viewer export |
| `research/` | Plan, validation report, stress report, reference notes, and price/log CSVs |
| `tools/` | Packaging, rendering, comparison, camera fitting, modes, and sensitivity scripts |

## Assets & Attribution

- **Gloves:** Godot XR Tools hand models by DigitalN8m4r3 (CC0), stored locally in `research/references/` (not committed).
- **Rider mesh:** Free model from summerengine.com (*"Stunt Rider (blue and white leathers)"*), placed at `research/references/rider/stunt_rider.glb` (not committed). `godot/rider_skin.gd` rigs it automatically; without it, the viewer falls back to its built-in rider.
- **Private reference files:** `research/references/`, `cad/parts.csv`, `godot/assets/`, `cad/out/`, and `renders/` are excluded via `.gitignore` and kept for private reference only.
