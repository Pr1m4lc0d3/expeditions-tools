"""A roll cage as clean round tube, from measured centre lines.

The generated Thunderbird's cage came as two side hoops whose front cross bar stopped short
in the middle, fused into the body with the window frames (owner 11-07: "a single whole").
It is rebuilt as one continuous tube, floor to floor: left rear leg, along the top, across
the front, back along the right side and down; the two front legs join it at the corners.
Bends are rounded with a fixed radius, as a bent tube is.

Points are given for the +y side, from the floor up and forward; the -y side is the mirror.
Pure numpy: returns (verts, faces) like glazing.py.
"""
import numpy as np

try:
    from .glazing import sweep, _unit
except ImportError:                       # loaded as a plain file by the Blender stage
    from glazing import sweep, _unit


def fillet(points, radius, steps=12):
    """the polyline with each inside corner rounded to radius (shrunk where segments are short)"""
    P = np.asarray(points, float)
    out = [P[0]]
    for i in range(1, len(P) - 1):
        a, b = _unit(P[i - 1] - P[i]), _unit(P[i + 1] - P[i])
        ang = np.arccos(np.clip(a @ b, -1, 1))
        if ang > np.pi - 1e-3:
            out.append(P[i]); continue
        d = min(radius / np.tan(ang / 2), 0.45 * np.linalg.norm(P[i - 1] - P[i]), 0.45 * np.linalg.norm(P[i + 1] - P[i]))
        p0, p1 = P[i] + a * d, P[i] + b * d
        for t in np.linspace(0, 1, steps):             # quadratic Bezier: tangent to both legs
            out.append((1 - t) ** 2 * p0 + 2 * (1 - t) * t * P[i] + t ** 2 * p1)
    out.append(P[-1])
    return np.array(out)


def tube(points, r, bend, seg=24):
    path = fillet(points, bend)
    t = np.gradient(path, axis=0)
    ref = np.where(np.abs(_unit(t)[:, 2:3]) > 0.9, [1.0, 0, 0], [0, 0, 1.0])
    return _out(sweep(path, ref, 2 * r, 2 * r, seg=seg, closed=False))


def _out(vf):
    """faces wound OUTWARD: glazing.sweep winds a tube's faces toward its axis (measured 11-15: 0 % out),
    and the game draws only the side a face points to -- the owner saw the inside of the tubing"""
    V, F = vf
    return V, [tuple(reversed(f)) for f in F]


def mirror_path(half):
    P = np.asarray(half, float).copy(); P[:, 1] *= -1
    return P


def build(side, cross, front_leg, r, bend, bars=()):
    """side: +y hoop from the rear foot up, along the top, to the front corner;
    cross: from the +y front corner to the centre line; front_leg: corner down to its foot;
    bars: more cross bars, each given from its +y end to the centre line and mirrored whole"""
    S, C = np.asarray(side, float), np.asarray(cross, float)
    loop = np.vstack([S, C[1:], mirror_path(C[::-1])[1:], mirror_path(S[::-1])[1:]])
    parts = [tube(loop, r, bend)]
    for leg in (np.asarray(front_leg, float), mirror_path(front_leg)):
        parts.append(tube(leg, r, bend))
    for half in bars:
        H = np.asarray(half, float)
        parts.append(tube(np.vstack([H, mirror_path(H[::-1])[1:]]), r, bend))
    V, F = [], []
    for v, f in parts:
        F += [tuple(i + len(V) for i in face) for face in f]
        V += list(v)
    return np.array(V), F


# --- a designed cage: bent tube with a radius per bend (owner 11-12: "more curvature to
# these angles and elbows ... professionally built"). Each tube is a polyline whose corners
# carry their own bend radius as a 4th value; a corner is rounded with a true circular arc,
# as a tube bender makes it.

def arc_path(points, step_deg=4.0):
    """the polyline with each corner [x, y, z, R] turned into a circular arc of radius R"""
    P = [np.asarray(p[:3], float) for p in points]
    R = [p[3] if len(p) > 3 else 0.0 for p in points]
    out = [P[0]]
    for i in range(1, len(P) - 1):
        a, b = _unit(P[i - 1] - P[i]), _unit(P[i + 1] - P[i])
        turn = np.pi - np.arccos(np.clip(a @ b, -1, 1))          # how far the tube turns here
        if R[i] <= 0 or turn < 1e-3:
            out.append(P[i]); continue
        d = min(R[i] * np.tan(turn / 2), 0.49 * np.linalg.norm(P[i - 1] - P[i]), 0.49 * np.linalg.norm(P[i + 1] - P[i]))
        r = d / np.tan(turn / 2)
        p0, p1 = P[i] + a * d, P[i] + b * d
        c = P[i] + _unit(a + b) * r / np.cos(turn / 2)
        u, v = p0 - c, p1 - c
        n = max(2, int(np.degrees(turn) / step_deg) + 1)
        for t in np.linspace(0, 1, n):                            # slerp round the centre
            out.append(c + (np.sin((1 - t) * turn) * u + np.sin(t * turn) * v) / np.sin(turn))
    out.append(P[-1])
    Q = np.array(out)
    keep = np.r_[True, np.linalg.norm(np.diff(Q, axis=0), axis=1) > 1e-5]
    return Q[keep]


def mirror_pts(points):
    return [[p[0], -p[1], *p[2:]] for p in points]


def plate(centre, size, thick):
    """a square foot plate, centred on its top face at centre"""
    x, y, z = centre; s = size / 2
    V = [(x + i * s, y + j * s, z - k * thick) for k in (0, 1) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    F = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    return np.array(V, float), F


def build_tubes(tubes, r, plates=(), plate_size=0.09, plate_thick=0.008, seg=24):
    """tubes: [{"path": [[x, y, z, R?], ...], "mirror": "copy" | "join" | "none"}]
    copy: the tube and its -y twin; join: path runs from its +y end to the centre line and is
    made whole with its mirror. plates: foot plates [x, y, z] (top face), each with its -y twin."""
    parts = []
    for t in tubes:
        pts, how = t["path"], t.get("mirror", "copy")
        if how == "join":
            pts = pts + mirror_pts(pts[::-1])[1:]
        paths = [pts, mirror_pts(pts)] if how == "copy" else [pts]
        for p in paths:
            path = arc_path(p)
            tan = np.gradient(path, axis=0)
            ref = np.where(np.abs(_unit(tan)[:, 2:3]) > 0.9, [1.0, 0, 0], [0, 0, 1.0])
            parts.append(_out(sweep(path, ref, 2 * r, 2 * r, seg=seg, closed=False)))
    for c in plates:
        for cc in (c, [c[0], -c[1], c[2]]):
            parts.append(plate(cc, plate_size, plate_thick))
    V, F = [], []
    for v, f in parts:
        F += [tuple(i + len(V) for i in face) for face in f]
        V += list(v)
    return np.array(V), F
