"""How the bike looks: display meshes in bike coordinates (mm), shaped from the official side picture
(spec-0.png, through layout.px) with widths measured on the maker's 360 degree views (tools/fit_turntable.py).

Nothing here has mass. `restyle` returns a mesh that replaces the look of a catalogue piece; `details`
returns extra pieces (hoses, decals, castings) that exist only on screen."""

import math

import numpy as np
from build123d import FontStyle, Text, extrude

import layout as L
import surface as sf


def P(u, v, y=0.0):
    return np.array(L.px(u, v, y), float)


def xz(pixels):
    return [(L.px(u, v)[0], L.px(u, v)[2]) for u, v in pixels]


def plate(pixels, y0, y1, chamfer=3.0):
    return sf.plate(xz(pixels), ((y0, 1.0), (y1, 1.0)), chamfer)


def cushion(pixels, y, bulge, edge=18.0, round_off=True):
    pts = np.array(xz(pixels))
    return sf.cushion(sf.catmull(pts, 6, closed=True) if round_off else pts, y, bulge, edge)


def tube(points, diameter, **kw):
    return sf.tube(np.array(points, float), diameter, **kw)


def trace(points, diameter, **kw):
    return tube([P(u, v, y) for u, v, y in points], diameter, **kw)


# --- bodywork ---------------------------------------------------------------------------------

def traced_body(rows, power=0.6, shape=None, y=0.0):
    """Sections (u, v_top, v_bottom, half_width), rear to front."""
    world = [(P(u, 0)[0], (P(u, a)[2] + P(u, b)[2]) / 2, w, (P(u, a)[2] - P(u, b)[2]) / 2) for u, a, b, w in rows]
    m = sf.body(world, power, shape=shape)
    return m.moved((0, y, 0))


TANK = ((902, 508, 537, 45), (920, 480, 546, 100), (945, 447, 550, 140), (975, 418, 553, 162), (1005, 393, 555, 186), (1035, 372, 556, 204),
        (1065, 361, 556, 208), (1110, 361, 553, 202), (1150, 370, 548, 182), (1180, 392, 528, 140), (1198, 422, 498, 80))


def tank():
    def sculpt(x, y, z, c, s):
        # the shoulders lean in towards the top, and the knees have their recess behind a crease
        y = y * (1 - 0.30 * np.clip(s, 0, 1) ** 2.0)
        u = x * L.PX_PER_MM + 545
        v = 770 - (z - L.RR) * L.PX_PER_MM
        knee = np.exp(-(((u - 982) / 48.0) ** 2) - (((v - 505) / 38.0) ** 2))
        crease = np.clip(((u - 965) * 0.75 + (v - 470) * 0.66) / 10.0 + 0.5, 0, 1) * np.exp(-(((u - 1000) / 75.0) ** 2) - (((v - 478) / 60.0) ** 2))
        return y * (1 - 0.17 * knee - 0.035 * crease), z

    return traced_body(TANK, 0.68, sculpt)


SEAT_RIDER = ((668, 464, 490, 80), (700, 472, 512, 100), (745, 485, 540, 108), (800, 494, 553, 118), (855, 488, 556, 128), (900, 471, 548, 118),
              (925, 458, 525, 92), (940, 452, 500, 60))
SEAT_PILLION = ((476, 428, 450, 72), (500, 424, 458, 92), (560, 427, 466, 104), (640, 430, 472, 108), (690, 433, 470, 100), (710, 438, 462, 84))
TAIL = ((438, 463, 476, 30), (470, 458, 481, 78), (522, 457, 489, 104), (575, 462, 500, 122), (630, 474, 513, 130), (672, 493, 521, 122), (698, 505, 518, 88))


def seat_rider():
    return traced_body(SEAT_RIDER, 0.62, lambda x, y, z, c, s: (y * (1 - 0.18 * np.clip(s, 0, 1) ** 3), z))


def seat_pillion():
    return traced_body(SEAT_PILLION, 0.5)


def tail():
    return traced_body(TAIL, 0.55, lambda x, y, z, c, s: (y * (1 - 0.22 * np.clip(s, 0, 1) ** 2), z))


def mudguard_front():
    rows = ((1236, 488, 520, 50), (1258, 468, 514, 82), (1290, 456, 497, 92), (1345, 455, 486, 94), (1400, 465, 487, 80), (1425, 470, 494, 66),
            (1440, 476, 492, 54), (1503, 495, 504, 22))
    # a shell: the underside is pushed up towards the crown so the sides hang down as skirts
    def shell(x, y, z, c, s):
        under = np.clip(-s, 0, 1)
        return y * (1 - 0.10 * np.clip(s, 0, 1)), z + under * (1 - np.abs(c) ** 3) * (np.max(z) - np.min(z)) * 0.34

    return traced_body(rows, 0.55, shell)


def seat_stitch():
    out = []
    for rows, lift in ((SEAT_RIDER, 0.62), (SEAT_PILLION, 0.6)):
        for k in (1, -1):
            pts = [P(u, a + (b - a) * (1 - lift) / 2, k * (w * 0.90)) for u, a, b, w in rows[1:-1]]
            out.append(tube(pts, 2.4, smooth=True, sides=6))
    return sf.merge(*out)


def front_cover(k):
    """The painted tank side inside the guard loop, under the maker's plate. It stops short of the fork."""
    return cushion([(1122, 432), (1165, 400), (1205, 396), (1232, 416), (1240, 455), (1228, 492), (1195, 520), (1158, 530), (1135, 490)], k * 160, k * 46, 45)


def side_panel_outer(k):
    return cushion([(808, 563), (850, 547), (920, 551), (964, 564), (950, 584), (902, 607), (855, 601), (818, 580)], k * 134, k * 17, 13)


def side_panel_carrier(k):
    return cushion([(700, 512), (850, 528), (975, 545), (968, 580), (900, 615), (820, 590), (745, 545)], k * 108, k * 10, 14, False)


# --- exhaust ----------------------------------------------------------------------------------

def silencer():
    rear = [(568, 646), (575, 641), (640, 650), (652, 658), (700, 743), (684, 755), (662, 757), (590, 711), (576, 696)]
    cover = [(628, 650), (640, 647), (668, 663), (690, 668), (714, 690), (738, 713), (776, 735), (773, 757), (752, 778), (722, 772), (676, 748), (650, 710), (632, 678)]
    return sf.merge(sf.plate(xz(rear), ((-214, 0.90), (-200, 1.0), (-138, 1.0), (-126, 0.90)), 5.0),
                    sf.plate(xz(cover), ((-226, 0.90), (-212, 1.0), (-132, 1.0), (-120, 0.92)), 6.0))


