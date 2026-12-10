"""Tube fenders, built the CJ-7 front flare's way (owner 11-15): two tube rails with a flat sheet between,
and a double-angled leg at each end (swept back in plan, raked down to its mount).

Each fender follows ONE side profile, which both rails share. The inner rail runs just off the body's side
skin; the outer rail stands `reach` further out, more over the haunch (`haunch`). Where the legs come down,
the outer rail swings in to meet the inner one, so the two end on the mount together and nothing ends in
the air. The sheet spans between them, flat across.

Engine axes: x forward, y up, z left. Pure numpy; returns [(cell, verts, faces)] for the left side and its mirror.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.spatial import cKDTree

from ... import fullrack as fr


def profile(ctrl, n=160):
    """a smooth side-view path through the control points (x, y), evenly resampled"""
    P = fr.chaikin(np.asarray(ctrl, float), 4)
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    s = np.linspace(0, seg[-1], n)
    return np.c_[np.interp(s, seg, P[:, 0]), np.interp(s, seg, P[:, 1])], s / seg[-1]


class Skin:
    """how far out the body's side is at (x, y): the outermost skin point near there"""
    def __init__(self, skin):
        L = skin[skin[:, 2] > 0.3]
        self.P, self.t = L, cKDTree(L[:, :2])

    def z(self, x, y, rad=0.04):
        i = self.t.query_ball_point([x, y], rad)
        return float(self.P[i, 2].max()) if i else 0.0


def flat_path(poly, off, rad=0.08, n=220):
    """a FLAT fender's line (owner 11-15: "flat fender appeal"): the opening's open side (front leg, flat top,
    rear leg; poly = the opening as flat_wells.py cuts it, engine (x, y)) pushed `off` outward, its corners
    filleted to `rad`, evenly resampled. Returns (xy, u, outward normals)."""
    P = np.asarray(poly, float)
    c = P.mean(axis=0)
    pts = P[1:-1]
    lines = []
    for a, b_ in zip(pts[:-1], pts[1:]):
        d = (b_ - a) / np.linalg.norm(b_ - a)
        nrm = np.array([d[1], -d[0]])
        if np.dot((a + b_) / 2 - c, nrm) < 0:
            nrm = -nrm
        lines.append((a + nrm * off, d, nrm))
    corners = [lines[0][0]]
    for (p1, d1, _), (p2, d2, _) in zip(lines[:-1], lines[1:]):
        A = np.array([d1, -d2]).T
        s = np.linalg.solve(A, p2 - p1)[0]
        corners.append(p1 + d1 * s)
    corners.append(lines[-1][0] + lines[-1][1] * np.dot(pts[-1] - pts[-2], lines[-1][1]))
    out = [corners[0]]
    for i in range(1, len(corners) - 1):                      # a round bend of radius rad at each corner
        a, k, b_ = corners[i - 1], corners[i], corners[i + 1]
        u1, u2 = (a - k) / np.linalg.norm(a - k), (b_ - k) / np.linalg.norm(b_ - k)
        th = math.acos(np.clip(np.dot(u1, u2), -1, 1))
        tdist = rad / math.tan(th / 2)
        p0, p1 = k + u1 * tdist, k + u2 * tdist
        bis = (u1 + u2) / np.linalg.norm(u1 + u2)
        ctr = k + bis * rad / math.sin(th / 2)
        a0, a1 = math.atan2(*(p0 - ctr)[::-1]), math.atan2(*(p1 - ctr)[::-1])
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        out += [ctr + rad * np.array([math.cos(a0 + da * j / 10), math.sin(a0 + da * j / 10)]) for j in range(11)]
    out.append(corners[-1])
    Q = np.array(out)
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]
    s = np.linspace(0, seg[-1], n)
    xy = np.c_[np.interp(s, seg, Q[:, 0]), np.interp(s, seg, Q[:, 1])]
    tg = np.gradient(xy, axis=0); tg /= np.linalg.norm(tg, axis=1)[:, None]
    nr = np.c_[tg[:, 1], -tg[:, 0]]
    nr *= np.where(np.einsum("ij,ij->i", xy - c, nr) < 0, -1, 1)[:, None]
    return xy, s / seg[-1], nr


def ball(c, rad, seg=20, rings=12):
    """a ball end, as the CJ-7 flares' (build_cj7_front_flares.ball)"""
    V, F = [], []
    for i in range(rings + 1):
        th = math.pi * i / rings
        for j in range(seg):
            ph = 2 * math.pi * j / seg
            V.append(np.asarray(c, float) + rad * np.array([math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)]))
    for i in range(rings):
        for j in range(seg):
            j2 = (j + 1) % seg
            F.append((i * seg + j, i * seg + j2, (i + 1) * seg + j2, (i + 1) * seg + j))
    return np.array(V), F


