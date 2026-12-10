# Run by Blender (atlas.py). "dump" writes each part's own texture files and sizes. "join" remaps
# every part's UVs into its place on the shared atlas and saves one model.
import bpy, json, os, sys
import numpy as np

mode, glb, tmp, out = sys.argv[sys.argv.index("--") + 1:][:4]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
parts = [o for o in bpy.data.objects if o.type == "MESH"]


def number(o):
    return int(o.name.split(".")[0].rsplit("_", 1)[-1])


def images(o):
    """{socket: image} on this part's material"""
    nt = o.data.materials[0].node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    found = {}
    for key, sock in (("base", "Base Color"), ("normal", "Normal")):
        stack = [b.inputs[sock]]
        while stack:
            s = stack.pop()
            for l in s.links:
                n = l.from_node
                if n.type == "TEX_IMAGE":
                    found[key] = n.image
                else:
                    stack += list(n.inputs)
    return found


if mode == "dump":
    info = {}
    for o in parts:
        n = number(o)
        me = o.data
        area = sum(p.area for p in me.polygons)
        uv = np.empty(len(me.loops) * 2, np.float32)
        me.uv_layers.active.data.foreach_get("uv", uv)
        info[n] = {"area": area, "verts": len(me.vertices), "uv_min": float(uv.min()), "uv_max": float(uv.max())}
        for key, im in images(o).items():
            raw = bytes(im.packed_file.data) if im.packed_file else open(bpy.path.abspath(im.filepath), "rb").read()
            ext = ".png" if raw[:4] == b"\x89PNG" else ".jpg"
            open(f"{tmp}/{n}_{key}{ext}", "wb").write(raw)
            info[n][key] = [f"{n}_{key}{ext}", im.size[0], im.size[1]]
    json.dump(info, open(tmp + "/parts.json", "w"))
else:
    plan = json.load(open(tmp + "/layout.json"))
    for o in parts:
        rect = plan["rects"][str(number(o))]
        me = o.data
        uv = np.empty(len(me.loops) * 2, np.float32)
        me.uv_layers.active.data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2)
        uv[:, 0] = rect[0] + uv[:, 0] * rect[2]
        uv[:, 1] = rect[1] + uv[:, 1] * rect[3]
        me.uv_layers.active.data.foreach_set("uv", uv.ravel())
    bpy.ops.object.select_all(action="DESELECT")
    keep = [o for o in parts if number(o) not in plan.get("separate", [])]
    for o in keep:
        o.select_set(True)
    bpy.context.view_layer.objects.active = keep[0]
    bpy.ops.object.join()
    body = keep[0]
    body.name = body.data.name = "body"
    body.data.materials.clear()
    print("JOINED", len(body.data.vertices), "separate", [o.name for o in parts if number(o) in plan.get("separate", [])])
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_yup=True, export_materials="NONE")
print("ATLAS OK")
