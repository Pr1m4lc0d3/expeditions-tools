"""The full-size rack (owner 11-15, the Espolon; spec docs/specs/2026-11-15-espolon-full-rack-design.md).

Styled with the '57 rather than bolted on: a raked prow, one long spear rail per side that kicks up behind
the cab and runs straight to the tail, rear wings flaring out like the fins, chrome bullet caps, raked rear
legs down to the bumper ends. The floor is flat all the way across, wings included (owner 11-15). It carries
the metal detector or one drone carrier, one at a time (2.65 x 1.0 m on the flat bed).

Export space (x forward, y left, z up). Pure numpy: build(K) returns [(palette cell, verts, faces)] like
rack.lightbar().
"""
import math
import numpy as np

try:
    from .glazing import sweep, _unit, resample
    from .rack import _sheet
except ImportError:                       # loaded as a plain file by the Blender stage
    from glazing import sweep, _unit, resample
    from rack import _sheet


def _tube(P, r, closed=False, step=0.03, seg=12):
    """rack.py's tube made leaner: a ring every 3 cm and 12 sides (the converter caps a mesh at
    65,534 triangles; at 1 cm / 20 sides the full rack came to 123,597)"""
    # owner 11-15: the leg's elbow came out faceted. Rings now every 3 cm on straights but every 4 deg of
    # turn in a bend, and the section is carried round bends without twisting (a rotation-minimising frame;
    # the old per-point x/z reference flipped where a tube ran near vertical)
    P = np.asarray(P, float)
    if closed and np.linalg.norm(P[0] - P[-1]) > 1e-6:
        P = np.vstack([P, P[:1]])
    fine = resample(P, max(8, int(np.sum(np.linalg.norm(np.diff(P, axis=0), axis=1)) / 0.003)))
    keep, last, turn, run = [0], _unit(fine[1] - fine[0]), 0.0, 0.0
    for i in range(1, len(fine) - 1):
        d = _unit(fine[i + 1] - fine[i])
        turn += math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(last, d))))))
        run += np.linalg.norm(fine[i] - fine[i - 1]); last = d
        if turn >= 4.0 or run >= step:
            keep.append(i); turn = run = 0.0
    keep.append(len(fine) - 1)
    P = fine[keep]
    if closed:
        P = P[:-1]
    T = _unit(np.gradient(np.vstack([P[-1:], P, P[:1]]) if closed else P, axis=0))
    if closed:
        T = T[1:-1]
    a = np.array([1.0, 0, 0]) if abs(T[0][0]) < 0.9 else np.array([0, 0, 1.0])
    N = [_unit(a - np.dot(a, T[0]) * T[0])]
    for i in range(1, len(P)):
        n = N[-1] - np.dot(N[-1], T[i]) * T[i]
        N.append(_unit(n))
    N = np.array(N)
    if closed:                                         # spread the leftover twist round the loop
        n_end = N[-1] - np.dot(N[-1], T[0]) * T[0]
        ang = math.atan2(np.dot(np.cross(_unit(n_end), N[0]), T[0]), np.dot(_unit(n_end), N[0]))
        for i in range(len(P)):
            th = ang * i / len(P); t_ = T[i]; n = N[i]
            N[i] = n * math.cos(th) + np.cross(t_, n) * math.sin(th) + t_ * np.dot(t_, n) * (1 - math.cos(th))
    return _out(sweep(P, N, 2 * r, 2 * r, seg=seg, closed=closed))


def seat(end, axis, r, normal=(0, 0, 1.0), extra=0.004):
    """where a tube of radius r, running along axis, ends ON a surface with the given normal at `end`:
    the end pushed past the surface far enough that its whole square-cut rim is buried. Owner 11-15: a
    leaning leg stopped at the plate leaves a wedge of daylight under its high side -- "this tool cannot
    leave gaps". Returns the buried end point."""
    a, n = _unit(np.asarray(axis, float)), _unit(np.asarray(normal, float))
    c = abs(float(np.dot(a, n)))
    tilt = math.sqrt(max(0.0, 1 - c * c)) / max(c, 1e-3)      # tan of the lean off the surface normal
    return np.asarray(end, float) + a * ((r * tilt + extra) / max(c, 1e-3))


def weld_on(p, axis, r, ztop, bead=0.0045, n=24):
    """a fillet weld where a leaning tube passes through a flat top at height ztop: the bead follows the
    true (elliptical) line where the tube meets the plate, sitting on it -- a ring square to the tube would
    float on its high side"""
    a = _unit(np.asarray(axis, float)); ref = np.array([0, 0, 1.0]) if abs(a[2]) < 0.9 else np.array([1.0, 0, 0])
    u = _unit(np.cross(a, ref)); v = np.cross(a, u)
    ring = []
    for q in np.linspace(0, 2 * np.pi, n, endpoint=False):
        rad = u * math.cos(q) + v * math.sin(q)
        q0 = np.asarray(p, float) + rad * (r + bead * 0.6)
        t = (ztop + bead * 0.5 - q0[2]) / a[2]              # along the tube to the plate's top
        ring.append(q0 + a * t)
    return _tube(np.array(ring), bead, closed=True, seg=8)


def fillet(p0, e, p1, rad, n=24):
    """p0 -> e -> p1 with the corner at e rounded to a true arc of radius rad (a bent tube's centre line)"""
    p0, e, p1 = (np.asarray(q, float) for q in (p0, e, p1))
    a, b = _unit(p0 - e), _unit(p1 - e)
    half = math.acos(max(-1.0, min(1.0, float(np.dot(a, b))))) / 2
    d = rad / math.tan(half)
    s0, s1 = e + a * d, e + b * d
    c = e + _unit(a + b) * (rad / math.sin(half))
    v0, v1 = s0 - c, s1 - c
    om = math.acos(max(-1.0, min(1.0, float(np.dot(_unit(v0), _unit(v1))))))
    arc = [c + (math.sin((1 - t) * om) * v0 + math.sin(t * om) * v1) / math.sin(om) for t in np.linspace(0, 1, n)]
    return np.vstack([p0, arc, p1])


def _out(vf):
    """faces wound OUTWARD: glazing.sweep and rack._sheet wind theirs inward (measured 11-15: 0 % of a
    tube's faces point away from its axis), and the game draws only the side a face points to -- the owner
    saw the inside of the tubing"""
    V, F = vf
    return V, [tuple(reversed(f)) for f in F]