def rail_path(pts, rad=0.05, n=240):
    """the owner's drawn line through pts (engine x, y), its corners rounded to rad, evenly resampled;
    returns (xy, u, normals pointing away from the wheel)"""
    P = np.asarray(pts, float)
    out = [P[0]]
    for i in range(1, len(P) - 1):
        a, k, b_ = P[i - 1], P[i], P[i + 1]
        u1, u2 = (a - k) / np.linalg.norm(a - k), (b_ - k) / np.linalg.norm(b_ - k)
        th = math.acos(np.clip(np.dot(u1, u2), -1, 1))
        if th > math.pi - 1e-3:
            out.append(k); continue
        rr = min(rad, 0.45 * min(np.linalg.norm(a - k), np.linalg.norm(b_ - k)) * math.tan(th / 2))
        tdist = rr / math.tan(th / 2)
        p0, p1 = k + u1 * tdist, k + u2 * tdist
        bis = (u1 + u2) / np.linalg.norm(u1 + u2)
        ctr = k + bis * rr / math.sin(th / 2)
        a0, a1 = math.atan2(*(p0 - ctr)[::-1]), math.atan2(*(p1 - ctr)[::-1])
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        out += [ctr + rr * np.array([math.cos(a0 + da * j / 8), math.sin(a0 + da * j / 8)]) for j in range(9)]
    out.append(P[-1])
    Q = np.array(out)
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]
    s = np.linspace(0, seg[-1], n)
    xy = np.c_[np.interp(s, seg, Q[:, 0]), np.interp(s, seg, Q[:, 1])]
    tg = np.gradient(xy, axis=0); tg /= np.linalg.norm(tg, axis=1)[:, None]
    nr = np.c_[-tg[:, 1], tg[:, 0]]                            # left of travel; lines run front to back over the wheel,
    hub = np.array([xy[:, 0].mean(), xy[:, 1].min() - 0.3])    # so "away from the wheel" = away from a point below
    nr *= np.where(np.einsum("ij,ij->i", xy - hub, nr) < 0, -1, 1)[:, None]
    return xy, s / seg[-1], nr


def reach_fn(stops):
    """how far the outer rail stands out from the inner, along the line: [(u, reach), ...] interpolated"""
    us, rs = zip(*stops)
    return lambda u: np.interp(u, us, rs)


def opening(pts, inset, rad=0.05, below=0.55, caps=((1.85, 1.04),), clear=None):
    """the body cut for a drawn rail line: the line moved `inset` toward the wheel, closed down past the body's bottom.
    caps: (x from, y at most): the cut never climbs into these (the headlamp buckets start at x 1.864, y 1.056: the
    tube follows the owner's line past them, the body cut stays under them)"""
    xy, _u, nr = rail_path(pts, rad, n=120)
    e = xy - nr * inset
    for x0, ymax in caps:
        e[:, 1] = np.where(e[:, 0] >= x0, np.minimum(e[:, 1], ymax), e[:, 1])
    if clear is not None:                       # owner 11-15 20:26: the flare SITS ON the fender ("only a centimeter
        (cx, cy), R = clear                     # through"); the body is cut only where the tyre needs room, never
        d = e - [cx, cy]                        # out to the flare's line (that opened a dark box behind the wheel)
        n = np.linalg.norm(d, axis=1)
        e = np.where((n > R)[:, None], np.c_[cx, cy] + d * (R / n)[:, None], e)
    return [(float(e[0, 0]), below)] + [tuple(map(float, p)) for p in e] + [(float(e[-1, 0]), below)]


def fender(ctrl, skin: Skin, r=0.019, reach=0.13, haunch=0.0, leg=0.14, gap=0.012, end_z=None, path=None,
           legs=(True, True), floor=0.86):
    """one fender, left side: (inner rail, outer rail, sheet) as point paths in engine space.
    leg: the length at each end over which the outer rail swings in to the inner one (the double angle).
    path: a ready (xy, u) line (flat fenders) instead of control points."""
    xy, u = path if path is not None else profile(ctrl)
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    total = L[-1]
    zin = np.array([max(skin.z(x, y) + r + gap, floor) for x, y in xy])     # gap -0.01: 1 cm into the fender (owner 11-15)
    zin = np.convolve(np.pad(zin, 6, mode="edge"), np.ones(13) / 13, "valid")     # smooth: no skin bumps in the rail
    if end_z is not None:                                      # the last end lands ON another tube (a rack leg):
        k = np.clip((L - (total - 2 * leg)) / (2 * leg), 0, 1)  # ease the rail out to that tube's centre
        zin = zin + (end_z - zin) * (1 - np.cos(np.pi * k)) / 2
    # the outer rail: full reach between the legs, swinging in over each leg (a smooth ease), more over the haunch
    lo = L / leg if legs[0] else np.ones_like(L)               # an end without a leg (a post holds it out) keeps full reach
    hi = (total - L) / leg if legs[1] else np.ones_like(L)
    ease = np.clip(np.minimum(lo, hi), 0, 1)
    ease = np.sin(ease * np.pi / 2)                            # the bottoms ARC in to the body (owner 11-15), no kink
    mid = np.sin(np.pi * u) ** 2                              # 0 at the ends, 1 at the middle
    reach = reach(u) if callable(reach) else reach
    zout = zin + ease * (reach + haunch * mid)
    inner = np.c_[xy, zin]
    outer = np.c_[xy, zout]
    return inner, outer


