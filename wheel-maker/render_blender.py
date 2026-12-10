"""Shared render sheet for the Blender steps (photo_rim_blender.py): the rim in the class's own stock tyre
from the face, three-quarter and side, plus the rim alone (cut, back, close, close34), one set per colour."""
import math

import bpy
import numpy as np
from mathutils import Vector


def render(spec, ob, paint_mat, R):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x = sc.render.resolution_y = 700
    sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.35, 0.37, 0.40, 1)
    for loc, e in (((2, -4, 3), 300), ((-3, -3, -1), 150), ((0, 4, 2), 60), ((3, -5, -2), 120)):
        ld = bpy.data.lights.new("l", "AREA"); ld.energy = e; ld.size = 3
        lo_ = bpy.data.objects.new("l", ld); lo_.location = loc; sc.collection.objects.link(lo_)
        lo_.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if spec.get("tyre_npz"):
        d = np.load(spec["tyre_npz"])
        tme = bpy.data.meshes.new("tyre")
        tme.from_pydata([tuple(map(float, p)) for p in d["P"]], [], [tuple(map(int, f)) for f in d["F"]])
        tme.update()
        for p in tme.polygons:
            p.use_smooth = True
        ty = bpy.data.objects.new("tyre", tme); sc.collection.objects.link(ty)
    else:
        bpy.ops.mesh.primitive_torus_add(major_radius=R + 0.235, minor_radius=0.23, major_segments=96,
                                         minor_segments=32, rotation=(math.pi / 2, 0, 0))
        ty = bpy.context.object; ty.scale = (1, 1, 1.45)
    tm = bpy.data.materials.new("tyre"); tm.use_nodes = True
    tm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.02, 0.02, 0.02, 1)
    tm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    ty.data.materials.append(tm)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
    sc.camera = cam; cam.data.type = "ORTHO"; cam.data.ortho_scale = 2.2
    cam.location = (0, -6, 0); bpy.ops.render.render()          # EEVEE warm-up
    pm = paint_mat.node_tree.nodes["Principled BSDF"]
    first = spec["colours"][0]
    for key, rgb in zip(spec["colours"], spec["rgb"]):
        pm.inputs["Base Color"].default_value = (*[(c / 255) ** 2.2 for c in rgb], 1)
        for tag, loc, show_tyre in (("face", (0, -6, 0), True), ("34", (4.2, -4.0, 1.4), True),
                                    ("side", (6, 0, 0), True), ("cut", (6, 0, 0), False), ("back", (2.5, 5, 1.2), False),
                                    ("close", (0, -6, 0), False), ("close34", (3.6, -4.6, 1.6), False)):
            if tag in ("side", "cut", "back", "close") and key != first:
                continue
            cam.data.ortho_scale = 2.5 * R if tag.startswith("close") else 2.2
            ty.hide_render = not show_tyre
            cam.location = loc
            cam.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat("-Z", "Z").to_euler()
            sc.render.filepath = f'{spec["renders"]}/{spec["name"]}_{key}_{tag}.png'
            bpy.ops.render.render(write_still=True)