# bed 1.79 (owner 11-15, in the garage: the rack cut into the hardtop): at 1.75 the floor tubes' centres sat
# at 1.728, the hardtop's crown; now their undersides clear it by 2.6 cm
# ws 0.66 (owner 11-15, a drone carrier on it in the garage: "spread the front out a bit more on the top rung,
# more spread eagle"): the stock carrier frame is +-0.608 wide, the floor stays 0.55 and the spear leans out over it
DEFAULTS = dict(bed=1.79, lip=0.08, w0=0.55, ws=0.66, ww=0.80, front=0.26, tail=-2.39, tip=0.44, drop=0.17,
                flare=(-0.50, -1.40), kick=(-0.45, -0.70), r=0.019, rc=0.014,
                feet=[[0.04, 1.627], [-0.46, 1.605]], rail_y=0.5,
                # rear legs, owner 11-15 in the garage, in turn: land on the actual bumper, not past its end;
                # bend at tail-lamp height and run straight down parallel to the body's rear corner (drawn on
                # the rear view); NO bracket ("overkill"): a square foot flat on the bumper's top, squared to
                # its edges. Measured: the off-road bumper's end is an angled arm, its top's outer edge from
                # (-2.30, 0.765) to (-2.094, 0.95) at 0.743; the body's rear corner covers the rest of its top
                legs={"top": [-1.88, 0.80], "elbow": [-2.20, 1.025, 1.06]},
                foot={"edge": [[-2.30, 0.765], [-2.094, 0.95]], "at": -2.115, "in": 0.022, "top": 0.743, "size": 0.044})


def shape(K):
    """the plan width, the spear's height and the wing tip height, as functions of x"""
    k = {**DEFAULTS, **K}
    W0, WW, (F0, F1), (R0, R1) = k["w0"], k["ww"], k["flare"], k["kick"]
    rise = (WW - W0) * math.tan(math.radians(18))         # the fins' cant, now only in the spear's kick

    def half_w(x):
        if x >= F0:
            return W0
        if x <= F1:
            return WW
        return W0 + (WW - W0) * (F0 - x) / (F0 - F1)

    def rail_w(x):                                        # the spear's half-width: spread wider than the floor
        WS = k["ws"]
        if x >= F0:
            return WS
        if x <= F1:
            return WW
        return WS + (WW - WS) * (F0 - x) / (F0 - F1)
    k["rail_w"] = rail_w

    def rail_z(x):
        top = k["bed"] + k["lip"]
        if x > k["front"]:     # prow: down at the windshield's rake over its first half, then a LEVEL front
            t = min((x - k["front"]) / ((k["tip"] - k["front"]) * 0.5), 1.0)     # hoop (owner 11-15: the five
            return top - k["drop"] * (1 - math.cos(math.pi * t)) / 2              # running lights on it sit level)
        t = min(max((R0 - x) / (R0 - R1), 0.0), 1.0)
        return top + rise * (1 - math.cos(math.pi * t)) / 2
    return k, half_w, rail_z, k["bed"] + k["lip"] + rise


def chaikin(P, n=3, closed=False):
    P = np.asarray(P, float)
    for _ in range(n):
        Q = []
        rng = range(len(P)) if closed else range(len(P) - 1)
        for i in rng:
            a, b = P[i], P[(i + 1) % len(P)]
            Q += [0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b]
        P = np.array(Q if closed else [P[0]] + Q + [P[-1]])
    return P


def bullet(base, d, r0=0.026, L=0.11, seg=20):
    """a chrome bullet cap: a short barrel then an ogive to a point, along unit d from base"""
    d = _unit(np.asarray(d, float)); ref = np.array([0, 0, 1.0]) if abs(d[2]) < 0.9 else np.array([1.0, 0, 0])
    u = _unit(np.cross(d, ref)); v = np.cross(d, u)
    prof = [(0.0, r0), (0.03, r0)] + [(0.03 + (L - 0.03) * t, r0 * math.sqrt(max(1 - t * t, 0.0)) * (1 - 0.15 * t))
                                      for t in np.linspace(0.1, 1.0, 9)]
    V, F = [], []
    for s, r in prof:
        for q in np.linspace(0, 2 * np.pi, seg, endpoint=False):
            V.append(base + d * s + (u * math.cos(q) + v * math.sin(q)) * r)
    n = len(prof)
    for i in range(n - 1):
        for j in range(seg):
            j2 = (j + 1) % seg
            F.append((i * seg + j, i * seg + j2, (i + 1) * seg + j2, (i + 1) * seg + j))
    F.append(tuple(range(seg))[::-1])
    return np.array(V), F


def lamp(base, d, lens, r0=0.026, L=0.11, seg=20):
    """a bullet as a running light (owner 11-15): chrome barrel, coloured lens over the ogive"""
    V, F = bullet(base, d, r0, L, seg)
    return [("chrome", V, F[:2 * seg] + [F[-1]]), (lens, V, F[2 * seg:-1])]


FRONT_LAMPS = (-50, -25, 0, 25, 50)          # plan angles round the front hoop, degrees
CORNER = 0.06                                # the spear's bend radius at the tail corners


def lights(K):
    """{"front": [(pos, dir)], "rear": [...]}: the lamps' lens tips, export space. Front: five amber
    lamps sitting ON the level front hoop, each on a welded tab, centred over the tube. Rear: a red
    lamp welded to the back of each tail corner, pointing straight back"""
    k, half_w, rail_z, tip_z = shape(K)
    XF, XT, R, W0 = k["front"], k["tip"], k["r"], k["ws"]
    front = []
    for a in FRONT_LAMPS:
        t = math.radians(a)
        x, y = XF + (XT - XF) * math.cos(t), W0 * math.sin(t)
        # owner 11-15 in the garage: the lamps on tabs above the hoop "float freely" -- each now sits IN the
        # hoop, its barrel starting at the tube's centre line and its lens 0.10 ahead of it
        front.append((np.array([x + 0.10, y, rail_z(XT)]), np.array([1.0, 0, 0])))
    rear = [(np.array([k["tail"] - R + 0.004 - 0.11, s * (k["ww"] - CORNER), tip_z]), np.array([-1.0, 0, 0])) for s in (1, -1)]
    return {"front": front, "rear": rear}


def weld(p, axis, r_tube, seg=12, ring=6, bead=0.0045):
    """a weld bead: a small torus round a tube where it meets another"""
    a = _unit(np.asarray(axis, float)); ref = np.array([0, 0, 1.0]) if abs(a[2]) < 0.9 else np.array([1.0, 0, 0])
    u = _unit(np.cross(a, ref)); v = np.cross(a, u); R0 = r_tube + 0.001
    V, F = [], []
    for i in range(seg):
        q = 2 * np.pi * i / seg; rad = u * math.cos(q) + v * math.sin(q)
        for j in range(ring):
            w = 2 * np.pi * j / ring
            V.append(np.asarray(p, float) + rad * (R0 + bead * math.cos(w)) + a * bead * math.sin(w))
    for i in range(seg):
        for j in range(ring):
            i2, j2 = (i + 1) % seg, (j + 1) % ring
            F.append((i * ring + j, i2 * ring + j, i2 * ring + j2, i * ring + j2))
    return np.array(V), F