def sheet(inner, outer, t=0.004, normals=None):
    """the flat sheet: a strip from rail to rail, lying on the two tubes' crowns (on the outward side: over the
    top it's up, down the raked legs it's along the leg's outward normal)"""
    V, F = [], []
    n = len(inner)
    N = np.tile([0.0, 1.0], (n, 1)) if normals is None else normals
    for k, dz in enumerate((0.0, -t)):
        for (a, b), q in zip(zip(inner, outer), N):
            o = np.array([q[0], q[1], 0.0]) * (0.017 + dz)
            V += [a + o, b + o]
    for k in range(2):
        o = k * 2 * n
        for i in range(n - 1):
            q = (o + 2 * i, o + 2 * i + 1, o + 2 * i + 3, o + 2 * i + 2)
            F.append(q if k == 0 else q[::-1])
    return np.array(V), F


def build(option: dict, skin: Skin, r=0.019):
    parts = []
    for key in ("front", "rear"):
        ctrl, on_tube = option.get(key), option.get(f"{key}_end_on")
        nrm = None
        post = False
        if option.get("kind") == "flat":                 # the line follows the cut opening
            xy, u, nrm = flat_path(option["openings"][key[0].upper()], r + 0.012, option.get("corner", 0.08))
            inner, outer = fender(None, skin, r=r, reach=option.get("reach", 0.15), path=(xy, u))
        elif option.get("kind") == "lines":              # the owner's own drawn rail lines (11-15)
            ln = option["lines"][key]
            xy, u, nrm = rail_path(ln["pts"], option.get("corner", 0.05))
            post = ln.get("post", False)
            inner, outer = fender(None, skin, r=r, reach=reach_fn(ln["reach"]), path=(xy, u), leg=ln.get("leg", 0.10),
                                  legs=(not post, True))
        else:
            inner, outer = fender(ctrl, skin, r=r, reach=option.get("reach", 0.13), haunch=option.get("haunch", 0.0),
                                  end_z=on_tube[2] if on_tube else None)
        for s in (1, -1):
            m = np.array([1, 1, s])
            parts.append(("steel", *fr._tube(inner * m, r)))
            parts.append(("steel", *fr._tube(outer * m, r)))
            V, F = sheet(inner * m, outer * m, normals=nrm)
            if s < 0:
                F = [f[::-1] for f in F]
            parts.append(("sheet", V, F))
            if post:                                     # the front post: straight out from the body to the outer rail's start
                parts.append(("steel", *fr._tube(np.array([inner[0], outer[0]]) * m, r)))
                parts.append(("steel", *ball(outer[0] * m, r * 1.35)))   # a ball on the outer rail's open front end (owner 11-15)
                parts.append(("steel", *fr._box(inner[0] * m - [0, 0, s * 0.006], (0.06, 0.06, 0.012))))
            ends = ([] if post else [inner[0]]) + ([] if on_tube else [inner[-1]])
            for p in ends:                               # a foot plate under each leg's end (not one welded to a tube)
                parts.append(("steel", *fr._box(p * m - [0, r + 0.006, 0], (0.10, 0.012, 0.08))))
            if on_tube:                                  # the weld bead where it meets the rack leg
                ax = fr._unit(inner[-1] - inner[-4])
                parts.append(("steel", *fr.weld(inner[-1] * m - ax * m * 0.019, ax * m, r)))
    return parts


