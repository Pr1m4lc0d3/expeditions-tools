"""The owner's drawn tube fenders (fenders.OWNER_LINES), built to the no-gaps rule (owner 11-15, the Espolon rack's
rear legs: "This tool we're building to make this stuff cannot leave gaps!"):

  - a tube that ends on a surface is buried past it (fullrack.seat) and gets a weld bead that follows the REAL
    line where the two meet, not a ring square to the tube (bead_on, the general form of fullrack.weld_on);
  - feet are plain squared plates on a real horizontal surface (here: the rock slider's flat top plate);
  - bends are fullrack._tube's true arcs (a rotation-minimising frame, a ring every 4 deg), wound outward (_out);
  - the flare sits 1 cm into the fender and its bottoms arc in to the body (owner 11-15), the ends that meet the
    body run on into it and stop inside the skin, so no tube end shows.

Meshes come out in EXPORT space (x forward, y left, z up), the space fullrack builds and chassis_blender exports,
so the winding fullrack proves outward stays outward. The design itself is reasoned in engine axes (x forward, y
up, z left) like the survey: E2X / X2E swap the last two axes.
"""
from __future__ import annotations

import math

import numpy as np

from ... import fullrack as fr
from . import fenders as fd

E2X = X2E = (lambda P: np.asarray(P, float)[..., [0, 2, 1]])


def slider_top(rockers, x, z_lo=0.70, z_hi=0.83):
    """the rock slider's flat top plate (engine): (top y, z low, z high). The slider mesh is low-poly -- its top
    plate is one flat face with vertices only at its ends -- so the plate is read whole (its highest vertices in the
    z band) and x is checked to lie on it"""
    s = rockers[(np.abs(rockers[:, 2]) > z_lo) & (np.abs(rockers[:, 2]) < z_hi)]
    top = s[:, 1].max()
    t = s[s[:, 1] > top - 0.003]
    if x is not None and not (t[:, 0].min() - 0.005 <= x <= t[:, 0].max() + 0.005):
        raise ValueError(f"foot at x {x:.3f} is off the slider's top plate ({t[:, 0].min():.3f}..{t[:, 0].max():.3f})")
    zz = np.abs(t[:, 2])
    return float(top), float(zz.min()), float(zz.max())


def slider_plate(rockers):
    """inside(px) for the rock sliders' flat top plates, both sides, in export space: under the top, within the
    plate's width and length (slider_top), down to 5 cm below it (the plate's thickness and the buried tube ends)"""
    top, zlo, zhi = slider_top(rockers, None)
    s = rockers[(np.abs(rockers[:, 2]) > 0.70) & (np.abs(rockers[:, 2]) < 0.83)]
    t = s[s[:, 1] > s[:, 1].max() - 0.003]
    x0, x1 = t[:, 0].min() - 0.005, t[:, 0].max() + 0.005
    return lambda px: (x0 <= px[0] <= x1 and zlo - 0.005 <= abs(px[1]) <= zhi + 0.005 and top - 0.05 <= px[2] <= top + 0.001)


def bead_on(axis_pts, r, inside, bead=0.0045, n=28, step=0.0005):
    """a weld bead where a tube meets something: for each angle round the tube, walk along its surface from the
    buried end outward until the point leaves the other part (inside(p) -> False); the bead runs through those
    exit points -- the true intersection line, whatever the other part's shape. axis_pts: the tube's centre line
    from its buried end outward (export space)."""
    A = np.asarray(axis_pts, float)
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(A, axis=0), axis=1))]
    t0 = fr._unit(A[1] - A[0])
    ref = np.array([0, 0, 1.0]) if abs(t0[2]) < 0.9 else np.array([1.0, 0, 0])
    u = fr._unit(np.cross(t0, ref)); v = np.cross(t0, u)
    loop = []
    for q in np.linspace(0, 2 * np.pi, n, endpoint=False):
        rad = u * math.cos(q) + v * math.sin(q)
        hit = None
        for s in np.arange(0, seg[-1], step):
            c = np.array([np.interp(s, seg, A[:, k]) for k in range(3)])
            p = c + rad * (r + 0.6 * bead)
            if not inside(p):
                hit = p; break
        if hit is not None:
            loop.append(hit)
    if len(loop) < n * 0.8:
        raise ValueError("bead_on: the tube never leaves the part it meets")
    return fr._tube(np.array(loop), bead, closed=True, seg=8)