def lightbar(K, L):
    """the short rack's LED bar, same bar and curve, set higher and further forward over the prow
    (owner 11-15, seen on the full rack in the garage: "up and forward a bit")"""
    try:
        from .rack import lightbar_at
    except ImportError:
        from rack import lightbar_at
    k = {**DEFAULTS, **K}
    zf = k["bed"] - 0.008 - k["rc"]
    parts, pts = lightbar_at(k["front"] + L.get("ahead", 0.04), k["bed"] + k["lip"] + k["r"] + L.get("over", 0.04), k["front"], zf, L)
    return parts, pts


def _box(c, size):
    (cx, cy, cz), (sx, sy, sz) = c, size
    V = np.array([[cx + x * sx / 2, cy + y * sy / 2, cz + z * sz / 2] for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)])
    F = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return V, F


def build(K):
    """owner 11-15 in the garage: "needs to look like human made welds, not slop" -- so every member
    ends ON another (centre to centre), every joint gets a weld bead, nothing is cut off in mid air"""
    k, half_w, rail_z, tip_z = shape(K)
    BED, W0, WW, XF, XB, XT, R, RC = k["bed"], k["w0"], k["ww"], k["front"], k["tail"], k["tip"], k["r"], k["rc"]
    steel, chrome = [], []
    zf = BED - 0.008 - RC                       # floor tubes' centre: slats (8 mm) lie on them, tops at BED
    XE = XB + 0.06                              # the floor's back edge
    top = BED + k["lip"]

    def tail_z(y):                              # the tail bar: level in the middle, up to the wing tips
        t = min(max((abs(y) - 0.30) / (WW - CORNER - 0.30), 0.0), 1.0)    # a long sweep, not a kink at the lamp
        return top + (tip_z - top) * (1 - math.cos(math.pi * t)) / 2

    # the spear: ONE closed tube -- nose hoop, both sides, bent round the tail corners into the tail bar
    xs = np.linspace(XF, XB + CORNER, 120)
    rail_w = k["rail_w"]
    side = [(x, rail_w(x), rail_z(x)) for x in xs]
    corner = [(XB + CORNER - CORNER * math.sin(t), WW - CORNER + CORNER * math.cos(t), tip_z)
              for t in np.linspace(0, math.pi / 2, 9)[1:-1]]
    tail = [(XB, y, tail_z(y)) for y in np.linspace(WW - CORNER, -(WW - CORNER), 41)]
    nose = [(XF + (XT - XF) * math.cos(t), k["ws"] * math.sin(t), rail_z(XF + (XT - XF) * math.cos(t)))
            for t in np.linspace(-math.pi / 2, math.pi / 2, 41)[1:-1]]
    loop = side + corner + tail + [(x, -y, z) for x, y, z in corner[::-1]] + [(x, -y, z) for x, y, z in side[::-1]] + nose
    steel.append(_tube(chaikin(loop, 2, closed=True), R, closed=True))

    lamps, L = [], lights(K)                    # red at the tail corners (also brake lights), amber on the hoop
    for tip, d in L["rear"]:
        lamps += lamp(tip - d * 0.11, d, "red")
    for tip, d in L["front"]:
        base = tip - d * 0.10                   # on the hoop's centre line: the barrel runs out of the tube
        lamps += lamp(base, d, "amber", r0=0.022, L=0.10)
        steel.append(weld(base + d * (R + 0.002), d, 0.022))   # a bead where the barrel leaves the tube

    # the flat floor: a perimeter at the floor, crossbars, lengthwise slats ending on the end bars
    per = ([(XF, y, zf) for y in np.linspace(-W0, W0, 12)] + [(x, half_w(x), zf) for x in np.linspace(XF, XE, 80)][1:] +
           [(XE, y, zf) for y in np.linspace(WW, -WW, 30)][1:] + [(x, -half_w(x), zf) for x in np.linspace(XE, XF, 80)][1:-1])
    floor_loop = chaikin(per, 2, closed=True)
    steel.append(_tube(floor_loop, RC, closed=True))
    bars = list(np.arange(XF - 0.32, XE + 0.1, -0.42))
    for x in bars:
        w = half_w(x) - 0.004
        steel.append(_tube(np.array([(x, y, zf) for y in np.linspace(-w, w, 20)]), RC))
    up = lambda P: np.tile([0, 0, 1.0], (len(P), 1))
    for y in np.linspace(-W0 + 0.08, W0 - 0.08, 7):              # the bed: 7 slats, front bar to back bar
        P = np.array([(x, y, BED - 0.004) for x in np.linspace(XF, XE, 60)])
        steel.append(_out(sweep(P, up(P), 0.045, 0.008, seg=6, closed=False)))
    x0 = next(x for x in bars if half_w(x) - W0 > 0.10)          # the wings: 2 slats each, from a crossbar back
    for s in (1, -1):
        for f in (0.45, 0.85):
            P = np.array([(x, s * (W0 + f * (half_w(x) - W0)), BED - 0.004) for x in np.linspace(x0, XE, 50)])
            steel.append(_out(sweep(P, up(P), 0.04, 0.008, seg=6, closed=False)))

    # posts: two a side, floor edge up to the spear, raked back a touch; welded both ends
    for x in k.get("posts", (-0.15, -1.05)):
        for s in (1, -1):
            p0 = np.array([x + 0.02, s * half_w(x + 0.02), zf]); p1 = np.array([x - 0.02, s * rail_w(x - 0.02), rail_z(x - 0.02)])
            ax = _unit(p1 - p0)
            steel.append(_tube(np.array([p0, p1]), RC))
            steel += [weld(p0 + ax * RC, ax, RC), weld(p1 - ax * R, ax, RC)]

    # prow fairing: a sheet from the front floor bar to the hoop, its edges inside both tubes
    ts = np.linspace(math.pi / 2, -math.pi / 2, 41)
    hi = np.array([(XF + (XT - XF) * math.cos(t) - 0.004, 0.985 * k["ws"] * math.sin(t), rail_z(XF + (XT - XF) * math.cos(t)) - R * 0.6) for t in ts])
    lo = np.array([(XF - 0.004, 0.985 * W0 * math.sin(t), zf) for t in ts])
    steel.append(_sheet(lo, hi))

    # front feet: a short leg from the floor edge down onto a clamp sleeve round the cage rail
    ry = k["rail_y"]
    for x, zr in k["feet"]:
        for s in (1, -1):
            steel.append(_tube(np.array([[x + 0.03, s * ry, zr], [x - 0.03, s * ry, zr]]), 0.029))
            p0 = np.array([x, s * (half_w(x) - 0.004), zf]); p1 = np.array([x, s * ry, zr + 0.029])
            ax = _unit(p1 - p0)
            steel.append(_tube(np.array([p0, seat(p1, ax, RC, normal=(0, 0, 1.0), extra=0.010)]), RC))   # into the clamp
            steel += [weld(p0 + ax * RC, ax, RC), weld(p1, ax, RC)]

    # rear legs: from under the spear, a bend at tail-lamp height, one straight run down beside the body's
    # rear corner, welded to a square foot that sits flat on the bumper end, squared to its edges
    (lx, ly), (ex, ey, ez) = k["legs"]["top"], k["legs"]["elbow"]
    Fo = k["foot"]
    (ax_, ay_), (bx_, by_) = Fo["edge"]
    u = _unit(np.array([bx_ - ax_, by_ - ay_, 0.0])); v = np.array([-u[1], u[0], 0.0])
    v = v if v[1] > 0 else -v                                   # out of the bumper
    t = (Fo["at"] - ax_) / (bx_ - ax_)
    c = np.array([ax_ + t * (bx_ - ax_), ay_ + t * (by_ - ay_), 0.0]) - v * Fo["in"]   # on the top, in from the edge
    h, th = Fo["size"] / 2, 0.008
    plate = [c + u * a + v * b + np.array([0, 0, Fo["top"]]) for a, b in ((-h, -h), (h, -h), (h, h), (-h, h))]
    foot_plate = _prism(plate, [0, 0, 1.0], th)
    fx, fy, fz = c[0], c[1], Fo["top"] + th
    for s in (1, -1):
        V, F = foot_plate
        steel.append((V * [1, s, 1], F if s > 0 else [tuple(reversed(f)) for f in F]))
        p0 = np.array([lx, s * ly, rail_z(lx)]); e = np.array([ex, s * ey, ez]); p1 = np.array([fx, s * fy, fz])
        a1 = _unit(p1 - e)
        path = fillet(p0, e, seat(p1, a1, R), 0.10)  # a real bend, 100 mm centre-line radius; end buried in the foot
        steel.append(_tube(path, R))
        a0 = _unit(path[1] - path[0])
        steel += [weld(p0 + a0 * R, a0, R), weld_on(p1, a1, R, fz)]   # the bead lies ON the foot's top
    if k.get("wing", True):
        ws, wc = wing(k, half_w, rail_z, floor_loop)
        steel += ws; chrome += wc
    return [("steel", v, f) for v, f in steel] + [("chrome", v, f) for v, f in chrome] + lamps


