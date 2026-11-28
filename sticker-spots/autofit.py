"""Find sticker spots on a mod truck that has none (Thunderbird, Cybertruck, Alpenlooper, Bronco, ...): runs on
the player's PC, no Blender.

The body mesh (game space: x forward, y up, z = the truck's LEFT) is rendered into three depth maps, 1 cm a
pixel: TOP (highest y over x, z), LEFT (largest z over x, y) and RIGHT (smallest z). Spots are read off them:
    hood   the flat run in front of the windshield along the centreline (none on a cab-over)
    roof   the highest flat plateau
    doors  on each side, just behind the windshield base, below the beltline (= hood height there)
Each spot is a rectangle on its map; sample(s, t) reads the surface under it (bilinear depth + normal), so
the template grid (patch_writer) follows the panel's curve. Orientation copies the stock stickers (measured
11-21): doors read from outside, hood/roof read standing in front of the truck.

These are PROPOSALS: the app shows them (preview()) and the player switches off any that land badly.
"""
from __future__ import annotations

import re
import struct

import numpy as np

RES = 0.01                                        # metres per pixel
SKIP_FRAMES = re.compile(r"cdt|shadow|collision|glass|window|windscreen|windshield|light|lamp|blinker|indicator|"
                         r"mirror|wheel|tire|tyre|rim|steer|seat|interior|dash|gauge|guage|engine|exhaust|shock|"
                         r"spring|axle|driveshaft|interior|antenna|wiper", re.I)


def _frame_world(geo: bytes) -> dict[str, np.ndarray]:
    """{frame name: world matrix} from the frame records (u32, i16 parent, u16 index, u32, u32 name length,
    name, 4x4 floats; ROW vectors, translation in row 3 -- measured 11-21 on the Bronco: its shocks sit at
    the origin until their parents' transforms are applied)"""
    recs = {}
    for m in re.finditer(rb"\x00([A-Za-z_][A-Za-z0-9_.\- ]{1,60})\x00", geo):
        o, name = m.start() + 1, m.group(1).decode()
        if o < 16 or struct.unpack_from("<I", geo, o - 4)[0] != len(name) + 1:
            continue
        M = np.array(struct.unpack_from("<16f", geo, o + len(name) + 1)).reshape(4, 4)
        if not (np.isfinite(M).all() and abs(M[3, 3] - 1) < 1e-3 and np.abs(M).max() < 1e4):
            continue
        _u, par, idx, _u1 = struct.unpack_from("<IhHI", geo, o - 16)
        recs.setdefault(idx, (par, name, M))
    world: dict[int, np.ndarray] = {}

    def w(i, depth=0):
        if i in world:
            return world[i]
        par, _n, M = recs[i]
        world[i] = M @ w(par, depth + 1) if (par in recs and depth < 64) else M
        return world[i]
    return {recs[i][1]: w(i) for i in recs}


def _local_part(P: np.ndarray, M: np.ndarray | None) -> bool:
    """a small part stored around its own pivot (Bronco shocks/springs sit at the origin): its transform would
    move it, it is centred near the origin and small. Body panels are stored in place (CJ-7 skinned body: its
    chain moves it 1 m, measured 11-21), so parts are used AS STORED and only these are left out."""
    if M is None or np.abs(M[3, :3]).max() < 0.05:
        return False
    c = (P.min(0) + P.max(0)) / 2
    return np.linalg.norm(c) < 0.45 and np.ptp(P, axis=0).max() < 1.0


