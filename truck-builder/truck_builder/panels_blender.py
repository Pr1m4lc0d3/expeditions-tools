# Run by Blender (panels.py). Cleans a generated body's big panels in place. One panel at a time, its
# painted points are fitted with a single smooth surface, height over the panel's plane, and moved onto
# it. Seams, creases and waves cannot survive a surface that has no room for them; the shape stays,
# because the surface was fitted to that shape. Marks are ignored while fitting by throwing out points
# far from the last fit, again and again. Keep-outs (a scoop) stay where they are and the panel eases
# into them. Nothing is added or removed.
import bpy, bmesh, json, sys
import numpy as np

spec = json.loads(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8").read())
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=spec["glb"])
S = spec["scale"]
imgs = {}


def number(o):
    return int(o.name.split(".")[0].rsplit("_", 1)[-1])


def pixels(im):
    if im.name not in imgs:
        w, h = im.size
        a = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(a)
        imgs[im.name] = (a.reshape(h, w, 4)[..., :3].copy(), w, h)
    return imgs[im.name]


class Part:
    def __init__(self, o):
        self.o, self.num, me = o, number(o), o.data
        n = len(me.vertices)
        v = np.empty(n * 3)
        me.vertices.foreach_get("co", v)
        self.M = np.array(o.matrix_world)
        p = v.reshape(-1, 3) @ self.M[:3, :3].T + self.M[:3, 3]
        self.fwd, self.left, self.up = -p[:, 1] * S, p[:, 0] * S, p[:, 2] * S
        nn = np.empty(n * 3)
        me.vertices.foreach_get("normal", nn)
        nn = nn.reshape(-1, 3) @ self.M[:3, :3].T
        self.n = nn / np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-9)
        im = next(x.image for x in me.materials[0].node_tree.nodes if x.type == "TEX_IMAGE" and x.image)
        a, w, h = pixels(im)
        uv = np.empty(len(me.loops) * 2)
        me.uv_layers[0].data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2)
        lv = np.empty(len(me.loops), np.int64)
        me.loops.foreach_get("vertex_index", lv)
        c = np.zeros((n, 3), np.float32)
        c[lv] = a[(uv[:, 1] % 1 * (h - 1)).astype(int), (uv[:, 0] % 1 * (w - 1)).astype(int)]
        self.under = np.zeros(n, bool)
        self.bright = c.max(1) > spec["bright"]     # chrome, emblems: never moved, never fitted

    def save(self):
        w = np.stack([self.left / S, -self.fwd / S, self.up / S], 1)
        inv = np.linalg.inv(self.M)
        self.o.data.vertices.foreach_set("co", (w @ inv[:3, :3].T + inv[:3, 3]).ravel())
        self.o.data.update()


