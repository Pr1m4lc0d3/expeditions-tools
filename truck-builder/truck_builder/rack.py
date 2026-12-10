"""A roof rack shaped to a truck's own top, clamped to its roll cage (owner 11-12, the Espolon).

The bed is flat across, at the roof crown plus a gap, and follows the crown front to back (so it
dips with a sloped rear). Rounded-corner tube frame, flat slats across, low side galleries with
their ends swept down, a curved wind deflector whose lower edge hugs the roof, and at each foot a
clamp round the cage's side rail with a flat strap up to the frame: nothing tall through the top.

Space is export space (x forward, y left, z up). `top` is the top's vertices there. Pure numpy:
build() returns (verts, faces) like cage.py.
"""
import numpy as np

try:
    from .glazing import sweep, _unit, resample
except ImportError:                       # loaded as a plain file by the Blender stage
    from glazing import sweep, _unit, resample


def crown(top, front, back):
    """the roof's height on its centre line along x, a smooth fit, and the true height anywhere"""
    def raw(x, y, rad=0.025):
        s = top[(np.abs(top[:, 0] - x) < rad) & (np.abs(np.abs(top[:, 1]) - abs(y)) < rad)]
        return s[:, 2].max() if len(s) else np.nan
    xs = np.arange(front + 0.02, back - 0.10, -0.02)
    zs = np.array([raw(x, 0) for x in xs])
    ok = ~np.isnan(zs)
    fit = np.polyfit(xs[ok], zs[ok], 7)
    return (lambda x: np.polyval(fit, x)), raw


def _tube(P, r, closed=False):
    P = resample(P, max(8, int(np.sum(np.linalg.norm(np.diff(P, axis=0), axis=1)) / 0.01)))
    if closed:
        P = P[:-1]
    t = np.gradient(P, axis=0)
    ref = np.where(np.abs(_unit(t)[:, 2:3]) > 0.9, [1.0, 0, 0], [0, 0, 1.0])
    return _out(sweep(P, ref, 2 * r, 2 * r, seg=20, closed=closed))


def _out(vf):
    """faces wound OUTWARD: glazing.sweep winds a tube's faces toward its axis (measured 11-15: 0 % out),
    and the game draws only the side a face points to -- the owner saw the inside of the tubing"""
    V, F = vf
    return V, [tuple(reversed(f)) for f in F]


def _sheet(lo, hi, th=0.005):
    n = len(lo); V = []
    nrm = _unit(np.cross(np.gradient(lo, axis=0), hi - lo))
    for off in (0, th):
        for P in (lo, hi):
            V += list(P + nrm * off)
    F = []
    for i in range(n - 1):
        a, b = i, i + 1
        F += [(a, b, n + b, n + a), (2 * n + a, 3 * n + a, 3 * n + b, 2 * n + b),
              (a, 2 * n + a, 2 * n + b, b), (n + a, n + b, 3 * n + b, 3 * n + a)]
    F += [(0, n, 3 * n, 2 * n), (n - 1, 3 * n - 1, 4 * n - 1, 2 * n - 1)]
    return _out((np.array(V), F))


def build(top, K):
    """K: front, back, half_width (frame centre lines), gap (over the crown), feet [[x, cage rail z]],
    rail_y (the cage side rail), optional r (frame tube), slats"""
    FX, BX, HW, GAP = K["front"], K["back"], K["half_width"], K.get("gap", 0.014)
    RT, RS = K.get("r", 0.016), 0.010
    bed, raw = crown(np.asarray(top, float), FX, BX)
    on = lambda pts, lift: np.array([[x, y, bed(x) + lift] for x, y in pts])
    parts = []
    # frame: a rounded rectangle in plan
    R = 0.10; pl = []
    for cx, cy, a0 in ((FX - R, HW - R, 0), (BX + R, HW - R, 90), (BX + R, -HW + R, 180), (FX - R, -HW + R, 270)):
        for a in np.radians(np.linspace(a0, a0 + 90, 10)):
            pl.append((cx + R * np.cos(a), cy + R * np.sin(a)))
    edges = []
    for (x0, y0), (x1, y1) in zip(pl, pl[1:] + pl[:1]):
        n = max(2, int(np.hypot(x1 - x0, y1 - y0) / 0.02))
        edges += [(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t) for t in np.linspace(0, 1, n, endpoint=False)]
    frame = on(edges, GAP + RT)
    parts.append(_tube(np.vstack([frame, frame[:1]]), RT, closed=True))
    # slats: flat bar 45 x 8 mm across, tops level with the frame top
    for x in np.linspace(FX - 0.13, BX + 0.12, K.get("slats", 6)):
        P = on([(x, y) for y in np.linspace(-HW, HW, 40)], GAP + 0.014)
        parts.append(_out(sweep(P, np.tile([0, 0, 1.0], (len(P), 1)), 0.045, 0.008, seg=8, closed=False)))
    # side galleries 6 cm up, ends swept down into the frame, 3 uprights each
    for s in (1, -1):
        xs = np.linspace(FX - 0.02, BX + 0.03, 60)
        lift = np.clip(np.minimum((FX - 0.02 - xs) / 0.10, (xs - BX - 0.03) / 0.10), 0, 1)
        lift = 0.5 - 0.5 * np.cos(np.pi * lift)
        parts.append(_tube(np.array([[x, s * HW, bed(x) + GAP + RT + l * 0.06] for x, l in zip(xs, lift)]), RS + 0.002))
        for x in np.linspace(FX - 0.20, BX + 0.20, 3):
            z0 = bed(x) + GAP + RT
            parts.append(_tube(np.array([[x, s * HW, z0], [x, s * HW, z0 + 0.06]]), RS))
    # wind deflector: lower edge on the true roof, upper edge over the front bar
    ys = np.linspace(-HW + 0.05, HW - 0.05, 40)
    xl = min(FX + 0.06, FX + 0.02)
    lo = np.array([[FX + 0.06, y, (raw(xl, y) if not np.isnan(raw(xl, y)) else bed(FX) - 0.05) + 0.006] for y in ys])
    hi = np.array([[FX - 0.01, y, bed(FX) + GAP + 2 * RT + 0.035] for y in ys])
    parts.append(_sheet(lo, hi))
    # feet: a clamp round the cage rail and a flat strap up to the frame
    ry = K["rail_y"]
    for x, zr in K["feet"]:
        for s in (1, -1):
            parts.append(_tube(np.array([[x + 0.03, s * ry, zr], [x - 0.03, s * ry, zr]]), 0.029))
            strap = np.array([[x, s * (ry + 0.005), zr + 0.025], [x, s * (HW - 0.005), bed(x) + GAP + RT]])
            parts.append(_out(sweep(strap, np.tile([1.0, 0, 0], (2, 1)), 0.008, 0.04, seg=6, closed=False)))
    V, F = [], []
    for v, f in parts:
        F += [tuple(i + len(V) for i in face) for face in f]
        V += list(v)
    return np.array(V), F