def body_triangles(blob: bytes) -> np.ndarray:
    """the body's visible triangles in game space, as stored; glass/lights/wheels/... and pivot-local parts
    left out (11-21: applying the frame chain moved the CJ-7's skinned body a metre back -- see _local_part)"""
    from saber.stock_mesh import frame_blocks
    n = struct.unpack_from("<I", blob, 0)[0]
    W = _frame_world(blob[4 + n:])
    out = []
    for fr, bl in frame_blocks(blob).items():
        if SKIP_FRAMES.search(fr):
            continue
        M = W.get(fr, W.get(fr.removeprefix("mesh_")))
        for b in bl:
            if b.positions is None or not len(b.positions):
                continue
            P = b.positions.astype(float)
            if _local_part(P, M):
                continue
            F = b.faces[(b.faces[:, 0] != b.faces[:, 1]) & (b.faces[:, 1] != b.faces[:, 2]) & (b.faces[:, 0] != b.faces[:, 2])]
            out.append(P[F])
    return np.concatenate(out) if out else np.zeros((0, 3, 3))


def hints(blob: bytes) -> dict:
    """what the model's part names give away (11-21): 'door' parts per side -> where each door is; the
    'windscreen/windshield' part -> where the cab starts (cab-overs: the box behind is not the cab)"""
    from saber.stock_mesh import frame_blocks
    n = struct.unpack_from("<I", blob, 0)[0]
    W = _frame_world(blob[4 + n:])
    out = {"door_l": [], "door_r": [], "windshield": None}
    for fr, bl in frame_blocks(blob).items():
        P = np.concatenate([b.positions.astype(float) for b in bl if b.positions is not None and len(b.positions)]
                           or [np.zeros((0, 3))])
        if not len(P) or _local_part(P, W.get(fr)):
            continue
        if re.search(r"door", fr, re.I) and not re.search(r"glass|window|handle|lock|mirror", fr, re.I):
            side = "door_l" if P[:, 2].mean() > 0 else "door_r"
            out[side].append([float(P[:, 0].min()), float(P[:, 0].max()), float(P[:, 1].min()), float(P[:, 1].max())])
        if re.search(r"windscreen$|windshield$|windscreen_f|front_?glass", fr, re.I):
            ws = out["windshield"]
            x0 = float(P[:, 0].min())
            out["windshield"] = x0 if ws is None else max(ws, x0)
    return out