def smooth(t, a, b):
    x = np.clip((t - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def basis(u, v, du, dv, even):
    """Chebyshev products; even: only even powers of v, so the surface is the same left and right"""
    cu = [np.ones_like(u), u]
    for _ in range(du - 1):
        cu.append(2 * u * cu[-1] - cu[-2])
    cv = [np.ones_like(v), v]
    for _ in range(dv - 1):
        cv.append(2 * v * cv[-1] - cv[-2])
    return np.stack([a * b for a in cu for j, b in enumerate(cv) if not (even and j % 2)], 1)


parts = [Part(o) for o in bpy.data.objects if o.type == "MESH" and number(o) in set(spec["skin"])]
print("PARTS", len(parts), flush=True)
for P in spec["panels"]:
    f0, f1, a0, a1 = P["box"]                     # fwd range, then the other axis
    top = P["axis"] == "top"                      # top: height over (fwd, left); side: |left| over (fwd, up)
    us, vs, hs, fs, sel = [], [], [], [], []
    for p in parts:
        if P.get("parts") and p.num not in P["parts"]:
            continue
        other = p.left if top else p.up
        m = (p.fwd > f0) & (p.fwd < f1) & (other > a0) & (other < a1) & ~p.bright
        if P.get("side"):
            m &= np.sign(p.left) == P["side"]
        if P.get("up_min") is not None:
            m &= p.up > P["up_min"]
        if m.any():
            face = p.n[:, 2] if top else p.n[:, 0] * np.sign(p.left)
            us.append(p.fwd[m]); vs.append(other[m]); hs.append(p.up[m] if top else np.abs(p.left[m])); fs.append(face[m])
            sel.append((p, np.where(m)[0]))
    u, v, h, face = map(np.concatenate, (us, vs, hs, fs))
    sym = P.get("mirror", False)
    U = 2 * (u - f0) / (f1 - f0) - 1
    V = v / max(abs(a0), abs(a1)) if sym else 2 * (v - a0) / (a1 - a0) - 1
    A = basis(U, V, P["deg"][0], P["deg"][1], sym)
    # fit the outer skin only: facing out, and the outermost thing in its 4 cm cell. A panel can have
    # an inner skin behind it, and a seam's walls face sideways
    cell = (((u - f0) / 0.04).astype(int) * 100000 + ((v - a0) / 0.04).astype(int))
    _, inv = np.unique(cell, return_inverse=True)
    top_h = np.full(inv.max() + 1, -1e9)
    np.maximum.at(top_h, inv, h)
    keep = (face > P.get("face", 0.7)) & (h > top_h[inv] - 0.012)
    for box in P.get("out", []):                  # keep-outs are not fitted
        keep &= ~((u > box[0]) & (u < box[1]) & (v > box[2]) & (v < box[3]))
    live = keep.copy()
    for _ in range(12):
        c, *_ = np.linalg.lstsq(A[live][::2], h[live][::2], rcond=None)
        r = A @ c - h
        lim = max(P.get("reject", 0.012), 2.5 * np.median(np.abs(r[live])))
        live = keep & (np.abs(r) < lim)
    depth = P.get("depth", 0.035)                 # a seam is shallower than this; an inner skin is deeper
    near = (r > -P.get("proud", 0.025)) & (r < depth) & (face > -0.2)
    # a panel has thickness. Its underside can't be seen, and left just under a surface this smooth
    # it pokes through in slivers, so the inward-facing skin under the panel goes
    under = (face < -0.2) & (r > -0.03) & (r < 0.09)
    print("PANEL", P["name"], "points", len(h), "fitted", int(live.sum()), "moved", int(near.sum()), "fit error mm: median",
          round(float(np.median(np.abs(r[live]))) * 1000, 1), "p95", round(float(np.percentile(np.abs(r[live]), 95)) * 1000, 1), flush=True)
    e = P.get("ease", 0.04)
    w = smooth(u, f0, f0 + e) * smooth(-u, -f1, -f1 + e) * smooth(v, a0, a0 + e) * smooth(-v, -a1, -a1 + e)
    for box in P.get("out", []):
        dist = np.maximum.reduce([box[0] - u, u - box[1], box[2] - v, v - box[3]])
        w = w * smooth(dist, 0.0, P.get("out_ease", 0.05))
    dh = r * w * near
    i = 0
    for p, idx in sel:
        d = dh[i:i + len(idx)]
        p.under[idx[under[i:i + len(idx)] & (w[i:i + len(idx)] > 0.5)]] = True
        i += len(idx)
        if top:
            p.up[idx] += d
        else:
            p.left[idx] += d * np.sign(p.left[idx])
for p in parts:
    p.save()
    # shading comes from the new shape: the glTF's stored normals still describe the old seams
    me = p.o.data
    if p.under.any():
        bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
        gone = [f for f in bm.faces if all(p.under[v.index] for v in f.verts)]
        bmesh.ops.delete(bm, geom=gone, context="FACES")
        bm.to_mesh(me); bm.free()
        print("UNDER", p.num, len(gone), flush=True)
    if "custom_normal" in me.attributes:
        me.attributes.remove(me.attributes["custom_normal"])
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
bpy.ops.export_scene.gltf(filepath=spec["out"], export_format="GLB", export_yup=True)
print("PANELS OK", flush=True)
