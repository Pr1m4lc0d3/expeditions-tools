"""The rear quarter panel and fin, built clean from measured lines (owner 11-07: "Build this car
properly. Piece by piece", real '57 size).

The panel is lofted through sections across the car at stations along its length. Each section
runs from the panel's lower boundary up the side, through the side crease, over the fin's crest
and across the fin top to the deck's edge. The lower boundary is the body's bottom edge, except
over the rear wheel, where it is the wheel opening - so the opening is part of the panel's shape,
never cut out of it.

Lines are functions of x, given as (x, value) polylines. Space: x forward of the front hub (rear
is negative), y left, z up from the hubs (the photos and blueprint stand on different tyres, so
every height is measured from the hub line); built for +y and mirrored. Pure numpy: returns grids
and (verts, faces) like glazing.py.
"""
import numpy as np

def line(poly, x):
    """a measured line's value at x (x may be an array); held flat past its ends"""
    p = np.asarray(sorted(poly), float)
    return np.interp(x, p[:, 0], p[:, 1])


def opening_top(arch, x):
    """the wheel opening's top edge at x, or -inf outside it. arch: (x, z) points round it"""
    a = np.asarray(arch, float)
    best = -np.inf
    for (x0, z0), (x1, z1) in zip(a[:-1], a[1:]):   # the highest crossing of the traced edge
        if min(x0, x1) <= x <= max(x0, x1) and x0 != x1:
            best = max(best, z0 + (z1 - z0) * (x - x0) / (x1 - x0))
    return best


def round_corners(pts, radii, steps=8):
    """the polyline (2d) with each inner corner rounded to its own radius (shrunk where
    neighbouring segments are short): sharp where the real panel is sharp"""
    P = np.asarray(pts, float)
    out = [P[0]]
    for i in range(1, len(P) - 1):
        a = P[i - 1] - P[i]; b = P[i + 1] - P[i]
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        if la < 1e-9 or lb < 1e-9:
            continue
        a, b = a / la, b / lb
        ang = np.arccos(np.clip(a @ b, -1, 1))
        if ang > np.pi - 1e-3 or radii[i] <= 0:
            out.append(P[i]); continue
        d = min(radii[i] / np.tan(ang / 2), 0.45 * la, 0.45 * lb)
        p0, p1 = P[i] + a * d, P[i] + b * d
        for t in np.linspace(0, 1, steps):
            out.append((1 - t) ** 2 * p0 + 2 * (1 - t) * t * P[i] + t ** 2 * p1)
    out.append(P[-1])
    return np.array(out)


def _even(c, n):
    """n points evenly spaced along the polyline c"""
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    t = np.linspace(0, d[-1], n)
    return np.stack([np.interp(t, d, c[:, 0]), np.interp(t, d, c[:, 1])], 1)


def _two_halves(pts, crest_at, rows):
    """a section as rows points: the part up to the crest and the part after it are rounded
    and spaced separately, so the crest stays a sharp point wherever sections are blended"""
    lo, hi = pts[: crest_at + 1], pts[crest_at:]
    n_lo = int(round(rows * 0.7))
    a = _even(round_corners([p[:2] for p in lo], [p[2] for p in lo]), n_lo)
    b = _even(round_corners([p[:2] for p in hi], [p[2] for p in hi]), rows - n_lo + 1)
    return np.vstack([a, b[1:]])


CREST = 6                     # index of the crest among the nine key points of every section


def wall_keys(x, L):
    """the plain rear quarter's key points (y, z, rounding): foot, lower side, mid side, the side
    crease, upper side, blade root, crest, the fin's inner face, the deck. Where the fin has no
    height (its front) the crest is just the crisp shoulder between side and deck."""
    bottom = max(line(L["bottom"], x), opening_top(L["arch"], x))
    crest, deck = line(L["crest"], x), line(L["deck_edge"], x)
    hw, cant = line(L["half_width"], x), line(L["cant"], x)
    h = max(crest - deck, 0.0)
    cy, R = hw + cant, L["radii"]
    low = bottom + min(0.06, (crest - bottom) * 0.25)
    return [(hw - L["tuck"], bottom, R["foot"]),
            (hw - 0.006, low, R["side"]),
            (hw - 0.002, (low + L["crease_z"]) / 2, R["side"]),
            (hw + 0.004, L["crease_z"], R["crease"]),           # the side crease: a slight step out
            (hw + cant * 0.5, crest - 0.04, R["side"]),
            (hw + cant * 0.8, crest - 0.015, R["blade"]),
            (cy, crest, 0.0),                                   # the crest: sharp
            (cy - 0.012 - 0.10 * h, crest - 0.55 * h - 0.006, R["inner"]),
            (L["deck_y"], deck, 0.0)]


