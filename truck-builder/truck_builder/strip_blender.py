# Run by Blender (strip.py). "dump" writes the mesh for strip.py to read; "delete" removes the
# vertices it chose, adds any wheel tubs, and saves the model with its textures and UVs.
import bpy, json, os, sys, math
import numpy as np
from mathutils import Vector

mode, glb, tmp, out = sys.argv[sys.argv.index("--") + 1:][:4]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
o = [x for x in bpy.data.objects if x.type == "MESH"][0]
me = o.data


def add_tubs(bm, spec):
    """Each tub: a skin following the measured arch, from the fender in to its inner wall, and that
    wall closed flat. Coordinates come back from truck space through spec's transform."""
    uv = bm.loops.layers.uv.verify()
    a, b, c = spec["to_model"]["scale"], spec["to_model"]["x0"], spec["to_model"]["z0"]
    front = spec["to_model"]["front"]
    def model(x, y, z):
        # truck space (x forward, y left, z up) back to the model's own axes
        mx, my = (x + b) / a, y / a
        px, py = {"-y": (my, -mx), "+y": (-my, mx), "+x": (mx, my), "-x": (-mx, -my)}[front]
        return (px, py, z / a + c)
    for t in spec["tubs"]:
        s = t["side"]
        rows = []
        for ang, r, skin in t["arch"]:
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            x, z = t["x"] + (r + 0.004) * ca, t["z"] + (r + 0.004) * sa
            if z < (t["low_ahead"] if ang < 90 else t["low_behind"]):     # the tub ends at the body's lower edge
                continue
            rows.append((bm.verts.new(model(x, s * (skin - t["skin_gap"]), z)), bm.verts.new(model(x, s * t["y_in"], z))))
        faces = [bm.faces.new((p[0], p[1], q[1], q[0])) for p, q in zip(rows[:-1], rows[1:])]
        faces.append(bm.faces.new([r[1] for r in rows]))            # the inner wall
        # every face looks toward the wheel
        hub = Vector(model(t["x"], s * t["arch"][len(t["arch"]) // 2][2], t["z"]))
        for f in faces:
            f.normal_update()
            if f.normal.dot(hub - f.calc_center_median()) < 0:
                f.normal_flip()
        for f in faces:
            for l in f.loops:
                l[uv].uv = spec["dark_uv"]


if mode == "dump":
    n = len(me.vertices)
    v = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", v)
    m = np.array(o.matrix_world, np.float32)
    v = v.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
    me.calc_loop_triangles()
    t = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", t)
    # one UV per vertex: enough to pick a colour from a piece
    uvs = np.zeros((n, 2), np.float32)
    lv = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", lv)
    lu = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", lu)
    uvs[lv] = lu.reshape(-1, 2)
    np.savez(tmp + "/mesh.npz", V=v, T=t.reshape(-1, 3), UV=uvs)
else:
    import bmesh
    gone = np.load(tmp + "/gone.npy")
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(gone)[0]], context="VERTS")
    if os.path.exists(tmp + "/tubs.json"):
        add_tubs(bm, json.load(open(tmp + "/tubs.json", encoding="utf-8")))
    bm.to_mesh(me)
    bm.free()
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_yup=True)
print("STRIP OK")
