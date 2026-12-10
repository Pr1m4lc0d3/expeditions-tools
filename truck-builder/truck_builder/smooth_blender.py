# Run by Blender (smooth.py). Calms the listed parts' surfaces and saves the model.
#
# Generated panels are wrinkled at a scale of centimetres. Each vertex moves towards its neighbours,
# but only neighbours facing the same way count, so a real crease stops the smoothing dead while a
# wrinkle melts away. Taubin's two steps keep the panel from shrinking. Points split at texture
# seams move as one, and open edges are pinned, so panels still meet.
import bpy, json, sys
import numpy as np

spec = json.loads(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8").read())
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=spec["glb"])


def number(o):
    return int(o.name.split(".")[0].rsplit("_", 1)[-1])


def tri_normals(p, t):
    n = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    return n


def vertex_normals(p, t):
    fn = tri_normals(p, t)
    vn = np.zeros_like(p)
    for k in range(3):
        np.add.at(vn, t[:, k], fn)
    return vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)


def smooth(o, passes, sharp):
    me = o.data
    n = len(me.vertices)
    v = np.empty(n * 3, np.float64)
    me.vertices.foreach_get("co", v)
    v = v.reshape(-1, 3)
    me.calc_loop_triangles()
    t = np.empty(len(me.loop_triangles) * 3, np.int64)
    me.loop_triangles.foreach_get("vertices", t)
    t = t.reshape(-1, 3)
    # weld by position: a glTF is split at every texture seam
    _, weld, _ = np.unique(np.round(v, 6), axis=0, return_inverse=True, return_counts=True)
    weld = weld.ravel()
    m = weld.max() + 1
    p = np.zeros((m, 3))
    p[weld] = v
    wt = weld[t]
    e = np.vstack((wt[:, [0, 1]], wt[:, [1, 2]], wt[:, [2, 0]]))
    e.sort(axis=1)
    e = e[e[:, 0] != e[:, 1]]
    u, c = np.unique(e, axis=0, return_counts=True)
    pinned = np.zeros(m, bool)
    pinned[u[c == 1].ravel()] = True                 # open edges: where this panel meets the next
    a, b = u[:, 0], u[:, 1]
    # guidance normals, calmed first, so noise can't pass for a crease
    g = vertex_normals(p, wt)
    for _ in range(spec["guide_passes"]):
        s = np.zeros_like(g)
        np.add.at(s, a, g[b])
        np.add.at(s, b, g[a])
        g = g + s / np.maximum(np.bincount(np.r_[a, b], minlength=m), 1)[:, None]
        g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-12)
    d = (g[a] * g[b]).sum(1)
    w = np.exp(-((1 - d) / sharp) ** 2)              # across a crease the weight falls to nothing
    start = p.copy()

    def step(q, f):
        s = np.zeros_like(q)
        tot = np.zeros(m)
        np.add.at(s, a, q[b] * w[:, None])
        np.add.at(s, b, q[a] * w[:, None])
        np.add.at(tot, a, w)
        np.add.at(tot, b, w)
        lap = s / np.maximum(tot, 1e-9)[:, None] - q
        lap[tot < 1e-6] = 0
        lap[pinned] = 0
        return q + f * lap
    for _ in range(passes):
        p = step(p, 0.55)
        p = step(p, -0.57)
    moved = np.linalg.norm(p - start, axis=1)
    me.vertices.foreach_set("co", p[weld].ravel())
    me.update()
    return float(moved.mean()), float(moved.max()), m, int(pinned.sum())


keep = set(spec["parts"])
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    if number(o) in keep:
        print("SMOOTHED", number(o), *[round(x, 5) if isinstance(x, float) else x for x in smooth(o, spec["passes"], spec["sharp"])], flush=True)
bpy.ops.export_scene.gltf(filepath=spec["out"], export_format="GLB", export_yup=True)
print("SMOOTH OK", flush=True)
