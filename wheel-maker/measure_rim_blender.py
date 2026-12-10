"""Blender (-b -P measure_rim_blender.py -- <glb> <out.json> [out_dir]): measure a generated rim so it can be
REBUILT cleanly (owner 11-20: Tripo's mesh "still looks like shit" after every clean-up; a wheel is a turned,
symmetric machined part, so its measured shape is rebuilt as exact geometry instead).

Measures, in fractions of the rim radius R0 (axle = Y, outside = -Y, centred on the bounding box):
  front    the front-most depth at each radius (the face's own profile, windows ignored)
  windows  count, and one outline averaged over all of them: per radius, the half-width angle each side
  bolts    the beadlock bolts: count, circle radius, head radius, height above the ring
  lugs     the lug nuts: the same
  bore     the centre bore radius
Writes a face-on occupancy image with the averaged window outline drawn on every window (out_dir/measure.png),
so the outline can be checked by eye against the model."""
import json
import math
import sys

import bpy
import numpy as np

args = sys.argv[sys.argv.index("--") + 1:]
glb, out_json = args[0], args[1]
out_dir = args[2] if len(args) > 2 else None
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
obs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
V, F, FN = [], [], []
off = 0
for o in obs:
    M = o.matrix_world; me = o.data
    V.append(np.array([(M @ v.co)[:] for v in me.vertices]))
    for p in me.polygons:
        vs = list(p.vertices)
        for k in range(1, len(vs) - 1):
            F.append((vs[0] + off, vs[k] + off, vs[k + 1] + off))
    off += len(me.vertices)
V = np.vstack(V); F = np.array(F)
lo, hi = V.min(0), V.max(0); c = (lo + hi) / 2; ext = hi - lo
ax = int(np.argmin(ext)); rad = [i for i in range(3) if i != ax]
P = np.column_stack([V[:, rad[0]] - c[rad[0]], V[:, ax] - c[ax], V[:, rad[1]] - c[rad[1]]])   # x, y(axle), z
R0 = float(max(ext[rad[0]], ext[rad[1]]) / 2)
r = np.hypot(P[:, 0], P[:, 2])
if P[r < 0.35 * R0, 1].mean() > 0:          # the hub's mass is at the front: make the front -Y
    P[:, 1] = -P[:, 1]; P[:, 0] = -P[:, 0]  # a rotation about Z (keeps handedness)
Pn = P / R0; rn = r / R0
A = Pn[F]                                    # triangles
n = np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
ctr = A.mean(1); rc = np.hypot(ctr[:, 0], ctr[:, 2])
res = {"R0_model": R0}

# ---- front profile: the front-most depth per radius
bins = np.arange(0, 1.0001, 0.01)
front = []
for b0 in bins[:-1]:
    s = (rn >= b0) & (rn < b0 + 0.01)
    if s.any():
        front.append([round(float(b0 + 0.005), 4), round(float(np.percentile(Pn[s, 1], 2)), 4)])
res["front"] = front
y_front = float(Pn[:, 1].min())

# ---- face-on occupancy of the front-facing face plate (windows = holes)
N = 600
G = np.zeros((N, N), bool)
plate = (n[:, 1] < -0.5) & (rc > 0.2) & (rc < 0.97) & (ctr[:, 1] < y_front + 0.45)
toI = lambda q: (q + 1.0) / 2.0 * (N - 1)
for tri in A[plate]:
    q = toI(tri[:, [0, 2]])
    x0, y0 = np.floor(q.min(0)).astype(int); x1, y1 = np.ceil(q.max(0)).astype(int)
    gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
    (ax_, ay_), (bx, by), (cx_, cy_) = q
    d = (by - cy_) * (ax_ - cx_) + (cx_ - bx) * (ay_ - cy_)
    if abs(d) < 1e-9:
        continue
    l1 = ((by - cy_) * (gx - cx_) + (cx_ - bx) * (gy - cy_)) / d
    l2 = ((cy_ - ay_) * (gx - cx_) + (ax_ - cx_) * (gy - cy_)) / d
    ins = (l1 >= -0.05) & (l2 >= -0.05) & (1 - l1 - l2 >= -0.05)
    G[gy[ins].clip(0, N - 1), gx[ins].clip(0, N - 1)] = True
# close pinholes
for _ in range(2):
    g2 = G.copy(); g2[1:] |= G[:-1]; g2[:-1] |= G[1:]; g2[:, 1:] |= G[:, :-1]; g2[:, :-1] |= G[:, 1:]; G = g2
for _ in range(2):
    g2 = G.copy(); g2[1:] &= G[:-1]; g2[:-1] &= G[1:]; g2[:, 1:] &= G[:, :-1]; g2[:, :-1] &= G[:, 1:]; G = g2