# ---- the owner's lines (11-15 19:38, drawn on his garage shot, then in words) ----
# FRONT (owner's marked-up side render 11-15 20:01, read against the vent; 20:11 "that front post is too far
# forward": moved back under the headlamp bucket's rear edge (x 1.864), so the opening and its well stay behind the
# grille (back at x 1.918) and nothing shows beside it): a 3 in post just under the headlamp;
# a steep ~75 deg rise of ~4 in; a gradual slope to a peak AHEAD of the vent (x 1.18); down PARALLEL to the vent's
# front edge (45 deg, in front of it); then a steeper 67 deg drop onto the slider.
# (earlier reading, superseded:) a 3 in post out from the body just under the headlamp cowl (rim bottom 1.049 at x 1.997); a SHORT STEEP
# rise, 80 deg for ~1.5 in (owner 11-15 19:51: "you got my angles switched"); ONE gradual straight slope to the side
# vent's front corner (vent x 0.61..1.02, y 1.16..1.25, its
# front edge leaning 47 deg); down that vent angle 10 cm; then the rock slider's end angle (55 deg, its plate cut
# (0.875, 0.74) -> (0.80, 0.635)) down onto the slider. Flat sheet 3 in out at the front, 6 in from the peak to
# the final slope (owner: "to prevent the mud slinging into the cab").
# REAR: as drawn: steep up from the slider's rear end, a long gentle crown, then down steeper to the rear quarter,
# ending 8 cm ahead of the full rack's rear leg. 6 in, "with the bottoms arcing in to the body" (owner 11-15).
# Heights are lifted where needed to clear the biggest tyre the truck offers (39 in, r 0.495) at full compression.
IN = 0.0254
OWNER_LINES = {
    "front": {"pts": [(1.88, 1.02), (1.855, 1.12), (1.18, 1.245), (0.90, 0.965), (0.807, 0.745)],
              "post": True, "reach": [(0.0, 3 * IN), (0.069, 3 * IN), (0.552, 6 * IN), (1.0, 6 * IN)], "leg": 0.16},
    "rear": {"pts": [(-0.625, 0.785), (-0.84, 1.14), (-1.415, 1.14), (-1.70, 0.94), (-1.78, 0.75)],
             "reach": [(0.0, 6 * IN), (1.0, 6 * IN)], "leg": 0.16},
}
OWNER = {"kind": "lines", "lines": OWNER_LINES, "corner": 0.05, "hug": True}     # hug: owner 11-16, the inner rail fits the body

# ---- the three line options (owner 11-15: "dramatic and well designed", a crouching panther) ----
# Mounts measured on the survey: front bumper wing top (2.01, 0.87); rocker plate ends (0.80 / -0.60, 0.76);
# the body's rear quarter (-1.92, 0.86), 14 cm clear ahead of the full rack's rear leg (which owns the bumper
# end). Peaks sit ahead of each axle (front 1.436, rear -1.21); trailing sides long.
# C's rear tail rises toward the fin and ends ON the full rack's rear leg (fullrack DEFAULTS legs: top
# (-1.88, 1.91, 0.80) -> foot (-2.08, 0.755, 0.96)); at y 1.22 the leg's centre is (-1.998, 1.22, 0.895).
RACK_LEG_AT_122 = (-1.998, 1.22, 0.895)
OPTIONS = {
    "A_swept_dart": {
        "front": [(2.01, 0.87), (2.02, 1.02), (1.86, 1.22), (1.56, 1.28), (1.22, 1.25), (0.98, 1.06), (0.80, 0.76)],
        "rear": [(-0.60, 0.76), (-0.60, 1.00), (-0.90, 1.22), (-1.14, 1.28), (-1.50, 1.24), (-1.80, 1.08), (-1.92, 0.86)],
        "reach": 0.13, "haunch": 0.0},
    "B_crouching_haunch": {
        "front": [(2.01, 0.87), (2.06, 1.04), (1.90, 1.27), (1.60, 1.35), (1.30, 1.31), (1.06, 1.15), (0.92, 0.96), (0.80, 0.76)],
        "rear": [(-0.60, 0.76), (-0.60, 1.04), (-0.88, 1.29), (-1.10, 1.36), (-1.44, 1.30), (-1.74, 1.16), (-1.88, 1.02), (-1.92, 0.86)],
        "reach": 0.13, "haunch": 0.05},
    "C_full_wing": {
        "front": [(2.01, 0.87), (2.08, 1.06), (1.92, 1.30), (1.62, 1.38), (1.30, 1.33), (1.04, 1.16), (0.90, 0.96), (0.80, 0.76)],
        "rear": [(-0.60, 0.76), (-0.60, 1.06), (-0.88, 1.32), (-1.10, 1.39), (-1.50, 1.36), (-1.80, 1.31), RACK_LEG_AT_122[:2]],
        "rear_end_on": RACK_LEG_AT_122, "needs": "fullrack",
        "reach": 0.14, "haunch": 0.07},
}
