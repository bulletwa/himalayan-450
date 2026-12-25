# Himalayan 450 digital twin

Plan: [research/PLAN.md](research/PLAN.md). Parameters: [params/](params/). Outside data: [research/reference-data.md](research/reference-data.md).

## Ride it (stage 1)

    export PATH="$(brew --prefix rustup)/bin:$PATH"
    cargo build --release --manifest-path godot/bridge/Cargo.toml
    ~/Applications/Godot.app/Contents/MacOS/Godot --path godot

W throttle, Space front brake, S rear brake, A/D lean, Q/E gears, N neutral, F clutch (hold), C auto shift,
B rear ABS, 1-6 rear preload (restarts), V side view, M Eco/Performance, R restart. A gamepad works too.
The box is the bike's own, 1-N-2-3-4-5-6: E from 1st goes to 2nd, and N is the half press into neutral.

V cycles to the first-person view. There you hear the ride from inside a helmet, wind rising behind the
engine as you speed up, and the edges of the view soften a little above 60 km/h; other views have a light open wind.
While riding, the mirrors reflect what is behind, slightly convex (1.2 m radius, inside UN Regulation 81's
1.0 to 1.5 m for motorcycle mirrors).

The rider works the throttle, clutch, gear pedal and both brakes, and moves as on an adventure bike: braced under
braking, head into the bend, up on the pegs by themself over rough ground (T: automatic, standing, seated). This
is for looks only; it does not change how the bike handles. Two fingers of each hand go to the levers
to brake, to change gear, under 20 km/h and over rough ground. The bike's round screen shows gear, speed and
revs as the real one does. `godot --path godot --script record_ride.gd -- <folder>` records a scripted ride
from the rider's eyes, frame by frame (add `side` to watch the gear foot). The gloves are the Godot XR Tools hand models by
DigitalN8m4r3 (CC0), kept with the rider mesh in research/references/ and not committed.

## The part model (stage 3)

    .venv/bin/python cad/build_parts.py       # catalogue extract -> cad/parts.csv
    .venv/bin/python cad/model.py             # shapes, placement, mass; add --step for STEP files
    ~/Applications/Godot.app/Contents/MacOS/Godot --path godot --script check.gd

In the viewer press G for the garage: drag to orbit, scroll to zoom, click a part, X explode,
K cutaway, T turn the engine, N show loosely placed parts, [ ] one system at a time.
L opens the parts list: search, scroll, and pick a row to light that part and go to it.
Prices come from research/prices.csv (sellers' prices, not MRP); edit it to add or correct them.

### How it looks

The rider is a free AI-made model from summerengine.com ("Stunt Rider (blue and white leathers)"), whose page
gives its licence only as "Free". Put it at `research/references/rider/stunt_rider.glb` (not committed);
`godot/rider_skin.gd` gives it a skeleton. Without the file the viewer draws its own rider.

Display meshes (`cad/surface.py`, `cad/dress.py`) are drawn over the catalogue solids, and finishes
(`cad/finishes.py`) are shared by the viewer and the renders. Neither carries mass, so restyling does not
move the centre of mass; the STEP files still hold the simpler solids. The camouflage is lifted from the
official picture (right side) and frame 19 of Royal Enfield's 360 degree views (left side) into
`godot/assets/camo.png`. The 36 frames are in `research/references/turntable/` (private: the maker's pictures).

    ~/Applications/Blender.app/Contents/MacOS/Blender -b -P tools/render.py -- side left front rear three back engine nose t1 t5 t10 t15 t19 t23 t28 t33 --samples 160
    .venv/bin/python tools/backdrop.py renders/*.png
    .venv/bin/python tools/compare.py     # renders/real_vs_model.png, turntable_vs_model.png

Studio stills go to `renders/` (private: maker's branding). A view `t<1-36>` uses the camera of the
maker's 360 degree turntable, fitted by `tools/fit_turntable.py`.

`cad/model.py` also writes `params/mass_model.toml`, the masses and inertias the simulator uses.
Run it after changing `cad/`, `params/` geometry or materials. `godot/assets/` and `cad/out/` hold
catalogue names and are not committed.

## Stress analysis (stage 4)

Needs CalculiX (`brew install costerwi/calculix/calculix-ccx`). In this order:

    cargo run --release --manifest-path sim/Cargo.toml --example loads   # forces from seven rides
    .venv/bin/python fea/verify.py       # beam solver against theory and CalculiX
    .venv/bin/python fea/structures.py   # frame, swingarm, fork; writes params/stiffness.toml
    .venv/bin/python fea/solids.py       # rod, crank, rocker (about 90 s)
    .venv/bin/python fea/export.py       # for the viewer: G for the garage, then F

Results and their limits: research/stress-report.md.

## Validation (stage 5)

    cargo build --release --manifest-path sim/Cargo.toml --example validate
    cargo run --release --manifest-path sim/Cargo.toml --example loads
    .venv/bin/python tools/sensitivity.py    # about 3 minutes

What matches and what does not: research/validation.md.

## Checks

    cargo test --release --manifest-path sim/Cargo.toml   # physics and riding tests
    cargo run --release --manifest-path sim/Cargo.toml --example dyno          # virtual dyno
    cargo run --release --manifest-path sim/Cargo.toml --example ride_report   # fuel, temperatures, shake
    cargo run --release --manifest-path sim/Cargo.toml --example calibrate     # refit engine unknowns
    cargo run --release --manifest-path sim/Cargo.toml --example log > research/ride-log.csv
    python3 tools/check_params.py            # parameters agree with each other
    .venv/bin/python cad/build_parts.py      # rebuild cad/parts.csv from the catalogue extract
    .venv/bin/python tools/fit_camera.py     # measure the bike from the official side picture

## Local setup
Rust (Homebrew `rustup`), Godot 4.7.2 and Blender 5.3.1 in `~/Applications`, Python 3.12 in `.venv`.

`research/references/` and `cad/parts.csv` are not committed: the catalogue extract has no licence and
the manual and pictures are Royal Enfield's. They are for private reference.