yy, xx = np.mgrid[0:N, 0:N]
X = xx / (N - 1) * 2 - 1; Z = yy / (N - 1) * 2 - 1
RR = np.hypot(X, Z); TH = np.arctan2(Z, X)
empty = (~G) & (RR > 0.25) & (RR < 0.85)
# connected components (4-neighbour flood fill)
lab = np.zeros((N, N), int); comps = []
for i0, j0 in zip(*np.nonzero(empty)):
    if lab[i0, j0]:
        continue
    k = len(comps) + 1; stack = [(i0, j0)]; lab[i0, j0] = k; pix = []
    while stack:
        i, j = stack.pop(); pix.append((i, j))
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a_, b_ = i + di, j + dj
            if 0 <= a_ < N and 0 <= b_ < N and empty[a_, b_] and not lab[a_, b_]:
                lab[a_, b_] = k; stack.append((a_, b_))
    comps.append(np.array(pix))
big = [cp for cp in comps if len(cp) > 0.002 * N * N]
res["windows_found"] = len(big)
# averaged outline: each window turned onto its own centre angle; per radius the angular extent each side
outline = {}
centres = []
for cp in big:
    th = TH[cp[:, 0], cp[:, 1]]; rr_ = RR[cp[:, 0], cp[:, 1]]
    tc = math.atan2(np.sin(th).mean(), np.cos(th).mean()); centres.append(tc)
    dt = (th - tc + np.pi) % (2 * np.pi) - np.pi
    for rb in np.arange(0.25, 0.85, 0.01):
        s = (rr_ >= rb) & (rr_ < rb + 0.01)
        if s.sum() >= 3:
            outline.setdefault(round(float(rb + 0.005), 3), []).append((float(dt[s].min()), float(dt[s].max())))
win = []
for rb in sorted(outline):
    v = outline[rb]
    if len(v) >= max(3, len(big) // 2):                     # a radius most windows reach
        lo_ = float(np.median([a for a, _b in v])); hi_ = float(np.median([b for _a, b in v]))
        win.append([rb, round(-lo_, 4), round(hi_, 4)])
res["windows"] = {"count": len(big), "outline": win,
                  "phase": round(float(sorted([(t % (2 * np.pi / max(len(big), 1))) for t in centres])[len(centres) // 2]) if centres else 0.0, 4)}

# ---- bolts and lugs: small bumps standing proud of their surface, clustered by angle
def heads(r_lo, r_hi, name):
    s = (rn > r_lo) & (rn < r_hi)
    if not s.any():
        return None
    base = np.percentile(Pn[s, 1], 60)                     # the surface they sit on (most points)
    top = s & (Pn[:, 1] < base - 0.006)
    if top.sum() < 10:
        return None
    th = np.degrees(np.arctan2(Pn[top, 2], Pn[top, 0])); rr_ = rn[top]
    order = np.argsort(th); th = th[order]; rr_ = rr_[order]; yy_ = Pn[top, 1][order]
    groups, cur = [], [0]
    for i in range(1, len(th)):
        if th[i] - th[i - 1] > 2.0:
            groups.append(cur); cur = []
        cur.append(i)
    groups.append(cur)
    if len(groups) > 1 and (th[groups[-1][-1]] - 360) > th[groups[0][0]] - 2.0:      # wrap
        groups[0] = groups[-1] + groups[0]; groups.pop()
    groups = [g for g in groups if len(g) >= 3]
    if not groups:
        return None
    widths = [np.radians(np.ptp(th[g])) * np.median(rr_[g]) / 2 for g in groups if np.ptp(th[g]) < 40]
    return {"count": len(groups), "ring": round(float(np.median([np.median(rr_[g]) for g in groups])), 4),
            "r": round(float(np.median(widths)) if widths else 0.03, 4),
            "h": round(float(base - np.median([yy_[g].min() for g in groups])), 4),
            "seat": round(float(base - y_front), 4)}
res["bolts"] = heads(0.80, 1.0, "bolts")
res["lugs"] = heads(0.18, 0.45, "lugs")
hub = (rn < 0.45) & (Pn[:, 1] < y_front + 0.4)
res["bore"] = round(float(np.percentile(rn[hub], 0.5)), 4)
json.dump(res, open(out_json, "w"), indent=1)
print("MEASURED " + json.dumps({k: res[k] for k in ("windows_found", "bolts", "lugs", "bore")}))

if out_dir:                                                  # the outline drawn on the model's own face-on map
    img = np.zeros((N, N, 3), np.float32)
    img[G] = (0.75, 0.75, 0.75); img[~G] = (0.15, 0.15, 0.15)
    for tc in centres:
        for rb, a1, a2 in win:
            for a in (tc - a1, tc + a2):
                x = rb * math.cos(a); z = rb * math.sin(a)
                i, j = int(toI(z)), int(toI(x))
                img[max(i - 1, 0):i + 2, max(j - 1, 0):j + 2] = (1.0, 0.3, 0.0)
    im = bpy.data.images.new("m", N, N, alpha=False)
    im.pixels.foreach_set(np.concatenate([img, np.ones((N, N, 1), np.float32)], -1).ravel())
    im.filepath_raw = out_dir + "/measure.png"; im.file_format = "PNG"; im.save()
