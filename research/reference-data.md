# Outside data used to seed estimates

## Published motorcycle model (not a Himalayan)
Passigato et al., Applied Sciences 10(19):6826, 2020, https://www.mdpi.com/2076-3417/10/19/6826, appendix A.
A 1990s BMW sport bike. Values as reported; verify against the paper before relying on one.

- Tyre vertical stiffness / damping: front 130 kN/m, 800 N s/m; rear 141 kN/m, 800 N s/m
- Frame torsion 163 kN m/rad; fork bending 55.3, fork torsion 16.0, swingarm torsion 63.7 kN m/rad
- Masses (kg): upper fork 9.3, lower fork 6.5, front wheel 11.9, swingarm 8, rear wheel 14.7
- Wheel inertia (spin axis, kg m^2): front 0.484, rear 0.638

The paper does not give tyre force coefficients or relaxation lengths.

## Still to find before stage 1 tuning
Tyre force coefficients, weight split, centre of mass, rear linkage pivot positions.

## Conflicts between Royal Enfield documents
| Item | Values | Used |
|---|---|---|
| Ground clearance | 230 mm (owner's manual, sales sheet), 224 mm (spec pages) | 230 |
| Length | 2285 mm, 2245 mm | 2285 |
| Kerb weight | 196 kg (90% fuel and oil), 195 kg (without accessories) | 196 |
| Alternator | 280 W at 1400 rpm, at 1200 rpm | 1400 in note |