def silencer_trim():
    """Seam, screws, stamp and outlet."""
    seam = tube([P(u, v, -215) for u, v in ((570, 650), (590, 690), (660, 738), (688, 748))], 2.4, sides=6)
    screws = [sf.spin(((0, -6), (8, -6), (8, 0), (5.5, 2.5), (0, 2.5)), 24).mapped(lambda q: q[:, [0, 2, 1]] * (1, -1, 1)).outward().moved(P(u, v, -227))
              for u, v in ((729, 752), (668, 672))]
    return sf.merge(seam, *screws)


def outlet():
    a, b = P(566, 668, -170), P(590, 678, -170)
    axis = b - a
    return sf.sweep(np.array([a, a + axis * 0.5, b]), np.array((17.0, 19.0, 19.0)), sides=32)


def heat_shield():
    base = sf.plate(xz([(734, 728), (765, 724), (838, 764), (830, 801), (795, 798), (742, 768)]), ((-205, 0.94), (-196, 1.0), (-150, 1.0), (-140, 0.94)), 5.0)
    ribs = [trace([(u, v, -207), (u - 10, v + 26, -207)], 7, sides=10) for u, v in ((772, 738), (790, 748), (808, 757), (826, 766))]
    return sf.merge(base, *ribs)


# --- wheels -----------------------------------------------------------------------------------

TYRE_PROFILE = {  # (radius, half width) from the bead to the crown
    "front": ((266, 27), (272, 34), (286, 43), (303, 46), (318, 45), (331, 39), (340, 27), (344, 13), (345, 0)),
    "rear": ((216, 44), (224, 57), (243, 69), (264, 72), (286, 70), (306, 59), (319, 41), (326, 20), (328, 0)),
}