def pod_keys(x, L):
    """the tail's key points, partner by partner with wall_keys (blueprint v2 rear view): the side
    stays full width to the tail, swelling round the lamp and pinching in above it where the
    crease runs out, then flares to the fin's tip; the fin's inner face runs straight from the
    tip down onto the lamp's top, which is the deck. The lamp sits in the rear-facing end of the
    quarter (tail_cap), never in a tube of its own."""
    P, R = L["pod"], L["radii"]
    (z1, y1), (z2, y2), (z3, y3), (z4, y4), (z5, y5) = L["tail_side"]
    k = wall_keys(x, L)
    cy = line(L["half_width"], x) + line(L["cant"], x)
    return [k[0],
            (y1, z1, R["side"]),
            (y2, z2, R["pod"]),                                  # the swell round the lamp
            (y3, z3, R["pinch"]),                                # the pinch under the fin
            (y4, z4, R["side"]),
            (y5, z5, R["blade"]),                                # the blade's root
            (cy, line(L["crest"], x), 0.0),                      # its tip: the crest
            (*L["tail_inner"], R["inner"]),                      # inner face, down onto the lamp
            (P["y"], P["z"] + P["r"], 0.0)]                      # the lamp's top: the deck


def section(x, L, rows):
    """the section at station x: rows points (y, z) from the lower boundary to the deck edge.
    Over the last stretch the wall's key points move to their partners in the pod-and-blade;
    blending key points, not finished curves, so nothing twists on the way."""
    P = L["pod"]
    t = np.clip((P["from_x"] - x) / (P["from_x"] - P["full_x"]), 0.0, 1.0)
    t = t * t * (3 - 2 * t)                                     # smoothstep
    k = np.asarray(wall_keys(x, L), float)
    if t > 0:
        k = (1 - t) * k + t * np.asarray(pod_keys(x, L), float)
    return _two_halves([tuple(p) for p in k], CREST, rows)


def quarter(L, cols=96, rows=40, fine=400):
    """the +y rear quarter as a grid (rows from the lower boundary up, cols front to rear).
    Each row runs from the door's shut line to the tail, both lines of height (z, x): the
    panel ends where the real panel ends, not at a fixed station."""
    door, tail = np.asarray(L["door_seam"], float), np.asarray(L["tail"], float)
    x_hi, x_lo = door[:, 1].max() + 0.01, tail[:, 1].min() - 0.01
    xs = np.linspace(x_hi, x_lo, fine)
    F = np.zeros((rows, fine, 3))
    for j, x in enumerate(xs):
        s = section(x, L, rows)
        F[:, j, 0], F[:, j, 1], F[:, j, 2] = x, s[:, 0], s[:, 1]
    S = np.zeros((rows, cols, 3))
    for r in range(rows):
        X, Y, Z = F[r, ::-1, 0], F[r, ::-1, 1], F[r, ::-1, 2]      # increasing x for interp
        ends = []
        for edge in (door, tail):
            x = float(np.interp(np.median(Z), edge[:, 0], edge[:, 1]))
            for _ in range(4):                                    # the edge's x at this row's own height
                x = float(np.interp(np.interp(x, X, Z), edge[:, 0], edge[:, 1]))
            ends.append(x)
        xr = np.linspace(ends[0], ends[1], cols)
        S[r, :, 0], S[r, :, 1], S[r, :, 2] = xr, np.interp(xr, X, Y), np.interp(xr, X, Z)
    return S


