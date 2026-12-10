"""Blender side of a textured review: the truck-builder body GLB in its own baked albedo, plus extra parts.

spec: {"glb", "albedo", "hide": [object names], "extra": npz (Blender space, labels/<l>_P/<l>_F), "colours": {label: rgba},
       "tyres": [{"y", "z", "r", "x", "half_w"}] (Blender space), "views": {name: [eye, target, lens]} (Blender space),
       "out_dir", "res"}
"""
import json
import math
import sys

import bpy
import numpy as np
from mathutils import Vector

spec = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=spec["glb"])
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = spec.get("res", [1400, 900])
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.78, 0.80, 0.83, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.9
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 3.2
so = bpy.data.objects.new("sun", sun); so.rotation_euler = (math.radians(50), 0, math.radians(-30)); sc.collection.objects.link(so)

img = bpy.data.images.load(spec["albedo"])
tex = bpy.data.materials.new("albedo"); tex.use_nodes = True
nt = tex.node_tree; bsdf = nt.nodes["Principled BSDF"]; bsdf.inputs["Roughness"].default_value = 0.5
tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = img; nt.links.new(tn.outputs[0], bsdf.inputs["Base Color"])
for o in list(bpy.data.objects):
    if o.type != "MESH":
        continue
    if o.name in spec.get("hide", []):
        bpy.data.objects.remove(o, do_unlink=True); continue
    if o.name != "glass":
        o.data.materials.clear(); o.data.materials.append(tex)
        for p in o.data.polygons:
            p.use_smooth = True


def mat(name, rgba, rough=0.5, metal=0.2):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgba[:3], 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if len(rgba) > 3 and rgba[3] < 1:
        b.inputs["Alpha"].default_value = rgba[3]
        try:
            m.surface_render_method = "BLENDED"
        except AttributeError:
            pass
    return m


d = np.load(spec["extra"])
for label in d["labels"]:
    label = str(label)
    V, F = d[f"{label}_P"], d[f"{label}_F"]
    me = bpy.data.meshes.new(label); me.from_pydata(V.tolist(), [], F.tolist()); me.update(); me.shade_smooth()
    o = bpy.data.objects.new(label, me); o.data.materials.append(mat(label, spec["colours"].get(label, [0.05, 0.05, 0.06, 1])))
    sc.collection.objects.link(o)

if spec.get("liner_polys"):
    # the tube fenders' black liner, built from this body as chassis_blender builds it (liner.py): GLB Blender space
    # (left +x, front -y, up z - DY) -> export (x fwd, y left, z up) and back
    sys.path.insert(0, spec["liner_path"])
    import liner
    DY_ = spec["dy"]
    lv, lf = [], []
    for o in [o for o in bpy.data.objects if o.type == "MESH" and o.name in ("body", "heal")]:
        me = o.data; M = o.matrix_world; R3 = M.to_3x3()
        ex = lambda p: (-p.y, p.x, p.z + DY_)
        C = np.array([ex(M @ p.center) for p in me.polygons])
        N = np.array([ex((R3 @ p.normal).normalized()) for p in me.polygons]); N[:, 2] -= DY_
        made = {}
        for pi in np.nonzero(liner.faces(C, N, spec["liner_polys"]))[0]:
            q = []
            for vi in me.polygons[pi].vertices:
                if vi not in made:
                    v = me.vertices[vi]; made[vi] = len(lv); lv.append(tuple(M @ (v.co + v.normal * liner.LIFT)))
                q.append(made[vi])
            lf.append(q)
    lme = bpy.data.meshes.new("liner"); lme.from_pydata(lv, [], lf); lme.update(); lme.shade_smooth()
    lo = bpy.data.objects.new("liner", lme); lo.data.materials.append(mat("liner", spec["colours"].get("fender_steel", [0.03, 0.03, 0.035, 1])))
    sc.collection.objects.link(lo)
    print("LINER faces", len(lf), flush=True)

for i, t in enumerate(spec.get("tyres", [])):
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=t["r"], depth=2 * t["half_w"], location=(t["x"], t["y"], t["z"]),
                                        rotation=(0, math.radians(90), 0))
    bpy.context.object.data.materials.append(mat(f"tyre{i}", [0.9, 0.15, 0.1, 0.25], rough=0.9, metal=0))

cam = bpy.data.cameras.new("cam"); co = bpy.data.objects.new("cam", cam); sc.collection.objects.link(co); sc.camera = co
for name, (eye, target, lens) in spec["views"].items():
    co.location = Vector(eye); cam.lens = lens
    if spec.get("ortho"):                          # the grid side view (grid_view.py): no perspective, scale in metres
        cam.type = "ORTHO"; cam.ortho_scale = spec["ortho"]; cam.clip_end = 100
    co.rotation_euler = (Vector(target) - co.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = f"{spec['out_dir']}/{name}.png"
    bpy.ops.render.render(write_still=True)
    print("RENDERED", name, flush=True)
print("RENDER OK", flush=True)