def tyre(which):
    centre = np.array(L.FRONT if which == "front" else L.REAR, float)
    outer = L.RF if which == "front" else L.RR
    half = np.array(TYRE_PROFILE[which], float)
    half[:, 0] += outer - half[-1, 0]
    side = sf.catmull(half, 24)
    full = np.vstack([side * (1, -1), side[::-1][1:]])  # -bead ... crown ... +bead
    step = np.linalg.norm(np.diff(full, axis=0), axis=1)
    arc = np.concatenate([[0], np.cumsum(step)])
    s = np.linspace(0, arc[-1], 150)
    r, y = np.interp(s, arc, full[:, 0]), np.interp(s, arc, full[:, 1])
    s = s - arc[-1] / 2  # signed distance round the section from the centre line
    dr, dy = np.gradient(r), np.gradient(y)
    norm = np.hypot(dr, dy)
    nr, ny = dy / norm, -dr / norm  # outward normal of the section
    if nr[len(nr) // 2] < 0:
        nr, ny = -nr, -ny
    blocks = 30 if which == "front" else 25
    around = blocks * 26
    pitch = 2 * math.pi * outer / blocks
    tread = 41.0 if which == "front" else 66.0
    soft = lambda d, w: np.clip((w - d) / 1.6 + 0.5, 0, 1)  # 1 inside a groove of half width w
    theta = np.arange(around) * 2 * math.pi / around
    c = theta * outer
    C, S = np.meshgrid(c, s, indexing="ij")
    A = np.abs(S)
    zig = lambda ph: np.abs((ph % 1.0) * 2 - 1) * 2 - 1
    # a dual sport block pattern, as on the maker's 360 degree views: a middle row of chevrons between two
    # wandering channels, and shoulder blocks staggered against it
    channel = tread * 0.42 + 3.5 * zig(C / pitch)
    groove = soft(np.abs(A - channel), 3.2)
    middle = (C + 0.55 * A) / pitch
    shoulders = (C + 0.45 * A + np.where(S > 0, 0.5, 0.0) * pitch) / pitch
    gap = lambda ph, w: soft(np.abs(((ph + 0.5) % 1.0) - 0.5) * pitch * 0.85, w)
    groove = np.maximum(groove, gap(middle, 3.6) * (A < channel))
    groove = np.maximum(groove, gap(shoulders, 4.2) * (A > channel))
    groove = np.maximum(groove, gap(shoulders + 0.5, 1.2) * (A > tread * 0.72))
    groove *= np.clip((tread + 9 - A) / 5, 0, 1)
    depth = 6.0 * groove
    moulding = 0.9 * np.exp(-(((A - (tread + 17)) / 1.6) ** 2)) + 0.7 * np.exp(-(((A - (tread + 34)) / 1.4) ** 2))
    radius = r[None, :] - depth * nr[None, :] + moulding * nr[None, :]
    across = y[None, :] - depth * ny[None, :] + moulding * ny[None, :]
    v = np.stack((radius * np.cos(theta)[:, None], across, radius * np.sin(theta)[:, None]), axis=2)
    loops = [v[i] + centre for i in range(around)]
    n, m = around, len(s)
    tris = []
    for i in range(n):
        a, b = i * m, ((i + 1) % n) * m
        for j in range(m - 1):
            tris += [(a + j, b + j + 1, b + j), (a + j, a + j + 1, b + j + 1)]
    mesh = sf.Mesh(np.vstack(loops), tris)
    # the crown must face outwards
    mid = mesh.t[(len(s) - 1)]
    a_, b_, c_ = mesh.v[mid[0]], mesh.v[mid[1]], mesh.v[mid[2]]
    if np.cross(b_ - a_, c_ - a_) @ (a_ - centre) < 0:
        mesh = sf.Mesh(mesh.v, mesh.t[:, ::-1])
    return mesh


def text(string, height, font="Arial Narrow", depth=1.0, width=None, bold=True):
    """Flat letters: x centred, baseline on y = 0, extruded to z = depth."""
    flat = Text(string, font_size=100, font=font, font_style=FontStyle.BOLD if bold else FontStyle.REGULAR)
    box = flat.bounding_box()
    ky = height / box.size.Y
    kx = width / box.size.X if width else ky
    solid = extrude(flat, 1.0)
    v, t = solid.tessellate(0.15, 0.25)
    v = np.array([(p.X, p.Y, p.Z) for p in v])
    v[:, 0] = (v[:, 0] - (box.min.X + box.max.X) / 2) * kx
    v[:, 1] = (v[:, 1] - box.min.Y) * ky
    v[:, 2] *= depth
    return sf.Mesh(v, np.array(t)).outward()


def sidewall(which, string, angle, height, radius, k):
    """Lettering moulded round the tyre wall, on side k (+1 left, -1 right), centred at `angle` degrees."""
    centre = np.array(L.FRONT if which == "front" else L.REAR, float)
    half = np.array(TYRE_PROFILE[which], float)
    half[:, 0] += (L.RF if which == "front" else L.RR) - half[-1, 0]
    flat = text(string, height, "DIN Condensed", depth=1.6)

    def wrap(v):
        r = radius + v[:, 1] - height / 2
        a = math.radians(angle) + k * v[:, 0] / radius
        wall = np.interp(r, half[:, 0], half[:, 1])
        return np.column_stack((r * np.cos(a), k * (wall - 0.5 + v[:, 2]), r * np.sin(a))) + centre

    return flat.mapped(wrap).outward()


def tyre_marks(which):
    out = []
    for k in (1, -1):
        if which == "front":
            out += [sidewall("front", "CEAT  GRIPP RE F", 62, 17, 311, k), sidewall("front", "90/90-21  54H  TUBELESS", 250, 11, 309, k),
                    sidewall("front", "CEAT", 158, 17, 311, k)]
        else:
            out += [sidewall("rear", "CEAT", 150, 30, 268, k), sidewall("rear", "GRIPP  RAD STEEL XL", 112, 17, 266, k),
                    sidewall("rear", "140/80 R17  69H  TUBELESS", 222, 14, 262, k), sidewall("rear", "CEAT  GRIPP XL RE", 322, 17, 264, k)]
    return sf.merge(*out)


def ring_y(centre, r0, r1, y, thick, segments=96):
    h = thick / 2
    m = sf.spin(((r0, -h), (r1 - 1, -h), (r1, -h + 1), (r1, h - 1), (r1 - 1, h), (r0, h)), segments)
    return m.mapped(lambda q: q[:, [0, 2, 1]]).outward().moved(np.add(centre, (0, y, 0)))


def radial_plate(centre, y, thick, outline):
    """A plate in a wheel plane, outline in mm about the axle."""
    return sf.plate([(centre[0] + a, centre[2] + b) for a, b in outline], ((y - thick / 2, 1.0), (y + thick / 2, 1.0)), 1.0)


def carrier(centre, y, outer, inner, spokes):
    out = [ring_y(centre, outer - 13, outer, y, 4), ring_y(centre, inner - 14, inner + 2, y, 4)]
    for i in range(spokes):
        a = 2 * math.pi * i / spokes
        at = lambda r, da: (r * math.cos(a + da), r * math.sin(a + da))
        out.append(radial_plate(centre, y, 3.6, [at(inner - 2, -0.20), at((inner + outer) / 2 - 6, -0.08), at(outer - 10, -0.26), at(outer - 10, 0.10),
                                                  at((inner + outer) / 2 - 6, 0.10), at(inner - 2, 0.22)]))
    return sf.merge(*out)


def carrier_bolts(centre, y, radius, count, outward):
    head = sf.spin(((0, -3), (7.5, -3), (7.5, 1), (5, 4), (2.5, 4), (2.5, 2), (0, 2)), 24)
    head = head.mapped(lambda q: q[:, [0, 2, 1]] * (1, outward, 1)).outward()
    return sf.merge(*[head.moved((centre[0] + radius * math.cos(a), y, centre[2] + radius * math.sin(a)))
                      for a in (2 * math.pi * (i + 0.5) / count for i in range(count))])


def tone_ring(centre, y, r0, r1, teeth=48):
    out = [ring_y(centre, r0, r0 + 4, y, 3), ring_y(centre, r1 - 4, r1, y, 3)]
    for i in range(teeth):
        a, d = 2 * math.pi * i / teeth, math.pi / teeth * 0.55
        out.append(radial_plate(centre, y, 3, [(r * math.cos(b), r * math.sin(b)) for r, b in
                                               ((r0 + 2, a - d), (r1 - 2, a - d * 0.8), (r1 - 2, a + d * 0.8), (r0 + 2, a + d))]))
    return sf.merge(*out)


def adjuster(k):
    """The bright end plate of the chain adjuster round the rear axle."""
    y = k * 147
    stadium = [(525, 763), (545, 756), (557, 762), (558, 776), (548, 784), (536, 778), (522, 781), (516, 774), (517, 766)]
    return plate(stadium, y, y + k * 7, 2.0)


# --- front end ----------------------------------------------------------------------------------

def lamp_centre():
    return P(1345, 402)


def lamp_part(profile, segments=96):
    return sf.spin(profile, segments, "x").moved(lamp_centre())


def headlamp_housing():
    return lamp_part(((0, -62), (48, -60), (72, -42), (86, -14), (88, 6), (80, 6), (78, -8), (0, -10)))


def headlamp_bezel():
    return lamp_part(((79, 2), (90, 2), (91, 14), (87, 18), (81, 15), (79, 8)))


def headlamp_reflector():
    return lamp_part(((0, -12), (38, -9), (66, 0), (79, 10), (77, 11), (63, 3), (36, -5), (0, -8)))


def headlamp_lens():
    return lamp_part(((0, 27), (32, 25), (58, 20), (80, 12), (79, 10), (56, 17), (31, 22), (0, 24)))


def headlamp_led():
    """The two projectors' dark glass."""
    c = lamp_centre()
    return sf.merge(*[sf.spin(((0, -2), (13, -2), (13, 1), (9, 5), (0, 7)), 40, "x").moved(c + (13, dy, -33)) for dy in (-41, 41)])


def headlamp_band():
    """What is seen through the lens: the bright bar with its round badge, the two square projector
    surrounds under it, the ribbed column between them and the fluting of the upper reflector."""
    c = lamp_centre()
    parts = [sf.box(12, 154, 21, 6).moved(c + (10, 0, 3)),
             sf.spin(((11, -2), (23, -2), (23, 2), (18, 6), (12, 3)), 48, "x").moved(c + (17, 0, 4)),
             sf.spin(((0, -2), (8, -2), (7, 2), (0, 4)), 24, "x").moved(c + (18, 0, 4))]
    for dy in (-41, 41):
        parts.append(sf.box(11, 40, 36, 9).moved(c + (6, dy, -33)))
    parts += [sf.box(9, 34 - 3 * i, 4.5, 1.5).moved(c + (10, 0, -17 - 9.5 * i)) for i in range(6)]
    parts += [sf.box(5, 3.2, max(10.0, 2 * math.sqrt(max(68 ** 2 - y ** 2, 0)) * 0.5), 1.4).moved(
        c + (1, y, 14 + math.sqrt(max(68 ** 2 - y ** 2, 0)) * 0.25)) for y in range(-56, 57, 8)]
    return sf.merge(*parts)


def screen():
    rows = []
    for u, v, half, bow in ((1356, 396, 118, 78), (1348, 345, 113, 68), (1329, 286, 98, 46), (1308, 246, 76, 30), (1296, 233, 50, 20)):
        x, _, z = P(u, v)
        rows.append((x, z, half, bow))
    rows = sf.catmull(rows, 8)
    k = np.linspace(-1, 1, 33)
    pts = [[(x - bow * a * a, half * a, z - 7 * a ** 4) for a in k] for x, z, half, bow in rows]
    return sf.grid(pts, 3.0)


def screen_screws():
    out = []
    for u, v, y in ((1343, 345, 46), (1343, 345, -46), (1352, 385, 52), (1352, 385, -52)):
        out.append(sf.spin(((0, -2), (8, -2), (8, 1), (5, 3.5), (0, 3.5)), 24, "x").moved(P(u, v, y) + (-4, 0, 0)))
    return sf.merge(*out)


def cluster_mount():
    out = [plate([(1272, 318), (1288, 314), (1342, 390), (1334, 420), (1320, 415), (1322, 392)], k * 42, k * 50) for k in (1, -1)]
    out += [plate([(1262, 368), (1292, 362), (1312, 418), (1288, 430), (1264, 400)], -34, 34, 8)]
    out += [trace([(1262, 352, k * 46), (1225, 392, k * 40), (1205, 420, k * 34)], 16) for k in (1, -1)]
    return sf.merge(*out)


def dash_face():
    """The round instrument, tipped towards the rider."""
    c = P(1215, 292)
    axis = np.array((-0.85, 0.0, 0.5))
    axis /= np.linalg.norm(axis)
    side = np.array((0.0, 1.0, 0.0))
    R = np.column_stack((side, np.cross(axis, side), axis))
    body = sf.spin(((0, -22), (52, -20), (58, -6), (58, 16), (54, 20), (49, 20), (48, 15), (0, 15)), 72)
    glass = sf.spin(((0, 15.5), (48, 15.5), (48, 17), (0, 17)), 72)
    return body.mapped(lambda q: q @ R.T + c).outward(), glass.mapped(lambda q: q @ R.T + c).outward()


def mirror_centre(k):
    return np.array((P(1102, 165)[0], k * 328.0, P(1102, 165)[2]))


def mirror_shell(k):
    return sf.spin(((0, -8), (50, -8), (52, -3), (49, 6), (36, 13), (18, 17), (0, 18)), 72, "x").moved(mirror_centre(k))


def mirror_glass(k):
    return sf.spin(((0, -10), (45, -10), (45, -8.5), (0, -8.5)), 72, "x").moved(mirror_centre(k))


def mirror_stalk(k):
    base = np.array((L.HEAD[0] - 85, k * 232.0, L.HEAD_Z + 165))
    end = mirror_centre(k) + (10, -k * 10, -14)
    mid = np.array((base[0] + 25, k * 243.0, base[2] + 110))
    return tube([base, base + (8, k * 3, 55), mid, (mid + end) / 2 + (0, k * 8, 6), end], 11, smooth=True)


def bar_end(k):
    x, z = L.HEAD[0] - 120, L.HEAD_Z + 165
    return sf.sweep(np.array([(x, k * y, z) for y in (398, 401, 412, 415)], float), np.array((13.0, 16, 16, 12.0)), sides=32)


def switch_buttons():
    x, z = L.HEAD[0] - 110, L.HEAD_Z + 165
    button = lambda y: sf.spin(((0, -4), (7, -4), (7, 3), (5, 5), (0, 5)), 20, "x").mapped(lambda q: q * (-1, 1, 1)).outward().moved((x - 20, y, z))
    return sf.merge(button(-258), button(-282))


GUARD_LOOP = [(1343, 431, 103), (1338, 422, 112), (1310, 413, 125), (1255, 395, 168), (1207, 389, 198), (1185, 394, 220), (1162, 404, 244),
              (1147, 420, 260), (1134, 440, 268), (1121, 475, 273), (1126, 497, 270), (1130, 512, 262), (1140, 528, 250), (1155, 537, 236),
              (1172, 539, 212), (1198, 533, 196), (1220, 525, 183), (1260, 495, 165), (1277, 475, 158), (1292, 463, 152), (1310, 456, 135),
              (1328, 451, 113), (1340, 443, 104)]


def guard(k):
    """The crash guard loop beside the tank: a bent tube standing out at the back, drawn in towards the lamp."""
    path = [P(u, v, k * y) for u, v, y in GUARD_LOOP]
    loop = sf.tube(np.array(path + path[:1]), 25, bend=34)
    sleeves = [trace([(u0, v0, k * y0), (u1, v1, k * y1)], 31) for (u0, v0, y0), (u1, v1, y1) in
               (((1305, 411.5, 128), (1288, 406, 140)), ((1302, 459.5, 143), (1288, 465, 151)), ((1134, 522, 256), (1148, 533, 243)))]
    braces = [trace([(1340, 436, k * 103), (1318, 420, k * 66), (1290, 405, k * 40)], 27),
              trace([(1255, 395, k * 166), (1232, 380, k * 90), (1215, 368, k * 40)], 17),
              trace([(1150, 536, k * 240), (1128, 556, k * 140), (1118, 590, k * 85)], 23),
              trace([(1222, 524, k * 182), (1212, 505, k * 120), (1200, 488, k * 60)], 17)]
    bracket = trace([(1336, 436, k * 108), (1318, 431, k * 150), (1313, 430, k * 165)], 20)
    lugs = []
    for u, v, y in ((1192, 405, 215), (1205, 425, 236), (1262, 434, 198), (1194, 462, 238), (1246, 466, 208), (1204, 519, 190), (1134, 500, 264)):
        ring = [(u - 11, v - 4), (u + 11, v - 1), (u + 11, v + 4), (u - 11, v + 1), (u - 11, v - 4)]
        lugs.append(sf.tube(np.array([P(p, q, k * y) for p, q in ring]), 5.5, bend=5, sides=8))
    return sf.merge(loop, *sleeves, *braces, bracket, *lugs)


def front_indicator(k):
    """The lamp bar carried across the front of the guard: black body, clear face forward."""
    at = P(1311, 430, 196 * k)
    body = sf.box(30, 80, 26, 9).moved(at)
    face = sf.box(8, 68, 15, 4).moved(at + (16, 0, 2))
    leds = sf.merge(*[sf.box(3, 13, 7, 2).moved(at + (21, dy, 2)) for dy in (-21, 0, 21)])
    return body, face, leds


def tank_pad(mesh, k):
    """The pad and its lettering run in towards the front, inside the guard."""
    ends = (P(1141, 450)[0], P(1294, 450)[0])
    return mesh.mapped(lambda q: q + np.outer(k * (np.interp(q[:, 0], ends, (260.0, 196.0)) - 235.0), (0, 1, 0)))


def name_plate(k):
    outline = [(1141, 450), (1156, 427), (1169, 423), (1289, 441), (1294, 451), (1281, 464), (1143, 456)]
    pts = sf.resample(np.array(xz(outline)), 8.0)
    return tank_pad(sf.plate(pts, ((k * 228, 1.0), (k * 241, 0.96)) if k > 0 else ((k * 241, 0.96), (k * 228, 1.0)), 4.0), k)


def name_border(k):
    border = [(1160, 447), (1170, 433), (1183, 432), (1272, 445), (1264, 455), (1250, 456), (1162, 451), (1160, 447)]
    stripes = [sf.plate(xz(q), ((k * 241.5 - 1, 1), (k * 241.5 + 1, 1)), 0.4) for q in
               ([(1166, 438), (1177, 439), (1176, 442), (1165, 441)], [(1233, 447), (1255, 450), (1251, 453), (1234, 451)])]
    return tank_pad(sf.merge(sf.tube(np.array([P(u, v, k * 241.6) for u, v in border]), 2.0, bend=8, sides=8), *stripes), k)


def side_text(mesh, u, v, y, angle):
    """Lay flat letters on a plane facing out of side y, turned `angle` degrees as its viewer sees it."""
    c = P(u, v, y)
    a = math.radians(angle)
    k = 1 if y > 0 else -1

    def lay(q):
        tx = q[:, 0] * math.cos(a) - q[:, 1] * math.sin(a)
        tz = q[:, 0] * math.sin(a) + q[:, 1] * math.cos(a)
        return np.column_stack((c[0] - k * tx, c[1] + k * q[:, 2], c[2] + tz))

    return mesh.mapped(lay).outward()


def small_caps(words, height, depth=1.0, font="Baskerville"):
    """Capitals with tall initials, as the maker's wordmark is set."""
    runs, at = [], 0.0
    for w, word in enumerate(words.split()):
        for i, part in enumerate((word[0], word[1:])):
            h = height if i == 0 else height * 0.74
            m = text(part, h, font, depth)
            lo, hi = m.v[:, 0].min(), m.v[:, 0].max()
            runs.append(m.moved((at - lo, 0, 0)))
            at += hi - lo + height * 0.07
        at += height * 0.35
    out = sf.merge(*runs)
    lo, hi = out.v[:, 0].min(), out.v[:, 0].max()
    return out.moved((-(lo + hi) / 2, -height / 2, 0))


def wordmark(u, v, y, width, height, angle):
    m = small_caps("ROYAL ENFIELD", height)
    m = m.mapped(lambda q: q * (width / (q[:, 0].max() - q[:, 0].min()), 1, 1))
    return side_text(m, u, v, y, angle)


GLYPHS = {  # strokes on a 10 high grid: the maker sets the model name with crossbarless A
    "H": (7, [[(0, 0), (2, 0), (2, 10), (0, 10)], [(5, 0), (7, 0), (7, 10), (5, 10)], [(2, 4), (5, 4), (5, 6), (2, 6)]]),
    "I": (2, [[(0, 0), (2, 0), (2, 10), (0, 10)]]),
    "M": (9, [[(0, 0), (2, 0), (2, 10), (0, 10)], [(7, 0), (9, 0), (9, 10), (7, 10)], [(2, 10), (4.5, 5.5), (4.5, 2), (2, 6.5)], [(4.5, 5.5), (7, 10), (7, 6.5), (4.5, 2)]]),
    "A": (8, [[(0, 0), (2.2, 0), (5.1, 10), (2.9, 10)], [(5.8, 0), (8, 0), (5.1, 10), (2.9, 10)]]),
    "L": (6, [[(0, 0), (2, 0), (2, 10), (0, 10)], [(2, 0), (6, 0), (6, 2), (2, 2)]]),
    "Y": (8, [[(0, 10), (2.3, 10), (5, 5), (3, 4)], [(8, 10), (5.7, 10), (3, 5), (5, 4)], [(3, 0), (5, 0), (5, 5), (3, 5)]]),
    "N": (8, [[(0, 0), (2, 0), (2, 10), (0, 10)], [(6, 0), (8, 0), (8, 10), (6, 10)], [(2, 10), (6, 3.4), (6, 0), (2, 6.6)]]),
}


def model_name(u, v, y, width, height, angle):
    parts, at = [], 0.0
    for letter in "HIMALAYAN":
        w, strokes = GLYPHS[letter]
        for i, q in enumerate(strokes):
            top = 1.0 + 0.02 * i  # overlapping strokes must not share a face
            parts.append(sf.plate([(a + at, b) for a, b in q], ((0, 1), (top, 1)), 0.05).mapped(lambda p: p[:, [0, 2, 1]]).outward())
        at += w + 1.5
    out = sf.merge(*parts)
    kx, ky = width / (at - 1.5), height / 10
    return side_text(out.mapped(lambda q: (q - ((at - 1.5) / 2, 5, 0)) * (kx, ky, 1)), u, v, y, angle)


# --- tail ----------------------------------------------------------------------------------------

def grab_rail():
    path = [(694, 478, 132), (620, 466, 168), (520, 436, 186), (432, 408, 178), (412, 416, 120), (412, 416, -120), (432, 408, -178),
            (520, 436, -186), (620, 466, -168), (694, 478, -132)]
    rail = sf.tube(np.array([P(u, v, y) for u, v, y in path]), 23, bend=40)
    struts = [trace([(u, v, y), (u2, v2, y2)], 18) for k in (1, -1) for u, v, y, u2, v2, y2 in ((520, 437, 186 * k, 535, 462, 108 * k), (640, 471, 160 * k, 645, 490, 118 * k))]
    bosses = [sf.spin(((0, -10), (11, -10), (13, -5), (13, 5), (7, 6), (6, 10), (0, 10)), 24).mapped(lambda q: q[:, [0, 2, 1]] * (1, k, 1)).outward().moved(P(u, v, k * y))
              for k in (1, -1) for u, v, y in ((535, 462, 192), (645, 490, 166))]
    return sf.merge(rail, *struts, *bosses)


def rack_top():
    out = [traced_body(((418, 408, 419, 92), (455, 407, 419, 122), (520, 424, 436, 118), (545, 431, 442, 96)), 0.25)]
    out += [trace([(u, v, -112), (u, v, 112)], 12) for u, v in ((448, 405), (490, 414))]
    return sf.merge(*out)


def number_board():
    board = sf.box(7, 196, 84, 6)
    a = math.radians(-18)
    tilt = lambda q: np.column_stack((q[:, 0] * math.cos(a) + q[:, 2] * math.sin(a), q[:, 1], -q[:, 0] * math.sin(a) + q[:, 2] * math.cos(a)))
    return board.mapped(tilt).moved(P(372, 545)), tilt


def number_badge():
    board, tilt = number_board()
    c = P(372, 545)
    ring = sf.spin(((27, 0), (31, 0), (31, 1.5), (27, 1.5)), 48, "x")
    r = text("R", 30, "Baskerville", 1.5).mapped(lambda q: q[:, [2, 0, 1]] - (0, 0, 15))
    mark = sf.merge(ring, r.outward()).mapped(lambda q: q * (-1, -1, 1)).mapped(lambda q: tilt(q + (-5, 0, 0))).outward()
    return mark.moved(c)


def reflector_rear():
    return sf.spin(((0, -4), (26, -4), (26, 1), (20, 6), (0, 8)), 48, "x").mapped(lambda q: q * (-1, 1, 1)).outward().moved(P(332, 596))


def indicator(k, at, stalk_to):
    """A slim clear lamp on a rubber stalk."""
    a = np.array((at[0], k * (abs(at[1]) - 42), at[2]))
    b = np.array((at[0], k * (abs(at[1]) + 46), at[2]))
    lamp = sf.sweep(sf.catmull([a, (a * 2 + b) / 3, (a + b * 2) / 3, b], 8), np.concatenate([np.linspace(14, 17, 8), np.full(9, 17.0), np.linspace(17, 7, 8)]), sides=24)
    stalk = tube([(at[0] + stalk_to[0], k * stalk_to[1], at[2] + stalk_to[2]), a], 17)
    return lamp, stalk


# --- engine, frame, plumbing ---------------------------------------------------------------------

def hanger(k):
    """The cast and tubular side structure behind the engine that carries the footrests."""
    y = k * 136
    tubes = sf.merge(trace([(786, 575, k * 126), (735, 690, y)], 30), trace([(735, 690, y), (862, 608, k * 128)], 25), trace([(735, 690, y), (748, 726, y)], 26))
    cast = sf.plate(xz([(716, 655), (734, 640), (752, 646), (772, 690), (764, 718), (742, 726), (724, 712)]), ((y - 6, 1), (y + 6, 1)), 4.0)
    return sf.merge(tubes, cast)


def hanger_screws():
    head = sf.spin(((0, -5), (10, -5), (10, 1), (6.5, 4), (0, 4)), 24)
    return sf.merge(*[head.mapped(lambda q: q[:, [0, 2, 1]] * (1, k, 1)).outward().moved(P(u, v, k * 144)) for k in (1, -1) for u, v in ((736, 662), (750, 712))])


def engine_mounts(k):
    return plate([(868, 578), (900, 568), (912, 600), (936, 638), (920, 650), (884, 696), (868, 690), (884, 640)], k * 108, k * 118, 3.0)


def radiator_grille():
    """The stone guard: slats in a frame, following the bent profile of the radiator."""
    face_z, face_x = (560, 690, 820), (1038, 1058, 1015)  # just ahead of the guard's outline, in mm
    zs = np.linspace(560, 818, 19)
    xat = lambda z: float(np.interp(z, face_z, face_x))
    out = [sf.box(4, 262, 5.5, 1.5).moved((xat(z), 0, z)) for z in zs]
    for y in (-132, -88, -44, 0, 44, 88, 132):
        out.append(tube([(xat(z) + 1.5, y, z) for z in zs], 9 if abs(y) == 132 else 4.5, sides=8))
    out += [tube([(xat(z), -134, z), (xat(z), 134, z)], 11, sides=10) for z in (zs[0], zs[-1])]
    return sf.merge(*out)


HORN_AT = (1014.0, 71.0, 505.0)  # triangulated from two of the maker's 360 degree views


def horn():
    body = sf.spin(((0, -20), (34, -18), (44, -4), (44, 8), (38, 12), (0, 10)), 48, "x").moved(HORN_AT)
    bracket = tube([np.add(HORN_AT, (-16, -6, 0)), np.add(HORN_AT, (-30, -22, 78))], 12)
    return sf.merge(body, bracket)


def horn_face():
    rim = sf.spin(((30, 11), (39, 12), (39, 15), (31, 16)), 48, "x")
    cap = sf.spin(((0, 10), (15, 11), (14, 17), (0, 19)), 32, "x")
    return sf.merge(rim, cap).moved(HORN_AT)


def sump_side_dark():
    """The left cheek of the bash plate is black behind a bright front lip."""
    pts = sf.catmull(np.array(xz([(933, 804), (978, 790), (1032, 794), (1052, 780), (1080, 774), (1068, 804), (1040, 817), (938, 817)])), 5, closed=True)
    return sf.plate(pts, ((143.2, 1.0), (146, 0.99)), 1.2)


def radiator_shroud(k):
    return cushion([(1112, 512), (1136, 504), (1150, 560), (1138, 632), (1118, 645), (1108, 585)], k * 140, k * 16, 8, round_off=False)


def brake_hoses():
    bz = L.HEAD_Z + 115
    f = lambda t, y: np.array(L.fork(t, y), float)
    front = tube([(L.HEAD[0] - 60, -255, bz), (L.HEAD[0] + 40, -150, bz - 30), (L.HEAD[0] + 75, 0, 900), f(590, 70), f(470, 125), f(300, 122), f(190, 127),
                  np.add(L.FRONT, (-126, 82, 105))], 10.5, smooth=True, sides=12)
    rear = tube([P(843, 648, -150), P(852, 690, -155), P(868, 735, -160), P(862, 768, -163)], 9, smooth=True, sides=12)
    return sf.merge(front, rear)


def cables():
    bz = L.HEAD_Z + 165
    bx = L.HEAD[0] - 75
    f = lambda t, y: np.array(L.fork(t, y), float)
    out = []
    for k, through in ((1, ((bx + 85, 150, bz - 30), (bx + 130, 70, bz - 110), (bx + 60, 40, 990), (970, 50, 870))),
                       (-1, ((bx + 90, -140, bz - 20), (bx + 140, -55, bz - 100), (bx + 70, -30, 985), (980, -45, 860))),
                       (-1, ((bx + 60, -180, bz - 10), (bx + 150, -90, bz - 70), (bx + 120, -40, 1010), (1080, -30, 920)))):
        out.append(tube([(bx + 10, k * 215, bz - 8), *through], 6.5, smooth=True, sides=10))
    out.append(tube([f(640, -118), f(500, -126), f(330, -124), f(160, -122), np.add(L.FRONT, (30, -90, 10))], 5.5, smooth=True, sides=10))
    return sf.merge(*out)


def guide_wires():
    """The thin bright loops that hold the hose off the fork."""
    out = []
    for k in (1, -1):
        loop = [(1291, 556), (1301, 551), (1333, 628), (1329, 640), (1321, 636), (1291, 556)]
        out.append(sf.tube(np.array([P(u, v, k * 126) for u, v in loop]), 4.5, bend=10, sides=8))
        out.append(trace([(1303, 572, k * 126), (1290, 566, k * 104)], 5, sides=8))
    return sf.merge(*out)


def reservoir():
    body = sf.spin(((0, -22), (20, -22), (23, -18), (23, 16), (0, 16)), 40)
    cap = sf.spin(((0, 16), (26, 16), (26, 27), (22, 30), (0, 30)), 40)
    return body.mapped(lambda q: q * (0.8, 0.8, 0.75)).moved(P(843, 640, -150)), cap.mapped(lambda q: q * (0.8, 0.8, 0.75)).moved(P(843, 640, -150))


def filler_cap():
    base = sf.spin(((0, -10), (52, -10), (52, 2), (44, 7), (0, 8)), 72)
    a = math.radians(9)
    tilt = lambda q: np.column_stack((q[:, 0] * math.cos(a) + q[:, 2] * math.sin(a), q[:, 1], -q[:, 0] * math.sin(a) + q[:, 2] * math.cos(a)))
    lock = sf.box(30, 16, 6, 3).moved((4, 0, 9))
    return sf.merge(base, lock).mapped(tilt).moved(P(1100, 362))


def side_marker(k):
    return trace([(845, 578, k * 142.5), (884, 590, k * 143.5)], 7, sides=12)


def muffler_stamp():
    ring = [(605 + 8 * math.cos(a), 681 + 8 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 25)]
    out = [sf.tube(np.array([P(u, v, -215.5) for u, v in ring]), 1.6, bend=2, sides=6)]
    out.append(side_text(text("E4", 7, depth=0.8), 605, 683, -215.5, 0))
    out.append(side_text(text("ROYAL ENFIELD  K1X", 6, depth=0.8), 618, 697, -215.5, -26))
    return sf.merge(*out)


SUMP_SIDE = [(930, 806), (936, 801), (975, 788), (1010, 788), (1032, 793), (1052, 778), (1082, 770), (1097, 748), (1113, 736), (1119, 750), (1116, 772), (1105, 792), (1083, 806), (1035, 819), (936, 819)]


def sump():
    """The bash plate, one pressing with its corners rounded."""
    pts = sf.catmull(np.array(xz(SUMP_SIDE)), 5, closed=True)
    return sf.plate(pts, ((-143, 0.93), (-132, 1.0), (132, 1.0), (143, 0.93)), 7.0)


def sump_slots():
    out = [trace([(u, v, k * 143.5), (u + 16, v - 3, k * 143.5)], 7, sides=10) for k in (1, -1) for u, v in ((1052, 800), (1076, 792))]
    out += [sf.spin(((0, -3), (8, -3), (8, 1), (5, 3), (0, 3)), 24).mapped(lambda q: q[:, [0, 2, 1]] * (1, k, 1)).outward().moved(P(u, v, k * y))
            for k, y in ((1, 146), (-1, 143)) for u, v in ((946, 810), (1000, 803), (1102, 760))]
    return sf.merge(*out)


def front_cover_inner(k):
    return cushion([(1250, 318), (1282, 300), (1338, 392), (1332, 420), (1290, 416), (1258, 372)], k * 66, k * 14, 14)


def cover_lip(pixels, y):
    """The raised joint round an engine cover."""
    pts = [P(u, v, y) for u, v in pixels]
    return sf.tube(sf.catmull(pts, 6, closed=True)[list(range(len(pts) * 6)) + [0]], 7.0, bend=1, sides=10)


def barrel_bolts():
    head = sf.spin(((0, -4), (7, -4), (7, 2), (4.5, 5), (0, 5)), 20)
    spots = ((1036, 556), (1060, 560), (1090, 566), (1020, 622), (1012, 652), (1080, 640), (1066, 686), (1045, 596), (1096, 596))
    return sf.merge(*[head.mapped(lambda q: q[:, [0, 2, 1]] * (1, k, 1)).outward().moved(P(u, v, k * 86)) for k in (1, -1) for u, v in spots])


def on_cylinder(along, forward=0.0, y=0.0):
    """A point of the leaning cylinder: up its axis from where the barrel meets the case, forward of it, lateral."""
    return P(1040, 668, y) + along * np.array(L.AXIS) + forward * np.array(L.FWD)


def slab_on_cylinder(along, depth, width, height, radius=3.0, forward=0.0):
    turn = np.column_stack((L.FWD, (0, 1, 0), L.AXIS))
    return sf.box(depth, width, height, radius).mapped(lambda q: q @ turn.T).outward().moved(on_cylinder(along, forward))


def cylinder_block():
    """Barrel, head and cam cover: finned below, ribbed and rounded above."""
    parts = [slab_on_cylinder(34, 94, 148, 66, 14)]
    parts += [slab_on_cylinder(a, 118 - 0.6 * abs(a - 40), 174, 3.4, 1.5) for a in (13, 21.5, 30, 38.5, 47, 55.5)]
    parts += [slab_on_cylinder(64, 126, 176, 8, 3), slab_on_cylinder(100, 108, 166, 68, 22), slab_on_cylinder(137, 122, 176, 9, 3),
              slab_on_cylinder(163, 114, 164, 44, 20, 3), slab_on_cylinder(190, 78, 140, 16, 7, 3)]
    for k in (1, -1):
        for f0, f1, d in ((30, 40, 27), (-32, -30, 25), (6, 12, 13)):
            parts.append(tube([on_cylinder(72, f0, k * 84), on_cylinder(132, (f0 + f1) / 2 + 3, k * 88), on_cylinder(182, f1, k * 80)], d, sides=14))
        parts.append(sf.spin(((0, -7), (17, -7), (17, 4), (13, 7), (0, 7)), 40, "y").mapped(lambda q: q * (1, k, 1)).outward().moved(on_cylinder(112, 4, k * 88)))
        parts += [slab_on_cylinder(a, 62, 6, 5, 2, 6).moved((0, k * 86, 0)) for a in (82, 91, 100)]
    return sf.merge(*parts)


def cylinder_joints():
    """The bright machined edges of the gasket faces."""
    return sf.merge(*[slab_on_cylinder(a, d, 177.5, t, 0.4) for a, d, t in ((21.5, 108.5, 0.9), (38.5, 119.5, 0.9), (69.5, 127.5, 1.8), (142.5, 123.5, 1.8))])


def turned_y(profile, u, v, segments=72):
    """A turned boss on a cover, standing across the bike: profile of (radius, y)."""
    return sf.spin(profile, segments, "y").moved(P(u, v))


def cover_face(pixels, y, bulge, edge=16.0):
    pts = sf.catmull(np.array(xz(pixels)), 6, closed=True)
    return sf.cushion(pts, y, bulge, edge)


def clutch_relief():
    big = turned_y(((0, -156), (60, -156), (60, -163), (56, -170), (51, -170.5), (48.5, -166), (0, -166.5)), 955, 700)
    small = turned_y(((0, -155), (36, -155), (36, -162), (32, -168), (28, -168), (26, -164.5), (12, -164.5), (11, -168), (7.5, -168), (7, -163), (0, -163)), 1011, 706)
    return sf.merge(big, small)


def alternator_relief():
    return turned_y(((0, 156), (64, 156), (64, 164), (58, 171), (50, 171), (47, 166), (27, 167), (25, 172), (18, 172), (16, 168), (0, 169.5)), 985, 710)


CASE_BOLTS = {  # right side: (u, v) read off the official picture; (y of the boss face)
    -1: [(917, 657), (952, 647), (988, 657), (1011, 670), (1037, 690), (1036, 722), (1019, 756), (990, 773), (955, 777), (924, 774), (888, 724), (898, 690),
         (1067, 702), (1048, 723), (1076, 732), (1061, 761), (1033, 752)],
    1: [(930, 665), (985, 650), (1030, 668), (1043, 715), (1015, 764), (955, 773), (915, 738), (905, 700), (968, 645), (1038, 742), (985, 776), (928, 762)]}


def case_bolt_bosses():
    out = []
    for k, spots in CASE_BOLTS.items():
        for u, v in spots:
            out.append(turned_y(((0, k * 138), (10.5, k * 138), (10.5, k * 159), (8, k * 161), (0, k * 161)), u, v, 24))
    return sf.merge(*out)


def case_bolt_heads():
    out = []
    for k, spots in CASE_BOLTS.items():
        for u, v in spots:
            out.append(turned_y(((0, k * 160), (7.5, k * 160), (7.5, k * 163.5), (5.5, k * 164), (5.5, k * 167), (4, k * 168), (0, k * 168)), u, v, 12))
    return sf.merge(*out)


def mount_bolts():
    """The large bright bolts where frame and engine are joined."""
    out = []
    for k in (1, -1):
        for u, v, y in ((992, 579, 122), (1010, 580, 122), (979, 593, 122), (946, 557, 112), (869, 621, 118), (1128, 573, 82), (861, 745, 128)):
            out.append(turned_y(((0, k * (y - 12)), (11.5, k * (y - 12)), (11.5, k * y), (8, k * y), (7.5, k * (y + 5)), (0, k * (y + 6))), u, v, 20))
    return sf.merge(*out)


def sprocket(radius):
    teeth = []
    for i in range(94):
        r = radius + (4.0 if i % 2 == 0 else -4.0)
        a = 2 * math.pi * (i + 0.5) / 94
        teeth.append((r * math.cos(a), r * math.sin(a)))
    n = len(teeth)
    inner = radius - 18
    loops = []
    for y, grow in ((109.5, 1.0), (114.5, 1.0)):
        loops.append([(L.REAR[0] + a * grow, y, L.REAR[2] + b * grow) for a, b in teeth])
        loops.append([(L.REAR[0] + inner * a / math.hypot(a, b), y, L.REAR[2] + inner * b / math.hypot(a, b)) for a, b in teeth])
    ring = sf.rings([np.array(loops[0]), np.array(loops[2]), np.array(loops[3]), np.array(loops[1])], cap=False, closed=True)
    spokes = [radial_plate(L.REAR, 112, 5, [(r * math.cos(a + d), r * math.sin(a + d)) for r, d in ((45, -0.22), (inner + 2, -0.09), (inner + 2, 0.09), (45, 0.22))])
              for a in (2 * math.pi * i / 6 for i in range(6))]
    return sf.merge(ring, ring_y(L.REAR, 36, 54, 112, 6), *spokes)


def side_stand():
    x = L.PIVOT[0]
    return sf.merge(tube([(x + 40, 150, 390), (x - 60, 168, 362), (x - 200, 180, 345)], 30, smooth=True),
                    sf.box(70, 34, 10, 4).moved((x - 225, 182, 342)))


def pillion_peg(k):
    """Folded up against its hanger."""
    return sf.merge(tube([(360, k * 150, 520), (360, k * 196, 520)], 24), sf.sweep(np.array([(360, k * 205, 512), (368, k * 210, 560), (374, k * 212, 596)], float),
                                                                                  np.array((15.0, 14.0, 12.0)), sides=14))


def number_hanger():
    return plate([(520, 478), (455, 490), (392, 500), (355, 508), (352, 520), (392, 520), (372, 560), (338, 604), (348, 612), (392, 566), (418, 522), (520, 505)], -42, 42, 5)


def frame_tube(path, diameter):
    """As modelled for the stress check, but drawn tucked in where it passes under the tank."""
    pts = [(x, y * (1 - 0.3 * min(max((z - 740) / 110, 0), 1) * (500 < x < 960)), z) for x, y, z in path]
    return tube(pts, diameter)


def hugger():
    """The leaf shaped spray guard behind the rear wheel."""
    outline = [(626, 578), (650, 578), (682, 596), (708, 624), (722, 648), (712, 664), (696, 668), (672, 646), (646, 612)]
    pts = sf.catmull(np.array(xz(outline)), 5, closed=True)
    cheeks = [sf.plate(pts, ((k * 82, 1.0), (k * 88, 0.97)) if k > 0 else ((k * 88, 0.97), (k * 82, 1.0)), 2.0) for k in (1, -1)]
    crown = []
    for u, v in ((632, 580), (655, 582), (680, 596), (704, 620), (718, 646)):
        x, _, z = P(u, v)
        crown.append([(x, y, z + 6 - 10 * (y / 85.0) ** 2) for y in np.linspace(85, -85, 13)])
    return sf.merge(*cheeks, sf.grid(crown, 4.0, axis=(0.5, 0, 0.85)))


def undertray():
    return plate([(452, 476), (560, 490), (642, 505), (610, 514), (540, 510), (500, 522), (440, 520), (418, 506)], -68, 68, 8)


def seat_base(k):
    """The black moulding that closes the gap between the seats and the side panels."""
    return plate([(636, 472), (700, 490), (760, 530), (822, 552), (846, 562), (800, 572), (740, 548), (680, 515), (640, 495)], k * 84, k * 96, 4)