def weld_join(end, a, rA, c, b, rB, bead=0.0045, n=36):
    """the bead where tube A (radius rA, axis a pointing INTO the joint, its centre line ending at `end`)
    meets tube B (radius rB, a straight piece through c along b): traced along the true line where A's
    surface enters B's, so it sits on both tubes all the way round (owner 11-16: "clean up the welds" -- a
    ring square to A floats on one side when the tubes meet at an angle)"""
    a, b = _unit(np.asarray(a, float)), _unit(np.asarray(b, float))
    end, c = np.asarray(end, float), np.asarray(c, float)
    ref = np.array([0, 0, 1.0]) if abs(a[2]) < 0.9 else np.array([1.0, 0, 0])
    u = _unit(np.cross(a, ref)); v = np.cross(a, u)
    ts = np.linspace(-0.25, 0.0, 501)
    ring = []
    for q in np.linspace(0, 2 * np.pi, n, endpoint=False):
        g = end[None, :] + (u * math.cos(q) + v * math.sin(q))[None, :] * rA + ts[:, None] * a[None, :]
        w = g - c
        d = np.linalg.norm(w - (w @ b)[:, None] * b[None, :], axis=1) - rB
        inside = np.nonzero(d <= 0)[0]
        i = inside[0] if len(inside) else int(np.argmin(d))      # first entry into B (or the closest graze)
        ring.append(g[i])
    return _tube(chaikin(np.array(ring), 1, closed=True), bead, closed=True, seg=8)


def wing(k, half_w, rail_z, floor_loop, R2=0.019):
    """owner 11-16, drawn on the side view in three passes: one bent tube a side under the rack, a long narrow
    wing following the car's lines. It leaves the TOP bar (the spear, out on the basket's edge) at x -0.70 and
    comes down in line with the cab's rear slope (~50 deg) to a 10 cm bend at (-0.95, 0.74, 1.635), runs back
    dropping 6 cm and is welded straight onto the rear leg at z 1.57; a back brace runs from that joint up to
    the floor's rear corner. Nothing else: no posts, no truss. The recovery boards ride centred on the bar."""
    R, RC = k["r"], k["rc"]
    rail_w = k["rail_w"]
    W = {**WING, **k.get("wing_at", {})}
    (lx, ly), (ex, ey, ez) = k["legs"]["top"], k["legs"]["elbow"]
    zt = rail_z(lx)
    out, chrome = [], []
    for s in (1, -1):
        X = W["top_x"]
        rt = np.array([X, s * rail_w(X), rail_z(X)])                       # on the spear's centre line
        sp = _unit(np.array([X + 0.01, s * rail_w(X + 0.01), rail_z(X + 0.01)]) -
                   np.array([X - 0.01, s * rail_w(X - 0.01), rail_z(X - 0.01)]))
        fc = np.array(W["corner"]) * [1, s, 1]
        t = (zt - W["leg_z"]) / (zt - ez)
        lp = np.array([lx + (ex - lx) * t, s * (ly + (ey - ly) * t), W["leg_z"]])   # on the leg's centre line
        lg = _unit(np.array([ex - lx, s * (ey - ly), ez - zt]))
        path = fillet(rt, fc, lp, W["bend"])
        out.append(_tube(path, R2))
        out.append(weld_join(rt, _unit(rt - path[1]), R2, rt, sp, R))       # onto the spear
        out.append(weld_join(lp, _unit(lp - path[-2]), R2, lp, lg, R))      # onto the leg
        # the back brace: from the same leg joint to the floor's rear corner (nearest point on the floor loop)
        L = floor_loop * [1, s, 1]
        want = np.array([W["brace_x"], s * half_w(W["brace_x"]), L[0, 2]])
        i = int(np.argmin(np.linalg.norm(L - want, axis=1)))
        br = L[i]
        fl = _unit(L[(i + 1) % len(L)] - L[i - 1])
        out.append(_tube(np.array([lp, br]), R2))
        out.append(weld_join(lp, _unit(lp - br), R2, lp, lg, R))
        out.append(weld_join(br, _unit(br - lp), R2, br, fl, RC))
    return out, chrome


