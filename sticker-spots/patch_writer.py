"""Write a sticker patch mesh WITHOUT Blender or the converter (players have neither Blender nor our toolkit).

The kit ships one converted TEMPLATE: a flat GRID x GRID grid, UVs 0..1, converted once by us (sticker_kit.py
--template). A patch for any surface is that template with its vertex data rewritten in place:

  vertex (28 bytes, measured 11-21 on the kit masters): float3 position | float2 uv | UBYTE4N normal (w 1) |
  UBYTE4N tangent along +u (w = handedness, -1 as converted)
  bounding box (6 floats): at the root (blob 4+n+8) and three more copies in the geometry (frame records, block)
  -- every copy of the template's box is replaced with the new one; so are the cdt collider box's 8 corners.

The vertex <-> grid point link is the vertex's own UV (the template's u, v = grid s, t). Counts never change,
so no offset anywhere moves. sample(s, t) -> (positions, normals) gives the surface; the tangent is d pos / d s.
"""
from __future__ import annotations

import itertools
import struct

import numpy as np

GRID = 48                      # 11-21: 16 (3 cm steps) could not follow a 1-2 cm stamped hood line


def template_mesh() -> dict:
    """the flat grid the template is converted from (z = 0, x = s, y = -t so it faces +z)"""
    s = np.linspace(0, 1, GRID + 1)
    S, T = np.meshgrid(s, s)
    # a slight bow: a perfectly flat grid (zero thickness) fails export_convert's placement check (11-21)
    V = np.stack([S.ravel(), -T.ravel(), 0.05 * (S.ravel() - 0.5) ** 2 + 0.03 * (T.ravel() - 0.5) ** 2], 1)
    UV = np.stack([S.ravel(), T.ravel()], 1)
    F = []
    for j in range(GRID):
        for i in range(GRID):
            a = j * (GRID + 1) + i; b, c, d = a + 1, a + GRID + 1, a + GRID + 2
            F += [(a, c, b), (b, c, d)]
    return {"v": V, "f": np.array(F), "uv": UV}


def _block(blob: bytes):
    from saber.stock_mesh import _geometry, blocks
    n = struct.unpack_from("<I", blob, 0)[0]
    (bl,) = blocks(blob)
    return n, 4 + n, bl


def pack(v: np.ndarray, w: float) -> np.ndarray:
    v = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    q = np.clip(np.round((np.c_[v, np.full(len(v), w)] + 1) / 2 * 255), 0, 255)
    return q.astype(np.uint8)


def write(template: bytes, sample) -> bytes:
    """template blob + sample(s, t) -> (P (n,3), N (n,3)) => the patch blob"""
    n, g0, bl = _block(template)
    out = bytearray(template)
    vc = len(bl.positions); start = g0 + bl.offset
    raw = np.frombuffer(template[start:start + 28 * vc], np.uint8).reshape(vc, 28).copy()
    st = raw[:, 12:20].copy().view("<f4").reshape(vc, 2).astype(float)
    P, N = sample(st[:, 0], st[:, 1])
    e = 1e-3
    Pu, _ = sample(np.clip(st[:, 0] + e, 0, 1), st[:, 1]); Pd, _ = sample(np.clip(st[:, 0] - e, 0, 1), st[:, 1])
    Tg = Pu - Pd
    raw[:, 0:12] = np.asarray(P, "<f4").reshape(vc, 3).view(np.uint8).reshape(vc, 12)
    raw[:, 20:24] = pack(np.asarray(N, float), 1.0)
    raw[:, 24:28] = pack(Tg, -1.0)
    out[start:start + 28 * vc] = raw.tobytes()
    # facing: the game draws the side whose numeric normal cross(p1 - p0, p2 - p0) points out (stock patches,
    # measured). The template's winding only matches that when the picture's axes land the same way round, so
    # check against N and reverse every triangle (swap 2 indices: same bytes, same size) when it faces in.
    ic = len(bl.faces); i0 = start + 28 * vc
    idx = np.frombuffer(bytes(out[i0:i0 + 6 * ic]), "<u2").reshape(ic, 3).copy()
    Pq = np.asarray(P, float)
    fnum = np.cross(Pq[idx[:, 1]] - Pq[idx[:, 0]], Pq[idx[:, 2]] - Pq[idx[:, 0]])
    if (fnum * np.asarray(N, float)[idx].mean(1)).sum() < 0:
        idx = idx[:, [0, 2, 1]]
        out[i0:i0 + 6 * ic] = idx.astype("<u2").tobytes()
    old = bl.bbox.astype("<f4"); new = np.r_[np.min(P, 0), np.max(P, 0)].astype("<f4")
    ob, nb = old.tobytes(), new.tobytes()
    hits = 0; i = g0
    while (i := bytes(out).find(ob, i)) >= 0:
        out[i:i + 24] = nb; hits += 1; i += 24
    if hits < 2:
        raise SystemExit(f"template: found its bounding box {hits} time(s), expected the root + geometry copies")
    for c in itertools.product(*zip(old[:3], old[3:])):          # the cdt box corners
        cb = np.array(c, "<f4").tobytes()
        nc = np.array([new[k] if c[k] == old[k] else new[k + 3] for k in range(3)], "<f4").tobytes()
        j = g0
        while (j := bytes(out).find(cb, j)) >= 0:
            if not (start <= j < start + 28 * vc):                # never inside our own vertices
                out[j:j + 12] = nc
            j += 12
    return bytes(out)


# ------------------------------------------------------------------ surfaces
def from_patch(V: np.ndarray, F: np.ndarray, UV: np.ndarray, band: tuple[float, float] = (0.0, 1.0), lift: float = 0.0):
    """sample() over an existing UV-mapped patch (a mod's own sticker spot): grid (s, t) -> the point whose UV is
    (s, v0 + t (v1 - v0)); lifted `lift` m along the patch normal"""
    T, TU = V[F], UV[F]
    fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)

    def sample(s, t):
        q = np.stack([s, band[0] + np.asarray(t) * (band[1] - band[0])], 1)
        P = np.zeros((len(q), 3)); N = np.zeros((len(q), 3)); best = np.full(len(q), np.inf)
        a, b, c = TU[:, 0], TU[:, 1], TU[:, 2]
        v0, v1 = b - a, c - a
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        den = np.where(np.abs(d00 * d11 - d01 ** 2) < 1e-14, 1e-14, d00 * d11 - d01 ** 2)
        for k, p in enumerate(q):
            v2 = p - a
            d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
            w1 = (d11 * d20 - d01 * d21) / den; w2 = (d00 * d21 - d01 * d20) / den; w0 = 1 - w1 - w2
            out = np.maximum(0, -np.minimum(np.minimum(w0, w1), w2))           # 0 inside the triangle
            f = int(np.argmin(out))
            if out[f] < best[k]:
                ww = np.clip([w0[f], w1[f], w2[f]], 0, None); ww /= ww.sum()
                P[k] = ww @ T[f]; N[k] = fn[f]; best[k] = out[f]
        return P + N * lift, N
    return sample
