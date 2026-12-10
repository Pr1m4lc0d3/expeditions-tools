# Run by Blender. The car in hard striped reflections, the way coachbuilders check a panel: on a true
# surface the stripes run in clean curves, and a wrinkle bends them at once. Plain previews hide what
# the game's lighting shows, so a body is judged here.
import bpy, json, math, sys
from mathutils import Vector

spec = json.loads(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8").read())
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=spec["glb"])
drop = set(spec.get("hide", []))
mat = bpy.data.materials.new("chrome")
mat.use_nodes = True
b = mat.node_tree.nodes["Principled BSDF"]
b.inputs["Base Color"].default_value = (0.75, 0.75, 0.78, 1)
b.inputs["Metallic"].default_value = 1.0
b.inputs["Roughness"].default_value = 0.08
if spec.get("normal"):
    im = bpy.data.images.load(spec["normal"])
    im.colorspace_settings.name = "Non-Color"
    t = mat.node_tree.nodes.new("ShaderNodeTexImage"); t.image = im
    nm = mat.node_tree.nodes.new("ShaderNodeNormalMap")
    mat.node_tree.links.new(t.outputs[0], nm.inputs["Color"])
    mat.node_tree.links.new(nm.outputs[0], b.inputs["Normal"])
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    name = o.name.split(".")[0].rsplit("_", 1)[-1]
    if name.isdigit() and int(name) in drop:
        o.hide_render = True
    o.data.materials.clear()
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = True
sc = bpy.context.scene
w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
nt = w.node_tree
tex = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 16
sin = nt.nodes.new("ShaderNodeMath"); sin.operation = "SINE"
gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 0
nt.links.new(tex.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Z"], mul.inputs[0])
nt.links.new(mul.outputs[0], sin.inputs[0])
nt.links.new(sin.outputs[0], gt.inputs[0])
nt.links.new(gt.outputs[0], nt.nodes["Background"].inputs[0])
nt.nodes["Background"].inputs[1].default_value = 1.2
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 16
sc.render.resolution_x, sc.render.resolution_y = 800, 500
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.clip_start = 0.001
cam.data.lens = 40
S = 4.8 / 0.978
M = lambda f, l, u: Vector((l / S, -f / S, u / S))
for i, (a, t) in enumerate((((4.2, 3.0, 2.2), (1.2, 0.2, 0.8)), ((0.2, 3.6, 1.0), (0.2, 0.7, 0.75)))):
    cam.location = M(*a)
    tt = M(*t)
    cam.rotation_euler = (tt - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = spec["out"] + f"_{i}.png"
    bpy.ops.render.render(write_still=True)
print("ZEBRA OK")
