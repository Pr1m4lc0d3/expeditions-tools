"""Clearance checks against the real surfaces of a survey (engine axes: x fwd, y up, z left)."""
from __future__ import annotations

import math

import numpy as np


def tyre_gap(P, hub_x, hub_y, radius, half_w, centre_z, up=0.0, steer_deg=0.0):
    """the smallest signed distance from any point in P to the tyre, over its whole travel: the tyre raised
    0..up and steered +-steer_deg about a vertical axis through its centre. Negative = inside the tyre.
    Returns (gap, the worst point)."""
    best, at = 9.0, None
    for side in (1, -1):
        Q = P[np.sign(P[:, 2]) == side]
        if not len(Q):
            continue
        for a in (np.linspace(-steer_deg, steer_deg, 13) if steer_deg else [0.0]):
            t = math.radians(a)
            dx, dz = Q[:, 0] - hub_x, side * Q[:, 2] - centre_z
            x = dx * math.cos(t) + dz * math.sin(t)
            w = -dx * math.sin(t) + dz * math.cos(t)
            for u in np.linspace(0, up, 4):
                r = np.hypot(x, Q[:, 1] - (hub_y + u))
                g = np.where(np.abs(w) <= half_w, r - radius, np.hypot(np.maximum(r - radius, 0), np.abs(w) - half_w))
                i = int(g.argmin())
                if g[i] < best:
                    best, at = float(g[i]), Q[i]
    return best, at


def surface_gap(P, Q):
    """the smallest distance from points P to points Q (a dense surface sample)"""
    from scipy.spatial import cKDTree
    d, i = cKDTree(Q).query(P)
    k = int(d.argmin())
    return float(d[k]), P[k]


def _tri_dist(p, a, b, c):
    """distance from points p (n,3) to triangles (a, b, c) (n,3 each), exact (Ericson's closest point)"""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
    bp = p - b; d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
    cp = p - c; d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    den = np.where(np.abs(va + vb + vc) < 1e-20, 1e-20, va + vb + vc)
    v, w = vb / den, vc / den
    q = a + ab * v[:, None] + ac * w[:, None]                        # inside the face
    def seg(s, e):
        t = np.clip(((p - s) * (e - s)).sum(1) / np.maximum(((e - s) ** 2).sum(1), 1e-20), 0, 1)
        return s + (e - s) * t[:, None]
    out = (va < 0) | (vb < 0) | (vc < 0)
    edges = np.stack([seg(a, b), seg(b, c), seg(c, a)])
    de = np.linalg.norm(edges - p[None], axis=2)
    qe = edges[de.argmin(0), np.arange(len(p))]
    q = np.where(out[:, None], qe, q)
    return np.linalg.norm(p - q, axis=1)


def mesh_distance(P, V, F, k=128):
    """for each point in P, its distance to the triangle mesh (V, F): the k nearest triangles by centre, exactly.
    k 128: at 24 a vertex beside a weld bead's many tiny faces missed its own face (self-distance 3.8 mm, 11-17)"""
    from scipy.spatial import cKDTree
    V, P = np.asarray(V, float), np.asarray(P, float)
    T = np.array([(f[0], f[i], f[i + 1]) for f in F for i in range(1, len(f) - 1)])
    A, B, Cc = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    for _ in range(12):                    # big faces (sheets, plates) split until every edge is <= 2 cm, so a
        L = np.maximum.reduce([np.linalg.norm(B - A, axis=1), np.linalg.norm(Cc - B, axis=1),   # point's nearest
                               np.linalg.norm(A - Cc, axis=1)])                                  # face has a near centre
        big = L > 0.02
        if not big.any():
            break
        a_, b_, c_ = A[big], B[big], Cc[big]
        ab, bc, ca = (a_ + b_) / 2, (b_ + c_) / 2, (c_ + a_) / 2
        A = np.vstack([A[~big], a_, ab, ca, ab]); B = np.vstack([B[~big], ab, b_, bc, bc])
        Cc = np.vstack([Cc[~big], ca, bc, c_, ca])
    V = np.vstack([A, B, Cc]); n = len(A)
    T = np.c_[np.arange(n), np.arange(n, 2 * n), np.arange(2 * n, 3 * n)]
    C = V[T].mean(axis=1)
    _d, idx = cKDTree(C).query(P, k=min(k, len(C)))
    best = np.full(len(P), np.inf)
    for j in range(idx.shape[1]):
        t = T[idx[:, j]]
        best = np.minimum(best, _tri_dist(P, V[t[:, 0]], V[t[:, 1]], V[t[:, 2]]))
    return best


def parts_distance(A, B) -> float:
    """the largest distance from any vertex of build A to build B's surface, both ways (metres)"""
    def merge(parts):
        V, F, base = [], [], 0
        for _c, v, f in parts:
            V.append(np.asarray(v, float)); F += [[int(i) + base for i in q] for q in f]; base += len(v)
        return np.vstack(V), F
    VA, FA = merge(A); VB, FB = merge(B)
    used = lambda V, F: V[np.unique([i for f in F for i in f])]      # only vertices a face uses
    return float(max(mesh_distance(used(VA, FA), VB, FB).max(), mesh_distance(used(VB, FB), VA, FA).max()))
