"""The truck's own engine ghost (recipe "ghost", owner 11-19 for the Cybertruck: the tri-motor drive units over the
battery pack, Custom Items/Cybertruck/Ghost).

The game draws the ghost model named by <TruckData EngineIconMesh> at the engine sound, <Sounds Origin> (read in the
exe 11-17; truck_xml.py). Stock trucks' own ghosts are meshes "env/engine_<truck>" in shared.pak; this ships one in
the mod's pak as prebuild/meshes/env_engine_<name>, the same way the truck's own mesh ships as trucks_<name>.
A mod-shipped ghost draws (11-21); its material must be the stock ghosts' sfx one (build), not textured.

Recipe: {"glb": path, "front": "-y", "origin": [x, up, side], "scale": 1.0}
  glb     the ghost model, its origin at the point the ghost is drawn from, front along "front", up +z
  origin  where that point sits on the truck, engine space: the engine sound is moved there
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

BLENDER_SCRIPT = r'''
import bpy, sys, json
from mathutils import Vector
spec = json.loads(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8").read())
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=spec["glb"])
objs = [o for o in bpy.data.objects if o.type == "MESH"]
bpy.ops.object.select_all(action="DESELECT")
for o in objs:
    o.data.transform(o.matrix_world); o.parent = None; o.matrix_world.identity(); o.select_set(True)
bpy.context.view_layer.objects.active = objs[0]
if len(objs) > 1:
    bpy.ops.object.join()
g = objs[0]; g.name = g.data.name = "ghost"
s = spec["scale"]
for v in g.data.vertices:                       # GLB (front -y, left +x, up z) -> export (x forward, y left, z up)
    x, y, z = v.co
    v.co = Vector((-y * s, x * s, z * s))
m = bpy.data.materials.new(spec["material"]); g.data.materials.clear(); g.data.materials.append(m)
if not g.data.uv_layers:
    g.data.uv_layers.new(name="UVMap")
for o in [o for o in bpy.data.objects if o is not g]:
    bpy.data.objects.remove(o)
bpy.ops.object.select_all(action="DESELECT"); g.select_set(True)
bpy.ops.export_scene.fbx(filepath=spec["out"], use_selection=True, path_mode="STRIP", embed_textures=False,
    bake_anim=False, add_leaf_bones=False, axis_forward="Y", axis_up="Z", apply_unit_scale=True, global_scale=1.0,
    apply_scale_options="FBX_SCALE_ALL", object_types={"MESH"}, mesh_smooth_type="FACE")
print("GHOST FBX", len(g.data.polygons), "faces")
'''


def mesh_name(r) -> str:
    return f"engine_{r.name}"


def build(r, media: Path, blender: Path) -> Path:
    """Export, write its material, convert. Returns the converted mesh. Run after the truck's textures are in Media:
    the ghost reuses the truck's steel maps."""
    import json
    from saber import convert
    G = r.ghost
    out = media / "meshes" / "env" / f"{mesh_name(r)}.fbx"
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        sp, sc = Path(tmp) / "spec.json", Path(tmp) / "ghost_blender.py"
        sp.write_text(json.dumps({"glb": str(G["glb"]), "out": str(out), "scale": G.get("scale", 1.0),
                                  "material": f"{r.name}_ghost"}), encoding="utf-8")
        sc.write_text(BLENDER_SCRIPT, encoding="utf-8")
        run = subprocess.run([str(blender), "-b", "--factory-startup", "-P", str(sc), "--", str(sp)],
                             capture_output=True, text=True, timeout=600)
        if run.returncode or "GHOST FBX" not in run.stdout or not out.is_file():
            print(run.stdout[-2000:], run.stderr[-1500:])
            raise SystemExit("ghost: Blender export failed")
    # the stock ghosts' own material (read from shared.pak env_engine_* 11-21): no maps, an alpha effect drawn after
    # depth of field; the game's effect shader makes it the green see-through ghost. With the truck's steel maps the
    # first one drew solid, in missing-texture camo (owner screenshot 11-21).
    out.with_suffix(".xml").write_text(
        f'<CombineXMesh>\n\t<Material Name="{r.name}_ghost" Blending="alpha" IsSfx="true" DOFOrder="AfterDOF" />\n'
        f'</CombineXMesh>\n', encoding="utf-8")
    res = convert.convert(mesh_name(r), "env", game="expeditions")
    if not res["ok"]:
        print("\n".join(convert.interesting(res["log"])) or res["log"][-3000:])
        raise SystemExit(f"converter refused the ghost (code {res['code']})")
    print(f"converted: {Path(res['output']).name} {res['size']:,} B")
    return Path(res["output"])


def patch_truck(xml: str, r) -> str:
    """EngineIconMesh -> the shipped ghost (or the recipe's stock "mesh"), scale 1, engine sound at the origin"""
    import re
    G = r.ghost
    name = G.get("mesh") or f"env/{mesh_name(r)}"
    xml, n = re.subn(r'EngineIconMesh="[^"]*"', f'EngineIconMesh="{name}"', xml)
    if n != 1:
        raise SystemExit(f"ghost: EngineIconMesh found {n} times, expected once")
    if re.search(r'EngineIconScale="[^"]*"', xml):
        xml = re.sub(r'EngineIconScale="[^"]*"', 'EngineIconScale="1"', xml)
    o = G["origin"]
    xml, n = re.subn(r'(<Sounds\s[^>]*?\sOrigin=")[^"]*(")', lambda m: f'{m.group(1)}({o[0]}; {o[1]}; {o[2]}){m.group(2)}', xml, count=1)
    if n != 1:
        raise SystemExit("ghost: the truck's <Sounds Origin> was not found once")
    return xml