class Depth:
    """depth map over two axes (a, b) of the 'far' value along the third axis c (sign +1: largest c)"""

    def __init__(self, T: np.ndarray, a: int, b: int, c: int, sign: float):
        self.a, self.b, self.c, self.sign = a, b, c, sign
        P = T.reshape(-1, 3)
        self.lo = np.array([P[:, a].min(), P[:, b].min()]) - 0.02
        hi = np.array([P[:, a].max(), P[:, b].max()]) + 0.02
        W, H = (np.ceil((hi - self.lo) / RES)).astype(int) + 1
        self.D = np.full((H, W), np.nan); self.N = np.zeros((H, W, 3))
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); ln = np.linalg.norm(n, axis=1)
        keep = ln > 1e-12; T, n = T[keep], n[keep] / ln[keep, None]
        n = np.where((n[:, c] * sign < 0)[:, None], -n, n)          # the side facing the viewer
        A = (T[..., a] - self.lo[0]) / RES; B = (T[..., b] - self.lo[1]) / RES; C = T[..., c] * sign
        # fast path (11-21: 270k-triangle bodies took minutes one by one): a triangle under ~2 pixels is
        # stamped at its corners, edge midpoints and centre in one vectorised max; only big ones are filled
        # (11-28: sampling the big ones on a lattice instead was tried and dropped: it moved patch vertices by
        # up to 32 mm at raised edges. They are tested pixel by pixel, in bulk, below.)
        span = np.maximum(np.ptp(A, axis=1), np.ptp(B, axis=1))
        small = span < 2.0
        if small.any():
            w = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [.5, .5, 0], [0, .5, .5], [.5, 0, .5], [1 / 3, 1 / 3, 1 / 3]])
            pa = (A[small] @ w.T).ravel(); pb = (B[small] @ w.T).ravel(); pc = (C[small] @ w.T).ravel()
            pn = np.repeat(n[small], len(w), axis=0)
            xi = np.clip(np.round(pa).astype(int), 0, W - 1); yi = np.clip(np.round(pb).astype(int), 0, H - 1)
            flat = yi * W + xi
            order = np.lexsort((pc, flat))               # per pixel, the last one is the largest c
            last = np.r_[flat[order][1:] != flat[order][:-1], True]
            sel = order[last]
            D = self.D.ravel(); Nn = self.N.reshape(-1, 3)
            D[flat[sel]] = pc[sel]; Nn[flat[sel]] = pn[sel]
        # big triangles: every whole pixel in the triangle's box is tested against the triangle and given its
        # exact depth, the deepest-facing one winning per pixel. The same test the one-by-one loop did (11-21),
        # done in bulk (11-28: that loop took ~2 minutes a view on a 720k-triangle body)
        big = np.nonzero(~small)[0]
        X0 = np.floor(A[big].min(1)).astype(int); X1 = np.ceil(A[big].max(1)).astype(int)
        Y0 = np.floor(B[big].min(1)).astype(int); Y1 = np.ceil(B[big].max(1)).astype(int)
        sane = ((X1 - X0) <= 400) & ((Y1 - Y0) <= 400)
        big, X0, X1, Y0, Y1 = big[sane], X0[sane], X1[sane], Y0[sane], Y1[sane]
        bw, bh = X1 - X0 + 1, Y1 - Y0 + 1
        order = np.argsort(bw * bh, kind="stable")
        D = self.D.ravel(); Nn = self.N.reshape(-1, 3)
        i = 0
        while i < len(order):
            cap = bw[order[i]] * bh[order[i]]
            j = i
            while j < len(order) and bw[order[j]] * bh[order[j]] <= cap * 2 and (j - i + 1) * cap * 2 <= 4_000_000:
                j += 1
            j = max(j, i + 1)
            sel = order[i:j]; i = j
            mw, mh = bw[sel].max(), bh[sel].max()
            ox, oy = np.meshgrid(np.arange(mw), np.arange(mh)); ox = ox.ravel(); oy = oy.ravel()
            xs = X0[sel][:, None] + ox[None, :]; ys = Y0[sel][:, None] + oy[None, :]
            inbox = (ox[None, :] < bw[sel][:, None]) & (oy[None, :] < bh[sel][:, None])
            k = big[sel]
            ax, bx, cx = A[k, 0:1], A[k, 1:2], A[k, 2:3]; ay, by, cy = B[k, 0:1], B[k, 1:2], B[k, 2:3]
            den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            good = np.abs(den) >= 1e-9
            den = np.where(good, den, 1.0)
            w0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
            w1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
            w2 = 1 - w0 - w1
            keep = inbox & good & (w0 >= -1e-3) & (w1 >= -1e-3) & (w2 >= -1e-3) \
                & (xs >= 0) & (ys >= 0) & (xs < W) & (ys < H)
            d = (w0 * C[k, 0:1] + w1 * C[k, 1:2] + w2 * C[k, 2:3])[keep]
            flat = (ys * W + xs)[keep]
            tri = np.broadcast_to(k[:, None], keep.shape)[keep]
            cur = D[flat]
            best = np.full(H * W, -np.inf)
            np.maximum.at(best, flat, d)
            win = (d >= best[flat]) & (np.isnan(cur) | (d > cur))
            D[flat[win]] = d[win]; Nn[flat[win]] = n[tri[win]]

    def at(self, av, bv):
        """bilinear depth (in game units along c) + normal at map coords (arrays)"""
        fx = (np.asarray(av) - self.lo[0]) / RES; fy = (np.asarray(bv) - self.lo[1]) / RES
        H, W = self.D.shape
        x0 = np.clip(np.floor(fx).astype(int), 0, W - 2); y0 = np.clip(np.floor(fy).astype(int), 0, H - 2)
        tx, ty = np.clip(fx - x0, 0, 1), np.clip(fy - y0, 0, 1)
        q = [self.D[y0, x0], self.D[y0, x0 + 1], self.D[y0 + 1, x0], self.D[y0 + 1, x0 + 1]]
        wts = [(1 - tx) * (1 - ty), tx * (1 - ty), (1 - tx) * ty, tx * ty]
        num = sum(np.nan_to_num(v) * w * ~np.isnan(v) for v, w in zip(q, wts)); den = sum(w * ~np.isnan(v) for v, w in zip(q, wts))
        d = np.where(den > 0, num / np.maximum(den, 1e-9), np.nan)
        n = self.N[np.clip(np.round(fy).astype(int), 0, H - 1), np.clip(np.round(fx).astype(int), 0, W - 1)]
        return d * self.sign, n

    def crest(self) -> "Depth":
        """this map with every pixel raised to the highest surface within 1 cm around it: a sticker sampled
        from it rides OVER a stamped body line instead of cutting through it (owner 11-21: CJ-7 hood lines)"""
        from scipy.ndimage import maximum_filter
        c = Depth.__new__(Depth); c.__dict__.update(self.__dict__)
        D = np.where(np.isfinite(self.D), self.D, -1e9)
        M = maximum_filter(D, size=3)
        c.D = np.where(np.isfinite(self.D), M, np.nan)
        return c

    def snap(self, P: np.ndarray, lift: float = 0.004):
        """points moved onto this map's surface along its axis (crest-safe), plus their normals"""
        cm = self.crest()
        d, n = cm.at(P[:, self.a], P[:, self.b])
        ok = np.isfinite(d)
        Q = P.copy(); Q[ok, self.c] = d[ok] + self.sign * lift
        N = np.zeros_like(P); N[:, self.c] = self.sign
        good = ok & (np.linalg.norm(n, axis=1) > 0.5)
        N[good] = n[good]
        return Q, N, ok

    def sample_rect(self, centre, right, down, w, h, lift=0.004):
        """sample(s, t) over the rectangle: right/down are unit 2-vectors in (a, b)"""
        centre, right, down = map(lambda v: np.asarray(v, float), (centre, right, down))
        cm = self.crest()                                # ride over stamped lines, never through them

        def sample(s, t):
            s, t = np.asarray(s, float), np.asarray(t, float)
            ab = centre + np.outer(s - 0.5, right) * w + np.outer(t - 0.5, down) * h
            d, n = cm.at(ab[:, 0], ab[:, 1])
            d = np.where(np.isnan(d), np.nanmedian(d) if np.isfinite(d).any() else 0, d)
            P = np.zeros((len(s), 3)); P[:, self.a], P[:, self.b], P[:, self.c] = ab[:, 0], ab[:, 1], d
            n = np.where(np.linalg.norm(n, axis=1, keepdims=True) < 0.5, 0, n)
            n[np.linalg.norm(n, axis=1) < 0.5, self.c] = self.sign
            return P + n * lift, n
        return sample

    def flat_ok(self, centre, w, h, tol=0.06) -> float:
        """share of the rectangle that is surface within tol of its median (holes, steps, edges fail)"""
        fx = int((centre[0] - self.lo[0]) / RES); fy = int((centre[1] - self.lo[1]) / RES)
        rw, rh = int(w / 2 / RES), int(h / 2 / RES)
        H, W = self.D.shape
        win = self.D[max(0, fy - rh):min(H, fy + rh), max(0, fx - rw):min(W, fx + rw)]
        if win.size == 0 or np.isnan(win).all():
            return 0.0
        med = np.nanmedian(win)
        return float((np.abs(win - med) < tol).sum() / win.size)