WING = dict(top_x=-0.70, corner=(-0.95, 0.74, 1.635), bend=0.10, leg_z=1.57, brace_x=-2.31,
            board_x=-1.29, pins=0.30, stand=0.0)   # owner 11-16: boards held tight on the bar
# the recovery boards (owner 11-16: "a pair of extraction plates on either side"): the CJ-7's Tripo MAXTRAX
# MKII (real size 1.15 x 0.341 m, 0.099 deep), two nested 5 cm apart, cleats out, centred on the wing's bar
BOARD = dict(length=1.15, width=0.341, depth=0.099, nest=0.05)


def _board_frames(k, rail_z, s):
    """side s: the bar's ends, and for each pin (offset, along-bar plan axis, outward normal, pin base on the
    bar's centre line); plus the boards' frames"""
    W = {**WING, **k.get("wing_at", {})}
    (lx, ly), (ex, ey, ez) = k["legs"]["top"], k["legs"]["elbow"]
    zt = rail_z(lx)
    fc = np.array(W["corner"]) * [1, s, 1]
    t = (zt - W["leg_z"]) / (zt - ez)
    lp = np.array([lx + (ex - lx) * t, s * (ly + (ey - ly) * t), W["leg_z"]])
    bar = _unit(lp - fc)
    hx = _unit(np.array([bar[0], bar[1], 0.0]))
    out_n = np.array([-hx[1], hx[0], 0.0]); out_n = out_n if out_n[1] * s > 0 else -out_n
    u = (W["board_x"] - fc[0]) / (lp[0] - fc[0])
    mid = fc + (lp - fc) * u
    pins = [(o, hx, out_n, mid + bar * (o / max(abs(hx @ bar), 1e-6))) for o in (-W["pins"], W["pins"])]
    boards = []
    for i in range(2):                                   # back face at the origin, cleats along +out_n
        org = mid + out_n * (0.019 + W["stand"] + i * BOARD["nest"])
        cols = np.column_stack([np.cross(hx, -out_n), hx, -out_n])    # model x (width), y (length), z (depth)
        boards.append((org, cols))
    return (fc, lp), pins, boards


def board_pins(K):
    """the boards' mounting hardware, part of the Recovery Boards add-on, not the rack (owner 11-16: "these
    posts should not be on the rack ... detail that would go with whatever we mount in this area"): per pin
    a spacer sleeve welded to the bar, a pin through both boards, a knob"""
    k, half_w, rail_z, tip_z = shape(K)
    W = {**WING, **k.get("wing_at", {})}
    R2 = 0.019
    parts = []
    for s in (1, -1):
        (fc, lp), pins, _ = _board_frames(k, rail_z, s)
        for o, hx, out_n, p in pins:
            tip = R2 + W["stand"] + BOARD["nest"] + BOARD["depth"]
            # owner 11-16: "shorter and blacker" -- a black pin just through the outer board, a low black knob
            parts.append(("steel", *_tube(np.array([p, p + out_n * (tip + 0.008)]), 0.008)))
            parts.append(("steel", *bullet(p + out_n * (tip + 0.004), out_n, r0=0.016, L=0.018)))
    return parts


def boards_place(K):
    """the four boards' frames for the Blender stage: [origin(3) + 3x3 columns flattened]"""
    k, half_w, rail_z, tip_z = shape(K)
    return [list(o) + list(m.T.flatten()) for s in (1, -1) for o, m in _board_frames(k, rail_z, s)[2]]


def _solid(V, F):
    """a closed piece, its faces turned outward whichever way it was wound (signed volume)"""
    V = np.asarray(V, float)
    vol = sum(np.dot(V[f[0]], np.cross(V[f[i]], V[f[i + 1]])) for f in F for i in range(1, len(f) - 1))
    return V, (F if vol > 0 else [tuple(reversed(f)) for f in F])