def sheet(S):
    """a grid as faces (one surface; the body material is two-sided)"""
    m, n, _ = S.shape
    V = S.reshape(-1, 3)
    F = [(r * n + c, r * n + c + 1, (r + 1) * n + c + 1, (r + 1) * n + c)
         for r in range(m - 1) for c in range(n - 1)]
    return V, F


def tail_cap(S, L, steps=10):
    """the rear-facing end of the quarter: from the panel's rear edge (the grid's last column,
    foot to deck) rolling round to the bezel's circle (pod y, z; bezel_r at x bezel_x): the body
    wraps round to the chrome, as in photo 24. Each edge point meets the circle on the line from
    the lamp's centre through it, so the fin's rear face is the strip from its tip down onto the
    bezel's top and no strip runs back along the panel (blueprint v2 rear and
    side views). Returns (verts, faces); its first rows are the panel's edge, its last the circle."""
    P, T = L["pod"], L["taillight"]
    C = S[:, -1]
    m = len(C)
    ang = np.arctan2(C[:, 2] - P["z"], C[:, 1] - P["y"])      # straight in toward the lamp's centre
    for i in range(1, m):                                        # the crest juts out: hold them in order
        ang[i] = max(ang[i], ang[i - 1] + 1e-4)
    Q = np.stack([np.full(m, T["bezel_x"]), P["y"] + T["bezel_r"] * np.cos(ang), P["z"] + T["bezel_r"] * np.sin(ang)], 1)
    roll = np.column_stack([Q[:, 0], C[:, 1], C[:, 2]])        # ahead of the bezel: rolls rearward, then in
    w = np.clip((T["bezel_x"] - C[:, 0]) / 0.02, 0, 1)[:, None]   # behind it (the fin): straight in,
    w = w * w * (3 - 2 * w)                                     # never forward along the fin itself
    K = (1 - w) * roll + w * (C + Q) / 2
    V = []
    for t in np.linspace(0, 1, steps + 1):
        V.extend((1 - t) ** 2 * C + 2 * (1 - t) * t * K + t ** 2 * Q)
    F = [(i * m + r, i * m + r + 1, (i + 1) * m + r + 1, (i + 1) * m + r)
         for i in range(steps) for r in range(m - 1)]
    return np.array(V), F


def _lathe(cx, prof, seg=64):
    """a surface of revolution round the rear-facing axis through cx (y, z): prof is (x, r) from
    the outside in; a last r of 0 closes it with a centre point"""
    V, F = [], []
    for x, r in prof:
        for k in range(seg):
            a = 2 * np.pi * k / seg
            V.append((x, cx[0] + r * np.cos(a), cx[1] + r * np.sin(a)))
    for i in range(len(prof) - 1):
        for k in range(seg):
            a, b = i * seg + k, i * seg + (k + 1) % seg
            F.append((a, b, b + seg, a + seg))
    return np.array(V), F


def taillight(L):
    """the taillight in the quarter's end (photo 24, blueprint v2 side view): a chrome bezel
    rolling in from the body's opening to a thin bead, a domed dark red lens, and a clear backup
    lamp domed in its middle. Returns {material: (verts, faces)} for the +y side."""
    P, T = L["pod"], L["taillight"]
    c = (P["y"], P["z"])
    x0, x1, rr = T["bezel_x"], T["rim_x"], T["rim_r"]
    bez = [(x0 + 0.002, T["bezel_r"] + 0.002), (x0 - 0.004, T["bezel_r"]),         # tucked under the body
           (x1 + 0.004, rr + 0.003), (x1, rr), (x1 + 0.002, rr - 0.004),            # the thin bead
           (T["lens_x"], T["lens_r"])]
    def dome(x, r0, r1, h, n):
        return [(x - h * (1 - (r / r0) ** 2), r) for r in np.linspace(r0, r1, n)]
    lens = dome(T["lens_x"], T["lens_r"], T["lamp_r"], T["lens_dome"], 10)
    xl = lens[-1][0]
    lamp = dome(xl, T["lamp_r"], 0.0, T["lamp_dome"], 8)
    return {"chrome": _lathe(c, bez), "red": _lathe(c, lens), "lens": _lathe(c, lamp)}