def _fits(m: "Depth", cx: float, cy: float, size: float, tol: float, axis_min: float) -> bool:
    """a size x size square on map m at (cx, cy): all surface, close to a plane (tol m), facing the viewer"""
    g = np.linspace(-0.5, 0.5, 9) * size
    A, B = np.meshgrid(cx + g, cy + g)
    fx = ((A.ravel() - m.lo[0]) / RES).astype(int); fy = ((B.ravel() - m.lo[1]) / RES).astype(int)
    H, W = m.D.shape
    if fx.min() < 0 or fy.min() < 0 or fx.max() >= W or fy.max() >= H:
        return False
    d = m.D[fy, fx]
    if not np.isfinite(d).all():
        return False
    M = np.c_[A.ravel(), B.ravel(), np.ones(d.size)]
    coef, *_ = np.linalg.lstsq(M, d, rcond=None)
    if np.abs(M @ coef - d).max() > tol:
        return False
    return float(np.abs(m.N[fy, fx][:, m.c]).mean()) >= axis_min


def _search(m: "Depth", xr, yr, sizes, tol, axis_min, prefer) -> tuple | None:
    """the largest square that fits anywhere in the x/y ranges; among equals, the one prefer() ranks lowest"""
    for size in sizes:
        hits = [(cx, cy) for cx in np.arange(xr[0] + size / 2, xr[1] - size / 2 + 1e-9, 0.04)
                for cy in np.arange(yr[0] + size / 2, yr[1] - size / 2 + 1e-9, 0.04)
                if _fits(m, cx, cy, size, tol, axis_min)]
        if hits:
            cx, cy = min(hits, key=prefer)
            return float(cx), float(cy), size
    return None


