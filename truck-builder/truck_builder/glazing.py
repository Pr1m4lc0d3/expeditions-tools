"""Clean glazing built from measured edges, instead of cut out of a generated body.

A generated body fuses glass, frames and roof into one skin, and any cut through that
skin comes out ragged (owner 11-07). So the windscreen is lofted between its measured
bottom and top edges with a measured outward bow, the chrome mouldings are swept along
its outline, and the side lights (wing windows) are flat panes in swept frames.

Pure numpy: functions return (verts, faces); the Blender stage turns them into meshes.
Space is export space: x forward, y left, z up. Edges and bows are given as halves, from
the centre line out to +y; the -y half is their mirror.

The Thunderbird's numbers (recipe "windshield") were measured 11-07 off its generated glass
(part 32) and window frames (parts 35, 36, 53); its bow is fit_bow on that glass.
"""
import numpy as np


def _unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def resample(c, n):
    """n points evenly spaced along the polyline c"""
    c = np.asarray(c, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    t = np.linspace(0, d[-1], n)
    return np.stack([np.interp(t, d, c[:, i]) for i in range(3)], 1)


def mirror_half(half):
    """a half from the centre line out to +y, made whole: -y end first"""
    h = np.asarray(half, float)
    m = h[::-1].copy(); m[:, 1] *= -1
    return np.vstack([m[:-1], h]) if abs(h[0, 1]) < 1e-6 else np.vstack([m, h])


def _columns(bottom, top, n):
    b = resample(mirror_half(bottom), n); t = resample(mirror_half(top), n)
    across = _unit(np.gradient((b + t) / 2, axis=0))
    out = _unit(np.cross(across, _unit(t - b)))      # forward at the middle, sideways at the wraps
    return b, t, out


def fit_bow(points, bottom, top, n=40):
    """how far the glass bows out of the straight loft, per column (a half, centre out):
    the offset along the outward normal fitted as bow * 4v(1-v)"""
    p = np.asarray(points, float).copy(); p[:, 1] = np.abs(p[:, 1])
    b, t, out = _columns(bottom, top, 2 * n - 1)
    amp = []
    for i in range(n - 1, 2 * n - 1):
        u = t[i] - b[i]; L = np.linalg.norm(u); u = u / L
        w = _unit(np.cross(u, out[i]))
        r = p - b[i]; s = r @ u / L
        sel = (s > 0.05) & (s < 0.95) & (np.abs(r @ w) < 0.03)
        if sel.sum() < 10:
            amp.append(np.nan); continue
        f = 4 * s[sel] * (1 - s[sel]); amp.append(float(np.sum(f * (r[sel] @ out[i])) / np.sum(f * f)))
    amp = np.array(amp)
    amp = np.where(np.isnan(amp), np.nanmean(amp), amp)
    return list(np.convolve(np.pad(amp, 2, mode="edge"), np.ones(5) / 5, mode="valid"))


def windscreen(bottom, top, bow, n=48, m=16):
    """the glass surface as a grid (m rows, bottom first; n columns, -y first)"""
    b, t, out = _columns(bottom, top, n)
    bw = np.asarray(bow, float); bw = np.r_[bw[::-1], bw[1:]]
    a = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(bw)), bw)
    v = np.linspace(0, 1, m)[:, None, None]
    return b[None] * (1 - v) + t[None] * v + out[None] * a[None, :, None] * 4 * v * (1 - v)


def grid_normals(S):
    return _unit(np.cross(np.gradient(S, axis=1), np.gradient(S, axis=0)))


def slab(S, thick):
    """a grid as a thin two-sided sheet: outer face, inner face thick behind it, and its rim"""
    m, n, _ = S.shape
    N = grid_normals(S)
    V = np.concatenate([S.reshape(-1, 3), (S - N * thick).reshape(-1, 3)])
    k = lambda r, c, layer=0: layer * m * n + r * n + c
    F = []
    for r in range(m - 1):
        for c in range(n - 1):
            F.append((k(r, c), k(r, c + 1), k(r + 1, c + 1), k(r + 1, c)))
            F.append((k(r, c, 1), k(r + 1, c, 1), k(r + 1, c + 1, 1), k(r, c + 1, 1)))
    ring = boundary(m, n)
    for i in range(len(ring)):
        (r0, c0), (r1, c1) = ring[i], ring[(i + 1) % len(ring)]
        F.append((k(r0, c0), k(r0, c0, 1), k(r1, c1, 1), k(r1, c1)))
    return V, F


def boundary(m, n):
    """grid cells around the edge, once round: bottom, +y side, top, -y side"""
    return ([(0, c) for c in range(n - 1)] + [(r, n - 1) for r in range(m - 1)] +
            [(m - 1, c) for c in range(n - 1, 0, -1)] + [(r, 0) for r in range(m - 1, 0, -1)])


