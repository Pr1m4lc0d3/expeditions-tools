"""Blender side of the review renders: a survey's parts, tyres and landmark lines, from set views.

spec: {"npz", "out_dir", "parts": {label: [r, g, b, alpha]}, "tyres": [{"hub": [x, y], "r", "z", "half_w"}],
       "lines": [{"pts": [[x, y, z]...], "rgb": [...], "r": radius}], "views": {name: [eye, target, lens]},
       "res": [w, h]}
Engine axes (x fwd, y up, z left) go to Blender as (x, z, y); that swap mirrors the winding, so faces are
reversed. Smooth-shaded, as the game draws.
"""
import json
import math
import sys

import bpy
import numpy as np
from mathutils import Vector

spec = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
d = np.load(spec["npz"])
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = spec.get("res", [1400, 900])
sc.render.film_transparent = False
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.80, 0.82, 0.85, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.8
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 3.0
so = bpy.data.objects.new("sun", sun); so.rotation_euler = (math.radians(50), 0, math.radians(35)); sc.collection.objects.link(so)


def e(p):
    p = np.asarray(p, float)
    return np.stack([p[..., 0], p[..., 2], p[..., 1]], -1)


def mat(name, rgba, rough=0.55, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgba[:3], 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if len(rgba) > 3 and rgba[3] < 1:
        b.inputs["Alpha"].default_value = rgba[3]
        try:
            m.surface_render_method = "BLENDED"
        except AttributeError:
            m.blend_method = "BLEND"
    return m


def obj(name, V, F, m, smooth=True):
    me = bpy.data.meshes.new(name)
    F = F.tolist() if hasattr(F, "tolist") else F                 # faces may mix tris, quads and caps
    me.from_pydata(e(V).tolist(), [], [tuple(f[::-1]) for f in F])
    me.update()
    if smooth:
        me.shade_smooth()
    o = bpy.data.objects.new(name, me); o.data.materials.append(m); sc.collection.objects.link(o)
    return o


for label, rgba in spec["parts"].items():
    if f"{label}_P" not in d or not len(d[f"{label}_F"]):
        continue
    obj(label, d[f"{label}_P"], d[f"{label}_F"], mat(label, rgba, metal=0.3 if sum(rgba[:3]) < 0.5 else 0.0))


def cylinder(hub, r, z, hw, seg=64):
    q = np.linspace(0, 2 * math.pi, seg, endpoint=False)
    V = []
    for zz in (z - hw, z + hw):
        V += [(hub[0] + r * math.cos(t), hub[1] + r * math.sin(t), zz) for t in q]
    V += [(hub[0], hub[1], z - hw), (hub[0], hub[1], z + hw)]
    F = [(i, (i + 1) % seg, seg + (i + 1) % seg, seg + i) for i in range(seg)]
    F += [(2 * seg, (i + 1) % seg, i) for i in range(seg)] + [(2 * seg + 1, seg + i, seg + (i + 1) % seg) for i in range(seg)]
    return np.array(V), F


for i, t in enumerate(spec.get("tyres", [])):
    for s in (1, -1):
        V, F = cylinder(t["hub"], t["r"], s * t["z"], t["half_w"])
        obj(f"tyre{i}{s}", V, F, mat(f"tyre{i}", t.get("rgba", [0.9, 0.15, 0.1, 0.35]), rough=0.9), smooth=False)


def line(name, pts, r, m):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r
    sp = cu.splines.new("POLY"); P = e(pts); sp.points.add(len(P) - 1)
    for k, p in enumerate(P):
        sp.points[k].co = (*p, 1)
    o = bpy.data.objects.new(name, cu); o.data.materials.append(m); sc.collection.objects.link(o)


for i, L in enumerate(spec.get("lines", [])):
    m = mat(f"line{i}", L["rgb"], rough=0.3)
    m.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (*L["rgb"], 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 0.8
    line(f"line{i}", L["pts"], L.get("r", 0.008), m)

cam = bpy.data.cameras.new("cam"); co = bpy.data.objects.new("cam", cam); sc.collection.objects.link(co); sc.camera = co
for name, (eye, target, lens) in spec["views"].items():
    co.location = Vector(e(eye).tolist())
    cam.lens = lens
    dvec = Vector(e(target).tolist()) - co.location
    co.rotation_euler = dvec.to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = f"{spec['out_dir']}/{name}.png"
    bpy.ops.render.render(write_still=True)
    print("RENDERED", name, flush=True)
print("RENDER OK", flush=True)