def find(T: np.ndarray, log=print, hint: dict | None = None) -> list[dict]:
    """[{kind, view, centre (a,b), w, h, right, down, map}] proposed for this body (11-21 v2: largest flat square
    per place; v1's windshield-profile rules misread the Thunderbird and the Bronco)"""
    if len(T) < 50:
        log("  proposed: none (no body triangles read)")
        return []
    P = T.reshape(-1, 3)
    top = Depth(T, 0, 2, 1, +1); left = Depth(T, 0, 1, 2, +1); right = Depth(T, 0, 1, 2, -1)
    xmin, xmax = P[:, 0].min(), P[:, 0].max(); L = xmax - xmin
    ymin, ymax = P[:, 1].min(), P[:, 1].max(); Hh = ymax - ymin
    zmax = np.abs(P[:, 2]).max()
    spots = []
    hmax = np.nanmax(top.D)
    # roof: highest flat area (within 15 cm of the top), level, near the centreline
    roof_map = Depth.__new__(Depth); roof_map.__dict__.update(top.__dict__)
    roof_map.D = np.where(top.D >= hmax - 0.15, top.D, np.nan)
    r = _search(roof_map, (xmin, xmax), (-zmax, zmax), (1.1, 0.9, 0.75, 0.6, 0.5, 0.4, 0.32), 0.03, 0.9,
                lambda c: abs(c[1]))
    hint = hint or {}
    ws = hint.get("windshield")
    cab_x = (ws - 0.45) if ws is not None else (r[0] if r else (xmin + xmax) / 2)
    if r and ws is not None and r[0] < ws - 2.5:
        r = None                                      # a cab-over's tall box is not its roof
    if r:
        spots.append({"kind": "roof", "view": "top", "centre": [r[0], 0.0 if abs(r[1]) < 0.06 else r[1]],
                      "w": r[2], "h": r[2], "right": [0, 1], "down": [1, 0], "map": top})
    # hood: in front of the cab, at least 20 cm below the roof, level-ish
    hood_map = Depth.__new__(Depth); hood_map.__dict__.update(top.__dict__)
    hood_map.D = np.where(top.D <= hmax - 0.20, top.D, np.nan)
    front = max(cab_x + 0.35, xmin + 0.55 * L)
    h = _search(hood_map, (front, xmax), (-zmax, zmax), (0.9, 0.75, 0.6, 0.5, 0.4, 0.32), 0.035, 0.8,
                lambda c: abs(c[1]) + 0.2 * abs(c[0] - (front + xmax) / 2))
    if h:
        spots.append({"kind": "hood", "view": "top", "centre": [h[0], 0.0 if abs(h[1]) < 0.06 else h[1]],
                      "w": h[2], "h": h[2], "right": [0, 1], "down": [1, 0], "map": top})
    # doors: a flat vertical square on each side, above the wheels, nearest under the cab
    for kind, m, rgt in (("door_l", left, [-1, 0]), ("door_r", right, [1, 0])):
        boxes = hint.get(kind) or []
        if boxes:                                      # the front door part: the one nearest the cab
            bx = min(boxes, key=lambda b: abs((b[0] + b[1]) / 2 - cab_x))
            xr, yr = (bx[0], bx[1]), (bx[2], bx[3])
        else:
            xr, yr = (xmin + 0.12 * L, xmax - 0.12 * L), (ymin + 0.30 * Hh, ymax - 0.08 * Hh)
        d = _search(m, xr, yr, (0.6, 0.5, 0.42, 0.35, 0.28), 0.02, 0.85,
                    lambda c: abs(c[0] - cab_x) + 0.5 * abs(c[1] - (yr[0] + 0.45 * (yr[1] - yr[0]))))
        if d:
            spots.append({"kind": kind, "view": "left" if kind == "door_l" else "right", "centre": [d[0], d[1]],
                          "w": d[2], "h": d[2], "right": rgt, "down": [0, -1], "map": m})
    log("  proposed: " + (", ".join(f"{s['kind']} {s['w']:.2f} m" for s in spots) or "none"))
    return spots


