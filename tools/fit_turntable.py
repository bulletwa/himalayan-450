"""Calibrates the camera of the maker's 36 frame, 360 degree turntable (royalenfield.com, Kamet White), so widths
can be measured and renders compared view for view. The points were read off the frames by eye; the frames
are kept in research/references/turntable/ (kamet-white1..36.png). Writes tools/turntable.json.

    .venv/bin/python tools/fit_turntable.py
"""
import numpy as np, json
S = 1.5138  # screenshot px per image px (800x501 frame)
RF, RR = 345.0, 328.0
# frame -> {name: (u,v)}; suffix L/R = bike left (+y) / right (-y)
obs = {
 1: {"rax_R": (269,524), "fax_R": (929,517), "rbot": (280,662), "fbot": (920,665), "screen": (842,117), "tip": (1003,323), "rack_R": (168,252), "lamp": (829,180)},
 19: {"fax_L": (247,517), "rax_L": (903,527), "screen": (332,117), "tip": (178,322), "rack_L": (1014,251)},
 28: {"mir_R": (440,66), "mir_L": (735,64), "bar_R": (400,170), "bar_L": (771,168), "lamp": (579,232), "tip": (580,320), "screen": (580,104),
      "peg_R": (465,522), "peg_L": (718,522), "grd_R": (461,275), "grd_L": (710,275)},
 10: {"mir_L": (451,78), "mir_R": (729,78), "bar_L": (418,175), "bar_R": (769,176), "screen": (598,127), "peg_L": (458,530), "peg_R": (718,530),
      "ind_L": (468,320), "ind_R": (682,320), "refl": (572,402), "plate": (573,360), "muf": (672,455)},
 33: {"mir_R": (575,66), "mir_L": (768,72), "fax_R": (828,531), "lamp": (817,235), "tip": (925,323), "screen": (775,113), "bar_R": (553,165)},
}
pairs = ["mir", "bar", "peg", "grd", "ind", "rack"]
singles = ["screen", "tip", "lamp", "refl", "plate"]
start = {"mir": (980, 340, 1280), "bar": (900, 420, 1150), "peg": (600, 280, 380), "grd": (1150, 230, 830), "ind": (-200, 190, 800), "rack": (-180, 100, 1000),
         "screen": (1330, 0, 1270), "tip": (1680, 0, 900), "lamp": (1340, 0, 1020), "refl": (-280, 0, 650), "plate": (-270, 0, 720), "muf": (100, -190, 560)}
# camera: f, D, H, pitch, cu, cv, X0, yaw0
cam0 = [1800, 5000, 1100, 0.1, 400, 250, 700, 0.0]
names = pairs + singles + ["muf"]
p0 = np.array(cam0 + [v for n in names for v in (start[n] if n in pairs or n == "muf" else (start[n][0], start[n][2]))], float)

def unpack(p):
    cam, i, pts = p[:8], 8, {}
    for n in names:
        if n in pairs or n == "muf":
            x, y, z = p[i:i+3]; i += 3
            if n == "muf": pts["muf"] = (x, y, z)
            else: pts[n+"_L"] = (x, abs(y), z); pts[n+"_R"] = (x, -abs(y), z)
        else:
            x, z = p[i:i+2]; i += 2; pts[n] = (x, 0, z)
    pts.update({"rax_R": (0, -135, RR), "rax_L": (0, 135, RR), "fax_R": (1510, -125, RF), "fax_L": (1510, 125, RF), "rbot": (0, 0, 0), "fbot": (1510, 0, 0)})
    return cam, pts

def project(cam, frame, P):
    f, D, H, phi, cu, cv, X0, yaw0 = cam
    t = np.radians((frame - 1) * 10) + yaw0
    px, py, z = P[0] - X0, P[1], P[2]
    depth = D + px*np.sin(t) + py*np.cos(t)
    xc = px*np.cos(t) - py*np.sin(t)
    zc = z - H
    d2 = depth*np.cos(phi) - zc*np.sin(phi)
    up = zc*np.cos(phi) + depth*np.sin(phi)
    return np.array((cu + f*xc/d2, cv - f*up/d2))

def res(p):
    cam, pts = unpack(p)
    r = []
    for fr, o in obs.items():
        for n, uv in o.items():
            w = 0.5 if n in ("grd_L", "grd_R", "muf", "lamp") else 1.0
            r.extend(w*(project(cam, fr, pts[n]) - np.array(uv)/S))
    r += [(cam[4]-400)/15, (cam[5]-250)/150, (cam[1]-5000)/4000, (cam[6]-700)/300, cam[7]/0.05]
    return np.array(r)

p, lam = p0.copy(), 1.0
for it in range(400):
    r = res(p)
    J = np.empty((len(r), len(p)))
    for k in range(len(p)):
        h = 1e-5*max(1, abs(p[k])); q = p.copy(); q[k] += h
        J[:, k] = (res(q) - r)/h
    A = J.T@J
    step = np.linalg.solve(A + lam*np.diag(np.diag(A) + 1e-9), -J.T@r)
    if np.sum(res(p+step)**2) < np.sum(r**2): p, lam = p+step, lam*0.5
    else: lam *= 4
cam, pts = unpack(p)
print("camera", dict(zip("f D H phi cu cv X0 yaw0".split(), np.round(cam, 3))))
r = res(p)
i = 0
for fr, o in obs.items():
    for n in o:
        e = np.hypot(*r[i:i+2]); i += 2
        if e > 4: print("  poor", fr, n, round(float(e), 1))
print("rms px", round(float(np.sqrt(np.mean(r[:i]**2))), 2))
for n, v in pts.items():
    if not n.endswith("_R") and not n.startswith(("rax", "fax", "rbot", "fbot")): print(n, [int(round(float(a))) for a in v])
json.dump({"cam": [float(a) for a in cam]}, open(__file__.replace("fit_turntable.py", "turntable.json"), "w"))