class Surface:
    """the body's outer side as a true surface (engine axes): z at (x, y) from the skin's triangles, not from the
    nearest vertices. The old Skin.z took the outermost VERTEX within 4 cm, which on a curved panel flips between
    the surface under the rail and a bulge beside it -- the rails' wobble (owner 11-15, "wrinkly")."""
    def __init__(self, P, F):
        from scipy.spatial import cKDTree
        P = np.asarray(P, float); F = np.asarray(F)
        T = P[F]
        keep = (T[:, :, 2] > 0.3).all(axis=1)                 # the left side's outer skin
        self.T = T[keep]
        self.c = self.T[:, :, :2].mean(axis=1)
        self.r = np.linalg.norm(self.T[:, :, :2] - self.c[:, None, :], axis=2).max(axis=1)
        self.tree = cKDTree(self.c); self.rmax = float(self.r.max())

    def z(self, x, y):
        best = None
        for i in self.tree.query_ball_point([x, y], self.rmax):
            (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = self.T[i]
            det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(det) < 1e-12:
                continue
            a = ((y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)) / det
            b = ((y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)) / det
            if a < -1e-6 or b < -1e-6 or a + b > 1 + 1e-6:
                continue
            zz = a * z0 + b * z1 + (1 - a - b) * z2
            best = zz if best is None else max(best, zz)
        return best


def _box_smooth(a, n, passes=3):
    for _ in range(passes):
        a = np.convolve(np.pad(a, n // 2, mode="edge"), np.ones(n) / n, "valid")
    return a


def smooth_over(raw, L, window=0.35, sink=0.002):
    """one fair curve riding the top of `raw` (the rail's wanted height, traced off the skin), never more than
    `sink` below it: heavily smoothed, then lifted by a smooth bump wherever the skin pokes above it, until it
    holds. The skin's own bumps and the side crease the rear fender runs along (the skin steps 2.5 cm there)
    made the rails, and the sheet between them, wavy: up to 10.6 mm (owner 11-15: "a bit wrinkly compared to
    the Jeep"). A fair rail can't hug a body that bulges +-1.5 cm along the line, so where the skin dips the rail
    stands a little proud instead."""
    n = max(3, int(window / max(np.diff(L).mean(), 1e-4)) | 1)
    z = _box_smooth(raw, n)
    for _ in range(12):
        need = raw - sink - z
        if need.max() <= 1e-4:
            break
        bump = np.array([need[max(0, i - n // 2):i + n // 2 + 1].max() for i in range(len(need))])
        z = z + _box_smooth(np.maximum(bump, 0), n, passes=2)
    return z


def slab(inner, outer, nrm, t=0.004, lift=0.017):
    """the flat sheet as a closed slab lying on both tubes' crowns (outward side), faces wound outward"""
    n = len(inner)
    N = np.c_[nrm[:, 0], nrm[:, 1], np.zeros(n)]               # engine side-view normal, no z part
    top = [p + q * lift for p, q in zip(np.vstack([inner, outer]), np.vstack([N, N]))]
    top = np.array(top); bot = top - np.vstack([N, N]) * t
    V = E2X(np.vstack([top, bot]))
    F = []
    for i in range(n - 1):
        F.append((i, n + i, n + i + 1, i + 1))                                   # top
        F.append((2 * n + i, 2 * n + i + 1, 3 * n + i + 1, 3 * n + i))         # bottom
        F.append((i, i + 1, 2 * n + i + 1, 2 * n + i))                         # inner edge
        F.append((n + i, 3 * n + i, 3 * n + i + 1, n + i + 1))                 # outer edge
    F += [(0, 2 * n, 3 * n, n), (n - 1, 2 * n - 1, 4 * n - 1, 3 * n - 1)]       # the two ends
    return fr._solid(V, F)


def plate(centre_e, top_y, size=0.06, th=0.006):
    """a plain square foot plate, horizontal, its top at top_y (engine), in export space"""
    cx, _y, cz = centre_e
    h = size / 2
    poly = E2X([(cx - h, top_y - th, cz - h), (cx + h, top_y - th, cz - h), (cx + h, top_y - th, cz + h), (cx - h, top_y - th, cz + h)])
    return fr._prism(poly, (0, 0, 1.0), th)


def hug_line(xy, L, surface, skin, r, into=0.01, window=0.15):
    """the inner rail's centre z (engine) riding the body's TRUE surface, `into` deep into it all along (owner 11-16:
    "fit seamlessly against the side of the Thunderbird body"): traced off the skin's triangles, then faired with
    smooth_over so it never stands more than 2 mm proud of that depth, and never wobbles with single facets"""
    raw = np.array([(surface.z(x, y) if surface is not None else None) or skin.z(x, y) for x, y in xy])
    return smooth_over(raw + r - into, L, window=window, sink=0.002)


def build(option: dict, skin: fd.Skin, rockers: np.ndarray, r=0.019, surface: Surface | None = None, graph=None):
    """[(cell, V, F)] in export space, both sides. Every closed piece comes out wound outward on its own (_tube,
    _solid), so the mirrored side needs no flip.
    surface: the body's true outer surface (Surface), for the hugging inner rail (option "hug").
    graph: a frame.Graph to receive every tube and the mounts they land on (export space), for the free-end check."""
    parts = []
    for key in ("front", "rear"):
        ln = option["lines"][key]
        xy, u, nrm = fd.rail_path(ln["pts"], option.get("corner", 0.05), n=320)
        leg = ln.get("leg", 0.16)
        # the front fender: post on the body, then down onto the slider; the rear: up off the slider, then into the body
        lands = ("post", "slider") if key == "front" else ("slider", "body")
        L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
        total = L[-1]
        zskin = np.array([skin.z(x, y) for x, y in xy])
        zin = np.convolve(np.pad(zskin + r - 0.01, 6, mode="edge"), np.ones(13) / 13, "valid")   # 1 cm into the fender (as installed 22:19)
        if option.get("flat", True):
            # flat like the Jeep's (owner 11-15 22:44): the rail at ONE distance out from the centre, set by the
            # outermost skin along its run (1 cm into it there); it stands off the panel where the body curves in,
            # as a bolt-on flare on spacers does. Following the skin made the sheet wrinkle (the crease, the bulges).
            run = (L > leg) & (L < total - leg)
            zin = np.full_like(zin, float(zin[run].max()) if run.any() else float(zin.max()))
        reach = fd.reach_fn(ln["reach"])(u)
        if option.get("hug"):
            # the outer rail stays on the flat line (the straight outer edge the owner approved, 11-15 22:44); the
            # inner rail leaves it to ride the body (owner 11-16: the flare stood off the panel up to 4 cm at the
            # rear, and the well showed through the gap). The sheet between them stays flat across.
            flat_out = zin + reach
            zin = hug_line(xy, L, surface, skin, r)
            reach = flat_out - zin
        lo = L / leg if lands[0] != "post" else np.ones_like(L)
        hi = (total - L) / leg
        ease = np.sin(np.clip(np.minimum(lo, hi), 0, 1) * np.pi / 2)            # the bottoms arc in to the body
        ramp = {0: (1 - np.cos(np.pi * np.clip(1 - L / leg, 0, 1))) / 2,
                -1: (1 - np.cos(np.pi * np.clip(1 - (total - L) / leg, 0, 1))) / 2}
        # 1) heights across (z): ease in to the slider plate's middle, or dive under the skin into the body
        feet, ext = [], {}
        for end, how in ((0, lands[0]), (-1, lands[1])):
            if how == "slider":
                a, b = (xy[0], xy[1]) if end == 0 else (xy[-1], xy[-2])
                top, zlo, zhi = slider_top(rockers, None)          # the plate's height and width (x checked at the foot)
                zt = (zlo + zhi) / 2
                zin = zin + (zt - zin) * ramp[end]
                # 2) carry the line on down its own final slope until the rail's centre is on the plate's top,
                #    then bury the end past it (fullrack.seat: r tan(lean) + 4 mm)
                d2 = (a - b) / np.linalg.norm(a - b)
                ptop = top + 0.006
                pts, p_ = [], a.copy()
                while p_[1] > ptop and len(pts) < 400:
                    p_ = p_ + d2 * 0.004; pts.append(p_.copy())
                hit = np.r_[pts[-1] if pts else a, zt]
                slider_top(rockers, hit[0])                         # the foot itself must land on the plate
                d3 = np.r_[d2, 0.0]
                buried = X2E(fr.seat(E2X(hit), E2X(d3), r, normal=(0, 0, 1.0)))
                E = [np.r_[q, zt] for q in pts[:-1]] + [buried]
                ext[end] = np.array(E)
                feet.append((np.r_[hit[0], ptop, zt], ptop, end))
            elif how == "body":
                zin = zin + ((zskin - r - 0.006) - zin) * ramp[end]                # the end is inside the skin
        P_in = np.c_[xy, zin]
        P_out = P_in + np.c_[np.zeros((len(P_in), 2)), ease * reach]
        nrm_f = nrm
        if 0 in ext:
            E = ext[0][::-1]
            P_in = np.vstack([E, P_in]); P_out = np.vstack([E, P_out]); nrm_f = np.vstack([np.tile(nrm[0], (len(E), 1)), nrm_f])
        if -1 in ext:
            E = ext[-1]
            P_in = np.vstack([P_in, E]); P_out = np.vstack([P_out, E]); nrm_f = np.vstack([nrm_f, np.tile(nrm[-1], (len(E), 1))])
        sep = np.abs(P_out[:, 2] - P_in[:, 2])
        for s in (1, -1):
            m = np.array([1, 1, s])

            def X(P):
                return E2X(np.asarray(P, float) * m)

            def in_skin(px):
                pe = X2E(px)
                return abs(pe[2]) < skin.z(pe[0], pe[1])

            side = "L" if s > 0 else "R"
            parts.append(("steel", *fr._tube(X(P_in), r)))
            if graph is not None:
                graph.add(f"{key}_inner_{side}", X(P_in), r)
                graph.mount("body", in_skin) if "body" not in graph.mounts else None
                if "slider_plate" not in graph.mounts:
                    graph.mount("slider_plate", slider_plate(rockers))
            o = sep > 0.002                                       # the outer rail only where it stands off the inner
            if o.sum() > 4:
                i0, i1 = int(np.argmax(o)), len(o) - int(np.argmax(o[::-1]))
                parts.append(("steel", *fr._tube(X(P_out[max(i0 - 1, 0):min(i1 + 1, len(o))]), r)))
                if graph is not None:
                    graph.add(f"{key}_outer_{side}", X(P_out[max(i0 - 1, 0):min(i1 + 1, len(o))]), r)
            parts.append(("sheet", *slab(P_in * m, P_out * m, nrm_f)))
            if lands[0] == "post":                                # the post: straight out of the body to the outer rail
                base = np.r_[P_in[0][:2], skin.z(*P_in[0][:2]) - 0.006]
                parts.append(("steel", *fr._tube(X([base, P_out[0]]), r)))
                if graph is not None:
                    graph.add(f"{key}_post_{side}", X([base, P_out[0]]), r)
                    graph.add(f"{key}_ball_{side}", X([P_out[0], P_out[0]]), r * 1.35, closed=True)
                bv, bf = fd.ball(X([P_out[0]])[0], r * 1.35)
                parts.append(("steel", *fr._solid(bv, bf)))
                parts.append(("steel", *bead_on(X([base, P_out[0]]), r, in_skin)))
            for foot, ptop, end in feet:                          # plain square plate on the slider's flat top
                parts.append(("steel", *plate(foot * m, ptop)))
                run = P_in[:16] if end == 0 else P_in[::-1][:16]
                parts.append(("steel", *bead_on(X(run), r, lambda px, zt=ptop: px[2] < zt)))
            if lands[1] == "body" and not option.get("hug"):    # a hugging rail is in the body all along: no end to weld
                parts.append(("steel", *bead_on(X(P_in[::-1][:120]), r, in_skin)))
    return parts
