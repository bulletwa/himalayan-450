# Stage 5: validation

No telemetry or test data from a real Himalayan 450 was available. "Matches" below means agreement
with a published figure, with theory, or with a hand calculation.

## Built in, so not evidence
These agree because they were put in or fitted: wheelbase 1510 mm, rake 26.5 deg, trail 127 mm,
gear ratios, tyre sizes, dry mass 181 kg (guessed part masses scaled up to reach it) and the crank
torque curve (engine unknowns fitted to it, several at the edge of their allowed range). Driveline
efficiency was taken from the wheel dyno, so wheel power is circular too.

## Published figures
| Figure | Model | Published | Difference |
|---|---|---|---|
| Crank torque at 5500 rpm | 40.0 Nm | 40 Nm | fitted |
| Crank power at 8000 rpm | 29.21 kW | 29.44 kW | -0.8%, fitted |
| Wheel power at 7700 rpm | 37.2 hp | 37.4 hp (Cycle World) | -0.6%, mostly circular |
| Wheel torque at 5840 rpm | 28.1 lbf ft | 27.4 (Cycle World) | +2.5% |
| Kerb mass | 196.4 kg | 196 kg | +0.2% |
| Speed in 6th at 8000 rpm | 162.5 km/h | 162.5 by calculation | gearing only |
| Fuel | 3.53 L/100 km | 3.59 L/100 km | -2%, see below |
| Suspension travel reached, jump | 204 front, 213 mm rear | 200 mm | **rear overshoots 13 mm** |

The fuel cycle is my own 10.6 km mix of town, road and highway, **not** the WMTC trace, and uses my
shift points. Steady 90 km/h in 6th gave about 3.6 with the earlier drag area of 0.6 m^2.

## Predictions with nothing published to compare
Top speed 155 km/h, braking 100-0 in 39 m, 48% of weight on the front without
rider (47% with), sag with rider 48 mm front and 52 mm rear.

## Acceleration against a road test
Gear change time (0.2 s) and drag area (0.52 m^2) were set against these, so they are not independent evidence.

| Figure | Model | Real |
|---|---|---|
| 0-100 km/h, changing gear by hand at 8000 rpm | 7.2 s | 6.35 s (Autocar India) |
| 81 to 146 km/h, full throttle | 16.0 s | about 16 s (one filmed run, road slope unknown) |

About 0.5 s of the gap is below 40 km/h and is not explained.

## Physics checks
| Check | Result |
|---|---|
| Stoppie limit, front brake with extra torque | 1.01 g; hand calculation 1.09 g (7%) |
| Front load lost in a first-gear drive at 0.58 g | 783 N; hand calculation 744 N (5%) |
| Wheelie | not reached: throttle gives 0.58 g, lifting needs about 1.00 g. Clutch-up not tried |
| Coasting energy loss against drag and rolling resistance | within 0.5% |
| Halving the time step / crank step | under 1% (cargo test) |
| Beam solver against theory and CalculiX | within 1% |
| Solid meshes, coarse against fine | 6% or less |

## Weave and wobble
Hands off after a tap on the bars (tools/modes.py). Damping ratio; zero means it never dies away.

| km/h | 54 | 72 | 90 | 108 | 126 | 140 |
|---|---|---|---|---|---|---|
| Weave | 1.9 Hz, 0.54 | 2.6 Hz, 0.39 | 3.1 Hz, 0.29 | 3.4 Hz, 0.23 | 3.6 Hz, 0.19 | 3.8 Hz, 0.18 |
| Wobble | 8.9 Hz, 0.20 | 8.3 Hz, 0.16 | 7.9 Hz, 0.11 | 7.7 Hz, 0.06 | 7.5 Hz, 0.02 | 7.3 Hz, 0.00 |

The frequencies are where motorcycle literature puts these modes. The wobble damping near top speed
is close to zero and turns slightly negative or zero within the uncertainty of the tyre values, so
**the model cannot say whether the real bike is stable hands-off above about 120 km/h**.

## What the estimates change
Each value moved down and up alone (tools/sensitivity.py, full table in sensitivity.csv).

| Figure | What matters most |
|---|---|
| Sag | spring rate and preload (about 10 mm for 20%) |
| Top speed | drag area (10 km/h for 20%), then engine friction |
| Power and torque | valve size, friction, cylinder heat loss (up to 10% on power) |
| Braking distance | front brake torque and tyre grip (about 4 m each) |
| Fuel | engine friction, drag area (about 8%) |
| Wobble | tyre relaxation length and cornering stiffness, steering damping |
| Weight on the front | where the guessed mass sits (1 point for 30 mm) |

Rake, trail, frame stiffness, crank inertia, rod length and reciprocating mass barely move these
figures. That does not make them unimportant to feel, which nothing here measures.

Structures: scaling every tube wall by 0.8 or 1.25 moves peak stress by about -18% to +22%.

## Where better data would help most
1. Weigh each wheel of a real bike (weight split), and measure its sag.
2. Tyre force data for these two tyres.
3. Frame and swingarm tube sizes and wall thickness.
4. A coast-down (drag and rolling resistance) and a torque curve from a dyno sheet.
