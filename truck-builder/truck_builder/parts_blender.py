# Run by Blender (parts.py). Takes a segmented model: drops the listed parts, reduces each of the
# rest to its share of the vertex budget and saves them, still separate, as one model.
import bpy, json, sys

spec = json.loads(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8").read())
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=spec["glb"])


def number(o):
    return int(o.name.split(".")[0].rsplit("_", 1)[-1])


parts = [o for o in bpy.data.objects if o.type == "MESH"]
print("PARTS IN", len(parts), "images", sorted({i.name for i in bpy.data.images})[:6], len(bpy.data.images))
drop = set(spec["remove"])
for o in list(parts):
    if number(o) in drop or len(o.data.vertices) < spec["scrap_below"]:
        parts.remove(o)
        bpy.data.objects.remove(o)
total = sum(len(o.data.vertices) for o in parts)
ratio = spec["budget"] / total
print("KEPT", len(parts), "vertices", total, "ratio", round(ratio, 4))
out = 0
for o in parts:
    n = len(o.data.vertices)
    keep = spec["keep"].get(str(number(o)), 1.0)
    r = min(1.0, max(ratio * keep, spec["floor_verts"] / n))
    if r < 1.0:
        m = o.modifiers.new("reduce", "DECIMATE")
        m.decimate_type = "COLLAPSE"
        m.ratio = r
        m.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=m.name)
    o.data.name = o.name = f"part_{number(o)}"
    out += len(o.data.vertices)
print("REDUCED", out)
bpy.ops.export_scene.gltf(filepath=spec["out"], export_format="GLB", export_yup=True)
print("PARTS OK")