def sweep(path, normals, w, h, seg=20, closed=True):
    """a rounded moulding w across (in the surface) and h deep (along normals) along path;
    corners mitred so the moulding keeps its width round them. w and h may vary point by point."""
    P = np.asarray(path, float); Nr = np.asarray(normals, float); n = len(P)
    w = np.broadcast_to(np.asarray(w, float), (n,)); h = np.broadcast_to(np.asarray(h, float), (n,))
    V, F = [], []
    for i in range(n):
        if closed:
            a, b = P[i] - P[i - 1], P[(i + 1) % n] - P[i]
        else:
            a = P[i] - P[max(i - 1, 0)] if i else P[1] - P[0]
            b = P[min(i + 1, n - 1)] - P[i] if i < n - 1 else P[-1] - P[-2]
        ta, tb = _unit(a), _unit(b); t = _unit(ta + tb)
        miter = 1.0 / max(0.35, float(ta @ t))
        side = _unit(np.cross(t, Nr[i])); up = np.cross(side, t)
        for k in range(seg):
            q = 2 * np.pi * k / seg
            V.append(P[i] + side * np.cos(q) * w[i] / 2 * miter + up * np.sin(q) * h[i] / 2)
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        for k in range(seg):
            l = (k + 1) % seg
            F.append((i * seg + k, i * seg + l, j * seg + l, j * seg + k))
    if not closed:
        F.append(tuple(range(seg))[::-1]); F.append(tuple((n - 1) * seg + k for k in range(seg)))
    return np.array(V), F


def windscreen_moulding(S, w, h, out=0.006, header=None, taper=6):
    """the chrome round the windscreen, centred just outside its edge. header (w, h): a heavier
    section along the top (owner 11-07: the top "looks too thin"), tapering into the pillars over
    taper columns; it widens outward, so its inner edge stays on the glass"""
    m, n, _ = S.shape
    N = grid_normals(S)
    path, nrm, ws, hs = [], [], [], []
    for r, c in boundary(m, n):
        k = 0.0
        if header and r == m - 1:
            e = min(c, n - 1 - c) / taper
            k = 1.0 if e >= 1 else 0.5 - 0.5 * np.cos(np.pi * e)
        wi = w + k * (header[0] - w) if header else w
        hi = h + k * (header[1] - h) if header else h
        ri = min(max(r, 1), m - 2); ci = min(max(c, 1), n - 2)
        d = S[r, c] - S[ri, ci]; d = d - N[r, c] * (d @ N[r, c])
        path.append(S[r, c] + _unit(d) * (out + (wi - w) / 2)); nrm.append(N[r, c]); ws.append(wi); hs.append(hi)
    return sweep(path, nrm, ws, hs, closed=True)


def side_light(front_bot, front_top, rear_top, rear_bot, frame_w, frame_h, post_w, post_h, inset=0.008, thick=0.005):
    """a wing window on the +y side: (glass verts, faces), (chrome verts, faces).
    Its frame runs round the four corners; the rear edge is the heavier post."""
    Q = np.array([front_bot, front_top, rear_top, rear_bot], float)
    nrm = _unit(np.cross(Q[2] - Q[0], Q[1] - Q[3]))
    if nrm[1] < 0:
        nrm = -nrm                                    # facing out of the car
    c = Q.mean(0)
    G = Q + _unit(c - Q) * inset
    gV = np.concatenate([G, G - nrm * thick]); gF = [(0, 3, 2, 1), (4, 5, 6, 7)] + \
        [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)]
    edge = []
    for i in range(4):                                # each side in steps, so the corners mitre
        for s in np.linspace(0, 1, 6)[:-1]:
            edge.append(Q[i] * (1 - s) + Q[(i + 1) % 4] * s)
    fV, fF = sweep(edge, [nrm] * len(edge), frame_w, frame_h, closed=True)
    pV, pF = sweep([Q[3], Q[2]], [nrm] * 2, post_w, post_h, seg=20, closed=False)
    cV = np.concatenate([fV, pV]); cF = fF + [tuple(i + len(fV) for i in f) for f in pF]
    return (gV, gF), (cV, cF)


def mirrored(V, F):
    """the -y side: y negated, winding reversed so the faces still point out"""
    V = np.asarray(V, float).copy(); V[:, 1] *= -1
    return V, [tuple(reversed(f)) for f in F]


def rear_light(origin, up, out, v0, v1, hw0, hw1, r_bot, r_top, d0, wrap, n=64, m=24):
    """a back window as a grid (m rows, bottom first): a rounded rectangle in the window's
    plane (up along its slope, out away from the cab), half width hw0 at its foot narrowing to
    hw1 at its head, bowed out by d0 - wrap * y^2. Its boundary() is the glass edge."""
    o, up, out = (np.asarray(a, float) for a in (origin, up, out))
    S = np.zeros((m, n, 3))
    for r, v in enumerate(np.linspace(v0, v1, m)):
        hw = hw0 + (hw1 - hw0) * (v - v0) / (v1 - v0)
        for rad, dv in ((r_bot, v - v0), (r_top, v1 - v)):       # rounded corners
            if dv < rad:
                hw = hw - rad + np.sqrt(max(rad * rad - (rad - dv) ** 2, 0.0))
        for c, s in enumerate(np.linspace(-1, 1, n)):
            y = hw * s
            S[r, c] = o + np.array([0, y, 0]) + up * v + out * (d0 - wrap * y * y)
    return S
