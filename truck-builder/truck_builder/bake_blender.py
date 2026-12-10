# Run by Blender (bake.py). Joins a body's parts, gives the join one fresh UV layout, and bakes the
# colour onto it from the full-detail source model. Colour goes through emission, so metal parts
# keep their colour instead of baking black.
import bpy, json, sys, time

spec = json.loads(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8").read())
bpy.ops.wm.read_factory_settings(use_empty=True)


def load(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before and o.type == "MESH"]


def number(o):
    return int(o.name.split(".")[0].rsplit("_", 1)[-1])


parts = load(spec["body"])
kept = [o for o in parts if number(o) not in spec["separate"]]
sep = [o for o in parts if number(o) in spec["separate"]]
bpy.ops.object.select_all(action="DESELECT")
for o in kept:
    o.select_set(True)
bpy.context.view_layer.objects.active = kept[0]
bpy.ops.object.join()
body = kept[0]
body.name = body.data.name = "body"
for layer in list(body.data.uv_layers):
    body.data.uv_layers.remove(layer)
body.data.uv_layers.new(name="UVMap")
body.data.materials.clear()
print("JOINED", len(body.data.vertices), flush=True)

t0 = time.time()
bpy.ops.object.select_all(action="DESELECT")
body.select_set(True)
bpy.context.view_layer.objects.active = body
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
# a glTF arrives split at every old texture seam: weld it, or each scrap unwraps as its own island
bpy.ops.mesh.remove_doubles(threshold=spec["weld"])
print("WELDED", len(body.data.vertices), flush=True)
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.0, scale_to_bounds=False)
bpy.ops.uv.select_all(action="SELECT")
# smart project's own layout fills a fifth of the sheet; a real pack is what the trim needs
bpy.ops.uv.pack_islands(udim_source="CLOSEST_UDIM", rotate=True, shape_method="CONCAVE", scale=True, margin_method="ADD", margin=0.0006)
bpy.ops.object.mode_set(mode="OBJECT")
print("UV", round(time.time() - t0), flush=True)

img = bpy.data.images.new("bake", spec["size"], spec["size"], alpha=False)
mat = bpy.data.materials.new("bake")
mat.use_nodes = True
node = mat.node_tree.nodes.new("ShaderNodeTexImage")
node.image = img
mat.node_tree.nodes.active = node
body.data.materials.append(mat)

src = load(spec["source"])[0]
m = src.data.materials[0]
nt = m.node_tree
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
link = bsdf.inputs["Base Color"].links[0]
emit = nt.nodes.new("ShaderNodeEmission")
nt.links.new(link.from_socket, emit.inputs["Color"])
out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
nt.links.new(emit.outputs[0], out.inputs["Surface"])

sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 1
sc.render.bake.use_selected_to_active = True
sc.render.bake.cage_extrusion = spec["reach"]
sc.render.bake.max_ray_distance = spec["reach"] * 2
sc.render.bake.margin = 8
bpy.ops.object.select_all(action="DESELECT")
src.select_set(True)
body.select_set(True)
bpy.context.view_layer.objects.active = body
t0 = time.time()
bpy.ops.object.bake(type="EMIT")
print("BAKED", round(time.time() - t0), flush=True)
img.filepath_raw = spec["texture"]
img.file_format = "PNG"
img.save()
bpy.data.objects.remove(src)

# The normal map carries the full-detail surface: without it the game lights each flat facet of the
# reduced mesh on its own and clean panels read as crumpled foil (zebra test, 11-05). Tangent space,
# so the low mesh must be smooth shaded first.
body.data.polygons.foreach_set("use_smooth", [True] * len(body.data.polygons))
body.data.update()
nimg = bpy.data.images.new("bake_n", spec["size"], spec["size"], alpha=False, float_buffer=True)
nimg.colorspace_settings.name = "Non-Color"
node.image = nimg
high = load(spec["normal_source"])
bpy.ops.object.select_all(action="DESELECT")
for o in high:
    if number(o) not in spec["normal_skip"]:
        o.select_set(True)
body.select_set(True)
bpy.context.view_layer.objects.active = body
t0 = time.time()
bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT")
print("NORMAL", round(time.time() - t0), flush=True)
nimg.filepath_raw = spec["normal_texture"]
nimg.file_format = "PNG"
nimg.save()
for o in high:
    bpy.data.objects.remove(o)
bpy.ops.object.select_all(action="DESELECT")
for o in bpy.data.objects:
    o.select_set(o.type == "MESH")
bpy.ops.export_scene.gltf(filepath=spec["out"], export_format="GLB", export_yup=True, use_selection=True)
print("BAKE OK", flush=True)