def _prism(poly, normal, th):
    """a flat plate: polygon (in its plane) extruded th along normal"""
    P = np.asarray(poly, float); n = len(P); d = _unit(np.asarray(normal, float)) * th
    V = np.vstack([P, P + d])
    F = [tuple(range(n))[::-1], tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return _solid(V, F)



def drone_offset(K, carrier_x=(-1.80, 0.85), carrier_y0=1.59, seat=-0.04):
    """the truck socket's offset for a stock drone carrier (the Don 71's mesh span): centred on the bed.
    seat: owner 11-15, cargo carrier on it in the garage, "not completely seated ... their feet float"
    -- the same 4 cm the CJ-7's carrier needed in game (build_cj7_rack_roof_tools DRONE_NUDGE)"""
    k = {**DEFAULTS, **K}
    return ((k["front"] + k["tail"]) / 2 - sum(carrier_x) / 2, k["bed"] - carrier_y0 + seat, 0.0)


def detector_offset(K, det_x=(-0.71, 0.73), det_y0=-0.04, drop=-0.06):
    """the truck socket's offset for the stock metal detector: at the FRONT of the bed (owner 11-15, in
    the garage: "the detector should move to the front ... leave room for gear in the back"), the
    CJ-7's drop (owner-tested 11-15)"""
    k = {**DEFAULTS, **K}
    front_end = k["front"] - 0.02
    return (front_end - det_x[1], k["bed"] - det_y0 + drop, 0.0)


# ---------- gear on the Expedition Rack (owner 11-15: "the tent can fit snugly in the rear of the rack
# with room for spare parts, gas, and batteries up front") ----------
# How the pieces share the rack: the drone carriers, the metal detector and the Cargo Deck share ONE socket
# group (one of them at a time). The deck carries four supply slots up front and the roof-top tent behind
# them; behind the detector, four more supply slots (owner 11-15: detector up front, "room for gear in the
# back"). A drone carrier takes the whole rack: fitting one takes the deck or the detector off, and with
# them everything that needs them.
# The tent: the CJ-7's (the owner's Tripo GLB), uniform-scaled to the most that fits between the wing rails:
# 1.66 x 1.29 m, its rear just inside the tail bar, ~1.5 cm off the rails at its front corners.
TENT = dict(length=1.66, rear=-2.37)
TRACK = dict(w=0.032, h=0.012, ys=(0.45, -0.45), xs=(0.245, -0.235))


def gear_slots(K):
    """the supply slots (export x, y, base z). 0-3: on the Cargo Deck up front. 4-12: the tent's space as nine
    slots of its own, three rows of three (owner 11-15: the tent "takes up 9 slots ... count it as 9 slots for
    people to individually stack"), on the Rear Tie-Downs; its back two rows (7-12) are also the six behind the
    detector (owner: "there should be like, 6 behind the detector")"""
    k = {**DEFAULTS, **K}
    z = k["bed"]
    front = [(0.0, 0.275), (0.0, -0.275), (-0.47, 0.275), (-0.47, -0.275)]
    rear = [(x, y) for x in (-0.98, -1.52, -2.06) for y in (0.47, 0.0, -0.47)]
    return [(x, y, z) for x, y in front + rear]


def deck(K):
    """the Cargo Deck: aluminium tie-down tracks bolted down on the slats -- two across the front slots'
    ends and two along the tent's feet -- each with its row of slots (dark recesses) and end bolts"""
    k = {**DEFAULTS, **K}
    BED, half_w = k["bed"], shape(K)[1]
    w, h = TRACK["w"], TRACK["h"]
    parts = []
    def bar(p0, p1):
        a = _unit(np.asarray(p1, float) - np.asarray(p0, float)); n = np.array([-a[1], a[0], 0.0])
        c0, c1 = np.asarray(p0, float), np.asarray(p1, float)
        poly = [c0 - n * w / 2, c1 - n * w / 2, c1 + n * w / 2, c0 + n * w / 2]
        parts.append(("chrome", *_prism([q + [0, 0, BED] for q in poly], [0, 0, 1.0], h)))
        L = np.linalg.norm(c1 - c0)
        for t in np.arange(0.03, L - 0.02, 0.0381):                     # the track's slots, 1.5 in pitch
            q = c0 + a * t
            parts.append(("steel", *_prism([q + a * sx + n * sy + [0, 0, BED + h + 0.0005] for sx, sy in
                                            ((-0.009, -0.006), (0.009, -0.006), (0.009, 0.006), (-0.009, 0.006))], [0, 0, 1.0], 0.0008)))
        for q in (c0 + a * 0.012, c1 - a * 0.012):                      # end bolts
            parts.append(("steel", *_tube(np.array([q + [0, 0, BED + h], q + [0, 0, BED + h + 0.005]]), 0.007)))
    for x in TRACK["xs"]:
        hw = half_w(x) - 0.03
        bar((x, -hw, 0.0), (x, hw, 0.0))
    for y in TRACK["ys"]:
        bar((TENT["rear"] + 0.04, y, 0.0), (TENT["rear"] + TENT["length"] - 0.04, y, 0.0))
    return parts


def tiedowns(K):
    """the Rear Tie-Downs: the deck's tracks carried on across the tent's space, between the rear slot rows"""
    k = {**DEFAULTS, **K}
    half_w = shape(K)[1]
    saved = TRACK["xs"], TRACK["ys"]
    try:
        TRACK["xs"], TRACK["ys"] = (-0.728, -1.25, -1.79), ()
        return deck(K)
    finally:
        TRACK["xs"], TRACK["ys"] = saved


def tent_place(K):
    """(centre x, base z, length) for the tent: on the deck's tent tracks"""
    k = {**DEFAULTS, **K}
    return TENT["rear"] + TENT["length"] / 2, k["bed"] + TRACK["h"], TENT["length"]


def gear_mesh(r, i, k):
    try:
        from .rack_gear import TAIL
    except ImportError:
        from rack_gear import TAIL
    return f"{r.name}_fullrack_slot_{i + 1}_{TAIL.get(k, k)}"


def blender_data(r, media):
    """the Blender stage's share of the rack's gear: where the deck, the tent and every slot's mesh go"""
    tun = media / "meshes" / "trucks" / "tuning"
    K, out = r.fullrack, {}
    if K.get("deck"):
        out["fullrack_deck_out"] = str(tun / f"{r.name}_fullrack_deck.fbx")
    if K.get("tiedowns"):
        out["fullrack_tiedowns_out"] = str(tun / f"{r.name}_fullrack_tiedowns.fbx")
    if K.get("tent"):
        T = K["tent"]
        out["fullrack_tent"] = {"glb": T["glb"], "faces": T.get("faces", 30000), "material": f"{r.name}_gear_tent",
                                "place": list(tent_place(K)), "out": str(tun / f"{r.name}_fullrack_tent.fbx")}
    if K.get("boards"):
        B = K["boards"]
        out["fullrack_boards"] = {"glb": B["glb"], "faces": B.get("faces", 15000), "material": f"{r.name}_gear_boards",
                                  "length": BOARD["length"], "place": boards_place(K),
                                  "out": str(tun / f"{r.name}_fullrack_boards.fbx")}
    if K.get("deck") and r.rack and r.rack.get("gear"):
        out["fullrack_gear"] = {"slots": [list(s) for s in gear_slots(K)],
                                "out": {f"{i}_{k}": str(tun / f"{gear_mesh(r, i, k)}.fbx")
                                        for i in range(len(gear_slots(K))) for k in r.rack["gear"]["items"]}}
    return out


def convert_gear(r, media):
    """convert the deck, the tent and the slot meshes; each must carry its material or the game draws nothing"""
    from pathlib import Path
    try:
        from . import textures, gates, rack_gear
    except ImportError:
        import textures, gates, rack_gear
    from saber import convert
    tun = media / "meshes" / "trucks" / "tuning"
    K = r.fullrack
    def one(base, xml, must):
        (tun / f"{base}.xml").write_text(xml, encoding="utf-8")
        c = convert.convert(base, "trucks/tuning", game="expeditions")
        if not c["ok"]:
            print("\n".join(convert.interesting(c["log"])) or c["log"][-3000:])
            raise SystemExit(f"converter refused {base} (code {c['code']})")
        if not gates.mesh_has_material(Path(c["output"]).read_bytes(), must):
            raise SystemExit(f"{base} converted with no material: the game would not draw it")
        return Path(c["output"])
    if K.get("deck"):
        r.fullrack_deck_mesh = one(f"{r.name}_fullrack_deck", textures.material_xml(r, addon=True), f"{r.name}_steel")
    if K.get("tiedowns"):
        r.fullrack_tiedowns_mesh = one(f"{r.name}_fullrack_tiedowns", textures.material_xml(r, addon=True), f"{r.name}_steel")
    if K.get("tent"):
        n = f"{r.name}_gear_tent"
        r.fullrack_tent_mesh = one(f"{r.name}_fullrack_tent", f'<CombineXMesh>\n\t<Material Name="{n}" AlbedoMap="trucks/{n}__d.tga" '
                                   f'NormalMap="trucks/{n}__n_d.tga" ShadingMap="trucks/{n}__sh_d.tga" />\n</CombineXMesh>\n', n)
    if K.get("boards"):
        n = f"{r.name}_gear_boards"
        r.fullrack_boards_mesh = one(f"{r.name}_fullrack_boards", f'<CombineXMesh>\n\t<Material Name="{n}" AlbedoMap="trucks/{n}__d.tga" '
                                     f'NormalMap="trucks/{n}__n_d.tga" ShadingMap="trucks/{n}__sh_d.tga" />\n'
                                     f'\t<Material Name="{r.name}_steel" AlbedoMap="trucks/{r.name}_steel__d.tga" '
                                     f'NormalMap="trucks/{r.name}_steel__n_d.tga" />\n</CombineXMesh>\n', n)
    r.fullrack_gear_meshes = {}
    if K.get("deck") and r.rack and r.rack.get("gear"):
        for i in range(len(gear_slots(K))):
            for k in r.rack["gear"]["items"]:
                r.fullrack_gear_meshes[(i, k)] = one(gear_mesh(r, i, k), f"<CombineXMesh>\n{rack_gear.material_rows(r, k)}</CombineXMesh>\n",
                                                     rack_gear.material(r, k))
        print(f"converted: {len(r.fullrack_gear_meshes)} full-rack gear meshes")


def gear_addons(r, c, deck_sock):
    """(sockets, files) for the deck, the tent and the eight slots. The deck sits in the drone/detector group
    (deck_sock); the front slots and the tent need the deck; the rear slots need the detector"""
    try:
        from .rack_gear import KINDS, CUSTOMIZABLE
    except ImportError:
        from rack_gear import KINDS, CUSTOMIZABLE
    K, files, block = r.fullrack, {}, ""
    sock_line = lambda n: f'\t\t<AddonSockets>\n\t\t\t<Socket Names="{n}" Offset="(0; 0; 0)" ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n'
    def plain(key, mesh, frame, bone, price, mass, ui, desc, need, sock, data=""):
        return f"""<TruckAddon>
{data}	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{mesh}" MeshFrame="{frame}">
		<Body Collisions="None" ImpactType="Truck" Mass="{mass}" ModelFrame="{bone}">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="roof"
		Category="top"
		IsCustomizable="false"
		Price="{price}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{desc}" UiIcon30x30="" UiIcon40x40="" UiName="{ui}" />
		<RequiredAddon Types="{need}" />
		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
""".encode("utf-8")
    D = K["deck"]
    files[f"classes/trucks/{r.name}_tuning/{r.name}_fullrack_deck.xml"] = plain(
        "deck", f"{r.name}_fullrack_deck", "frdeck_01", "BoneFrDeck_cdt", D.get("price", 400), D.get("mass", 12),
        D["name"], D["desc"], f"{r.name}_fullrack", deck_sock)
    files[f"prebuild/meshes/trucks_tuning_{r.name}_fullrack_deck"] = r.fullrack_deck_mesh.read_bytes()
    rear_socks = []                                      # the tent and the Rear Tie-Downs: one or the other
    if K.get("tiedowns"):
        Td, tds = K["tiedowns"], f"{c}FullRackTieDowns"
        rear_socks.append(tds)
        files[f"classes/trucks/{r.name}_tuning/{r.name}_fullrack_tiedowns.xml"] = plain(
            "tiedowns", f"{r.name}_fullrack_tiedowns", "frtie_01", "BoneFrTie_cdt", Td.get("price", 200), Td.get("mass", 6),
            Td["name"], Td["desc"], f"{r.name}_fullrack_deck", tds)
        files[f"prebuild/meshes/trucks_tuning_{r.name}_fullrack_tiedowns"] = r.fullrack_tiedowns_mesh.read_bytes()
    if K.get("tent"):
        rear_socks.append(f"{c}FullRackTent")
    if rear_socks:
        block += ("\t\t<AddonSockets>\n" + "".join(f'\t\t\t<Socket Names="{n}" Offset="(0; 0; 0)" ParentFrame="ChassisBone_cdt" />\n'
                                                    for n in rear_socks) + "\t\t</AddonSockets>\n")
    if K.get("tent"):
        T, ts = K["tent"], f"{c}FullRackTent"
        cap = "".join(f' {a}="{v}"' for a, v in T.get("capacity", {}).items())
        files[f"classes/trucks/{r.name}_tuning/{r.name}_fullrack_tent.xml"] = plain(
            "tent", f"{r.name}_fullrack_tent", "frtent_01", "BoneFrTent_cdt", T.get("price", 2500), T.get("mass", 70),
            T["name"], T["desc"], f"{r.name}_fullrack_deck", ts, f"\t<TruckData{cap} />\n" if cap else "")
        files[f"prebuild/meshes/trucks_tuning_{r.name}_fullrack_tent"] = r.fullrack_tent_mesh.read_bytes()
    if K.get("boards"):                                  # on the wing's pins: needs only the rack
        B, bs = K["boards"], f"{c}FullRackBoards"
        block += sock_line(bs)
        files[f"classes/trucks/{r.name}_tuning/{r.name}_fullrack_boards.xml"] = plain(
            "boards", f"{r.name}_fullrack_boards", "frboards_01", "BoneFrBoards_cdt", B.get("price", 600), B.get("mass", 16),
            B["name"], B["desc"], f"{r.name}_fullrack", bs)
        files[f"prebuild/meshes/trucks_tuning_{r.name}_fullrack_boards"] = r.fullrack_boards_mesh.read_bytes()
    G = r.rack["gear"]["items"] if r.rack and r.rack.get("gear") else {}
    for i in range(len(gear_slots(K)) if G else 0):
        sock = f"{c}FullRackSlot{i + 1}"
        block += sock_line(sock)
        need = (f"{r.name}_fullrack_deck" if i < 4 else f"{r.name}_fullrack_tiedowns" if i < 7
                else f"{r.name}_fullrack_tiedowns, {r.name}_fullrack_metal_detector")   # any one of them
        for k, it in G.items():
            attr, hide, ui = KINDS[k]
            m, fr = gear_mesh(r, i, k), f"frgear_{k}_{i + 1}"
            custom = '\n\t\tIsCustomizable="true"' if k in CUSTOMIZABLE else ""
            files[f"classes/trucks/{r.name}_tuning/{m}.xml"] = f"""<TruckAddon>
	<TruckData {attr}="{it["capacity"]}" />
	<{hide}>
		<Mesh Frame="{fr}" HideThreshold="0.0" />
	</{hide}>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{m}" MeshFrame="{fr}">
		<Body Collisions="None" ImpactType="Truck" Mass="{it.get("mass", 15)}" ModelFrame="BoneFrSlot{i + 1}_cdt">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="supplies_roof"
		Category="top"
		IsConsumable="true"{custom}
		Price="{it.get("price", 200)}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="UI_TUNING_ROOFRACK_{ui}_DESC" UiIcon30x30="" UiIcon40x40="" UiName="UI_TUNING_ROOFRACK_{ui}_NAME" />
		<RequiredAddon Types="{need}" />
		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
""".encode("utf-8")
            files[f"prebuild/meshes/trucks_tuning_{m}"] = r.fullrack_gear_meshes[(i, k)].read_bytes()
    return block, files


# ---------- game side (build.pack) ----------
_DLC = "[media]/_dlc/EXP_DLC_0{}/classes/trucks/addons/{}.xml"
_DRONE = "on its own carrier frame, riding the full-size expedition rack. Takes the whole rack."
TOOLS = {   # our class suffix: (stock class, UI name, UI desc, kind)
    "fullrack_metal_detector": ("[media]/classes/trucks/addons/addon_detector.xml", "Metal Detector (Full Rack)",
                                "The metal detector on the full-size expedition rack. It takes the whole rack.", "detector"),
    "fullrack_drone_cargo": (_DLC.format(6, "drone_scout_carrier_don_71"), "Cargo Drone Carrier",
                             f"A cargo drone {_DRONE} Needs the cargo drone DLC.", "drone"),
    "fullrack_drone_scout": (_DLC.format(7, "scout_drone_scout_carrier_don_71"), "Scout Drone Carrier",
                             f"A scout drone {_DRONE} Needs the drone DLC.", "drone"),
    "fullrack_drone_anchor": (_DLC.format(7, "anchor_drone_scout_carrier_don_71"), "Anchor Drone Carrier",
                              f"An anchor drone {_DRONE} Needs the drone DLC.", "drone"),
}


def _stock(path):
    import zipfile
    from pathlib import Path
    from saber import gamepaths
    z = zipfile.ZipFile(Path(gamepaths.game_dir("expeditions")) / "preload/paks/client/initial.pak")
    return z.read(path).decode("utf-8")


def tool_class(r, key, sock):
    """a stock detector or drone carrier, changed in four places only (as the CJ-7's, owner-tested 11-15):
    RequiredAddon -> our full rack, InstallSocket -> our socket (the truck's socket carries the offset:
    the game ignores the addon's own), UiName, UiDesc"""
    import re
    src, ui, desc, _kind = TOOLS[key]
    t = _stock(src)
    t, n1 = re.subn(r"<InstallSocket\b[^>]*/>", f'<InstallSocket Type="{sock}" />', t)
    t = re.sub(r"[ \t]*<RequiredAddon\b[^>]*/>\r?\n", "", t)
    t, n2 = re.subn(r"([ \t]*)(<InstallSocket\b)", rf'\1<RequiredAddon Types="{r.name}_fullrack" />\n\1\2', t, count=1)
    t, n3 = re.subn(r'UiName="[^"]*"', f'UiName="{ui}"', t)
    t, n4 = re.subn(r'UiDesc="[^"]*"', f'UiDesc="{desc}"', t)
    if (n1, n2, n3, n4) != (1, 1, 1, 1):
        raise SystemExit(f"{key}: unexpected stock class shape {(n1, n2, n3, n4)}")
    return t


def addons(r):
    """(sockets, files): the full rack in the short rack's own socket (one rack or the other), and one
    socket group for the detector and the drone carriers (one item at a time on it)"""
    try:
        from .gear import camel
    except ImportError:
        from gear import camel
    K = r.fullrack
    c = camel(r.name)
    need = f'\t\t<RequiredAddon Types="{r.name}_cage" />\n' if r.cage and r.cage.get("addon") else ""
    f3 = lambda v: f"{v:.3f}"
    pos = lambda p: f"({f3(p[0])}; {f3(p[2])}; {f3(p[1])})"      # export (x, left, up) -> engine (x; up; side)
    L = lights(K)
    amber = "".join(f'\t\t\t<Flare _template="IgnitionSignalOrange" Dir="(1; 0; 0)" Size="0.18" Pos="{pos(p + d * 0.01)}" />\n'
                    for p, d in L["front"])
    red = "".join(f'\t\t\t<Flare _template="IgnitionSignalRed" Dir="(-1; 0; 0)" Pos="{pos(p + d * 0.01)}" />\n' for p, d in L["rear"])
    stop = "".join(f'\t\t\t<Flare _template="StopSignal" Color="g(255; 0; 0) x 1.5" Size="0.3" DirAngle="180" Pos="{pos(p + d * 0.01)}" />\n'
                   for p, d in L["rear"])
    rack = f"""<_templates Include="trucks" />

<TruckAddon>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{r.name}_fullrack" MeshFrame="fullrack_01">
		<Body ImpactType="Truck" Mass="{K.get("mass", 70)}" ModelFrame="BoneFullrack_cdt">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<ModelAttachments>
		<Ignition>
{amber}{red}		</Ignition>
		<StopSignals>
{stop}		</StopSignals>
	</ModelAttachments>
	<GameData
		CameraPreset="roof"
		Category="top"
		IsCustomizable="false"
		Price="{K["price"]}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{K["desc"]}" UiIcon30x30="" UiIcon40x40="" UiName="{K["name"]}" />
{need}		<InstallSocket Type="{c}Roofrack" />
	</GameData>
</TruckAddon>
"""
    files = {f"classes/trucks/{r.name}_tuning/{r.name}_fullrack.xml": rack.encode("utf-8"),
             f"prebuild/meshes/trucks_tuning_{r.name}_fullrack": r.fullrack_mesh.read_bytes()}
    if K.get("lightbar") is not None:                 # the LED bar, over the prow: same socket as the short rack's
        from .gear import light_bar
        LB = {"name": "LED Light Bar (Expedition Rack)", "desc": "The 40-inch LED bar, set over the expedition rack's prow.",
              **K["lightbar"]}
        _b, lb_files = light_bar(r, LB, lightbar(K, LB)[1], r.fullrack_lightbar_mesh, key="fullrack_lightbar",
                                 needs="fullrack", frame="frlightbar_01", bone="BoneFrLightbar_cdt")
        files.update(lb_files)
    socks = {"detector": (f"{c}FullRackDetector", detector_offset(K)), "drone": (f"{c}FullRackDrone", drone_offset(K))}
    if K.get("deck"):                                  # the Cargo Deck: one more choice in the same group
        socks["deck"] = (f"{c}FullRackDeck", (0.0, 0.0, 0.0))
    block = "\t\t<AddonSockets>\n" + "".join(
        f'\t\t\t<Socket Names="{n}" Offset="({f3(o[0])}; {f3(o[1])}; {f3(o[2])})" ParentFrame="ChassisBone_cdt" />\n'
        for n, o in socks.values()) + "\t\t</AddonSockets>\n"
    for key, (_s, _u, _d, kind) in TOOLS.items():
        files[f"classes/trucks/{r.name}_tuning/{r.name}_{key}.xml"] = tool_class(r, key, socks[kind][0]).encode("utf-8")
    if K.get("deck"):
        g_block, g_files = gear_addons(r, c, socks["deck"][0])
        block += g_block
        files.update(g_files)
    return block, files