def preview(spots: list[dict], maps: dict | None = None, title: str = ""):
    """top + left + right depth views, shaded, with each proposed spot outlined (for the player to judge)"""
    from PIL import Image, ImageDraw
    maps = maps or {s["view"]: s["map"] for s in spots}
    tiles = []
    for view in ("left", "top", "right"):
        m = maps.get(view)
        if m is None:
            continue
        D = m.D.copy(); ok = np.isfinite(D)
        if not ok.any():
            continue
        lo, hi = np.nanpercentile(D, 2), np.nanpercentile(D, 98)
        g = np.where(ok, 60 + 170 * np.clip((D - lo) / max(hi - lo, 1e-6), 0, 1), 25).astype(np.uint8)
        im = Image.fromarray(g[::-1] if view != "top" else g, "L").convert("RGB")   # side views: y up
        if view == "right":
            im = im.transpose(Image.FLIP_LEFT_RIGHT)                                   # seen from the right
        d = ImageDraw.Draw(im)
        H, W = m.D.shape
        for s in spots:
            if s["view"] != view:
                continue
            c, r, dn = np.array(s["centre"]), np.array(s["right"], float), np.array(s["down"], float)
            pts = [c + (sx - .5) * r * s["w"] + (sy - .5) * dn * s["h"] for sx, sy in ((0, 0), (1, 0), (1, 1), (0, 1))]
            px = []
            for p in pts:
                x = (p[0] - m.lo[0]) / RES; y = (p[1] - m.lo[1]) / RES
                if view != "top":
                    y = H - 1 - y
                if view == "right":
                    x = W - 1 - x
                px.append((x, y))
            d.polygon(px, outline=(255, 60, 40), width=4)
            d.text((px[0][0] + 6, px[0][1] + 6), s["kind"], fill=(255, 220, 0))
        tiles.append(im)
    if not tiles:
        return None
    Wt = sum(t.width for t in tiles) + 20 * len(tiles); Ht = max(t.height for t in tiles) + 30
    sheet = Image.new("RGB", (Wt, Ht), (255, 255, 255)); x = 0
    for t in tiles:
        sheet.paste(t, (x, 30)); x += t.width + 20
    ImageDraw.Draw(sheet).text((8, 8), title, fill=(0, 0, 0))
    return sheet


def sampler(spot: dict, shape_aspect: float = 1.0):
    """sample() for the spot cut to the sticker's shape (a wide shape = a middle band, as on stock slots)"""
    h = spot["h"] / shape_aspect
    return spot["map"].sample_rect(spot["centre"], spot["right"], spot["down"], spot["w"], h)