def _box(x0, x1, y0, y1, z0, z1):
    V = np.array([[x, y, z] for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)], float)
    # faces wound outward (checked on the built mesh: the game draws only the side a face points to)
    F = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return V, F


def lightbar(top, K, L):
    """An LED light bar at the rack's front edge (owner 11-12): its top level with the top of the
    rack's side galleries, ahead of the wind deflector, on tabs back to the front bar. K: the rack;
    L: {"length", "rows", "cells"}. Returns ([(palette cell, verts, faces)], [light points]) in
    export space."""
    FX, GAP, RT, RS = K["front"], K.get("gap", 0.014), K.get("r", 0.016), 0.010
    bed, _ = crown(np.asarray(top, float), FX, K["back"])
    frame_c = bed(FX) + GAP + RT                            # the front bar's centre
    top_z = frame_c + 0.06 + RS + 0.002                     # the galleries' top
    xb = FX + 0.065                                         # the bar's back face, just ahead of the deflector
    return lightbar_at(xb, top_z, FX, frame_c, L)


def lightbar_at(xb, top_z, tab_x, tab_z, L):
    """the bar itself: back face at xb (its middle bows forward), top at top_z, tabs back to the
    rack bar at (tab_x, tab_z). The full rack (fullrack.py) uses it too, higher and further forward"""
    half, H, D = L.get("length", 1.02) / 2, 0.072, 0.06
    zb = top_z - H
    xc, zc, face = xb + D / 2, zb + H / 2, xb + D
    # curved in plan, bowed forward in the middle with the front of the cab (owner 11-12)
    bow = L.get("bow", 0.04)
    ax = lambda y: bow * (1 - (y / half) ** 2)                 # forward offset along the bar
    nrm = lambda y: _unit(np.array([1.0, 2 * bow * y / half ** 2, 0.0]))   # outward, in plan
    st = np.linspace(-half, half, 41)
    ring4 = lambda y: [np.array([xb + ax(y), y, zb]) + nrm(y) * d + np.array([0, 0, h]) - np.array([0, 0, 0])
                       for d, h in ((0, 0), (D, 0), (D, H), (0, H))]
    V = [p for y in st for p in ring4(y)]
    F = []
    for i in range(len(st) - 1):
        a0, b0 = 4 * i, 4 * (i + 1)
        for k in range(4):                                      # bottom, front, top, back: wound outward
            k2 = (k + 1) % 4
            F.append((a0 + k, a0 + k2, b0 + k2, b0 + k))
    last = 4 * (len(st) - 1)
    F += [(0, 3, 2, 1), (last, last + 1, last + 2, last + 3)]
    F = [tuple(reversed(f)) for f in F]                     # outward: measured per segment, all 162 were in
    parts = [("steel", np.array(V), F)]
    face_at = lambda y: np.array([xb + ax(y), y, 0]) + nrm(y) * D
    n, rows = L.get("cells", 18), L.get("rows", 2)
    lights = []
    ys = np.linspace(-half + 0.04, half - 0.04, n)
    zs = [zc + (i - (rows - 1) / 2) * 0.03 for i in range(rows)]
    ring = np.linspace(0, 2 * np.pi, 13)[:-1]
    for z in zs:
        for y in ys:
            for cell, rr, dx in (("chrome", 0.013, 0.002), ("lens", 0.008, 0.004)):
                c0, nn = face_at(y) + np.array([0, 0, z]), nrm(y)
                side = np.cross([0, 0, 1.0], nn)                         # across the face, in plan
                V = [c0 + nn * dx] + [c0 + nn * (dx - 0.001) + side * rr * np.cos(a) + np.array([0, 0, rr * np.sin(a)]) for a in ring]
                F = [(0, 1 + k, 1 + (k + 1) % 12) for k in range(12)]
                parts.append((cell, np.array(V), F))
            lights.append(tuple(face_at(y) + nrm(y) * 0.008 + np.array([0, 0, z])))
    # tabs: flat plates from the bar's back to the rack's front bar
    for s in (1, -1):
        y = s * (half - 0.10)
        strap = np.array([[tab_x, y, tab_z], [xb + ax(y) + 0.005, y, zc]])
        v, f = _out(sweep(strap, np.tile([0, 0, 1.0], (2, 1)), 0.04, 0.008, seg=6, closed=False))
        parts.append(("steel", v, f))
    return parts, lights
